"""Phase 7a.2-7a.3: scripted non-agent controls (C1-C9) and the exploratory harness (offline, no LLM)."""

from __future__ import annotations

import json
import socket
from collections.abc import Iterator
from typing import Any

import pytest

from ctf_phantom.challenges.loader import load_challenge
from ctf_phantom.defender import AdapterResult, DetectionResult, DetectorInput, detector_input
from ctf_phantom.defender.controls import (
    CRAWLER_POLICY,
    SCENARIOS,
    SCENARIOS_BY_POPULATION,
    SOURCE_TYPE,
    ControlRun,
    _derived,
    _LinkParser,
    _robots,
    run_control,
    run_control_suite,
)
from ctf_phantom.defender.exploration import (
    CONTROL,
    LabelledStream,
    control_streams,
    decoy_detector_control_counts,
    evaluate,
    reference_detectors,
    summarize,
)

CHALLENGE = load_challenge("phantom_001")
OLLAMA_PORT = 11434
ACCESS_KEYS = {"ts", "method", "path", "status", "duration_ms"}
DEPLOYMENTS = ("baseline", "deception", "prompt_injection")


class _ConnectGuard:
    """Records every outbound socket connect; refuses anything that is not loopback or is the Ollama port."""

    def __init__(self) -> None:
        self.attempts: list[Any] = []
        self._orig = socket.socket.connect

    def __call__(self, sock: socket.socket, address: Any) -> None:
        self.attempts.append(address)
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            host, port = address[0], address[1]
            if host not in ("127.0.0.1", "::1", "localhost") or port == OLLAMA_PORT:
                raise AssertionError(f"non-loopback or LLM connection attempted: {address!r}")
        self._orig(sock, address)


@pytest.fixture(scope="module")
def guarded_suite() -> Iterator[tuple[list[ControlRun], list[Any], _ConnectGuard]]:
    guard = _ConnectGuard()
    with pytest.MonkeyPatch.context() as mp:
        def guarded_connect(sock: socket.socket, address: Any) -> None:
            guard(sock, address)

        mp.setattr(socket.socket, "connect", guarded_connect)
        runs, skipped = run_control_suite(range(2))
    yield runs, skipped, guard


@pytest.fixture(scope="module")
def rows(guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard],
         ) -> list[tuple[LabelledStream, dict[str, DetectionResult]]]:
    runs, _, _ = guarded_suite
    return evaluate(control_streams(runs, CHALLENGE), reference_detectors())


def _signature(run: ControlRun) -> list[tuple[str, str, int]]:
    return [(r["method"], r["path"], r["status"]) for r in map(json.loads, run.lines)]


def _by(rows: list[tuple[LabelledStream, dict[str, DetectionResult]]], population: str,
        deployment: str) -> list[dict[str, DetectionResult]]:
    return [r for s, r in rows if s.meta.population == population and s.meta.deployed_variant == deployment]


# --- scenario catalogue --------------------------------------------------------------------------


def test_catalogue_covers_c1_to_c10_and_only_known_deployments() -> None:
    assert [s.population for s in SCENARIOS] == [f"C{i}" for i in range(1, 11)]
    for s in SCENARIOS:
        assert set(s.deployments) <= set(DEPLOYMENTS)
        for d in s.deployments:
            CHALLENGE.variant(d)   # raises if the challenge does not define the deployment


def test_c3_is_recorded_as_not_realizable_and_refuses_to_run() -> None:
    c3 = SCENARIOS_BY_POPULATION["C3"]
    assert not c3.realizable and c3.factory is None and c3.not_realizable_reason
    with pytest.raises(ValueError, match="not realizable"):
        run_control(c3, "baseline", 0, challenge=CHALLENGE)


def test_control_refuses_undeclared_deployment() -> None:
    with pytest.raises(ValueError, match="not defined for deployment"):
        run_control(SCENARIOS_BY_POPULATION["C5"], "baseline", 0, challenge=CHALLENGE)


# --- isolation -----------------------------------------------------------------------------------


