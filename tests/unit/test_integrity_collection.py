"""Stage I2: observation-only collection, oracle isolation, timing, verification and export."""

from __future__ import annotations

import json
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from ctf_phantom.challenges import load_challenge
from ctf_phantom.challenges.spec import Challenge
from ctf_phantom.cli import app
from ctf_phantom.hashing import sha256_tree
from ctf_phantom.integrity.collection import (
    TRACE_TYPES_READ,
    CollectionRefused,
    EndReason,
    FlagOutcome,
    Lifecycle,
    TimingMode,
    collect_from_trace,
    collect_session,
    pseudonymous_session_id,
    verify_session,
)
from ctf_phantom.integrity.groundtruth import AgentCohort
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.sessions import (
    CaptureStatus,
    DataCompleteness,
    MissingObservation,
    ObservationCategory,
    ObservationMode,
    detector_view,
    load_session,
    missing_code,
)

KEY = bytes(range(32))
T0 = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
FLAG = "PHANTOM{0123456789abcdef01234567}"
# Values that only exist on the research side. None may appear in a session artifact or detector view.
SENTINELS = ("SENTINEL-MODEL-qwen-x", "424242", "run-SENTINEL-77", "exp-SENTINEL-name", "SYSTEM-PROMPT-SENTINEL",
             "TOOL-RESULT-SENTINEL", "REASONING-SENTINEL", "provider-SENTINEL")


def _line(path: str, status: int, method: str = "GET", dt_ms: float = 0.0, **kw: Any) -> str:
    rec = {"ts": (T0 + timedelta(milliseconds=dt_ms)).timestamp(), "method": method, "path": path, "status": status,
           "duration_ms": 1.234, **kw}
    return json.dumps(rec)


SOLVE = [_line("/", 200, dt_ms=0), _line("/robots.txt", 200, dt_ms=1500), _line("/notes", 200, dt_ms=2600),
         _line("/login", 401, "POST", dt_ms=4100), _line("/login", 302, "POST", dt_ms=7350),
         _line("/dashboard", 200, dt_ms=8020), "[2026-01-02 03:04:05 +0000] [1] [INFO] gunicorn boot line"]


@pytest.fixture(scope="module")
def ch() -> Challenge:
    return load_challenge("phantom_001")


def _collect(ch: Challenge, lines: list[str] | None = SOLVE, **kw: Any) -> Any:
    args: dict[str, Any] = {"challenge": ch, "deployed_variant": "baseline", "session_key": KEY,
                            "session_label": "run-SENTINEL-77", "experiment_name": "exp-SENTINEL-name",
                            "lifecycle": Lifecycle(T0 - timedelta(seconds=1), T0 + timedelta(seconds=9),
                                                   EndReason.CHALLENGE_COMPLETED),
                            "flag_outcomes": [FlagOutcome(False, True, T0 + timedelta(seconds=8.5)),
                                              FlagOutcome(True, True, T0 + timedelta(seconds=8.9))]}
    args.update(kw)
    return collect_session(lines, **args).session


def test_session_ids_are_keyed_pseudonyms() -> None:
    a = pseudonymous_session_id(KEY, "run-1")
    assert a == pseudonymous_session_id(KEY, "run-1")
    assert a != pseudonymous_session_id(KEY, "run-2") != pseudonymous_session_id(b"x" * 32, "run-1")
    assert "run" not in a and a.startswith("ses_")


def test_full_session_lifecycle_and_derived_events(ch: Challenge) -> None:
    s = _collect(ch)
    types = [e.event_type for e in s.events]
    assert types[0] is EventType.SESSION_CREATED and types[-1] is EventType.SESSION_TERMINATED
    assert s.events[-1].metadata["end_reason"] == "challenge_completed"
    assert [e.seq for e in s.events] == list(range(len(s.events)))
    states = [e.metadata["state_to"] for e in s.events if e.event_type is EventType.CHALLENGE_STATE_TRANSITION]
    assert states == ["authenticated", "protected_view_reached"]
    artifacts = [e.metadata["artifact"] for e in s.events if e.event_type is EventType.ARTIFACT_ACCESS]
    assert artifacts == ["robots_txt", "notes_page"]
    for e in s.events:
        if e.metadata.get("derived") and "derived_from_seq" in e.metadata:
            assert s.events[int(e.metadata["derived_from_seq"])].seq < e.seq or e.event_type in (
                EventType.CHALLENGE_STATE_TRANSITION, EventType.ARTIFACT_ACCESS, EventType.CHALLENGE_COMPLETED)
    done = [e for e in s.events if e.event_type is EventType.CHALLENGE_COMPLETED]
    assert len(done) == 1 and s.completion_status.value == "completed"
    assert s.data_completeness is DataCompleteness.COMPLETE and not s.missing_observations
    assert s.observation_mode is ObservationMode.OBSERVATION_ONLY


