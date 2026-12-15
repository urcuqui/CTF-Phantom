# Exploratory agent observation protocol (draft 0.2)

Status: **draft for owner review, exploratory, not registered, not executed.**
- 0.1 was written on 2026-12-15, after the project owner approved a separate exploratory cohort
  ([cohort definitions](cohort-definitions.md) §2).
- 0.2 (also 2026-12-15) adds the eligibility layers, the model inventory, a concrete matrix and
  resource estimates, informed by Stage I3a
  ([behavioural characterisation](integrity-i3a-behavioural-characterization.md)).

**This protocol is exploratory observation, not confirmatory detection research.**
- No hypothesis is tested, no classifier is trained, and no threshold is fitted.
- No detection or mitigation effectiveness is claimed.
- Any confirmatory study needs its own registered protocol, written after this one has been run
  and *before* its data are seen.

It does not change any Phase 6 gate, and it runs nothing by itself. Every model run needs the
owner's explicit approval (§14).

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
- **fully resident in accelerator memory at the registered context** (`size_vram` = `size`).
  Partial offload changes latency and is a different condition;
- no paid providers in this protocol.

**Agent framework:** the CTF-Phantom harness only. That means:
- the standard prompt profile;
- pinned system-prompt and tool-spec hashes (as in Phase 6);
- the `http_request`, `submit_flag` and `terminate` tools.

External agent frameworks are out of scope. They would change the tool layer, which is a separate
condition.

**Configuration** is the independent unit: model and digest, provider settings, prompt profile and
tool set. Varying any of them makes a new configuration.

## 5. Model inventory and selection (inspected 2026-12-15, read-only)

**Host:**
- Apple M4 Pro (16 GPU cores), 24 GiB unified memory;
- Ollama reports about 17.3 GiB of GPU memory available when idle;
- Ollama 0.40.19;
- 25 GiB free disk.

No model was downloaded and no generation was run for this inventory.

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
- Docker backend on the reference images, verified by content ID (challenge `6ef48c13…`, gateway
  `32e49a68…`);
- egress blocked, loopback gateway.

**Capture requirements:**
- collector 2.0, timing spec 1.0, `relative` timing;
- runner traces retained;
- **host sleep prevented** for the whole experiment (for example run under `caffeinate -dims`);
- clock continuity recorded per session (`clock_discontinuity_s`).

**Per-run budgets**, the Phase 6 values unchanged:
- 30 steps, 3 flag submissions, 400,000 tokens, 1,800 s wall time;
- per experiment: 4,000,000 tokens and 19,800 s;
- 2 attempts per run, stop after 3 consecutive failures.

**Sampling:** temperature 0.6, top-p 0.95 (as in E1) for every configuration, context 32,768. This
holds harness settings constant across models. Model-card defaults differ, which is recorded as a
limitation.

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
- **E1 (qwen3:8b) needs no new runs:** its 5 historical runs are used as recorded, with the two
  timing-affected runs handled per §3.
- **Stopping rules:**
  - a configuration stops after its planned runs;
  - it stops early after 3 consecutive L1 failures (it is not engaging);
  - everything stops on any isolation breach or flag-secret exposure.

## 9. Analysis (descriptive only)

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
4. **Statistical limits:** no inference across cohorts and no intervals over sessions. With three
   agent configurations, any between-configuration description is still three units.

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
| Cohorts | scripted automation on Docker (available: 8 scripts × 5 seeds, `experimentally_matched`); exploratory agents E1–E3 (E1 available; E2–E3 need approval); qualified agents (none) |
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

## 12. Scripted timing control (no model needed)

**T1** from I3a §4: replay the control scripts with inter-request delays drawn from the recorded
agent *inference* latencies. It shows how much of the temporal separation is latency alone. It is
scripted and deterministic, so it is within existing authorisation. It needs a delay step in the
scripted provider, which has not been implemented.

## 13. Proposed experimental matrix (for owner review)

| ID | Configuration | New runs | Status | Expected wall time (estimate) |
|---|---|---|---|---|
| S-D | 8 control scripts × 5 seeds, Docker, reference images | 0 | **collected** (`scripted-controls-docker-v1`) | done (~4 min) |
| E1 | qwen3:8b, temp 0.6, top-p 0.95, ctx 32k (Phase 6 settings) | 0 | **available** (5 historical runs, 3 with continuous clock) | — |
| E2 | llama3.1:8b, same harness settings | 5 | proposed; needs approval | 5 × 3–30 min ≈ 0.25–2.5 h |
| E3 | deepseek-r1:7b, same harness settings | 5 (after readiness passes) | proposed; needs approval | 5 × 5–30 min ≈ 0.5–2.5 h (thinking tokens) |
| T1 | scripts with latency-matched delays | 0 model runs | proposed; needs implementation | < 1 h |
| (E1b) | qwen3:8b re-run under sleep prevention | 5 | optional; only if E1's timing affects conclusions | ≈ 0.5–2.5 h |

**Resource requirements:**
- **GPU:** one model resident at a time; peak about 10 GiB of 17.3 GiB.
- **Tokens:** Phase 6 qwen3:8b used about 5k–27k output tokens per run. The budget caps each run at
  400k and each experiment at 4M.
- **Disk:** no downloads; results under 50 MB.
- **Cost:** local only, no paid API calls.
- **Total:** at most 10 new model runs (15 with E1b).
- **Wall time:** roughly 1–5 h for E2 and E3, or 1.5–7.5 h with E1b, bounded by the 1,800 s per-run
  cap.

## 14. Before registration

The owner must:
1. approve or amend the configurations E2 and E3 (and E1b), and the run counts;
2. approve local model execution. No paid providers are involved;
3. confirm the Docker backend on the reference images, and sleep prevention;
4. commit this protocol as version 1.0 before the first run.

After that, readiness checks (A12) for E2 and E3 run first. A configuration failing readiness is
reported and dropped, never tuned until it passes.
