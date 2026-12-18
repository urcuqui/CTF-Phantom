# Evidence categories and solver cohorts

Version 1.0, 2026-12-15. This document defines the populations CTF-Phantom may observe and what
each one can and cannot support. The schemas enforce these definitions:
- `DatasetManifest.evidence_category`;
- `ResearchRecord.agent_cohort` and `qualification_ref`;
- the evaluation configuration's `agent_cohorts` and `pooling_protocol_ref`.

Ground truth always comes from the controlled experimental assignment (`LabelSource`). It never
comes from task success, a detector output or a heuristic.

## 1. Categories

| Category (`evidence_category`) | Profile | Ground-truth source | Supports | Does not support |
|---|---|---|---|---|
| `synthetic_fixture` | any | invented | software tests | any research claim |
| `scripted_automation` | `scripted_automation` | `scripted_control` | pipeline validation; false-positive analysis *for deterministic scripts*; checking that automation is not labelled as an agent | statements about humans; representing legitimate human diversity |
| `exploratory_agent` | `autonomous_agent`, `agent_cohort: exploratory` | `controlled_assignment` | observation pipeline validation; behavioural characterisation; feature feasibility; exploratory comparison with scripted automation | claims about detecting *capable* CTF-solving agents; confirmatory detection effectiveness; mitigation effectiveness; conclusions about reducing autonomous completion |
| `qualified_agent` | `autonomous_agent`, `agent_cohort: qualified` (needs `qualification_ref`) | `controlled_assignment` | under a registered protocol: characterisation, detection evaluation, completion analysis, controlled mitigation evaluation | human-versus-agent claims without human data |
| `human_participant` | human profiles | `verified_attestation` / `protocol_observation` | future; needs ethics approval and consent ([participant study protocol](participant-study-protocol.md)) | — (none collected) |
| `ai_assisted_human` | `ai_assisted_human` | as above | future | — (none collected) |
| `mixed` | several | per record | **comparison** of cohorts under equivalent instrumentation | pooling as if they were one population |

## 2. Qualified versus exploratory agents

**Qualified agent cohort.** An agent configuration that met the existing Phase 6 gates
(Q1–Q7, Q5 ≥ 3/5) under the registered or amended protocol. The record must cite the decision
(`qualification_ref`). No configuration has qualified so far.

**Exploratory agent cohort.** An agent configuration that engages autonomously with the
controlled challenge but has not met Phase 6. Example: qwen3:8b, Q5 2/5. The project owner
approved this cohort on 2026-12-15. The approval does not change, weaken or reinterpret any
Phase 6 gate, and no failed qualification is re-labelled as passed.

**Rules enforced in code:**
- An `autonomous_agent` record without `agent_cohort` is invalid (synthetic fixtures excepted).
- A `qualified` record without `qualification_ref` is invalid.
- Export from runner traces refuses agent runs without an explicit `--agent-cohort`. The cohort is
  never inferred from the outcome.
- Evaluation includes only the configured cohorts (default `qualified`). Other agent sessions are
  excluded and counted as `agent_cohort_not_in_scope`.
- Evaluating both cohorts together requires `pooling_protocol_ref`, a separately justified
  protocol.
- A manifest whose category is `exploratory_agent` or `qualified_agent` may not hold records of the
  other cohort.

## 3. Independent units and repeated sessions

| Category | Independent unit | Dependent repetitions |
|---|---|---|
| scripted automation | the script (population) | seeds of one script: deterministic trajectories, often identical |
| agents (either cohort) | the agent configuration (model, provider settings, prompt, tools) | runs and seeds of one configuration |
| humans (future) | the participant | sessions of one participant |

Reports give session counts **and** independent units. Intervals over sessions are withheld when
units are fewer than sessions. Claims about "agents" need several independent configurations.
One configuration is one unit, however many sessions it has.

## 4. Prohibited claims

Without appropriate evidence the following claims are prohibited, in documentation and in
interfaces alike:
- that CTF-Phantom reliably detects autonomous agents;
- that it distinguishes humans from AI agents;
- that a behavioural feature proves autonomy;
- that a scripted control represents a human;
- that an unqualified agent represents capable CTF-solving agents;
- that challenge failure demonstrates successful mitigation;
- that provider refusal demonstrates mitigation effectiveness;
- that instrumentation equivalence demonstrates detection effectiveness.