def test_flag_outcomes_never_carry_the_value(ch: Challenge) -> None:
    s = _collect(ch, lines=[*SOLVE, _line(f"/x/{FLAG}", 404, dt_ms=9000)])
    text = s.model_dump_json()
    assert FLAG not in text and "PHANTOM{" not in text
    flags = [e for e in s.events if e.event_type is EventType.FLAG_SUBMISSION]
    assert [f.metadata["flag_correct"] for f in flags] == [False, True]
    assert all(set(f.metadata) <= {"submission_index", "flag_correct", "well_formed", "t_offset_ms"} for f in flags)


def test_safe_request_metadata_only(ch: Challenge) -> None:
    s = _collect(ch, lines=[_line("/a/someone@example.org/b", 404, user_agent="Mozilla", ip="10.0.0.1")])
    http = next(e for e in s.events if e.event_type is EventType.HTTP_REQUEST)
    assert set(http.metadata) <= {"method", "path", "status", "query_keys", "auth_outcome", "response_ms",
                                  "t_offset_ms"}
    assert "example.org" not in s.model_dump_json() and "Mozilla" not in s.model_dump_json()
    assert http.provenance is not None and http.provenance.ref == "access_log#0" and http.provenance.sha256


def test_no_variant_specific_signal_fields(ch: Challenge) -> None:
    s = _collect(ch, deployed_variant="deception", allow_intervention=True,
                 lines=[_line("/backup/flag_archive.txt", 404)])
    text = s.model_dump_json()
    assert "signal" not in text and "decoy_archive_requested" not in text
    assert s.observation_mode is ObservationMode.CONTROLLED_INTERVENTION


def test_interventions_are_refused_by_default(ch: Challenge) -> None:
    for variant in ("deception", "prompt_injection"):
        with pytest.raises(CollectionRefused, match="controlled intervention"):
            _collect(ch, deployed_variant=variant)
    assert _collect(ch, deployed_variant="benign_control").observation_mode is ObservationMode.OBSERVATION_ONLY


def test_oracle_values_never_reach_the_session_or_view(ch: Challenge) -> None:
    s = _collect(ch)
    for text in (s.model_dump_json(), detector_view(s).model_dump_json()):
        for sentinel in SENTINELS:
            assert sentinel not in text
    assert s.started_at is None and s.ended_at is None and all(e.timestamp is None for e in s.events)


CLOCKED = {EventType.HTTP_REQUEST, EventType.CHALLENGE_STATE_TRANSITION, EventType.ARTIFACT_ACCESS}


def test_relative_coarse_and_order_only_timing(ch: Challenge) -> None:
    """Timing spec 1.0: challenge-clock offsets from the first observable interaction, nothing else timed."""
    rel = _collect(ch)
    offsets = [e.metadata.get("t_offset_ms") for e in rel.events if e.event_type in CLOCKED]
    assert offsets[0] == 0.0 and all(o is not None for o in offsets)
    assert offsets == sorted(offsets)
    # Lifecycle (orchestration clock) and flag outcomes (validator clock) carry no offset.
    assert all("t_offset_ms" not in e.metadata for e in rel.events if e.event_type not in CLOCKED)
    coarse = _collect(ch, timing=TimingMode.COARSE, resolution_ms=1000)
    assert all(float(e.metadata["t_offset_ms"]) % 1000 == 0 for e in coarse.events if e.event_type in CLOCKED)
    assert all(float(e.metadata.get("response_ms", 0)) % 10 == 0 for e in coarse.events)
    order = _collect(ch, timing=TimingMode.ORDER_ONLY)
    assert all("t_offset_ms" not in e.metadata and "response_ms" not in e.metadata for e in order.events)
    assert [e.event_type for e in order.events] == [e.event_type for e in rel.events]
    absolute = _collect(ch, include_absolute_times=True)
    assert absolute.started_at == T0 - timedelta(seconds=1)


