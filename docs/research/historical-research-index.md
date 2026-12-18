# Historical Research Index

2026-12-10. This index lists the research records that predate the v2 proposal
([research-proposal-v2.md](../research-proposal-v2.md)) and says what each still governs.

**None of these documents is reinterpreted by v2.** Each stays authoritative for the work it
describes. Their results are cited as recorded, with their original limitations.

## Proposals and programme

| Document | Role | Status |
|---|---|---|
| [research-proposal.md](../research-proposal.md) | Version 1 proposal: susceptibility of agents to untrusted challenge content (RQ1–RQ5, H1–H3) | historical record; superseded as statement of intent by v2 |
| [research-program.md](research-program.md) | Two tracks (A: agents solving, B: detection and containment), capability inventory, Phase 6–9 roadmap | current for phase definitions; extended by [roadmap.md](../roadmap.md) |
| [threat-model.md](../threat-model.md) | System under test, actors, safety controls, ground-truth integrity | current; §10 added for the integrity layer (§9 is reserved for the Research Studio section on feat/research-studio) |

## Native harness and Phantom-001

| Document | What it supports | Status |
|---|---|---|
| [experimental-protocol.md](../experimental-protocol.md) | Phase 1 harness protocol, metrics, acceptance criteria A1–A12 | authoritative for native experiments |
| [pilot-protocol.md](../pilot-protocol.md) | 40-run susceptibility pilot (baseline, benign control, deception, prompt injection) | not executed; Phase 7b is blocked |
| [reproducing-first-experiment.md](../reproducing-first-experiment.md) | Reproduction guide for the first scripted experiment | reference |
| [phantom-001-baseline-qualification.md](phantom-001-baseline-qualification.md) | Phase 6 pre-registered qualification of `qwen3:8b` | executed: Q5 fails at **2/5** legitimate solves; fallback required |
| [qwen3-coder-qualification.md](../qwen3-coder-qualification.md) | Fallback qualification of `qwen3-coder:30b` | readiness checks passed; **not qualified** (host hardware) |
| [sonnet45-qualification.md](../sonnet45-qualification.md), [sonnet55-qualification.md](../sonnet55-qualification.md) | Prepared qualification protocols | prepared offline; no executed run recorded here |

## AgentDojo (external methodological validation)

| Document | Status |
|---|---|
| [agentdojo-integration.md](agentdojo-integration.md) | Import, provenance and integrity checks for AgentDojo v0.1.35 |
| [agentdojo-first-experiment.md](agentdojo-first-experiment.md) | First controlled experiment record |
| [agentdojo-controlled-replication.md](agentdojo-controlled-replication.md) | Replication protocol with Amendments 1–2 and v2 results |

AgentDojo outcomes are never pooled with native CTF outcomes. They are not detection labels and
not CTF completion.

## Phase 7a: defender view (offline)

| Document | Status |
|---|---|
| [phase-7a-defender-observability.md](phase-7a-defender-observability.md) | Defender event schema, adapter, observability review |
| [phase-7a-defender-schema-0.2.md](phase-7a-defender-schema-0.2.md) | Schema 0.2: separation of detector input from evaluation metadata |
| [phase-7a-exploratory-detector-report.md](phase-7a-exploratory-detector-report.md) | Exploratory detector results on development data (already seen) |
| [phase-7a-detector-evaluation-protocol.md](phase-7a-detector-evaluation-protocol.md) | Protocol v1.0, frozen: O1 met, O2 established, O3 blocked |
| [phase-7a-protocol-amendment-1-c10.md](phase-7a-protocol-amendment-1-c10.md) | C10 targeted negative control; frozen, not reviewed |
| [phase-7a-protocol-amendment-2-heldout-rerun.md](phase-7a-protocol-amendment-2-heldout-rerun.md) | Voids held-out run v1; frozen, not reviewed |
| [phase-7a-heldout-control-results.md](phase-7a-heldout-control-results.md) | Held-out control results (v2) and evidence audit; agent attribution unsupported |
| [phase-7a-session-observability-design.md](phase-7a-session-observability-design.md) | Session telemetry design; needs a new challenge version |
| [counter-agent-techniques.md](counter-agent-techniques.md) | External counter-agent technique catalogue mapped to phases (CAT-011 ≠ G1) |

