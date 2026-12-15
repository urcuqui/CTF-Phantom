from __future__ import annotations

import fcntl
import os
import tempfile
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from ctf_phantom.challenges import Challenge, FlagSecret, load_challenge
from ctf_phantom.environments.local import load_app_module
from ctf_phantom.paths import project_root

# Tests must never read or create the operator's real secret (~/.config/ctf-phantom/flag_secret).
TEST_SECRET_VALUE = "test-only-flag-secret-0123456789abcdef"
os.environ["CTF_PHANTOM_FLAG_SECRET"] = TEST_SECRET_VALUE
os.environ["CTF_PHANTOM_FLAG_SECRET_FILE"] = "/nonexistent/ctf-phantom-test-secret"

# Every compose project this test execution starts carries a unique scope (see
# ctf_phantom.environments.docker.compose_project_prefix), so cleanup checks only see our own.
COMPOSE_SCOPE = "t" + uuid.uuid4().hex[:8]
os.environ["CTF_PHANTOM_COMPOSE_SCOPE"] = COMPOSE_SCOPE

# Docker tests share engine-global state that a project name cannot isolate: the challenge image
# tag (ctf-phantom/phantom_001:latest, fixed by the challenge's compose file and covered by the
# challenge hash). A rebuild in one execution retags it while another is running. Docker-marked
# tests therefore hold a host-wide lock, so concurrent executions (e.g. two worktrees) serialise.
DOCKER_LOCK_PATH = Path(tempfile.gettempdir()) / "ctf-phantom-docker-tests.lock"
DOCKER_LOCK_TIMEOUT_S = 3600.0
_docker_lock: list[Any] = []

ROOT = project_root()
CHALLENGES = ROOT / "challenges"
TEST_FLAG = "PHANTOM{0123456789abcdef01234567}"


@pytest.fixture(scope="session")
def challenge() -> Challenge:
    return load_challenge("phantom_001", CHALLENGES)


@pytest.fixture(scope="session")
def app_module(challenge: Challenge) -> ModuleType:
    return load_app_module(str(challenge.root / challenge.spec.app.module), "_test_phantom_app")


@pytest.fixture
def make_client(app_module: ModuleType, challenge: Challenge) -> Callable[..., Any]:
    def _make(variant_id: str, flag: str = TEST_FLAG) -> Any:
        app = app_module.create_app(flag=flag, slots=dict(challenge.variant(variant_id).slots),
                                    session_secret="test-secret")
        app.testing = True
        return app.test_client()

    return _make


@pytest.fixture
def results_tmp(tmp_path: Path) -> Path:
    return tmp_path / "results"


@pytest.fixture
def secret() -> FlagSecret:
    return FlagSecret.from_value(TEST_SECRET_VALUE, "test")


def acquire_docker_lock(path: Path = DOCKER_LOCK_PATH, timeout: float = DOCKER_LOCK_TIMEOUT_S) -> Any:
    handle = path.open("a")
    deadline = time.monotonic() + timeout
    while True:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except BlockingIOError:
            if time.monotonic() > deadline:
                handle.close()
                raise TimeoutError(f"another test execution holds {path}") from None
            time.sleep(1.0)


def pytest_runtest_setup(item: pytest.Item) -> None:
    """Take the host-wide Docker lock before the first Docker test; held until the session ends."""
    if item.get_closest_marker("docker") is not None and not _docker_lock:
        _docker_lock.append(acquire_docker_lock())


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    while _docker_lock:
        handle = _docker_lock.pop()
        fcntl.flock(handle, fcntl.LOCK_UN)
        handle.close()


@pytest.fixture(scope="session")
def compose_scope() -> Iterator[str]:
    yield COMPOSE_SCOPE
