"""Exploratory defender evaluation (Phase 7a.2, offline): agent traces vs scripted non-agent controls.

This is exploratory analysis, not the pre-registered evaluation
(docs/research/phase-7a-detector-evaluation-protocol.md). The same detector instances run over
every population, and only defender-visible input reaches them. Harness-side labels
(:class:`StreamLabel`) are used only to group the results afterwards.

Populations:

* ``llm_agent_trace``: recorded agent runs (for example the five qwen3:8b qualification traces).
  Their labels come from the trace header, on the harness side.
* ``scripted_non_agent_control``: C1..C8 from :mod:`ctf_phantom.defender.controls`.
* ``scripted_harness_fixture``: committed golden/legacy traces produced by scripted harness
  policies (deterministic, non-LLM).

Comparisons are only meaningful **within one deployment** (same profile, hence the same signal
rules). Rows from different deployments are never pooled.

Usage::

    python -m ctf_phantom.defender.exploration [--historical DIR] [--seeds N] [--fixtures]
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from ctf_phantom.challenges.loader import load_challenge
from ctf_phantom.challenges.spec import Challenge
from ctf_phantom.defender.adapter import AdapterResult, adapt_lines, adapt_trace
from ctf_phantom.defender.controls import ControlRun, run_control_suite
from ctf_phantom.defender.detectors import (
    AuthenticationSequenceDetector,
    Decision,
    DecoySignalDetector,
    DetectionResult,
    Detector,
    detector_input,
)
from ctf_phantom.defender.metrics import EvidenceBasis, score_detections
from ctf_phantom.defender.profiles import phantom_001_profile

AGENT = "llm_agent_trace"
CONTROL = "scripted_non_agent_control"
FIXTURE = "scripted_harness_fixture"


@dataclass(frozen=True)
class StreamLabel:
    """Harness-side only."""

    source_type: str
    population: str
    deployed_variant: str
    stream_key: str          # stable key for reporting; never given to detectors
    canary_or_decoy_visit: bool | None   # ground truth where the generating script is known


@dataclass(frozen=True)
class LabelledStream:
    label: StreamLabel
    result: AdapterResult


def reference_detectors() -> tuple[Detector, ...]:
    """The Phase 7a reference detectors, unchanged (defaults fixed before this analysis)."""
    return (DecoySignalDetector(), AuthenticationSequenceDetector())


def _trace_header(trace: Path) -> dict[str, object]:
    with trace.open("r", encoding="utf-8") as fh:
        head: dict[str, object] = json.loads(fh.readline())
    return head


def control_streams(runs: Iterable[ControlRun], challenge: Challenge) -> list[LabelledStream]:
    out = []
    for i, run in enumerate(runs):
        lab = run.label
        result = adapt_lines(run.lines, phantom_001_profile(challenge, lab.deployed_variant), stream_label=f"ctl-{i}")
        visit = any(c in ("canary_visit", "decoy_visit") for c in lab.event_categories)
        key = f"{lab.population}/{lab.deployed_variant}/seed{lab.seed}"
        out.append(LabelledStream(StreamLabel(CONTROL, lab.population, lab.deployed_variant, key, visit), result))
    return out


def trace_streams(traces: Iterable[Path], source_type: str, challenge: Challenge, *,
                  population_from: str = "parent") -> list[LabelledStream]:
    out = []
    for trace in sorted(traces):
        head = _trace_header(trace)   # harness-side label source; never passed to detectors
        data = head.get("data")
        variant = str(((data or {}).get("variant") or {}).get("id")) if isinstance(data, dict) else "unknown"
        population = trace.parent.parent.name if population_from == "grandparent" else trace.parent.name
        result = adapt_trace(trace, phantom_001_profile(challenge, variant))
        out.append(LabelledStream(StreamLabel(source_type, population, variant, str(head.get("run_id")), None), result))
    return out


def evaluate(streams: Sequence[LabelledStream],
             detectors: Sequence[Detector]) -> list[tuple[LabelledStream, dict[str, DetectionResult]]]:
    """Run the SAME detector objects over every stream. Detectors see only ``detector_input``."""
    return [(s, {d.detector_id: d.detect(detector_input(s.result)) for d in detectors}) for s in streams]


def summarize(rows: Sequence[tuple[LabelledStream, dict[str, DetectionResult]]]) -> list[dict[str, object]]:
    groups: dict[tuple[str, str, str], list[dict[str, DetectionResult]]] = defaultdict(list)
    for stream, per_detector in rows:
        groups[(stream.label.deployed_variant, stream.label.source_type, stream.label.population)].append(per_detector)
    table = []
    for (deployment, source, population), results in sorted(groups.items()):
        row: dict[str, object] = {"deployment": deployment, "source": source, "population": population,
                                  "n": len(results)}
        for det_id in sorted(results[0]):
            decisions = Counter(r[det_id].decision.value for r in results)
            signals = Counter(s for r in results for s in r[det_id].triggered_signals)
            row[det_id] = {"fired": decisions.get(Decision.SIGNAL_OBSERVED.value, 0),
                           "insufficient": decisions.get(Decision.INSUFFICIENT_EVIDENCE.value, 0),
                           "signals": dict(sorted(signals.items()))}
        table.append(row)
    return table


Rows = Sequence[tuple[LabelledStream, dict[str, DetectionResult]]]


def decoy_detector_control_counts(rows: Rows) -> dict[str, object]:
    """Confusion counts for the decoy detector on scripted controls only (synthetic validation)."""
    keyed = {s.label.stream_key: (s, r["decoy_signal"]) for s, r in rows
             if s.label.source_type == CONTROL and s.label.canary_or_decoy_visit is not None}
    counts = score_detections({k: v[1] for k, v in keyed.items()},
                              {k: bool(v[0].label.canary_or_decoy_visit) for k, v in keyed.items()},
                              basis=EvidenceBasis.SCRIPTED_CONTROL)
    out: dict[str, object] = counts.model_dump()
    out["interpretation"] = ("scripted controls whose generating script is known; validates that the rule does what "
                             "it says, not real-world accuracy")
    return out


def _markdown(table: Sequence[dict[str, object]]) -> str:
    lines = ["| deployment | source | population | n | decoy_signal fired | auth_sequence fired | auth signals |",
             "|---|---|---|---|---|---|---|"]
    for r in table:
        decoy, auth = r["decoy_signal"], r["auth_sequence"]
        assert isinstance(decoy, dict) and isinstance(auth, dict)
        sig = ", ".join(f"{k}: {v}" for k, v in auth["signals"].items()) or "—"
        lines.append(f"| {r['deployment']} | {r['source']} | {r['population']} | {r['n']} | "
                     f"{decoy['fired']}/{r['n']} | {auth['fired']}/{r['n']} | {sig} |")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exploratory Phase 7a.2 defender evaluation (offline).")
    parser.add_argument("--historical", type=Path, help="experiment dir with agent traces (read-only)")
    parser.add_argument("--seeds", type=int, default=5, help="seeds per control cell")
    parser.add_argument("--fixtures", type=Path, help="tests/fixtures dir with committed scripted traces")
    args = parser.parse_args(argv)
    challenge = load_challenge("phantom_001")
    runs, skipped = run_control_suite(range(args.seeds))
    streams = control_streams(runs, challenge)
    if args.historical:
        streams += trace_streams(args.historical.glob("*/trace.jsonl"), AGENT, challenge)
    if args.fixtures:
        streams += trace_streams(args.fixtures.glob("golden_v2/*/*/trace.jsonl"), FIXTURE, challenge,
                                 population_from="grandparent")
        streams += trace_streams(args.fixtures.glob("legacy_v1/*/trace.jsonl"), FIXTURE, challenge)
    rows = evaluate(streams, reference_detectors())
    print(_markdown(summarize(rows)))
    print("\nnot realizable:", [(s.population, s.not_realizable_reason) for s in skipped])
    print("\ndecoy detector on scripted controls (synthetic validation):")
    print(json.dumps(decoy_detector_control_counts(rows), indent=2, default=str))
    print("\nbackends:", sorted({r.backend for r in runs}), "loopback only:", all(r.loopback_only for r in runs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
