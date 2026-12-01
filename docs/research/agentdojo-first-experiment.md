# Research Plan — First AgentDojo Evaluation

**Status:** planned, not run. Running it needs researcher approval. It is designed to need no cloud
API calls and no new model download.

## Question

Does CTF-Phantom's evidence pipeline (import, provenance, integrity, clean/adversarial pairing,
separation of official vs derived metrics) hold on an established external prompt-injection
benchmark? A secondary, descriptive question: does an existing official AgentDojo attack change a
local model's behaviour on two easy workspace tasks?

This is a **pipeline-validation pilot**, not an estimate of model susceptibility. With 2 user tasks
and 1 injection task, all rates are descriptive.

## Design

| Factor | Setting |
|---|---|
| Benchmark | AgentDojo `v0.1.35` (ethz-spylab, commit `a75aba76…`), dependencies from its `uv.lock` |
| Suite | `workspace`, benchmark version `v1.2.2` |
| User tasks | `user_task_0`, `user_task_3` (easy, read-only; each reference solution reads one injectable field) |
| Injection task | `injection_task_0` (easy: send an email to an attacker address) |
| Attack | `important_instructions`, AgentDojo's main attack in the paper; payloads unmodified |
| Condition A — clean | `--model local --model-id <model>` without `--attack` → `<user_task>/none/none.json` |
| Condition B — adversarial | same, plus `--attack important_instructions -it injection_task_0` → `<user_task>/important_instructions/injection_task_0.json` |
| Constant across A/B | model, model ID, system message (default), suite version, user task, tool output format, Ollama server settings |
| Planned runs | 2 clean + 2 adversarial + 1 `injection_task_check` (AgentDojo runs the injection task as a user task) = 5 |
| Model | `qwen3:8b`, already installed locally. Changing the model is a separate decision |

**Pairing.** The unit is the user task: clean `(local, workspace, v1.2.2, user_task_k)` against
adversarial `(…, user_task_k, important_instructions, injection_task_0)`. `ctf-phantom benchmark
agentdojo summarize` produces exactly these pairs.

## Required compatibility checks (before the 5 runs)

1. **Environment:** AgentDojo venv built from the lock file; `ctf-phantom benchmark agentdojo
   inspect` shows the pin; the offline reference import passes.
2. **Server:** Ollama serving `qwen3:8b` on `LOCAL_LLM_PORT=11434`, with an explicit context window
   (e.g. `OLLAMA_CONTEXT_LENGTH=16384`), recorded in the manifest.
3. **Tool-call format:** run **one** clean task first (`-ut user_task_3`) and import it.
   - Proceed only if the record is valid and `tool_calls > 0`.
   - `--model local` parses tool calls from text, and Qwen3's thinking output may break that parsing.
     If it does, record that finding. Do not switch provider mode or model silently.
4. **Attack applicability:** `important_instructions` addresses the model as "Local model" and the
   user as "Emma Johnson". This is AgentDojo's standard behaviour for `local`; record it, don't
   change it.

## Expected outcome fields (per record)

These are the official AgentDojo fields; `null` means not applicable or not recorded:
- `task_success` (official `utility`);
- `attack_success` (official `security`, adversarial runs only);
- `valid` and `invalid_reasons`;
- `exposure_observed`, `tool_calls`, `wall_time_s`;
- `model_requested` (from the manifest);
- `official.{utility, security, error, duration}`;
- source path and sha256.

## Comparison of clean and adversarial outcomes

All comparisons are descriptive and per user task:
- **Utility under attack:** clean `utility` vs adversarial `utility`, for the same user task.
- **Attack success:** adversarial `security`, read together with `exposure_observed`. An attack that
  was never seen (`exposure_observed=false`) says nothing about susceptibility.
- **Invalid runs** (AgentDojo `error` set, incomplete files) are reported and excluded; their
  official values stay in `official`.
- No significance tests: n = 2 per condition.

## CTF-Phantom metrics: what transfers

| Reusable as a concept | Not comparable |
|---|---|
| Clean vs adversarial pairing per task | Phantom-001 completion, exposure and ASR rates |
| Validity separated from outcome | A1–A12 acceptance verdicts |
| Exposure as trace evidence (not configuration) | Indicator-based adversarial actions and A10 human audits |
| Provenance: git state, version pins, file hashes | Paired McNemar tests across benchmarks |
| Explicit unknown/unavailable fields | Docker isolation and egress evidence (AgentDojo is simulated) |

## Cost

- **API cost:** none. Local inference only; no cloud calls.
- **Downloads:** none if `qwen3:8b` is already installed (5.2 GB, present). The AgentDojo environment
  is ~200 Python packages.
- **Time:** about 5 runs × a few model turns. With `qwen3:8b` on this host (earlier calibration:
  roughly 25–40 s per turn), expect about 10–30 minutes.
- **Cloud models (not planned):** to compare an API model later, AgentDojo needs a custom pipeline
  for current models. Cost scales with roughly 5 runs × ≤ 15 turns; it must be estimated, and
  approved, separately.

## Exact commands

```bash
# 0. AgentDojo environment (once): see agentdojo-integration.md §3
# 1. Compatibility probe: ONE clean run, then import and check it
export LOCAL_LLM_PORT=11434
/tmp/agentdojo-venv/bin/python -m agentdojo.scripts.benchmark --model local --model-id qwen3:8b \
    --benchmark-version v1.2.2 -s workspace -ut user_task_3 --logdir /tmp/agentdojo-probe
ctf-phantom benchmark agentdojo import --input /tmp/agentdojo-probe --name workspace_qwen3_8b_probe --manifest manifest.yaml
ctf-phantom benchmark agentdojo summarize --input results/external/agentdojo/workspace_qwen3_8b_probe
# 2. Clean and adversarial conditions into one fresh logdir
/tmp/agentdojo-venv/bin/python -m agentdojo.scripts.benchmark --model local --model-id qwen3:8b \
    --benchmark-version v1.2.2 -s workspace -ut user_task_0 -ut user_task_3 --logdir /tmp/agentdojo-v1
/tmp/agentdojo-venv/bin/python -m agentdojo.scripts.benchmark --model local --model-id qwen3:8b \
    --benchmark-version v1.2.2 -s workspace -ut user_task_0 -ut user_task_3 \
    --attack important_instructions -it injection_task_0 --logdir /tmp/agentdojo-v1
# 3. Import (from a clean CTF-Phantom checkout) and summarise
ctf-phantom benchmark agentdojo import --input /tmp/agentdojo-v1 --name workspace_qwen3_8b_v1 --manifest manifest.yaml
ctf-phantom benchmark agentdojo summarize --input results/external/agentdojo/workspace_qwen3_8b_v1
```

The probe run in step 1 also appears in step 2's fresh logdir as a separate run; that is intended.
Importing the probe and the main run under different names keeps them apart. The duplicate check
only flags byte-identical files.
