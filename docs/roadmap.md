# Roadmap

2026-12-10. The project's primary objective is in [research-proposal-v2.md](research-proposal-v2.md):
detect and mitigate autonomous AI agents in CTF environments without compromising legitimate
human learning.

This roadmap organises that objective into **integrity stages I1–I6**. The established
**Phases 6–9** of the [research program](research/research-program.md) keep their numbers, scope
and gates, because protocols, results and tests refer to them. The stages are the objective-level
view; the phases are the execution units.

## 1. Current state

| Item | State |
|---|---|
| **Phase 6** (baseline capability) | **Incomplete.** Qwen3-8B achieved 2/5 valid legitimate solves (Q5 fails). Qwen3-Coder 30B passed readiness checks but was not qualified because of host hardware limits |
| **Phase 7a** (defender view, offline) | Offline observability and control-signal evaluation technically established ([results](research/phase-7a-heldout-control-results.md)). Agent attribution unsupported |
| **Phase 7b** (susceptibility pilot, defender-scored) | **Blocked** until Phase 6 qualifies an agent |
| **Phase 8A** (mitigation design) | Design complete |
| **Phases 8B, 8C** | **Not authorised.** No declarative gates, no new counter-agent payloads |
| **Stage I1** (research foundation) | **Implemented** and committed (`d80ade7`): schemas, validators, detector interface, evaluation definitions, fixtures, documentation |
| **Stage I2** (controlled observation) | **Committed (`7f2e421`)** with instrumentation parity (collector 2.0): one capture normalisation for every path, timing spec 1.0, explicit coverage, detector view 2.0 allow-list, feature contract 1.0, equivalence tests, `dataset diagnose`. Scripted controls collected through the runner; the 280 historical Phase 7a sessions kept as access-log-only evidence. Exploratory agent cohort approved. **No qualified agent or human cohort** ([I2 specification](research/integrity-i2-controlled-observation.md), [parity](research/integrity-i2-instrumentation-parity.md)) |
| **Stage I3a** (behavioural characterisation) | **Descriptive analysis, committed (`c066947`)**: backend-matched Docker scripted controls (images verified by content ID); diagnostics 2.0 with separate comparability dimensions; timing decomposition; host-sleep detection; feature review. One exploratory configuration = one unit; no detector, no threshold ([I3a](research/integrity-i3a-behavioural-characterization.md), [exploratory protocol](research/exploratory-agent-observation-protocol.md)) |
| **Stage I3b** (exploratory campaign) | **Executed under protocol 1.0 (frozen in `3384fd7`), no amendment**: E1b (qwen3:8b) 5/5 valid sessions; E2 (llama3.1:8b) and E3 (deepseek-r1:7b) failed the readiness probe (`no_tool_call`), recorded and not run; T1 latency-matched scripted controls 40/40, request sequences identical to the Docker controls. One engaged agent configuration, so differences across configurations cannot be assessed. Descriptive only ([I3b results](research/integrity-i3b-exploratory-campaign.md)) |
| Phantom Integrity Studio | **Implemented, software-tested, integrated into `main` (2026-12-18)**: the research prototype plus read-only integrity views (overview, datasets, sessions, observation diagnostics) and the Behavioural Comparison Lab. Design in [integrity-studio.md](integrity-studio.md), changeset in [studio-integrity-changeset.md](studio-integrity-changeset.md) |

## 2. Stages and their mapping to phases

