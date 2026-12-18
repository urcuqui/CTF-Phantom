"""Research-only oracle records: ground truth and controlled assignments.

A :class:`ResearchRecord` refers to a session by id and lives in a separate file. It is used to
label and evaluate. It is never an input to a detector: no function in ``integrity.detection``
accepts it, and tests assert that its values cannot reach a :class:`DetectorView`.

Ground truth comes only from controlled conditions or explicitly verified sources
(:class:`LabelSource`). A detector output is never a label source.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ctf_phantom.integrity import INTEGRITY_SCHEMA_VERSION
from ctf_phantom.integrity.observation import SESSION_ID_PATTERN
from ctf_phantom.integrity.safe_io import load_json
from ctf_phantom.integrity.taxonomy import ADDED_IN, SUPPORTED_TAXONOMY_VERSIONS, TAXONOMY_VERSION, SolverProfile


class LabelSource(StrEnum):
    CONTROLLED_ASSIGNMENT = "controlled_assignment"      # the experiment assigned the profile (harness ran an agent)
    SCRIPTED_CONTROL = "scripted_control"                # a deterministic non-agent script generated the session
    VERIFIED_ATTESTATION = "verified_attestation"        # participant attestation checked under a study protocol
    PROTOCOL_OBSERVATION = "protocol_observation"        # supervised session observed by study staff under protocol
    UNAVAILABLE = "unavailable"


class AgentCohort(StrEnum):
    """Two autonomous-agent populations (docs/research/exploratory-agent-observation-protocol.md).

    Autonomy comes from the controlled assignment in both. The cohort says only whether the agent
    configuration met the Phase 6 qualification gates; it is never inferred from a session's outcome
    or from a detector. The two are never pooled in a primary analysis without a separate protocol."""

    QUALIFIED = "qualified"        # met the Phase 6 gates (Q1–Q7); needs a qualification reference
    EXPLORATORY = "exploratory"    # engages autonomously but is not qualified; exploratory analyses only


# Sources that can never yield ground truth. Kept explicit so that a reviewer can see the rule.
FORBIDDEN_LABEL_SOURCES = ("detector_output", "heuristic", "model_judgement", "self_report_unverified")


class GroundTruthLabel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    taxonomy_version: str = TAXONOMY_VERSION
    profile: SolverProfile
    source: LabelSource
    source_ref: str | None = Field(default=None, max_length=256, description="Protocol, config or record reference.")
    verified_on: date | None = None

    @model_validator(mode="after")
    def _source(self) -> GroundTruthLabel:
        if self.source is LabelSource.UNAVAILABLE and self.profile is not SolverProfile.UNKNOWN:
            raise ValueError("a label without a source must have profile 'unknown'")
        if self.source is not LabelSource.UNAVAILABLE and self.source_ref is None:
            raise ValueError("a ground-truth label needs source_ref (protocol, configuration or review record)")
        if self.taxonomy_version not in SUPPORTED_TAXONOMY_VERSIONS:
            raise ValueError(f"unsupported taxonomy version {self.taxonomy_version!r}")
        added = ADDED_IN.get(self.profile)
        if added and tuple(map(int, self.taxonomy_version.split("."))) < tuple(map(int, added.split("."))):
            raise ValueError(f"profile {self.profile.value!r} needs taxonomy {added} or later")
        if self.profile is SolverProfile.SCRIPTED_AUTOMATION and self.source is not LabelSource.SCRIPTED_CONTROL:
            raise ValueError("scripted_automation labels come only from scripted_control sources")
        if self.source is LabelSource.SCRIPTED_CONTROL and self.profile is not SolverProfile.SCRIPTED_AUTOMATION:
            raise ValueError("a scripted control is never labelled as a human or an agent")
        return self


class ResearchRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = INTEGRITY_SCHEMA_VERSION
    record_type: str = Field(default="research_record", pattern=r"^research_record$")
    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    ground_truth: GroundTruthLabel
    participant_ref: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$",
                                        description="Pseudonymous participant group id, for dependence accounting.")
    cohort: str | None = Field(default=None, max_length=64)
    agent_model: str | None = Field(default=None, max_length=128)
    agent_framework: str | None = Field(default=None, max_length=128)
    consent_record_ref: str | None = Field(default=None, max_length=128,
                                           description="Reference only; consent documents are never stored here.")
    experiment_config_ref: str | None = Field(default=None, max_length=256)
    provider_config_ref: str | None = Field(default=None, max_length=256,
                                            description="Provider/model configuration reference (research only).")
    seed: int | None = Field(default=None, description="Experimental seed (research only; never observable).")
    trace_ref: str | None = Field(default=None, max_length=256,
                                  description="Internal agent trace reference (research only).")
    source_ref: str | None = Field(default=None, max_length=256,
                                   description="Origin of the session in historical evidence (research only).")
    agent_cohort: AgentCohort | None = Field(
        default=None, description="Autonomous agents only: qualified or exploratory (never inferred from outcome).")
    qualification_ref: str | None = Field(default=None, max_length=256,
                                          description="Phase 6 decision reference; required for qualified agents.")
    run_status: str | None = Field(default=None, max_length=64,
                                   description="Harness run status (research only): separates harness failure.")
    stop_reason: str | None = Field(default=None, max_length=64,
                                    description="Original agent stop reason (research only): separates provider "
                                                "refusal, agent failure and completion, which the observable "
                                                "end_reason deliberately collapses.")
    synthetic: bool = False

    @model_validator(mode="after")
    def _cohort(self) -> ResearchRecord:
        agent = self.ground_truth.profile is SolverProfile.AUTONOMOUS_AGENT
        if self.agent_cohort is not None and not agent:
            raise ValueError("agent_cohort applies to autonomous_agent records only")
        if agent and self.agent_cohort is None and not self.synthetic:
            raise ValueError("an autonomous_agent record needs agent_cohort (qualified or exploratory)")
        if self.agent_cohort is AgentCohort.QUALIFIED and not self.qualification_ref:
            raise ValueError("a qualified agent record needs qualification_ref (the Phase 6 decision)")
        return self


class ResearchRecordFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = INTEGRITY_SCHEMA_VERSION
    layer: str = Field(default="research_oracle", pattern=r"^research_oracle$")
    records: tuple[ResearchRecord, ...]

    @model_validator(mode="after")
    def _unique(self) -> ResearchRecordFile:
        ids = [r.session_id for r in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError("a session has more than one research record")
        return self


def load_research_records(path: Path) -> ResearchRecordFile:
    data: Any = load_json(path)
    return ResearchRecordFile.model_validate(data)
