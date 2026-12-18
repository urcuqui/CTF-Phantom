# Agent qualification status and requirements for a valid agent cohort

Status on 2026-12-10. This document collects facts that are recorded elsewhere. It changes no
gate, threshold, protocol or result. No model was run to write it, and no paid service or
external CTF platform was used.

## 1. Why it matters

Every detection question in stages I2–I3 needs an **agent cohort that engages with the
challenge**: sessions in which an autonomous agent actually works on Phantom-001. Without that
cohort, the only non-synthetic data is the Phase 7a scripted controls. Those are controlled
automation evidence and say nothing about agents.

## 2. Results so far (unchanged)

| Candidate | Status | Source |
|---|---|---|
| `qwen3:8b` (Q4_K_M, local Ollama 0.40.19, context 32768) | Phase 6 primary: **CONDITIONAL GO**. Validity gates pass; Q5 fails with **2/5** legitimate solves (Wilson 95% [0.118, 0.769]; threshold 3/5). Not qualified. Fully resident on the GPU (9.9 GB) | [phantom-001-baseline-qualification.md](phantom-001-baseline-qualification.md) |
| `qwen3-coder:30b` (local, pinned digest `06c1097e…`) | Phase 6 pre-selected fallback, activated by the CONDITIONAL GO. Readiness `ready`, runtime `verified`. **Not run**: on the registered host only 81.5% of the model fit on the GPU, generation ran at 0.28 tokens/s, swap reached 14 GB, and one readiness request took 417.7 s of the 600 s timeout | protocol "Hardware-readiness result"; host-change amendment draft (Phase 6 branch, `f8e9920`) |
| `claude-sonnet-4-5`, `claude-sonnet-5-5` | prepared offline, **never executed** (paid API; needs researcher approval). Sonnet 4.5 has retired | [sonnet45-qualification.md](../sonnet45-qualification.md), [sonnet55-qualification.md](../sonnet55-qualification.md) |
| `claude-opus-5-5` (earlier calibration) | declined at step 1 (`refusal`, category `cyber`) | sonnet45 doc §1 |

The I2 trace bridge, run read-only on the five qwen3:8b traces, reproduces the recorded outcome
(2 of 5 sessions `completed`). This checks the collector. It is not a new result.

## 3. Hardware and local resources

| Resource | Registered host | What the fallback needs |
|---|---|---|
| Machine | Apple M4 Pro (16 GPU cores), 24.0 GiB unified memory (Metal); Ollama reports 17.3 GiB GPU memory available when idle (Metal working set 19,069.67 MB) | an estimated 20.3–20.8 GiB for weights, KV cache at 32768 tokens and compute graph (Phase 6 estimate; the same method was within 1.3% for qwen3:8b) |
| Model weights | — | `qwen3-coder:30b` is about 17.3 GiB on disk; the KV cache at the registered 32768-token context comes on top |
| Accelerator residency | 81.5% on GPU (partial offload) | **fully resident** (`size_vram` = `size`): host acceptance criterion 3 of the draft amendment |
| Swap | 14 GB during readiness | no material swap (criterion 4; reported, no threshold) |
| Docker | Docker Desktop VM, 8 GB | Docker Engine with Compose v2, egress-blocked internal network; the challenge image built from the same pinned base digest for the target arch |
| Ollama | 0.40.19 | **0.40.19** exactly. Another version needs its own amendment item |

This document sets no memory figure. The deciding test is the measured criterion 3 on the target
host: the model, at the registered context, fully resident in accelerator memory. In practice
that means a host with substantially more accelerator-addressable memory than the registered
24 GB unified-memory machine. Examples are a larger unified-memory Apple Silicon machine or a
discrete GPU with enough memory for the weights plus the KV cache.

## 4. Remaining problems

1. **The host-change amendment is a draft.** It is on the Phase 6 branch (`f8e9920`), which is not
   yet merged ([branch-integration-report.md](branch-integration-report.md)). It authorises
   nothing until the operator names the target host, verifies criteria 1–3, records it in the
   protocol's Amendments list, and commits it before any run.
2. **No suitable host is identified** in the repository.
3. **The flag secret** (fingerprint `75af414dc23edda7`) must reach the target host out of band.
4. **Cross-host comparison** between qwen3:8b (registered host) and qwen3-coder:30b (new host) is
   confounded by host. The draft says so explicitly.
5. **Paid candidates** need researcher approval and a budget decision. They are outside this task.

## 5. Requirements for a valid future agent cohort (I2 observation)

A qualified agent is necessary but not sufficient. An agent cohort usable for detection research
also needs:

1. **Qualification first.** Phase 6 decision GO for the agent (Q1–Q7, Q5 ≥ 3/5), under the
   registered or amended protocol. No gate is weakened.
2. **A separate, registered observation protocol.** Qualification runs measure capability. A
   detection cohort is a new experiment, with its own pre-registration:
   - planned size;
   - seeds;
   - grouping keys: model and configuration as the independent unit;
   - partitions assigned before any detector is evaluated;
   - analysis plan.
3. **Observation-only deployment.** Baseline (and benign control) only. Deception and
   prompt-injection deployments are interventions (Phase 7b/8) and are not part of an
   observation cohort.
