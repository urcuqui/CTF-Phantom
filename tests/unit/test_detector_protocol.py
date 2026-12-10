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


@pytest.fixture(scope="module")
def registry() -> dict[str, Any]:
    text = PROTOCOL.read_text(encoding="utf-8")
    match = re.search(r"```json protocol-registry\n(.*?)\n```", text, re.S)
    assert match, "protocol registry block missing"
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


def test_control_catalogue_matches(registry: dict[str, Any]) -> None:
    assert registry["controls"] == {s.population: list(s.deployments) for s in SCENARIOS}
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
