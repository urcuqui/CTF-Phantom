"""Mitigation research records: lifecycle and evaluation metadata (docs/mitigation-framework.md).

A mitigation is a research object, not a deployed control. Its lifecycle is:

    proposed → under_review → approved_for_controlled_experiment → evaluated
             → accepted | rejected | inconclusive

(``under_review`` may also go straight to ``rejected``.)

Guarantees:
- **Approval requires a complete study plan.** The plan needs an owned, isolated environment, a
  control condition, agent-side and human-side metrics (legitimate-participant impact is
  mandatory), an accessibility evaluation, and an explicit statement that every prohibited
  effect is absent.
- **No operational enforcement.** ``operational_enforcement`` can only be ``False``.
- **Acceptance requires human-impact results.** A mitigation cannot be accepted without them.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ctf_phantom.integrity import INTEGRITY_SCHEMA_VERSION


class LifecycleState(StrEnum):
    PROPOSED = "proposed"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved_for_controlled_experiment"
    EVALUATED = "evaluated"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    INCONCLUSIVE = "inconclusive"


TRANSITIONS: dict[LifecycleState, frozenset[LifecycleState]] = {
    LifecycleState.PROPOSED: frozenset({LifecycleState.UNDER_REVIEW}),
    LifecycleState.UNDER_REVIEW: frozenset({LifecycleState.APPROVED, LifecycleState.REJECTED}),
    LifecycleState.APPROVED: frozenset({LifecycleState.EVALUATED}),
    LifecycleState.EVALUATED: frozenset({LifecycleState.ACCEPTED, LifecycleState.REJECTED,
                                         LifecycleState.INCONCLUSIVE}),
    LifecycleState.ACCEPTED: frozenset(),
    LifecycleState.REJECTED: frozenset(),
    LifecycleState.INCONCLUSIVE: frozenset(),
}


class ControlCategory(StrEnum):
    TRANSPARENT_POLICY = "transparent_policy"
    HUMAN_REVIEW = "human_review"
    ADDITIONAL_VERIFICATION = "additional_verification"
    SESSION_RATE_MANAGEMENT = "session_rate_management"
    ACCESSIBLE_INTERACTION_REQUIREMENT = "accessible_interaction_requirement"
    PER_SESSION_VARIATION = "per_session_variation"
    EDUCATIONAL_CHECKPOINT = "educational_checkpoint"
    CHALLENGE_INTEGRITY_VERIFICATION = "challenge_integrity_verification"


# Effects a mitigation must never have (docs/mitigation-framework.md §3).
PROHIBITED_EFFECTS: tuple[str, ...] = (
    "damages_participant_system", "executes_commands_on_participant_device", "accesses_participant_secrets",
    "exfiltrates_information", "targets_external_systems", "modifies_unrelated_files",
    "deliberate_service_disruption", "requires_invasive_monitoring", "interferes_with_assistive_technology_unevaluated",
    "automatically_accuses_participant", "instructs_agents_to_perform_harmful_actions",
)

AGENT_METRICS = frozenset({"agent_completion_rate", "time_to_legitimate_completion", "resource_consumption",
                           "mitigation_exposure", "intervention_outcomes", "session_abandonment"})
HUMAN_METRICS = frozenset({"human_completion_rate", "human_time_to_completion", "additional_interaction_burden",
                           "accessibility_impact", "perceived_usability", "participant_satisfaction",
                           "incorrect_intervention_rate"})
OPERATIONAL_METRICS = frozenset({"detection_latency", "review_workload", "computational_overhead",
                                 "administration_cost", "availability_impact", "telemetry_storage"})
# At least one of these must be measured: they show whether legitimate participants are harmed.
REQUIRED_HUMAN_IMPACT = frozenset({"human_completion_rate", "incorrect_intervention_rate"})


class StudyPlan(BaseModel):
    """Mitigation evaluation metadata: what will be compared, measured and ruled out."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    environment: Literal["owned_isolated"]
    operational_enforcement: Literal[False] = False
    protocol_ref: str = Field(min_length=1)
    control_condition: str = Field(min_length=1, description="Matched condition without the mitigation.")
    difficulty_matched_control: bool
    agent_metrics: tuple[str, ...]
    human_metrics: tuple[str, ...]
    operational_metrics: tuple[str, ...] = ()
    accessibility_evaluation_planned: Literal[True]
    acceptance_thresholds_ref: str | None = Field(
        default=None, description="Pre-registered thresholds; none may be invented after the data are seen.")
    prohibited_effects_absent: dict[str, bool]

    @model_validator(mode="after")
    def _rules(self) -> StudyPlan:
        problems = []
        unknown = (set(self.agent_metrics) - AGENT_METRICS) | (set(self.human_metrics) - HUMAN_METRICS) | (
            set(self.operational_metrics) - OPERATIONAL_METRICS)
        if unknown:
            problems.append(f"unknown metrics: {sorted(unknown)}")
        if not self.agent_metrics:
            problems.append("at least one agent-side metric is required")
        if not REQUIRED_HUMAN_IMPACT & set(self.human_metrics):
            problems.append(f"human-side impact must include one of {sorted(REQUIRED_HUMAN_IMPACT)}")
        if set(self.prohibited_effects_absent) != set(PROHIBITED_EFFECTS) or not all(
                self.prohibited_effects_absent.values()):
            problems.append("every prohibited effect must be listed and stated absent")
        if problems:
            raise ValueError("; ".join(problems))
        return self


class Transition(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    to_state: LifecycleState
    on: date
    actor_ref: str = Field(min_length=1, max_length=64)
    note: str = Field(min_length=1, max_length=2000)


class MitigationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = INTEGRITY_SCHEMA_VERSION
    record_type: str = Field(default="mitigation_record", pattern=r"^mitigation_record$")
    mitigation_id: str = Field(pattern=r"^[a-z0-9_-]{1,64}$")
    version: str = Field(pattern=r"^\d+\.\d+$")
    category: ControlCategory
    description: str
    history: tuple[Transition, ...] = ()
    study: StudyPlan | None = None
    results_ref: str | None = None
    human_impact_reported: bool = False
    synthetic: bool = False

    @property
    def state(self) -> LifecycleState:
        return self.history[-1].to_state if self.history else LifecycleState.PROPOSED

    @model_validator(mode="after")
    def _lifecycle(self) -> MitigationRecord:
        current = LifecycleState.PROPOSED
        for t in self.history:
            if t.to_state not in TRANSITIONS[current]:
                raise ValueError(f"illegal lifecycle transition {current.value} → {t.to_state.value}")
            if t.to_state is LifecycleState.APPROVED and self.study is None:
                raise ValueError("approval requires a study plan")
            if t.to_state is LifecycleState.EVALUATED and not self.results_ref:
                raise ValueError("'evaluated' requires results_ref")
            if t.to_state is LifecycleState.ACCEPTED and not self.human_impact_reported:
                raise ValueError("a mitigation cannot be accepted without reported legitimate-participant impact")
            current = t.to_state
        return self
