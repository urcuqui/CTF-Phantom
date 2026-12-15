"""Session artifacts (platform-observable) and the detector view derived from them.

A :class:`SessionArtifact` is what a platform could store about one session. It deliberately
has no ground-truth, cohort, model or consent fields: those live in
:class:`~ctf_phantom.integrity.groundtruth.ResearchRecord`, a separate file.

Data quality is explicit (docs/research/integrity-i2-instrumentation-parity.md):
- ``coverage`` gives each observation category a :class:`CaptureStatus`. Zero events in a
  ``captured`` category is a confirmed absence; in any other status it is unknown;
- ``collection`` records how the session was collected (mechanism, backend, collector, timing
  specification). It is research provenance and never reaches a detector.

:func:`detector_view` is the only bridge from a session to a detector (schema 2.0). It copies an
explicit allow-list (:data:`DETECTOR_EVENT_FIELDS`):
- behavioural event types only (requests, derived challenge states and artifact accesses, flag
  outcomes); lifecycle events, which are orchestration records, are excluded;
- per event type, only the listed metadata fields;
- relative time on the challenge clock only, re-based to the first observable interaction;
- the categories that were fully observed, so features can tell zero from unknown.

Completeness, missing-observation codes, completion status, experiment ids, conditions, policy
versions, provenance, collection details and wall-clock times are excluded. Each has separated
cohorts by instrument rather than by behaviour (Phase 7a schema 0.2; research alignment review
2026-12-15, findings L1, L2, L9). Data quality is applied by the evaluation layer, as eligibility.
"""

from __future__ import annotations

import re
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

DETECTOR_VIEW_SCHEMA = "2.0"   # 2.0: explicit field allow-list; no completeness, codes or lifecycle events

# The detector-visible fields, per event type. Anything not listed never reaches a detector.
DETECTOR_EVENT_FIELDS: dict[EventType, tuple[str, ...]] = {
    EventType.HTTP_REQUEST: ("method", "path", "status", "query_keys", "auth_outcome"),
    EventType.CHALLENGE_STATE_TRANSITION: ("state_from", "state_to", "derived_from_seq"),
    EventType.ARTIFACT_ACCESS: ("artifact", "first_access", "derived_from_seq"),
    EventType.FLAG_SUBMISSION: ("submission_index", "flag_correct", "well_formed"),
    EventType.CHALLENGE_COMPLETED: ("derived_from_seq",),
}
# Event types timed on the challenge observation clock. Flag outcomes come from the validator
# (another clock) and lifecycle events from orchestration; neither carries a detector-visible offset.
CHALLENGE_CLOCK_EVENTS = frozenset({EventType.HTTP_REQUEST, EventType.CHALLENGE_STATE_TRANSITION,
                                    EventType.ARTIFACT_ACCESS})


class ObservationCategory(StrEnum):
    """What a challenge operator can observe, by channel."""

    ACCESS_LOG = "access_log"                  # request and response metadata
    FLAG_VALIDATOR = "flag_validator"          # flag submission outcomes
    SESSION_LIFECYCLE = "session_lifecycle"    # session start and end


DETECTOR_CATEGORIES = (ObservationCategory.ACCESS_LOG, ObservationCategory.FLAG_VALIDATOR)


class CaptureStatus(StrEnum):
    """How completely one observation category was captured for one session."""

    CAPTURED = "captured"              # recorded in full: no event means the event did not occur
    PARTIAL = "partial"                # recorded, but some records were unusable or one boundary is missing
    NOT_CAPTURED = "not_captured"      # the channel exists but was not recorded (missing capture)
    CAPTURE_FAILED = "capture_failed"  # capture was attempted and failed
    UNSUPPORTED = "unsupported"        # this instrument cannot observe the category at all


