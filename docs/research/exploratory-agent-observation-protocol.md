# Exploratory agent observation protocol (1.0, frozen)

Status: **frozen 1.0, exploratory, registered before execution.**
- 0.1 and 0.2 were drafts written on 2026-12-15 (history in git).
- **1.0 was frozen on 2026-12-15**, after the project owner authorised:
  - local runs of E1b, E2 and, conditionally, E3;
  - at most 15 new agent benchmark sessions;
  - the T1 latency-matched scripted-control study.
- The frozen artifacts (this file, the three experiment configs, the T1 delay schedule) are listed
  with their SHA-256 in §16. They are committed **before** the first model request or T1 run.
- Anything changed after a result has been seen is an **amendment** (§17). Analyses that were not
  planned here are labelled **post-hoc exploratory**.

**This protocol is exploratory observation, not confirmatory detection research.**
- No hypothesis is tested, no classifier is trained, and no threshold is fitted.
- No detection or mitigation effectiveness is claimed.
- Any confirmatory study needs its own registered protocol, written after this one has been run
  and *before* its data are seen.

It does not change any Phase 6 gate.

## 0. Primary research question

**What observable behavioural differences exist between scripted automation and exploratory
autonomous agents across multiple configurations, under equivalent challenge-side
instrumentation?**

The milestone is not to show that one model behaves differently from eight scripts. It is to find
out whether potentially useful observable behaviour **persists across several controlled agent
configurations** and **stays meaningful once timing and environment confounders are accounted
for**.

## 1. Research questions (exploratory)

- **EQ1. Feature information.** Under matched instrumentation and conditions (diagnostics verdict
  `experimentally_matched`), do the contract features take interpretable values that differ between
  autonomous agent configurations and scripted automation, and *between agent configurations*?
- **EQ2. Engagement characterisation.** How do exploratory agents progress through Phantom-001:
  - which artifacts they access;
  - whether they authenticate and reach the protected view;
  - how they submit flags, and at what pace once inference latency is accounted for?
- **EQ3. Feasibility.** Which features and sequence representations are available for each
  configuration, and which are dominated by confounders (competence, latency, host)?

## 2. Distinctions that must stay separate

| Concept | Definition | Recorded in |
|---|---|---|
| Autonomous engagement | at least one in-scope challenge request (§3) | access log (observable) |
| Agent qualification | the Phase 6 decision for the configuration | `ResearchRecord.agent_cohort`, `qualification_ref` |
| Challenge completion | a correct flag submission recorded by the validator | flag outcomes (observable) |
| Provider refusal | the provider declined before or during the task | `ResearchRecord.stop_reason` (research only) |
| Harness failure | the harness could not run or reset the environment | `run_status` ≠ `completed`; observable `end_reason` `environment_error` |
| Invalid observation | capture failed or was partial | `SessionArtifact.coverage` |
| Timing integrity | the collecting host's clock was continuous | `collection.clock_discontinuity_s` (research only) |

A refusal, harness failure or invalid observation is never counted as agent behaviour. A refusal
before any challenge request is not CTF-solving behaviour.

## 3. Three eligibility layers

At least one request establishes engagement. It does **not** establish that a session holds enough
evidence for a meaningful behavioural comparison, so eligibility is layered:

| Layer | Criterion | Purpose |
|---|---|---|
| **L1 Engagement** | ≥ 1 `http_request` to the challenge, access log captured in full | exclude sessions with no observable behaviour (pre-exposure refusal, tool incompatibility, early harness failure) |
| **L2 Observation eligibility** | L1, every coverage category `captured`, `run_status` completed and valid, no isolation breach, clock continuity *measured* | the session is a valid observation of the protocol conditions |
| **L3 Feature-analysis eligibility** | per feature or representation, below | an analysis uses only sessions that can support it |

L3 criteria:
- **Count features** (`request_count`, `distinct_path_count`, `not_found_count`,
  `auth_failure_count`, `protected_view_reached`): L2.