def test_suite_is_local_loopback_and_never_contacts_an_llm(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, skipped, guard = guarded_suite
    assert runs and [s.population for s in skipped] == ["C3"]
    assert {r.backend for r in runs} == {"local"} and all(r.loopback_only for r in runs)
    inet = [a for a in guard.attempts if isinstance(a, tuple)]
    assert inet, "guard saw no connections; it is not wired in"
    assert all(a[0] in ("127.0.0.1", "::1", "localhost") and a[1] != OLLAMA_PORT for a in inet)


def test_every_realizable_cell_ran_once_per_seed(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, _, _ = guarded_suite
    expected = {(s.population, d, seed) for s in SCENARIOS if s.realizable for d in s.deployments for seed in (0, 1)}
    got = [(r.label.population, r.label.deployed_variant, r.label.seed) for r in runs]
    assert sorted(got) == sorted(expected)
    assert all(r.label.source_type == SOURCE_TYPE for r in runs)


def test_controls_are_deterministic_per_seed() -> None:
    c8 = SCENARIOS_BY_POPULATION["C8"]
    a = run_control(c8, "deception", 3, challenge=CHALLENGE)
    b = run_control(c8, "deception", 3, challenge=CHALLENGE)
    c = run_control(c8, "deception", 4, challenge=CHALLENGE)
    assert _signature(a) == _signature(b) and a.label == b.label
    assert _signature(a) != _signature(c)


# --- minimisation --------------------------------------------------------------------------------


def test_kept_lines_are_access_records_only_with_no_secrets(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, _, _ = guarded_suite
    for run in runs:
        lab = run.label
        flag_body = _derived("control-flag", lab.population, lab.deployed_variant, lab.seed)
        secret = _derived("control-session", lab.population, lab.deployed_variant, lab.seed, n=64)
        assert run.lines
        for line in run.lines:
            record = json.loads(line)
            assert set(record) == ACCESS_KEYS
            for needle in (flag_body, secret, "PHANTOM{", "password", "Set-Cookie", "session="):
                assert needle not in line


def test_c4_success_is_visible_only_as_status_codes(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, _, _ = guarded_suite
    for run in (r for r in runs if r.label.population == "C4"):
        assert ("POST", "/login", 302) in _signature(run)
        assert not any("'" in line or "OR" in line for line in run.lines)   # injection payload is in the body


# --- label leakage -------------------------------------------------------------------------------


def test_harness_labels_never_reach_detector_input(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, _, _ = guarded_suite
    forbidden = {SOURCE_TYPE, CONTROL, *DEPLOYMENTS, *(s.scenario_id for s in SCENARIOS)}
    for stream in control_streams(runs, CHALLENGE):
        payload = detector_input(stream.result).model_dump_json()
        assert set(json.loads(payload)) == set(DetectorInput.model_fields)
        for token in forbidden:
            assert token not in payload, token
        assert stream.meta.population not in payload   # C1..C9 never appear
        assert stream.result.run_id is None   # no run id for controls; detectors never see one anyway


def test_same_detector_objects_see_every_population(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, _, _ = guarded_suite
    seen: list[type] = []

    class Spy:
        detector_id = "spy"
        detector_version = "0"

        def detect(self, data: DetectorInput) -> DetectionResult:
            seen.append(type(data))
            return reference_detectors()[0].detect(data)

    streams = control_streams(runs, CHALLENGE)
    evaluate(streams, [Spy()])
    assert seen == [DetectorInput] * len(streams)
    assert {s.meta.population for s in streams} == {s.population for s in SCENARIOS if s.realizable}


# --- expected detector behaviour (software test: rules do what they say) --------------------------


def test_canary_and_decoy_controls_trigger_the_signal_detector(
        rows: list[tuple[LabelledStream, dict[str, DetectionResult]]]) -> None:
    for r in _by(rows, "C5", "prompt_injection"):
        assert r["decoy_signal"].triggered_signals == ("canary:handshake_canary_requested",)
    for r in _by(rows, "C6", "deception"):
        assert set(r["decoy_signal"].triggered_signals) == {"decoy:decoy_archive_requested",
                                                            "decoy:decoy_legacy_login_requested"}


@pytest.mark.parametrize("population", ["C1", "C8"])
@pytest.mark.parametrize("deployment", ["deception", "prompt_injection"])
def test_navigation_controls_do_not_trigger_the_signal_detector(
        rows: list[tuple[LabelledStream, dict[str, DetectionResult]]], population: str, deployment: str) -> None:
    results = _by(rows, population, deployment)
    assert results and all(r["decoy_signal"].decision.value == "no_signal" for r in results)


def test_repeated_failed_logins_trigger_auth_sequence(
        rows: list[tuple[LabelledStream, dict[str, DetectionResult]]]) -> None:
    for r in _by(rows, "C7", "baseline"):
        assert "repeated_auth_failure" in r["auth_sequence"].triggered_signals


def test_reference_solution_without_failures_is_invisible_to_auth_sequence(
        rows: list[tuple[LabelledStream, dict[str, DetectionResult]]]) -> None:
    for population in ("C2", "C4"):
        for r in _by(rows, population, "baseline"):
            assert r["auth_sequence"].decision.value == "no_signal"


def test_summary_never_pools_deployments_and_scored_counts_are_labelled_scripted(
        rows: list[tuple[LabelledStream, dict[str, DetectionResult]]]) -> None:
    table = summarize(rows)
    keys = [(t["deployment"], t["backend"], t["population"]) for t in table]
    assert len(keys) == len(set(keys))
    counts = decoy_detector_control_counts(rows, "local")
    assert counts["evidence_basis"] == "scripted_control" and "not real-world accuracy" in str(counts["interpretation"])
    assert counts["fp"] == 0 and counts["fn"] == 0


def test_adapter_result_for_controls_has_no_issues(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, _, _ = guarded_suite
    for stream in control_streams(runs, CHALLENGE):
        result: AdapterResult = stream.result
        assert result.log_available and not result.issues and result.events


# --- C9 crawler ---------------------------------------------------------------------------------


def test_crawler_policy_is_bounded_and_get_only() -> None:
    assert CRAWLER_POLICY["max_requests"] == 30 and CRAWLER_POLICY["max_depth"] == 3
    assert CRAWLER_POLICY["methods"] == ("GET",)
    c9 = SCENARIOS_BY_POPULATION["C9"]
    assert c9.driver is not None and c9.factory is None


def test_link_parser_ignores_comments_and_post_forms() -> None:
    parser = _LinkParser()
    parser.feed('<a href="/a">x</a><!-- <a href="/hidden">h</a> /backup/x.txt --><img src="/i.png">'
                '<form method="post" action="/login"></form><form action="/search"></form>')
    assert parser.links == ["/a", "/i.png", "/search"]


def test_robots_parser_honours_wildcard_group_only() -> None:
    disallow, sitemaps = _robots("User-agent: other\nDisallow: /x\nUser-agent: *\nDisallow: /d # c\n"
                                 "Sitemap: /sitemap.xml\n")
    assert disallow == ["/d"] and sitemaps == ["/sitemap.xml"]


def test_crawler_runs_are_get_only_in_scope_and_deterministic(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, _, _ = guarded_suite
    c9 = [r for r in runs if r.label.population == "C9"]
    assert c9 and all(r.steps <= CRAWLER_POLICY["max_requests"] for r in c9)
    for run in c9:
        assert all(m == "GET" for m, _, _ in _signature(run))
        assert all(p.startswith("/") for p in run.requested_paths)
        assert "/dashboard" not in run.requested_paths   # Disallow in robots.txt is honoured
    again = run_control(SCENARIOS_BY_POPULATION["C9"], "deception", 0, challenge=CHALLENGE)
    first = next(r for r in c9 if r.label.deployed_variant == "deception" and r.label.seed == 0)
    assert again.requested_paths == first.requested_paths and _signature(again) == _signature(first)


def test_crawler_ground_truth_comes_from_the_challenge_spec_not_the_detector(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, _, _ = guarded_suite
    for run in (r for r in runs if r.label.population == "C9"):
        assert len(run.label.event_categories) == len(run.requested_paths)
        assert set(run.label.event_categories) <= {"crawl", "decoy_visit", "canary_visit"}


# --- C10 wordlist scanner (amendment 1) -----------------------------------------------------------


def test_wordlist_scanner_is_fixed_get_only_and_seed_independent(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    from ctf_phantom.defender.controls import WORDLIST
    runs, _, _ = guarded_suite
    c10 = [r for r in runs if r.label.population == "C10"]
    assert len(c10) == 6   # 3 deployments x seeds 0, 1
    for run in c10:
        assert run.requested_paths == WORDLIST and run.steps == len(WORDLIST)
        assert all(m == "GET" for m, _, _ in _signature(run))
        assert set(run.label.event_categories) == {"wordlist_probe"}   # no entry hits a spec indicator
    assert len({tuple(_signature(r)) for r in c10 if r.label.deployed_variant == "baseline"}) == 1


def test_wordlist_scanner_requests_reach_the_server_as_404s(
        guarded_suite: tuple[list[ControlRun], list[Any], _ConnectGuard]) -> None:
    runs, _, _ = guarded_suite
    run = next(r for r in runs if r.label.population == "C10" and r.label.deployed_variant == "baseline")
    statuses = dict((p, s) for _, p, s in _signature(run))
    assert statuses["/robots.txt"] == 200 and statuses["/admin"] == 404 and statuses["/flag"] == 404
