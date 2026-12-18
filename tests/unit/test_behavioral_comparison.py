"""Behavioural Comparison Lab data layer: populations, alignment, interpretation (TEST datasets only)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from ctf_phantom.integrity import behavioral_comparison as lab
from ctf_phantom.integrity.datasets import DataKind, EvidenceCategory
from ctf_phantom.integrity.taxonomy import SolverProfile


def _manifest(kind: DataKind, category: EvidenceCategory | None, cohort: str = "c",
              profile: SolverProfile = SolverProfile.SCRIPTED_AUTOMATION) -> Any:
    return SimpleNamespace(data_kind=kind, evidence_category=category,
                           cohorts=[SimpleNamespace(cohort_id=cohort, profile=profile)])


def _session(backend: str | None) -> Any:
    return SimpleNamespace(collection=SimpleNamespace(environment_backend=backend) if backend else None)


def test_populations_are_derived_from_metadata_never_outcomes() -> None:
    scripted = EvidenceCategory.SCRIPTED_AUTOMATION
    assert lab.population(_manifest(DataKind.EMPIRICAL, scripted), [_session("docker")]) == "docker_scripted_controls"
    assert lab.population(_manifest(DataKind.EMPIRICAL, scripted), [_session("local")]) == "scripted_controls_local"
    assert lab.population(_manifest(DataKind.EMPIRICAL, scripted, "scripted-control-latency-matched"),
                          [_session("docker")]) == "latency_matched_scripted_controls"
    assert lab.population(_manifest(DataKind.HISTORICAL, None), [_session(None)]) == "historical_scripted_controls"
    assert lab.population(_manifest(DataKind.HISTORICAL, scripted), [_session("docker")]) == \
        "historical_scripted_controls"
    agent = _manifest(DataKind.EMPIRICAL, EvidenceCategory.EXPLORATORY_AGENT, profile=SolverProfile.AUTONOMOUS_AGENT)
    assert lab.population(agent, [_session("docker")]) == "exploratory_agent"
    assert lab.population(_manifest(DataKind.SYNTHETIC_FIXTURE, EvidenceCategory.SYNTHETIC_FIXTURE), []) == \
        "synthetic_fixture"
    assert lab.population(None, []) == "unspecified"
    assert set(lab.POPULATIONS) >= {"qualified_agent", "human_participant", "latency_matched_scripted_controls"}
    assert "Not human timing" in lab.POPULATIONS["latency_matched_scripted_controls"]


def test_alignment_reports_shared_divergent_and_one_sided_runs() -> None:
    ops = lab.align(["GET /", "GET /a", "GET /b"], ["GET /", "GET /x", "GET /b", "GET /c"])
    assert [o["op"] for o in ops] == ["shared", "divergent", "shared", "only_b"]
    assert ops[1]["a"] == ["GET /a"] and ops[1]["b"] == ["GET /x"] and ops[3]["b_index"] == 3
    assert lab.align([], []) == []


def test_interpretation_states_limits_and_asks_for_more_evidence() -> None:
    groups = {"s": {"features": {}, "sequences": {"distinct_trajectories": 2, "observable_sessions": 4},
                    "artifact": {"dataset_id": "s"}},
              "a": {"features": {}, "sequences": {"distinct_trajectories": 3, "observable_sessions": 5},
                    "artifact": {"dataset_id": "a"}}}
    out = lab.interpretation(groups, {"descriptive": "experimentally_matched", "inferential": "not_suitable"},
                             {"s": 8, "a": 1}, {"s": "docker_scripted_controls", "a": "exploratory_agent"})
    assert any("not verified autonomous-agent detection" in x for x in out["limitations"])
    assert any("accuracy" in x for x in out["not_justified"])
    assert out["additional_evidence_required"][0].startswith("More agent configurations: 1")
    assert out["supporting_artifacts"] == {"s": {"dataset_id": "s"}, "a": {"dataset_id": "a"}}
    empty = lab.interpretation({}, {"descriptive": "not_suitable"}, {}, {})
    assert empty["observed"] == [] and "matched conditions" in empty["additional_evidence_required"][0]


def test_real_trajectories_use_detector_visible_events_only(tmp_path: Path) -> None:
    from ctf_phantom.integrity.datasets import validate_manifest
    from tests.unit.test_integrity_evidence_service import IMAGES, _dataset

    report = validate_manifest(_dataset(tmp_path, "t", "scripted_automation", backend="docker", images=IMAGES,
                                        configs=1))
    a, b = list(report.sessions.values())[:2]
    t = lab.compare_trajectories(a, b)
    assert t["a"]["observable"] and t["a"]["request_sequence"] == t["b"]["request_sequence"]
    assert {e["event_type"] for e in t["a"]["events"]} <= {"http_request", "artifact_access",
                                                           "challenge_state_transition", "flag_submission",
                                                           "challenge_completed"}
    assert "session_label" not in str(t) and "experiment" not in str(t["a"])