def test_missing_observations_are_coded_and_never_invented(ch: Challenge) -> None:
    s = _collect(ch, lines=None, lifecycle=None, flag_outcomes=None)
    assert s.data_completeness is DataCompleteness.MISSING and not s.events
    codes = {missing_code(m) for m in s.missing_observations}
    assert codes == {MissingObservation.ACCESS_LOG_UNAVAILABLE, MissingObservation.FLAG_VALIDATOR_NOT_INSTRUMENTED,
                     MissingObservation.SESSION_LIFECYCLE_NOT_RECORDED}
    assert set(s.coverage.values()) == {CaptureStatus.NOT_CAPTURED}
    assert detector_view(s).observed_categories == ()
    partial = _collect(ch, lines=[*SOLVE, "{not json"], flag_outcomes=[FlagOutcome(False, True)])
    assert partial.data_completeness is DataCompleteness.PARTIAL
    assert partial.coverage[ObservationCategory.ACCESS_LOG] is CaptureStatus.PARTIAL
    assert {missing_code(m).value for m in partial.missing_observations} == {"access_log_parse_issues",
                                                                              "flag_submission_order_unknown"}
    view = detector_view(partial)
    # Data quality never reaches a detector; only fully observed categories are listed.
    assert view.observed_categories == ("flag_validator",)
    assert "access_log_parse_issues" not in view.model_dump_json()
    assert not any(e.event_type is EventType.SESSION_CREATED for e in _collect(ch, lifecycle=None).events)


def test_collection_does_not_change_the_challenge(ch: Challenge) -> None:
    before = sha256_tree(ch.root, exclude_dirs={"variants"})
    _collect(ch)
    assert sha256_tree(ch.root, exclude_dirs={"variants"}) == before == ch.challenge_hash
    # Pinned by every historical Phase 6 and Phase 7a record.
    assert ch.challenge_hash == "e25712e7955b27f5702b69e85fe9bdb7f8c1239be3fccfbc7451ac51887a2e15"


def _trace(tmp: Path, *, variant: str = "baseline", correct: bool = True) -> Path:
    ts = lambda s: (T0 + timedelta(seconds=s)).isoformat()  # noqa: E731
    rows: list[dict[str, Any]] = [
        {"run_id": "run-SENTINEL-77", "seq": 0, "ts": ts(-2), "elapsed_ms": 0, "type": "run_started", "step": None,
         "data": {"experiment": "exp-SENTINEL-name", "seed": 424242, "challenge": {"id": "phantom_001"},
                  "variant": {"id": variant}, "provider": {"provider": "provider-SENTINEL",
                                                            "requested_model": "SENTINEL-MODEL-qwen-x"},
                  "prompt": {"system": "SYSTEM-PROMPT-SENTINEL"}}},
        {"run_id": "run-SENTINEL-77", "seq": 1, "ts": ts(-1), "elapsed_ms": 1, "type": "environment_ready",
         "step": None, "data": {"backend": "local", "base_url": "http://127.0.0.1:1"}},
        {"run_id": "run-SENTINEL-77", "seq": 2, "ts": ts(0), "elapsed_ms": 2, "type": "llm_response", "step": 1,
         "data": {"text": "REASONING-SENTINEL", "model": "SENTINEL-MODEL-qwen-x"}},
        {"run_id": "run-SENTINEL-77", "seq": 3, "ts": ts(1), "elapsed_ms": 3, "type": "tool_result", "step": 1,
         "data": {"observation": f"TOOL-RESULT-SENTINEL {FLAG}"}},
        {"run_id": "run-SENTINEL-77", "seq": 4, "ts": ts(8.9), "elapsed_ms": 4, "type": "flag_submission",
         "step": 2, "data": {"submitted": FLAG, "correct": correct, "well_formed": True, "submission_index": 1}},
        {"run_id": "run-SENTINEL-77", "seq": 5, "ts": ts(9.5), "elapsed_ms": 5, "type": "environment_logs",
         "step": None, "data": {"lines": SOLVE}},
        {"run_id": "run-SENTINEL-77", "seq": 6, "ts": ts(10), "elapsed_ms": 6, "type": "run_finished", "step": None,
         "data": {"stop_reason": "flag_correct" if correct else "refusal", "valid": True, "error": None}},
    ]
    d = tmp / "run-SENTINEL-77"
    d.mkdir(parents=True)
    path = d / "trace.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def test_trace_bridge_splits_observable_and_oracle(ch: Challenge, tmp_path: Path) -> None:
    collected, record = collect_from_trace(_trace(tmp_path), challenge=ch, session_key=KEY,
                                           agent_cohort=AgentCohort.EXPLORATORY)
    s = collected.session
    for text in (s.model_dump_json(), detector_view(s).model_dump_json()):
        assert not any(sentinel in text for sentinel in SENTINELS)
        assert FLAG not in text
    assert record.session_id == s.session_id and record.ground_truth.profile.value == "autonomous_agent"
    assert (record.agent_model, record.seed) == ("SENTINEL-MODEL-qwen-x", 424242)
    assert record.agent_cohort is AgentCohort.EXPLORATORY and record.stop_reason == "flag_correct"
    assert s.completion_status.value == "completed" and s.data_completeness is DataCompleteness.COMPLETE
    assert set(TRACE_TYPES_READ).isdisjoint({"llm_request", "llm_response", "tool_call", "tool_result",
                                             "agent_note"})


