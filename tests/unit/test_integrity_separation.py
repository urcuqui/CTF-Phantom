"""Ground-truth separation: oracle telemetry must never reach a detector input."""

from __future__ import annotations

import inspect
import json

import pytest
from pydantic import ValidationError

from ctf_phantom.integrity.detection import baselines, features, registry
from ctf_phantom.integrity.detection.base import run_detector
from ctf_phantom.integrity.groundtruth import (
    FORBIDDEN_LABEL_SOURCES,
    LabelSource,
    ResearchRecord,
    load_research_records,
)
from ctf_phantom.integrity.sessions import DetectorView, SessionArtifact, detector_view, load_session
from tests.conftest import ROOT

FIX = ROOT / "datasets" / "fixtures" / "synthetic-v1"


def test_detector_view_fields_are_an_allow_list_disjoint_from_oracle_fields() -> None:
    view_fields = set(DetectorView.model_fields)
    # Schema 2.0: no completeness, missing codes or completion status (they separated cohorts by instrument).
    assert view_fields == {"schema_version", "session_id", "challenge_id", "observed_categories", "events"}
    oracle_only = set(ResearchRecord.model_fields) - {"schema_version", "session_id"}
    assert not view_fields & oracle_only
    assert not set(SessionArtifact.model_fields) & {"ground_truth", "cohort", "agent_model", "agent_framework",
                                                    "consent_record_ref", "participant_ref"}


def test_detector_view_forbids_extra_fields() -> None:
    view = detector_view(load_session(FIX / "sessions" / "session-03.json"))
    with pytest.raises(ValidationError):
        DetectorView.model_validate({**view.model_dump(), "ground_truth": "autonomous_agent"})


def test_oracle_values_never_appear_in_detector_inputs_or_outputs() -> None:
    records = {r.session_id: r for r in load_research_records(FIX / "oracle" / "research-records.json").records}
    for path in sorted((FIX / "sessions").glob("*.json")):
        session = load_session(path)
        view = detector_view(session)
        rec = records[session.session_id]
        dumped = view.model_dump_json()
        for name in registry.detector_ids():
            dumped += run_detector(registry.get(name), view).model_dump_json()
        sentinels = [rec.cohort, rec.agent_model, rec.agent_framework, rec.consent_record_ref, rec.participant_ref,
                     rec.experiment_config_ref, session.experiment_id, session.challenge_condition]
        for value in filter(None, sentinels):
            assert f'"{value}"' not in dumped, (path.name, value)


def test_run_detector_accepts_only_detector_views() -> None:
    session = load_session(FIX / "sessions" / "session-01.json")
    record = load_research_records(FIX / "oracle" / "research-records.json").records[0]
    det = registry.get("observable-signals")
    for wrong in (session, record, json.loads(detector_view(session).model_dump_json())):
        with pytest.raises(TypeError, match="DetectorView"):
            run_detector(det, wrong)  # type: ignore[arg-type]


def test_detection_code_does_not_import_the_oracle_layer() -> None:
    for module in (baselines, features, registry):
        assert "groundtruth" not in inspect.getsource(module), module.__name__


def test_detector_output_is_never_a_label_source() -> None:
    assert not {s.value for s in LabelSource} & set(FORBIDDEN_LABEL_SOURCES)
    with pytest.raises(ValidationError):
        ResearchRecord.model_validate({"session_id": "ses_0123456789abcdef",
                                       "ground_truth": {"profile": "autonomous_agent", "source": "detector_output",
                                                        "source_ref": "x"}})


def test_ground_truth_needs_a_source_and_unknown_needs_none() -> None:
    with pytest.raises(ValidationError, match="source_ref"):
        ResearchRecord.model_validate({"session_id": "ses_0123456789abcdef",
                                       "ground_truth": {"profile": "human_only", "source": "verified_attestation"}})
    with pytest.raises(ValidationError, match="unknown"):
        ResearchRecord.model_validate({"session_id": "ses_0123456789abcdef",
                                       "ground_truth": {"profile": "human_only", "source": "unavailable"}})