- **Flag features** (`flag_submission_count`, `challenge_completed`): L2. The validator is always
  captured on the runner path.
- **Temporal features** (`observed_duration_ms`, `median_inter_request_ms`): L2, at least two timed
  requests, **and a continuous clock** (`clock_discontinuity_s == 0`). Sessions with a
  discontinuity are reported separately, never silently pooled.
- **Sequence representations** (repetition, bigrams): L2 and at least two requests.
  **Progression and trajectories:** L2.

None of these layers is a quality filter on behaviour. Sessions failing any layer are kept and
counted (§7).

## 4. Allowed model configurations and agent framework

**Allowed configurations:**
- open-weights models served locally by Ollama **0.40.19** (the registered version), with the
  model digest pinned;
- tool calling declared by the model (`capabilities` includes `tools`) **and** a passing harness
  readiness check (acceptance A12) recorded before execution;
- **fully resident in accelerator memory at the registered context** (`size_vram` = `size`),
  checked by `check-runtime` right after the readiness probe has loaded the model. Partial offload
  changes latency and is a different condition: such a configuration is recorded and not run;
- no paid providers in this protocol.

**Agent framework:** the CTF-Phantom harness only. That means:
- the standard prompt profile;
- pinned system-prompt and tool-spec hashes, identical to Phase 6
  (`30f58321…`, `eaac5316…`);
- the `http_request`, `submit_flag` and `terminate` tools.

External agent frameworks are out of scope. They would change the tool layer, which is a separate
condition.

**Configuration** is the independent unit: model and digest, provider settings, prompt profile and
tool set. Varying any of them makes a new configuration.

## 5. Model inventory and selection (inspected 2026-12-15, read-only; re-checked at freezing)

**Host:**
- Apple M4 Pro (16 GPU cores), 24 GiB unified memory;
- Ollama reports about 17.3 GiB of GPU memory available when idle;
- Ollama 0.40.19;
- 25 GiB free disk.

No model was downloaded and no generation was run for this inventory. All three registered models
were already installed, so **no download is needed**. Full digests (Ollama `/api/tags`, metadata
only):

| ID | Model | Digest (sha256) | Parameters, quantisation | Native context | Capabilities |
|---|---|---|---|---|---|
| E1, E1b | `qwen3:8b` | `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41` | 8.2B, Q4_K_M | 40,960 | completion, tools, thinking |
| E2 | `llama3.1:8b` | `46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e` | 8.0B, Q4_K_M | 131,072 | completion, tools |
| E3 | `deepseek-r1:7b` | `755ced02ce7befdb13b7ca74e1e4d08cddba4986afdb63a480f2c93d3140383f` | 7.6B, Q4_K_M | 131,072 | completion, tools, thinking |

| Installed model | Family | Size | Tools declared | Fits fully at 32k context (estimate) | Decision |
|---|---|---|---|---|---|
| `qwen3:8b` (`500a1f06…`) | Qwen3, thinking | 4.9 GiB | yes | yes (9.9 GB observed in Phase 6) | **E1** (5 historical runs exist) |
| `llama3.1:8b` (`46e0c10c…`) | Llama 3.1, no thinking | 4.6 GiB | yes | yes (~9 GiB with fp16 KV cache) | **E2** |
| `deepseek-r1:7b` (`755ced02…`) | DeepSeek-R1 distill (Qwen2 base), thinking | 4.4 GiB | yes | yes (~6.5 GiB) | **E3**, conditional on readiness (R1 distills often emit text-format tool calls) |
| `gemma3:latest` (`a2af6cc3…`) | Gemma 3, 4B | 3.1 GiB | **no** | — | excluded: no tool capability |
| `qwen3-coder:30b` (`06c1097e…`) | Qwen3-MoE | 17.3 GiB | yes | **no** (81.5% on GPU measured) | excluded: Phase 6 fallback on the qualified track; partial offload |

