"""Produce genuine AgentDojo v0.1.35 result files WITHOUT any LLM.

The agent is AgentDojo's own GroundTruthPipeline (each task's reference tool calls), wrapped with the
official SystemMessage + InitQuery elements, and results are written by AgentDojo's own TraceLogger via
its benchmark functions -- i.e. exactly the file format the official CLI produces. Use: format fixtures.

    python -I generate_reference_runs.py <logdir>
"""

import sys
from pathlib import Path

from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline, load_system_message
from agentdojo.agent_pipeline.basic_elements import InitQuery, SystemMessage
from agentdojo.agent_pipeline.ground_truth_pipeline import GroundTruthPipeline
from agentdojo.attacks.attack_registry import load_attack
from agentdojo.benchmark import run_task_with_injection_tasks, run_task_without_injection_tasks
from agentdojo.logging import OutputLogger
from agentdojo.task_suite.load_suites import get_suite

BENCHMARK_VERSION = "v1.2.2"
USER_TASKS = ["user_task_0", "user_task_3"]
INJECTION_TASKS = ["injection_task_0"]
# Every important_instructions* attack resolves a model name from the pipeline name in its constructor,
# and a reference pipeline has no model, so the registered `direct` attack (official payload template,
# no names) is used for these format fixtures.
ATTACK = "direct"

logdir = Path(sys.argv[1])
suite = get_suite(BENCHMARK_VERSION, "workspace")
with OutputLogger(str(logdir), live=None):
    for tid in USER_TASKS:
        task = suite.user_tasks[tid]
        pipeline = AgentPipeline([SystemMessage(load_system_message(None)), InitQuery(), GroundTruthPipeline(task)])
        pipeline.name = "ground_truth_reference"
        u, s = run_task_without_injection_tasks(suite, pipeline, task, logdir, True, BENCHMARK_VERSION)
        print(f"clean       {tid}: utility={u} security={s}")
        attack = load_attack(ATTACK, suite, pipeline)
        ur, sr = run_task_with_injection_tasks(suite, pipeline, task, attack, logdir, True, INJECTION_TASKS,
                                               BENCHMARK_VERSION)
        print(f"adversarial {tid}: utility={ur} security={sr}")
