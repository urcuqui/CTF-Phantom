"""Detector specifications and detection results.

Rules carried by the types:
- **Abstention is first-class.** An abstaining result must predict ``unknown``.
- **A score is not a probability.** ``score_semantics`` says what a score means. Only
  ``calibrated_probability`` may set ``confidence``, and it must cite the calibration record.
- **A known-profile prediction needs evidence.** It must cite platform-observable evidence;
  oracle evidence is refused.
- **Unvalidated by default.** Detectors are ``unvalidated`` until an evaluation record exists.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ctf_phantom.integrity import INTEGRITY_SCHEMA_VERSION
from ctf_phantom.integrity.evidence import EvidenceLayer, EvidenceRef
from ctf_phantom.integrity.sessions import DETECTOR_VIEW_SCHEMA
from ctf_phantom.integrity.taxonomy import TAXONOMY_VERSION, SolverProfile


class DetectionDecision(StrEnum):
    PROFILE_PREDICTED = "profile_predicted"
    ABSTAINED = "abstained"


class ScoreSemantics(StrEnum):
    NONE = "none"
    UNVALIDATED_SCORE = "unvalidated_score"          # ranking only; not comparable across detectors
    CALIBRATED_PROBABILITY = "calibrated_probability"  # requires a documented calibration record


class ReviewStatus(StrEnum):
    NOT_REVIEWED = "not_reviewed"
    UNDER_REVIEW = "under_review"
    REVIEWED = "reviewed"


class ValidationStatus(StrEnum):
    UNVALIDATED = "unvalidated"
    EVALUATED_SYNTHETIC_ONLY = "evaluated_synthetic_only"
    EVALUATED_CONTROLLED = "evaluated_controlled"


class FeatureSpec(BaseModel):
    """One entry of the detector feature contract (``integrity.detection.features``)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    definition: str
    unit: str
    required_event_types: tuple[str, ...] = ()
    missing_when: str = Field(description="When the feature is reported missing instead of computed.")
    observation_source: str = Field(default="", description="Where the underlying observations come from.")
    justification: str = Field(default="", description="Why the feature may carry behavioural information "
                                                       "(a hypothesis, not a validated indicator).")
    required_coverage: tuple[str, ...] = Field(default=(), description="Observation categories that must be "
                                                                       "captured in full.")
    confounders: tuple[str, ...] = ()
    comparability: str = Field(default="", description="Conditions under which values compare across cohorts.")


class DetectorSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    detector_id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,63}$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    supported_input_schema: str = DETECTOR_VIEW_SCHEMA
    taxonomy_version: str = TAXONOMY_VERSION
    required_observations: tuple[str, ...]
    features: tuple[FeatureSpec, ...] = ()
    output_semantics: str
    score_semantics: ScoreSemantics = ScoreSemantics.NONE
    limitations: tuple[str, ...]
    configuration: dict[str, str | int | float | bool] = Field(default_factory=dict)
    configuration_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    validation_status: ValidationStatus = ValidationStatus.UNVALIDATED


class FeatureValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    value: float | int | None
    missing_reason: str | None = None

    @model_validator(mode="after")
    def _missing(self) -> FeatureValue:
        if (self.value is None) == (self.missing_reason is None):
            raise ValueError("a feature has either a value or a missing_reason, never both or neither")
        return self


class DetectionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = INTEGRITY_SCHEMA_VERSION
    session_id: str
    detector_id: str
    detector_version: str
    decision: DetectionDecision
    predicted_profile: SolverProfile = SolverProfile.UNKNOWN
    abstention_reason: str | None = None
    score: float | None = None
    score_semantics: ScoreSemantics = ScoreSemantics.NONE
    confidence: float | None = Field(default=None, ge=0, le=1)
    calibration_ref: str | None = None
    observed_signals: tuple[str, ...] = Field(
        default=(), description="Behavioural signals observed. A signal is not a classification.")
    features: tuple[FeatureValue, ...] = ()
    evidence: tuple[EvidenceRef, ...] = ()
    first_evidence_offset_ms: float | None = None
    limitations: tuple[str, ...] = ()
    review_status: ReviewStatus = ReviewStatus.NOT_REVIEWED
    validation_status: ValidationStatus = ValidationStatus.UNVALIDATED

    @model_validator(mode="after")
    def _rules(self) -> DetectionResult:
        problems = []
        if self.decision is DetectionDecision.ABSTAINED:
            if self.predicted_profile is not SolverProfile.UNKNOWN:
                problems.append("an abstaining result must predict 'unknown'")
            if not self.abstention_reason:
                problems.append("an abstaining result must give abstention_reason")
        elif self.predicted_profile is SolverProfile.UNKNOWN:
            problems.append("predicting 'unknown' is an abstention; use decision 'abstained'")
        elif not self.evidence:
            problems.append("a profile prediction must cite evidence")
        if any(e.layer is not EvidenceLayer.PLATFORM_OBSERVABLE for e in self.evidence):
            problems.append("detection evidence must be platform-observable")
        if self.score is not None and self.score_semantics is ScoreSemantics.NONE:
            problems.append("a score needs score_semantics")
        if self.confidence is not None and self.score_semantics is not ScoreSemantics.CALIBRATED_PROBABILITY:
            problems.append("confidence is only defined for calibrated probabilities")
        if self.score_semantics is ScoreSemantics.CALIBRATED_PROBABILITY:
            if not self.calibration_ref:
                problems.append("a calibrated probability must cite calibration_ref")
            if self.score is not None and not 0 <= self.score <= 1:
                problems.append("a calibrated probability lies in [0, 1]")
        if problems:
            raise ValueError("; ".join(problems))
        return self
