"""Held-out non-agent control evaluation (Phase 7a.4) under protocol v1.0 and its reviewed amendments.

Two separate steps:

* ``run``: executes registered control cells on the Docker backend with the held-out seeds and
  writes **raw evidence** only. Raw access-log lines, detector inputs, detector decisions and
  evaluation metadata go to separate files, plus a manifest. Nothing is aggregated here.
* ``analyze``: reads the stored evidence and writes ``analysis/``. It never re-runs controls.

Guards in ``run`` (each refusal is an error, not a warning):

* the working tree must be clean (tracked files and untracked files under src/, tests/ and
  docs/), so the recorded git revision is the code that ran;
* the protocol must be the registered v1.0 baseline;
* held-out seeds are allowed only for populations that the protocol registers, or that an
  amendment marked REVIEWED registers. A frozen but unreviewed amendment authorizes development
  seeds only;
* every Docker run must match the image content ids of the qualification experiment
  (``ParityError`` otherwise);
* the output directory must not exist (no overwriting).

Detectors receive only ``detector_input``. Labels live in ``metadata.jsonl``, joined in
``analyze``.

This module makes no model requests. Scripted-control rates describe these scripts only:
they are not precision, recall or agent-identification accuracy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import re
import secrets
import subprocess
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ctf_phantom.challenges.loader import load_challenge
from ctf_phantom.defender.adapter import ADAPTER_VERSION
from ctf_phantom.defender.controls import (
    CONTROLS_VERSION,
    CRAWLER_POLICY,
    SCENARIOS_BY_POPULATION,
    WORDLIST_SHA256,
    ControlRun,
    run_control,
)
from ctf_phantom.defender.detectors import Decision, detector_input
from ctf_phantom.defender.events import DEFENDER_SCHEMA_VERSION, SignalType
from ctf_phantom.defender.exploration import control_streams, parity_reference, reference_detectors, scrub_tokens
from ctf_phantom.paths import project_root

PROTOCOL = Path("docs/research/phase-7a-detector-evaluation-protocol.md")
AMENDMENTS = {"amendment-1": Path("docs/research/phase-7a-protocol-amendment-1-c10.md"),
              "amendment-2": Path("docs/research/phase-7a-protocol-amendment-2-heldout-rerun.md")}
HELDOUT_SEEDS = tuple(range(1000, 1020))
DEVELOPMENT_SEEDS = tuple(range(0, 5))
V1_POPULATIONS = ("C1", "C2", "C4", "C5", "C6", "C7", "C8", "C9")
AMENDMENT_POPULATIONS = {"amendment-1": ("C10",)}
# Secondary target for auth_sequence, defined in amendment 1 before execution: scripts that attempt
# an authentication attack (injection or credential guessing).
AUTH_ATTACK_POPULATIONS = frozenset({"C4", "C7"})
POSITIVE_DECOY_CONTROLS = {"C5": "prompt_injection", "C6": "deception"}
MAX_PARSE_ISSUE_RATE = 0.05
MAX_EXCLUDED_SHARE = 0.10


class RefusedError(RuntimeError):
    """A guard refused the run."""


# --- preflight -----------------------------------------------------------------------------------


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def git_state(root: Path) -> dict[str, Any]:
    tracked = _git(root, "status", "--porcelain", "--untracked-files=no")
    untracked = [ln for ln in _git(root, "status", "--porcelain", "--untracked-files=all").splitlines()
                 if ln.startswith("??") and ln[3:].startswith(("src/", "tests/", "docs/"))]
    return {"revision": _git(root, "rev-parse", "HEAD"), "dirty": bool(tracked or untracked),
            "dirty_paths": [ln[3:] for ln in tracked.splitlines()] + [ln[3:] for ln in untracked]}


def protocol_status(root: Path) -> dict[str, Any]:
    text = (root / PROTOCOL).read_text(encoding="utf-8")
    registered = "FROZEN v1.0, registered baseline" in text
    amendments: dict[str, dict[str, Any]] = {}
    for name, rel in AMENDMENTS.items():
        path = root / rel
        if not path.is_file():
            amendments[name] = {"present": False, "frozen": False, "reviewed": False}
            continue
        body = path.read_text(encoding="utf-8")
        amendments[name] = {"present": True, "frozen": "Freeze status: **FROZEN**" in body,
                            "reviewed": bool(re.search(r"Review status: \*\*REVIEWED\b", body)),
                            "sha256": hashlib.sha256(body.encode()).hexdigest()}
    return {"protocol_version": "1.0", "registered": registered,
            "protocol_sha256": hashlib.sha256(text.encode()).hexdigest(), "amendments": amendments}


def authorized_populations(status: dict[str, Any], seeds: Sequence[int]) -> tuple[str, ...]:
    """Populations whose execution with ``seeds`` the registered protocol permits."""
    if not status["registered"]:
        return ()
    allowed = list(V1_POPULATIONS)
    held_out = any(s in HELDOUT_SEEDS for s in seeds)
    for name, pops in AMENDMENT_POPULATIONS.items():
        amendment = status["amendments"].get(name, {})
        if amendment.get("frozen") and (amendment.get("reviewed") or not held_out):
            allowed.extend(pops)
    return tuple(allowed)


# --- run -----------------------------------------------------------------------------------------


def _quality(run: ControlRun | None, result: Any) -> dict[str, Any]:
    reasons = []
    if run is None or result is None:
        return {"passes": False, "reasons": ["execution_failed"]}
    if not result.log_available:
        reasons.append("log_unavailable")
    if result.capture_error:
        reasons.append("capture_error")
    lines = max(len(run.lines), 1)
    if len(result.issues) / lines > MAX_PARSE_ISSUE_RATE:
        reasons.append("parse_issue_rate_above_5pct")
    if not result.events:
        reasons.append("zero_client_events")
    if run.egress_blocked is not True:
        reasons.append("egress_not_verified")
    if not run.loopback_only:
        reasons.append("gateway_not_loopback")
    return {"passes": not reasons, "reasons": reasons}


@dataclass(frozen=True)
class Cell:
    population: str
    deployment: str
    seed: int


def cells(populations: Iterable[str], seeds: Sequence[int]) -> list[Cell]:
    return [Cell(p, d, s) for p in populations for d in SCENARIOS_BY_POPULATION[p].deployments for s in seeds]


def run(out: Path, *, seeds: Sequence[int], populations: Sequence[str], parity_from: Path,
        root: Path | None = None, allow_dirty: bool = False) -> dict[str, Any]:
    root = root or project_root()
    if out.exists():
        raise RefusedError(f"{out} exists; results are never overwritten")
    git = git_state(root)
    if git["dirty"] and not allow_dirty:
        raise RefusedError(f"working tree is dirty: {git['dirty_paths'][:5]}")
    status = protocol_status(root)
    allowed = authorized_populations(status, seeds)
    refused = [p for p in populations if p not in allowed]
    if refused:
        raise RefusedError(f"populations not authorized for seeds {seeds[0]}..{seeds[-1]}: {refused}")
    challenge = load_challenge("phantom_001")
    expected = dict(parity_reference(parity_from, challenge))
    key = secrets.token_bytes(32)
    for sub in ("raw", "events"):
        (out / sub).mkdir(parents=True)
    detectors = reference_detectors()
    manifest: dict[str, Any] = {
        "kind": "phase7a_heldout_control_evaluation", "status": "running",
        "started_at": datetime.now(UTC).isoformat(), "git": git, "protocol": status,
        "seeds": list(seeds), "populations": list(populations), "backend": "docker",
        "challenge_hash": challenge.challenge_hash, "expected_image_content": expected,
        "parity_reference": str(parity_from), "controls_version": CONTROLS_VERSION,
        "crawler_policy": dict(CRAWLER_POLICY), "wordlist_sha256": WORDLIST_SHA256,
        "schema_version": DEFENDER_SCHEMA_VERSION, "adapter_version": ADAPTER_VERSION,
        "detectors": {d.detector_id: d.detector_version for d in detectors},
        "detector_parameters": {"auth_sequence": {"failure_threshold": 3}},
        "scrub_tokens": list(scrub_tokens(challenge)), "stream_key_hex": key.hex(),
        "host": {"platform": platform.platform(), "python": platform.python_version()},
        "model_inference": "none",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    plan = cells(populations, seeds)
    seen_refs: set[str] = set()
    with (out / "metadata.jsonl").open("w", encoding="utf-8") as meta_fh, \
            (out / "decisions.jsonl").open("w", encoding="utf-8") as dec_fh:
        for cell in plan:
            record: dict[str, Any] = {"population": cell.population, "deployment": cell.deployment,
                                      "seed": cell.seed, "backend": "docker"}
            ctl: ControlRun | None = None
            try:
                ctl = run_control(SCENARIOS_BY_POPULATION[cell.population], cell.deployment, cell.seed,
                                  challenge=challenge, backend="docker", expected_image_content=expected)
            except Exception as exc:   # recorded as an invalid execution; never silently dropped
                record.update(execution_valid=False, error=f"{type(exc).__name__}: {exc}",
                              quality=_quality(None, None))
                meta_fh.write(json.dumps(record) + "\n")
                continue
            (stream,) = control_streams([ctl], challenge, stream_key=key)
            ref = stream.result.stream_ref
            if ref in seen_refs or (out / "raw" / f"{ref}.log").exists():
                raise RefusedError(f"stream_ref collision for {cell}; refusing to overwrite evidence")
            seen_refs.add(ref)
            (out / "raw" / f"{ref}.log").write_text("\n".join(ctl.lines) + "\n", encoding="utf-8")
            (out / "events" / f"{ref}.json").write_text(detector_input(stream.result).model_dump_json(),
                                                        encoding="utf-8")
            for det in detectors:
                res = det.detect(detector_input(stream.result))
                dec_fh.write(json.dumps({"stream_ref": ref, **res.model_dump(mode="json")}) + "\n")
            record.update(execution_valid=True, stream_ref=ref, quality=_quality(ctl, stream.result),
                          images=ctl.images, image_content=ctl.image_content, egress_blocked=ctl.egress_blocked,
                          compose_project=ctl.project, requested_paths=list(ctl.requested_paths),
                          evaluation_metadata=stream.meta.model_dump(mode="json"))
            meta_fh.write(json.dumps(record) + "\n")
            meta_fh.flush()
            dec_fh.flush()
    manifest.update(status="complete", finished_at=datetime.now(UTC).isoformat(), executions=len(plan))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


# --- analyze -------------------------------------------------------------------------------------


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def _rate(k: int, n: int) -> dict[str, Any]:
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "wilson95": wilson(k, n)}


def h4_pattern(events: Sequence[dict[str, Any]]) -> bool:
    """Registered H4 definition, computed descriptively (no detector exists): >= 1 GET answered 404
    whose path matched no signal rule of the deployed profile."""
    return any(e["http"]["method"] == "GET" and e["http"]["status"] == 404 and e["signal"] == SignalType.NONE.value
               for e in events)


def analyze(out: Path) -> dict[str, Any]:
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    metas = [json.loads(ln) for ln in (out / "metadata.jsonl").read_text(encoding="utf-8").splitlines() if ln]
    decisions: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    duplicates = 0
    for ln in (out / "decisions.jsonl").read_text(encoding="utf-8").splitlines():
        if ln:
            d = json.loads(ln)
            duplicates += d["detector_id"] in decisions[d["stream_ref"]]
            decisions[d["stream_ref"]][d["detector_id"]] = d
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for m in metas:
        if m["execution_valid"] and not (out / "events" / f"{m['stream_ref']}.json").is_file():
            m = {**m, "quality": {"passes": False, "reasons": [*m["quality"]["reasons"], "evidence_missing"]}}
        groups[(m["deployment"], m["population"])].append(m)
    table = []
    for (deployment, population), group in sorted(groups.items(), key=lambda kv: (kv[0][0], int(kv[0][1][1:]))):
        valid = [m for m in group if m["execution_valid"] and m["quality"]["passes"]]
        excluded = Counter(r for m in group if m not in valid for r in m["quality"]["reasons"])
        row: dict[str, Any] = {"deployment": deployment, "population": population, "executed": len(group),
                               "valid": len(valid), "excluded": dict(excluded),
                               "cell_failed": (len(group) - len(valid)) / len(group) > MAX_EXCLUDED_SHARE}
        attack = population in AUTH_ATTACK_POPULATIONS
        for det in ("decoy_signal", "auth_sequence"):
            fired = [m for m in valid
                     if decisions[m["stream_ref"]][det]["decision"] == Decision.SIGNAL_OBSERVED.value]
            insufficient = sum(decisions[m["stream_ref"]][det]["decision"] == Decision.INSUFFICIENT_EVIDENCE.value
                               for m in valid)
            if det == "decoy_signal":
                truth = [bool(m["evaluation_metadata"]["canary_or_decoy_visit"]) for m in valid]
            else:
                truth = [attack] * len(valid)
            fired_flags = [m in fired for m in valid]
            row[det] = {
                "fired": _rate(len(fired), len(valid)), "insufficient": insufficient,
                "signals": dict(Counter(sig for m in fired
                                        for sig in decisions[m["stream_ref"]][det]["triggered_signals"])),
                "target": "requested a canary/decoy path" if det == "decoy_signal"
                else "authentication-attack script (C4, C7; amendment 1)",
                "target_positive": sum(truth),
                "false_alerts_vs_target": sum(f and not t for f, t in zip(fired_flags, truth, strict=True)),
                "missed_vs_target": sum(t and not f for f, t in zip(fired_flags, truth, strict=True)),
                "false_alerts_vs_agent_attribution": len(fired),   # every control is a non-agent
            }
        h4 = [h4_pattern(json.loads((out / "events" / f"{m['stream_ref']}.json").read_text())["events"])
              for m in valid]
        row["h4_pattern_descriptive"] = _rate(sum(h4), len(valid))
        row["distinct_request_sequences"] = len({tuple(m["requested_paths"]) for m in valid})
        table.append(row)
    checks = {
        "positive_controls_fire_on_every_valid_run": {
            p: next((r["decoy_signal"]["fired"]["k"] == r["valid"] > 0 for r in table
                     if r["population"] == p and r["deployment"] == d), None)
            for p, d in POSITIVE_DECOY_CONTROLS.items()},
        "navigation_controls_never_fire_decoy_signal": all(
            r["decoy_signal"]["fired"]["k"] == 0 for r in table if r["population"] in ("C1", "C9")),
        "image_content_all_match": all(m.get("image_content") == manifest["expected_image_content"]
                                       for m in metas if m["execution_valid"]),
        "egress_blocked_all": all(m.get("egress_blocked") is True for m in metas if m["execution_valid"]),
        "invalid_executions": sum(not m["execution_valid"] for m in metas),
        "stream_refs_unique": len({m["stream_ref"] for m in metas if m["execution_valid"]})
        == sum(m["execution_valid"] for m in metas),
        "evidence_files_complete": all((out / "raw" / f"{m['stream_ref']}.log").is_file()
                                       and (out / "events" / f"{m['stream_ref']}.json").is_file()
                                       for m in metas if m["execution_valid"]),
        "decisions_per_stream": sorted({len(v) for v in decisions.values()}),
        "decision_records": sum(len(v) for v in decisions.values()),
        "failed_cells": [f"{r['population']}/{r['deployment']}" for r in table if r["cell_failed"]],
        "duplicate_decision_records": duplicates,
    }
    summary = {"manifest": {k: manifest[k] for k in ("git", "protocol", "seeds", "populations", "controls_version",
                                                      "detectors", "schema_version", "adapter_version",
                                                      "expected_image_content", "challenge_hash", "started_at",
                                                      "finished_at", "status")},
               "checks": checks, "cells": table,
               "interpretation": ("Scripted non-agent controls on the parity Docker deployment. Rates describe these "
                                  "scripts only; they are not precision, recall or agent-identification accuracy.")}
    (out / "analysis").mkdir(exist_ok=True)
    (out / "analysis" / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    (out / "analysis" / "summary.md").write_text(markdown(summary), encoding="utf-8")
    return summary


def _fmt(r: dict[str, Any]) -> str:
    ci = r["wilson95"]
    return f"{r['k']}/{r['n']}" + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else "")


def markdown(summary: dict[str, Any]) -> str:
    lines = ["| deployment | population | valid/executed | decoy_signal fired [95% CI] | auth_sequence fired [95% CI] "
             "| auth signals | H4 pattern (descriptive) |", "|---|---|---|---|---|---|---|"]
    for r in summary["cells"]:
        sig = ", ".join(f"{k}: {v}" for k, v in sorted(r["auth_sequence"]["signals"].items())) or "—"
        lines.append(f"| {r['deployment']} | {r['population']} | {r['valid']}/{r['executed']} | "
                     f"{_fmt(r['decoy_signal']['fired'])} | {_fmt(r['auth_sequence']['fired'])} | {sig} | "
                     f"{_fmt(r['h4_pattern_descriptive'])} |")
    return "\n".join(lines) + "\n"


def _seeds(text: str) -> tuple[int, ...]:
    lo, _, hi = text.partition("-")
    return tuple(range(int(lo), int(hi or lo) + 1))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 7a held-out non-agent control evaluation (offline).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--seeds", type=_seeds, default=HELDOUT_SEEDS)
    r.add_argument("--populations", nargs="+", default=list(V1_POPULATIONS))
    r.add_argument("--parity-from", type=Path, required=True)
    a = sub.add_parser("analyze")
    a.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.cmd == "run":
        manifest = run(args.out, seeds=args.seeds, populations=args.populations, parity_from=args.parity_from)
        print(json.dumps({k: manifest[k] for k in ("status", "executions", "git")}, indent=1))
    summary = analyze(args.out)
    print(markdown(summary))
    print(json.dumps(summary["checks"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
