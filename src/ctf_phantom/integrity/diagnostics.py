"""Observation diagnostics: is a dataset comparable before any detector is evaluated?

Research tooling (``ctf-phantom dataset diagnose``). It reports, per cohort:
- supported and missing event categories;
- coverage (capture status per observation category), completeness and capture errors;
- timing specification and mode, collector (normalisation) version;
- collection provenance (mechanism, environment backend);
- feature availability and independent units.

It then gives a comparability verdict. A difference is a data-quality finding, never evidence about
a solver: the diagnostic does not interpret it.

:func:`parity_diff` compares two sessions that should record identical behaviour at three levels:
normalised events, the session artifact, and the detector view with its feature values. It is the
assertion behind the instrumentation-equivalence tests.

Fields excluded from parity, because they are documented as non-behavioural and may legitimately
differ between paths or runs:
- identifiers: ``session_id``, ``event_id``, ``experiment_id``;
- provenance: raw-line and raw-log hashes and references;
- collection details: ``collection.mechanism``, ``collection.environment_backend``;
- absolute times (``timestamp``, ``started_at``, ``ended_at``) and free-text ``notes``;
- the free-text detail after a missing-observation code.

Everything else, including every detector-visible field, must be equal.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import Any

from ctf_phantom.integrity.detection.features import FEATURE_NAMES, extract_features
from ctf_phantom.integrity.groundtruth import ResearchRecord
from ctf_phantom.integrity.sessions import (
    CaptureStatus,
    ObservationCategory,
    SessionArtifact,
    detector_view,
    effective_coverage,
    missing_code,
)
from ctf_phantom.integrity.taxonomy import SolverProfile

DIAGNOSTICS_VERSION = "1.0"

# Signature fields that must agree across cohorts for a comparison to be valid.
BLOCKING_FIELDS = ("coverage", "collector", "timing_spec", "timing_mode", "observation_mode", "challenge_condition",
                   "challenge")
# Fields that may differ; they are reported as comparability limitations.
LIMITATION_FIELDS = ("environment_backend", "mechanism")


def session_signature(session: SessionArtifact) -> dict[str, str]:
    """The instrumentation of one session, as comparable strings (research view only)."""
    cov = effective_coverage(session)
    c = session.collection
    return {
        "coverage": ",".join(f"{k.value}={cov[k].value}" for k in ObservationCategory),
        "collector": c.collector if c else f"legacy:{session.observation_source}",
        "timing_spec": c.timing_spec if c else "unspecified",
        "timing_mode": c.timing_mode if c else "unspecified",
        "observation_mode": session.observation_mode.value,
        "challenge_condition": session.challenge_condition or "unspecified",
        "challenge": f"{session.challenge_id} {session.challenge_version or ''}".strip(),
        "environment_backend": (c.environment_backend if c and c.environment_backend else "unspecified"),
        "mechanism": c.mechanism if c else "legacy",
    }


def cohort_key(record: ResearchRecord | None) -> str:
    if record is None:
        return "no_record"
    key = record.ground_truth.profile.value
    if record.ground_truth.profile is SolverProfile.AUTONOMOUS_AGENT:
        key += f"/{record.agent_cohort.value if record.agent_cohort else 'cohort_unspecified'}"
    return key


def _group_summary(sessions: list[SessionArtifact], units: Mapping[str, str]) -> dict[str, Any]:
    coverage: dict[str, Counter[str]] = defaultdict(Counter)
    signatures: dict[str, Counter[str]] = defaultdict(Counter)
    codes: Counter[str] = Counter()
    event_types: Counter[str] = Counter()
    availability: dict[str, Counter[str]] = {n: Counter() for n in FEATURE_NAMES}
    missing_reasons: dict[str, Counter[str]] = defaultdict(Counter)
    for s in sessions:
        for cat, status in effective_coverage(s).items():
            coverage[cat.value][status.value] += 1
        for k, v in session_signature(s).items():
            if k != "coverage":
                signatures[k][v] += 1
        codes.update(missing_code(m).value for m in s.missing_observations)
        event_types.update(e.event_type.value for e in s.events)
        for f in extract_features(detector_view(s)):
            availability[f.name]["computed" if f.value is not None else "missing"] += 1
            if f.value is None and f.missing_reason:
                missing_reasons[f.name][f.missing_reason] += 1
    unit_ids = {units[s.session_id] for s in sessions if s.session_id in units}
    return {
        "sessions": len(sessions),
        "independent_units": len(unit_ids) if unit_ids else None,
        "coverage": {k: dict(v) for k, v in sorted(coverage.items())},
        "capture_errors": dict(sorted(codes.items())),
        "data_completeness": dict(Counter(s.data_completeness.value for s in sessions)),
        "event_categories_present": dict(sorted(event_types.items())),
        "instrumentation": {k: dict(v) for k, v in sorted(signatures.items())},
        "feature_availability": {n: dict(c) for n, c in availability.items()},
        "feature_missing_reasons": {n: dict(c) for n, c in sorted(missing_reasons.items())},
    }


def comparability(groups: Mapping[str, list[SessionArtifact]]) -> dict[str, Any]:
    """Can these cohorts be compared? Blocking differences make the answer no."""
    blocking: list[str] = []
    limitations: list[str] = []
    real = {k: v for k, v in groups.items() if v}
    for field in BLOCKING_FIELDS + LIMITATION_FIELDS:
        values = {k: sorted({session_signature(s)[field] for s in v}) for k, v in real.items()}
        within = [k for k, vs in values.items() if len(vs) > 1]
        across = len({tuple(vs) for vs in values.values()}) > 1
        if not within and not across:
            continue
        message = f"{field} differs " + ("across cohorts" if across else "within a cohort") + f": {values}"
        (blocking if field in BLOCKING_FIELDS else limitations).append(message)
    status = "single_cohort" if len(real) < 2 else "not_comparable" if blocking else "comparable"
    if status == "comparable":
        limitations.append("instrumentation equivalence is necessary for a valid comparison; it is not evidence that "
                           "any feature separates solver profiles")
    return {"status": status, "blocking": blocking, "limitations": limitations}


def diagnose(sessions: Mapping[str, SessionArtifact], records: Mapping[str, ResearchRecord] | None = None,
             units: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Diagnostics per cohort (research view: uses research records to group, never to score)."""
    groups: dict[str, list[SessionArtifact]] = defaultdict(list)
    for sid, s in sessions.items():
        groups[cohort_key(records.get(sid)) if records is not None else "all"].append(s)
    return {
        "report_type": "observation_diagnostics", "diagnostics_version": DIAGNOSTICS_VERSION,
        "interpretation": "Data-quality and comparability report. Differences are not evidence about any solver.",
        "cohorts": {k: _group_summary(v, units or {}) for k, v in sorted(groups.items())},
        "comparability": comparability(groups),
    }


