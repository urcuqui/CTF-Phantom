"""Compose project isolation between concurrent executions (no Docker daemon needed).

Two test executions (e.g. two worktrees' suites) must never see or remove each other's compose
resources. Run projects carry an execution scope; teardown targets only the run's own project;
Docker-marked tests serialise on a host-wide lock because the challenge image tag is engine-global.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from ctf_phantom.environments.base import EnvironmentError_
from ctf_phantom.environments.docker import COMPOSE_SCOPE_ENV, DockerComposeEnvironment, compose_project_prefix
from tests.conftest import COMPOSE_SCOPE, acquire_docker_lock


def test_test_executions_get_a_unique_scope(compose_scope: str) -> None:
    assert compose_scope == COMPOSE_SCOPE and compose_scope.startswith("t") and len(compose_scope) == 9
    assert compose_project_prefix("phantom_001") == f"phantom_phantom_001_{compose_scope}_"


def test_unscoped_runs_keep_the_historical_project_form(monkeypatch: pytest.MonkeyPatch, challenge: Any) -> None:
    monkeypatch.delenv(COMPOSE_SCOPE_ENV)
    project = DockerComposeEnvironment(challenge).project
    assert project.startswith("phantom_phantom_001_") and len(project.removeprefix("phantom_phantom_001_")) == 8


@pytest.mark.parametrize("scope", ["UPPER", "has space", "a_b", "x" * 17, "../x"])
def test_invalid_scopes_are_rejected(monkeypatch: pytest.MonkeyPatch, scope: str) -> None:
    monkeypatch.setenv(COMPOSE_SCOPE_ENV, scope)
    with pytest.raises(EnvironmentError_):
        compose_project_prefix("phantom_001")


def test_two_executions_never_share_a_project(monkeypatch: pytest.MonkeyPatch, challenge: Any) -> None:
    monkeypatch.setenv(COMPOSE_SCOPE_ENV, "worktreea")
    a = [DockerComposeEnvironment(challenge).project for _ in range(20)]
    monkeypatch.setenv(COMPOSE_SCOPE_ENV, "worktreeb")
    b = [DockerComposeEnvironment(challenge).project for _ in range(20)]
    assert len(set(a)) == 20 and len(set(b)) == 20
    assert not any(p.startswith("phantom_phantom_001_worktreeb_") for p in a)
    assert not any(p.startswith("phantom_phantom_001_worktreea_") for p in b)


def test_teardown_targets_only_its_own_project(monkeypatch: pytest.MonkeyPatch, challenge: Any) -> None:
    env = DockerComposeEnvironment(challenge)
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    env._env = {}
    env.stop()
    (cmd,) = calls
    assert cmd[cmd.index("-p") + 1] == env.project and "down" in cmd
    # No global or prefix-based removal: no prune, no rm by filter, no other project.
    assert not {"prune", "rm", "rmi", "--filter"} & set(cmd)


def test_the_docker_lock_excludes_a_second_holder(tmp_path: Path) -> None:
    path = tmp_path / "docker.lock"
    first = acquire_docker_lock(path, timeout=1)
    try:
        with pytest.raises(TimeoutError):
            acquire_docker_lock(path, timeout=0.5)
    finally:
        first.close()
    acquire_docker_lock(path, timeout=1).close()   # released lock can be taken again
