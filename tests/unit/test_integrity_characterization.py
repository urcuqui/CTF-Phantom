"""Stage I3a descriptive characterisation, backend sensitivity and timing decomposition."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ctf_phantom.challenges import load_challenge
from ctf_phantom.challenges.spec import Challenge
from ctf_phantom.evaluation.timing_decomposition import decompose, summarize
from ctf_phantom.integrity.characterization import (
    TEMPORAL_FEATURES,
    backend_sensitivity,
    characterize,
    feature_kind,
    session_sequences,
)
from ctf_phantom.integrity.collection import FlagOutcome, Lifecycle, collect_session
from ctf_phantom.integrity.detection.features import FEATURE_NAMES
from ctf_phantom.integrity.groundtruth import AgentCohort, GroundTruthLabel, LabelSource, ResearchRecord
from ctf_phantom.integrity.sessions import SessionArtifact
from ctf_phantom.integrity.taxonomy import SolverProfile

KEY = bytes(range(32))
T0 = datetime(2026, 3, 4, 10, tzinfo=UTC)


@pytest.fixture(scope="module")
def ch() -> Challenge:
    return load_challenge("phantom_001")


def _session(ch: Challenge, label: str, requests: list[tuple[float, str, str, int]], *,
             flags: list[FlagOutcome] | None = None, logged: bool = True, backend: str = "docker") -> SessionArtifact:
    lines = [json.dumps({"ts": (T0 + timedelta(seconds=t)).timestamp(), "method": m, "path": p, "status": st})
             for t, m, p, st in requests]
    return collect_session(lines if logged else None, challenge=ch, deployed_variant="baseline", session_key=KEY,
                           session_label=label, experiment_name="e", flag_outcomes=flags if flags is not None else [],
                           lifecycle=Lifecycle(T0, T0 + timedelta(seconds=99)), environment_backend=backend).session


def _record(s: SessionArtifact, *, scripted: bool, ref: str = "experiment:x") -> ResearchRecord:
    return ResearchRecord(
        session_id=s.session_id,
        ground_truth=GroundTruthLabel(
            profile=SolverProfile.SCRIPTED_AUTOMATION if scripted else SolverProfile.AUTONOMOUS_AGENT,
            source=LabelSource.SCRIPTED_CONTROL if scripted else LabelSource.CONTROLLED_ASSIGNMENT, source_ref=ref),
        agent_cohort=None if scripted else AgentCohort.EXPLORATORY)


SOLVE = [(0.0, "GET", "/", 200), (1.0, "GET", "/login", 200), (2.0, "POST", "/login", 401),
         (3.0, "POST", "/login", 401), (4.0, "POST", "/login", 302), (5.0, "GET", "/dashboard", 200)]


def test_feature_kinds_separate_timing_from_non_timing() -> None:
    assert {"observed_duration_ms", "median_inter_request_ms"} == TEMPORAL_FEATURES
    assert {feature_kind(n) for n in FEATURE_NAMES} == {"temporal", "non_temporal", "outcome"}
    assert feature_kind("challenge_completed") == "outcome"


def test_characterize_reports_sessions_and_units_separately(ch: Challenge) -> None:
    agents = [_session(ch, f"a{i}", SOLVE, flags=[FlagOutcome(True, True, T0 + timedelta(seconds=6))])
              for i in range(3)]
    scripts = [_session(ch, f"s{i}", SOLVE[:2]) for i in range(4)]
    sessions = {s.session_id: s for s in agents + scripts}
    records = {s.session_id: _record(s, scripted=s in scripts) for s in agents + scripts}
    units = {s.session_id: "cfg" for s in agents} | {s.session_id: f"script-{i % 2}" for i, s in enumerate(scripts)}
    report = characterize(sessions, records, units)
    agent = report["cohorts"]["autonomous_agent/exploratory"]
    assert agent["sessions"] == 3 and agent["independent_units"] == 1
    rc = agent["features"]["request_count"]
    assert rc["over_sessions"]["median"] == 6 and rc["per_unit_medians"] == [6.0]   # one unit, one median
    assert report["cohorts"]["scripted_automation"]["independent_units"] == 2
    assert report["comparability"]["dimensions"]["statistical_comparability"]["status"] == "insufficient_units"
    assert "threshold" not in json.dumps(report["cohorts"])   # descriptive: no thresholds or scores
    assert agent["sequences"]["progression_milestones"]["completed"] == 3


def test_temporal_features_are_also_reported_on_verified_continuous_clocks_only(ch: Challenge) -> None:
    clean = _session(ch, "c", SOLVE)
    slept = _session(ch, "s", SOLVE)
    assert clean.collection is not None and slept.collection is not None
    def jump(s: SessionArtifact, seconds: float) -> SessionArtifact:
        assert s.collection is not None
        return s.model_copy(update={"collection": s.collection.model_copy(update={"clock_discontinuity_s": seconds})})

    clean, slept = jump(clean, 0.0), jump(slept, 600.0)
    sessions = {clean.session_id: clean, slept.session_id: slept}
    records = {sid: _record(s, scripted=False) for sid, s in sessions.items()}
    feats = characterize(sessions, records, {})["cohorts"]["autonomous_agent/exploratory"]["features"]
    assert feats["observed_duration_ms"]["over_sessions"]["n"] == 2
    assert feats["observed_duration_ms"]["over_sessions_verified_continuous_clock"]["n"] == 1
    assert "over_sessions_verified_continuous_clock" not in feats["request_count"]


def test_sequences_need_a_captured_access_log(ch: Challenge) -> None:
    seq = session_sequences(_session(ch, "x", SOLVE + [(6.0, "GET", "/dashboard", 200)]))
    assert seq is not None
    assert seq["request_sequence"][0] == "GET /" and seq["repeated_requests"] == 3   # 2 extra POSTs + 1 GET
    assert seq["longest_identical_run"] == 3
    assert "state:protected_view_reached" in seq["reached"]
    assert session_sequences(_session(ch, "y", SOLVE, logged=False)) is None          # unobservable, not empty


def test_backend_sensitivity_pairs_the_same_script_and_seed(ch: Challenge) -> None:
    local = [_session(ch, f"l{i}", [(0.0, "GET", "/", 200), (0.001, "GET", "/notes", 200)], backend="local")
             for i in range(2)]
    docker = [_session(ch, f"d{i}", [(0.0, "GET", "/", 200), (0.003, "GET", "/notes", 200)]) for i in range(2)]
    ref = ["experiment:scripted-control-c4-s0", "experiment:scripted-control-c4-s1"]
    dref = ["experiment:scripted-control-docker-c4-s0", "experiment:scripted-control-docker-c4-s1"]
    def side(sessions: list[SessionArtifact], refs: list[str]) -> tuple[dict[str, SessionArtifact],
                                                                       dict[str, ResearchRecord]]:
        return ({s.session_id: s for s in sessions},
                {s.session_id: _record(s, scripted=True, ref=r) for s, r in zip(sessions, refs, strict=True)})

    a, b = side(local, ref), side(docker, dref)
    result = backend_sensitivity(a, b)
    assert result["pairs"] == 2 and result["identical_request_sequences"] == 2
    assert result["features"]["request_count"]["identical"] == 2
    duration = result["features"]["observed_duration_ms"]
    assert duration["identical"] == 0 and duration["difference_b_minus_a"]["median"] == pytest.approx(2.0)


def _trace(tmp: Path, *, sleep_s: float = 0.0) -> Path:
    rows = []
    t = T0
    for step in range(3):
        rows.append({"type": "llm_response", "ts": (t + timedelta(seconds=10)).isoformat(),
                     "data": {"latency_s": 10.0}})
        t += timedelta(seconds=10 + (sleep_s if step == 1 else 0.0))
        rows.append({"type": "tool_call", "ts": (t + timedelta(milliseconds=5)).isoformat(),
                     "data": {"name": "http_request", "arguments": {"secret": "never read"}}})
    d = tmp / "run"
    d.mkdir()
    (d / "trace.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return d / "trace.jsonl"


def test_timing_decomposition_attributes_gaps_to_inference(tmp_path: Path) -> None:
    run = decompose(_trace(tmp_path))
    assert run["http_tool_calls"] == 3 and run["window_s"] == pytest.approx(20.0)
    assert run["inference_share"] == pytest.approx(1.0)
    assert all(g["other_s"] == pytest.approx(0.0) for g in run["gaps"])
    assert summarize([run])["runs"] == 1


def test_timing_decomposition_exposes_time_outside_inference(tmp_path: Path) -> None:
    run = decompose(_trace(tmp_path, sleep_s=300.0))
    assert run["inference_share"] < 0.1     # the 300 s is not model latency (e.g. host sleep)
    assert max(g["other_s"] for g in run["gaps"]) == pytest.approx(300.0)


def test_observable_error_recovery_counts_changed_requests_after_a_client_error(ch: Challenge) -> None:
    seq = session_sequences(_session(ch, "r", SOLVE + [(6.0, "GET", "/missing", 404), (7.0, "GET", "/missing", 404),
                                                       (8.0, "GET", "/", 200)]))
    assert seq is not None
    # 401 -> identical POST (no), 401 -> POST /login 302 (identical request text: no), 404 -> identical (no),
    # 404 -> GET / (yes). Four 4xx responses in total.
    assert seq["client_error_responses"] == 4 and seq["error_recoveries"] == 1
    clean = session_sequences(_session(ch, "c", [(0.0, "GET", "/", 200), (1.0, "GET", "/login", 200)]))
    assert clean is not None and clean["client_error_responses"] == 0 and clean["error_recoveries"] == 0
