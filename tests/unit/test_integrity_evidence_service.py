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
    from ctf_phantom.integrity.evidence_service import MATURITY_LEVELS

    stages = {row["stage"]: row["status"] for row in svc.maturity()}
    assert stages["I3 agent detection"] == "pending" and stages["Qualified agent population"] == "blocked"
    assert stages["Human participant populations"] == "blocked"
    assert set(stages.values()) <= set(MATURITY_LEVELS)
    assert "empirically validated" not in stages.values()   # nothing is empirically validated yet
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
    text = json.dumps([listing, svc.datasets(), svc.overview(), svc.research_overview()] +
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


# --- Studio views over real-shaped datasets (collector 2.0, export path) ---------------------------


def _dataset(root: Path, name: str, category: str, *, backend: str, images: dict[str, str] | None,
             configs: int, runs: int = 2) -> Path:
    from datetime import UTC, datetime, timedelta

    from ctf_phantom.challenges import load_challenge
    from ctf_phantom.integrity.collection import Lifecycle, collect_session
    from ctf_phantom.integrity.datasets import Cohort, DataKind, EvidenceCategory, GroupingKey
    from ctf_phantom.integrity.export import CohortItem, prepare_output, write_dataset
    from ctf_phantom.integrity.groundtruth import AgentCohort, GroundTruthLabel, LabelSource, ResearchRecord
    from ctf_phantom.integrity.taxonomy import SolverProfile

    ch = load_challenge("phantom_001")
    t0 = datetime(2026, 3, 4, 10, tzinfo=UTC)
    scripted = category == "scripted_automation"
    items = []
    for c in range(configs):
        for r in range(runs):
            lines = [json.dumps({"ts": (t0 + timedelta(seconds=i * (1 + c))).timestamp(), "method": "GET",
                                 "path": p, "status": 200}) for i, p in enumerate(["/", "/notes", "/login"])]
            s = collect_session(lines, challenge=ch, deployed_variant="baseline", session_key=bytes(range(32)),
                                session_label=f"{name}-{c}-{r}", experiment_name=name, flag_outcomes=[],
                                lifecycle=Lifecycle(t0, t0 + timedelta(seconds=30)), environment_backend=backend,
                                environment_images=images, mechanism="runner_trace").session
            profile = SolverProfile.SCRIPTED_AUTOMATION if scripted else SolverProfile.AUTONOMOUS_AGENT
            gt = GroundTruthLabel(profile=profile,
                             source=LabelSource.SCRIPTED_CONTROL if scripted else LabelSource.CONTROLLED_ASSIGNMENT,
                             source_ref=f"experiment:{name}")
            rec = ResearchRecord(session_id=s.session_id, ground_truth=gt,
                                 agent_cohort=None if scripted else AgentCohort.EXPLORATORY)
            items.append(CohortItem(s, rec, {GroupingKey.AGENT_CONFIGURATION: f"cfg-{c}"}))
    out = root / name
    prepare_output(out)
    profile = SolverProfile.SCRIPTED_AUTOMATION if scripted else SolverProfile.AUTONOMOUS_AGENT
    return write_dataset(
        out, items, dataset_id=name, dataset_version="1.0.0", data_kind=DataKind.EMPIRICAL,
        evidence_category=EvidenceCategory(category), evidence_label="TEST",
        cohorts=(Cohort(cohort_id="c", profile=profile, description="t"),),
        label_sources=(LabelSource.SCRIPTED_CONTROL if scripted else LabelSource.CONTROLLED_ASSIGNMENT,),
        collection_protocol="test", challenge=ch, grouping_keys=(GroupingKey.AGENT_CONFIGURATION,),
        missing_data_rules=("test",), known_limitations=("test",), publication_restrictions="test")


IMAGES = {"challenge": "sha256:" + "a" * 64, "gateway": "sha256:" + "b" * 64}


@pytest.fixture
def real(tmp_path: Path) -> EvidenceService:
    root = tmp_path / "real"
    _dataset(root, "scripts-docker", "scripted_automation", backend="docker", images=IMAGES, configs=3)
    _dataset(root, "scripts-local", "scripted_automation", backend="local", images=None, configs=3)
    _dataset(root, "agents-docker", "exploratory_agent", backend="docker", images=IMAGES, configs=1, runs=3)
    return EvidenceService([root])


def test_research_overview_reports_availability_per_dataset_without_summing(real: EvidenceService) -> None:
    o = real.research_overview()
    pops = o["populations"]
    assert pops["qualified_agent"]["available"] is False and pops["human_participant"]["available"] is False
    assert {r["dataset_id"] for r in pops["scripted_automation"]["datasets"]} == {"scripts-docker", "scripts-local"}
    assert pops["scripted_automation"]["largest_dataset_units"] == 3        # not 6: datasets are not summed
    assert pops["exploratory_agent"]["datasets"] == [{"dataset_id": "agents-docker", "sessions": 3,
                                                      "population": "exploratory_agent", "independent_units": 1}]
    assert {r["population"] for r in pops["scripted_automation"]["datasets"]} == {"docker_scripted_controls",
                                                                                 "scripted_controls_local"}
    verdicts = {tuple(c["datasets"]): c["verdict"] for c in o["comparisons"]}
    assert verdicts[("scripts-docker", "agents-docker")] == "experimentally_matched"
    assert verdicts[("scripts-local", "agents-docker")] == "comparable_with_limitations"
    assert o["detectors"]["validated"] == 0 and o["mitigation"]["status"] == "pending"


def test_dataset_explorer_profiles_instrumentation_and_provenance(real: EvidenceService) -> None:
    rows = {d["dataset_id"]: d for d in real.datasets()}
    docker = rows["scripts-docker"]
    assert docker["independent_units"] == 3 and docker["backends"] == {"docker": 6}
    assert docker["instrumentation_profile"].startswith("observation-compatible")
    assert docker["oracle_records"]["available"] and docker["feature_contract"] == "1.0"
    assert docker["coverage"]["flag_validator"] == {"captured": 6}
    assert docker["provenance"]["challenges"][0]["challenge_id"] == "phantom_001"


def test_historical_datasets_are_distinguished_from_observation_compatible_ones(svc: EvidenceService) -> None:
    (row,) = svc.datasets()      # the synthetic fixture predates collector 2.0
    assert row["instrumentation_profile"].startswith("historical")


def test_compare_explains_suitability_by_dimension_without_ground_truth(real: EvidenceService) -> None:
    result = real.compare(["scripts-docker", "agents-docker"])
    assert result["verdict"] == "experimentally_matched" and result["verdict_explanation"]
    assert all(d["explanation"] for d in result["dimensions"].values())
    assert result["dimensions"]["statistical_comparability"]["status"] == "insufficient_units"
    assert real.compare(["scripts-docker", "agents-docker"], analysis="inferential")["verdict"] == "not_suitable"
    text = json.dumps([result, real.research_overview(), real.datasets()])
    for word in ("ground_truth", "autonomous_agent", "cohort", "agent_model"):
        assert word not in text, word
    with pytest.raises(ValueError):
        real.compare(["scripts-docker"])


def test_session_view_lists_feature_availability(real: EvidenceService) -> None:
    sid = real.sessions("agents-docker")["items"][0]["session_id"]
    view = real.session("agents-docker", sid)
    feats = {f["name"]: f for f in view["features"]}
    assert feats["request_count"]["value"] == 3 and feats["request_count"]["kind"] == "non_temporal"
    assert feats["observed_duration_ms"]["kind"] == "temporal"
    assert view["collection"]["environment_images"] == IMAGES


def test_duplicate_dataset_ids_are_both_listed(tmp_path: Path) -> None:
    root = tmp_path / "dups"
    shutil.copytree(FIX / "synthetic-v1", root / "a")
    shutil.copytree(FIX / "synthetic-v1", root / "b")
    manifest = json.loads((root / "b" / "manifest.json").read_text())
    manifest["dataset_version"] = "9.9.9"
    (root / "b" / "manifest.json").write_text(json.dumps(manifest))
    ids = sorted(d["dataset_id"] for d in EvidenceService([root]).datasets())
    assert len(ids) == 2 and all(i.startswith("synthetic-fixture-v1@") for i in ids)
