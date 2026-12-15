"""Behavioural Comparison Lab: descriptive comparison of solver populations (research tooling).

Framework-free data layer behind the Studio's Behavioural Comparison workspace. Every number shown
there is computed here, from the same functions the CLI uses
(:mod:`ctf_phantom.integrity.characterization`, :mod:`ctf_phantom.integrity.diagnostics`). The
client renders values; it computes nothing.

Ordinary view only:
- groups are datasets (one per population or agent configuration), never ground-truth labels;
- independent units come from the manifest's primary grouping key (pseudonymous ids);
- features come from the detector view (observable events only).

What it deliberately does not do:
- no thresholds, scores, classifiers, accuracy or false-positive rates;
- no intervals or tests: groups have few independent units;
- no causal reading of sequence alignment: an alignment shows where two recorded sequences agree
  and differ, nothing more.
"""

from __future__ import annotations

import difflib
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from ctf_phantom.integrity.characterization import _feature_table, _sequence_table, feature_kind, session_sequences
from ctf_phantom.integrity.datasets import DataKind, DatasetManifest, EvidenceCategory
from ctf_phantom.integrity.detection.features import FEATURE_CONTRACT_VERSION, FEATURES
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.sessions import SessionArtifact, detector_view
from ctf_phantom.integrity.taxonomy import SolverProfile

LAB_VERSION = "1.0"
MAX_ALIGN = 400

# Population descriptors shown with every dataset. Derived from manifest metadata (data kind,
# evidence category, cohort id) and the recorded collection backend; never from outcomes.
POPULATIONS: dict[str, str] = {
    "synthetic_fixture": "Synthetic fixture: generated for software tests, not research evidence.",
    "historical_scripted_controls": "Historical scripted controls (Phase 7a control runs, converted from their raw "
                                    "logs): a different collection mechanism from runner-collected datasets.",
    "scripted_controls_local": "Scripted controls via the runner, local backend.",
    "docker_scripted_controls": "Scripted controls via the runner, Docker backend on the reference images.",
    "latency_matched_scripted_controls": "Latency-matched scripted controls (T1): the Docker scripts replayed with "
                                         "recorded model latencies between turns. Not human timing.",
    "exploratory_agent": "Exploratory autonomous agent: controlled assignment, unqualified; completion not required.",
    "qualified_agent": "Qualified autonomous agent: passed the Phase 6 gates.",
    "human_participant": "Human participants.",
    "unspecified": "Population not declared by the manifest.",
}

INTERPRETATION_LIMITS = (
    "Exploratory behavioural differences are not verified autonomous-agent detection.",
    "Sessions of one configuration or script are dependent repetitions; the independent unit is the configuration.",
    "Temporal features are dominated by model inference latency, hardware and host state.",
    "No human participant data exists: nothing here bears on false positives for people.",
    "One challenge (Phantom-001, baseline). Differences may track model capability, tool compatibility, challenge "
    "familiarity, runtime configuration and script design rather than autonomy.",
)
NOT_JUSTIFIED = (
    "that any feature detects autonomous agents, or at what accuracy;",
    "any false-positive rate, for humans or anyone else;",
    "population-level generalisation from these configurations;",
    "that an observed difference is caused by autonomy rather than by a listed confounder.",
)


def population(manifest: DatasetManifest | None, sessions: Sequence[SessionArtifact]) -> str:
    if manifest is None:
        return "unspecified"
    synthetic = manifest.data_kind is DataKind.SYNTHETIC_FIXTURE
    if synthetic or manifest.evidence_category is EvidenceCategory.SYNTHETIC_FIXTURE:
        return "synthetic_fixture"
    category = manifest.evidence_category
    scripted = category is EvidenceCategory.SCRIPTED_AUTOMATION or any(
        c.profile is SolverProfile.SCRIPTED_AUTOMATION for c in manifest.cohorts)
    if manifest.data_kind is DataKind.HISTORICAL:
        return "historical_scripted_controls" if scripted else "unspecified"
    if scripted:
        if any(s.collection is None for s in sessions):
            return "historical_scripted_controls"
        if any(c.cohort_id == "scripted-control-latency-matched" for c in manifest.cohorts):
            return "latency_matched_scripted_controls"
        backends = {s.collection.environment_backend for s in sessions if s.collection}
        return "docker_scripted_controls" if backends == {"docker"} else "scripted_controls_local"
    if category is None:
        return "unspecified"
    return {EvidenceCategory.EXPLORATORY_AGENT: "exploratory_agent",
            EvidenceCategory.QUALIFIED_AGENT: "qualified_agent",
            EvidenceCategory.HUMAN_PARTICIPANT: "human_participant"}.get(category, "unspecified")


