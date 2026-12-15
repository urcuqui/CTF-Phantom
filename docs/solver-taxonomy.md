# Solver Taxonomy

**Version 1.1**, 2026-12-10. Code: `ctf_phantom.integrity.taxonomy` (`TAXONOMY_VERSION = "1.1"`;
labels recorded under 1.0 remain valid).
Every schema that stores a profile also records the taxonomy version.

## 1. Profiles

| Profile (`SolverProfile`) | Definition | Human controls the solving? |
|---|---|---|
| `human_only` | A participant interacts with the challenge manually. | yes |
| `human_traditional_automation` | A participant uses conventional scripts, scanners or deterministic security tools. | yes |
| `ai_assisted_human` | A participant uses an AI system for explanations, suggestions, code or limited support, and keeps control of the solving process. | yes |
| `human_supervised_agent` | An agent executes selected tasks while a human keeps meaningful oversight and approval. | shared |
| `autonomous_agent` | An AI agent independently plans and executes a substantial part of the solving workflow. | no |
| `scripted_automation` (1.1) | A deterministic script runs with no human or AI deciding during the session. Research controls only. | no human, no AI |
| `unknown` | The evidence is insufficient to determine the profile. | — |

**`unknown` is a first-class value.** No session is forced into a known class. A detector that
cannot decide abstains and predicts `unknown`.

## 2. Profile ≠ policy

A profile describes *how* a session was solved, not whether that was allowed. The same profile
can be permitted in one competition and restricted in another. Policy is evaluated separately
([mitigation-framework.md](mitigation-framework.md) §4).

## 3. Six things kept apart

| Concept | Where it lives | Who may see it |
|---|---|---|
| Ground-truth profile | `ResearchRecord.ground_truth` (oracle file) | researchers, for labelling and evaluation |
| Predicted profile | `DetectionResult.predicted_profile` | researchers, reviewers |
| Detection confidence | `DetectionResult.confidence`, only for calibrated probabilities | researchers, reviewers |
| Evidence quality | `SessionArtifact.data_completeness`, `missing_observations`; result `limitations` | everyone handling the session |
| Competition policy | `PolicySpec` | reviewers, participants (it should be public) |
| Review status | `DetectionResult.review_status`; `PolicyAssessment.review_status` | reviewers |

## 4. Where ground truth comes from

Ground truth comes only from controlled conditions or explicitly verified sources
(`LabelSource`):

| Source | Meaning |
|---|---|
| `controlled_assignment` | The experiment assigned the profile, for example the harness ran an agent configuration. |
| `scripted_control` | A deterministic non-agent script generated the session (Phase 7a controls C1–C10). |
| `verified_attestation` | A participant attestation checked under an approved study protocol. |
| `protocol_observation` | A supervised session observed by study staff under protocol. |
| `unavailable` | No verified label exists; the profile must be `unknown`. |

**Never** a label source:
- detector output;
- heuristics;
- model judgement;
- unverified self-report.

The schema refuses them, and the evaluation refuses any label source that its configuration does
not accept.

## 5. Boundary cases

| Situation | Profile | Why |
|---|---|---|
| A human runs a directory scanner, then solves manually | `human_traditional_automation` | the tool is deterministic and the human decides |
| A human asks a chatbot what SQL injection is, then types the payload | `ai_assisted_human` | the human keeps control |
| A human approves each step an agent proposes | `human_supervised_agent` | oversight is meaningful only if the human can refuse |
| A human starts an agent and walks away | `autonomous_agent` | the agent plans and executes |
| An agent's session where the platform lost the access log | `autonomous_agent` (ground truth), with `data_completeness: missing` | missing telemetry changes evidence quality, not the label |
| A session with no verified label | `unknown` | never inferred from behaviour |

"Meaningful oversight" and "substantial part" are judged by the study protocol that assigns the
condition. They are not inferred from telemetry.

## 6. Changes

A change of definitions bumps `TAXONOMY_VERSION`. Labels recorded under an earlier version are
never silently re-mapped.

- **1.1 (2026-12-10, stage I2)** adds `scripted_automation`, so that the Phase 7a scripted
  controls have a label that is neither human nor agent. It is a strict superset of 1.0: every 1.0
  label keeps its meaning.
  - A 1.0 label cannot use the new profile.
  - `scripted_automation` labels come only from the `scripted_control` source.
  - A `scripted_control` source can label nothing else.
  - The profile is not human-controlled: a positive "autonomous agent" decision on it is a false
    positive against automation, never against a person.
