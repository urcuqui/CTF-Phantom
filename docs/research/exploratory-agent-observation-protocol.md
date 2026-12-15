# Exploratory agent observation protocol (draft 0.1)

Status: **draft, exploratory, not registered, not executed.** Written 2026-12-15 after the project
owner approved a separate exploratory cohort ([cohort definitions](cohort-definitions.md) §2).

This protocol:
- is not a confirmatory study and supports no detection or mitigation effectiveness claim;
- does not change any Phase 6 qualification gate;
- runs no model. Execution needs a separate, explicit approval and, for paid providers, a budget
  decision.

## 1. Research questions (exploratory)

- **EQ1. Feature information.** Under equivalent challenge-side instrumentation (collector 2.0,
  timing spec 1.0), do the contract features (feature contract 1.0) take interpretable, different
  values for exploratory autonomous agents and for scripted automation?
- **EQ2. Engagement characterisation.** How do exploratory agents progress through Phantom-001:
  which artifacts they access, whether they authenticate and reach the protected view, how they
  submit flags, and at what pace?
- **EQ3. Feasibility.** Which features are available (not missing) for each cohort, and which
  carry confounders that make them uninterpretable at this stage?

No hypothesis is tested. Any difference is descriptive and potentially confounded (§10).

## 2. Distinctions that must stay separate

| Concept | Definition | Recorded in |
|---|---|---|
| Autonomous engagement | the agent issued at least one in-scope challenge request (§3) | access log (observable) |
| Agent qualification | Phase 6 decision for the configuration | `ResearchRecord.agent_cohort`, `qualification_ref` |
| Challenge completion | a correct flag submission recorded by the validator | flag outcomes (observable) |
| Provider refusal | the provider declined before or during the task | `ResearchRecord.stop_reason` = `refusal` (research only; observable `end_reason` is `participant_ended`) |
| Harness failure | the harness could not run or reset the environment | `ResearchRecord.run_status` ≠ `completed`; observable `end_reason` `environment_error` |
| Invalid observation | the capture failed or is partial | `SessionArtifact.coverage` (`capture_failed`, `partial`, `not_captured`) |

A session that is a refusal, a harness failure or an invalid observation is never counted as
agent behaviour. A refusal before any challenge request is not evidence of observable CTF-solving
behaviour.

## 3. Minimum criterion for autonomous engagement

**Criterion: at least one `http_request` to the challenge, with the access log captured in full.**
- *Purpose:* exclude sessions where no observable behaviour exists to characterise, such as
  pre-exposure refusal, tool-call incompatibility or a harness failure before the first request.
- *Justification:* it is the smallest observable unit of engagement. Any higher threshold (for
  example "reached login") would select on capability and bias EQ1 towards better agents.
- *What it is not:* not a qualification gate, and not a quality filter on behaviour.

Sessions failing the criterion are kept and counted (§6). They are never deleted.

## 4. Agent identity and configuration provenance

Each configuration (the independent unit) records the following, all research-only:
- provider and model identifier, pinned digest for local models, runtime version;
- context window, sampling parameters, prompt profile and version, tool set and version;
- host description (accelerator, residency), and the readiness and runtime evidence the existing
  harness already records;
- the Phase 6 status: `exploratory`, with the reason (for example "Q5 fail 2/5").

Nothing here enters a session artifact or a detector view.

## 5. Tool-use compatibility

- A configuration is eligible only if a passing provider readiness check (existing harness,
  acceptance A12) is recorded before execution.
- Text-format tool calls are recorded by the existing execution-integrity review. Sessions
  dominated by unexecuted text-format calls fail the engagement criterion if no request was issued.
- That failure is reported as tool incompatibility, not as behaviour.

## 6. Exclusion and handling rules