| Stage | Scope | Maps to | Gate to start | Status |
|---|---|---|---|---|
| **I1 Research foundation** | positioning; v2 proposal; taxonomy; telemetry, session, dataset, detection, policy and mitigation schemas; ground-truth separation; evaluation definitions; fixtures; CLI validators; tests | extends Phase 7a offline work | none | **implemented** |
| **I2 Controlled behavioural observation** | observation-only Phantom-001 session collection as an extension outside the challenge (no re-pinning); dataset generation; scripted-control, agent and consented human cohorts | Phase 6 completion; Phase 7a live items; participant study | instruments: none. Agent cohort: qualified agent ([status](research/agent-qualification-status.md)). Human cohort: ethics approval | **instruments implemented; scripted controls converted; agent and human cohorts blocked** |
| **I3 Detection research** | interpretable baselines; feature validation; ground-truth evaluation; abstention; per-profile FPR; generalisation | Phase 7b (defender-side scoring), protocol v1.0 O3, [detection protocol](research/ctf-agent-detection-protocol.md) | I2 data; registered protocol | blocked |
| **I4 Mitigation research** | controlled interventions; policy-aware design; human impact; accessibility; operational cost | Phases 8B and 8C | I3 results; authorisation of 8B and 8C | not authorised |
| **I5 Phantom Integrity Studio** | read-only research API, overview, Session Explorer, dataset, detection and mitigation views | Studio prototype, extended | per module: only when real artifacts exist | integrity views and comparison lab implemented; detection and mitigation views await real artifacts |
| **I6 Generalisation and communication** | more challenge categories; cross-challenge and cross-model evaluation; evidence packages; reports | Phase 9 | validated I3 and I4 on one challenge | gated |

## 3. Stage I1 acceptance (this revision)

| Criterion | Where |
|---|---|
| Updated primary objective stated | README, [research-proposal-v2.md](research-proposal-v2.md) |
| Historical research preserved | [historical-research-index.md](research/historical-research-index.md); v1 proposal kept with a banner only |
| Solver taxonomy, versioned | [solver-taxonomy.md](solver-taxonomy.md), `TAXONOMY_VERSION` |
| Detection and mitigation questions | v2 proposal §5 |
| Platform-observable vs research-only telemetry | [telemetry-specification.md](telemetry-specification.md) §1; separation tests |
| Observation and session schemas | `integrity.observation`, `integrity.sessions` |
| Ground truth separated from detector inputs | `DetectorView`, `run_detector`, `tests/unit/test_integrity_separation.py` |
| Dataset manifests validated | `ctf-phantom dataset validate` |
| Uncertainty and abstention | `DetectionResult` rules |
| Evaluation definitions | [detection-framework.md](detection-framework.md) §5 |
| Human impact in mitigation evaluation | `StudyPlan` rules; [mitigation-framework.md](mitigation-framework.md) |
| Synthetic fixtures labelled | `datasets/`; fixture tests |
| No detection-effectiveness claims | no detector validated; shipped detectors abstain |
| AgentDojo complementary | no shared metrics; separation test |
| No unsafe or external capabilities | boundary tests; [threat-model.md](threat-model.md) §10 |
| Privacy and retention documented | telemetry spec §4–6; dataset spec |
| Studio design direction | [integrity-studio.md](integrity-studio.md) |

## 4. Next controlled experiment (recommended)

**Phase 6 completion: qualify an agent** on suitable hardware, under the drafted host-change
amendment, with gates and thresholds unchanged. Every detection study needs an agent cohort that
engages with the challenge. Until then, I2 and I3 cannot produce agent data.

In parallel, without inference:
1. Obtain independent review of Phase 7a Amendments 1 and 2.
2. ~~Repackage the Phase 7a v2 scripted-control streams as a `historical` dataset.~~ Done in
   stage I2 ([dataset](research/phase7a-scripted-control-dataset.md)). It is controlled
   automation evidence and stays scoped to protocol v1.0's claims.
3. Begin ethics preparation for the [participant study](research/participant-study-protocol.md).

## 5. Deferred

- In-app session telemetry in Phantom-001, for example per-session cookies in the access log.
  This needs a new challenge version and waits for the frozen baseline. Stage I2 collects
  without it.
- Any trained or thresholded detector.
- Any implemented mitigation.
- Human participant recruitment.
- Studio modules beyond the existing prototype.
