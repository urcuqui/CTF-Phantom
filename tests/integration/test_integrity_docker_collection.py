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


def test_docker_scripted_cohort_runs_on_matched_images_and_compares_with_docker_agents(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Scripted controls on Docker reuse the reference experiment's images by content ID, record them,
    and are experimentally matched (on recorded conditions) with agent sessions on the same images."""
    import json

    from ctf_phantom.environments.docker import image_inspect
    from ctf_phantom.images import content_id
    from ctf_phantom.integrity.datasets import validate_manifest
    from ctf_phantom.integrity.diagnostics import comparability
    from ctf_phantom.scripted_cohort import run_cohort

    gateway = ("nginxinc/nginx-unprivileged:1.27-alpine"
               "@sha256:65e3e85dbaed8ba248841d9d58a899b6197106c23cb0ff1a132b7bfe0547e4c0")
    if subprocess.run(["docker", "image", "inspect", gateway], capture_output=True, timeout=60).returncode != 0:
        pytest.skip("gateway image not present; controls never pull")
    images = {"challenge": content_id(image_inspect(IMAGE)), "gateway": content_id(image_inspect(gateway))}
    reference = tmp_path / "experiment.json"   # stands in for the agent experiment's record
    reference.write_text(json.dumps({
        "config": {"environment": {"startup_timeout_s": 180.0},
                   "agent": {"request_timeout_s": 10.0, "max_observation_chars": 6000}},
        "environment_image_content": images, "challenge_hash": CHALLENGE.challenge_hash,
        "variant_hashes": dict(CHALLENGE.variant_hashes)}))
    summary = run_cohort(tmp_path / "ds", populations=("C4",), seeds=(0,), session_key=KEY,
                         runs_dir=tmp_path / "runs", backend="docker", match_images=reference)
    report = validate_manifest(tmp_path / "ds" / "manifest.json")
    assert report.valid, report.errors
    (session,) = report.sessions.values()
    assert session.collection is not None and session.collection.environment_backend == "docker"
    assert session.collection.environment_images == images
    provenance = json.loads((tmp_path / "ds" / "provenance.json").read_text())
    assert provenance["reference_experiment"]["image_content"] == images and summary["backend"] == "docker"
    agent_like = session.model_copy(update={"session_id": "s-other"})
    verdict = comparability({"scripted_automation": [session], "autonomous_agent/exploratory": [agent_like]})
    assert verdict["dimensions"]["backend_equivalence"]["status"] == "match"
    tampered = tmp_path / "tampered.json"
    tampered.write_text(reference.read_text().replace(images["challenge"], "sha256:" + "0" * 64))
    with pytest.raises(Exception, match="do not match"):
        run_cohort(tmp_path / "ds2", populations=("C4",), seeds=(0,), session_key=KEY,
                   runs_dir=tmp_path / "runs2", backend="docker", match_images=tampered)
