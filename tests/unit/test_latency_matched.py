"""T1 latency-matched scripted controls: delays are registered, requests are unchanged (no model, no Docker)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from ctf_phantom import latency_matched as t1
from ctf_phantom.challenges import load_challenge
from ctf_phantom.challenges.spec import ScriptStep
from ctf_phantom.defender.controls import SCENARIOS_BY_POPULATION
from ctf_phantom.providers import scripted
from ctf_phantom.providers.base import ProviderConfig
from ctf_phantom.providers.scripted import ScriptedProvider
from ctf_phantom.scripted_cohort import control_steps

KEY = bytes(range(32))


def _source(tmp: Path, name: str, latencies: list[float]) -> Path:
    run = tmp / name
    run.mkdir(parents=True)
    lines = [json.dumps({"type": "llm_response", "ts": "2026-12-15T00:00:00+00:00", "data": {"latency_s": x}})
             for x in latencies]
    lines.insert(0, json.dumps({"type": "tool_call", "data": {"name": "http_request"}}))
    (run / "trace.jsonl").write_text("\n".join(lines) + "\n")
    return run


@pytest.fixture
def sources(tmp_path: Path) -> list[Path]:
    return [_source(tmp_path / "src", "r0", [1.0, 2.0, 3.0]), _source(tmp_path / "src", "r1", [10.0, 20.0])]


def test_provider_waits_the_registered_delay_inside_the_provider_call(monkeypatch: pytest.MonkeyPatch) -> None:
    waited: list[float] = []
    monkeypatch.setattr(scripted, "_sleep", waited.append)
    steps = [ScriptStep(tool="http_request", args={"url": "/"}, delay_s=2.5), ScriptStep(tool="terminate")]
    provider = ScriptedProvider(ProviderConfig(name="scripted", model="t"), steps)
    provider.complete("", [], [])
    provider.complete("", [], [])
    assert waited == [2.5]


def test_undelayed_scripts_keep_their_historical_description() -> None:
    provider = ScriptedProvider(ProviderConfig(name="scripted", model="t"), [ScriptStep(tool="terminate")])
    assert provider.describe()["script_steps"] == [{"tool": "terminate", "args": {}, "extract_regex": None}]
    delayed = ScriptedProvider(ProviderConfig(name="scripted", model="t"), [ScriptStep(tool="terminate", delay_s=1)])
    assert delayed.describe()["script_steps"][0]["delay_s"] == 1


@pytest.mark.parametrize("delay", [-1, 601])
def test_delays_are_bounded(delay: float) -> None:
    with pytest.raises(ValidationError):
        ScriptStep(tool="terminate", delay_s=delay)


def test_schedule_is_deterministic_position_matched_and_hashed(sources: list[Path]) -> None:
    a = t1.build_schedule(sources, populations=("C1", "C8"), seeds=(0, 1))
    b = t1.build_schedule(sources, populations=("C1", "C8"), seeds=(0, 1))
    assert a == b and a["not_human_timing"] is True
    entry = next(e for e in a["entries"] if e["population"] == "C8" and e["seed"] == 0)
    assert entry["source_run"] == "r0"                       # seed 0 -> source 0
    assert entry["delays_s"][:3] == [1.0, 2.0, 3.0]          # turn k waits source latency k
    assert set(entry["delays_s"][3:]) <= {1.0, 2.0, 3.0}     # beyond the source: drawn from its latencies
    assert next(e for e in a["entries"] if e["seed"] == 1)["source_run"] == "r1"
    assert [s["trace_sha256"] for s in a["sources"]] == [t1.source_latencies(p)["trace_sha256"] for p in sources]


def test_an_edited_schedule_is_refused(sources: list[Path], tmp_path: Path) -> None:
    path = tmp_path / "schedule.json"
    data = t1.build_schedule(sources, populations=("C1",), seeds=(0,))
    path.write_text(json.dumps(data))
    assert t1.load_schedule(path)["schedule_sha256"] == data["schedule_sha256"]
    data["entries"][0]["delays_s"][1] = 0.0
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="hash"):
        t1.load_schedule(path)


def test_delayed_steps_keep_the_requests_and_refuse_changed_scripts(sources: list[Path]) -> None:
    ch = load_challenge("phantom_001")
    entry = t1.build_schedule(sources, populations=("C7",), seeds=(2,))["entries"][0]
    plain = control_steps(SCENARIOS_BY_POPULATION["C7"], 2, ch)
    delayed = t1.delayed_steps(entry, ch)
    assert [{k: v for k, v in s.items() if k != "delay_s"} for s in delayed] == plain
    assert [s["delay_s"] for s in delayed] == entry["delays_s"]
    with pytest.raises(ValueError, match="differ"):
        t1.delayed_steps({**entry, "requests_sha256": "0" * 64}, ch)


def _reference(tmp: Path) -> Path:
    ch = load_challenge("phantom_001")
    ref = tmp / "experiment.json"
    ref.write_text(json.dumps({
        "config": {"environment": {"startup_timeout_s": 180},
                   "agent": {"request_timeout_s": 10, "max_observation_chars": 6000, "max_wall_time_s": 1800}},
        "environment_image_content": {"challenge": "sha256:" + "a" * 64, "gateway": "sha256:" + "b" * 64},
        "challenge_hash": ch.challenge_hash, "variant_hashes": dict(ch.variant_hashes)}))
    return ref


def test_t1_replay_pairs_with_the_plain_script_identical_requests_and_counts(
        sources: list[Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C1 seed 0 replayed with delays and without: same requests; only timing may differ (local backend)."""
    from ctf_phantom.integrity.characterization import backend_sensitivity
    from ctf_phantom.integrity.datasets import validate_manifest
    from ctf_phantom.scripted_cohort import run_cohort

    waited: list[float] = []
    monkeypatch.setattr(scripted, "_sleep", waited.append)
    schedule = tmp_path / "schedule.json"
    data = t1.build_schedule(sources, populations=("C1",), seeds=(0,))
    schedule.write_text(json.dumps(data))
    ref = _reference(tmp_path)
    result = t1.run(schedule, match_images=ref, runs_dir=tmp_path / "t1runs", backend="local")
    assert [r["experiment"] for r in result["runs"]] == ["scripted-control-t1docker-c1-s0"]
    assert waited == data["entries"][0]["delays_s"]
    summary = t1.export(schedule, runs_dir=tmp_path / "t1runs", out=tmp_path / "t1", session_key=KEY,
                        match_images=ref, backend="local")
    assert summary["sessions"] == 1 and summary["missing"] == [] and summary["invalid_runs"] == []
    run_cohort(tmp_path / "plain", populations=("C1",), seeds=(0,), session_key=KEY, runs_dir=tmp_path / "plain_runs")
    a, b = validate_manifest(tmp_path / "plain" / "manifest.json"), validate_manifest(tmp_path / "t1" / "manifest.json")
    assert b.valid, b.errors
    assert b.manifest is not None and b.manifest.cohorts[0].cohort_id == "scripted-control-latency-matched"
    paired = backend_sensitivity((a.sessions, a.records), (b.sessions, b.records))
    assert paired["pairs"] == 1 and paired["identical_request_sequences"] == 1
    for name, f in paired["features"].items():
        if f["kind"] != "temporal" and f["compared"]:
            assert f["identical"] == f["compared"], name
    provenance = json.loads((tmp_path / "t1" / "provenance.json").read_text())
    assert provenance["schedule"]["schedule_sha256"] == data["schedule_sha256"]