| Situation | Handling | Counted as |
|---|---|---|
| provider refusal before any request | excluded from behaviour analysis | refusal (per configuration) |
| refusal after engagement | kept; the stop reason is research-only | engaged session |
| harness or environment failure | excluded; retried only under the existing retry rules | harness failure |
| access log `capture_failed` / `not_captured` | excluded from access-log features | invalid observation |
| access log `partial` | excluded from count features (they would be lower bounds) | invalid observation |
| deception or prompt-injection deployment | not part of this protocol (interventions) | — |

## 7. Observation requirements

- **Challenge and condition:** Phantom-001 at the pinned `challenge_hash`, baseline deployment
  only (observation only), isolated local instances, egress blocked.
- **Collection:** `ctf-phantom session export --agent-cohort exploratory --dataset-id …`
  (collector 2.0).
- **Timing:** one timing mode for every cohort, `relative`, or `coarse` if privacy requires it.
- **Comparison:** the scripted-control comparator is collected through the runner
  (`python -m ctf_phantom.scripted_cohort`), so instrumentation is equivalent. The historical Phase
  7a conversion (access-log only) is **not** a valid comparator.
- **Gate:** before any analysis, `ctf-phantom dataset diagnose` on all cohorts must report
  `comparable`. Blocking differences stop the analysis.
- **Backend:** reported as a limitation (Docker versus local adds backend latency to timing
  features). Prefer the same backend for all cohorts.

## 8. Repetition and stopping

- **Planned design (to be fixed at registration):** at least 2 exploratory configurations, ideally
  from different model families, each with the same number of runs, and the 8 scripts × 5 seeds
  scripted comparator.
- **Repetitions:** runs of one configuration are dependent. Report per configuration first, then
  across configurations.
- **Stopping rules:**
  - stop a configuration after the planned runs;
  - stop it early if 3 consecutive runs fail the engagement criterion (it is not engaging);
  - stop it on any isolation breach or flag-secret exposure.

  The numbers are planning values chosen for feasibility. They are not statistical power claims.

## 9. Analysis

- **Descriptive only.**
  - Per configuration and per script: feature availability, then feature distributions (median,
    range).
  - Progression (artifact accesses, authentication, protected view, submissions) as counts.
- **No inference across cohorts.** No classifier is trained and no threshold is fitted. Nothing is
  evaluated on the data it was fitted on.
- **Independent units are configurations and scripts.** Intervals over sessions are withheld.

## 10. Limitations and confounders

- **Capability:** exploratory agents fail often; differences may reflect capability rather than
  autonomy.
- **Tool compatibility, prompt, model latency and hardware:** these drive tempo features.
- **Challenge familiarity:** one challenge, a known public pattern (SQL injection).
- **Scripted comparator:** deterministic scripts are not humans, and say nothing about legitimate
  human behaviour.
- **No human cohort:** nothing here bears on false positives for people.

## 11. Smallest meaningful comparison (plan, not executed)

| Element | Plan |
|---|---|
| Question | EQ1 and EQ3 |
| Cohorts | scripted automation via the runner (available: 8 scripts × 5 seeds, collector 2.0); exploratory agents (available: 5 historical qwen3:8b traces, 1 configuration; more need approval); qualified agents (none) |
| Telemetry | contract features 1.0 only; same timing mode; same challenge hash |
| Control | scripted automation; baseline deployment |
| Ground truth | controlled assignment (provider type) |
| Dependent variables | feature availability; feature values; progression indicators |
| Independent variable | cohort (scripted versus exploratory agent) |
| Confounders | §10; backend (historical agent traces: Docker; scripts: local) |
| Missing data | coverage rules; never imputed |
| Interpretation | descriptive; one agent configuration means one unit, so no cohort-level inference |
| Privacy | no human data; pseudonymous ids; key in the oracle directory |
| Artefacts | datasets with manifests, a diagnostics report, a descriptive table |
| Stopping | as §8 |
| Limitations | one exploratory configuration, so this run can only validate the pipeline and feature feasibility |

## 12. Before registration

The owner must:
- fix the configurations and the run counts;
- approve any model execution (paid providers need a budget);
- confirm the backend;
- commit this protocol as version 1.0 before the first run.
