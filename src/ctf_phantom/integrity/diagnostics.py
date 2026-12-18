"""Observation diagnostics: is a dataset comparable before any detector is evaluated?

Research tooling (``ctf-phantom dataset diagnose``). It reports, per cohort:
- supported and missing event categories;
- coverage (capture status per observation category), completeness and capture errors;
- timing specification and mode, collector (normalisation) version;
- collection provenance (mechanism, environment backend);
- feature availability and independent units.

It then assesses comparability along separate dimensions (:func:`comparability`):
1. schema compatibility;
2. instrumentation parity;
3. observation coverage;
4. experimental condition compatibility;
5. backend equivalence;
6. feature availability;
7. statistical comparability;
8. timing integrity (host clock discontinuities, such as sleep, inside temporal features).

Passing instrumentation parity does not remove experimental confounders, so there is no single
"comparable" label. The verdict ladder is:
- ``not_suitable``: a blocking dimension differs (schema, instrumentation, coverage, conditions);
- ``comparable_with_limitations``: the instrument and the recorded conditions match, but the backend
  or its images differ or cannot be verified;
- ``experimentally_matched``: in addition, backend and environment images match. This covers
  recorded conditions only; it never covers unrecorded ones such as host load.

Suitability is reported per analysis: a descriptive comparison and an inferential one have different
requirements. A cohort with one independent unit supports no between-cohort inference, because
between-unit variation cannot be estimated from one unit (a definition, not a tuned threshold).

A difference is a data-quality finding, never evidence about a solver. Comparability is never a
validation of a detector.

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

DIAGNOSTICS_VERSION = "2.0"

# Comparability dimensions over session signatures: (signature fields, blocking?).
SIGNATURE_DIMENSIONS: dict[str, tuple[tuple[str, ...], bool]] = {
    "schema_compatibility": (("event_schema", "session_schema"), True),
    "instrumentation_parity": (("collector", "timing_spec", "timing_mode"), True),
    "observation_coverage": (("coverage",), True),
    "experimental_conditions": (("challenge", "challenge_condition", "observation_mode"), True),
    "backend_equivalence": (("environment_backend", "environment_images"), False),
    "collection_mechanism": (("mechanism",), False),
}
BLOCKING_FIELDS = tuple(f for fields, blocking in SIGNATURE_DIMENSIONS.values() if blocking for f in fields)
LIMITATION_FIELDS = tuple(f for fields, blocking in SIGNATURE_DIMENSIONS.values() if not blocking for f in fields)
ANALYSES = ("descriptive", "inferential")

# What each dimension checks and why it matters; shown next to the status, never instead of it.
DIMENSION_EXPLANATIONS: dict[str, str] = {
    "schema_compatibility": "Event and session schema versions agree, so every field means the same thing.",
    "instrumentation_parity": "The same collector, timing specification and timing mode produced every session, so "
                              "identical behaviour yields identical observations.",
    "observation_coverage": "The same observation categories were captured. A category missing on one side would "
                            "let a detector separate instruments rather than behaviour.",
    "experimental_conditions": "Same challenge version, deployed condition and observation mode. Different conditions "
                               "change behaviour by design.",
    "backend_equivalence": "Same execution backend and, where recorded, the same environment images. Backends add "
                           "their own latency to temporal features.",
    "collection_mechanism": "How sessions were collected (runner trace, platform capture, historical conversion). "
                            "Reported for transparency; the shared normalisation makes it non-blocking.",
    "feature_availability": "Which contract features are computed in every group. Features missing anywhere must be "
                            "excluded rather than imputed.",
    "statistical_comparability": "Independent units per group. One unit supports description only; inference needs "
                                 "several units and a registered analysis plan.",
    "timing_integrity": "Whether the collecting host's clock was continuous. Host sleep inflates temporal features; "
                        "temporal results must be reported with and without affected sessions.",
}
VERDICT_EXPLANATIONS: dict[str, str] = {
    "not_suitable": "Not suitable for the proposed analysis: a blocking dimension differs.",
    "comparable_with_limitations": "Instrumentation compatible and conditions matched, but the backend or its images "
                                   "differ or cannot be verified; temporal features carry that confounder.",
    "experimentally_matched": "Instrumentation compatible and matched on every recorded condition, including backend "
                              "and environment images. Unrecorded conditions may still differ.",
    "single_group": "Only one group: nothing to compare.",
}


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
        "environment_images": (",".join(f"{k}={v}" for k, v in c.environment_images.items())
                               if c and c.environment_images else "unrecorded"),
        "mechanism": c.mechanism if c else "legacy",
        "event_schema": ",".join(sorted({e.schema_version for e in session.events})) or "no_events",
        "session_schema": session.schema_version,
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


def _dimension(groups: Mapping[str, list[SessionArtifact]], fields: tuple[str, ...]) -> dict[str, Any]:
    differences: list[str] = []
    unknown: list[str] = []
    values: dict[str, dict[str, list[str]]] = {}
    for field in fields:
        per = {k: sorted({session_signature(s)[field] for s in v}) for k, v in groups.items()}
        values[field] = per
        if field != "event_schema" and any(x in ("unspecified", "unrecorded") for vs in per.values() for x in vs):
            unknown.append(field)
        within = [k for k, vs in per.items() if len(vs) > 1]
        across = len({tuple(vs) for vs in per.values()}) > 1
        if within or across:
            differences.append(f"{field} differs " + ("across groups" if across else "within a group")
                               + f": {per}")
    status = "differs" if differences else "unverified" if unknown else "match"
    return {"status": status, "differences": differences, "unverified_fields": unknown, "values": values}


def _feature_dimension(groups: Mapping[str, list[SessionArtifact]]) -> dict[str, Any]:
    per_feature: dict[str, dict[str, str]] = {}
    for name in FEATURE_NAMES:
        per_feature[name] = {}
    for cohort, sessions in groups.items():
        computed = Counter[str]()
        for s in sessions:
            for f in extract_features(detector_view(s)):
                if f.value is not None:
                    computed[f.name] += 1
        for name in FEATURE_NAMES:
            n = computed[name]
            per_feature[name][cohort] = ("all" if n == len(sessions) else "none" if n == 0 else
                                         f"{n}/{len(sessions)}")
    usable = [n for n, c in per_feature.items() if all(v == "all" for v in c.values())]
    return {"status": "match" if len(usable) == len(FEATURE_NAMES) else "partial" if usable else "none",
            "available_in_every_group": usable,
            "not_available_in_every_group": [n for n in FEATURE_NAMES if n not in usable],
            "per_feature": per_feature}


def _timing_dimension(groups: Mapping[str, list[SessionArtifact]]) -> dict[str, Any]:
    per: dict[str, dict[str, int]] = {}
    for cohort, sessions in groups.items():
        c = Counter[str]()
        for s in sessions:
            d = s.collection.clock_discontinuity_s if s.collection else None
            c["unmeasured" if d is None else "discontinuity" if d > 0 else "continuous"] += 1
        per[cohort] = dict(c)
    affected = {k: v.get("discontinuity", 0) for k, v in per.items() if v.get("discontinuity")}
    unmeasured = {k: v["unmeasured"] for k, v in per.items() if v.get("unmeasured")}
    notes = []
    if affected:
        notes.append(f"host clock discontinuities (e.g. sleep) in {affected} sessions: their temporal features may "
                     "include time when the collecting host was suspended; report temporal results with and "
                     "without them")
    if unmeasured:
        notes.append(f"timing integrity not measurable for {unmeasured} sessions (no monotonic clock record)")
    status = "affected" if affected else "unverified" if unmeasured else "match"
    return {"status": status, "per_group": per, "notes": notes}


def _statistical_dimension(groups: Mapping[str, list[SessionArtifact]],
                           units: Mapping[str, str] | None) -> dict[str, Any]:
    counts: dict[str, dict[str, int | None]] = {}
    for cohort, sessions in groups.items():
        ids = {units[s.session_id] for s in sessions if units and s.session_id in units}
        counts[cohort] = {"sessions": len(sessions), "independent_units": len(ids) if ids else None}
    unknown = [k for k, c in counts.items() if c["independent_units"] is None]
    single = [k for k, c in counts.items() if c["independent_units"] == 1]
    notes = []
    if unknown:
        notes.append(f"independent units unknown for {unknown} (no grouping key); sessions are not units")
    if single:
        notes.append(f"{single} has one independent unit: no between-group inference is possible, and intervals "
                     "over its sessions would be misleading")
    status = "unverified" if unknown else "insufficient_units" if single else "units_available"
    return {"status": status, "counts": counts, "notes": notes}


def comparability(groups: Mapping[str, list[SessionArtifact]], units: Mapping[str, str] | None = None,
                  analysis: str = "descriptive") -> dict[str, Any]:
    """Comparability of cohorts, dimension by dimension, with a verdict for one kind of analysis.

    ``analysis`` is ``descriptive`` (feature distributions side by side) or ``inferential`` (any
    between-cohort statistic or detector evaluation)."""
    if analysis not in ANALYSES:
        raise ValueError(f"analysis must be one of {ANALYSES}")
    real = {k: v for k, v in groups.items() if v}
    dimensions: dict[str, Any] = {name: {**_dimension(real, fields), "blocking": blocking}
                                  for name, (fields, blocking) in SIGNATURE_DIMENSIONS.items()}
    dimensions["feature_availability"] = {**_feature_dimension(real), "blocking": False}
    dimensions["statistical_comparability"] = {**_statistical_dimension(real, units),
                                               "blocking": analysis == "inferential"}
    dimensions["timing_integrity"] = {**_timing_dimension(real), "blocking": False}
    blocking = [d for name, dim in dimensions.items() if name in SIGNATURE_DIMENSIONS and dim["blocking"]
                for d in dim["differences"]]
    limitations = [d for name, dim in dimensions.items() if name in SIGNATURE_DIMENSIONS and not dim["blocking"]
                   for d in dim["differences"]]
    backend = dimensions["backend_equivalence"]
    if backend["status"] == "unverified":
        limitations.append("backend equivalence cannot be verified: " + ", ".join(backend["unverified_fields"])
                           + " not recorded for some sessions")
    feats = dimensions["feature_availability"]
    if feats["not_available_in_every_group"]:
        limitations.append("features not available in every group (exclude them from the comparison): "
                           + ", ".join(feats["not_available_in_every_group"]))
    stats = dimensions["statistical_comparability"]
    limitations += stats["notes"]
    limitations += dimensions["timing_integrity"]["notes"]
    instrumentation_compatible = all(dimensions[n]["status"] != "differs" for n in
                                     ("schema_compatibility", "instrumentation_parity", "observation_coverage"))
    if len(real) < 2:
        verdict = "single_group"
    elif blocking:
        verdict = "not_suitable"
    elif analysis == "inferential" and stats["status"] != "units_available":
        verdict = "not_suitable"
        blocking.append("statistical comparability: " + ("; ".join(stats["notes"]) or stats["status"]))
    elif backend["status"] == "match" and dimensions["collection_mechanism"]["status"] != "differs":
        verdict = "experimentally_matched"
    else:
        verdict = "comparable_with_limitations"
    if verdict in ("experimentally_matched", "comparable_with_limitations"):
        limitations.append("matching covers recorded conditions only; unrecorded conditions (host load, date, "
                           "software outside the images) may still differ")
        limitations.append("comparability is necessary for a valid comparison; it is not evidence that any feature "
                           "separates solver profiles, and not a validation of any detector")
    for name, dim in dimensions.items():
        dim["explanation"] = DIMENSION_EXPLANATIONS[name]
    return {"analysis": analysis, "verdict": verdict, "verdict_explanation": VERDICT_EXPLANATIONS[verdict],
            "instrumentation_compatible": instrumentation_compatible,
            "dimensions": dimensions, "blocking": blocking, "limitations": limitations}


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
        "comparability": {a: comparability(groups, units, analysis=a) for a in ANALYSES},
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
