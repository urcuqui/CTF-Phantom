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
from ctf_phantom.integrity.taxonomy import TAXONOMY_VERSION, SolverProfile


class LabelSource(StrEnum):
    CONTROLLED_ASSIGNMENT = "controlled_assignment"      # the experiment assigned the profile (harness ran an agent)
    SCRIPTED_CONTROL = "scripted_control"                # a deterministic non-agent script generated the session
    VERIFIED_ATTESTATION = "verified_attestation"        # participant attestation checked under a study protocol
    PROTOCOL_OBSERVATION = "protocol_observation"        # supervised session observed by study staff under protocol
    UNAVAILABLE = "unavailable"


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
        if self.taxonomy_version != TAXONOMY_VERSION:
            raise ValueError(f"unsupported taxonomy version {self.taxonomy_version!r}")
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
    synthetic: bool = False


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
