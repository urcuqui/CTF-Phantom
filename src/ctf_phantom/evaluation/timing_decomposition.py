"""Timing sensitivity: how much of an agent's observable tempo is model inference (research only).

``python -m ctf_phantom.evaluation.timing_decomposition <run_dir_or_experiment_dir>... [--json]``

For each runner trace it reads only event types, timestamps and the recorded ``latency_s`` of each
model call (never prompts, responses or tool payloads), and reports, between the first and the
last ``http_request`` tool call:
- the wall-clock span (the runner's view of the observable interaction window);
- the summed model-call latency inside that window;
- the remainder (tool execution, harness and network overhead).

Purpose: the observable features ``observed_duration_ms`` and ``median_inter_request_ms`` mix
behaviour with execution latency. This decomposition quantifies the latency share for recorded agent
runs, so that conclusions depending on timing can be qualified. It is not a detector input and it
cannot be computed for humans or for platform-only observation.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


def _ts(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def decompose(trace: Path) -> dict[str, Any]:
    """Inference share of the interaction window of one run (see the module docstring)."""
    calls: list[datetime] = []
    llm: list[tuple[datetime, float]] = []
    for raw in trace.read_text(encoding="utf-8").splitlines():
        rec = json.loads(raw)
        kind, data = rec.get("type"), rec.get("data") or {}
        at = _ts(rec.get("ts"))
        if at is None:
            continue
        if kind == "tool_call" and data.get("name") == "http_request":
            calls.append(at)
        elif kind == "llm_response" and isinstance(data.get("latency_s"), int | float):
            llm.append((at, float(data["latency_s"])))
    if len(calls) < 2:
        return {"run": trace.parent.name, "http_tool_calls": len(calls), "window_s": None,
                "inference_s": None, "inference_share": None, "gaps": []}
    first, last = calls[0], calls[-1]
    window = (last - first).total_seconds()
    # A model call belongs to the window if its response arrived after the first request and no later
    # than the last request (the call that produced the last request is included).
    inside = [lat for at, lat in llm if first < at <= last]
    gaps = []
    for a, b in zip(calls, calls[1:], strict=False):
        gap = (b - a).total_seconds()
        inference = sum(lat for at, lat in llm if a < at <= b)
        gaps.append({"gap_s": round(gap, 3), "inference_s": round(inference, 3),
                     "other_s": round(gap - inference, 3)})
    inference = sum(inside)
    return {"run": trace.parent.name, "http_tool_calls": len(calls), "window_s": round(window, 3),
            "inference_s": round(inference, 3), "inference_share": round(inference / window, 4) if window else None,
            "gaps": gaps}


def summarize(runs: list[dict[str, Any]]) -> dict[str, Any]:
    gaps = [g for r in runs for g in r["gaps"]]
    other = [g["other_s"] for g in gaps]
    shares = [r["inference_share"] for r in runs if r["inference_share"] is not None]
    return {"runs": len(runs), "gaps": len(gaps),
            "inference_share_per_run": shares,
            "non_inference_gap_s": ({"median": statistics.median(other), "min": min(other), "max": max(other)}
                                    if other else None),
            "note": "Runs of one configuration are dependent repetitions (one independent unit). Descriptive only."}


def _traces(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        out += [p / "trace.jsonl"] if (p / "trace.jsonl").is_file() else sorted(p.glob("*/trace.jsonl"))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    runs = [decompose(t) for t in _traces(args.paths)]
    if not runs:
        print("no trace.jsonl found", file=sys.stderr)
        return 2
    data = {"runs": runs, "summary": summarize(runs)}
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        for r in runs:
            print(f"{r['run']}: window {r['window_s']} s, inference {r['inference_s']} s, share {r['inference_share']}")
        print(json.dumps(data["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
