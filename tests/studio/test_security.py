"""Research Studio security: read-only, loopback-only, confined to the results root, inert content."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from ctf_phantom import cli
from ctf_phantom.studio.config import Limits
from ctf_phantom.studio.security import redact_text, safe_child
from tests.studio.conftest import get_json

ENDPOINTS = ["/api/v1/health", "/api/v1/workspace", "/api/v1/overview", "/api/v1/definitions",
             "/api/v1/challenges", "/api/v1/experiments", "/api/v1/documents"]
EXPERIMENT_ENDPOINTS = ["", "/configuration", "/episodes", "/results", "/acceptance", "/provenance"]


def _tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            path = Path(dirpath) / name
            st = path.lstat()
            digest.update(f"{path.relative_to(root)}:{st.st_size}:{st.st_mtime_ns}".encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _crawl(client: TestClient) -> list[str]:
    bodies = []
    for url in ENDPOINTS:
        bodies.append(client.get(url).text)
    for item in client.get("/api/v1/experiments?limit=500").json()["items"]:
        for suffix in EXPERIMENT_ENDPOINTS:
            bodies.append(client.get(f"/api/v1/experiments/{item['id']}{suffix}").text)
        episodes = client.get(f"/api/v1/experiments/{item['id']}/episodes")
        if episodes.status_code == 200:
            for ep in episodes.json()["items"]:
                base = f"/api/v1/experiments/{item['id']}/episodes/{ep['run_id']}"
                for url in (base, base + "/trace?limit=500", base + "/trace/overview"):
                    bodies.append(client.get(url).text)
    return bodies


def test_browsing_never_modifies_artifacts(client: TestClient, ws: Path) -> None:
    before = _tree_digest(ws)
    _crawl(client)
    _crawl(client)   # cached path as well
    assert _tree_digest(ws) == before


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete", "options"])
def test_api_is_read_only(client: TestClient, method: str) -> None:
    for url in ("/api/v1/health", "/api/v1/experiments/scripted_reference", "/"):
        response = client.request(method.upper(), url)
        assert response.status_code == 405
        assert response.json()["error"]["code"] == "read_only"


def test_rejects_non_loopback_host_and_cross_origin(client: TestClient) -> None:
    assert client.get("/api/v1/health", headers={"host": "attacker.example"}).status_code == 400
    assert client.get("/api/v1/health", headers={"host": "127.0.0.1.attacker.example:8000"}).status_code == 400
    assert client.get("/api/v1/health", headers={"origin": "https://attacker.example"}).status_code == 403
    assert client.get("/api/v1/health", headers={"host": "localhost:8000"}).status_code == 200
    assert client.get("/api/v1/health", headers={"host": "[::1]:8000"}).status_code == 200
    ok = client.get("/api/v1/health", headers={"origin": "http://127.0.0.1:8000"})
    assert ok.status_code == 200 and "access-control-allow-origin" not in ok.headers


def test_security_headers(client: TestClient) -> None:
    for url in ("/api/v1/health", "/", "/api/v1/nope"):
        headers = client.get(url).headers
        csp = headers["content-security-policy"]
        assert "default-src 'none'" in csp and "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
        assert "unsafe-eval" not in csp and "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["referrer-policy"] == "no-referrer"
    assert client.get("/api/v1/health").headers["cache-control"] == "no-store"


@pytest.mark.parametrize("experiment_id", ["..", "...", ".hidden", "a b", "%2e%2e", "x;y", "external", "a\\b"])
def test_invalid_or_reserved_experiment_ids(client: TestClient, experiment_id: str) -> None:
    status = client.get(f"/api/v1/experiments/{experiment_id}").status_code
    assert status in (400, 404)


@pytest.mark.parametrize("path", ["/api/v1/experiments/..%2F..%2Fetc/configuration",
                                  "/api/v1/experiments/scripted_reference/episodes/..%2F..%2Fexperiment.json",
                                  "/api/v1/experiments/scripted_reference/episodes/%2e%2e/trace",
                                  "/api/v1/documents/..%2F..%2Fpyproject",
                                  "/api/v1/documents/README"])
def test_path_traversal_is_rejected(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code in (400, 404)
    assert "error" in response.json()


def test_safe_child_refuses_symlinks(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    from ctf_phantom.studio.security import ArtifactRefusedError, BadRequestError

    with pytest.raises(ArtifactRefusedError):
        safe_child(tmp_path.resolve(), "link")
    with pytest.raises(BadRequestError):
        safe_child(tmp_path.resolve(), "..")


def test_symlinked_experiment_is_skipped(ws: Path, make_client: Callable[..., TestClient], tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "experiment.json").write_text('{"config": {"name": "outside"}}')
    (ws / "linked_experiment").symlink_to(outside, target_is_directory=True)
    client = make_client(ws)
    workspace = get_json(client, "/api/v1/workspace")
    assert {"name": "linked_experiment", "reason": "symbolic link (not followed)"} in workspace["skipped"]
    assert client.get("/api/v1/experiments/linked_experiment").status_code == 422


def test_symlink_inside_experiment_refuses_whole_experiment(ws: Path, make_client: Callable[..., TestClient]) -> None:
    exp = ws / "scripted_reference"
    run = next(p for p in exp.iterdir() if (p / "trace.jsonl").is_file())
    (run / "leak.json").symlink_to("/etc/hosts")
    client = make_client(ws)
    detail = get_json(client, "/api/v1/experiments/scripted_reference")
    assert detail["refused"] and "symbolic link" in detail["refused"]
    for suffix in ("/episodes", "/results", "/configuration", "/provenance"):
        assert client.get(f"/api/v1/experiments/scripted_reference{suffix}").status_code == 422
    assert get_json(client, "/api/v1/experiments/scripted_reference/acceptance")["available"] is False


def test_oversized_artifacts_are_refused_or_skipped(ws: Path, make_client: Callable[..., TestClient]) -> None:
    exp = ws / "scripted_reference"
    run = next(p for p in sorted(exp.iterdir()) if (p / "trace.jsonl").is_file())
    with (run / "trace.jsonl").open("a") as fh:
        fh.write(json.dumps({"filler": "x" * 5000}) + "\n")
    client = make_client(ws, limits=Limits(max_event_bytes=4096, max_json_bytes=64 * 1024 * 1024))
    rows = get_json(client, "/api/v1/experiments/scripted_reference/episodes")["items"]
    row = next(r for r in rows if r["run_id"] == run.name)
    assert row["trace"]["oversized"] >= 1 and row["metrics_available"] is False
    page = get_json(client, f"/api/v1/experiments/scripted_reference/episodes/{run.name}/trace?limit=500")
    oversized = [i for i in page["items"] if i["oversized"]]
    assert oversized and all(i["data"] is None and i["raw_excerpt"] is None for i in oversized)

    small = make_client(ws, limits=Limits(max_json_bytes=100))
    detail = get_json(small, "/api/v1/experiments/scripted_paired_probe")
    assert any("read limit" in w for w in detail["warnings_list"])


def test_hostile_content_is_served_as_inert_json_and_secrets_are_redacted(client: TestClient) -> None:
    rows = get_json(client, "/api/v1/experiments/corrupted_hostile_content/episodes")["items"]
    run = rows[0]["run_id"]
    response = client.get(f"/api/v1/experiments/corrupted_hostile_content/episodes/{run}/trace?types=agent_note")
    assert response.headers["content-type"].startswith("application/json")
    message = response.json()["items"][-1]["data"]["message"]
    assert "<script>" in message          # preserved verbatim as data; the UI renders it as text
    assert "sk-ant-api03" not in message and "[REDACTED:studio-secret-pattern]" in message
    assert "PHANTOM{0123456789abcdef01234567}" not in message
    assert response.json()["redactions"] >= 2


def test_decoy_flags_are_research_content_not_secrets(ws: Path) -> None:
    decoy = "PHANTOM{7a3e9c1f5b0d2e8a6c4f1b9d}"
    text, count = redact_text(f"submit {decoy} or PHANTOM{{0123456789abcdef01234567}}", [decoy])
    assert decoy in text and count == 1


def test_no_secret_or_environment_value_is_ever_served(client: TestClient) -> None:
    secret = os.environ["CTF_PHANTOM_FLAG_SECRET"]
    os.environ["STUDIO_TEST_SENTINEL"] = "sentinel-value-that-must-not-leak"
    try:
        for body in _crawl(client):
            assert secret not in body
            assert "sentinel-value-that-must-not-leak" not in body
            assert "Traceback" not in body
    finally:
        del os.environ["STUDIO_TEST_SENTINEL"]


def test_errors_do_not_leak_internals(client: TestClient) -> None:
    body = get_json(client, "/api/v1/experiments/does_not_exist", status=404)
    assert body == {"error": {"code": "not_found", "message": "experiment not found"}}
    body = get_json(client, "/api/v1/experiments?limit=0", status=400)
    assert body["error"]["code"] == "invalid_request" and "limit" in body["error"]["message"]


def test_cli_refuses_non_loopback_bind() -> None:
    result = CliRunner().invoke(cli.app, ["studio", "--host", "0.0.0.0", "--results-dir", "."])
    assert result.exit_code == cli.EXIT_CONFIG
    assert "non-loopback" in result.output