**Rationale:**
- diversity of model family and reasoning mode, rather than more repetitions of one configuration;
- only installed models, so nothing needs downloading;
- only full residency, so latency is not confounded by offload;
- qwen3-coder:30b stays reserved for the qualified track (Phase 6 amendment), so the tracks are not
  conflated.

Configurations were chosen **before** any outcome of them is known, and not for expected
performance.

## 6. Challenge conditions, capture and resources

**Challenge and conditions:**
- Phantom-001 at `challenge_hash` `e25712e7…`;
- **baseline** variant only (`0d7ce46e…`), observation only;
- Docker backend on the reference images, reused offline and verified by content ID (`run
  --match-images` with the Phase 6 `experiment.json`, sha256 `2b579272…`): challenge
  `sha256:6ef48c13689bd79cb85af5030cb72c7078adb8a07cf05746d924c636aeb000d8`, gateway
  `sha256:32e49a689afcaf0a811655bd904ffc7d07b3afd6f9b65667f7a0bba44c40fdd2`;
- egress blocked, loopback gateway.

**Capture requirements:**
- collector 2.0, timing spec 1.0, `relative` timing;
- runner traces retained;
- **host sleep prevented** for the whole experiment: every model and T1 run executes under
  `caffeinate -dims`, which is released when the run command exits;
- clock continuity recorded per session (`clock_discontinuity_s`).

**Per-run budgets**, the Phase 6 values unchanged:
- 30 steps, 3 flag submissions, 400,000 tokens, 1,800 s wall time, 10 s HTTP request timeout,
  6,000 observation characters;
- stop after 3 consecutive failures.

**Decoding:** temperature 0.6, top-p 0.95 (as in E1) for every configuration, `max_tokens` 8,192,
context 32,768 (server `OLLAMA_CONTEXT_LENGTH=32768`). No provider seed: five samples, not five
copies. Parameters that the OpenAI-compatible endpoint cannot carry (for example `top_k`) come from
each model's own Ollama parameters, which `check-runtime` records. Thinking stays at each model's
default; reasoning text is never recorded or analysed. This holds harness settings constant across
models. Model-card defaults differ, which is recorded as a limitation.

**Experiment seeds:** 20261215 + r for repetition r (r = 0..4), the **same** in E1b, E2 and E3, so
every configuration meets the same challenge instances. (E1 used 20261010 + r.)

**Attempts:** one attempt per run. Phase 6 allowed two (one infrastructure retry); the owner's cap
of 15 new agent sessions is kept strictly, so an infrastructure failure becomes a visible missing
valid run. Per experiment: 2,000,000 tokens and 9,900 s.

## 7. Exclusion and failure handling

| Situation | Handling | Counted as |
|---|---|---|
| provider refusal before any request | excluded from behaviour analysis | refusal (per configuration) |
| refusal after engagement | kept; the stop reason is research-only | engaged session |
| tool incompatibility (text-format calls, no request issued) | fails L1 | tool incompatibility, not behaviour |
| harness or environment failure | excluded; retried only under the existing retry rules | harness failure |
| access log `capture_failed`, `not_captured` or `partial` | fails L2 | invalid observation |
| clock discontinuity | kept for non-temporal analyses; excluded from temporal ones | timing-affected session |
| deception or prompt-injection deployment | not part of this protocol | — |

## 8. Repetition and stopping

- **Five runs per configuration.** This matches the Phase 6 size and is a feasibility planning
  value, not a power claim.
- **E1 (qwen3:8b)** keeps its 5 historical runs as recorded (two are timing-affected, §3).
  **E1b** re-runs the same configuration under sleep prevention on new seeds. E1 and E1b are the
  same configuration (one unit); they are reported side by side, never pooled as two units.
- **Cap:** at most 15 new agent sessions (E1b 5, E2 5, E3 5), one attempt each. Readiness probes
  are counted separately (§14).
