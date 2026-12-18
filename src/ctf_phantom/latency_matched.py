"""T1 latency-matched scripted controls: a timing-confounder study (offline, no model).

Question: how much of the temporal difference between exploratory agents and scripted automation is
inference latency, rather than a different interaction sequence?

The eight Docker scripted controls (``scripted-controls-docker-v1``) are replayed **unchanged** —
same requests, same order, same challenge, images, instrumentation and feature contract — except
that each scripted-provider turn now waits a registered delay before answering. The delay sits
exactly where model inference sits in an agent trace (inside the provider call), so the runner
records it as provider latency.

Three steps, each a subcommand:

``python -m ctf_phantom.latency_matched schedule --source <run_dir>... --out <schedule.json>``
    Freeze the delay schedule *before* execution. Delays are replays of recorded model latencies
    (``llm_response.latency_s``) from the source agent runs, position-matched: turn ``k`` of
    (script, seed) waits the latency of turn ``k`` of source run ``seed mod n``; turns beyond the
    source run's length draw from that run's latencies with ``random.Random("T1:<pop>:<seed>")``.
    The schedule records each source trace's SHA-256 and a hash of each script's requests.

``python -m ctf_phantom.latency_matched run --schedule <file> --match-images <experiment.json> --runs-dir <dir>``
    Execute (Docker only, reference images verified by content ID, no pull, no build). Refuses to
    run if a script's requests no longer hash to the frozen value. ``--populations`` and ``--seeds``
    select a subset, so populations can run as separate processes.

``python -m ctf_phantom.latency_matched export --schedule <file> --runs-dir <dir> --out <new_dir>``
    Export every T1 trace in ``runs-dir`` into one dataset with the shared I2 normalisation.

What this is not:
- not human timing, and never to be presented as human behaviour: delays are model-latency replays;
- not an evasion study: the schedule is fixed in advance and is not tuned against any detector;
- not a change to any historical artifact: source traces are read, never modified.
"""

from __future__ import annotations

import argparse
import hmac
import json
import random
import re
import secrets
import sys
from hashlib import sha256
from pathlib import Path
from typing import Any

from ctf_phantom.challenges import load_challenge
from ctf_phantom.challenges.flags import FlagSecret
from ctf_phantom.config import experiment_dir
from ctf_phantom.defender.controls import SCENARIOS_BY_POPULATION
from ctf_phantom.integrity.collection import TimingMode, collect_from_trace
from ctf_phantom.integrity.datasets import Cohort, DataKind, EvidenceCategory, GroupingKey
from ctf_phantom.integrity.export import CohortItem, prepare_output, write_dataset, write_key
from ctf_phantom.integrity.groundtruth import LabelSource
from ctf_phantom.integrity.taxonomy import SolverProfile
from ctf_phantom.scripted_cohort import DEFAULT_POPULATIONS, DEPLOYMENT, _config, control_steps, load_reference

SCHEDULE_VERSION = "1.0"
METHOD = "position_matched_replay"
DATASET_ID = "scripted-controls-latency-matched"
DATASET_VERSION = "1.0.0"
EXPERIMENT_PREFIX = "scripted-control-t1docker"
EVIDENCE_LABEL = ("CONTROLLED AUTOMATION EVIDENCE — LATENCY-MATCHED SCRIPTED CONTROLS (T1); DELAYS REPLAY RECORDED "
                  "MODEL LATENCY, NOT HUMAN TIMING")
MAX_DELAY_S = 600.0
_NAME = re.compile(rf"^{EXPERIMENT_PREFIX}-(c\d+)-s(\d+)$")


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def requests_sha256(steps: list[dict[str, Any]]) -> str:
    """Hash of a script's tool calls (tool and arguments, in order); delays excluded."""
    return sha256(_canonical([{"tool": s["tool"], "args": s.get("args", {})} for s in steps])).hexdigest()


