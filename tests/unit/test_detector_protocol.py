"""Phase 7a.3: consistency between the frozen detector evaluation protocol and the code."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from ctf_phantom.challenges.loader import load_challenge
from ctf_phantom.defender.adapter import ADAPTER_VERSION
from ctf_phantom.defender.controls import CRAWLER_POLICY, SCENARIOS
from ctf_phantom.defender.detectors import AuthenticationSequenceDetector, DecoySignalDetector
from ctf_phantom.defender.events import DEFENDER_SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / "docs" / "research" / "phase-7a-detector-evaluation-protocol.md"
QUALIFICATION = ROOT / "experiments" / "pilot" / "phantom_001_qwen3_8b_baseline_qualification.yaml"
AMENDMENT_1 = ROOT / "docs" / "research" / "phase-7a-protocol-amendment-1-c10.md"


@pytest.fixture(scope="module")
def registry() -> dict[str, Any]:
    text = PROTOCOL.read_text(encoding="utf-8")
    match = re.search(r"```json protocol-registry\n(.*?)\n```", text, re.S)
    assert match, "protocol registry block missing"
    data: dict[str, Any] = json.loads(match.group(1))
    return data


@pytest.fixture(scope="module")
def amendment() -> dict[str, Any]:
    match = re.search(r"```json amendment-registry\n(.*?)\n```", AMENDMENT_1.read_text(encoding="utf-8"), re.S)
    assert match, "amendment registry block missing"
    data: dict[str, Any] = json.loads(match.group(1))
    return data


def test_protocol_header_states_version_and_freeze(registry: dict[str, Any]) -> None:
    text = PROTOCOL.read_text(encoding="utf-8")
    assert text.startswith(f"# Phase 7a: detector evaluation protocol, version {registry['protocol_version']}")
    assert "FROZEN v1.0" in text and registry["agent_arm"] == "blocked_until_phase6_qualification"


def test_schema_and_adapter_versions_match(registry: dict[str, Any]) -> None:
    assert registry["schema_version"] == DEFENDER_SCHEMA_VERSION
    assert registry["adapter_version"] == ADAPTER_VERSION


def test_detector_versions_and_thresholds_match(registry: dict[str, Any]) -> None:
    dets = registry["detectors"]
    assert dets["decoy_signal"]["version"] == DecoySignalDetector.detector_version
    assert dets["auth_sequence"]["version"] == AuthenticationSequenceDetector.detector_version
    assert dets["auth_sequence"]["failure_threshold"] == AuthenticationSequenceDetector().failure_threshold
    # H4 is registered but must not exist as an implemented detector before held-out data.
    assert dets["unknown_path_probe"]["implemented"] is False
    import ctf_phantom.defender.detectors as module
    assert not any("unknown_path" in name.lower() or "pathprobe" in name.lower() for name in dir(module))


def test_control_catalogue_is_v1_plus_amendment_1(registry: dict[str, Any], amendment: dict[str, Any]) -> None:
    # C10 is registered by amendment 1, never added to the frozen v1.0 registry.
    assert "C10" not in registry["controls"]
    assert {**registry["controls"], **amendment["controls"]} == {s.population: list(s.deployments) for s in SCENARIOS}
    assert registry["not_realizable"] == [s.population for s in SCENARIOS if not s.realizable]
    assert registry["crawler"] == {"max_requests": CRAWLER_POLICY["max_requests"],
                                   "max_depth": CRAWLER_POLICY["max_depth"]}


def test_condition_pins_match_the_challenge_and_qualification(registry: dict[str, Any]) -> None:
    assert registry["challenge_hash"] == load_challenge("phantom_001").challenge_hash
    assert f"challenge_hash: {registry['challenge_hash']}" in QUALIFICATION.read_text(encoding="utf-8")
    assert registry["backend"] == "docker"
    assert set(registry["image_content"]) == {"challenge", "gateway"}


def test_held_out_seeds_are_disjoint_from_development_seeds(registry: dict[str, Any]) -> None:
    lo, hi = registry["sampling"]["control_seeds"]
    dlo, dhi = registry["sampling"]["development_seeds"]
    assert hi - lo + 1 == registry["sampling"]["control_n_per_cell"]
    assert set(range(lo, hi + 1)).isdisjoint(range(dlo, dhi + 1))


def test_registered_image_content_matches_the_qualification_record(registry: dict[str, Any]) -> None:
    import os
    hist = Path(os.environ.get("CTF_PHANTOM_HISTORICAL_RESULTS")
                or ROOT / "results" / "phantom_001_qwen3_8b_baseline_qualification_v1") / "experiment.json"
    if not hist.is_file():
        pytest.skip("historical results are git-ignored and not present")
    exp = json.loads(hist.read_text(encoding="utf-8"))
    assert registry["image_content"] == exp["environment_image_content"]
    assert registry["challenge_hash"] == exp["challenge_hash"]


def test_amendment_1_matches_the_c10_implementation(amendment: dict[str, Any]) -> None:
    from ctf_phantom.defender.controls import CONTROLS_VERSION, WORDLIST, WORDLIST_SHA256
    from ctf_phantom.defender.heldout import AUTH_ATTACK_POPULATIONS, HELDOUT_SEEDS
    assert amendment["amends_protocol"] == "1.0" and amendment["protocol_registration_commit"] == "e9fbdd1"
    assert amendment["wordlist_sha256"] == WORDLIST_SHA256 and amendment["wordlist_length"] == len(WORDLIST)
    assert len(set(WORDLIST)) == len(WORDLIST) and amendment["controls_version"] == CONTROLS_VERSION
    assert sorted(AUTH_ATTACK_POPULATIONS) == amendment["auth_attack_target_populations"]
    lo, hi = amendment["held_out_seeds"]
    assert (lo, hi) == (HELDOUT_SEEDS[0], HELDOUT_SEEDS[-1])
    text = AMENDMENT_1.read_text(encoding="utf-8")
    for path in WORDLIST:
        assert f"`{path}`" in text   # every entry is listed verbatim in the amendment


def test_amendment_review_status_controls_held_out_authorization(amendment: dict[str, Any]) -> None:
    from ctf_phantom.defender.heldout import (
        DEVELOPMENT_SEEDS,
        HELDOUT_SEEDS,
        authorized_populations,
        protocol_status,
    )
    status = protocol_status(ROOT)
    assert status["registered"] and status["amendments"]["amendment-1"]["frozen"]
    reviewed = status["amendments"]["amendment-1"]["reviewed"]
    assert reviewed == (amendment["review_status"] == "reviewed")
    assert "C10" in authorized_populations(status, DEVELOPMENT_SEEDS)
    assert ("C10" in authorized_populations(status, HELDOUT_SEEDS)) == reviewed
    unregistered = {**status, "registered": False}
    assert authorized_populations(unregistered, DEVELOPMENT_SEEDS) == ()


def test_amendment_2_is_frozen_procedural_and_keeps_registered_seeds(registry: dict[str, Any]) -> None:
    from ctf_phantom.defender.heldout import protocol_status
    text = (ROOT / "docs" / "research" / "phase-7a-protocol-amendment-2-heldout-rerun.md").read_text(encoding="utf-8")
    status = protocol_status(ROOT)["amendments"]["amendment-2"]
    assert status["present"] and status["frozen"]
    assert "1000–1019" in text and "phase7a_heldout_controls_v2" in text
    assert registry["sampling"]["control_seeds"] == [1000, 1019]   # unchanged by amendment 2
