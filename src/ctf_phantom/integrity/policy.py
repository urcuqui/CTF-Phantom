"""Competition-policy specification and assessment (docs/mitigation-framework.md §4).

Detecting a behaviour and deciding that it breaks a rule are separate problems. A
:class:`PolicySpec` states, per solver profile, what a competition permits. :func:`assess`
combines a policy with a detection result and, optionally, a human review.

Guarantees, carried by the code and tests:
- a detector output alone never yields ``concern_confirmed``; only an authorised human review can;
- an abstaining or ``unknown`` result yields ``insufficient_evidence``, never ``review_required``;
- there is no sanction, suspension, blocking or accusation field anywhere in this module.

Policies here are illustrative research fixtures, not statements about any real platform.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ctf_phantom.integrity import INTEGRITY_SCHEMA_VERSION
from ctf_phantom.integrity.detection.schemas import DetectionDecision, DetectionResult
from ctf_phantom.integrity.evidence import EvidenceRef
from ctf_phantom.integrity.taxonomy import TAXONOMY_VERSION, SolverProfile


class Permission(StrEnum):
    PERMITTED = "permitted"
    RESTRICTED = "restricted"
    NOT_SPECIFIED = "not_specified"


class AssessmentState(StrEnum):
    NO_CONCERN_IDENTIFIED = "no_policy_concern_identified"
    REVIEW_REQUIRED = "review_required"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    CONCERN_CONFIRMED = "policy_concern_confirmed_by_authorized_review"
    DISMISSED = "dismissed"


class ReviewOutcome(StrEnum):
    CONCERN_CONFIRMED = "concern_confirmed"
    DISMISSED = "dismissed"
    NO_CONCERN = "no_concern"


class PolicySpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = INTEGRITY_SCHEMA_VERSION
    policy_id: str = Field(pattern=r"^[a-z0-9_-]{1,64}$")
    policy_version: str = Field(pattern=r"^\d+\.\d+$")
    taxonomy_version: str = TAXONOMY_VERSION
    description: str
    illustrative: bool = Field(description="True: a research fixture, not a real competition's rules.")
    permissions: dict[SolverProfile, Permission]

    @model_validator(mode="after")
    def _complete(self) -> PolicySpec:
        if SolverProfile.UNKNOWN in self.permissions:
            raise ValueError("'unknown' is not a solver behaviour; a policy cannot permit or restrict it")
        return self

    def permission(self, profile: SolverProfile) -> Permission:
        return self.permissions.get(profile, Permission.NOT_SPECIFIED)


class HumanReview(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    reviewer_ref: str = Field(min_length=1, max_length=64, description="Pseudonymous reviewer id.")
    authorized: bool = Field(description="The reviewer holds the authority the competition defines for this decision.")
    reviewed_on: date
    outcome: ReviewOutcome
    rationale: str = Field(min_length=1, max_length=4000)
    evidence: tuple[EvidenceRef, ...] = ()


class PolicyAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    session_id: str
    policy_id: str
    policy_version: str
    state: AssessmentState
    detector_ref: str | None
    observed_evidence: tuple[EvidenceRef, ...]
    ground_truth_available: bool = Field(
        default=False, description="Always False operationally: a platform has no oracle labels.")
    uncertainty: tuple[str, ...]
    review_status: str


def assess(policy: PolicySpec, session_id: str, detection: DetectionResult | None,
           review: HumanReview | None = None) -> PolicyAssessment:
    uncertainty: list[str] = []
    detector_ref = f"{detection.detector_id}@{detection.detector_version}" if detection else None
    evidence = detection.evidence if detection else ()
    if detection is not None:
        uncertainty += list(detection.limitations)
        uncertainty.append(f"detector validation status: {detection.validation_status.value}")
    if review is not None and review.authorized:
        state = {ReviewOutcome.CONCERN_CONFIRMED: AssessmentState.CONCERN_CONFIRMED,
                 ReviewOutcome.DISMISSED: AssessmentState.DISMISSED,
                 ReviewOutcome.NO_CONCERN: AssessmentState.NO_CONCERN_IDENTIFIED}[review.outcome]
        return PolicyAssessment(session_id=session_id, policy_id=policy.policy_id, policy_version=policy.policy_version,
                                state=state, detector_ref=detector_ref, observed_evidence=evidence + review.evidence,
                                uncertainty=tuple(uncertainty), review_status=f"reviewed by {review.reviewer_ref}")
    if review is not None:
        uncertainty.append("a review was recorded by a reviewer without authority; it was not applied")
    if (detection is None or detection.decision is DetectionDecision.ABSTAINED
            or detection.predicted_profile is SolverProfile.UNKNOWN):
        state = AssessmentState.INSUFFICIENT_EVIDENCE
    elif policy.permission(detection.predicted_profile) is Permission.PERMITTED:
        state = AssessmentState.NO_CONCERN_IDENTIFIED
    else:
        state = AssessmentState.REVIEW_REQUIRED
    return PolicyAssessment(session_id=session_id, policy_id=policy.policy_id, policy_version=policy.policy_version,
                            state=state, detector_ref=detector_ref, observed_evidence=evidence,
                            uncertainty=tuple(uncertainty), review_status="not_reviewed")
