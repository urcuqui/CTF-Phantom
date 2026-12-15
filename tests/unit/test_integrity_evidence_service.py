"""Read-only evidence service: separation of observations, annotations and ground truth."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from ctf_phantom.integrity.evidence_service import EvidenceService, ResearchModeRequired
from tests.conftest import ROOT

FIX = ROOT / "datasets/fixtures"


def _digest(root: Path) -> dict[str, float]:
    return {str(p): p.stat().st_mtime_ns for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def svc(tmp_path: Path) -> EvidenceService:
    shutil.copytree(FIX, tmp_path / "fixtures")
    return EvidenceService([tmp_path / "fixtures"])


def test_overview_states_maturity_without_claims(svc: EvidenceService) -> None:
    o = svc.overview()
    assert o["datasets_by_evidence_status"] == {"synthetic": 1} and o["empirical_sessions"] == 0
    assert any("No detector is validated" in s for s in o["statements"])


def test_maturity_and_diagnostics_views(svc: EvidenceService) -> None:
    stages = {row["stage"]: row["status"] for row in svc.maturity()}
    assert stages["I3 agent detection"] == "proposed" and stages["Qualified agent cohort"] == "blocked"
    assert set(stages.values()) <= {"not started", "proposed", "implemented (backend service); views proposed",
                                    "software-tested", "experimentally evaluated", "empirically validated", "blocked"}
    with pytest.raises(ResearchModeRequired):
        svc.diagnostics("synthetic-fixture-v1")
    d = svc.diagnostics("synthetic-fixture-v1", research_mode=True)
    assert d["report_type"] == "observation_diagnostics" and "comparability" in d


def test_session_view_shows_coverage_and_collection(svc: EvidenceService) -> None:
    listing = svc.sessions("synthetic-fixture-v1")
    view = svc.session("synthetic-fixture-v1", listing["items"][0]["session_id"])
    assert set(view["coverage"]) == {"access_log", "flag_validator", "session_lifecycle"}
    assert view["coverage_declared"] is False   # legacy fixture: coverage derived from missing codes


def test_invalid_fixtures_are_not_listed_as_datasets(svc: EvidenceService) -> None:
    assert [d["dataset_id"] for d in svc.datasets()] == ["synthetic-fixture-v1"]


def test_ordinary_views_never_contain_ground_truth(svc: EvidenceService) -> None:
    listing = svc.sessions("synthetic-fixture-v1")
    assert listing["evidence_status"] == "synthetic" and listing["total"] >= 9
    text = json.dumps([listing, svc.datasets(), svc.overview()] +
                      [svc.session("synthetic-fixture-v1", r["session_id"]) for r in listing["items"]])
    for word in ("ground_truth", "autonomous_agent", "human_only", "cohort", "participant_ref", "agent_model"):
        assert word not in text
    with pytest.raises(ResearchModeRequired):
        svc.research_view("synthetic-fixture-v1")
    labels = svc.research_view("synthetic-fixture-v1", research_mode=True)["labels"]
    assert labels and all("profile" in v for v in labels.values())


def test_observations_and_annotations_are_separate(svc: EvidenceService) -> None:
    sid = next(i["session_id"] for i in svc.sessions("synthetic-fixture-v1")["items"] if i["events"])
    view = svc.session("synthetic-fixture-v1", sid)
    assert view["evidence_label"] == "SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE"
    assert {"observations", "annotations", "missing_observations", "provenance"} <= set(view)
    assert all("derived" not in o["metadata"] for o in view["observations"] + view["annotations"])
    ev = svc.evidence("synthetic-fixture-v1", sid, 0)
    assert ev["seq"] == 0 and "raw content is not served" in ev["note"]


def test_filters_and_paging(svc: EvidenceService) -> None:
    complete = svc.sessions("synthetic-fixture-v1", completeness="complete", limit=2)
    assert complete["limit"] == 2 and len(complete["items"]) <= 2
    assert all(i["data_completeness"] == "complete" for i in complete["items"])
    assert svc.sessions("synthetic-fixture-v1", search="no-such-path-xyz")["total"] == 0
    assert svc.sessions("synthetic-fixture-v1", limit=10_000)["limit"] == 200


def test_service_is_read_only_and_returns_plain_data(svc: EvidenceService, tmp_path: Path) -> None:
    before = _digest(tmp_path / "fixtures")
    for d in svc.datasets():
        for item in svc.sessions(d["dataset_id"])["items"]:
            text = json.dumps(svc.session(d["dataset_id"], item["session_id"]))
            assert "<script" not in text.lower()
    svc.detectors()
    assert _digest(tmp_path / "fixtures") == before


def test_symlinked_manifests_are_ignored(tmp_path: Path) -> None:
    root = tmp_path / "r"
    shutil.copytree(FIX / "synthetic-v1", root / "real")
    (root / "link").mkdir()
    (root / "link" / "manifest.json").symlink_to(root / "real" / "manifest.json")
    assert [d["dataset_id"] for d in EvidenceService([root]).datasets()] == ["synthetic-fixture-v1"]


def test_detector_registry_shows_validation_status(svc: EvidenceService) -> None:
    dets = svc.detectors()
    assert dets and all(d["validation_status"] == "unvalidated" for d in dets)