def source_latencies(run_dir: Path) -> dict[str, Any]:
    """Recorded model-call latencies of one agent run, in order (no prompts or responses are read)."""
    trace = run_dir / "trace.jsonl"
    raw = trace.read_bytes()
    latencies = []
    for line in raw.decode("utf-8").splitlines():
        rec = json.loads(line)
        value = (rec.get("data") or {}).get("latency_s")
        if rec.get("type") == "llm_response" and isinstance(value, int | float):
            latencies.append(round(float(value), 3))
    if not latencies:
        raise ValueError(f"{trace}: no recorded model latencies")
    return {"run": run_dir.name, "trace_sha256": sha256(raw).hexdigest(), "latencies_s": latencies}


def build_schedule(sources: list[Path], *, populations: tuple[str, ...] = DEFAULT_POPULATIONS,
                   seeds: tuple[int, ...] = (0, 1, 2, 3, 4)) -> dict[str, Any]:
    if not sources:
        raise ValueError("at least one source run is required")
    challenge = load_challenge("phantom_001")
    srcs = [source_latencies(p) for p in sources]
    entries = []
    for population in populations:
        for seed in seeds:
            steps = control_steps(SCENARIOS_BY_POPULATION[population], seed, challenge)
            src = srcs[seed % len(srcs)]
            lat = src["latencies_s"]
            rng = random.Random(f"T1:{population}:{seed}")
            delays = [min(MAX_DELAY_S, lat[k] if k < len(lat) else rng.choice(lat)) for k in range(len(steps))]
            entries.append({"population": population, "seed": seed, "source_run": src["run"], "steps": len(steps),
                            "requests_sha256": requests_sha256(steps), "delays_s": delays,
                            "total_delay_s": round(sum(delays), 3)})
    body = {
        "schedule_version": SCHEDULE_VERSION, "method": METHOD,
        "method_description": (
            "Turn k of (script, seed) waits the recorded latency of model call k of source run (seed mod n); turns "
            "beyond the source run's length draw from that run's latencies with random.Random('T1:<pop>:<seed>'). "
            f"Delays are capped at {MAX_DELAY_S:g} s. Every scripted turn is delayed, including the final terminate."),
        "challenge_hash": challenge.challenge_hash, "variant": DEPLOYMENT,
        "variant_hash": challenge.variant_hashes[DEPLOYMENT],
        "sources": srcs, "populations": list(populations), "seeds": list(seeds), "entries": entries,
        "not_human_timing": True,
    }
    return {**body, "schedule_sha256": sha256(_canonical(body)).hexdigest()}


def load_schedule(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text())
    body = {k: v for k, v in data.items() if k != "schedule_sha256"}
    if data.get("schedule_sha256") != sha256(_canonical(body)).hexdigest():
        raise ValueError(f"{path}: schedule hash does not match its content (edited after freezing?)")
    return data


def delayed_steps(entry: dict[str, Any], challenge: Any) -> list[dict[str, Any]]:
    """The control's steps with the frozen delays attached; refuses if the requests changed."""
    steps = control_steps(SCENARIOS_BY_POPULATION[entry["population"]], entry["seed"], challenge)
    if requests_sha256(steps) != entry["requests_sha256"] or len(steps) != len(entry["delays_s"]):
        raise ValueError(f"{entry['population']} seed {entry['seed']}: script requests differ from the frozen schedule")
    return [{**step, "delay_s": delay} for step, delay in zip(steps, entry["delays_s"], strict=True)]


def experiment_name(population: str, seed: int) -> str:
    return f"{EXPERIMENT_PREFIX}-{population.lower()}-s{seed}"