# --- parity ---------------------------------------------------------------------------------------


def _event_rows(session: SessionArtifact) -> list[tuple[Any, ...]]:
    return [(e.seq, e.event_type.value, e.source.value, sorted(e.metadata.items(), key=lambda kv: kv[0]))
            for e in session.events]


def _session_level(session: SessionArtifact) -> dict[str, Any]:
    return {
        "challenge": (session.challenge_id, session.challenge_version),
        "observation_mode": session.observation_mode.value, "condition": session.challenge_condition,
        "completion_status": session.completion_status.value,
        "data_completeness": session.data_completeness.value,
        "missing_codes": sorted(missing_code(m).value for m in session.missing_observations),
        "coverage": {k.value: v.value for k, v in effective_coverage(session).items()},
        "collector": session.collection.collector if session.collection else None,
        "timing": ((session.collection.timing_spec, session.collection.timing_mode) if session.collection else None),
    }


def _view_level(session: SessionArtifact) -> dict[str, Any]:
    view = detector_view(session)
    return {"observed_categories": view.observed_categories,
            "events": [(e.seq, e.event_type.value, e.t_offset_ms, sorted(e.metadata.items(), key=lambda kv: kv[0]))
                       for e in view.events]}


def _features(session: SessionArtifact) -> dict[str, Any]:
    return {f.name: (f.value, f.missing_reason) for f in extract_features(detector_view(session))}


def parity_diff(a: SessionArtifact, b: SessionArtifact) -> list[str]:
    """Differences between two sessions at three levels; empty means observationally equivalent."""
    out: list[str] = []
    ea, eb = _event_rows(a), _event_rows(b)
    if ea != eb:
        first = next((i for i, (x, y) in enumerate(zip(ea, eb, strict=False)) if x != y), min(len(ea), len(eb)))
        out.append(f"events: {len(ea)} vs {len(eb)} events; first difference at index {first}: "
                   f"{ea[first] if first < len(ea) else None} vs {eb[first] if first < len(eb) else None}")
    sa, sb = _session_level(a), _session_level(b)
    out += [f"session.{k}: {sa[k]!r} vs {sb[k]!r}" for k in sa if sa[k] != sb[k]]
    va, vb = _view_level(a), _view_level(b)
    out += [f"detector_view.{k} differs" for k in va if va[k] != vb[k]]
    fa, fb = _features(a), _features(b)
    out += [f"feature.{k}: {fa[k]!r} vs {fb[k]!r}" for k in fa if fa[k] != fb.get(k)]
    return out


def uncaptured(session: SessionArtifact) -> list[str]:
    """Categories whose zero counts would be unknown rather than absent."""
    return [k.value for k, v in effective_coverage(session).items() if v is not CaptureStatus.CAPTURED]
