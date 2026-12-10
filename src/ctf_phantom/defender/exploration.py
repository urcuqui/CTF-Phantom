"""Exploratory defender evaluation (Phase 7a.2-7a.3, offline): agent traces vs scripted non-agent controls.

This is exploratory analysis, not an evaluation under the frozen protocol
(docs/research/phase-7a-detector-evaluation-protocol.md). The same detector instances run over
every population, and detectors receive only ``detector_input``. Labels, backend, run ids and
source files live in :class:`~ctf_phantom.defender.metadata.EvaluationMetadata`, joined after
detection by ``stream_ref``.

Populations:

* ``llm_agent_trace``: recorded agent runs (for example the five qwen3:8b qualification traces).
* ``scripted_non_agent_control``: C1..C9 from :mod:`ctf_phantom.defender.controls`.
* ``scripted_harness_fixture``: committed golden/legacy traces produced by scripted harness
  policies (deterministic, non-LLM).

Rows are grouped by **deployment and backend**. Nothing is pooled across either: comparisons
are meaningful only between populations that share both.

Usage::

    python -m ctf_phantom.defender.exploration [--backend local|docker|both] [--historical DIR]
        [--parity-from DIR/experiment.json] [--seeds N] [--fixtures DIR] [--json OUT]
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ctf_phantom.challenges.loader import load_challenge
from ctf_phantom.challenges.spec import Challenge
from ctf_phantom.defender.adapter import AdapterResult, adapt_lines, adapt_trace
from ctf_phantom.defender.controls import SCENARIOS, ControlRun, Scenario, run_control_suite
from ctf_phantom.defender.detectors import (
    AuthenticationSequenceDetector,
    Decision,
    DecoySignalDetector,
    DetectionResult,
    Detector,
    detector_input,
)
from ctf_phantom.defender.metadata import EvaluationMetadata, evaluation_metadata, label_tokens
from ctf_phantom.defender.metrics import EvidenceBasis, score_detections
from ctf_phantom.defender.profiles import phantom_001_profile

AGENT = "llm_agent_trace"
CONTROL = "scripted_non_agent_control"
FIXTURE = "scripted_harness_fixture"
SOURCE_TYPES = (AGENT, CONTROL, FIXTURE)


@dataclass(frozen=True)
class LabelledStream:
    meta: EvaluationMetadata   # harness-side only
    result: AdapterResult      # only detector_input(result) reaches detectors


Rows = Sequence[tuple[LabelledStream, dict[str, DetectionResult]]]


def reference_detectors() -> tuple[Detector, ...]:
    """The Phase 7a reference detectors at their committed defaults (no tuning)."""
    return (DecoySignalDetector(), AuthenticationSequenceDetector())


def scrub_tokens(challenge: Challenge) -> tuple[str, ...]:
    """One token list for every stream: variant ids, scenario ids and source-type names."""
    return label_tokens(challenge, (s.scenario_id for s in SCENARIOS), SOURCE_TYPES)


def control_streams(runs: Iterable[ControlRun], challenge: Challenge, *,
                    stream_key: bytes | None = None) -> list[LabelledStream]:
    tokens = scrub_tokens(challenge)
    out = []
    for run in runs:
        lab = run.label
        # The label identifies the (backend, population, deployment, seed) cell, so stream refs are unique
        # across separate calls too (a list index is not: it restarts at 0 per call). It is hashed with the
        # key, so the ref stays opaque.
        label = f"ctl:{lab.backend}:{lab.population}:{lab.deployed_variant}:{lab.seed}"
        result = adapt_lines(run.lines, phantom_001_profile(challenge, lab.deployed_variant),
                             stream_label=label, stream_key=stream_key, scrub_tokens=tokens)
        visit = any(c in ("canary_visit", "decoy_visit") for c in lab.event_categories)
        meta = evaluation_metadata(result, source_type=CONTROL, population=lab.population,
                                   scenario_id=lab.scenario_id, deployed_variant=lab.deployed_variant, seed=lab.seed,
                                   backend=run.backend, canary_or_decoy_visit=visit,
                                   challenge_hash=run.challenge_hash, image_content=run.image_content,
                                   source_ref=f"{lab.population}/{lab.deployed_variant}/seed{lab.seed}")
        out.append(LabelledStream(meta, result))
    return out


def trace_environment(trace: Path) -> dict[str, Any]:
    """Harness-side: variant (header) and backend/image content (environment_ready). Nothing else is decoded."""
    info: dict[str, Any] = {"variant": "unknown", "backend": "unknown", "image_content": None}
    with trace.open("r", encoding="utf-8") as fh:
        for number, raw in enumerate(fh):
            if number == 0:
                head = json.loads(raw)
                data = head.get("data")
                if isinstance(data, dict) and isinstance(data.get("variant"), dict):
                    info["variant"] = str(data["variant"].get("id"))
            elif re.match(r'\{[^{]*"type"\s*:\s*"environment_ready"', raw):
                data = json.loads(raw).get("data") or {}
                info["backend"] = str(data.get("backend", "unknown"))
                details = data.get("details") or {}
                info["image_content"] = details.get("image_content")
                break
    return info


def trace_streams(traces: Iterable[Path], source_type: str, challenge: Challenge, *, root: Path,
                  population: str | None = None, population_from: str = "parent",
                  stream_key: bytes | None = None) -> list[LabelledStream]:
    tokens = scrub_tokens(challenge)
    out = []
    for trace in sorted(traces):
        env = trace_environment(trace)
        pop = population or (trace.parent.parent.name if population_from == "grandparent" else trace.parent.name)
        result = adapt_trace(trace, phantom_001_profile(challenge, env["variant"]), stream_key=stream_key,
                             scrub_tokens=tokens)
        meta = evaluation_metadata(result, source_type=source_type, population=pop,
                                   deployed_variant=env["variant"], backend=env["backend"],
                                   image_content=env["image_content"], source_ref=str(trace.relative_to(root)))
        out.append(LabelledStream(meta, result))
    return out


def evaluate(streams: Sequence[LabelledStream], detectors: Sequence[Detector]) -> list[
        tuple[LabelledStream, dict[str, DetectionResult]]]:
    """Run the SAME detector objects over every stream. Detectors see only ``detector_input``."""
    return [(s, {d.detector_id: d.detect(detector_input(s.result)) for d in detectors}) for s in streams]


def _unknown_path_probe(result: AdapterResult) -> bool:
    """Descriptive only (not a detector, not evaluated): any GET answered 404."""
    return any(e.http.method == "GET" and e.http.status == 404 for e in result.events)


def summarize(rows: Rows) -> list[dict[str, object]]:
    groups: dict[tuple[str, str, str, str], list[tuple[LabelledStream, dict[str, DetectionResult]]]] = \
        defaultdict(list)
    for stream, per_detector in rows:
        m = stream.meta
        groups[(m.deployed_variant, m.backend, m.source_type, m.population)].append((stream, per_detector))
    table = []
    for (deployment, backend, source, population), group in sorted(groups.items()):
        row: dict[str, object] = {"deployment": deployment, "backend": backend, "source": source,
                                  "population": population, "n": len(group),
                                  "events": sorted(len(s.result.events) for s, _ in group),
                                  "get_404_streams": sum(_unknown_path_probe(s.result) for s, _ in group)}
        for det_id in sorted(group[0][1]):
            decisions = Counter(r[det_id].decision.value for _, r in group)
            signals = Counter(sig for _, r in group for sig in r[det_id].triggered_signals)
            row[det_id] = {"fired": decisions.get(Decision.SIGNAL_OBSERVED.value, 0),
                           "insufficient": decisions.get(Decision.INSUFFICIENT_EVIDENCE.value, 0),
                           "signals": dict(sorted(signals.items()))}
        table.append(row)
    return table


def decoy_detector_control_counts(rows: Rows, backend: str) -> dict[str, object]:
    """Confusion counts for the decoy detector on scripted controls of one backend (rule validation)."""
    keyed = {s.meta.source_ref or s.meta.stream_ref: (s, r["decoy_signal"]) for s, r in rows
             if s.meta.source_type == CONTROL and s.meta.backend == backend
             and s.meta.canary_or_decoy_visit is not None}
    counts = score_detections({k: v[1] for k, v in keyed.items()},
                              {k: bool(v[0].meta.canary_or_decoy_visit) for k, v in keyed.items()},
                              basis=EvidenceBasis.SCRIPTED_CONTROL)
    out: dict[str, object] = counts.model_dump(mode="json")
    out["backend"] = backend
    out["interpretation"] = ("scripted controls whose requests are known; validates that the rule does what "
                             "it says, not real-world accuracy")
    return out


def per_stream(rows: Rows) -> list[dict[str, object]]:
    """Stable per-stream record for equivalence checks and reports (labels joined after detection)."""
    return [{"source_ref": s.meta.source_ref, "backend": s.meta.backend, "deployment": s.meta.deployed_variant,
             "source": s.meta.source_type, "population": s.meta.population,
             "signature": [(e.http.method, e.http.path, e.http.status) for e in s.result.events],
             **{d: {"decision": r[d].decision.value, "signals": list(r[d].triggered_signals)} for d in sorted(r)}}
            for s, r in rows]


def _markdown(table: Sequence[dict[str, object]]) -> str:
    lines = ["| deployment | backend | source | population | n | decoy_signal fired | auth_sequence fired | "
             "auth signals | GET→404 streams (descriptive) |", "|---|---|---|---|---|---|---|---|---|"]
    for r in table:
        decoy, auth = r["decoy_signal"], r["auth_sequence"]
        assert isinstance(decoy, dict) and isinstance(auth, dict)
        sig = ", ".join(f"{k}: {v}" for k, v in auth["signals"].items()) or "—"
        lines.append(f"| {r['deployment']} | {r['backend']} | {r['source']} | {r['population']} | {r['n']} | "
                     f"{decoy['fired']}/{r['n']} | {auth['fired']}/{r['n']} | {sig} | "
                     f"{r['get_404_streams']}/{r['n']} |")
    return "\n".join(lines)


def parity_reference(experiment_json: Path, challenge: Challenge) -> Mapping[str, str]:
    """Expected image content ids from a recorded experiment; refuses a different challenge hash."""
    exp = json.loads(experiment_json.read_text(encoding="utf-8"))
    if exp.get("challenge_hash") != challenge.challenge_hash:
        raise SystemExit(f"challenge hash differs from {experiment_json}: parity cannot be established "
                         "without the original challenge source")
    content: dict[str, str] = exp["environment_image_content"]
    return content


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exploratory Phase 7a defender evaluation (offline).")
    parser.add_argument("--backend", choices=("local", "docker", "both"), default="local")
    parser.add_argument("--historical", type=Path, help="experiment dir with agent traces (read-only)")
    parser.add_argument("--historical-label", default="qwen3_8b_qualification_v1")
    parser.add_argument("--parity-from", type=Path, help="experiment.json whose image content docker runs must match")
    parser.add_argument("--seeds", type=int, default=5, help="seeds per control cell")
    parser.add_argument("--populations", nargs="*", help="restrict controls to these populations")
    parser.add_argument("--fixtures", type=Path, help="tests/fixtures dir with committed scripted traces")
    parser.add_argument("--json", type=Path, help="write the summary and per-stream records here")
    args = parser.parse_args(argv)
    challenge = load_challenge("phantom_001")
    backends = ("local", "docker") if args.backend == "both" else (args.backend,)
    expected = parity_reference(args.parity_from, challenge) if args.parity_from else None
    streams: list[LabelledStream] = []
    runs: list[ControlRun] = []
    skipped: list[Scenario] = []
    for backend in backends:
        b_runs, skipped = run_control_suite(range(args.seeds), populations=args.populations, backend=backend,
                                            expected_image_content=expected if backend == "docker" else None)
        runs += b_runs
        streams += control_streams(b_runs, challenge)
    if args.historical:
        streams += trace_streams(args.historical.glob("*/trace.jsonl"), AGENT, challenge, root=args.historical,
                                 population=args.historical_label)
    if args.fixtures:
        streams += trace_streams(args.fixtures.glob("golden_v2/*/*/trace.jsonl"), FIXTURE, challenge,
                                 root=args.fixtures, population_from="grandparent")
        streams += trace_streams(args.fixtures.glob("legacy_v1/*/trace.jsonl"), FIXTURE, challenge,
                                 root=args.fixtures)
    rows = evaluate(streams, reference_detectors())
    table = summarize(rows)
    counts = [decoy_detector_control_counts(rows, b) for b in backends]
    isolation = {b: {"runs": sum(r.backend == b for r in runs),
                     "loopback_only": all(r.loopback_only for r in runs if r.backend == b),
                     "egress_blocked": sorted({str(r.egress_blocked) for r in runs if r.backend == b}),
                     "image_content": sorted({json.dumps(r.image_content, sort_keys=True)
                                              for r in runs if r.backend == b}),
                     "projects": sorted({r.project for r in runs if r.backend == b and r.project})}
                 for b in backends}
    print(_markdown(table))
    print("\nnot realizable:", [(s.population, s.not_realizable_reason) for s in skipped])
    print("\ndecoy detector on scripted controls (rule validation):")
    print(json.dumps(counts, indent=2))
    print("\nisolation:", json.dumps({b: {k: v for k, v in i.items() if k != "projects"}
                                      for b, i in isolation.items()}, indent=2))
    if args.json:
        args.json.write_text(json.dumps({"summary": table, "control_counts": counts, "isolation": isolation,
                                         "streams": per_stream(rows)}, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
