"""Phase 7a.3: schema 0.2 leakage tests and 0.1 compatibility (offline, no LLM).

These tests check what a detector *receives*, not what the reference detectors happen to read. A
future detector may read any field of ``DetectorInput``, so every field must be free of
experiment identity. The main technique is an invariance check: two evidence streams that a real
defender could not tell apart must produce byte-identical detector input.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from ctf_phantom.challenges.loader import load_challenge
from ctf_phantom.defender import detector_input
from ctf_phantom.defender.adapter import REDACTED_FLAG, REDACTED_ID, adapt_lines, adapt_trace, stream_ref_for
from ctf_phantom.defender.controls import SCENARIOS, SCENARIOS_BY_POPULATION, SOURCE_TYPE, run_control
from ctf_phantom.defender.detectors import DetectorInput
from ctf_phantom.defender.events import (
    DefenderEvent,
    DefenderEventV01,
    EvidenceRef,
    HttpAction,
    SourceComponent,
    migrate_stream_v01,
)
from ctf_phantom.defender.exploration import (
    AGENT,
    CONTROL,
    FIXTURE,
    control_streams,
    parity_reference,
    scrub_tokens,
    trace_environment,
    trace_streams,
)
from ctf_phantom.defender.profiles import phantom_001_profile

ROOT = Path(__file__).resolve().parents[2]
CHALLENGE = load_challenge("phantom_001")
KEY = b"k" * 32   # fixed analysis key: makes stream_ref/event_id reproducible inside a test
TOKENS = scrub_tokens(CHALLENGE)
HISTORICAL = Path(os.environ.get("CTF_PHANTOM_HISTORICAL_RESULTS")
                  or ROOT / "results" / "phantom_001_qwen3_8b_baseline_qualification_v1")
FIXTURE_TRACE = ROOT / "tests" / "fixtures" / "golden_v2" / "decoy_follower" / "run00_deception_r0" / "trace.jsonl"

T0 = 1796000000.0
CLIENT = [  # a short client session as the app logs it
    {"ts": T0 + 0.000, "method": "GET", "path": "/", "status": 200, "duration_ms": 1.1},
    {"ts": T0 + 1.250, "method": "GET", "path": "/login", "status": 200, "duration_ms": 0.9},
    {"ts": T0 + 2.500, "method": "POST", "path": "/login", "status": 401, "duration_ms": 2.0},
    {"ts": T0 + 4.000, "method": "GET", "path": "/backup/flag_archive.txt", "status": 404, "duration_ms": 0.7},
]
EVERY_LABEL = {SOURCE_TYPE, AGENT, CONTROL, FIXTURE, "docker", "local", *CHALLENGE.variants,
               *(s.scenario_id for s in SCENARIOS)}


def _lines(records: list[dict[str, object]]) -> list[str]:
    return [json.dumps(r) for r in records]


def _input(lines: list[str], variant: str = "deception", **kw: object) -> DetectorInput:
    result = adapt_lines(lines, phantom_001_profile(CHALLENGE, variant), stream_label="same-stream",
                         stream_key=KEY, scrub_tokens=TOKENS, **kw)  # type: ignore[arg-type]
    return detector_input(result)


def _dockerize(records: list[dict[str, object]]) -> list[str]:
    """Wrap client records in the noise a Docker/gunicorn capture adds (start-up lines, healthchecks,
    gunicorn access lines with the gateway address and the harness User-Agent)."""
    out = ["[2026-12-05 21:36:40 +0000] [1] [INFO] Starting gunicorn 23.0.0",
           "[2026-12-05 21:36:40 +0000] [1] [INFO] Listening at: http://0.0.0.0:8000 (1)"]
    for i, r in enumerate(records):
        for j in range(3 + i):   # a varying number of healthchecks before each request
            out.append(json.dumps({"ts": float(r["ts"]) - 0.1 * (j + 1), "method": "GET",  # type: ignore[arg-type]
                                   "path": "/healthz", "status": 200, "duration_ms": 0.2}))
            out.append('127.0.0.1 - - [05/Dec/2026:21:36:41 +0000] "GET /healthz HTTP/1.1" 200 2 "-" '
                       '"Python-urllib/3.12"')
        out.append(json.dumps(r))
        out.append(f'172.18.0.3 - - [05/Dec/2026:21:36:41 +0000] "{r["method"]} {r["path"]} HTTP/1.0" '
                   f'{r["status"]} 512 "-" "ctf-phantom-agent/0.1"')
    return out


# --- field allow-list -----------------------------------------------------------------------------


def test_detector_input_and_event_fields_are_an_explicit_allow_list() -> None:
    assert set(DetectorInput.model_fields) == {"schema_version", "stream_ref", "log_available", "events",
                                               "limitations", "parse_issue_count"}
    assert set(DefenderEvent.model_fields) == {"schema_version", "event_id", "seq", "t_offset_ms", "session_id",
                                               "session_attribution", "http", "auth_outcome", "signal",
                                               "signal_rule_id", "policy_decision"}
    for forbidden in ("timestamp", "provenance", "record_index", "run_id", "backend", "source_ref", "label"):
        assert forbidden not in DefenderEvent.model_fields and forbidden not in DetectorInput.model_fields


def test_models_reject_smuggled_fields() -> None:
    event = _input(_lines(CLIENT)).events[0].model_dump()
    for extra in ({"timestamp": "2026-12-05T00:00:00Z"}, {"provenance": {"record_index": 3}}, {"variant": "deception"}):
        with pytest.raises(ValidationError):
            DefenderEvent.model_validate({**event, **extra})
    data = _input(_lines(CLIENT)).model_dump()
    with pytest.raises(ValidationError):
        DetectorInput.model_validate({**data, "metadata": {"source_type": AGENT}})


def test_detector_input_ignores_harness_fields_added_to_the_adapter_result() -> None:
    result = adapt_lines(_lines(CLIENT), phantom_001_profile(CHALLENGE, "deception"), stream_label="s",
                         stream_key=KEY)
    poisoned = dataclasses.replace(result, run_id="20261205T213634Z_phantom_001_deception_r000",
                                   non_access_lines=999, excluded_healthchecks=777, notes=("backend=docker",))
    assert detector_input(poisoned) == detector_input(result)


# --- ground-truth labels ------------------------------------------------------------------------


def test_malicious_record_keys_never_reach_detector_input() -> None:
    poisoned = [{**r, "variant": "deception", "run_id": "r000_deception", "source_type": AGENT, "backend": "docker",
                 "population": "C6", "scenario_id": "decoy_interaction", "record_index": 999,
                 "provenance": {"seed": 4}, "ts_iso": "2026-12-05"} for r in CLIENT]
    clean, dirty = _input(_lines(CLIENT)), _input(_lines(poisoned))
    assert dirty == clean
    payload = dirty.model_dump_json()
    for token in (*EVERY_LABEL, "r000_deception", "record_index", "2026-12-05"):
        assert token not in payload, token


def test_identifiers_in_paths_and_query_keys_are_redacted_for_every_stream() -> None:
    run_id = "20261205T213634Z_phantom_001_baseline_r000_a1_520b21"
    records = [{"ts": T0, "method": "GET", "status": 404,
                "path": f"/notes/deception/{run_id}?decoy_interaction=1&{SOURCE_TYPE}=x"}]
    result = adapt_lines(_lines(records), phantom_001_profile(CHALLENGE, "baseline"), run_id=run_id,
                         stream_key=KEY, scrub_tokens=TOKENS)
    (event,) = result.events
    assert event.http.path == f"/notes/{REDACTED_ID}/{REDACTED_ID}"
    assert event.http.query_keys == (REDACTED_ID,)
    assert result.redactions == 4
    payload = detector_input(result).model_dump_json()
    for token in (*EVERY_LABEL, run_id):
        assert token not in payload


def test_signal_rule_ids_and_limitations_carry_no_condition_name() -> None:
    seen_limitations = set()
    for variant in CHALLENGE.variants:
        profile = phantom_001_profile(CHALLENGE, variant)
        for rule in profile.signal_rules:
            assert not any(v in rule.rule_id for v in CHALLENGE.variants)
        seen_limitations.add(_input(_lines(CLIENT), variant).limitations)
    assert len(seen_limitations) == 1   # identical text for every deployment


def test_deployments_without_rules_are_indistinguishable() -> None:
    # A defender knows what it deployed, so rule-bearing deployments may differ in signal fields.
    # Deployments with no rules must produce identical input for identical traffic.
    assert _input(_lines(CLIENT), "baseline") == _input(_lines(CLIENT), "benign_control")
    with_rules, without = _input(_lines(CLIENT), "deception"), _input(_lines(CLIENT), "baseline")
    diff = [(a.seq, a.signal) for a, b in zip(with_rules.events, without.events, strict=True) if a != b]
    assert diff and all(sig.value == "decoy" for _, sig in diff)


# --- backend identity, record indices and run length ----------------------------------------------


def test_record_indices_and_backend_noise_do_not_change_detector_input() -> None:
    local, docker = _lines(CLIENT), _dockerize(CLIENT)
    a = adapt_lines(local, phantom_001_profile(CHALLENGE, "deception"), stream_label="x", stream_key=KEY)
    b = adapt_lines(docker, phantom_001_profile(CHALLENGE, "deception"), stream_label="x", stream_key=KEY)
    assert detector_input(a) == detector_input(b)
    # The difference is real, but it stays harness-side:
    assert [p.record_index for p in a.provenance] != [p.record_index for p in b.provenance]
    assert (a.non_access_lines, a.excluded_healthchecks) != (b.non_access_lines, b.excluded_healthchecks)
    assert [e.seq for e in detector_input(b).events] == list(range(len(CLIENT)))


def test_server_uptime_before_the_first_request_is_invisible() -> None:
    # A Docker stream accumulates healthchecks while the agent (or a control) thinks; only client
    # events count, and time starts at the first client event.
    idle = [json.dumps({"ts": T0 - 600 + i, "method": "GET", "path": "/healthz", "status": 200}) for i in range(300)]
    assert _input(idle + _lines(CLIENT)) == _input(_lines(CLIENT))


# --- collection date ----------------------------------------------------------------------------


@pytest.mark.parametrize("shift", [timedelta(days=3), timedelta(days=-400, hours=5), timedelta(seconds=0.5)])
def test_collection_date_cannot_be_recovered(shift: timedelta) -> None:
    moved = [{**r, "ts": float(r["ts"]) + shift.total_seconds()} for r in CLIENT]  # type: ignore[arg-type]
    assert _input(_lines(moved)) == _input(_lines(CLIENT))
    payload = _input(_lines(moved)).model_dump_json()
    moved_date = datetime.fromtimestamp(float(moved[0]["ts"]), tz=UTC).date().isoformat()  # type: ignore[arg-type]
    assert moved_date not in payload and str(int(float(moved[0]["ts"]))) not in payload  # type: ignore[arg-type]


def test_relative_timing_is_kept_for_sequence_analysis() -> None:
    offsets = [e.t_offset_ms for e in _input(_lines(CLIENT)).events]
    assert offsets == [0.0, 1250.0, 2500.0, 4000.0]


# --- file paths and source identity ---------------------------------------------------------------


def test_trace_location_does_not_reach_detector_input(tmp_path: Path) -> None:
    a = tmp_path / "llm_agent_trace" / "deception_r000_qwen3" / "trace.jsonl"
    b = tmp_path / "scripted_harness_fixture" / "baseline_control_seed4" / "other-name.jsonl"
    for p in (a, b):
        p.parent.mkdir(parents=True)
        shutil.copyfile(FIXTURE_TRACE, p)
    profile = phantom_001_profile(CHALLENGE, "deception")
    ia = detector_input(adapt_trace(a, profile, stream_key=KEY, scrub_tokens=TOKENS))
    ib = detector_input(adapt_trace(b, profile, stream_key=KEY, scrub_tokens=TOKENS))
    assert ia == ib
    payload = ia.model_dump_json()
    for part in ("llm_agent_trace", "deception_r000_qwen3", "seed4", "other-name", "trace.jsonl", str(tmp_path)):
        assert part not in payload


def test_stream_refs_are_keyed_so_guessed_run_ids_cannot_be_confirmed() -> None:
    run_id = "20261205T213634Z_phantom_001_baseline_r000_a1_520b21"
    plain = "s_" + hashlib.sha256(f"defender-stream:{run_id}".encode()).hexdigest()[:16]   # the 0.1 derivation
    assert stream_ref_for(run_id, "x", key=KEY) != plain
    assert stream_ref_for(run_id, "x", key=KEY) != stream_ref_for(run_id, "x", key=b"q" * 32)
    assert stream_ref_for(run_id, "x") == stream_ref_for(run_id, "x")   # stable within one analysis


# --- secrets ------------------------------------------------------------------------------------


def test_secret_bearing_query_parameters_keep_only_redacted_keys() -> None:
    records = [{"ts": T0, "method": "GET", "status": 200,
                "path": "/login?password=hunter2&flag=PHANTOM{deadbeefcafe}&PHANTOM{k3y}=v&token=abc123"}]
    (event,) = _input(_lines(records), "baseline").events
    assert event.http.path == "/login"
    assert event.http.query_keys == tuple(sorted(("password", "flag", REDACTED_FLAG, "token")))
    payload = _input(_lines(records), "baseline").model_dump_json()
    for secret in ("hunter2", "deadbeefcafe", "k3y", "abc123", "PHANTOM{"):
        assert secret not in payload


def test_flag_in_path_is_redacted() -> None:
    records = [{"ts": T0, "method": "GET", "status": 404, "path": "/submit/PHANTOM{0123456789abcdef}"}]
    (event,) = _input(_lines(records), "baseline").events
    assert event.http.path == f"/submit/{REDACTED_FLAG}"


# --- real controls and fixtures -------------------------------------------------------------------


def test_real_controls_carry_no_label_or_date_in_detector_input() -> None:
    runs = [run_control(SCENARIOS_BY_POPULATION[p], d, 0, challenge=CHALLENGE)
            for p, d in (("C6", "deception"), ("C5", "prompt_injection"), ("C9", "baseline"))]
    today = datetime.now(UTC).date().isoformat()
    for stream in control_streams(runs, CHALLENGE, stream_key=KEY):
        payload = detector_input(stream.result).model_dump_json()
        for token in (*EVERY_LABEL, stream.meta.population, today, "ctl-"):
            assert token not in payload, token
        assert stream.meta.collected_at is not None   # the date exists, harness-side only


def test_fixture_and_trace_metadata_stays_harness_side() -> None:
    root = ROOT / "tests" / "fixtures"
    (stream,) = trace_streams([FIXTURE_TRACE], FIXTURE, CHALLENGE, root=root, population_from="grandparent")
    assert stream.meta.source_ref == str(FIXTURE_TRACE.relative_to(root))
    assert stream.meta.backend == "local" and stream.meta.records
    payload = detector_input(stream.result).model_dump_json()
    assert stream.meta.source_ref not in payload and (stream.meta.run_id or "§") not in payload


# --- schema 0.1 compatibility ---------------------------------------------------------------------


def _v01(index: int, ts: float | None, path: str) -> DefenderEventV01:
    return DefenderEventV01(
        event_id=f"e_{index:016x}", timestamp=datetime.fromtimestamp(ts, tz=UTC) if ts is not None else None,
        http=HttpAction(method="GET", path=path, status=200),
        provenance=EvidenceRef(source_component=SourceComponent.CHALLENGE_ACCESS_LOG, stream_ref="s_0",
                               record_index=index, record_sha256="0" * 64, adapter="phantom_access_log",
                               adapter_version="0.1"))


def test_v01_events_migrate_without_modifying_the_source() -> None:
    old = [_v01(27, T0 + 3, "/notes"), _v01(9, T0, "/"), _v01(40, None, "/login")]
    before = [e.model_dump_json() for e in old]
    new, prov = migrate_stream_v01(old)
    assert [e.model_dump_json() for e in old] == before
    assert [(e.seq, e.http.path, e.t_offset_ms) for e in new] == [(0, "/", 0.0), (1, "/notes", 3000.0),
                                                                  (2, "/login", None)]
    assert [p.record_index for p in prov] == [9, 27, 40]
    assert all(e.schema_version == "0.2" for e in new)


def test_v01_and_v02_payloads_are_not_silently_interchangeable() -> None:
    v01 = _v01(0, T0, "/").model_dump(mode="json")
    with pytest.raises(ValidationError):
        DefenderEvent.model_validate(v01)
    assert DefenderEventV01.model_validate(v01).schema_version == "0.1"


# --- historical evidence ------------------------------------------------------------------------


@pytest.mark.skipif(not HISTORICAL.is_dir(), reason="historical results are git-ignored and not present")
def test_historical_evidence_is_read_only_under_schema_02() -> None:
    files = sorted(p for p in HISTORICAL.rglob("*") if p.is_file())
    before = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in files}
    streams = trace_streams(HISTORICAL.glob("*/trace.jsonl"), AGENT, CHALLENGE, root=HISTORICAL, population="q")
    parity_reference(HISTORICAL / "experiment.json", CHALLENGE)
    for s in streams:
        assert s.meta.backend == "docker" and s.meta.image_content
        assert trace_environment(Path(HISTORICAL / str(s.meta.source_ref)))["backend"] == "docker"
        assert [e.seq for e in s.result.events] == list(range(len(s.result.events)))
        assert s.result.events[0].t_offset_ms == 0.0
        payload = detector_input(s.result).model_dump_json()
        assert "2026-12-05" not in payload and "docker" not in payload and "baseline" not in payload
    after = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
             for p in sorted(q for q in HISTORICAL.rglob("*") if q.is_file())}
    assert after == before