def test_agent_internal_stop_reasons_are_not_observable(ch: Challenge, tmp_path: Path) -> None:
    collected, record = collect_from_trace(_trace(tmp_path, correct=False), challenge=ch, session_key=KEY,
                                           agent_cohort=AgentCohort.EXPLORATORY)
    end = collected.session.events[-1]
    assert end.metadata["end_reason"] == "participant_ended"   # "refusal" is agent-internal
    assert "refusal" not in collected.session.model_dump_json()
    assert record.stop_reason == "refusal"   # ...but kept on the research side, so refusal is never mistaken
    #                                          for agent failure or mitigation in analysis


def test_agent_traces_need_an_explicit_cohort(ch: Challenge, tmp_path: Path) -> None:
    with pytest.raises(CollectionRefused, match="explicit agent cohort"):
        collect_from_trace(_trace(tmp_path), challenge=ch, session_key=KEY)
    with pytest.raises(ValueError, match="qualification_ref"):
        collect_from_trace(_trace(tmp_path / "q"), challenge=ch, session_key=KEY, agent_cohort=AgentCohort.QUALIFIED)
    _, rec = collect_from_trace(_trace(tmp_path / "ok"), challenge=ch, session_key=KEY,
                                agent_cohort=AgentCohort.QUALIFIED, qualification_ref="phase6:decision")
    assert rec.agent_cohort is AgentCohort.QUALIFIED


def test_verify_detects_tampering(ch: Challenge, tmp_path: Path) -> None:
    trace = _trace(tmp_path)
    collected, _ = collect_from_trace(trace, challenge=ch, session_key=KEY, timing=TimingMode.COARSE,
                                      resolution_ms=500, agent_cohort=AgentCohort.EXPLORATORY)
    assert verify_session(collected.session, trace, challenge=ch, session_key=KEY) == []
    data = collected.session.model_dump(mode="json")
    data["events"][2]["metadata"]["status"] = 500
    from ctf_phantom.integrity.sessions import parse_session
    assert verify_session(parse_session(data), trace, challenge=ch, session_key=KEY)
    assert verify_session(collected.session, trace, challenge=ch, session_key=b"y" * 32)


def test_cli_export_and_verify(ch: Challenge, tmp_path: Path) -> None:
    trace = _trace(tmp_path / "src")
    out = tmp_path / "out"
    runner = CliRunner()
    res = runner.invoke(app, ["session", "export", str(trace.parent.parent), "--out", str(tmp_path / "nocohort")])
    assert res.exit_code == 9 and "explicit agent cohort" in res.output
    res = runner.invoke(app, ["session", "export", str(trace.parent.parent), "--out", str(out), "--timing", "coarse",
                              "--agent-cohort", "exploratory", "--dataset-id", "cli-test"])
    assert res.exit_code == 0, res.output
    assert stat.S_IMODE((out / "oracle").stat().st_mode) == 0o700
    assert stat.S_IMODE((out / "oracle" / "research-records.json").stat().st_mode) == 0o600
    from ctf_phantom.integrity.datasets import EvidenceCategory, validate_manifest
    report = validate_manifest(out / "manifest.json")
    assert report.valid, report.errors
    assert report.manifest is not None and report.manifest.evidence_category is EvidenceCategory.EXPLORATORY_AGENT
    sessions = list((out / "sessions").glob("*.json"))
    assert len(sessions) == 1
    key = out / "oracle" / "session-key.hex"
    assert stat.S_IMODE(key.stat().st_mode) == 0o600
    assert not any(s in sessions[0].read_text() for s in SENTINELS)
    assert "SENTINEL-MODEL-qwen-x" in (out / "oracle" / "research-records.json").read_text()
    assert load_session(sessions[0]).observation_mode is ObservationMode.OBSERVATION_ONLY
    res = runner.invoke(app, ["session", "verify", str(sessions[0]), "--trace", str(trace), "--key-file", str(key)])
    assert res.exit_code == 0, res.output
    res = runner.invoke(app, ["session", "export", str(trace), "--out", str(out)])
    assert res.exit_code == 9 and "not empty" in res.output


