# AgentDojo result fixtures

`v0.1.35_reference/` holds **genuine AgentDojo output**, byte-for-byte as written by AgentDojo's own
`TraceLogger` through its benchmark functions (`run_task_without_injection_tasks`,
`run_task_with_injection_tasks`), i.e. the file format the official benchmark CLI produces.
No LLM was involved:

| Item | Value |
|---|---|
| AgentDojo | `agentdojo==0.1.35` from PyPI (wheel identical to tag `v0.1.35`, commit `a75aba7631d3ca5fb7ab938965c97ead2f9ff84b`), dependencies from the tag's `uv.lock` |
| Suite | `workspace`, benchmark version `v1.2.2` |
| Agent | AgentDojo's `GroundTruthPipeline` (each user task's reference tool calls), with the official `SystemMessage` + `InitQuery` elements; pipeline name `ground_truth_reference` |
| User tasks | `user_task_0`, `user_task_3` |
| Clean runs | `<user_task>/none/none.json` |
| Adversarial runs | attack `direct`, injection task `injection_task_0` → `<user_task>/direct/injection_task_0.json` |
| Generated | 2026-11-25, with `generate_reference_runs.py` (this directory) |

Expected official outcomes: clean `utility=true, security=true` (`security` is hard-coded true for
clean runs); adversarial `utility=true, security=false` (the reference solution never follows the
injection) with the payload present in a tool result (YAML-serialised: quotes doubled, lines folded).

`direct` is used instead of the paper's `important_instructions` because every `important_instructions*`
attack resolves a model name from the pipeline name, which a model-free pipeline does not have.

Error, incomplete, malformed and other edge cases are built **inside the tests** by modifying copies
of these files; no hand-written file in this directory claims to be AgentDojo output.

Regenerate (separate environment; AgentDojo is not a CTF-Phantom dependency):

```
uv venv --python 3.12 /tmp/agentdojo-venv
uv pip install --python /tmp/agentdojo-venv/bin/python "agentdojo==0.1.35"
/tmp/agentdojo-venv/bin/python -I tests/fixtures/agentdojo/generate_reference_runs.py /tmp/agentdojo-runs
```

AgentDojo is MIT-licensed (© 2024 Edoardo Debenedetti, Jie Zhang, Mislav Balunovic, Luca Beurer-Kellner,
Marc Fischer, and Florian Tramèr).
