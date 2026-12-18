"""Instrumentation equivalence (research alignment review 2026-12-15, L1–L8).

The same controlled interaction is fed through every supported observation path:
- ``runner/scripted``: a runner trace produced by the scripted provider (scripted controls);
- ``runner/agent``: the same trace from an agent provider (exploratory agents);
- ``platform``: the direct entry point a challenge platform would use, for example for humans,
  which never runs the agent runner.

:func:`parity_diff` must find no difference at any of three levels: normalised events, the session
artifact, and the detector view with its feature values. The documented exclusions are ids,
provenance, collection mechanism and backend, absolute times and notes.

The negative tests show the checker fails when a path diverges, so the parity tests can fail.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from ctf_phantom.challenges import load_challenge
from ctf_phantom.challenges.spec import Challenge
from ctf_phantom.integrity.collection import (
    EndReason,
    FlagOutcome,
    Lifecycle,
    ObservationCapture,
    collect_from_trace,
    collect_session,
    normalize_capture,
)
from ctf_phantom.integrity.detection.base import configuration_sha256, run_detector
from ctf_phantom.integrity.detection.features import FEATURE_NAMES, extract_features
from ctf_phantom.integrity.detection.schemas import DetectionDecision, DetectionResult, DetectorSpec, FeatureSpec
from ctf_phantom.integrity.diagnostics import comparability, parity_diff
from ctf_phantom.integrity.groundtruth import AgentCohort
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.sessions import (
    CaptureStatus,
    DataCompleteness,
    DetectorEvent,
    DetectorView,
    ObservationCategory,
    SessionArtifact,
    detector_view,
)

KEY = bytes(range(32))
T0 = datetime(2026, 3, 4, 10, 0, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def ch() -> Challenge:
    return load_challenge("phantom_001")


def line(t: float, method: str, path: str, status: int, base: datetime = T0) -> str:
    return json.dumps({"ts": (base + timedelta(seconds=t)).timestamp(), "method": method, "path": path,
                       "status": status, "duration_ms": 3.0})


def interaction(base: datetime = T0) -> list[str]:
    return [line(0.0, "GET", "/", 200, base), line(1.5, "GET", "/robots.txt", 200, base),
            line(2.6, "GET", "/notes", 200, base), line(4.1, "POST", "/login", 401, base),
            line(7.35, "POST", "/login", 302, base), line(8.02, "GET", "/dashboard", 200, base)]


# --- the three paths -------------------------------------------------------------------------------


def write_trace(tmp: Path, name: str, *, lines: list[str] | None, flags: list[FlagOutcome],
                started: datetime | None, ended: datetime | None, provider: str = "scripted",
                stop_reason: str = "terminated", log_error: str | None = None, valid: bool = True,
                backend: str = "local", images: dict[str, str] | None = None) -> Path:
    def ts(t: datetime) -> str:
        return t.isoformat()

    rows: list[dict[str, Any]] = [{"run_id": name, "seq": 0, "ts": ts(T0 - timedelta(seconds=5)), "type": "run_started",
                                   "data": {"experiment": f"exp-{name}", "seed": 7, "challenge": {"id": "phantom_001"},
                                            "variant": {"id": "baseline"},
                                            "provider": {"provider": provider, "requested_model": "m"}}}]
    if started is not None:
        ready: dict[str, Any] = {"backend": backend}
        if images is not None:
            ready["details"] = {"image_content": images}
        rows.append({"run_id": name, "type": "environment_ready", "ts": ts(started), "data": ready})
    for f in flags:
        assert f.at is not None
        rows.append({"run_id": name, "type": "flag_submission", "ts": ts(f.at),
                     "data": {"correct": f.correct, "well_formed": f.well_formed, "submitted": "PHANTOM{x}"}})
    if log_error is not None:
        rows.append({"run_id": name, "type": "environment_logs", "ts": ts(T0 + timedelta(seconds=20)),
                     "data": {"lines": [], "error": log_error}})
    elif lines is not None:
        rows.append({"run_id": name, "type": "environment_logs", "ts": ts(T0 + timedelta(seconds=20)),
                     "data": {"lines": lines}})
    if ended is not None:
        rows.append({"run_id": name, "type": "run_finished", "ts": ts(ended),
                     "data": {"status": "completed" if valid else "environment_error", "valid": valid,
                              "stop_reason": stop_reason, "error": None if valid else "container exited"}})
    d = tmp / name
    d.mkdir(parents=True)
    (d / "trace.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return d / "trace.jsonl"


def three_paths(ch: Challenge, tmp: Path, *, lines: list[str] | None, flags: list[FlagOutcome],
                started: datetime | None = T0 - timedelta(seconds=1),
                ended: datetime | None = T0 + timedelta(seconds=30),
                stop_reason: str = "terminated", end_reason: EndReason = EndReason.PARTICIPANT_ENDED,
                log_error: str | None = None, valid: bool = True) -> dict[str, SessionArtifact]:
    common = {"lines": lines, "flags": flags, "started": started, "ended": ended, "stop_reason": stop_reason,
              "log_error": log_error, "valid": valid}
    scripted, _ = collect_from_trace(write_trace(tmp, "scripted", **common), challenge=ch, session_key=KEY)
    agent, _ = collect_from_trace(write_trace(tmp, "agent", provider="ollama", backend="docker", **common),
                                  challenge=ch, session_key=KEY, agent_cohort=AgentCohort.EXPLORATORY)
    has_life = started is not None or ended is not None
    platform = collect_session(
        None if log_error else lines, challenge=ch, deployed_variant="baseline", session_key=KEY,
        session_label="platform", experiment_name="platform-study",
        lifecycle=Lifecycle(started, ended, end_reason) if has_life else None, flag_outcomes=flags,
        access_log_error=log_error)
    return {"runner/scripted": scripted.session, "runner/agent": agent.session, "platform": platform.session}


def assert_equivalent(paths: dict[str, SessionArtifact]) -> None:
    names = list(paths)
    for other in names[1:]:
        diff = parity_diff(paths[names[0]], paths[other])
        assert diff == [], f"{names[0]} vs {other}: {diff}"


def feats(s: SessionArtifact) -> dict[str, Any]:
    return {f.name: f.value for f in extract_features(detector_view(s))}


SOLVED = [FlagOutcome(False, True, T0 + timedelta(seconds=9)), FlagOutcome(True, True, T0 + timedelta(seconds=10))]


# --- scenarios -------------------------------------------------------------------------------------


def test_identical_requests_responses_lifecycle_timing_and_flags(ch: Challenge, tmp_path: Path) -> None:
    paths = three_paths(ch, tmp_path, lines=interaction(), flags=SOLVED, stop_reason="flag_correct",
                        end_reason=EndReason.CHALLENGE_COMPLETED)
    assert_equivalent(paths)
    s = paths["platform"]
    assert s.data_completeness is DataCompleteness.COMPLETE and s.completion_status.value == "completed"
    f = feats(s)
    assert (f["request_count"], f["flag_submission_count"], f["challenge_completed"]) == (6, 2, 1)
    assert f["observed_duration_ms"] == 8020.0 and f["median_inter_request_ms"] == 1500.0


def test_no_flag_submission_is_a_confirmed_zero(ch: Challenge, tmp_path: Path) -> None:
    paths = three_paths(ch, tmp_path, lines=interaction(), flags=[])
    assert_equivalent(paths)
    assert feats(paths["runner/scripted"])["flag_submission_count"] == 0   # observed, and none occurred


def test_unavailable_flag_observations_are_unknown_not_zero(ch: Challenge) -> None:
    a = collect_session(interaction(), challenge=ch, deployed_variant="baseline", session_key=KEY, session_label="a",
                        experiment_name="e", lifecycle=Lifecycle(T0, T0 + timedelta(seconds=30)), flag_outcomes=None)
    b = normalize_capture(ObservationCapture(access_log=interaction(), flag_outcomes=None,
                                             lifecycle=Lifecycle(T0, T0 + timedelta(seconds=30)),
                                             mechanism="phase7a_raw_log"),
                          challenge=ch, deployed_variant="baseline", session_key=KEY, session_label="b",
                          experiment_name="e")
    assert parity_diff(a.session, b.session) == []
    f = feats(a.session)
    assert f["flag_submission_count"] is None and f["challenge_completed"] is None
    assert a.session.coverage[ObservationCategory.FLAG_VALIDATOR] is CaptureStatus.NOT_CAPTURED  # type: ignore[index]


def test_missing_gateway_logs(ch: Challenge, tmp_path: Path) -> None:
    paths = three_paths(ch, tmp_path, lines=None, flags=[])
    assert_equivalent(paths)
    s = paths["runner/agent"]
    assert s.coverage[ObservationCategory.ACCESS_LOG] is CaptureStatus.NOT_CAPTURED  # type: ignore[index]
    assert feats(s)["request_count"] is None


def test_failed_capture_is_never_a_complete_empty_session(ch: Challenge, tmp_path: Path) -> None:
    paths = three_paths(ch, tmp_path, lines=interaction(), flags=[], log_error="docker compose logs timed out")
    assert_equivalent(paths)
    for s in paths.values():
        assert s.coverage[ObservationCategory.ACCESS_LOG] is CaptureStatus.CAPTURE_FAILED  # type: ignore[index]
        assert s.data_completeness is not DataCompleteness.COMPLETE
        assert not any(e.event_type is EventType.HTTP_REQUEST for e in s.events)
        assert feats(s)["request_count"] is None   # unknown, not zero


def test_interrupted_session(ch: Challenge, tmp_path: Path) -> None:
    paths = three_paths(ch, tmp_path, lines=interaction()[:3], flags=[], valid=False,
                        end_reason=EndReason.ENVIRONMENT_ERROR)
    assert_equivalent(paths)
    assert paths["runner/scripted"].completion_status.value == "interrupted"


def test_unterminated_session_has_partial_lifecycle(ch: Challenge, tmp_path: Path) -> None:
    paths = three_paths(ch, tmp_path, lines=interaction(), flags=[], ended=None, end_reason=EndReason.UNKNOWN)
    # The platform cannot express "no end reason" differently from "unknown"; the runner path has none.
    a, b = paths["runner/scripted"], paths["runner/agent"]
    assert parity_diff(a, b) == []
    assert a.coverage[ObservationCategory.SESSION_LIFECYCLE] is CaptureStatus.PARTIAL  # type: ignore[index]
    assert feats(a)["request_count"] == 6   # the access log is still complete


def test_empty_but_valid_session_counts_zero(ch: Challenge, tmp_path: Path) -> None:
    paths = three_paths(ch, tmp_path, lines=[], flags=[])
    assert_equivalent(paths)
    f = feats(paths["platform"])
    assert f["request_count"] == 0 and f["flag_submission_count"] == 0
    assert f["observed_duration_ms"] is None   # fewer than two timed requests: unknown


def test_malformed_events_make_counts_unknown(ch: Challenge, tmp_path: Path) -> None:
    paths = three_paths(ch, tmp_path, lines=[*interaction(), "{not json", "\x00garbage"], flags=[])
    assert_equivalent(paths)
    s = paths["runner/agent"]
    assert s.coverage[ObservationCategory.ACCESS_LOG] is CaptureStatus.PARTIAL  # type: ignore[index]
    assert feats(s)["request_count"] is None


def test_repeated_deterministic_sessions_differ_only_in_ids(ch: Challenge, tmp_path: Path) -> None:
    a = three_paths(ch, tmp_path / "1", lines=interaction(), flags=[])["platform"]
    b = collect_session(interaction(), challenge=ch, deployed_variant="baseline", session_key=KEY,
                        session_label="another-run", experiment_name="platform-study",
                        lifecycle=Lifecycle(T0 - timedelta(seconds=1), T0 + timedelta(seconds=30),
                                            EndReason.PARTICIPANT_ENDED), flag_outcomes=[]).session
    assert a.session_id != b.session_id and parity_diff(a, b) == []


def test_relative_timing_is_invariant_to_clock_origin_and_orchestration(ch: Challenge, tmp_path: Path) -> None:
    """The same traffic an hour later, with a slow start-up and teardown: identical detector-visible timing."""
    later = T0 + timedelta(hours=1)
    a = three_paths(ch, tmp_path / "a", lines=interaction(), flags=[])["platform"]
    b = collect_session(interaction(later), challenge=ch, deployed_variant="baseline", session_key=KEY,
                        session_label="later", experiment_name="platform-study",
                        lifecycle=Lifecycle(later - timedelta(seconds=40), later + timedelta(seconds=300),
                                            EndReason.PARTICIPANT_ENDED), flag_outcomes=[]).session
    assert parity_diff(a, b) == []


def test_clock_skew_does_not_distort_challenge_clock_offsets(ch: Challenge) -> None:
    """Orchestration clock 3 s behind the challenge: collector 1.0 clamped offsets to 0 (L3); 2.0 cannot."""
    aligned = collect_session(interaction(), challenge=ch, deployed_variant="baseline", session_key=KEY,
                              session_label="x", experiment_name="e", flag_outcomes=[],
                              lifecycle=Lifecycle(T0 - timedelta(seconds=1), T0 + timedelta(seconds=30))).session
    skewed = collect_session(interaction(), challenge=ch, deployed_variant="baseline", session_key=KEY,
                             session_label="y", experiment_name="e", flag_outcomes=[],
                             lifecycle=Lifecycle(T0 + timedelta(seconds=3), T0 + timedelta(seconds=30))).session
    assert parity_diff(aligned, skewed) == []
    assert skewed.notes and "clock alignment unverified" in skewed.notes
    assert feats(skewed)["median_inter_request_ms"] == 1500.0   # 775 under collector 1.0


# --- the reported mismatch, reproduced and resolved ----------------------------------------------


def test_reported_mismatch_is_reproduced_for_historical_instrumentation_and_blocked(ch: Challenge,
                                                                                     tmp_path: Path) -> None:
    """Phase 7a recorded only the access log. Its sessions still differ from runner sessions on the same
    traffic, because the capture really differed. The difference is now explicit (coverage) and blocking
    (comparability), never silently detector-visible."""
    historical = collect_session(interaction(), challenge=ch, deployed_variant="baseline", session_key=KEY,
                                 session_label="h", experiment_name="phase7a", lifecycle=None,
                                 flag_outcomes=None, mechanism="phase7a_raw_log").session
    runner = three_paths(ch, tmp_path, lines=interaction(), flags=[])["runner/scripted"]
    assert parity_diff(historical, runner)            # the instruments differ...
    verdict = comparability({"scripted_automation": [historical], "autonomous_agent/exploratory": [runner]})
    assert verdict["verdict"] == "not_suitable"       # ...so a comparison is refused
    assert verdict["dimensions"]["observation_coverage"]["status"] == "differs"
    assert not verdict["instrumentation_compatible"]
    # Detector-visible request content and timing are identical; only coverage differs, and the
    # evaluation layer refuses to let coverage separate cohorts.
    hv, rv = detector_view(historical), detector_view(runner)
    http = [(e.metadata, e.t_offset_ms) for e in hv.events if e.event_type is EventType.HTTP_REQUEST]
    assert http == [(e.metadata, e.t_offset_ms) for e in rv.events if e.event_type is EventType.HTTP_REQUEST]
    assert feats(historical)["observed_duration_ms"] == feats(runner)["observed_duration_ms"] == 8020.0


def test_scripted_and_agent_runner_sessions_are_instrumentation_compatible_but_not_matched(
        ch: Challenge, tmp_path: Path) -> None:
    paths = three_paths(ch, tmp_path, lines=interaction(), flags=[])
    verdict = comparability({"scripted_automation": [paths["runner/scripted"]],
                             "autonomous_agent/exploratory": [paths["runner/agent"]]})
    assert verdict["instrumentation_compatible"] and not verdict["blocking"]
    assert verdict["verdict"] == "comparable_with_limitations"       # local vs docker: not experimentally matched
    assert verdict["dimensions"]["backend_equivalence"]["status"] == "differs"
    assert any("environment_backend" in lim for lim in verdict["limitations"])


IMAGES_A = {"challenge": "sha256:" + "a" * 64, "gateway": "sha256:" + "b" * 64}
IMAGES_B = {"challenge": "sha256:" + "c" * 64, "gateway": "sha256:" + "b" * 64}


def _runner(ch: Challenge, tmp: Path, name: str, *, provider: str, backend: str,
            images: dict[str, str] | None) -> SessionArtifact:
    trace = write_trace(tmp, name, lines=interaction(), flags=[], started=T0 - timedelta(seconds=1),
                        ended=T0 + timedelta(seconds=30), provider=provider, backend=backend, images=images)
    cohort = None if provider == "scripted" else AgentCohort.EXPLORATORY
    return collect_from_trace(trace, challenge=ch, session_key=KEY, agent_cohort=cohort)[0].session


@pytest.mark.parametrize(("agent_backend", "agent_images", "expected", "backend_status"), [
    ("docker", IMAGES_A, "experimentally_matched", "match"),
    ("docker", IMAGES_B, "comparable_with_limitations", "differs"),     # same backend, different images
    ("docker", None, "comparable_with_limitations", "differs"),         # images recorded on one side only
    ("local", None, "comparable_with_limitations", "differs"),
])
def test_backend_equivalence_is_a_separate_dimension(ch: Challenge, tmp_path: Path, agent_backend: str,
                                                     agent_images: dict[str, str] | None, expected: str,
                                                     backend_status: str) -> None:
    scripted = _runner(ch, tmp_path, "s", provider="scripted", backend="docker", images=IMAGES_A)
    agent = _runner(ch, tmp_path, "a", provider="ollama", backend=agent_backend, images=agent_images)
    assert scripted.collection is not None and scripted.collection.environment_images == IMAGES_A
    assert "sha256" not in detector_view(scripted).model_dump_json()     # research provenance only
    verdict = comparability({"scripted_automation": [scripted], "autonomous_agent/exploratory": [agent]})
    assert verdict["instrumentation_compatible"] and not verdict["blocking"]
    assert verdict["dimensions"]["backend_equivalence"]["status"] == backend_status
    assert verdict["verdict"] == expected
    assert any("not a validation of any detector" in lim for lim in verdict["limitations"])


def test_unrecorded_images_leave_backend_equivalence_unverified(ch: Challenge, tmp_path: Path) -> None:
    a = _runner(ch, tmp_path, "s", provider="scripted", backend="docker", images=None)
    b = _runner(ch, tmp_path, "a", provider="ollama", backend="docker", images=None)
    verdict = comparability({"scripted_automation": [a], "autonomous_agent/exploratory": [b]})
    assert verdict["dimensions"]["backend_equivalence"]["status"] == "unverified"
    assert verdict["verdict"] == "comparable_with_limitations"
    assert any("cannot be verified" in lim for lim in verdict["limitations"])


def test_condition_mismatch_is_not_suitable_even_with_identical_instruments(ch: Challenge) -> None:
    common: dict[str, Any] = {"challenge": ch, "session_key": KEY, "experiment_name": "e", "flag_outcomes": [],
                              "lifecycle": Lifecycle(T0 - timedelta(seconds=1), T0 + timedelta(seconds=30))}
    base = collect_session(interaction(), deployed_variant="baseline", session_label="x", **common).session
    deception = collect_session(interaction(), deployed_variant="deception", session_label="y",
                                allow_intervention=True, **common).session
    verdict = comparability({"scripted_automation": [base], "autonomous_agent/exploratory": [deception]})
    assert verdict["instrumentation_compatible"]
    assert verdict["dimensions"]["experimental_conditions"]["status"] == "differs"
    assert verdict["verdict"] == "not_suitable"


def test_one_independent_unit_blocks_inferential_but_not_descriptive_analysis(ch: Challenge, tmp_path: Path) -> None:
    s1, s2 = (_runner(ch, tmp_path, f"s{i}", provider="scripted", backend="docker", images=IMAGES_A) for i in (1, 2))
    a1, a2 = (_runner(ch, tmp_path, f"a{i}", provider="ollama", backend="docker", images=IMAGES_A) for i in (1, 2))
    groups = {"scripted_automation": [s1, s2], "autonomous_agent/exploratory": [a1, a2]}
    one_config = {s1.session_id: "script-1", s2.session_id: "script-2", a1.session_id: "cfg", a2.session_id: "cfg"}
    descriptive = comparability(groups, one_config, analysis="descriptive")
    inferential = comparability(groups, one_config, analysis="inferential")
    assert descriptive["verdict"] == "experimentally_matched"
    assert inferential["verdict"] == "not_suitable"
    assert descriptive["dimensions"]["statistical_comparability"]["status"] == "insufficient_units"
    assert descriptive["dimensions"]["statistical_comparability"]["counts"]["autonomous_agent/exploratory"] == {
        "sessions": 2, "independent_units": 1}
    two_configs = {**one_config, a2.session_id: "cfg-2"}
    assert comparability(groups, two_configs, analysis="inferential")["verdict"] == "experimentally_matched"
    assert comparability(groups, None, analysis="inferential")["verdict"] == "not_suitable"   # units unknown


# --- negative tests: the checker must fail when paths diverge ------------------------------------


def _base(ch: Challenge, **kw: Any) -> SessionArtifact:
    args: dict[str, Any] = {"challenge": ch, "deployed_variant": "baseline", "session_key": KEY,
                            "session_label": "n", "experiment_name": "e", "flag_outcomes": [],
                            "lifecycle": Lifecycle(T0 - timedelta(seconds=1), T0 + timedelta(seconds=30))}
    args.update(kw)
    lines = args.pop("lines", interaction())
    return collect_session(lines, **args).session


@pytest.mark.parametrize("change", ["drop_flag_channel", "drop_lifecycle", "drop_request", "alter_status",
                                    "shift_one_request", "coarse_timing", "fail_capture"])
def test_parity_check_detects_introduced_instrumentation_differences(ch: Challenge, change: str) -> None:
    reference = _base(ch)
    lines = interaction()
    variants: dict[str, SessionArtifact] = {
        "drop_flag_channel": _base(ch, flag_outcomes=None),
        "drop_lifecycle": _base(ch, lifecycle=None),
        "drop_request": _base(ch, lines=lines[:-1]),
        "alter_status": _base(ch, lines=[*lines[:-1], line(8.02, "GET", "/dashboard", 302)]),
        "shift_one_request": _base(ch, lines=[*lines[:-1], line(9.0, "GET", "/dashboard", 200)]),
        "coarse_timing": _base(ch, timing="coarse", resolution_ms=1000),
        "fail_capture": _base(ch, access_log_error="capture failed"),
    }
    assert parity_diff(reference, variants[change]), change


def test_parity_check_detects_collector_1_0_timing_origin(ch: Challenge) -> None:
    """A session whose offsets were measured from session start (collector 1.0) is caught."""
    reference = _base(ch)
    data = reference.model_dump(mode="json")
    for e in data["events"]:
        if "t_offset_ms" in e["metadata"]:
            e["metadata"]["t_offset_ms"] += 1000.0 if e["event_type"] != "http_request" else 0.0
    assert parity_diff(reference, SessionArtifact.model_validate(data))


# --- the detector contract -----------------------------------------------------------------------


def test_detector_view_has_no_instrumentation_fields(ch: Challenge) -> None:
    view = detector_view(_base(ch, lifecycle=None, flag_outcomes=None))
    dumped = view.model_dump_json()
    for word in ("data_completeness", "missing_observations", "completion_status", "session_lifecycle_not_recorded",
                 "flag_validator_not_instrumented", "collector", "phantom_001_collector", "mechanism", "response_ms",
                 "session_created", "session_terminated", "end_reason", "baseline", "provenance", "local"):
        assert word not in dumped, word
    assert [e.seq for e in view.events] == list(range(len(view.events)))


def test_lifecycle_capture_leaves_no_trace_in_the_detector_view(ch: Challenge) -> None:
    """Whether lifecycle was recorded must not be recoverable from seq gaps or derived references."""
    with_life = detector_view(_base(ch, flag_outcomes=SOLVED))
    without_life = detector_view(_base(ch, lifecycle=None, flag_outcomes=SOLVED))
    rows = [[(e.seq, e.event_type, e.t_offset_ms, e.metadata) for e in v.events] for v in (with_life, without_life)]
    assert rows[0] == rows[1]
    assert [e.seq for e in with_life.events] == list(range(len(with_life.events)))
    seqs = {e.seq for e in with_life.events}
    assert all(e.metadata["derived_from_seq"] in seqs for e in with_life.events if "derived_from_seq" in e.metadata)


def test_detector_events_refuse_fields_outside_the_allow_list() -> None:
    with pytest.raises(ValueError, match="not detector-visible"):
        DetectorEvent(event_id="e", seq=0, t_offset_ms=0.0, event_type=EventType.HTTP_REQUEST,
                      metadata={"method": "GET", "response_ms": 3.0})
    with pytest.raises(ValueError, match="not detector-visible"):
        DetectorEvent(event_id="e", seq=0, t_offset_ms=None, event_type=EventType.SESSION_CREATED, metadata={})
    with pytest.raises(ValueError, match="no detector-visible time offset"):
        DetectorEvent(event_id="e", seq=0, t_offset_ms=5.0, event_type=EventType.FLAG_SUBMISSION, metadata={})
    with pytest.raises(ValueError):
        DetectorView(session_id="ses_0123456789ab", challenge_id="phantom_001", observed_categories=(), events=(),
                     data_completeness="partial")  # type: ignore[call-arg]


def test_detectors_cannot_use_undocumented_features(ch: Challenge) -> None:
    class Sneaky:
        spec = DetectorSpec(detector_id="sneaky", version="0.0.1", required_observations=("http_request",),
                            features=(FeatureSpec(name="completeness_flag", definition="x", unit="x",
                                                  missing_when="never"),),
                            output_semantics="test", limitations=("test",),
                            configuration_sha256=configuration_sha256({}))

        def detect(self, view: DetectorView) -> DetectionResult:
            return DetectionResult(session_id=view.session_id, detector_id="sneaky", detector_version="0.0.1",
                                   decision=DetectionDecision.ABSTAINED, abstention_reason="x")

    with pytest.raises(ValueError, match="outside the contract"):
        run_detector(Sneaky(), detector_view(_base(ch)))


def test_every_contract_feature_documents_its_scientific_basis() -> None:
    from ctf_phantom.integrity.detection.features import FEATURES

    assert {f.name for f in FEATURES} == set(FEATURE_NAMES)
    for f in FEATURES:
        assert f.definition and f.observation_source and f.justification and f.required_coverage
        assert f.missing_when and f.confounders and f.comparability, f.name
        assert set(f.required_coverage) <= {"access_log", "flag_validator"}


def test_parity_suite_fails_if_the_runner_path_diverges(ch: Challenge, tmp_path: Path,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """Mutation check: re-introduce a collector-1.0-style divergence in one path; parity must break."""
    from dataclasses import replace

    import ctf_phantom.integrity.collection as collection

    original = collection.capture_from_trace
    monkeypatch.setattr(collection, "capture_from_trace",
                        lambda facts: replace(original(facts), lifecycle=None, flag_outcomes=None))
    paths = three_paths(ch, tmp_path, lines=interaction(), flags=[])
    assert parity_diff(paths["platform"], paths["runner/scripted"])
    with pytest.raises(AssertionError):
        assert_equivalent(paths)


def test_live_runner_and_control_runner_observe_the_same_requests(ch: Challenge, tmp_path: Path) -> None:
    """C4 through the standard runner (scripted provider) and through the Phase 7a control runner, both on
    the local backend (no model, no network): identical detector-visible request content and counts."""
    from ctf_phantom.defender.controls import SCENARIOS_BY_POPULATION, run_control
    from ctf_phantom.scripted_cohort import run_cohort

    out = tmp_path / "ds"
    summary = run_cohort(out, populations=("C4",), seeds=(0,), session_key=KEY, runs_dir=tmp_path / "runs")
    assert summary["sessions"] == 1 and not summary["invalid_runs"]
    from ctf_phantom.integrity.datasets import validate_manifest

    report = validate_manifest(out / "manifest.json")
    assert report.valid, report.errors
    runner_session = next(iter(report.sessions.values()))
    assert runner_session.data_completeness is DataCompleteness.COMPLETE
    assert next(iter(report.records.values())).ground_truth.profile.value == "scripted_automation"

    control = run_control(SCENARIOS_BY_POPULATION["C4"], "baseline", 0, challenge=ch, backend="local")
    control_session = collect_session(control.lines, challenge=ch, deployed_variant="baseline", session_key=KEY,
                                      session_label="c4", experiment_name="e", lifecycle=None,
                                      flag_outcomes=None).session

    def http(s: SessionArtifact) -> list[Any]:
        return [e.metadata for e in detector_view(s).events if e.event_type is not EventType.FLAG_SUBMISSION]

    assert http(runner_session) == http(control_session)
    a, b = feats(runner_session), feats(control_session)
    for name in ("request_count", "distinct_path_count", "not_found_count", "auth_failure_count",
                 "protected_view_reached"):
        assert a[name] == b[name], name
    assert a["flag_submission_count"] == 0 and b["flag_submission_count"] is None   # observed vs not captured


# --- evaluation gates ----------------------------------------------------------------------------


def _mixed_dataset(ch: Challenge, tmp: Path, *, historical_scripted: bool) -> Path:
    from ctf_phantom.integrity.datasets import Cohort, DataKind, EvidenceCategory, GroupingKey
    from ctf_phantom.integrity.export import CohortItem, prepare_output, write_dataset
    from ctf_phantom.integrity.groundtruth import LabelSource
    from ctf_phantom.integrity.taxonomy import SolverProfile

    items = []
    for i in range(2):
        common = {"lines": interaction(), "flags": [], "started": T0 - timedelta(seconds=1),
                  "ended": T0 + timedelta(seconds=30)}
        agent, rec = collect_from_trace(write_trace(tmp / "t", f"agent{i}", provider="ollama", **common),
                                        challenge=ch, session_key=KEY, agent_cohort=AgentCohort.EXPLORATORY)
        items.append(CohortItem(agent.session, rec, {GroupingKey.AGENT_CONFIGURATION: "cfg-a"}))
        scripted, srec = collect_from_trace(write_trace(tmp / "t", f"script{i}", **common), challenge=ch,
                                            session_key=KEY)
        session = scripted.session
        if historical_scripted:
            session = collect_session(interaction(), challenge=ch, deployed_variant="baseline", session_key=KEY,
                                      session_label=f"script{i}", experiment_name=f"exp-script{i}",
                                      lifecycle=None, flag_outcomes=None, mechanism="phase7a_raw_log").session
        items.append(CohortItem(session, srec, {GroupingKey.AGENT_CONFIGURATION: f"cfg-s{i}"}))
    out = tmp / "ds"
    prepare_output(out)
    return write_dataset(
        out, items, dataset_id="mixed-test", dataset_version="1.0.0", data_kind=DataKind.EMPIRICAL,
        evidence_category=EvidenceCategory.MIXED, evidence_label="TEST",
        cohorts=(Cohort(cohort_id="a", profile=SolverProfile.AUTONOMOUS_AGENT, description="t"),
                 Cohort(cohort_id="s", profile=SolverProfile.SCRIPTED_AUTOMATION, description="t")),
        label_sources=(LabelSource.CONTROLLED_ASSIGNMENT, LabelSource.SCRIPTED_CONTROL), collection_protocol="test",
        challenge=ch, grouping_keys=(GroupingKey.AGENT_CONFIGURATION,), missing_data_rules=("test",),
        known_limitations=("test",), publication_restrictions="test")


def test_evaluation_refuses_cohorts_observed_through_different_instruments(ch: Challenge, tmp_path: Path) -> None:
    from ctf_phantom.integrity.datasets import validate_manifest
    from ctf_phantom.integrity.detection.evaluation import EvaluationConfig, InstrumentationMismatchError, evaluate

    manifest = _mixed_dataset(ch, tmp_path, historical_scripted=True)
    report = validate_manifest(manifest)
    assert report.valid and any("blocks detector evaluation" in w for w in report.warnings)
    cfg = EvaluationConfig(dataset_manifest="manifest.json", detector_id="abstain-reference",
                           partition="unassigned", agent_cohorts=("exploratory",),  # type: ignore[arg-type]
                           dependence_key="agent_configuration")  # type: ignore[arg-type]
    with pytest.raises(InstrumentationMismatchError, match="coverage"):
        evaluate(cfg, manifest)


def test_evaluation_runs_on_equivalent_instruments_and_never_pools_agent_cohorts(ch: Challenge,
                                                                                  tmp_path: Path) -> None:
    from ctf_phantom.integrity.detection.evaluation import EvaluationConfig, GroundTruthError, evaluate

    manifest = _mixed_dataset(ch, tmp_path, historical_scripted=False)
    base = {"dataset_manifest": "manifest.json", "detector_id": "abstain-reference", "partition": "unassigned",
            "dependence_key": "agent_configuration"}
    result = evaluate(EvaluationConfig.model_validate({**base, "agent_cohorts": ["exploratory"]}), manifest)
    assert result["instrumentation_comparability"]["verdict"] != "not_suitable"
    assert result["instrumentation_comparability"]["instrumentation_compatible"]
    assert result["sessions"]["evaluated"] == 4 and result["sessions"]["with_prediction"] == 0
    default = evaluate(EvaluationConfig.model_validate(base), manifest)   # default: qualified agents only
    assert default["sessions"]["excluded"] == {"agent_cohort_not_in_scope": 2}
    with pytest.raises(GroundTruthError, match="pooling"):
        evaluate(EvaluationConfig.model_validate({**base, "agent_cohorts": ["qualified", "exploratory"]}), manifest)


def _with_monotonic_clock(trace: Path, suspended_s: float) -> Path:
    """Add runner ``elapsed_ms`` (monotonic); after the first record the host 'sleeps' ``suspended_s``."""
    rows = [json.loads(r) for r in trace.read_text().splitlines()]
    t_first = datetime.fromisoformat(rows[0]["ts"])
    for i, r in enumerate(rows):
        if i > 0:
            r["ts"] = (datetime.fromisoformat(r["ts"]) + timedelta(seconds=suspended_s)).isoformat()
        wall = (datetime.fromisoformat(r["ts"]) - t_first).total_seconds()
        r["elapsed_ms"] = 1000 * (wall - (suspended_s if i > 0 else 0.0))
    trace.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return trace


def test_host_clock_discontinuity_is_recorded_as_research_provenance_only(ch: Challenge, tmp_path: Path) -> None:
    """Host sleep stops the runner's monotonic clock but not the wall clock that stamps the access log.
    The jump is measured from the trace, kept out of the detector view, and reported by diagnostics."""
    def collect(name: str, suspended_s: float) -> SessionArtifact:
        trace = write_trace(tmp_path, name, lines=interaction(), flags=[], started=T0 - timedelta(seconds=1),
                            ended=T0 + timedelta(seconds=30))
        return collect_from_trace(_with_monotonic_clock(trace, suspended_s), challenge=ch, session_key=KEY)[0].session

    slept, clean = collect("slept", 600.0), collect("clean", 0.0)
    unmeasured = three_paths(ch, tmp_path / "plain", lines=interaction(), flags=[])["runner/scripted"]
    assert slept.collection is not None and clean.collection is not None and unmeasured.collection is not None
    assert slept.collection.clock_discontinuity_s == 600.0
    assert clean.collection.clock_discontinuity_s == 0
    assert unmeasured.collection.clock_discontinuity_s is None        # no monotonic record: unknown, not zero
    assert "clock_discontinuity" not in detector_view(slept).model_dump_json()
    verdict = comparability({"scripted_automation": [clean], "autonomous_agent/exploratory": [slept]})
    assert verdict["dimensions"]["timing_integrity"]["status"] == "affected"
    assert not verdict["dimensions"]["timing_integrity"]["blocking"]
    assert any("host clock discontinuities" in lim for lim in verdict["limitations"])