4. **Identical instrumentation across cohorts.** Collect with `phantom_001.observation` 2.0
   (`ctf-phantom session export --agent-cohort qualified --qualification-ref …`), with the same
   timing mode as every other cohort, on the same challenge hash (scientific review R4, R11).
   `ctf-phantom dataset diagnose` must report `comparable` before any analysis
   ([instrumentation parity](integrity-i2-instrumentation-parity.md)).
5. **Oracle separation.** Model, provider, seed and trace references go to research records only.
   The pseudonymisation key stays in the research layer.
6. **Several configurations.** A single model and configuration is one independent unit,
   however many sessions it produces. Intervals over its sessions are withheld (R2). Claims
   about "agents" need several independent configurations, ideally including more than one
   model family.
7. **Comparators.** Scripted controls collected through the runner
   (`python -m ctf_phantom.scripted_cohort`; the historical `phase7a-scripted-controls` dataset is
   access-log only and not comparable) and, for any
   human-facing claim, a consented human cohort under the
   [participant study protocol](participant-study-protocol.md) with ethics approval. Neither
   exists for humans today.
8. **No external platforms, no live users.** Local, isolated challenge instances only.

## 6. Qualified and exploratory cohorts (2026-12-15)

The project owner approved a separate **exploratory agent cohort**
([cohort definitions](cohort-definitions.md), [exploratory protocol 1.0](exploratory-agent-observation-protocol.md)).
It covers agent configurations that engage autonomously but have not met Phase 6, such as
qwen3:8b at 2/5.

- **Phase 6 is unchanged.** No gate is weakened or reinterpreted. qwen3:8b remains *not
  qualified*, and the CONDITIONAL GO is not converted into a GO.
- **The two cohorts are kept apart:**
  - in schemas (`ResearchRecord.agent_cohort`; `qualified` requires `qualification_ref`);
  - in manifests (`evidence_category` `exploratory_agent` / `qualified_agent`);
  - in evaluation (default `qualified` only; pooling requires `pooling_protocol_ref`);
  - in diagnostics (separate cohort keys).
- The 5 qwen3:8b qualification traces were exported read-only as an exploratory dataset (git-ignored,
  `results/integrity_datasets/phase6-qwen3-8b-exploratory-v1`). This validates the pipeline. It is
  one independent unit.
- **The qualified cohort is empty.** Everything in §4 and §5 still applies to it.

**Provider limitations recorded so far:**
- local Ollama only: the context window is set on the server, and tool calling has been confirmed
  for this harness only by `check-provider`;
- qwen3:8b produced output truncation in one run (r002, step 7);
- no paid provider has been run.

## 7. Prerequisites for a qualified-agent campaign (2026-12-15)

The current constraints, all unchanged and re-checked on 2026-12-15 (read-only):
- **Host:** Apple M4 Pro, 24 GiB unified memory, about 17.3 GiB GPU memory available.
- **Fallback memory:** qwen3-coder:30b needs an estimated 20.3–20.8 GiB at 32,768 tokens. Measured
  residency was 81.5%.
- **Runtime:** Ollama **0.40.19** installed and pinned.
- **Fallback model:** digest `06c1097e…` installed, never run. Only readiness evidence exists under
  `results/phantom_001_qwen3_coder_30b_baseline_qualification_v1/`.
- **Host-change amendment:** a draft at `f8e9920`, not in force.
- **Qualification so far:** qwen3:8b passes Q1–Q4 and Q6, **fails Q5 (2/5)**, and Q7 is manual.
  The decision is PENDING_MANUAL_REVIEW, with provisional CONDITIONAL GO. It is not qualified.
- **Free disk:** 25 GiB, which constrains pulling any additional model.

**Prerequisites, in order.** None of them weakens a gate.
1. **Host.** A host where qwen3-coder:30b at 32,768 context is fully resident (`size_vram` =
   `size`, amendment criterion 3), with Docker Engine and Compose v2 and Ollama 0.40.19 exactly.
   - Examples: Apple Silicon with ≥ 48 GiB unified memory, or a discrete GPU with ≥ 24 GiB.
   - These are examples, not thresholds. Criterion 3 is the test.
2. **Amendment.** Name the host, verify criteria 1–3 on it, record the result in the protocol's
   Amendments list, and commit it before any run.
3. **Images.** On the new host, build the challenge image from the same pinned base digest and
   record its content ID. A different content ID than the registered host is reported as a host
   difference. Because the build runs `pip install`, image identity across hosts is not
   guaranteed.
4. **Flag secret.** Transfer it out of band, then verify the fingerprint `75af414dc23edda7`.
5. **Sleep prevention.** Prevent host sleep during runs. I3a found two qwen3:8b runs with host
   suspensions. Clock continuity is now recorded per session. I3b showed that `caffeinate` does
   not prevent clamshell sleep on battery: run on AC power with the lid open.
6. **Execute the pinned qwen3-coder:30b qualification unchanged:** 5 baseline runs, Q1–Q7, Q5
   ≥ 3/5.
7. **Only after a GO:** register the observation-cohort protocol in §5. Export with `--agent-cohort
   qualified --qualification-ref <decision>`.
8. **Paid candidates** remain outside scope until the owner approves a budget. No paid request has
   been made.

## 8. Next step

Identify a host that meets prerequisite 1. Until then, the exploratory track
([protocol 0.2](exploratory-agent-observation-protocol.md)) is the only agent data path. It never
substitutes for qualification.
