"""Research Studio integrity views: read-only routes over EvidenceService (synthetic test datasets).

The datasets built here are labelled "TEST" and exist only for these tests; they are not research
evidence."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.studio.conftest import get_json
from tests.unit.test_integrity_evidence_service import IMAGES, _dataset

BANNED = ("ground_truth", "autonomous_agent", "human_only", "cohort", "participant_ref", "agent_model")


@pytest.fixture
def results(tmp_path: Path) -> Path:
    root = tmp_path / "results"
    ids = root / "integrity_datasets"            # default integrity root under the results directory
    _dataset(ids, "scripts-docker", "scripted_automation", backend="docker", images=IMAGES, configs=3)
    _dataset(ids, "agents-docker", "exploratory_agent", backend="docker", images=IMAGES, configs=1, runs=3)
    return root


@pytest.fixture
def ic(results: Path, make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(results)


def _digest(root: Path) -> dict[str, int]:
    return {str(p): p.stat().st_mtime_ns for p in root.rglob("*") if p.is_file()}


def test_overview_and_datasets_come_from_the_default_integrity_root(ic: TestClient) -> None:
    o = get_json(ic, "/api/v1/integrity/overview")
    assert o["roots_configured"] == 1 and o["datasets"] == 2
    assert o["populations"]["human_participant"]["available"] is False
    assert [c["verdict"] for c in o["comparisons"]] == ["experimentally_matched"]
    ids = {d["dataset_id"] for d in get_json(ic, "/api/v1/integrity/datasets")}
    assert ids == {"scripts-docker", "agents-docker"}
    assert {m["status"] for m in get_json(ic, "/api/v1/integrity/maturity")} <= set(o["levels"])
    assert all(d["validation_status"] == "unvalidated" for d in get_json(ic, "/api/v1/integrity/detectors"))


def test_compare_reports_verdict_per_analysis(ic: TestClient) -> None:
    url = "/api/v1/integrity/compare?datasets=scripts-docker,agents-docker"
    assert get_json(ic, url)["verdict"] == "experimentally_matched"
    inferential = get_json(ic, url + "&analysis=inferential")
    assert inferential["verdict"] == "not_suitable"       # the agent dataset has one independent unit
    assert set(inferential["datasets"]) == {"scripts-docker", "agents-docker"}
    get_json(ic, "/api/v1/integrity/compare?datasets=scripts-docker", 400)
    get_json(ic, url + "&analysis=accuracy", 400)
    get_json(ic, "/api/v1/integrity/compare?datasets=scripts-docker,missing", 404)


def test_session_explorer_and_evidence_inspector(ic: TestClient) -> None:
    page = get_json(ic, "/api/v1/integrity/datasets/agents-docker/sessions?limit=2")
    assert page["total"] == 3 and len(page["items"]) == 2
    sid = page["items"][0]["session_id"]
    view = get_json(ic, f"/api/v1/integrity/datasets/agents-docker/sessions/{sid}")
    assert "observations" in view and "annotations" in view and view["features"]
    event = get_json(ic, f"/api/v1/integrity/datasets/agents-docker/sessions/{sid}/events/0")
    assert event["seq"] == 0 and "raw content is not served" in event["note"]
    get_json(ic, f"/api/v1/integrity/datasets/agents-docker/sessions/{sid}/events/9999", 404)
    get_json(ic, "/api/v1/integrity/datasets/agents-docker/sessions/unknown", 404)
    get_json(ic, "/api/v1/integrity/datasets/agents-docker/sessions?event_type=nope", 400)
    get_json(ic, "/api/v1/integrity/datasets/agents-docker/sessions?completeness=nope", 400)


def test_ordinary_views_carry_no_oracle_labels(ic: TestClient) -> None:
    sid = get_json(ic, "/api/v1/integrity/datasets/agents-docker/sessions")["items"][0]["session_id"]
    for url in ("/api/v1/integrity/overview", "/api/v1/integrity/datasets",
                "/api/v1/integrity/datasets/agents-docker/sessions",
                f"/api/v1/integrity/datasets/agents-docker/sessions/{sid}",
                "/api/v1/integrity/compare?datasets=scripts-docker,agents-docker&analysis=inferential"):
        text = ic.get(url).text
        assert not [w for w in BANNED if w in text], url


def test_research_mode_views_are_not_routed(ic: TestClient) -> None:
    for url in ("/api/v1/integrity/datasets/agents-docker/diagnostics",
                "/api/v1/integrity/datasets/agents-docker/research", "/api/v1/integrity/labels"):
        assert get_json(ic, url, 404)["error"]["code"] == "not_found"


def test_routes_are_read_only_and_reject_hostile_identifiers(ic: TestClient, results: Path) -> None:
    before = _digest(results)
    for method in ("post", "put", "delete", "patch"):
        assert getattr(ic, method)("/api/v1/integrity/overview").status_code == 405
    for url in ("/api/v1/integrity/datasets/..%2F..%2Fetc/sessions", "/api/v1/integrity/datasets/a%00b/sessions",
                "/api/v1/integrity/compare?datasets=..,x"):
        assert ic.get(url).status_code in (400, 404), url
    assert ic.get("/api/v1/integrity/overview", headers={"Origin": "http://evil.example"}).status_code == 403
    assert _digest(results) == before


def test_no_integrity_root_gives_empty_views(tmp_path: Path, make_client: Callable[..., TestClient]) -> None:
    empty = tmp_path / "results"
    empty.mkdir()
    client = make_client(empty)
    assert get_json(client, "/api/v1/integrity/overview")["datasets"] == 0
    assert get_json(client, "/api/v1/integrity/datasets") == []


# --- Behavioural Comparison Lab ---------------------------------------------------------------------


def test_lab_compares_datasets_with_both_verdicts_and_server_side_features(ic: TestClient) -> None:
    lab = get_json(ic, "/api/v1/integrity/lab/compare?datasets=scripts-docker,agents-docker")
    assert lab["supported"] is True and lab["unsupported_reason"] is None
    assert lab["comparability"]["descriptive"]["verdict"] == "experimentally_matched"
    assert lab["comparability"]["inferential"]["verdict"] == "not_suitable"
    assert lab["datasets"]["scripts-docker"]["population"] == "docker_scripted_controls"
    assert lab["datasets"]["agents-docker"]["population"] == "exploratory_agent"
    assert lab["datasets"]["agents-docker"]["independent_units"] == 1
    rc = lab["groups"]["agents-docker"]["features"]["request_count"]
    assert rc["kind"] == "non_temporal" and rc["over_sessions"]["n"] == 3 and rc["per_unit_medians"] == [3.0]
    assert {c["name"] for c in lab["catalogue"]} >= {"request_count", "median_inter_request_ms"}
    assert all(c["confounders"] for c in lab["catalogue"])
    interp = lab["interpretation"]
    assert interp["not_justified"] and interp["limitations"] and interp["observed"]
    assert any("More agent configurations" in m for m in interp["additional_evidence_required"])
    text = ic.get("/api/v1/integrity/lab/compare?datasets=scripts-docker,agents-docker").text
    assert not [w for w in BANNED if w in text]


def test_lab_explains_unsuitable_selections_instead_of_showing_numbers(
        ic: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from ctf_phantom.integrity import behavioral_comparison
    from ctf_phantom.integrity.evidence_service import EvidenceService

    real = EvidenceService._compare

    def blocked(self: EvidenceService, chosen: list, analysis: str) -> dict:  # type: ignore[type-arg]
        out = real(self, chosen, analysis)
        return {**out, "verdict": "not_suitable", "blocking": ["coverage"],
                "verdict_explanation": "Not suitable for the proposed analysis: a blocking dimension differs."}

    monkeypatch.setattr(EvidenceService, "_compare", blocked)
    lab = get_json(ic, "/api/v1/integrity/lab/compare?datasets=scripts-docker,agents-docker")
    assert lab["supported"] is False and lab["groups"] == {}
    assert "Blocking: coverage" in lab["unsupported_reason"] and "not shown" in lab["unsupported_reason"]
    assert lab["interpretation"]["observed"] == []
    monkeypatch.setattr(EvidenceService, "_compare", real)

    monkeypatch.setattr(behavioral_comparison, "population", lambda m, s: (
        "synthetic_fixture" if m and m.dataset_id == "scripts-docker" else "exploratory_agent"))
    assert "synthetic" in get_json(ic, "/api/v1/integrity/lab/compare?datasets=scripts-docker,agents-docker",
                                   400)["error"]["message"]
    get_json(ic, "/api/v1/integrity/lab/compare?datasets=agents-docker", 400)
    get_json(ic, "/api/v1/integrity/lab/compare?datasets=agents-docker,missing", 404)


def test_lab_trajectories_side_by_side(ic: TestClient) -> None:
    a = get_json(ic, "/api/v1/integrity/datasets/scripts-docker/sessions")["items"][0]["session_id"]
    b = get_json(ic, "/api/v1/integrity/datasets/agents-docker/sessions")["items"][0]["session_id"]
    url = (f"/api/v1/integrity/lab/trajectories?a_dataset=scripts-docker&a_session={a}"
           f"&b_dataset=agents-docker&b_session={b}")
    t = get_json(ic, url)
    assert t["a"]["dataset_id"] == "scripts-docker" and t["b"]["population"] == "exploratory_agent"
    assert t["a"]["request_sequence"] == ["GET /", "GET /notes", "GET /login"]
    assert [x["op"] for x in t["alignment"]] == ["shared"] and "implies no cause" in t["interpretation"]
    assert "http_request" in t["shared_event_types"]
    get_json(ic, url.replace(b, "unknown"), 404)
    get_json(ic, url.replace("b_dataset=agents-docker", "b_dataset=../etc"), 400)
    assert ic.post(url).status_code == 405