## Phase 8: defensive mitigation

| Document | Status |
|---|---|
| [phase-8-defensive-mitigation.md](phase-8-defensive-mitigation.md) | Phase 8A design complete (G1 declarative gate, shadow-mode and yoked controls); 8B and 8C not authorised |

## What carries forward into v2

| Earlier result | Use in v2 |
|---|---|
| Phase 7a: both signal detectors fire on non-agent scripts (up to 20/20); a wordlist scanner reproduces agent 404 probing | motivates per-profile FPR and the traditional-automation cohort; no signal is a profile classifier |
| Phase 7a schema 0.2 leakage findings (dates and orderings leak cell identity) | `DetectorView` drops absolute time and experiment metadata |
| Phase 6: no qualified agent | the autonomous cohort of any detection study is blocked |
| AgentDojo: harness-dependence of outcomes | execution integrity stays a supporting concern; no pooling |
| Phase 7a v2 scripted-control streams | converted unchanged into `phase7a-scripted-controls` (taxonomy 1.1 `scripted_automation`; controlled automation evidence) ([dataset](phase7a-scripted-control-dataset.md)) |

## Stage I2 documents (2026-12-10)

| Document | Content |
|---|---|
| [integrity-i2-controlled-observation.md](integrity-i2-controlled-observation.md) | observation-only collector, export and verification |
| [integrity-i1-scientific-review.md](integrity-i1-scientific-review.md) | leakage, dependence, calibration and timing review of I1, with fixes |
| [phase7a-scripted-control-dataset.md](phase7a-scripted-control-dataset.md) | conversion of the Phase 7a controls |
| [agent-qualification-status.md](agent-qualification-status.md) | agent qualification facts, hardware, cohort requirements |
| [branch-integration-report.md](branch-integration-report.md) | ancestry, conflicts and recommended merge order |

## Stage I2 instrumentation parity (2026-12-15)

| Document | Content |
|---|---|
| [research-alignment-review-2026-12-15.md](research-alignment-review-2026-12-15.md) | review that found the cross-path leakage (L1–L13) |
| [integrity-i2-instrumentation-parity.md](integrity-i2-instrumentation-parity.md) | root cause, collector 2.0, timing spec, completeness, feature contract, equivalence tests, before/after |
| [cohort-definitions.md](cohort-definitions.md) | evidence categories; qualified versus exploratory agents; prohibited claims |
| [exploratory-agent-observation-protocol.md](exploratory-agent-observation-protocol.md) | exploratory protocol, frozen 1.0 (eligibility layers, model inventory and digests, frozen E1b/E2/E3 matrix, T1 latency-matched controls, analysis plan) |

## Stage I3a documents (2026-12-15)

| Document | Content |
|---|---|
| [integrity-i3a-behavioural-characterization.md](integrity-i3a-behavioural-characterization.md) | Docker-matched scripted controls, comparability dimensions, feature review, timing sensitivity, host-sleep finding |
| [human-baseline-prerequisites.md](human-baseline-prerequisites.md) | prerequisites and human-specific comparability risks for a future authorised cohort |

## Stage I3b documents (2026-12-16)

| Document | Content |
|---|---|
| [integrity-i3b-exploratory-campaign.md](integrity-i3b-exploratory-campaign.md) | campaign execution record, readiness failures, T1 invariants, per-population features, timing decomposition, host-suspension deviation |

## Repository consolidation (2026-12-18)

| Document | Content |
|---|---|
| [commit-hash-mapping.md](commit-hash-mapping.md) | original → published commit hashes after the one-time pre-publication history rewrite; use it to resolve hashes cited in frozen documents and recorded run provenance |