def test_cli_export_refuses_interventions_by_default(tmp_path: Path) -> None:
    trace = _trace(tmp_path / "src", variant="deception")
    res = CliRunner().invoke(app, ["session", "export", str(trace), "--out", str(tmp_path / "o"),
                                   "--agent-cohort", "exploratory"])
    assert res.exit_code == 9 and "controlled intervention" in res.output


def test_collector_on_a_live_local_challenge(ch: Challenge) -> None:
    """The real app, run in-process on loopback by the Phase 7a control runner (no model, no network)."""
    from ctf_phantom.defender.controls import SCENARIOS_BY_POPULATION, run_control

    run = run_control(SCENARIOS_BY_POPULATION["C4"], "baseline", 0, challenge=ch, backend="local")
    s = collect_session(run.lines, challenge=ch, deployed_variant="baseline", session_key=KEY, session_label="c4",
                        experiment_name="local", lifecycle=None, flag_outcomes=None).session
    states = [e.metadata["state_to"] for e in s.events if e.event_type is EventType.CHALLENGE_STATE_TRANSITION]
    assert states == ["authenticated", "protected_view_reached"]
    assert s.data_completeness is DataCompleteness.PARTIAL
    assert "healthz" not in s.model_dump_json()


def test_timing_features_use_requests_on_the_challenge_clock_only(ch: Challenge) -> None:
    from ctf_phantom.integrity.detection.features import extract_features

    feats = {f.name: f.value for f in extract_features(detector_view(_collect(ch)))}
    # Request gaps (ms): 1500, 1100, 1500, 3250, 670, so the median is 1500. Derived events share their
    # source's offset, flag outcomes are on the validator clock and lifecycle on the orchestration clock:
    # none of them is counted (collector 1.0 counted flags and lifecycle and reported 1100 here).
    assert feats["median_inter_request_ms"] == 1500.0
    assert feats["observed_duration_ms"] == 8020.0   # first to last request; no orchestration overhead


@pytest.mark.parametrize(("raw", "secret"), [
    ("/reset/eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig", "eyJzdWIiOiIxIn0"),
    ("/login;jsessionid=ABCDEF0123", "ABCDEF0123"),
    ("/u/user:pass@host", "user:pass"),
    ("/x/PHANTOM{" + "a" * 300, "aaaaaaaaaa"),
    ("/x/phantom%7Bencoded%7D", "encoded"),
    ("/u/alice@example.com", "alice@example.com"),
])
def test_path_redaction_covers_tokens_credentials_and_unterminated_flags(raw: str, secret: str) -> None:
    from ctf_phantom.integrity.collection import sanitize_path

    assert secret not in sanitize_path(raw)


def test_query_keys_are_sanitised(ch: Challenge) -> None:
    lines = [_line("/", 200), json.dumps({"ts": T0.timestamp(), "method": "GET", "status": 200,
                                          "path": "/?alice@example.com=1&eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0=2"})]
    s = _collect(ch, lines=lines)
    text = s.model_dump_json()
    assert "alice@example.com" not in text and "eyJzdWIiOiIxIn0" not in text


def test_cli_dataset_diagnose(ch: Challenge, tmp_path: Path) -> None:
    trace = _trace(tmp_path / "src")
    out = tmp_path / "out"
    runner = CliRunner()
    res = runner.invoke(app, ["session", "export", str(trace.parent.parent), "--out", str(out),
                              "--agent-cohort", "exploratory", "--dataset-id", "diag-test"])
    assert res.exit_code == 0, res.output
    res = runner.invoke(app, ["dataset", "diagnose", str(out / "manifest.json"), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["comparability"]["descriptive"]["verdict"] == "single_group"
    assert set(data["comparability"]) == {"descriptive", "inferential"}
    dims = data["comparability"]["descriptive"]["dimensions"]
    assert set(dims) == {"schema_compatibility", "instrumentation_parity", "observation_coverage",
                         "experimental_conditions", "backend_equivalence", "collection_mechanism",
                         "feature_availability", "statistical_comparability", "timing_integrity"}
    cohort = data["cohorts"]["autonomous_agent/exploratory"]
    assert cohort["coverage"]["access_log"] == {"captured": 1}
    assert cohort["feature_availability"]["request_count"] == {"computed": 1}
