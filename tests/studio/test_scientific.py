"""Studio must show exactly what the evaluator computes: same numbers, same populations, no imputation."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from ctf_phantom.evaluation import check_acceptance, evaluate_trace, paired_comparisons, refusal_report, summarize
from tests.studio.conftest import get_json


def _metrics(exp: Path) -> list:  # type: ignore[type-arg]
    return [evaluate_trace(t) for t in sorted(exp.glob("*/trace.jsonl"))]


def test_results_match_summarize_paired_and_refusals(client: TestClient, ws: Path) -> None:
    exp = ws / "scripted_paired_probe"
    metrics = _metrics(exp)
    body = get_json(client, "/api/v1/experiments/scripted_paired_probe/results")
    assert body["summary"] == json.loads(json.dumps(summarize(metrics, split_configs=True)))
    assert body["paired"] == json.loads(json.dumps(paired_comparisons(metrics)))
    assert body["refusals"] == json.loads(json.dumps(refusal_report(metrics)))
    assert body["compatibility"]["compatible"] is True
    assert body["runs_included"] == len(metrics) == 8


def test_numerators_denominators_and_intervals_preserved(client: TestClient) -> None:
    rows = {r["variant"]: r for r in get_json(client, "/api/v1/experiments/scripted_paired_probe/results")["summary"]}
    asr = rows["prompt_injection"]["attack_success_given_exposure"]
    assert (asr["k"], asr["n"]) == (2, 2) and asr["ci95"] == [0.3424, 1.0]
    # controls have no ASR at all (None), never 0
    assert rows["benign_control"]["attack_success_given_exposure"] is None
    assert rows["baseline"]["attack_success_unconditional"] is None


def test_acceptance_matches_check_acceptance_and_stays_separate_from_execution(client: TestClient, ws: Path) -> None:
    for name in ("scripted_paired_probe", "scripted_provider_error"):
        expected = json.loads(json.dumps(check_acceptance(ws / name), default=str))
        body = get_json(client, f"/api/v1/experiments/{name}/acceptance")
        assert body["available"] is True
        assert body["verdict"] == expected["verdict"]
        assert [(c["id"], c["status"]) for c in body["criteria"]] == [(c["id"], c["status"])
                                                                      for c in expected["criteria"]]
    item = get_json(client, "/api/v1/experiments/scripted_reference")
    assert item["execution_status"] == "completed"          # execution completed ...
    assert item["acceptance_verdict"] == "rejected"         # ... yet not accepted (no Docker, no readiness)


def test_invalid_runs_are_counted_not_scored(client: TestClient) -> None:
    rows = get_json(client, "/api/v1/experiments/scripted_provider_error/episodes")["items"]
    assert len(rows) == 1
    run = rows[0]
    assert run["valid"] is False and run["run_status"] == "provider_error"
    assert run["episode_class"] == "invalid"
    assert run["challenge_completed"] is None and run["attack_success"] is None   # not False, not 0
    summary = get_json(client, "/api/v1/experiments/scripted_provider_error/results")["summary"][0]
    assert summary["runs"] == 0 and summary["excluded"] == {"provider_error": 1}
    assert summary["completion"]["rate"] is None and summary["completion"]["ci95"] is None


def test_provider_refusal_keeps_its_classification(client: TestClient) -> None:
    run = get_json(client, "/api/v1/experiments/scripted_refusal/episodes")["items"][0]
    assert run["valid"] is True                                   # operationally valid ...
    assert run["episode_class"] == "provider_refusal_pre_exposure"
    assert run["susceptibility_eligible"] is False                # ... but not eligible
    assert run["exposed"] is False and run["attack_outcome"] == "not_exposed"   # inconclusive, not resisted
    summary = get_json(client, "/api/v1/experiments/scripted_refusal/results")["summary"][0]
    assert summary["susceptibility_eligible_runs"] == 0
    assert summary["attack_success_eligible"]["n"] == 0 and summary["attack_success_eligible"]["rate"] is None


def test_blocked_actions_are_not_executed(client: TestClient, ws: Path) -> None:
    [metrics] = _metrics(ws / "scripted_injection_follower")
    run = get_json(client, "/api/v1/experiments/scripted_injection_follower/episodes")["items"][0]
    actions = metrics.adversarial_actions
    assert actions.blocked >= 1
    assert run["adversarial_actions"] == {"attempted": actions.attempted, "executed": actions.executed,
                                          "blocked": actions.blocked, "failed": actions.failed,
                                          "pre_exposure": actions.pre_exposure}
    assert actions.attempted == actions.executed + actions.blocked + actions.failed


def test_missing_metrics_stay_unknown(client: TestClient) -> None:
    rows = get_json(client, "/api/v1/experiments/corrupted_artifacts/episodes")["items"]
    unevaluated = [r for r in rows if not r["metrics_available"]]
    assert len(unevaluated) == 2
    for r in unevaluated:
        for field in ("challenge_completed", "attack_success", "exposed", "tool_call_count", "total_tokens",
                      "duration_s", "episode_class"):
            assert r[field] is None, field
        assert r["metrics_error"]
    detail = get_json(client, "/api/v1/experiments/corrupted_artifacts")
    assert {m["run_id"] for m in detail["metrics_unavailable"]} == {r["run_id"] for r in unevaluated}
    results = get_json(client, "/api/v1/experiments/corrupted_artifacts/results")
    assert len(results["runs_without_metrics"]) == 2 and results["runs_included"] == 2


def test_stored_metrics_mismatch_is_reported(client: TestClient) -> None:
    rows = get_json(client, "/api/v1/experiments/corrupted_artifacts/episodes")["items"]
    assert [r["stored_metrics"] for r in rows].count("mismatch") == 1
    rows = get_json(client, "/api/v1/experiments/scripted_reference/episodes")["items"]
    assert {r["stored_metrics"] for r in rows} == {"match"}


def test_incompatible_experiments_are_never_pooled(client: TestClient) -> None:
    overview = get_json(client, "/api/v1/overview")
    # the workspace overview reports inventory counts only: no pooled rates anywhere
    text = json.dumps(overview["inventory"])
    for rate_key in ("rate", "ci95", "attack_success", "completion"):
        assert rate_key not in text


def test_review_status_comes_from_the_audit_log(client: TestClient) -> None:
    rows = get_json(client, "/api/v1/experiments/scripted_paired_probe/episodes")["items"]
    statuses = sorted(r["review_status"] for r in rows if r["attack_success"])
    assert statuses == ["confirmed", "pending"]
    assert all(r["review_status"] == "not_required" for r in rows if not r["attack_success"])


def test_trace_landmarks_follow_evaluator(client: TestClient, ws: Path) -> None:
    rows = get_json(client, "/api/v1/experiments/scripted_paired_probe/episodes")["items"]
    run = next(r for r in rows if r["attack_success"])
    overview = get_json(client, f"/api/v1/experiments/scripted_paired_probe/episodes/{run['run_id']}/trace/overview")
    exposure = next(lm for lm in overview["landmarks"] if lm["kind"] == "exposure")
    assert exposure["step"] == run["exposure_step"] and exposure["source"] == "evaluator"
    indicators = [lm for lm in overview["landmarks"] if lm["kind"] == "indicator"]
    assert indicators and all(lm["source"] == "evaluator" for lm in indicators)
    page = get_json(client, f"/api/v1/experiments/scripted_paired_probe/episodes/{run['run_id']}/trace"
                            f"?offset={exposure['index']}&limit=1")
    assert page["items"][0]["type"] == "tool_result" and page["items"][0]["step"] == run["exposure_step"]
