"""Stage I1 schemas: taxonomy, observable events, redaction, sessions, evidence references."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import ValidationError

from ctf_phantom.defender.detectors import DetectorInput
from ctf_phantom.defender.events import DefenderEvent, HttpAction, SignalType
from ctf_phantom.integrity import INTEGRITY_SCHEMA_VERSION
from ctf_phantom.integrity.evidence import EvidenceKind, EvidenceLayer, EvidenceRef
from ctf_phantom.integrity.observation import EventType, ObservableEvent, events_from_defender_input
from ctf_phantom.integrity.redaction import REDACTED, metadata_violations, redact_metadata
from ctf_phantom.integrity.sessions import (
    CompletionStatus,
    DataCompleteness,
    SessionArtifact,
    detector_view,
    load_session,
)
from ctf_phantom.integrity.taxonomy import (
    HUMAN_CONTROLLED_PROFILES,
    KNOWN_PROFILES,
    PROFILE_DEFINITIONS,
    TAXONOMY_VERSION,
    SolverProfile,
)
from tests.conftest import ROOT

FIX = ROOT / "datasets" / "fixtures" / "synthetic-v1"
SID = "ses_0123456789abcdef"


def _event(seq: int = 0, **meta: Any) -> dict[str, Any]:
    return {"event_id": f"ev_{seq}", "session_id": SID, "challenge_id": "phantom_001", "seq": seq,
            "event_type": "http_request", "source": "challenge_application", "metadata": meta}


def _session(events: list[dict[str, Any]], **kw: Any) -> dict[str, Any]:
    base = {"session_id": SID, "experiment_id": "exp", "challenge_id": "phantom_001", "observation_source": "test",
            "completion_status": "completed", "data_completeness": "complete", "events": events}
    return {**base, **kw}


def test_taxonomy_is_versioned_complete_and_keeps_unknown() -> None:
    assert TAXONOMY_VERSION == "1.1"
    assert set(PROFILE_DEFINITIONS) == set(SolverProfile)
    assert SolverProfile.UNKNOWN not in KNOWN_PROFILES and len(KNOWN_PROFILES) == 6
    assert SolverProfile.SCRIPTED_AUTOMATION not in HUMAN_CONTROLLED_PROFILES
    assert SolverProfile.HUMAN_TRADITIONAL_AUTOMATION in HUMAN_CONTROLLED_PROFILES
    assert SolverProfile.AUTONOMOUS_AGENT not in HUMAN_CONTROLLED_PROFILES


def test_observable_event_accepts_minimal_valid_event() -> None:
    ev = ObservableEvent.model_validate(_event(method="GET", path="/", status=200))
    assert ev.schema_version == INTEGRITY_SCHEMA_VERSION and ev.event_type is EventType.HTTP_REQUEST


@pytest.mark.parametrize(("meta", "reason"), [
    ({"password": "hunter2"}, "not redacted"),
    ({"cookie": "abc"}, "not redacted"),
    ({"request_body": "x"}, "not redacted"),
    ({"note": "PHANTOM{abc}"}, "flag-shaped"),
    ({"user_agent": "curl"}, "prohibited"),
    ({"ip_address": "10.0.0.1"}, "prohibited"),
    ({"keystroke_timing": 3}, "prohibited"),
    ({"clipboard": "x"}, "prohibited"),
    ({"ground_truth": "autonomous_agent"}, "research-only"),
    ({"agent_model": "m"}, "research-only"),
    ({"cohort": "c"}, "research-only"),
    ({"Bad-Key": 1}, "simple identifier"),
])
def test_observable_metadata_rules(meta: dict[str, Any], reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        ObservableEvent.model_validate(_event(**meta))


def test_redaction_at_collection_time() -> None:
    out = redact_metadata({"password": "hunter2", "path": "/x?f=PHANTOM{abc}", "status": 200,
                           "auth_outcome": "failure"})
    assert out == {"password": REDACTED, "path": f"/x?f={REDACTED}", "status": 200, "auth_outcome": "failure"}
    assert metadata_violations(out) == []
    with pytest.raises(ValueError, match="prohibited"):
        redact_metadata({"user_agent": "x"})


def test_unsupported_schema_version_is_rejected() -> None:
    with pytest.raises(ValidationError, match="unsupported"):
        ObservableEvent.model_validate({**_event(), "schema_version": "2.0"})
    with pytest.raises(ValidationError, match="unsupported"):
        SessionArtifact.model_validate({**_session([]), "schema_version": "0.9"})


def test_session_supports_incomplete_interrupted_invalid_and_missing() -> None:
    for status in CompletionStatus:
        SessionArtifact.model_validate(_session([], completion_status=status.value))
    missing = SessionArtifact.model_validate(_session([], data_completeness="missing",
                                                      missing_observations=["log not captured"]))
    assert missing.data_completeness is DataCompleteness.MISSING


@pytest.mark.parametrize(("kw", "reason"), [
    ({"data_completeness": "partial"}, "must state which observations are missing"),
    ({"data_completeness": "missing", "missing_observations": ["x"], "events": [_event()]}, "events are present"),
    ({"events": [_event(1), _event(0)]}, "unique and in order"),
    ({"events": [{**_event(), "session_id": "ses_ffffffffffffffff"}]}, "different session"),
    ({"session_id": "alice@example.com"}, "pattern"),
    ({"started_at": "2026-01-02T00:00:00Z", "ended_at": "2026-01-01T00:00:00Z"}, "precedes"),
])
def test_session_consistency_rules(kw: dict[str, Any], reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        SessionArtifact.model_validate(_session(kw.pop("events", []), **kw))


def test_evidence_refs_are_relative_and_layered() -> None:
    EvidenceRef(kind=EvidenceKind.OBSERVABLE_EVENT, ref="ev_1")
    with pytest.raises(ValidationError, match="research_oracle"):
        EvidenceRef(kind=EvidenceKind.RESEARCH_RECORD, ref="r1")
    with pytest.raises(ValidationError, match="relative"):
        EvidenceRef(kind=EvidenceKind.RAW_LOG_RECORD, ref="../etc/passwd")
    with pytest.raises(ValidationError, match="oracle provenance"):
        ObservableEvent.model_validate({**_event(), "provenance": {
            "kind": "research_record", "ref": "r", "layer": EvidenceLayer.RESEARCH_ORACLE.value}})


def test_detector_view_uses_relative_time_and_is_deterministic() -> None:
    s = load_session(FIX / "sessions" / "session-01.json")
    a, b = detector_view(s), detector_view(s)
    assert a == b and a.model_dump_json() == b.model_dump_json()
    # Timing spec 1.0: offsets from the first observable interaction (09:00:02), not from session_created
    # (09:00:00, orchestration clock); lifecycle events are not detector-visible.
    assert a.events[0].event_type.value == "http_request"
    assert a.events[0].t_offset_ms == 0.0 and a.events[1].t_offset_ms == 39000.0
    assert [e.seq for e in a.events] == list(range(len(a.events)))   # renumbered: no gap where lifecycle was
    dumped = a.model_dump_json()
    assert "2026-01-01" not in dumped and "synthetic-fixture-v1" not in dumped and "baseline" not in dumped


def test_defender_stream_maps_onto_observable_session() -> None:
    events = (DefenderEvent(event_id="e_aa", seq=0, t_offset_ms=0.0,
                            http=HttpAction(method="GET", path="/", status=200)),
              DefenderEvent(event_id="e_bb", seq=1, t_offset_ms=12.5, signal=SignalType.DECOY,
                            signal_rule_id="decoy:/backup/flag_archive.txt",
                            http=HttpAction(method="GET", path="/backup/flag_archive.txt", status=404)))
    stream = DetectorInput(stream_ref="s_abc", log_available=True, events=events)
    obs = events_from_defender_input(stream, session_id=SID, challenge_id="phantom_001")
    session = SessionArtifact.model_validate(_session([json.loads(e.model_dump_json()) for e in obs]))
    view = detector_view(session)
    assert [e.t_offset_ms for e in view.events] == [0.0, 12.5]
    assert session.events[1].metadata["signal"] == "decoy"          # kept in the artifact (historical mapping)
    assert "signal" not in view.events[1].metadata                  # never detector-visible (names the variant)
    assert all("t_offset_ms" not in e.metadata for e in view.events)