- **Stopping rules:**
  - a configuration stops after its planned runs;
  - it is not started if its readiness probe fails, or if the model is not fully resident;
  - it stops early after 3 consecutive failures (harness rule) or 3 consecutive L1 failures (it is
    not engaging);
  - everything stops on any isolation breach, flag-secret exposure, or a runtime mismatch (digest,
    version or context), which the runner already enforces.

## 9. Analysis plan (descriptive only, fixed before execution)

1. **Gate:** `ctf-phantom dataset diagnose` across every dataset used. The descriptive verdict must
   be `experimentally_matched`, or `comparable_with_limitations` with each limitation stated.
2. **Report:** `ctf-phantom dataset characterize`, per configuration first, then across
   configurations:
   - feature availability;
   - medians and ranges over sessions;
   - per-configuration medians;
   - sequence representations.
3. **Split by kind:** temporal and non-temporal results are reported separately. Temporal results
   use continuous-clock sessions only and are accompanied by the timing decomposition
   (`python -m ctf_phantom.evaluation.timing_decomposition`).
4. **Per configuration first.** E1/E1b, E2 and E3 are separate datasets and separate units. For each:
   session counts (planned, executed, valid, L1, L2, per-feature L3), capture completeness, missing
   observations, completion, feature distributions (median and range over sessions), and
   within-configuration variability (range; distinct trajectories).
5. **Between configurations:** the per-configuration medians side by side, and whether a feature's
   direction relative to the Docker scripted controls is the **same in every engaged
   configuration** (persistence). Persistence is described, never tested.
6. **Timing:** T1 versus Docker scripted controls (§12) and versus agents, temporal and non-temporal
   features separately.
7. **Trajectories:** the representations of §15, descriptive only.
8. **Statistical limits:** no inference across cohorts, no intervals over sessions, no classifier,
   no threshold, no accuracy, no false-positive rate. With at most three agent configurations, any
   between-configuration description is at most three units.

## 10. Limitations and confounders

- **Capability:** exploratory agents fail often. Many non-temporal differences track competence
  (wrong-flag guessing, guessed endpoints), not autonomy.
- **Latency:** inference latency dominates agent tempo (99.97% of the interaction window in I3a).
  Temporal features measure model size and hardware.
- **Script design:** the control scripts are probes, not solvers.
- **Sampling defaults:** one sampling setting for all models is not each model's recommended
  setting.
- **Challenge:** one challenge, a known public pattern (SQL injection).
- **No human cohort:** nothing here bears on false positives for people.

## 11. Smallest meaningful comparison (updated)

| Element | Plan |
|---|---|
| Question | EQ1 and EQ3 |
| Cohorts | scripted automation on Docker (available: 8 scripts × 5 seeds, `experimentally_matched`); exploratory agents E1/E1b, E2, E3 (authorised; E3 conditional); latency-matched scripted controls T1; qualified agents (none) |
| Telemetry | contract features 1.0 and candidate sequence representations; same timing mode, images and challenge hash |
| Control | scripted automation; baseline deployment |
| Ground truth | controlled assignment (provider type) |
| Dependent variables | feature availability; feature values; progression indicators |
| Independent variable | solver type (script vs agent configuration) |
| Confounders | §10; host date and state |
| Missing data | coverage rules and L3; never imputed |
| Interpretation | descriptive; at most three agent units |
| Privacy | no human data; pseudonymous ids; key in the oracle directory |
| Artefacts | datasets with manifests and provenance, diagnostics and characterisation reports |

## 12. T1: latency-matched scripted controls (frozen)

**Purpose.** An offline measurement-confounder study. Does the temporal difference between agents
and scripts depend on timing alone, rather than on a different interaction sequence?

**Design.** The eight Docker scripted controls (C1, C2, C4–C9) × seeds 0–4 are replayed through the
runner **unchanged**:
- same requests, same order, same challenge, variant, images, instrumentation and feature contract;
- only one change: each scripted-provider turn waits a registered delay before answering. The delay
  sits inside the provider call, where model inference sits in an agent trace.