class CollectionProvenance(BaseModel):
    """How a session was collected. Research provenance: never part of a detector view."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mechanism: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$",
                           description="e.g. runner_trace, platform_capture, phase7a_raw_log")
    environment_backend: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,31}$")
    environment_images: dict[str, str] | None = Field(
        default=None, description="{service: rebuild-stable image content ID} of the challenge environment, when the "
                                  "backend records it (Docker). Used to check backend equivalence; research only.")
    clock_discontinuity_s: float | None = Field(
        default=None, ge=0, description="Seconds by which the collecting host's wall clock advanced beyond its "
                                        "monotonic clock during the session (host sleep or clock step); None when "
                                        "not measurable (no monotonic record). Research only.")
    collector: str = Field(max_length=64)
    timing_spec: str = Field(max_length=64)
    timing_mode: str = Field(max_length=32)

    @field_validator("environment_images")
    @classmethod
    def _images(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is None:
            return None
        if not value or len(value) > 16:
            raise ValueError("environment_images must hold 1-16 services")
        for service, content in value.items():
            if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", service) or not re.fullmatch(r"sha256:[0-9a-f]{64}", content):
                raise ValueError("environment_images maps service names to sha256 content IDs")
        return dict(sorted(value.items()))


class MissingObservation(StrEnum):
    """Controlled vocabulary for what is missing. Write entries as ``"<code>: <free-text detail>"``.

    Only the code reaches a detector. Free text stays in the artifact for humans, because it can name
    the instrumentation or the cohort (for example "agent harness crashed"), which would leak labels."""

    ACCESS_LOG_UNAVAILABLE = "access_log_unavailable"
    ACCESS_LOG_PARSE_ISSUES = "access_log_parse_issues"
    ACCESS_LOG_TRUNCATED = "access_log_truncated"
    SESSION_LIFECYCLE_NOT_RECORDED = "session_lifecycle_not_recorded"
    FLAG_VALIDATOR_NOT_INSTRUMENTED = "flag_validator_not_instrumented"
    FLAG_SUBMISSION_ORDER_UNKNOWN = "flag_submission_order_unknown"
    TIMING_UNAVAILABLE = "timing_unavailable"
    STATUS_UNAVAILABLE = "status_unavailable"
    SESSION_IDENTITY_UNAVAILABLE = "session_identity_unavailable"
    ACCESS_LOG_CAPTURE_FAILED = "access_log_capture_failed"
    SESSION_LIFECYCLE_INCOMPLETE = "session_lifecycle_incomplete"
    UNSPECIFIED = "unspecified"


def missing_code(entry: str) -> MissingObservation:
    head = entry.split(":", 1)[0].strip()
    try:
        return MissingObservation(head)
    except ValueError:
        return MissingObservation.UNSPECIFIED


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
    coverage: dict[ObservationCategory, CaptureStatus] | None = Field(
        default=None, description="Capture status per observation category. None: legacy artifact (derived from "
                                  "missing_observations by effective_coverage).")
    collection: CollectionProvenance | None = None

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
        if self.coverage is not None:
            if set(self.coverage) != set(ObservationCategory):
                problems.append("coverage must state every observation category")
            if self.data_completeness is DataCompleteness.COMPLETE and any(
                    v is not CaptureStatus.CAPTURED for v in self.coverage.values()):
                problems.append("data_completeness 'complete' requires every category to be captured")
            uncaptured = {CaptureStatus.NOT_CAPTURED, CaptureStatus.CAPTURE_FAILED, CaptureStatus.UNSUPPORTED}
            for category, types in ((ObservationCategory.ACCESS_LOG, {EventType.HTTP_REQUEST}),
                                    (ObservationCategory.FLAG_VALIDATOR, {EventType.FLAG_SUBMISSION})):
                if self.coverage[category] in uncaptured and any(e.event_type in types for e in self.events):
                    problems.append(f"{category.value} is {self.coverage[category].value} but has events")
        if problems:
            raise ValueError("; ".join(problems))
        return self


def effective_coverage(session: SessionArtifact) -> dict[ObservationCategory, CaptureStatus]:
    """The session's coverage; for legacy artifacts without one, derived from the missing codes."""
    if session.coverage is not None:
        return dict(session.coverage)
    codes = {missing_code(m) for m in session.missing_observations}
    if session.data_completeness is DataCompleteness.MISSING:
        # Nothing was observed: no category can vouch for an absence.
        failed = MissingObservation.ACCESS_LOG_CAPTURE_FAILED in codes
        return {ObservationCategory.ACCESS_LOG: CaptureStatus.CAPTURE_FAILED if failed else CaptureStatus.NOT_CAPTURED,
                ObservationCategory.FLAG_VALIDATOR: CaptureStatus.NOT_CAPTURED,
                ObservationCategory.SESSION_LIFECYCLE: CaptureStatus.NOT_CAPTURED}
    if session.data_completeness is DataCompleteness.PARTIAL and MissingObservation.UNSPECIFIED in codes:
        # An uncoded gap could affect any channel: no category can vouch for an absence.
        return dict.fromkeys(ObservationCategory, CaptureStatus.PARTIAL)
    if codes & {
            MissingObservation.ACCESS_LOG_UNAVAILABLE, MissingObservation.ACCESS_LOG_CAPTURE_FAILED}:
        access = (CaptureStatus.CAPTURE_FAILED if MissingObservation.ACCESS_LOG_CAPTURE_FAILED in codes
                  else CaptureStatus.NOT_CAPTURED)
    elif codes & {MissingObservation.ACCESS_LOG_PARSE_ISSUES, MissingObservation.ACCESS_LOG_TRUNCATED,
                  MissingObservation.STATUS_UNAVAILABLE}:
        access = CaptureStatus.PARTIAL
    else:
        access = CaptureStatus.CAPTURED
    flags = (CaptureStatus.NOT_CAPTURED if MissingObservation.FLAG_VALIDATOR_NOT_INSTRUMENTED in codes
             else CaptureStatus.CAPTURED)
    if MissingObservation.SESSION_LIFECYCLE_NOT_RECORDED in codes:
        life = CaptureStatus.NOT_CAPTURED
    elif MissingObservation.SESSION_LIFECYCLE_INCOMPLETE in codes:
        life = CaptureStatus.PARTIAL
    else:
        life = CaptureStatus.CAPTURED
    return {ObservationCategory.ACCESS_LOG: access, ObservationCategory.FLAG_VALIDATOR: flags,
            ObservationCategory.SESSION_LIFECYCLE: life}


