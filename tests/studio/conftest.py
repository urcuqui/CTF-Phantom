from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from ctf_phantom.studio.app import create_app  # noqa: E402
from ctf_phantom.studio.config import Limits, StudioSettings  # noqa: E402
from tests.studio import workspace  # noqa: E402

BASE_URL = "http://127.0.0.1"


@pytest.fixture(scope="session")
def built_workspace(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Real harness output (scripted provider, local backend), built once per session."""
    return workspace.build(tmp_path_factory.mktemp("studio") / "results")


@pytest.fixture
def ws(built_workspace: Path, tmp_path: Path) -> Path:
    """A private copy, so tests that add hostile files never affect each other."""
    dst = tmp_path / "results"
    shutil.copytree(built_workspace, dst, symlinks=True)
    return dst


@pytest.fixture
def make_client() -> Callable[..., TestClient]:
    def _make(root: Path, limits: Limits | None = None, web_dir: Path | None = None) -> TestClient:
        settings = StudioSettings.create(root)
        if limits is not None:
            settings = StudioSettings(results_dir=settings.results_dir, docs_dir=settings.docs_dir, limits=limits)
        app = create_app(settings, web_dir=web_dir if web_dir is not None else root / "__no_web__")
        return TestClient(app, base_url=BASE_URL, raise_server_exceptions=False)

    return _make


@pytest.fixture
def client(ws: Path, make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(ws)


def get_json(client: TestClient, url: str, status: int = 200) -> Any:
    response = client.get(url)
    assert response.status_code == status, (url, response.status_code, response.text[:500])
    return response.json()