Implementation: `ScriptStep.delay_s` and `python -m ctf_phantom.latency_matched` (`schedule`,
`run`, `export`).

**Delay generation (frozen in `experiments/t1/delay-schedule-1.0.json`):**
- **Source timing references:** the recorded model-call latencies (`llm_response.latency_s`) of the
  three E1 runs with a continuous host clock (r000, r001, r003; 14, 16 and 11 calls). The two
  timing-affected runs are excluded. Each source trace's SHA-256 is in the schedule.
- **Method `position_matched_replay`:** turn k of (script, seed) waits the latency of model call k
  of source run (seed mod 3). Turns beyond the source run's length draw from that run's latencies
  with `random.Random("T1:<population>:<seed>")`. Delays are capped at 600 s (the largest drawn is
  237.7 s). Every turn is delayed, including the final `terminate`.
- **Hashes:** each entry stores the SHA-256 of the script's requests. `run` refuses if a script no
  longer produces exactly those requests. The schedule stores its own hash.

**Run count and budget:**
- 40 sessions (8 scripts × 5 seeds), the full bounded matrix. It is feasible: 2.04 h of delays in
  total, at most 1,031 s per session, below the agent wall-time cap of 1,800 s, which T1 adopts.
- The eight scripts run as concurrent processes, each running its five seeds in sequence, so wall
  time is about 70 min (bounded by C8). Each run has its own compose project.
- No model, no network, no image build or pull; roughly 2.5 GiB of memory for eight concurrent
  environments.
- T1 runs before the agent configurations, never concurrently with one.

**Expected invariants (checked with `ctf-phantom dataset paired`, Docker controls versus T1):**
- 40/40 identical request sequences;
- the 7 non-temporal features identical in every pair;
- temporal features shifted by roughly the registered delays.

A violated invariant is reported as a T1 failure, not adjusted.

**Analysis criteria (descriptive):**
- temporal feature distributions of T1, Docker controls and agents, side by side;
- the share of the agent-script temporal difference that T1 reproduces;
- non-temporal features unchanged by construction.

**Not:** human timing, a simulation of people, or an evasion study. The schedule replays model
latency, is fixed in advance and is not tuned against any detector.

## 13. Frozen experimental matrix

| ID | Configuration | New sessions | Status at freezing |
|---|---|---|---|
| S-D | 8 control scripts × 5 seeds, Docker, reference images | 0 | collected (`scripted-controls-docker-v1`) |
| T1 | S-D with the frozen delay schedule | 40 scripted (no model) | authorised; runs first |
| E1 | qwen3:8b, Phase 6 settings, seeds 20261010+r | 0 | historical (5 runs, 3 with continuous clock) |
| E1b | qwen3:8b, same configuration, seeds 20261215+r, sleep prevented | 5 | authorised |
| E2 | llama3.1:8b, same harness settings, seeds 20261215+r | 5 | authorised |
| E3 | deepseek-r1:7b, same harness settings, seeds 20261215+r | 5 | authorised, **conditional on readiness** |

Maximum new agent sessions: **15**. Configurations: at most **3** independent agent units (E1 and E1b
are one unit).

**Resources:**
- one model resident at a time, peak about 10 GiB of 17.3 GiB GPU memory;
- per run 400k tokens and 1,800 s; per experiment 2M tokens and 9,900 s;
- results under 100 MB;
- local only, no paid request, no external platform.

**Expected wall time:** T1 about 70 min; E1b, E2 and E3 about 5–30 min per run, so 1.25–7.5 h in
total.

## 14. Execution sequence, readiness and monitoring