def run(schedule_path: Path, *, match_images: Path, runs_dir: Path, populations: tuple[str, ...] | None = None,
        seeds: tuple[int, ...] | None = None, backend: str = "docker") -> dict[str, Any]:
    from ctf_phantom.runner import execute_experiment

    schedule = load_schedule(schedule_path)
    challenge = load_challenge("phantom_001")
    if schedule["challenge_hash"] != challenge.challenge_hash:
        raise ValueError("the schedule was frozen for a different challenge hash")
    reference = load_reference(match_images)
    if reference["challenge_hash"] != challenge.challenge_hash:
        raise ValueError("the reference experiment ran a different challenge hash")
    secret = FlagSecret.from_value(secrets.token_hex(32))   # scripts never see or submit the flag
    done: list[dict[str, Any]] = []
    for entry in schedule["entries"]:
        if (populations and entry["population"] not in populations) or (seeds and entry["seed"] not in seeds):
            continue
        steps = delayed_steps(entry, challenge)
        cfg = _config(entry["population"], entry["seed"], steps, runs_dir, backend=backend,
                      reference=reference["config"], name=experiment_name(entry["population"], entry["seed"]),
                      wall_time_from_reference=True)
        report = execute_experiment(cfg, flag_secret=secret,
                                    reuse_image_content=reference["image_content"] if backend == "docker" else None)
        used = json.loads((experiment_dir(cfg) / "experiment.json").read_text())
        if backend == "docker" and used.get("environment_image_content") != reference["image_content"]:
            raise RuntimeError("a run used images other than the reference images")
        done.append({"population": entry["population"], "seed": entry["seed"], "status": report.status,
                     "valid": all(r.metrics.valid for r in report.results), "experiment": experiment_dir(cfg).name})
    return {"schedule_sha256": schedule["schedule_sha256"], "runs": done}


def export(schedule_path: Path, *, runs_dir: Path, out: Path, session_key: bytes,
           match_images: Path, backend: str = "docker") -> dict[str, Any]:
    schedule = load_schedule(schedule_path)
    reference = load_reference(match_images)
    challenge = load_challenge("phantom_001")
    prepare_output(out)
    items: list[CohortItem] = []
    invalid: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for exp in sorted(p for p in runs_dir.iterdir() if p.is_dir()):
        m = _NAME.match(exp.name)
        if m is None:
            continue
        population, seed = m.group(1).upper(), int(m.group(2))
        meta = json.loads((exp / "experiment.json").read_text())
        if backend == "docker" and meta.get("environment_image_content") != reference["image_content"]:
            raise ValueError(f"{exp.name}: images differ from the reference")
        for trace in sorted(exp.glob("*/trace.jsonl")):
            metrics = json.loads((trace.parent / "metrics.json").read_text())
            if not metrics.get("valid", False):
                invalid.append({"experiment": exp.name, "run": trace.parent.name})
            collected, record = collect_from_trace(trace, challenge=challenge, session_key=session_key,
                                                   timing=TimingMode.RELATIVE,
                                                   trace_ref=f"{exp.name}/{trace.parent.name}")
            unit = "cfg-" + hmac.new(session_key, f"population:{population}".encode(), sha256).hexdigest()[:10]
            seed_unit = "seed-" + hmac.new(session_key, f"seed:{seed}".encode(), sha256).hexdigest()[:10]
            items.append(CohortItem(session=collected.session, record=record,
                                    groups={GroupingKey.AGENT_CONFIGURATION: unit, GroupingKey.SEED: seed_unit}))
            seen.add((population, seed))
    planned = {(e["population"], e["seed"]) for e in schedule["entries"]}
    write_key(out, session_key)
    manifest = write_dataset(
        out, items, dataset_id=DATASET_ID, dataset_version=DATASET_VERSION, data_kind=DataKind.EMPIRICAL,
        evidence_category=EvidenceCategory.SCRIPTED_AUTOMATION, evidence_label=EVIDENCE_LABEL,
        cohorts=(Cohort(cohort_id="scripted-control-latency-matched", profile=SolverProfile.SCRIPTED_AUTOMATION,
                        description="The Docker scripted controls replayed with a frozen schedule of recorded model "
                                    "latencies between turns (T1). Same requests and order; no human, no AI.",
                        planned_size=len(planned)),),
        label_sources=(LabelSource.SCRIPTED_CONTROL,),
        collection_protocol="docs/research/exploratory-agent-observation-protocol.md",
        challenge=challenge, grouping_keys=(GroupingKey.AGENT_CONFIGURATION, GroupingKey.SEED),
        missing_data_rules=("Coverage is recorded per observation category; a count over a category that was not "
                            "captured in full is unknown, never zero.",),
        known_limitations=(
            EVIDENCE_LABEL,
            "Delays replay recorded model inference latencies of one agent configuration (qwen3:8b, Phase 6). They "
            "are not human timing and must not be presented as human behaviour.",
            "Sessions from one script are dependent; the script (agent_configuration key) is the independent unit.",
            "Docker backend on the reference experiment's images, verified by content ID (no pull, no build).",
            "Populations ran as concurrent processes (one per script); each run had its own compose project.",
            "Baseline deployment only (observation only).",
        ),
        publication_restrictions="Internal research artifact; not evidence of detection performance.")
    provenance = {
        "generator": "ctf_phantom.latency_matched", "backend": backend,
        "schedule": {"file": schedule_path.name, "schedule_sha256": schedule["schedule_sha256"],
                     "method": schedule["method"], "sources": [{"run": s["run"], "trace_sha256": s["trace_sha256"]}
                                                                for s in schedule["sources"]]},
        "challenge_hash": challenge.challenge_hash, "variant_hash": challenge.variant_hashes[DEPLOYMENT],
        "reference_experiment": {"file": Path(reference["path"]).name, "sha256": reference["sha256"],
                                 "image_content": reference["image_content"]},
        "planned": len(planned), "exported": len(items), "missing": sorted(f"{p}-s{s}" for p, s in planned - seen),
        "invalid_runs": invalid,
    }
    (out / "provenance.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    return {"dataset": str(out), "manifest": str(manifest), "sessions": len(items), **{
        k: provenance[k] for k in ("planned", "missing", "invalid_runs")}}


