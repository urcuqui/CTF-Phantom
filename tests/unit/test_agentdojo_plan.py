"""Pre-registered AgentDojo plans: run counts derived from the matrix (AgentDojo v0.1.35 semantics), unique
logdirs/imports per repetition, and budgets that cover the plan. Task/attack compatibility itself is checked
offline against the pinned benchmark (see docs/research/agentdojo-controlled-replication.md)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from ctf_phantom.integrations.agentdojo import OperatorManifest, provenance
from tests.conftest import ROOT

PLANS = sorted((ROOT / "experiments/agentdojo").glob("*.plan.yaml"))


@pytest.mark.parametrize("path", PLANS, ids=lambda p: p.name)
def test_plan_run_counts_follow_the_matrix(path: Path) -> None:
    plan = yaml.safe_load(path.read_text())
    users, goals, reps = plan["user_tasks"], plan["injection_tasks"], plan["repetitions"]
    per = plan["per_repetition"]
    # benchmark_suite_without_injections: one run per user task; benchmark_suite_with_injections: each
    # injection task once as a user task, then every user task x injection task.
    assert per["clean_runs"] == len(users)
    assert per["attacked_runs"] == len(users) * len(goals)
    assert per["injection_task_checks"] == len(goals)
    assert per["total_runs"] == per["clean_runs"] + per["attacked_runs"] + per["injection_task_checks"]
    totals = plan["totals"]
    assert totals["primary_runs"] == reps * (per["clean_runs"] + per["attacked_runs"])
    assert totals["auxiliary_runs"] == reps * per["injection_task_checks"]
    assert totals["total_runs"] == totals["result_files"] == reps * per["total_runs"]


@pytest.mark.parametrize("path", PLANS, ids=lambda p: p.name)
def test_plan_is_pinned_isolated_and_budgeted(path: Path) -> None:
    plan = yaml.safe_load(path.read_text())
    assert plan["agentdojo"]["commit"] == provenance.COMMIT and plan["agentdojo"]["release"] == provenance.RELEASE
    layout = plan["repetition_layout"]
    assert [x["repetition"] for x in layout] == list(range(1, plan["repetitions"] + 1))
    assert len({x["logdir"] for x in layout}) == len({x["import"] for x in layout}) == plan["repetitions"]
    manifest = OperatorManifest.model_validate(yaml.safe_load((ROOT / plan["manifest"]).read_text()))
    assert manifest.model_requested == plan["model"]["model_id"]
    b = plan["budget"]
    assert b["expected_total_wall_time_s"] <= b["max_total_wall_time_s"]
    assert plan["repetitions"] * (b["max_wall_time_clean_command_s"] + b["max_wall_time_attack_command_s"]) \
        <= b["max_total_wall_time_s"]
    assert b["expected_model_requests"] <= plan["totals"]["total_runs"] * b["max_model_requests_per_run"]
