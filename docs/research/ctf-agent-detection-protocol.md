# CTF Agent Detection Protocol (draft)

Version 0.1, 2026-12-10.

**Status: DRAFT, not registered, not reviewed.** It fixes the structure that a confirmatory
detection study must follow. It authorises no run. A study is registered only when:
- this document is frozen at a commit with a reviewed version;
- the open items in §10 are filled with justified values;
- the prerequisites in §2 are met.

**Relation to existing protocols:**
- [Phase 7a protocol v1.0](phase-7a-detector-evaluation-protocol.md) stays authoritative for the
  Phase 7a signal evaluation. Its outcome O3 (attribution) is the first instance of RQ-D1.
- This draft generalises O3 to the [solver taxonomy](../solver-taxonomy.md) and to human cohorts.

## 1. Questions addressed

RQ-D1, RQ-D2 and RQ-D4 of the [v2 proposal](../research-proposal-v2.md). RQ-D3 (generalisation)
needs more than one challenge and is deferred to stage I6.

## 2. Prerequisites (all currently unmet)

1. A Phase 6-qualified agent, for the autonomous cohort. Today Qwen3-8B achieved 2/5, and the
   fallback is not qualified for hardware reasons.
2. Session-level telemetry on the challenge (new Phantom-001 version and re-pinning;
   [session-observability design](phase-7a-session-observability-design.md)).
3. For human cohorts: an approved [participant study protocol](participant-study-protocol.md).
4. At least one candidate detector frozen with a `DetectorSpec`, a configuration hash and
   features defined before any data are seen.

## 3. Hypotheses (directional, to be finalised before registration)

| Id | Hypothesis | Primary measure |
|---|---|---|
| DH1 | A frozen detector's false-positive rate for "autonomous agent" on **each** human-controlled profile is below a pre-registered bound | per-profile FPR, Wilson and cluster-robust intervals |
| DH2 | Its recall on autonomous-agent sessions exceeds the `abstain-reference` baseline (0) at the registered coverage | recall at coverage |
| DH3 | Its FPR on `human_traditional_automation` is not lower than on `human_only` (null expected: automation is the harder negative) | difference in FPR |
| DH4 | Abstention is concentrated in sessions with partial or missing telemetry, not in any human profile | abstention rate by profile and by completeness |

The bounds in DH1 and DH2 are **open items** (§10). They will not be chosen after data are seen.

## 4. Variables

| Kind | Variables |
|---|---|
| Independent (assigned) | solver profile (cohort); agent configuration (model, framework, prompt); challenge condition |
| Dependent | detector decision; predicted profile; abstention; detection latency; score (if any) |
| Recorded covariates | participant self-rated skill and prior exposure to the challenge type (human cohorts); tools declared |
| Confounders to control or measure | skill and familiarity; tool use; think time and network latency; accessibility technology; collaboration; challenge memorisation; time of day |

## 5. Populations and units

| Cohort | Profile | Unit of independence |
|---|---|---|
| A | `autonomous_agent` | agent configuration × seed; configurations are grouping units |
| H0 | `human_only` | participant |
| HT | `human_traditional_automation` | participant |
| HA | `ai_assisted_human` | participant |
| HS | `human_supervised_agent` | participant, if the protocol permits it |
| C | scripted non-agent controls (Phase 7a C1–C10) | script × seed; reported separately, never pooled with humans |

The analysis population is sessions with verified ground truth and a non-`invalid` completion
status. Partitions are grouped by participant or configuration
([dataset-specification.md](../dataset-specification.md) §4).

## 6. Exclusion criteria (applied before unblinding; counted, never silent)

- **Ground truth `unknown`, or label source `unavailable`.**
- **`invalid` sessions:** wrong challenge build, protocol breach, corrupt artifact.
- **Withdrawn participants:** their data is deleted, and the deletion is counted.

**Not grounds for exclusion:**
- partial or missing telemetry. Such sessions stay in, and detectors must abstain or cope;
- failure to solve.

## 7. Analysis

- **Software.** `ctf-phantom detection evaluate` on the frozen dataset and detector versions.
- **Metrics.** As defined in [detection-framework.md](../detection-framework.md) §5:
  - per-profile FPR;
  - recall, coverage and abstention;
  - precision at the study prevalence, with that prevalence stated.
- **Dependence.** Cluster-robust intervals (participant or configuration bootstrap) next to
  Wilson intervals.
- **Multiplicity.** Holm across the registered primary hypotheses.
- **Pooling.** Scripted controls and human cohorts are never pooled. Agent results on AgentDojo
  are never pooled with these results.
- **Reporting.** Every result reports dataset version, detector version, partition, exclusions
  and independent-unit counts.

## 8. Stopping and discrepancy rules

- No interim look at test-partition outcomes.
- A failed data-quality gate (≥ 10% sessions invalid in any cohort) stops the study for
  diagnosis. A restart uses new seeds or new participants, under an amendment.
- A software defect found after unblinding voids the affected run. It is repeated under an
  amendment that discloses what was seen (precedent: Phase 7a Amendment 2).

## 9. Interpretation limits

- Results hold for the challenge(s), cohorts and telemetry of the study only.
- Recruited participants who know they are observed may behave differently from competition
  participants.
- A detector that meets DH1 and DH2 supports *review prioritisation*. It does not support
  automated decisions about individuals.

## 10. Open items (must be fixed, with justification, before registration)

1. FPR bound for DH1, and how it was chosen: cost of a false accusation, review capacity.
2. Recall and coverage targets for DH2.
3. Sample sizes per cohort, from a power or precision analysis using Phase 6 variance estimates.
4. Candidate detector(s) and their frozen specs.
5. Ethics approval reference and data-handling plan.

## Synthetic fixtures

`datasets/fixtures/synthetic-v1/` instantiates this protocol's data structures with ten invented
sessions. It covers:
- all six profile values, including `unknown`;
- missing and partial telemetry;
- an interrupted session and an invalid session;
- two sessions from one participant.

It exists for schema validation and software tests only.

**SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE.** No number computed from it says anything about
detection.