def _feature_rows(table: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, f in table.items():
        out[name] = {
            "kind": f["kind"], "available_sessions": f["available_sessions"], "missing": f["missing"],
            "over_sessions": f["over_sessions"], "per_unit_medians": f["per_unit_medians"],
            "independent_units_with_value": f["independent_units_with_value"],
            "over_sessions_verified_continuous_clock": f.get("over_sessions_verified_continuous_clock"),
        }
    return out


def group_features(sessions: Sequence[SessionArtifact], units: Mapping[str, str]) -> dict[str, Any]:
    """Feature distributions and sequence summaries of one dataset (over sessions and over units)."""
    table = _feature_table(sessions, units)
    return {"features": _feature_rows(table), "sequences": _sequence_table(sessions, units),
            "clock": dict(Counter("unmeasured" if not s.collection or s.collection.clock_discontinuity_s is None
                                  else "continuous" if s.collection.clock_discontinuity_s == 0 else "discontinuity"
                                  for s in sessions))}


def feature_catalogue() -> list[dict[str, Any]]:
    return [{"name": spec.name, "kind": feature_kind(spec.name), "definition": spec.definition, "unit": spec.unit,
             "confounders": list(spec.confounders)} for spec in FEATURES]


def observations(groups: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Plain descriptive statements, each tied to the dataset ids that support it."""
    out: list[str] = []
    for name in ("request_count", "flag_submission_count", "auth_failure_count", "not_found_count"):
        parts = []
        for key, g in groups.items():
            o = g["features"].get(name, {}).get("over_sessions", {})
            if o.get("n"):
                parts.append(f"{key}: median {o['median']:g} (range {o['min']:g}–{o['max']:g}, n={o['n']})")
        if parts:
            out.append(f"{name} over sessions — " + "; ".join(parts))
    for key, g in groups.items():
        seq = g["sequences"]
        out.append(f"{key}: {seq['distinct_trajectories']} distinct progression trajectories in "
                   f"{seq['observable_sessions']} observable sessions")
    return out


def interpretation(groups: Mapping[str, Mapping[str, Any]], verdicts: Mapping[str, str],
                   units: Mapping[str, int | None], populations: Mapping[str, str]) -> dict[str, Any]:
    agent_units = sum(u or 0 for k, u in units.items()
                      if populations.get(k) in ("exploratory_agent", "qualified_agent"))
    more = ["Human participant sessions under a consent protocol (none exist)."]
    if agent_units < 3:
        more.insert(0, f"More agent configurations: {agent_units} independent agent unit(s) selected.")
    if verdicts.get("descriptive") not in ("experimentally_matched", "comparable_with_limitations"):
        more.insert(0, "Datasets collected under matched conditions (the descriptive verdict is not favourable).")
    if not groups:
        return {"observed": [], "supporting_artifacts": {}, "limitations": list(INTERPRETATION_LIMITS),
                "not_justified": list(NOT_JUSTIFIED), "additional_evidence_required": more,
                "verdicts": dict(verdicts)}
    return {
        "observed": observations(groups),
        "supporting_artifacts": {k: g["artifact"] for k, g in groups.items()},
        "limitations": list(INTERPRETATION_LIMITS),
        "not_justified": list(NOT_JUSTIFIED),
        "additional_evidence_required": more,
        "verdicts": dict(verdicts),
    }


# --- trajectories ---------------------------------------------------------------------------------


def trajectory(s: SessionArtifact) -> dict[str, Any]:
    """Recorded, detector-visible trajectory of one session; ``observable`` False if the access log is incomplete."""
    seq = session_sequences(s)
    view = detector_view(s)
    events = [{"seq": e.seq, "event_type": e.event_type.value,
               "label": (f"{e.metadata.get('method')} {e.metadata.get('path')}"
                         if e.event_type is EventType.HTTP_REQUEST else
                         str(e.metadata.get("state_to") or e.metadata.get("artifact") or "")),
               "status": e.metadata.get("status")} for e in view.events][:MAX_ALIGN]
    return {
        "session_id": s.session_id, "observable": seq is not None,
        "completion_status": s.completion_status.value,
        "events": events, "event_types": sorted({e["event_type"] for e in events}),
        "request_sequence": (seq or {}).get("request_sequence", [])[:MAX_ALIGN],
        "progression": (seq or {}).get("progression", []),
        "repeated_requests": (seq or {}).get("repeated_requests"),
        "longest_identical_run": (seq or {}).get("longest_identical_run"),
    }


def align(a: Sequence[str], b: Sequence[str]) -> list[dict[str, Any]]:
    """Order-preserving alignment of two recorded request sequences (difflib opcodes). Descriptive only."""
    out: list[dict[str, Any]] = []
    matcher = difflib.SequenceMatcher(a=list(a[:MAX_ALIGN]), b=list(b[:MAX_ALIGN]), autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        out.append({"op": {"equal": "shared", "replace": "divergent", "delete": "only_a", "insert": "only_b"}[tag],
                    "a": list(a[i1:i2]), "b": list(b[j1:j2]), "a_index": i1, "b_index": j1})
    return out


def compare_trajectories(a: SessionArtifact, b: SessionArtifact) -> dict[str, Any]:
    ta, tb = trajectory(a), trajectory(b)
    return {
        "lab_version": LAB_VERSION, "a": ta, "b": tb,
        "shared_event_types": sorted(set(ta["event_types"]) & set(tb["event_types"])),
        "only_a_event_types": sorted(set(ta["event_types"]) - set(tb["event_types"])),
        "only_b_event_types": sorted(set(tb["event_types"]) - set(ta["event_types"])),
        "alignment": align(ta["request_sequence"], tb["request_sequence"])
        if ta["observable"] and tb["observable"] else [],
        "interpretation": ("An alignment shows where two recorded request sequences agree and differ. It implies "
                           "no cause and is not evidence about the solver."),
    }


def feature_contract() -> str:
    return FEATURE_CONTRACT_VERSION