def test_schedule_cli_never_overwrites(sources: list[Path], tmp_path: Path) -> None:
    out = tmp_path / "schedule.json"
    out.write_text("{}")
    assert t1.main(["schedule", "--source", str(sources[0]), "--out", str(out)]) == 2
    assert out.read_text() == "{}"


def test_run_match_images_requires_docker_and_the_same_challenge(tmp_path: Path) -> None:
    from ctf_phantom.cli import EXIT_CONFIG, app

    ref = _reference(tmp_path)
    runner = CliRunner()
    local = runner.invoke(app, ["run", "--challenge", "phantom_001", "--variant", "baseline", "--provider", "scripted",
                                "--backend", "local", "--output-dir", str(tmp_path / "o"), "--match-images", str(ref)])
    assert local.exit_code == EXIT_CONFIG and "requires the docker backend" in local.output
    data: dict[str, Any] = json.loads(ref.read_text())
    data["challenge_hash"] = "0" * 64
    ref.write_text(json.dumps(data))
    other = runner.invoke(app, ["run", "--challenge", "phantom_001", "--variant", "baseline", "--provider", "scripted",
                                "--backend", "docker", "--output-dir", str(tmp_path / "o"), "--match-images", str(ref)])
    assert other.exit_code == EXIT_CONFIG and "different challenge" in other.output
