"""Offline image reuse (``prepare_images(reuse_content=...)``): no pull, no build, exact content match.

Used to run Docker scripted controls on the very images an earlier (agent) experiment used. The
Docker CLI is replaced by a fake that records every command, so these tests need no daemon.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any

import pytest

from ctf_phantom.challenges import load_challenge
from ctf_phantom.environments import base as env_base
from ctf_phantom.environments import docker as docker_env
from ctf_phantom.environments import prepare_backend
from ctf_phantom.images import content_id

LAYER = "sha256:" + "1" * 64


def _inspect(image_id: str, cmd: str) -> dict[str, Any]:
    return {"Id": image_id, "Os": "linux", "Architecture": "arm64", "RootFS": {"Layers": [LAYER]},
            "Config": {"Cmd": [cmd], "Labels": {}}}


INSPECT = {"ctf-phantom/phantom_001:latest": _inspect("sha256:" + "a" * 64, "gunicorn"),
           "gateway-ref": _inspect("sha256:" + "b" * 64, "nginx")}
EXPECTED = {"challenge": content_id(INSPECT["ctf-phantom/phantom_001:latest"]),
            "gateway": content_id(INSPECT["gateway-ref"])}


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    seen: list[list[str]] = []

    def fake_run(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        seen.append(cmd)
        if cmd[:3] == ["docker", "image", "inspect"]:
            return subprocess.CompletedProcess(cmd, 0, json.dumps([INSPECT[cmd[3]]]), "")
        if "config" in cmd:
            services = {"challenge": {"image": "ctf-phantom/phantom_001:latest"}, "gateway": {"image": "gateway-ref"}}
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"services": services}), "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(docker_env.subprocess, "run", fake_run)
    monkeypatch.setattr(docker_env, "docker_available", lambda: True)
    return seen


def test_reuse_never_pulls_or_builds_and_returns_the_matched_images(calls: list[list[str]]) -> None:
    images, contents = docker_env.prepare_images(load_challenge("phantom_001"), reuse_content=EXPECTED)
    assert contents == EXPECTED
    assert images == {"challenge": "sha256:" + "a" * 64, "gateway": "sha256:" + "b" * 64}
    assert not any("pull" in c or "build" in c for c in calls)


def test_reuse_refuses_images_with_different_content(calls: list[list[str]]) -> None:
    wrong = {**EXPECTED, "challenge": "sha256:" + "f" * 64}
    with pytest.raises(env_base.EnvironmentError_, match="do not match"):
        docker_env.prepare_images(load_challenge("phantom_001"), reuse_content=wrong)
    assert not any("pull" in c or "build" in c for c in calls)


def test_default_preparation_still_pulls_and_builds(calls: list[list[str]]) -> None:
    docker_env.prepare_images(load_challenge("phantom_001"))
    assert any("pull" in c for c in calls) and any("build" in c for c in calls)


def test_reuse_is_docker_only() -> None:
    with pytest.raises(ValueError, match="docker backend only"):
        prepare_backend("local", load_challenge("phantom_001"), reuse_content=EXPECTED)
