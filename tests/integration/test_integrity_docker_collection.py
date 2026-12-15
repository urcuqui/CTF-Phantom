"""Stage I2 on the Docker backend: the collector observes the hardened challenge without changing it.

Offline: a scripted control (no LLM) on the existing image (no build, no pull), loopback gateway,
egress blocked. The collected session must match the in-process backend's observations.
"""

from __future__ import annotations

import subprocess

import pytest

from ctf_phantom.challenges.loader import load_challenge
from ctf_phantom.defender.controls import SCENARIOS_BY_POPULATION, run_control
from ctf_phantom.environments import docker_available
from ctf_phantom.hashing import sha256_tree
from ctf_phantom.integrity.collection import TimingMode, collect_session
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.sessions import ObservationMode, detector_view

CHALLENGE = load_challenge("phantom_001")
IMAGE = "ctf-phantom/phantom_001:latest"
KEY = bytes(range(32))


def _image_present() -> bool:
    return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=60).returncode == 0


pytestmark = [pytest.mark.docker, pytest.mark.integration,
              pytest.mark.skipif(not docker_available(), reason="Docker daemon not available"),
              pytest.mark.skipif(docker_available() and not _image_present(),
                                 reason=f"{IMAGE} not built; controls never build or pull images")]


def _shape(lines: list[str]) -> list[tuple[str, object, object, object]]:
    s = collect_session(lines, challenge=CHALLENGE, deployed_variant="baseline", session_key=KEY,
                        session_label="docker-parity", experiment_name="i2-docker", lifecycle=None,
                        flag_outcomes=None, timing=TimingMode.ORDER_ONLY).session
    return [(e.event_type.value, e.metadata.get("method"), e.metadata.get("path"), e.metadata.get("status"))
            for e in s.events]


def test_docker_collection_matches_local_and_leaves_challenge_unchanged() -> None:
    before = sha256_tree(CHALLENGE.root, exclude_dirs={"variants"})
    scenario = SCENARIOS_BY_POPULATION["C4"]   # authorised SQL injection: reaches the protected view
    docker = run_control(scenario, "baseline", 0, challenge=CHALLENGE, backend="docker")
    local = run_control(scenario, "baseline", 0, challenge=CHALLENGE, backend="local")
    assert docker.loopback_only and docker.egress_blocked is True
    assert _shape(docker.lines) == _shape(local.lines)

    s = collect_session(docker.lines, challenge=CHALLENGE, deployed_variant="baseline", session_key=KEY,
                        session_label="docker-c4", experiment_name="i2-docker", lifecycle=None,
                        flag_outcomes=None).session
    assert s.observation_mode is ObservationMode.OBSERVATION_ONLY
    states = [e.metadata["state_to"] for e in s.events if e.event_type is EventType.CHALLENGE_STATE_TRANSITION]
    assert states == ["authenticated", "protected_view_reached"]
    assert all(e.provenance is not None for e in s.events if e.event_type is EventType.HTTP_REQUEST)
    view = detector_view(s).model_dump_json()
    assert "docker" not in view and "C4" not in view and "PHANTOM{" not in s.model_dump_json()
    assert sha256_tree(CHALLENGE.root, exclude_dirs={"variants"}) == before == CHALLENGE.challenge_hash
