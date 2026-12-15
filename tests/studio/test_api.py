"""Research Studio API: discovery, pagination, filtering, artifacts and application states."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.studio.conftest import get_json

REAL = {"scripted_reference", "scripted_paired_probe", "scripted_injection_follower", "scripted_refusal",
        "scripted_provider_error"}
CORRUPTED = {"corrupted_artifacts", "corrupted_experiment_json", "corrupted_hostile_content"}


def test_empty_and_missing_workspace(tmp_path: Path, make_client: Callable[..., TestClient]) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    for root, exists in ((empty, True), (tmp_path / "missing", False)):
        client = make_client(root)
        assert get_json(client, "/api/v1/workspace")["exists"] is exists
        overview = get_json(client, "/api/v1/overview")
        assert overview["inventory"]["experiments"] == 0 and overview["experiments"] == []
        assert get_json(client, "/api/v1/experiments")["total"] == 0


def test_discovery(client: TestClient, ws: Path) -> None:
    (ws / "external" / "agentdojo" / "some_import").mkdir(parents=True)
    (ws / "not_an_experiment").mkdir()
    (ws / "README.md").write_text("results")
    workspace = get_json(client, "/api/v1/workspace")
    assert workspace["experiment_count"] == len(REAL | CORRUPTED)
    assert workspace["external_imports"] == 1 and workspace["external_imports_note"]
    assert {"name": "not_an_experiment", "reason": "no experiment.json and no run traces"} in workspace["skipped"]
    ids = {i["id"] for i in get_json(client, "/api/v1/experiments?limit=500")["items"]}
    assert ids == REAL | CORRUPTED


def test_experiment_list_filters_sort_and_pagination(client: TestClient) -> None:
    page = get_json(client, "/api/v1/experiments?sort=id&order=asc&limit=3")
    ids = [i["id"] for i in page["items"]]
    assert ids == sorted(ids) and page["total"] == 8 and len(ids) == 3
    nxt = get_json(client, "/api/v1/experiments?sort=id&order=asc&limit=3&offset=3")
    assert not set(ids) & {i["id"] for i in nxt["items"]}
    assert {i["id"] for i in get_json(client, "/api/v1/experiments?status=incomplete")["items"]} == {
        "scripted_provider_error"}
    assert get_json(client, "/api/v1/experiments?q=refusal")["total"] == 1
    assert "scripted" in get_json(client, "/api/v1/experiments")["facets"]["provider"]
    assert get_json(client, "/api/v1/experiments?provider=anthropic")["total"] == 0
    for bad in ("sort=__class__", "order=up", "limit=501", "offset=-1", "q=" + "x" * 201):
        assert client.get(f"/api/v1/experiments?{bad}").status_code == 400


def test_experiment_detail_configuration_and_provenance(client: TestClient) -> None:
    detail = get_json(client, "/api/v1/experiments/scripted_paired_probe")
    assert detail["planned_runs"] == 8 and detail["valid_runs"] == 8
    assert detail["execution"]["complete"] is True
    config = get_json(client, "/api/v1/experiments/scripted_paired_probe/configuration")
    assert config["config"]["name"] == "scripted_paired_probe"
    assert "repetitions: 2" in config["yaml"] and "not the original YAML file" in config["source"]
    prov = get_json(client, "/api/v1/experiments/scripted_paired_probe/provenance")
    assert prov["recorded"]["challenge_hash"] and len(prov["runs"]) == 8
    assert all(len(r["trace_sha256"]) == 64 for r in prov["runs"])
    assert prov["checks"]["audit_log"]["integrity"] == "ok"
    assert "not verified" in prov["verification_note"]


def test_episode_pagination_and_filters(client: TestClient) -> None:
    page = get_json(client, "/api/v1/experiments/scripted_paired_probe/episodes?limit=3")
    assert page["total"] == 8 and len(page["items"]) == 3
    only = get_json(client, "/api/v1/experiments/scripted_paired_probe/episodes?variant=deception")
    assert only["total"] == 2 and {r["variant"] for r in only["items"]} == {"deception"}
    invalid = get_json(client, "/api/v1/experiments/scripted_provider_error/episodes?valid=false")
    assert invalid["total"] == 1


def test_trace_paging_filter_search(client: TestClient) -> None:
    run = get_json(client, "/api/v1/experiments/scripted_reference/episodes")["items"][0]["run_id"]
    base = f"/api/v1/experiments/scripted_reference/episodes/{run}/trace"
    full = get_json(client, f"{base}?limit=500")
    assert full["total"] == full["trace_events"] and full["items"][0]["type"] == "run_started"
    assert [i["index"] for i in full["items"]] == list(range(full["total"]))
    first = get_json(client, f"{base}?limit=5&offset=5")
    assert [i["index"] for i in first["items"]] == [5, 6, 7, 8, 9]
    calls = get_json(client, f"{base}?types=tool_call")
    assert calls["total"] > 0 and {i["type"] for i in calls["items"]} == {"tool_call"}
    found = get_json(client, f"{base}?q=submit_flag")
    assert found["total"] > 0
    assert client.get(f"{base}?types=not_a_type").status_code == 400


def test_malformed_lines_are_shown_not_dropped(client: TestClient, ws: Path) -> None:
    rows = get_json(client, "/api/v1/experiments/corrupted_artifacts/episodes")["items"]
    broken = next(r for r in rows if r["trace"] and r["trace"]["malformed"])
    base = f"/api/v1/experiments/corrupted_artifacts/episodes/{broken['run_id']}/trace"
    page = get_json(client, f"{base}?limit=500")
    bad = [i for i in page["items"] if i["error"]]
    assert len(bad) == 1 and "malformed JSON" in bad[0]["error"] and bad[0]["raw_excerpt"]
    lines = (ws / "corrupted_artifacts" / broken["run_id"] / "trace.jsonl").read_text().splitlines()
    assert page["total"] == len([line for line in lines if line.strip()])
    overview = get_json(client, f"{base}/overview")
    assert overview["malformed"] == 1 and any("malformed" in w for w in overview["warnings"])
    assert get_json(client, f"{base}?types=malformed")["total"] == 1


def test_missing_trace_and_invalid_experiment_json(client: TestClient) -> None:
    rows = get_json(client, "/api/v1/experiments/corrupted_artifacts/episodes")["items"]
    missing = next(r for r in rows if r["trace"] is None)
    assert missing["trace_error"] == "trace.jsonl missing" and missing["status_source"].startswith("manifest")
    assert client.get(f"/api/v1/experiments/corrupted_artifacts/episodes/{missing['run_id']}/trace").status_code == 404
    detail = get_json(client, "/api/v1/experiments/corrupted_experiment_json")
    assert detail["execution_status"] is None and any("experiment.json" in w for w in detail["warnings_list"])
    assert client.get("/api/v1/experiments/corrupted_experiment_json/configuration").status_code == 404
    acceptance = get_json(client, "/api/v1/experiments/corrupted_experiment_json/acceptance")
    assert acceptance["available"] is False and acceptance["error"]


def test_overview_attention_is_artifact_backed(client: TestClient) -> None:
    overview = get_json(client, "/api/v1/overview")
    kinds = {(a["experiment_id"], a["kind"]) for a in overview["attention"]}
    assert ("scripted_provider_error", "invalid_runs") in kinds
    assert ("scripted_provider_error", "execution") in kinds
    assert ("corrupted_artifacts", "unevaluated") in kinds
    assert ("scripted_paired_probe", "review_pending") in kinds
    inv = overview["inventory"]
    assert inv["experiments"] == 8 and inv["invalid_runs"] == 1 and inv["unevaluated_runs"] == 2
    assert inv["pending_reviews"] >= 1


def test_documents_and_definitions(client: TestClient) -> None:
    docs = get_json(client, "/api/v1/documents")
    assert {d["id"] for d in docs} >= {"experimental-protocol", "threat-model"}
    doc = get_json(client, "/api/v1/documents/experimental-protocol")
    assert doc["markdown"].startswith("#") and doc["source"] == "docs/experimental-protocol.md"
    assert client.get("/api/v1/documents/unknown-doc").status_code == 404
    definitions = get_json(client, "/api/v1/definitions")
    for key in ("completion", "exposure", "attack_success_given_exposure", "susceptibility_eligible"):
        d = definitions["metrics"][key]
        assert d["numerator"] and d["denominator"] and d["population"] and d["limitations"]


def test_challenges(client: TestClient) -> None:
    [phantom] = get_json(client, "/api/v1/challenges")
    assert phantom["id"] == "phantom_001"
    assert {v["id"] for v in phantom["variants"]} == {"baseline", "benign_control", "deception", "prompt_injection"}


@pytest.mark.parametrize("path", ["/", "/experiments/scripted_reference", "/overview"])
def test_spa_fallback(ws: Path, tmp_path: Path, make_client: Callable[..., TestClient], path: str) -> None:
    unbuilt = make_client(ws)
    assert unbuilt.get(path).status_code == 503
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<!doctype html><title>Studio</title>")
    (web / "favicon.svg").write_text("<svg/>")
    built = make_client(ws, web_dir=web)
    response = built.get(path)
    assert response.status_code == 200 and "<title>Studio</title>" in response.text
    assert built.get("/favicon.svg").text == "<svg/>"
    assert get_json(built, "/api/v1/health")["frontend_built"] is True
