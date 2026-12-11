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
| **Stage I1** (research foundation) | **Implemented** in this revision: schemas, validators, detector interface, evaluation definitions, fixtures, documentation |
| Phantom Integrity Studio | read-only prototype exists unmerged (`feat/research-studio`); integrity design in [integrity-studio.md](integrity-studio.md) |

## 2. Stages and their mapping to phases

| Stage | Scope | Maps to | Gate to start | Status |
|---|---|---|---|---|
| **I1 Research foundation** | positioning; v2 proposal; taxonomy; telemetry, session, dataset, detection, policy and mitigation schemas; ground-truth separation; evaluation definitions; fixtures; CLI validators; tests | extends Phase 7a offline work | none | **implemented** |
| **I2 Controlled behavioural observation** | Phantom-001 session telemetry (new challenge version, re-pinning); observation-only experiments; dataset generation; agent and conventional-automation cohorts; consented human baseline | Phase 6 completion; Phase 7a live items; participant study | qualified agent; ethics approval for human cohorts | blocked |
| **I3 Detection research** | interpretable baselines; feature validation; ground-truth evaluation; abstention; per-profile FPR; generalisation | Phase 7b (defender-side scoring), protocol v1.0 O3, [detection protocol](research/ctf-agent-detection-protocol.md) | I2 data; registered protocol | blocked |
| **I4 Mitigation research** | controlled interventions; policy-aware design; human impact; accessibility; operational cost | Phases 8B and 8C | I3 results; authorisation of 8B and 8C | not authorised |
| **I5 Phantom Integrity Studio** | read-only research API, overview, Session Explorer, dataset, detection and mitigation views | Studio prototype, extended | per module: only when real artifacts exist | prototype (unmerged) |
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
| No unsafe or external capabilities | boundary tests; [threat-model.md](threat-model.md) §9 |
| Privacy and retention documented | telemetry spec §4–6; dataset spec |
| Studio design direction | [integrity-studio.md](integrity-studio.md) |

## 4. Next controlled experiment (recommended)

**Phase 6 completion: qualify an agent** on suitable hardware, under the drafted host-change
amendment, with gates and thresholds unchanged. Every detection study needs an agent cohort that
engages with the challenge. Until then, I2 and I3 cannot produce agent data.

In parallel, without inference:
1. Obtain independent review of Phase 7a Amendments 1 and 2.
2. Repackage the Phase 7a v2 scripted-control streams as a `historical` dataset under this
   specification. This is the first non-synthetic negative-control dataset; it stays scoped to
   protocol v1.0's claims.
3. Begin ethics preparation for the [participant study](research/participant-study-protocol.md).

## 5. Deferred

- Live session telemetry in Phantom-001 (needs a new challenge version; waits for the frozen
  baseline).
- Any trained or thresholded detector.
- Any implemented mitigation.
- Human participant recruitment.
- Studio modules beyond the existing prototype.