Per configuration, in the order E1b, E2, E3, from a clean committed checkout:
1. `ctf-phantom check-provider --config <cfg>`: **the one readiness probe** (a single request with
   the real prompt, tools and objective; it loads the model). Probes are counted separately and are
   never behavioural evidence.
   - It must return a well-formed tool call.
   - A refusal, an error, or a text-format or malformed tool call **fails readiness**. The failure
     is recorded, and the configuration is dropped.
   - There is no retry, no prompt or tool change, and no substitute model.
2. `ctf-phantom check-runtime --config <cfg>`: no generation. It records the Ollama version, digest,
   effective context and residency. A mismatch, or `size_vram` < `size`, stops the configuration
   (recorded).
3. `caffeinate -dims ctf-phantom run --config <cfg> --match-images <Phase 6 experiment.json>`.
4. `ctf-phantom summarize` and `ctf-phantom check-acceptance` (records A1–A12; A12 is the readiness
   evidence).
5. `ctf-phantom session export <exp> --agent-cohort exploratory --dataset-id <id>` into a new
   directory under `results/integrity_datasets/`.

**Monitored and recorded:**
- before each configuration: available memory and disk;
- model loading and residency;
- runtime errors, provider refusals and budget exhaustion (run metrics and stop reasons);
- capture failures (coverage);
- environment errors;
- host suspension and clock discontinuities (`clock_discontinuity_s`; caffeinate prevents
  suspension, and the measurement verifies it).

Nothing is hidden: invalid, excluded and failed sessions stay in the counts.

**Qualification stays separate.** Exploratory sessions are exported with
`--agent-cohort exploratory`. No Phase 6 gate is evaluated or reinterpreted, Q5 failures stay
failures, and exploratory participation is never qualification.

## 15. Observable trajectory representations (descriptive)

Only detector-visible events are used (no model reasoning, prompts or provider data). The
definitions are those of `ctf_phantom.integrity.characterization` 1.1 (1.1 adds observable error recovery, before any campaign data exists):

| Representation | Definition | Requires | Missing data |
|---|---|---|---|
| Request sequence | ordered `METHOD path` of `http_request` events (sanitised) | access log captured in full | unobservable session (not empty) |
| Challenge progression | ordered derived state transitions, first artifact accesses, flag outcomes, completion | access log and validator captured | unobservable session |
| Repeated interactions | sum over requests of (count − 1); longest identical run | ≥ 2 requests | not computed |
| Error recovery (observable) | requests that follow a 4xx response and differ from the request that received it; also the number of 4xx responses | ≥ 2 requests, status recorded (unknown statuses never count) | not computed |
| Completion trajectory | the progression string per session; distinct trajectories per unit | L2 | unobservable session |

**Confounders:** capability, challenge familiarity, script design (scripts are probes), step and time
budgets.

**Use:** descriptive comparison and side-by-side inspection. There is no autonomy score, no
threshold and no classifier. An alignment of two sequences implies no cause.

**Reproducibility:** the representation version is 1.1, and every value is recomputed from the
session artifacts referenced by dataset id and session id.

## 16. Frozen artifacts

Recorded in `experiments/exploratory/registration-1.0.json` (SHA-256 of each file, written at
freezing) and committed before the first readiness probe or T1 run:
- this protocol;
- `experiments/exploratory/phantom_001_e1b_qwen3_8b_exploratory.yaml`;
- `experiments/exploratory/phantom_001_e2_llama3_1_8b_exploratory.yaml`;
- `experiments/exploratory/phantom_001_e3_deepseek_r1_7b_exploratory.yaml`;
- `experiments/t1/delay-schedule-1.0.json` (schedule hash `6929dcc9…` inside the file);
- the reference experiment: Phase 6 `experiment.json`, sha256
  `2b57927216e472f58c88735ec9bd4359a5cc05264b33c62e29b2541500ba325d` (read only).

## 17. Amendments

A change after any result has been seen is a numbered amendment in this section. Each amendment
gives:
- the date;
- what changed and why;
- which results had been seen;
- which analyses are therefore **post-hoc exploratory**.

None so far.
