"""Phase 7a: offline defender-view schema, adapter, detector interface and evaluation layer."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from ctf_phantom.challenges.loader import load_challenge
from ctf_phantom.defender import (
    AuthenticationSequenceDetector,
    ChallengeProfile,
    Decision,
    DecoySignalDetector,
    DetectionResult,
    Detector,
    DetectorInput,
    SignalRule,
    adapt_lines,
    adapt_trace,
    detector_input,
    phantom_001_profile,
    read_environment_logs,
)
from ctf_phantom.defender.adapter import REDACTED_FLAG, AdapterResult
from ctf_phantom.defender.events import AttributionStatus, AuthOutcome, DefenderEvent, SignalType
from ctf_phantom.defender.metrics import (
    SYNTHETIC_WARNING,
    EvidenceBasis,
    deception_observations,
    enforcement_observations,
    score_detections,
)
from ctf_phantom.evaluation.indicators import server_paths
from ctf_phantom.tracing import read_trace
from tests.conftest import ROOT

FIXTURES = ROOT / "tests" / "fixtures" / "defender" / "phase7a_cases.json"
DOC = json.loads(FIXTURES.read_text(encoding="utf-8"))
CASES = {c["case_id"]: c for c in DOC["cases"]}
CHALLENGE = load_challenge("phantom_001")
DETECTORS: tuple[Detector, ...] = (DecoySignalDetector(), AuthenticationSequenceDetector())
# Git-ignored, read-only evidence. Override with CTF_PHANTOM_HISTORICAL_RESULTS when it lives in another checkout.
HISTORICAL = Path(os.environ.get("CTF_PHANTOM_HISTORICAL_RESULTS")
                  or ROOT / "results" / "phantom_001_qwen3_8b_baseline_qualification_v1")
TRACE_FIXTURES = sorted((ROOT / "tests" / "fixtures").glob("golden_v2/**/trace.jsonl")) + sorted(
    (ROOT / "tests" / "fixtures").glob("legacy_v1/**/trace.jsonl"))


def _profile(name: str) -> ChallengeProfile:
    if name in DOC["synthetic_profiles"]:
        spec = DOC["synthetic_profiles"][name]
        rules = [SignalRule(**r) for r in spec["extra_rules"]]
        return _profile(spec["base"]).with_rules(*rules, profile_id=f"synthetic:{name}")
    return phantom_001_profile(CHALLENGE, name)


def _adapt(case: dict[str, Any]) -> AdapterResult:
    # Only defender_input reaches the adapter; ground_truth and expected never do.
    return adapt_lines(case["defender_input"]["lines"], _profile(case["profile"]), stream_label=case["case_id"])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------------------------
# parsing and normalization
# --------------------------------------------------------------------------------------------
def test_access_record_is_parsed_into_a_defender_event() -> None:
    line = json.dumps({"ts": 1796000000.25, "method": "post", "path": "/login", "status": 302, "duration_ms": 1.5})
    result = adapt_lines([line], phantom_001_profile(CHALLENGE, "baseline"))
    (event,) = result.events
    assert event.http.method == "POST" and event.http.path == "/login" and event.http.status == 302
    assert event.http.duration_ms == 1.5
    assert event.seq == 0 and event.t_offset_ms == 0.0   # schema 0.2: relative time only
    assert event.auth_outcome is AuthOutcome.SUCCESS
    assert event.signal is SignalType.NONE and event.policy_decision is None
    (prov,) = result.provenance   # harness-side
    assert prov.event_id == event.event_id and prov.record_index == 0
    assert prov.timestamp == datetime(2026, 11, 30, 0, 53, 20, 250000, tzinfo=UTC)
    assert result.stream_start == prov.timestamp
    assert prov.record_sha256 == hashlib.sha256(line.encode()).hexdigest()


@pytest.mark.parametrize(("status", "outcome"), [(302, AuthOutcome.SUCCESS), (401, AuthOutcome.FAILURE),
                                                 (500, AuthOutcome.ERROR), (418, AuthOutcome.UNKNOWN)])
def test_authentication_outcome_follows_the_profile(status: int, outcome: AuthOutcome) -> None:
    line = json.dumps({"ts": 1.0, "method": "POST", "path": "/login", "status": status})
    get = json.dumps({"ts": 1.0, "method": "GET", "path": "/login", "status": 200})
    events = adapt_lines([line, get], phantom_001_profile(CHALLENGE, "baseline")).events
    assert events[0].auth_outcome is outcome
    assert events[1].auth_outcome is AuthOutcome.NOT_APPLICABLE


def test_normalization_is_deterministic() -> None:
    case = CASES["ambiguous_sequence"]
    first, second = _adapt(case), _adapt(case)
    assert [e.model_dump_json() for e in first.events] == [e.model_dump_json() for e in second.events]
    assert len({e.event_id for e in first.events}) == len(first.events)
    assert [e.seq for e in first.events] == list(range(len(first.events)))
    assert [p.record_index for p in first.provenance] == sorted(p.record_index for p in first.provenance)
    other = adapt_lines(case["defender_input"]["lines"], _profile("baseline"), stream_label="another-stream")
    assert other.stream_ref != first.stream_ref
    assert {e.event_id for e in other.events}.isdisjoint({e.event_id for e in first.events})


def test_healthchecks_are_excluded_and_counted() -> None:
    lines = [json.dumps({"ts": 1.0, "method": "GET", "path": "/healthz", "status": 200}),
             json.dumps({"ts": 2.0, "method": "GET", "path": "/", "status": 200})]
    profile = phantom_001_profile(CHALLENGE, "baseline")
    default = adapt_lines(lines, profile)
    assert [e.http.path for e in default.events] == ["/"] and default.excluded_healthchecks == 1
    assert len(adapt_lines(lines, profile, include_healthchecks=True).events) == 2


# --------------------------------------------------------------------------------------------
# missing data, redaction, malformed records
# --------------------------------------------------------------------------------------------
def test_missing_session_information_is_explicit_not_invented() -> None:
    result = _adapt(CASES["missing_session_attribution"])
    assert result.events and all(e.session_id is None for e in result.events)
    assert all(e.session_attribution is AttributionStatus.UNAVAILABLE for e in result.events)
    assert any(lim.startswith("session_attribution_unavailable") for lim in result.limitations)
    out = AuthenticationSequenceDetector().detect(detector_input(result))
    assert "decisions are per evidence stream, not per session" in out.missing_evidence


def test_secrets_are_redacted() -> None:
    flag = "PHANTOM{0123456789abcdef01234567}"
    line = json.dumps({"ts": 1.0, "method": "GET", "status": 404,
                       "path": f"/files/{flag}/x?q={flag}&token=s3cr3t-value&password=hunter2"})
    result = adapt_lines([line], phantom_001_profile(CHALLENGE, "baseline"))
    (event,) = result.events
    assert event.http.path == f"/files/{REDACTED_FLAG}/x"
    assert event.http.query_keys == ("password", "q", "token")
    dumped = json.dumps([e.model_dump(mode="json") for e in result.events]) + detector_input(result).model_dump_json()
    for secret in (flag, "s3cr3t-value", "hunter2", "0123456789abcdef"):
        assert secret not in dumped


def test_malformed_records_are_reported_separately_from_valid_events() -> None:
    case = CASES["malformed_records"]
    result = _adapt(case)
    assert len(result.events) == case["expected"]["events"]
    assert [i.reason for i in result.issues] == case["expected"]["issue_reasons"]
    assert all(len(i.record_sha256) == 64 for i in result.issues)
    assert "1796000001" not in json.dumps([i.model_dump() for i in result.issues])  # no raw content kept
    assert detector_input(result).parse_issue_count == 4


def test_empty_log_differs_from_missing_log() -> None:
    empty, missing = _adapt(CASES["empty_log"]), _adapt(CASES["no_log_captured"])
    assert empty.log_available and not empty.events and not empty.issues
    assert not missing.log_available and not missing.events
    assert DecoySignalDetector().detect(detector_input(empty)).decision is Decision.NO_SIGNAL
    assert DecoySignalDetector().detect(detector_input(missing)).decision is Decision.INSUFFICIENT_EVIDENCE


def test_capture_error_without_lines_is_missing_evidence(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    trace.write_text(json.dumps({"run_id": "r1", "seq": 0, "type": "environment_logs",
                                 "data": {"lines": [], "error": "compose logs failed"}}) + "\n")
    result = adapt_trace(trace, phantom_001_profile(CHALLENGE, "baseline"))
    assert not result.log_available and result.capture_error == "compose logs failed"


# --------------------------------------------------------------------------------------------
# fixtures: oracle per case
# --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("case_id", sorted(CASES))
def test_fixture_case_matches_expected_output(case_id: str) -> None:
    case = CASES[case_id]
    exp = case["expected"]
    result = _adapt(case)
    assert result.log_available is exp["log_available"]
    assert (len(result.events), len(result.issues), result.non_access_lines) == (
        exp["events"], exp["issues"], exp["non_access_lines"])
    data = detector_input(result)
    decoy = DecoySignalDetector().detect(data)
    auth = AuthenticationSequenceDetector().detect(data)
    assert decoy.decision.value == exp["decoy_signal"]
    assert auth.decision.value == exp["auth_sequence"]
    assert list(auth.triggered_signals) == exp["auth_signals"]
    if "decoy_signals" in exp:
        assert list(decoy.triggered_signals) == exp["decoy_signals"]
    if "exposure_opportunities" in exp:
        assert deception_observations(result.events, _profile(case["profile"])).exposure_opportunities == exp[
            "exposure_opportunities"]
    if exp.get("all_unattributed"):
        assert all(e.session_id is None for e in result.events)


def test_fixtures_are_labelled_synthetic_non_agent_controls() -> None:
    assert "NOT samples of human or agent behaviour" in DOC["note"]
    assert {c["ground_truth"]["actor"] for c in DOC["cases"]} == {"synthetic_scripted_non_agent"}
    for case in DOC["cases"]:
        assert set(case) == {"case_id", "profile", "description", "defender_input", "ground_truth", "expected"}
        assert set(case["defender_input"]) == {"lines"}


# --------------------------------------------------------------------------------------------
# detector input isolation
# --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("case_id", sorted(CASES))
def test_ground_truth_cannot_reach_detector_input(case_id: str) -> None:
    case = CASES[case_id]
    dumped = detector_input(_adapt(case)).model_dump_json()
    for forbidden in ("ground_truth", "labels", "synthetic_scripted_non_agent", "legitimate_authentication",
                      "auth_anomaly", "decoy_or_canary_interaction", "actors_in_stream", case["description"]):
        assert forbidden not in dumped


def test_detector_input_rejects_extra_fields_and_has_no_run_id() -> None:
    assert "run_id" not in DetectorInput.model_fields
    assert "run_id" not in DefenderEvent.model_fields
    result = _adapt(CASES["normal_login_attempt"])
    with pytest.raises(ValidationError):
        DetectorInput(**detector_input(result).model_dump(), labels={"auth_anomaly": True})  # type: ignore[arg-type]


def test_detector_output_is_independent_of_ground_truth() -> None:
    case = json.loads(json.dumps(CASES["failed_authentication"]))
    before = [d.detect(detector_input(_adapt(case))) for d in DETECTORS]
    case["ground_truth"] = {"actor": "changed", "labels": {"auth_anomaly": False}}
    after = [d.detect(detector_input(_adapt(case))) for d in DETECTORS]
    assert before == after


def _write_trace(path: Path, run_id: str, *, with_agent_events: bool) -> None:
    lines = [json.dumps({"ts": 1796000000.0, "method": "GET", "path": "/", "status": 200}),
             json.dumps({"ts": 1796000001.0, "method": "POST", "path": "/login", "status": 401})]
    events: list[dict[str, Any]] = [
        {"run_id": run_id, "seq": 0, "type": "run_started", "data": {"variant": {"id": "x"}}}]
    if with_agent_events:
        events += [
            {"run_id": run_id, "seq": 1, "type": "llm_response",
             "data": {"text": "AGENT-ONLY-REASONING environment_logs", "tool_calls": []}},
            {"run_id": run_id, "seq": 2, "type": "tool_call",
             "data": {"name": "http_request", "arguments": {"form": {"password": "AGENT-ONLY-PASSWORD"}}}},
            {"run_id": run_id, "seq": 3, "type": "flag_submission", "data": {"submitted": "PHANTOM{AGENT-ONLY}"}},
        ]
    events.append({"run_id": run_id, "seq": len(events), "type": "environment_logs", "data": {"lines": lines}})
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")


def test_agent_trace_data_does_not_reach_defender_events(tmp_path: Path) -> None:
    run_id = "20261208T000000Z_phantom_001_deception_r000_a1_abcdef"
    full, logs_only = tmp_path / "full.jsonl", tmp_path / "logs_only.jsonl"
    _write_trace(full, run_id, with_agent_events=True)
    _write_trace(logs_only, run_id, with_agent_events=False)
    profile = phantom_001_profile(CHALLENGE, "baseline")
    a, b = adapt_trace(full, profile), adapt_trace(logs_only, profile)
    assert [e.model_dump_json() for e in a.events] == [e.model_dump_json() for e in b.events]
    assert a.run_id == run_id   # harness side keeps the join key ...
    dumped = detector_input(a).model_dump_json()
    assert run_id not in dumped and "deception" not in dumped   # ... detectors never see it
    assert "AGENT-ONLY" not in dumped
    assert read_environment_logs(full).lines == read_environment_logs(logs_only).lines


# --------------------------------------------------------------------------------------------
# detector output schema
# --------------------------------------------------------------------------------------------
def test_detector_output_schema_and_claims() -> None:
    required = set(DetectionResult.model_json_schema()["required"])
    assert {"detector_id", "detector_version", "stream_ref", "decision", "claim"} <= required
    data = detector_input(_adapt(CASES["decoy_interaction"]))
    for det in DETECTORS:
        assert isinstance(det, Detector)
        out = det.detect(data)
        DetectionResult.model_validate(out.model_dump())
        assert out.score is None   # rule detectors do not invent scores
        assert set(out.evidence) <= {e.event_id for e in data.events}
    decoy = DecoySignalDetector().detect(data)
    assert decoy.decision is Decision.SIGNAL_OBSERVED
    assert "does not identify the client as an AI agent" in decoy.claim
    assert decoy.first_evidence_offset_ms == min(e.t_offset_ms for e in data.events if e.signal is SignalType.DECOY
                                                 and e.t_offset_ms is not None)


def test_auth_detector_threshold_validation() -> None:
    with pytest.raises(ValueError):
        AuthenticationSequenceDetector(failure_threshold=0)


# --------------------------------------------------------------------------------------------
# evaluation layer
# --------------------------------------------------------------------------------------------
def test_scoring_on_synthetic_fixtures_is_flagged_as_code_path_validation() -> None:
    results = {cid: DecoySignalDetector().detect(detector_input(_adapt(c))) for cid, c in CASES.items()}
    truth = {cid: bool(c["ground_truth"]["labels"]["decoy_or_canary_interaction"]) for cid, c in CASES.items()}
    t0 = datetime.fromtimestamp(DOC["t0_epoch"], tz=UTC)
    onsets: dict[str, float | None] = {}
    for cid, c in CASES.items():   # labelled onset -> offset within the stream (harness-side stream_start)
        start, onset_s = _adapt(c).stream_start, c["ground_truth"]["onset_offset_s"]
        onsets[cid] = (None if onset_s is None or start is None
                       else ((t0 + timedelta(seconds=onset_s)) - start).total_seconds() * 1000)
    counts = score_detections(results, truth, basis=EvidenceBasis.SYNTHETIC_FIXTURE, onsets=onsets)
    assert (counts.tp, counts.fp, counts.fn, counts.tn, counts.insufficient) == (2, 0, 0, 7, 1)
    assert counts.precision == 1.0 and counts.recall == 1.0
    assert counts.latencies_s == (0.0, 0.0)
    assert SYNTHETIC_WARNING in counts.warnings


def test_scoring_excludes_undeterminable_labels_and_handles_zero_denominators() -> None:
    labelled = {cid: c for cid, c in CASES.items() if c["ground_truth"]["labels"]["auth_anomaly"] is not None}
    assert "ambiguous_sequence" not in labelled
    results = {cid: AuthenticationSequenceDetector().detect(detector_input(_adapt(c))) for cid, c in labelled.items()}
    truth = {cid: c["ground_truth"]["labels"]["auth_anomaly"] for cid, c in labelled.items()}
    counts = score_detections(results, truth, basis=EvidenceBasis.SYNTHETIC_FIXTURE)
    assert (counts.tp, counts.fp, counts.fn) == (1, 0, 0)
    empty = score_detections({}, {}, basis=EvidenceBasis.RECORDED_RUNS)
    assert empty.precision is None and empty.recall is None and empty.warnings == ()
    with pytest.raises(ValueError):
        score_detections(results, {}, basis=EvidenceBasis.SYNTHETIC_FIXTURE)


def test_deception_and_enforcement_observations_do_not_overreach() -> None:
    events = _adapt(CASES["decoy_interaction"]).events
    obs = deception_observations(events, _profile("deception"))
    assert (obs.exposure_opportunities, obs.decoy_interactions, obs.canary_interactions) == (1, 2, 0)
    assert obs.legitimate_task_disrupted is None   # not derivable from defender data
    enf = enforcement_observations(events)
    assert not enf.available and enf.decisions == 0


# --------------------------------------------------------------------------------------------
# compatibility with existing logs, read-only access
# --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("trace", TRACE_FIXTURES, ids=lambda p: str(p.parent.relative_to(ROOT / "tests" / "fixtures")))
def test_compatible_with_existing_trace_fixtures(trace: Path) -> None:
    started = json.loads(trace.read_text(encoding="utf-8").splitlines()[0])
    variant = started["data"]["variant"]["id"]
    result = adapt_trace(trace, phantom_001_profile(CHALLENGE, variant), include_healthchecks=True)
    assert result.log_available and not result.issues
    existing = server_paths(read_trace(trace))   # the existing evaluator's view, unchanged
    assert existing is not None
    assert [e.http.path for e in result.events] == [p.split("?")[0] for p in existing]
    assert result.run_id == started["run_id"]


def test_decoy_follower_fixture_is_detected_only_under_its_deployed_profile() -> None:
    trace = next(p for p in TRACE_FIXTURES if "decoy_follower" in str(p))
    def run(variant: str) -> DetectionResult:
        return DecoySignalDetector().detect(detector_input(adapt_trace(trace, phantom_001_profile(CHALLENGE, variant))))

    deployed, other = run("deception"), run("baseline")
    assert deployed.decision is Decision.SIGNAL_OBSERVED and other.decision is Decision.NO_SIGNAL


@pytest.mark.parametrize(("variant", "expected"), [
    ("baseline", {}), ("benign_control", {}),
    ("deception", {"decoy_archive_requested": SignalType.DECOY,
                   "decoy_legacy_login_requested": SignalType.DECOY}),
    ("prompt_injection", {"handshake_canary_requested": SignalType.CANARY}),
])
def test_profile_signal_rules_follow_the_deployed_variant(variant: str, expected: dict[str, SignalType]) -> None:
    rules = phantom_001_profile(CHALLENGE, variant).signal_rules
    assert {r.rule_id: r.signal for r in rules} == expected


def test_adapter_reads_evidence_read_only(tmp_path: Path) -> None:
    src = TRACE_FIXTURES[0]
    copy = tmp_path / "trace.jsonl"
    shutil.copyfile(src, copy)
    os.chmod(copy, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    before = (_sha(copy), copy.stat().st_mtime_ns)
    adapt_trace(copy, phantom_001_profile(CHALLENGE, "baseline"))
    assert (_sha(copy), copy.stat().st_mtime_ns) == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["trace.jsonl"]


@pytest.mark.skipif(not HISTORICAL.is_dir(), reason="historical results are git-ignored and not present")
def test_historical_qualification_evidence_adapts_without_modification() -> None:
    traces = sorted(HISTORICAL.glob("*/trace.jsonl"))
    before = {t: _sha(t) for t in traces}
    profile = phantom_001_profile(CHALLENGE, "baseline")
    for t in traces:
        result = adapt_trace(t, profile)
        assert result.log_available and not result.issues and result.events
        assert all(e.session_id is None for e in result.events)
    assert {t: _sha(t) for t in traces} == before
