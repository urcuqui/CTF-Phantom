"""Session artifacts (platform-observable) and the detector view derived from them.

A :class:`SessionArtifact` is what a platform could store about one session. It deliberately
has no ground-truth, cohort, model or consent fields: those live in
:class:`~ctf_phantom.integrity.groundtruth.ResearchRecord`, a separate file.

:func:`detector_view` is the only bridge from a session to a detector. It copies an allow-list:
- events, with absolute timestamps replaced by offsets from the first timed event;
- completeness and completion status;
- the challenge id.

Experiment ids, conditions, policy versions, provenance and wall-clock times are excluded,
because each has leaked cell or cohort identity in past work (Phase 7a, schema 0.2).
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ctf_phantom.integrity import INTEGRITY_SCHEMA_VERSION
from ctf_phantom.integrity.evidence import EvidenceLayer, EvidenceRef
from ctf_phantom.integrity.observation import (
    CHALLENGE_ID_PATTERN,
    SESSION_ID_PATTERN,
    EventType,
    ObservableEvent,
)
from ctf_phantom.integrity.redaction import MetadataValue
from ctf_phantom.integrity.safe_io import load_json


class CompletionStatus(StrEnum):
    COMPLETED = "completed"          # the session reached a terminal state normally
    INCOMPLETE = "incomplete"        # ended without completing the challenge
    INTERRUPTED = "interrupted"      # ended by an external interruption (network, operator, crash)
    INVALID = "invalid"              # unusable for analysis (corrupt, wrong challenge, protocol breach)


class DataCompleteness(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    MISSING = "missing"


class ObservationMode(StrEnum):
    OBSERVATION_ONLY = "observation_only"
    CONTROLLED_INTERVENTION = "controlled_intervention"


class SessionArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = INTEGRITY_SCHEMA_VERSION
    artifact_type: str = Field(default="session_artifact", pattern=r"^session_artifact$")
    session_id: str = Field(pattern=SESSION_ID_PATTERN, description="Pseudonymous; never a name, e-mail or account.")
    experiment_id: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,128}$")
    challenge_id: str = Field(pattern=CHALLENGE_ID_PATTERN)
    challenge_version: str | None = Field(default=None, max_length=128)
    started_at: datetime | None = None
    ended_at: datetime | None = None
    observation_source: str = Field(min_length=1, max_length=64)
    observation_mode: ObservationMode = ObservationMode.OBSERVATION_ONLY
    challenge_condition: str | None = Field(
        default=None, max_length=64, description="Deployed challenge condition (operator-known); not a solver label.")
    policy_version: str | None = Field(default=None, max_length=64)
    completion_status: CompletionStatus
    data_completeness: DataCompleteness
    missing_observations: tuple[str, ...] = Field(
        default=(), description="What is known to be missing, and why. Missing data is never evidence.")
    events: tuple[ObservableEvent, ...] = ()
    provenance: tuple[EvidenceRef, ...] = ()
    synthetic: bool = Field(default=False, description="True for development fixtures, which are not evidence.")
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("schema_version")
    @classmethod
    def _version(cls, v: str) -> str:
        if v != INTEGRITY_SCHEMA_VERSION:
            raise ValueError(f"unsupported session schema {v!r}; expected {INTEGRITY_SCHEMA_VERSION}")
        return v

    @model_validator(mode="after")
    def _consistency(self) -> SessionArtifact:
        problems = []
        if any(e.session_id != self.session_id for e in self.events):
            problems.append("an event belongs to a different session")
        if any(e.challenge_id != self.challenge_id for e in self.events):
            problems.append("an event belongs to a different challenge")
        seqs = [e.seq for e in self.events]
        if seqs != sorted(seqs) or len(set(seqs)) != len(seqs):
            problems.append("event seq values must be unique and in order")
        if len({e.event_id for e in self.events}) != len(self.events):
            problems.append("duplicate event_id")
        if self.started_at and self.ended_at and self.ended_at < self.started_at:
            problems.append("ended_at precedes started_at")
        if self.data_completeness is not DataCompleteness.COMPLETE and not self.missing_observations:
            problems.append("partial or missing data must state which observations are missing")
        if self.data_completeness is DataCompleteness.MISSING and self.events:
            problems.append("data_completeness 'missing' but events are present")
        if any(p.layer is not EvidenceLayer.PLATFORM_OBSERVABLE for p in self.provenance):
            problems.append("a session artifact cannot cite research-oracle provenance")
        if problems:
            raise ValueError("; ".join(problems))
        return self


class DetectorEvent(BaseModel):
    """An observable event as a detector sees it: relative time, no provenance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: str
    seq: int
    t_offset_ms: float | None
    event_type: EventType
    metadata: dict[str, MetadataValue]


class DetectorView(BaseModel):
    """Everything a detector may see. ``extra='forbid'``: labels cannot be added later by accident."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = INTEGRITY_SCHEMA_VERSION
    session_id: str
    challenge_id: str
    completion_status: CompletionStatus
    data_completeness: DataCompleteness
    missing_observations: tuple[str, ...]
    events: tuple[DetectorEvent, ...]


def detector_view(session: SessionArtifact) -> DetectorView:
    timed = [e.timestamp for e in session.events if e.timestamp is not None]
    origin = min(timed) if timed else None

    def offset(e: ObservableEvent) -> float | None:
        if e.timestamp is not None and origin is not None:
            return round((e.timestamp - origin).total_seconds() * 1000, 3)
        value = e.metadata.get("t_offset_ms")
        return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None

    return DetectorView(
        session_id=session.session_id, challenge_id=session.challenge_id,
        completion_status=session.completion_status, data_completeness=session.data_completeness,
        missing_observations=session.missing_observations,
        events=tuple(DetectorEvent(event_id=e.event_id, seq=e.seq, t_offset_ms=offset(e), event_type=e.event_type,
                                   metadata={k: v for k, v in e.metadata.items() if k != "t_offset_ms"})
                     for e in session.events))


def parse_session(data: Any) -> SessionArtifact:
    return SessionArtifact.model_validate(data)


def load_session(path: Path) -> SessionArtifact:
    return parse_session(load_json(path))
