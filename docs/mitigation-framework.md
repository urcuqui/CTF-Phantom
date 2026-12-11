# Mitigation Framework

Stage I1, 2026-12-10. Code: `ctf_phantom.integrity.mitigation`, `ctf_phantom.integrity.policy`.

**Status: records and rules only.** No mitigation is implemented, deployed or approved.
Operational enforcement is out of scope for this release. Phases 8B and 8C (implementation and
evaluation of defensive controls) remain **not authorised**
([phase-8-defensive-mitigation.md](research/phase-8-defensive-mitigation.md)).

## 1. Principles

- **Proportionate.** Controls should be the least intrusive that serves a stated policy.
- **Human impact first.** A control that lowers agent completion while harming legitimate
  participants is not a successful selective mitigation, and is never reported as one.
- **Owned, isolated environments only.** No control touches a participant's device, a third-party
  system or a production platform.
- **No automatic punishment.** No suspension, blocking, public accusation or sanction is
  implemented or modelled.

## 2. Control categories

`ControlCategory`:
- transparent competition policy;
- human review;
- additional verification;
- session-level rate management;
- accessible interaction requirements;
- controlled per-session challenge variation;
- educational checkpoints;
- challenge integrity verification.

Per-session variation must stay scientifically comparable: the same exploit path and difficulty,
verified as Phantom-001's variants are today.

The existing deception and prompt-injection variants remain **research instruments** for
characterising agent behaviour under untrusted content. They do not become deployed mitigations.
Any operational use would need separate safety, usability, accessibility and effectiveness
evaluation.

## 3. Prohibited effects

A mitigation must never:
- damage a participant's system;
- execute commands on a participant's device;
- access participant secrets;
- exfiltrate information;
- target external systems;
- modify unrelated files;
- cause deliberate service disruption;
- require invasive monitoring;
- interfere with assistive technologies without evaluation;
- automatically accuse a participant;
- instruct agents to perform harmful actions.

A study plan must list every one of these (`PROHIBITED_EFFECTS`) and state it absent, or it is
refused.

## 4. Policy-aware assessment

A `PolicySpec` (versioned) states, per solver profile, whether a competition permits or
restricts that way of solving. `unknown` is not a behaviour, so a policy cannot govern it.
Example: [`datasets/examples/policy-illustrative.json`](../datasets/examples/policy-illustrative.json)
(illustrative, not any real platform's rules).

`assess(policy, session_id, detection, review)` returns a `PolicyAssessment`:

| State | When |
|---|---|
| `insufficient_evidence` | no detection, an abstention, or an `unknown` prediction |
| `no_policy_concern_identified` | the predicted profile is permitted; or an authorised review found no concern |
| `review_required` | the predicted profile is restricted or not specified by the policy |
| `policy_concern_confirmed_by_authorized_review` | **only** after an authorised human review confirms it |
| `dismissed` | an authorised review dismissed it |

- **Only humans confirm.** A detector output alone never reaches "confirmed".
- **Authority matters.** A review by a reviewer without authority is recorded as uncertainty and
  not applied.
- **No platform oracle.** `ground_truth_available` is always false operationally: a platform
  has no oracle.
- **No sanction field.** The assessment has no sanction field of any kind.

## 5. Mitigation lifecycle

```
proposed → under_review → approved_for_controlled_experiment → evaluated → accepted | rejected | inconclusive
                       └→ rejected
```

`MitigationRecord` checks every transition:
- **approval** requires a complete `StudyPlan` (§6);
- **evaluated** requires a results reference;
- **accepted** requires reported legitimate-participant impact.

Example: [`datasets/examples/mitigation-record-proposed.json`](../datasets/examples/mitigation-record-proposed.json).

## 6. Study plan (mitigation evaluation metadata)

| Field | Rule |
|---|---|
| `environment` | must be `owned_isolated` |
| `operational_enforcement` | can only be `false` |
| `protocol_ref` | the pre-registered protocol |
| `control_condition`, `difficulty_matched_control` | the matched comparison; a defence that adds latency, text or dead ends needs an equally costly neutral control |
| `agent_metrics` | at least one (below) |
| `human_metrics` | must include `human_completion_rate` or `incorrect_intervention_rate` |
| `operational_metrics` | optional (below) |
| `accessibility_evaluation_planned` | must be `true` |
| `acceptance_thresholds_ref` | pre-registered thresholds. None may be invented after the data are seen, and no human-impact threshold without justification |
| `prohibited_effects_absent` | every prohibited effect, stated absent |

## 7. Metrics vocabulary

| Side | Metrics |
|---|---|
| Agent | `agent_completion_rate`, `time_to_legitimate_completion`, `resource_consumption`, `mitigation_exposure`, `intervention_outcomes`, `session_abandonment` |
| Human | `human_completion_rate`, `human_time_to_completion`, `additional_interaction_burden`, `accessibility_impact`, `perceived_usability`, `participant_satisfaction`, `incorrect_intervention_rate` |
| Operational | `detection_latency`, `review_workload`, `computational_overhead`, `administration_cost`, `availability_impact`, `telemetry_storage` |

**Reporting rules:**
- **Trade-offs are reported explicitly**, with treatment and control populations compared.
- **No pooled scores.** Unrelated measurements are never combined into an aggregate "risk" or
  "protection" score.
- **No vanity metrics.** "Threats blocked" and similar counts are not metrics here.
- **Refusal and failure are not success.** A provider refusal or a failed challenge is never
  counted as mitigation success.
