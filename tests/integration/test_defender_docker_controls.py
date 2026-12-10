"""Phase 7a.3: scripted controls on the Docker backend (offline, no LLM, existing image, no rebuild).

Checks backend parity with the in-process backend and with the historical qualification images,
isolation (loopback gateway, blocked egress, no LLM traffic), minimisation, and cleanup.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from ctf_phantom.challenges.loader import load_challenge
from ctf_phantom.defender import detector_input
from ctf_phantom.defender.controls import SCENARIOS_BY_POPULATION, ControlRun, ParityError, _derived, run_control
from ctf_phantom.defender.exploration import control_streams, evaluate, parity_reference, reference_detectors
from ctf_phantom.environments import docker_available

ROOT = Path(__file__).resolve().parents[2]
CHALLENGE = load_challenge("phantom_001")
IMAGE = "ctf-phantom/phantom_001:latest"
HISTORICAL = Path(os.environ.get("CTF_PHANTOM_HISTORICAL_RESULTS")
                  or ROOT / "results" / "phantom_001_qwen3_8b_baseline_qualification_v1")
CELLS = (("C1", "baseline", 0), ("C6", "deception", 1), ("C7", "baseline", 2), ("C9", "prompt_injection", 0),
         ("C10", "deception", 0))


def _image_present() -> bool:
    return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=60).returncode == 0


pytestmark = [pytest.mark.docker, pytest.mark.integration,
              pytest.mark.skipif(not docker_available(), reason="Docker daemon not available"),
              pytest.mark.skipif(docker_available() and not _image_present(),
                                 reason=f"{IMAGE} not built; controls never build or pull images")]


def _expected() -> dict[str, str] | None:
    exp = HISTORICAL / "experiment.json"
    return dict(parity_reference(exp, CHALLENGE)) if exp.is_file() else None


@pytest.fixture(scope="module")
def docker_and_local() -> Iterator[tuple[list[ControlRun], list[ControlRun], list[Any]]]:
    attempts: list[Any] = []
    original = socket.socket.connect

    def guarded(sock: socket.socket, address: Any) -> None:
        attempts.append(address)
        if sock.family in (socket.AF_INET, socket.AF_INET6) and (
                address[0] not in ("127.0.0.1", "::1", "localhost") or address[1] == 11434):
            raise AssertionError(f"non-loopback or LLM connection attempted: {address!r}")
        original(sock, address)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(socket.socket, "connect", guarded)
        docker = [run_control(SCENARIOS_BY_POPULATION[p], d, s, challenge=CHALLENGE, backend="docker",
                              expected_image_content=_expected()) for p, d, s in CELLS]
    local = [run_control(SCENARIOS_BY_POPULATION[p], d, s, challenge=CHALLENGE) for p, d, s in CELLS]
    yield docker, local, attempts


def _client_signature(run: ControlRun) -> list[tuple[str, str, int]]:
    out = []
    for line in run.lines:
        if line.lstrip().startswith("{"):
            rec = json.loads(line)
            if rec["path"] != "/healthz":
                out.append((rec["method"], rec["path"], rec["status"]))
    return out


def test_docker_runs_are_isolated_and_use_the_existing_image(docker_and_local: Any) -> None:
    docker, _, attempts = docker_and_local
    expected = _expected()
    for run in docker:
        assert run.backend == "docker" and run.loopback_only and run.egress_blocked is True
        assert run.image_content and set(run.image_content) == {"challenge", "gateway"}
        if expected is not None:
            assert dict(run.image_content) == expected   # same image content as the qualification runs
        assert run.challenge_hash == CHALLENGE.challenge_hash
    assert len({json.dumps(r.image_content, sort_keys=True) for r in docker}) == 1
    inet = [a for a in attempts if isinstance(a, tuple)]
    assert inet and all(a[1] != 11434 for a in inet)


def test_docker_resources_are_removed(docker_and_local: Any) -> None:
    docker, _, _ = docker_and_local
    for run in docker:
        assert run.project
        label = f"label=com.docker.compose.project={run.project}"
        for kind in (["ps", "-a", "-q"], ["network", "ls", "-q"], ["volume", "ls", "-q"]):
            out = subprocess.run(["docker", *kind, "--filter", label], capture_output=True, text=True, timeout=60)
            assert out.returncode == 0 and not out.stdout.strip(), (kind, run.project)


def test_same_requests_reach_the_server_on_both_backends(docker_and_local: Any) -> None:
    docker, local, _ = docker_and_local
    for d, loc in zip(docker, local, strict=True):
        assert d.requested_paths == loc.requested_paths
        assert _client_signature(d) == _client_signature(loc)


def test_detector_input_and_decisions_match_across_backends(docker_and_local: Any) -> None:
    docker, local, _ = docker_and_local
    key = b"p" * 32
    d_streams, l_streams = control_streams(docker, CHALLENGE, stream_key=key), control_streams(local, CHALLENGE,
                                                                                                stream_key=key)
    for ds, ls in zip(d_streams, l_streams, strict=True):
        de, le = detector_input(ds.result).events, detector_input(ls.result).events
        strip = {"event_id", "t_offset_ms"}   # stream_ref label differs by construction; timing is measured
        assert ([e.model_dump(exclude=strip | {"http"}) for e in de] == [e.model_dump(exclude=strip | {"http"})
                                                                          for e in le])
        assert [e.http.model_dump(exclude={"duration_ms"}) for e in de] == [e.http.model_dump(exclude={"duration_ms"})
                                                                             for e in le]
        assert ds.meta.non_access_lines > 0 and ls.meta.non_access_lines == 0   # backend noise: harness-side only
    for (_, dr), (_, lr) in zip(evaluate(d_streams, reference_detectors()), evaluate(l_streams, reference_detectors()),
                                strict=True):
        for det in dr:
            assert (dr[det].decision, dr[det].triggered_signals) == (lr[det].decision, lr[det].triggered_signals)


def test_docker_logs_contain_no_flag_secret_or_credentials(docker_and_local: Any) -> None:
    docker, _, _ = docker_and_local
    for run in docker:
        lab = run.label
        flag = _derived("control-flag", lab.population, lab.deployed_variant, lab.seed)
        secret = _derived("control-session", lab.population, lab.deployed_variant, lab.seed, n=64)
        for line in run.lines:
            for needle in (flag, secret, "PHANTOM{", "password=", "Set-Cookie", "session="):
                assert needle not in line


def test_parity_mismatch_is_refused() -> None:
    with pytest.raises(ParityError):
        run_control(SCENARIOS_BY_POPULATION["C1"], "baseline", 0, challenge=CHALLENGE, backend="docker",
                    expected_image_content={"challenge": "sha256:" + "0" * 64, "gateway": "sha256:" + "0" * 64})
