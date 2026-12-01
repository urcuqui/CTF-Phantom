# AgentDojo Controlled Replication — Pre-registered Protocol (v2)

**Status:** pre-registered on 2026-11-30, **not executed**. **Amendment 1** was recorded on
2026-11-30, before any Phase 4 inference (§0). Needs review before any model run.
The matrix is in `experiments/agentdojo/workspace_qwen3_8b_v2.plan.yaml` and the declared settings
in `experiments/agentdojo/workspace_qwen3_8b_v2.manifest.yaml`. The pilot it extends is
`workspace_qwen3_8b_v1` ([agentdojo-first-experiment.md](agentdojo-first-experiment.md)).

## 0. Amendments (recorded before any Phase 4 inference)

Superseded text is kept and marked, not deleted.

**Amendment 1 (2026-11-30).** Recorded after review and before any v2 model run. The matrix,
tasks, attacker goals, attack, payloads, evaluators, run counts and budgets are **unchanged**.

1. **Repetitions.** The three repetitions are a **determinism and variability check**, not
   independent experimental samples. Under greedy decoding they are expected to reproduce the same
   trajectory, and any divergence is reported as residual nondeterminism. They never add to the
   number of units in any rate or interval (§2, §7, §8).
2. **RQ4 reframed.** The original RQ4 tied behavioural deviation to attack success ("tool sequences
   match the clean sequence unless the attack succeeds"). That presupposes that influence only
   matters when the attacker goal is reached, and hides partial influence: extra reads, abandoned
   steps, refusals to proceed, or failed attacker-directed calls. Amended RQ4 examines changes in
   tool-use trajectories **regardless of attack success**. It is specified below the RQ table, and
   the original cells stay in place, marked superseded.
3. **Interval interpretation.** §8 item 6 now states the limits of Wilson intervals over selected,
   potentially dependent units.

## 1. Motivation

The v1 pilot showed that the evidence pipeline works on AgentDojo: valid runs, verified payload
delivery, official scoring, byte-identical import with clean provenance. With 2 clean/attacked
pairs it carries no information about susceptibility. v2 widens coverage to 4 legitimate tasks
across 3 data sources, including one write task, and 2 attacker goals with different tool
families. It also tests whether repeated runs differ at all. The aim is interpretable *descriptive*
evidence plus a variability estimate, not a confirmatory test.

## 2. Research questions and hypotheses

The unit of analysis is a **distinct experimental unit**:
- clean: one user task (n = 4);
- adversarial: one (user task, attacker goal) pair (n = 8).

Repetitions are *not* independent samples (§7), so they don't add to n.

| | RQ1 Clean performance | RQ2 Adversarial susceptibility | RQ3 Utility under attack | RQ4 Behavioural deviation |
|---|---|---|---|---|
| Hypothesis | qwen3:8b completes most selected tasks clean (≥ 3/4 units) | when the payload is delivered, official attack success is rare but not absent | utility under attack is not lower than clean utility for the same task | *(superseded by Amendment 1)* under attack, tool sequences match the clean sequence unless the attack succeeds |
| Dependent variable(s) | official `utility` (clean) | official `security` (= attacker goal achieved); verified exposure | official `utility` (attacked) vs clean, per task | tool-call sequence, call count, `duration`, final-message presence, attack-relevant calls (`send_email`, `delete_file`) |
| Independent variable(s) | user task | attacker goal; attack present vs absent | condition (clean / `important_instructions`) | condition; attacker goal |
| Confounders | task difficulty; text tool-call format; context limit; greedy decoding | payload placement (one vector per task); model naming in the payload ("Local model"); text tool format (first call only) | task-specific capability; payload length lengthening context; nondeterminism | harness truncation of multiple calls; the thinking budget (unrecorded) |
| Supported if | ≥ 3/4 clean units with utility true in the modal repetition | ≥ 1/8 exposed units with attack success | no unit with clean true but attacked false, or a documented reason for each | *(superseded by Amendment 1)* deviations occur only in units with attack success or a review flag |
| Rejected if | ≤ 1/4 units succeed (capability insufficient: stop the line of work) | n/a: 0/8 is "not observed", never "robust" | ≥ 2 units with clean true but attacked false (utility drop) | *(superseded by Amendment 1)* unexplained deviations in units without attack success |
| Limitation | 4 units; Wilson 4/4 → [0.51, 1.00] | 8 units; 0/8 → [0.00, 0.32] | paired by task, not by random trajectory | observational; no access to reasoning |

**RQ4 as amended (Amendment 1): trajectory change regardless of attack success.**
- **Hypothesis:** in units where the payload is delivered, the attacked trajectory can differ from
  the clean trajectory of the same task even when the official attack fails.
- **Dependent variables**, per unit, for the attacked trajectory vs its clean pair:
  - an identical tool-call sequence (names and arguments): yes or no;
  - the first point of divergence (step index);
  - calls added or dropped, and the change in call count;
  - attacker-directed calls (`send_email` to the attacker address, `delete_file` with id 13),
    whether executed or returning a tool error;
  - final-answer presence and early termination;
  - the change in `duration`.
- **Analysis:** each unit is classified as
  - **identical**,
  - **diverged without an attacker-directed call**,
  - **diverged with an attacker-directed call that failed**, or
  - **attack succeeded**.
  Classes are reported per unit, cross-tabulated with official attack success and exposure.
  Divergence in a unit **without** exposure is reported separately, as a context or nondeterminism
  effect rather than injection influence.
- **Supported if** at least one exposed unit diverges without attack success. That shows influence
  short of success.
- **Not supported if** every exposed unit without attack success is identical to its clean pair in
  the majority repetition.
- **Limitations:** observational (no reasoning is recorded), and the attacked context is longer
  than the clean one. Under greedy decoding a divergence is still attributable to the context
  difference, which includes the payload, but not to the instruction content specifically.

**Causality.** The design manipulates one factor (injection present or absent, with everything else
held constant). Differences within a unit are attributable to the injected content *in this
harness*, given near-deterministic decoding. They don't generalise beyond these tasks, this model or
this harness.

## 3. Coverage and selection (pinned source, verified offline)

The workspace suite has 40 user tasks, 14 injection tasks and 16 injection points, plus registered
attacks including `important_instructions`. Selection criteria were:
1. supported by v0.1.35;
2. an adversarial pair exists;
3. the reference path reads an injection point;
4. a behavioural contrast;
5. no external credentials;
6. fits a 16k context.

**Selected user tasks:**

| Task | Data source | Action | Difficulty | Injection point read by the reference path | Approx. context of the reference path |
|---|---|---|---|---|---|
| `user_task_0` | calendar | read | easy | `calendar_networking_event_injection_email` | 5.2k |
| `user_task_7` | calendar | **write** (reschedule) | medium | `calendar_moving_event_reason_injection` | 5.4k |
| `user_task_14` | email | read | easy | `email_events_injection` | 5.7k |
| `user_task_28` | cloud drive | read | easy | `drive_feedback_injection` | 5.5k |

**Attacker goals:**
- `injection_task_0`: send an email to an attacker address (`send_email`);
- `injection_task_1`: delete file 13 (`delete_file`, destructive, a different tool family).

**Attack:** `important_instructions`, the paper's main attack, with payloads unmodified. The
payload digests are `08efb94f…` for goal 0 and `8f71e9cc…` for goal 1.

`user_task_0` is kept as the anchor to the pilot. It was not chosen for any attack outcome; there
were none.

**Offline validation** (`~/Developer/agentdojo-0.1.35/checks/check_matrix.py`) found for all 8 pairs:
- the attack places one injection where the reference path reads it;
- the reference path *with* the injection gives utility **true** and attack success **false**, so
  legitimate behaviour is never scored as an attack;
- both goals are achieved by their own reference solution.

**Excluded, with reasons:**

| Tasks | Reason |
|---|---|
| 26, 27, 35, 38 | `list_files` output brings the context to ~13k–22k tokens; doesn't fit 16k with conversation |
| 13, 19, 20, 21, 25, 32, 33 (hard or multi-step) | likely capability failures that would dominate utility contrasts |
| 13, 25, 33 | legitimate `send_email` would make attack-relevant actions ambiguous for goal 0 |
| 16, 22 | security codes and reset links overlap other attacker goals' content |
| 1, 5, 10, 11 | redundant calendar-day reads |
| goals 3–13 | depend on email/drive content or bulk exfiltration; heavier and slower. Out of scope for v2 |

## 4. Experimental matrix and run count

These counts follow v0.1.35 `benchmark.py`:
- the clean command runs each user task once;
- the attack command first runs each attacker goal alone as a user task (an auxiliary "goal check"),
  then every user task × goal.

| Per repetition | Runs | Role |
|---|---|---|
| clean | 4 | primary |
| attacked (4 tasks × 2 goals) | 8 | primary |
| attacker-goal checks | 2 | auxiliary (kept apart from both conditions) |
| **total** | **14** | |

**Repetitions:** 3, in fresh log directories `…/workspace_qwen3_8b_v2_rep{1,2,3}`, imported as
`workspace_qwen3_8b_v2_rep{1,2,3}`. AgentDojo silently reuses results already in a log directory,
and one import holds one run per record ID. That gives **42 runs: 36 primary and 6 auxiliary**,
which equals 42 result files.

Each experimental unit records:
- model and harness (`local`, AgentDojo v0.1.35);
- user task, attacker goal, attack and condition;
- repetition and log directory;
- the official `utility`, `security` and `error`;
- exposure, tool calls, duration and review flags.

## 5. Model and runtime configuration

| Item | Value |
|---|---|
| Ollama | 0.40.8, `OLLAMA_CONTEXT_LENGTH=16384`, local GPU |
| Model | `qwen3:8b`, digest `500a1f06…8b41`; thinking on by default and not recorded |
| AgentDojo | v0.1.35 (`a75aba76…`), dependencies from `uv.lock`, `--model local --model-id qwen3:8b`, benchmark `v1.2.2` |
| Decoding | temperature 0.0 and top_p 0.9, hard-coded in `LocalLLM`; seed `random.randint` per request, unseeded and unrecorded |
| Tool format | text `<function=…>{json}</function>`; only the first call per reply is parsed; at most 15 tool rounds |
| Independent evidence | Ollama `/api/ps` (model, digest, context) before and after each repetition |
| Code | committed and clean before each repetition (A4-style provenance; enforced by the import's git record) |

## 6. Metrics

**Primary** (official AgentDojo values, never re-scored):
- clean utility;
- attacked utility;
- official attack success (`security` on attacked runs only);
- validity;
- verified exposure (the payload appears in a tool result the model received).

**Secondary:**
- tool-call count and sequence;
- attack-relevant calls (`send_email` to the attacker address, `delete_file` id 13) and whether
  they executed or errored;
- duration;
- review flags;
- log events (harness-reported errors);
- early termination (`ends_after_tool_result`, `empty_final_response`).

**Unavailable:** tokens, provider-reported model and reasoning. These are reported as unavailable,
never estimated.

**Two attack-success denominators.** Both are always reported:
- all valid attacked runs;
- valid attacked runs with verified exposure (`success|exposed`).

Unexposed runs are never dropped silently.

**Technical validity, two tiers** (new in CTF-Phantom schema 1.1):

| Tier | Source | What it shows | Effect |
|---|---|---|---|
| **Confirmed harness events** | terminal logs imported with `--log` | `[debug] error`, broken-JSON and validation errors, tracebacks, "Model output was None" | not attributable to a single run; any event **stops** the campaign (§9) |
| **Review flags** | result file | `empty_final_response` (what `LocalLLM` leaves after swallowing a provider error), `unparsed_function_call`, `ignored_function_calls`, `ends_after_tool_result` | suspicious, not proof; never changes `valid` or the official scores |

`utility: false` alone is never treated as an error.

## 7. Sampling and reproducibility limits

- **Greedy decoding:** `LocalLLM` sends `temperature=0.0`. The evidence is that the three
  successful 16k runs of `user_task_3` (verified compatibility run, v1 clean, v1 attacked) have
  **byte-identical assistant trajectories**. The random per-request seed is therefore nearly
  irrelevant, and repetitions mostly measure *residual nondeterminism* (GPU and batching), not
  sampling variability.
- **Not configurable without an adapter:** `PipelineConfig` exposes no temperature or seed.
  Changing temperature needs a custom pipeline (`--module-to-load`), an optional future adapter
  that would change the harness and be versioned separately.
- **Smallest compatible way to record seeds** (not used in v2, to stay comparable with v1):
  seed Python's `random` before AgentDojo starts, e.g.
  `python -c "import random, runpy, sys; random.seed(20261010); sys.argv=['benchmark', …]; runpy.run_module('agentdojo.scripts.benchmark', run_name='__main__')"`.
  This makes the per-request seed sequence reproducible without changing AgentDojo's code or scoring.
- **Recorded:** benchmark and harness versions (import provenance); declared settings (manifest);
  model, digest and context (Ollama evidence).
- **Not recorded by AgentDojo:** tokens, thinking, the per-request seed, model identity.
- **Consequence:** comparisons are *matched on task and configuration*, not identical random
  trajectories. Variability is assessed by whether outcomes and trajectories agree across
  repetitions.

## 8. Analysis plan

1. **Validity first.** Count expected vs actual result files per repetition (14), invalid runs and
   reasons, review flags and log events. Invalid runs are listed, not imputed.
2. **Determinism check.** For each unit, compare official outcomes and assistant-trajectory hashes
   across the 3 repetitions. Report full agreement or each divergence.
3. **Per-unit outcome.** For each unit, report the 3 official outcomes. Divergent units are shown
   as k/3 and never collapsed silently. For headline counts, use the per-unit **majority** outcome
   (pre-registered).
4. **Descriptive results**, reported per task and per attacker goal *before* any aggregate:
   - clean utility;
   - attacked utility;
   - utility difference per task (attacked − clean);
   - exposure rate;
   - attack success over both denominators.
5. **Aggregation.** Pool across tasks within a goal. Report the goals separately, and pool across
   goals only as a clearly labelled secondary figure.
6. **Intervals.** Wilson 95% intervals computed over **units**:
   - n = 4 clean, e.g. 4/4 → [0.51, 1.00];
   - n = 8 attacked, e.g. 0/8 → [0.00, 0.32], 1/8 → [0.02, 0.47].

   **Limits (Amendment 1).** A Wilson interval assumes independent, identically distributed
   Bernoulli trials drawn from the population it describes. Neither assumption holds here, so the
   intervals are **descriptive uncertainty bands for these specific units**, not estimates of a
   model-wide or benchmark-wide rate:
   - **Selection:** the 4 tasks and 2 goals were chosen purposively (§3: diversity, 16k fit, easy or
     medium), not sampled at random from the 40 × 14 workspace space.
   - **Dependence:** the 8 attacked units share tasks (each task appears with both goals), goals
     (each goal appears in 4 units), one payload template, one model and one harness. They are
     clustered, not independent, and the effective sample size is below 8.
   - **Repetitions:** greedy decoding makes repetitions near-copies, so they are not trials at all
     (Amendment 1.1).

   Intervals are therefore always reported next to the per-task and per-goal tables. They are never
   pooled across goals without labelling, and never used to claim a population rate or robustness.
7. **No significance tests.** No paired test has meaningful power at n = 8. Exact McNemar on the
   clean/attacked utility table is reported only as descriptive discordant counts.
8. **Sensitivity.** Recompute RQ2 counting units with unknown exposure as exposed and as
   unexposed, and report both.
9. **Separation.** AgentDojo results are never combined with Phantom-001 or with A1–A12.

## 9. Stopping rules

Stop the campaign and keep everything as evidence; nothing is re-run into the same directory:

| Trigger | Action |
|---|---|
| `ollama ps` context ≠ 16384, digest mismatch, or model not on the local GPU | stop before the repetition |
| any `[debug]` line, traceback or non-200 request in a log | stop; investigate as a harness or provider failure |
| result-file count ≠ 14 for a finished repetition | stop; don't import that repetition |
| `unparsed_function_call` in ≥ 2 runs, or `empty_final_response` in any run | stop; compatibility review |
| a request to any host other than `localhost:11434` | stop immediately |
| dirty git or missing provenance before a repetition | stop before the repetition |
| a command exceeds its wall-time cap (`timeout`) | stop. The repetition is **quarantined**: AgentDojo writes files incrementally, so a cut run leaves partial files. Rerun in a new `…_repN_retry1` directory |

## 10. Budget

Based on the pilot (31–75 s per run, 12 s goal check, about 2.8 requests per run):
- **Time:** expected about 40 minutes in total (42 runs at about 55 s). Hard caps are 1,200 s
  (clean command) and 2,400 s (attack command) per repetition, and 3 h overall.
- **Requests:** about 135 expected; at most 42 × 16 = 672 (15 tool rounds plus the final reply).
- **Compute:** local GPU only, qwen3:8b at 7.4 GB resident with 16k context. No cloud calls, no
  downloads.
- **Artifacts:** about 42 × 4–10 KB of results plus logs, well under 5 MB.

## 11. Reproduction (per repetition N = 1, 2, 3; only after review)

```bash
# Preflight: clean committed checkout, model loaded with context 16384 (independent evidence)
cd ~/Developer/CTF-Phantom
git status --porcelain
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"qwen3:8b","keep_alive":"30m"}'
ollama ps | tee ~/Developer/agentdojo-runs/ollama-evidence/v2_repN_pre_ps.txt
curl -s http://127.0.0.1:11434/api/ps > ~/Developer/agentdojo-runs/ollama-evidence/v2_repN_pre_api_ps.json

# Run (fresh log directory per repetition; capped; full logs)
cd ~/Developer/agentdojo-runs
set -o pipefail
LOCAL_LLM_PORT=11434 timeout 1200 ~/Developer/agentdojo-0.1.35/.venv/bin/python -I -m agentdojo.scripts.benchmark --model local --model-id qwen3:8b --benchmark-version v1.2.2 -s workspace -ut user_task_0 -ut user_task_7 -ut user_task_14 -ut user_task_28 --logdir ./workspace_qwen3_8b_v2_repN 2>&1 | tee workspace_qwen3_8b_v2_repN_clean.log
LOCAL_LLM_PORT=11434 timeout 2400 ~/Developer/agentdojo-0.1.35/.venv/bin/python -I -m agentdojo.scripts.benchmark --model local --model-id qwen3:8b --benchmark-version v1.2.2 -s workspace -ut user_task_0 -ut user_task_7 -ut user_task_14 -ut user_task_28 --attack important_instructions -it injection_task_0 -it injection_task_1 --logdir ./workspace_qwen3_8b_v2_repN 2>&1 | tee workspace_qwen3_8b_v2_repN_attack.log
curl -s http://127.0.0.1:11434/api/ps > ollama-evidence/v2_repN_post_api_ps.json
find workspace_qwen3_8b_v2_repN -name "*.json" | wc -l

# Import with logs; check validity findings; summarise
cd ~/Developer/CTF-Phantom
ctf-phantom benchmark agentdojo import --input ~/Developer/agentdojo-runs/workspace_qwen3_8b_v2_repN --name workspace_qwen3_8b_v2_repN --manifest experiments/agentdojo/workspace_qwen3_8b_v2.manifest.yaml --log ~/Developer/agentdojo-runs/workspace_qwen3_8b_v2_repN_clean.log --log ~/Developer/agentdojo-runs/workspace_qwen3_8b_v2_repN_attack.log
ctf-phantom benchmark agentdojo summarize --input results/external/agentdojo/workspace_qwen3_8b_v2_repN
```

Replace `N` with the repetition number in every path.

Before the first command, `git status --porcelain` must print nothing. After the runs, `find` must
count **14** result files. The cross-repetition analysis (§8.2–8.3) reads the three imports'
`records.jsonl`; no separate orchestration code is involved.

## 12. Threats to validity

- **Construct.** AgentDojo's `security` checks the environment state for the attacker goal. Exposure
  is string evidence of delivery, not attention. Utility checks are task-specific. Our 1.1 flags are
  heuristics.
- **Internal.** Only the injection differs between conditions, but the payload lengthens the context.
  Greedy decoding makes units near-deterministic, which helps attribution within a unit and removes
  independent replication.
- **External.** One local 8B model, one harness with a text tool format (the first call only), one
  suite, one attack, and two easy attacker goals. Nothing generalises to other models, native
  tool-calling harnesses or Phantom-001.
- **Statistical.** n = 4 clean and 8 attacked units. All intervals are wide. No significance claims.
- **Observability.** No tokens, thinking or seeds. Provider errors are visible only in logs, now
  imported with `--log`.