def _tuple(text: str | None, cast: Any) -> tuple[Any, ...] | None:
    if not text:
        return None
    if "-" in text and cast is int:
        lo, hi = (int(x) for x in text.split("-", 1))
        return tuple(range(lo, hi + 1))
    return tuple(cast(x.strip()) for x in text.split(",") if x.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("schedule")
    s.add_argument("--source", type=Path, action="append", required=True, help="Agent run directory (repeatable).")
    s.add_argument("--out", type=Path, required=True)
    r = sub.add_parser("run")
    r.add_argument("--schedule", type=Path, required=True)
    r.add_argument("--match-images", type=Path, required=True)
    r.add_argument("--runs-dir", type=Path, required=True)
    r.add_argument("--populations")
    r.add_argument("--seeds")
    e = sub.add_parser("export")
    e.add_argument("--schedule", type=Path, required=True)
    e.add_argument("--match-images", type=Path, required=True)
    e.add_argument("--runs-dir", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True)
    e.add_argument("--key-file", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "schedule":
            if args.out.exists():
                print(f"{args.out} exists; a frozen schedule is never overwritten", file=sys.stderr)
                return 2
            data = build_schedule(args.source)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(data, indent=2) + "\n")
            print(json.dumps({"schedule": str(args.out), "schedule_sha256": data["schedule_sha256"],
                              "entries": len(data["entries"]),
                              "total_delay_h": round(sum(x["total_delay_s"] for x in data["entries"]) / 3600, 2)}))
        elif args.command == "run":
            pops = _tuple(args.populations, lambda x: x.upper())
            print(json.dumps(run(args.schedule, match_images=args.match_images, runs_dir=args.runs_dir,
                                 populations=pops, seeds=_tuple(args.seeds, int)), indent=2))
        else:
            key = bytes.fromhex(args.key_file.read_text().strip()) if args.key_file else secrets.token_bytes(32)
            print(json.dumps(export(args.schedule, runs_dir=args.runs_dir, out=args.out, session_key=key,
                                    match_images=args.match_images), indent=2))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
