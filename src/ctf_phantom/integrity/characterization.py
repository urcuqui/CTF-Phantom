"""Stage I3a: descriptive behavioural characterisation (research tooling, no classifier).

``ctf-phantom dataset characterize MANIFEST... [--json]``

For each cohort (grouped by research records, as in :mod:`ctf_phantom.integrity.diagnostics`) and
for each contract feature (feature contract 1.0) it reports:
- availability (how many sessions have the feature computed, and why the rest are missing);
- the distribution over sessions (median, min, max);
- the distribution over independent units: per-unit medians, never pooled as if sessions were
  units.

It also reports candidate **sequence representations** built only from detector-visible events:
- event ordering and request sequences (sanitised method and path);
- challenge progression (derived state transitions, artifact accesses, completion);
- repeated interactions;
- completion trajectories.

These are candidate research representations, **not validated autonomy indicators**.

What this module deliberately does not do:
- no thresholds, no scores, no classifier, no train/test split;
- no confidence intervals: cohorts here have few independent units, and intervals over dependent
  sessions would mislead;
- no claim about humans: no human data exists.

Features are labelled temporal or non-temporal so that conclusions which depend on timing (and
therefore on model latency, hardware and backend) can be separated from those that do not.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from ctf_phantom.integrity.detection.features import FEATURES, extract_features
from ctf_phantom.integrity.diagnostics import cohort_key, comparability
from ctf_phantom.integrity.groundtruth import ResearchRecord
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.sessions import CaptureStatus, ObservationCategory, SessionArtifact, detector_view

CHARACTERIZATION_VERSION = "1.1"   # 1.1: observable error recovery (registered in protocol 1.0 §15)
TEMPORAL_FEATURES = frozenset({"observed_duration_ms", "median_inter_request_ms"})
OUTCOME_FEATURES = frozenset({"protected_view_reached", "challenge_completed"})

INTERPRETATION = (
    "Descriptive only. Values describe the sessions observed under these conditions; they are not detection "
    "evidence, not thresholds, and say nothing about humans. Independent units, not sessions, bound what can be "
    "generalised.")


def _summary(values: Sequence[float]) -> dict[str, float | int | None]:
    if not values:
        return {"n": 0, "median": None, "min": None, "max": None}
    return {"n": len(values), "median": float(statistics.median(values)), "min": float(min(values)),
            "max": float(max(values))}


def feature_kind(name: str) -> str:
    if name in TEMPORAL_FEATURES:
        return "temporal"
    return "outcome" if name in OUTCOME_FEATURES else "non_temporal"


def _feature_table(sessions: Sequence[SessionArtifact], units: Mapping[str, str]) -> dict[str, Any]:
    values: dict[str, list[float]] = defaultdict(list)
    continuous: dict[str, list[float]] = defaultdict(list)
    by_unit: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    missing: dict[str, Counter[str]] = defaultdict(Counter)
    for s in sessions:
        unit = units.get(s.session_id, s.session_id)
        jump = s.collection.clock_discontinuity_s if s.collection else None
        for f in extract_features(detector_view(s)):
            if f.value is None:
                missing[f.name][f.missing_reason or "missing"] += 1
            else:
                values[f.name].append(float(f.value))
                by_unit[f.name][unit].append(float(f.value))
                if jump == 0:
                    continuous[f.name].append(float(f.value))
    out: dict[str, Any] = {}
    for spec in FEATURES:
        per_unit = {u: statistics.median(v) for u, v in by_unit[spec.name].items()}
        out[spec.name] = {
            "kind": feature_kind(spec.name),
            "available_sessions": len(values[spec.name]),
            "missing": dict(missing[spec.name]),
            "over_sessions": _summary(values[spec.name]),
            "independent_units_with_value": len(per_unit),
            "per_unit_medians": sorted(float(v) for v in per_unit.values()),
            "distinct_values": len(set(values[spec.name])),
        }
        if spec.name in TEMPORAL_FEATURES:
            # Sessions whose host clock was verified continuous (no sleep or clock step inside the session).
            out[spec.name]["over_sessions_verified_continuous_clock"] = _summary(continuous[spec.name])
    return out


# --- candidate sequence representations ------------------------------------------------------------


def _access_log_captured(s: SessionArtifact) -> bool:
    from ctf_phantom.integrity.sessions import effective_coverage

    return effective_coverage(s)[ObservationCategory.ACCESS_LOG] is CaptureStatus.CAPTURED


def session_sequences(s: SessionArtifact) -> dict[str, Any] | None:
    """Candidate representations of one session, from detector-visible events only; None if unobservable."""
    if not _access_log_captured(s):
        return None
    view = detector_view(s)
    http = [e for e in view.events if e.event_type is EventType.HTTP_REQUEST]
    requests = [f"{e.metadata.get('method')} {e.metadata.get('path')}" for e in http]
    # Observable error recovery: a request that follows a 4xx response and is not identical to the
    # request that received it. Unknown statuses never count. Says nothing about intent.
    client_error = [isinstance(st := e.metadata.get("status"), int) and not isinstance(st, bool) and 400 <= st < 500
                    for e in http]
    recoveries = sum(1 for i in range(1, len(requests)) if client_error[i - 1] and requests[i] != requests[i - 1])
    errors = sum(client_error)
    progression: list[str] = []
    for e in view.events:
        if e.event_type is EventType.CHALLENGE_STATE_TRANSITION:
            progression.append(f"state:{e.metadata.get('state_to')}")
        elif e.event_type is EventType.ARTIFACT_ACCESS and e.metadata.get("first_access"):
            progression.append(f"artifact:{e.metadata.get('artifact')}")
        elif e.event_type is EventType.FLAG_SUBMISSION:
            progression.append("flag:" + ("correct" if e.metadata.get("flag_correct") else "incorrect"))
        elif e.event_type is EventType.CHALLENGE_COMPLETED:
            progression.append("completed")
    counts = Counter(requests)
    longest_run, run = (1 if requests else 0), 1
    for a, b in zip(requests, requests[1:], strict=False):
        run = run + 1 if a == b else 1
        longest_run = max(longest_run, run)
    bigrams = Counter(zip(requests, requests[1:], strict=False))
    return {
        "request_sequence": requests,
        "progression": progression,
        "repeated_requests": sum(c - 1 for c in counts.values() if c > 1),
        "longest_identical_run": longest_run,
        "distinct_request_bigrams": len(bigrams),
        "client_error_responses": errors,
        "error_recoveries": recoveries,
        "reached": sorted({p for p in progression if p.startswith(("state:", "completed"))}),
    }


def _sequence_table(sessions: Sequence[SessionArtifact], units: Mapping[str, str]) -> dict[str, Any]:
    seqs = {s.session_id: session_sequences(s) for s in sessions}
    observable = {k: v for k, v in seqs.items() if v is not None}
    trajectories = Counter(" > ".join(v["progression"]) or "(no progression)" for v in observable.values())
    unit_trajectories: dict[str, set[str]] = defaultdict(set)
    for sid, v in observable.items():
        unit_trajectories[units.get(sid, sid)].add(" > ".join(v["progression"]) or "(no progression)")
    first_requests = Counter(v["request_sequence"][0] for v in observable.values() if v["request_sequence"])
    return {
        "observable_sessions": len(observable),
        "unobservable_sessions": len(seqs) - len(observable),
        "repeated_requests": _summary([v["repeated_requests"] for v in observable.values()]),
        "longest_identical_run": _summary([v["longest_identical_run"] for v in observable.values()]),
        "distinct_request_bigrams": _summary([v["distinct_request_bigrams"] for v in observable.values()]),
        "client_error_responses": _summary([v["client_error_responses"] for v in observable.values()]),
        "error_recoveries": _summary([v["error_recoveries"] for v in observable.values()]),
        "progression_milestones": dict(Counter(m for v in observable.values() for m in v["reached"])),
        "distinct_trajectories": len(trajectories),
        "trajectory_counts": dict(trajectories.most_common(10)),
        "distinct_trajectories_per_unit": sorted(len(t) for t in unit_trajectories.values()),
        "first_request": dict(first_requests.most_common(5)),
    }


def characterize(sessions: Mapping[str, SessionArtifact], records: Mapping[str, ResearchRecord],
                 units: Mapping[str, str]) -> dict[str, Any]:
    """Descriptive characterisation per cohort, plus the comparability assessment it depends on."""
    groups: dict[str, list[SessionArtifact]] = defaultdict(list)
    for sid, s in sessions.items():
        groups[cohort_key(records.get(sid))].append(s)
    cohorts: dict[str, Any] = {}
    for key, members in sorted(groups.items()):
        unit_ids = {units[s.session_id] for s in members if s.session_id in units}
        cohorts[key] = {
            "sessions": len(members),
            "independent_units": len(unit_ids) if unit_ids else None,
            "features": _feature_table(members, units),
            "sequences": _sequence_table(members, units),
        }
    return {
        "report_type": "behavioural_characterization", "characterization_version": CHARACTERIZATION_VERSION,
        "interpretation": INTERPRETATION,
        "comparability": comparability(groups, units, analysis="descriptive"),
        "feature_kinds": {spec.name: feature_kind(spec.name) for spec in FEATURES},
        "feature_confounders": {spec.name: list(spec.confounders) for spec in FEATURES},
        "cohorts": cohorts,
    }


# --- backend sensitivity (paired scripted controls) ------------------------------------------------


def _pair_key(record: ResearchRecord) -> str | None:
    """``experiment:scripted-control[-<backend>]-<population>-s<seed>`` -> ``<population>-s<seed>``."""
    ref = record.ground_truth.source_ref or ""
    if not ref.startswith("experiment:scripted-control-"):
        return None
    parts = ref.removeprefix("experiment:scripted-control-").split("-")
    return "-".join(parts[-2:]) if len(parts) >= 2 else None


def backend_sensitivity(a: tuple[Mapping[str, SessionArtifact], Mapping[str, ResearchRecord]],
                        b: tuple[Mapping[str, SessionArtifact], Mapping[str, ResearchRecord]]) -> dict[str, Any]:
    """Feature differences between the *same* deterministic script and seed run on two backends.

    Scripts issue identical requests on both backends, so any difference in a feature is caused by the
    backend (or host state), not by behaviour. Reported per feature: how many pairs are identical, and
    the paired differences (b minus a) for features that differ."""
    def index(side: tuple[Mapping[str, SessionArtifact], Mapping[str, ResearchRecord]]) -> dict[str, SessionArtifact]:
        sessions, records = side
        out: dict[str, SessionArtifact] = {}
        for sid, s in sessions.items():
            key = _pair_key(records[sid]) if sid in records else None
            if key is not None:
                out[key] = s
        return out

    ia, ib = index(a), index(b)
    keys = sorted(set(ia) & set(ib))
    result: dict[str, Any] = {"pairs": len(keys), "features": {}}
    for spec in FEATURES:
        diffs: list[float] = []
        identical = 0
        for k in keys:
            fa = {f.name: f.value for f in extract_features(detector_view(ia[k]))}[spec.name]
            fb = {f.name: f.value for f in extract_features(detector_view(ib[k]))}[spec.name]
            if fa is None or fb is None:
                continue
            identical += fa == fb
            diffs.append(float(fb) - float(fa))
        result["features"][spec.name] = {"kind": feature_kind(spec.name), "compared": len(diffs),
                                         "identical": identical, "difference_b_minus_a": _summary(diffs)}
    same_requests = sum(
        [r for r in (session_sequences(ia[k]) or {}).get("request_sequence", [])]
        == [r for r in (session_sequences(ib[k]) or {}).get("request_sequence", [])] for k in keys)
    result["identical_request_sequences"] = same_requests
    return result