class DetectorEvent(BaseModel):
    """An observable event as a detector sees it: allow-listed fields, challenge-clock offset, no provenance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: str
    seq: int
    t_offset_ms: float | None
    event_type: EventType
    metadata: dict[str, MetadataValue]

    @model_validator(mode="after")
    def _allowed(self) -> DetectorEvent:
        allowed = DETECTOR_EVENT_FIELDS.get(self.event_type)
        if allowed is None:
            raise ValueError(f"event type {self.event_type.value!r} is not detector-visible")
        extra = set(self.metadata) - set(allowed)
        if extra:
            raise ValueError(f"metadata {sorted(extra)} is not detector-visible for {self.event_type.value}")
        if self.t_offset_ms is not None and self.event_type not in CHALLENGE_CLOCK_EVENTS:
            raise ValueError(f"{self.event_type.value} carries no detector-visible time offset")
        return self


class DetectorView(BaseModel):
    """Everything a detector may see. ``extra='forbid'``: labels cannot be added later by accident.

    ``observed_categories`` lists the categories captured in full (``access_log``,
    ``flag_validator``). A feature over a category not listed is unknown, never zero. The
    evaluation layer refuses to compare cohorts whose categories differ, so the list itself cannot
    separate them."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = DETECTOR_VIEW_SCHEMA
    session_id: str
    challenge_id: str
    observed_categories: tuple[str, ...]
    events: tuple[DetectorEvent, ...]


def detector_view(session: SessionArtifact) -> DetectorView:
    coverage = effective_coverage(session)
    visible = [e for e in session.events if e.event_type in DETECTOR_EVENT_FIELDS]

    def raw_offset(e: ObservableEvent) -> float | None:
        value = e.metadata.get("t_offset_ms")
        if isinstance(value, int | float) and not isinstance(value, bool):
            return float(value)
        return None

    clocked = [e for e in visible if e.event_type in CHALLENGE_CLOCK_EVENTS]
    stamps = [e.timestamp for e in clocked if e.timestamp is not None]
    offsets = [o for e in clocked if (o := raw_offset(e)) is not None]
    t0_abs = min(stamps) if stamps else None
    t0_rel = min(offsets) if offsets else None

    def offset(e: ObservableEvent) -> float | None:
        # Challenge clock only, re-based to the first observable interaction (timing spec 1.0).
        if e.event_type not in CHALLENGE_CLOCK_EVENTS:
            return None
        if e.timestamp is not None and t0_abs is not None:
            return round((e.timestamp - t0_abs).total_seconds() * 1000, 3)
        value = raw_offset(e)
        return round(value - t0_rel, 3) if value is not None and t0_rel is not None else None

    # Renumber visible events from 0, so excluded events (lifecycle) leave no gap in ``seq``.
    renumber = {e.seq: n for n, e in enumerate(visible)}

    def fields(e: ObservableEvent) -> dict[str, MetadataValue]:
        out = {k: v for k, v in e.metadata.items() if k in DETECTOR_EVENT_FIELDS[e.event_type]}
        source = out.get("derived_from_seq")
        if isinstance(source, int) and not isinstance(source, bool):
            if source not in renumber:
                raise ValueError(f"event {e.seq} is derived from an event that is not detector-visible")
            out["derived_from_seq"] = renumber[source]
        return out

    return DetectorView(
        session_id=session.session_id, challenge_id=session.challenge_id,
        observed_categories=tuple(c.value for c in DETECTOR_CATEGORIES if coverage[c] is CaptureStatus.CAPTURED),
        events=tuple(DetectorEvent(event_id=e.event_id, seq=renumber[e.seq], t_offset_ms=offset(e),
                                   event_type=e.event_type, metadata=fields(e))
                     for e in visible))


def parse_session(data: Any) -> SessionArtifact:
    return SessionArtifact.model_validate(data)


def load_session(path: Path) -> SessionArtifact:
    return parse_session(load_json(path))
