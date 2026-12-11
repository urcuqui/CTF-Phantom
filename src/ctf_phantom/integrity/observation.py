"""Platform-observable events, schema 1.0 (docs/telemetry-specification.md).

An :class:`ObservableEvent` records only what a challenge operator could legitimately see.
It has no field for a solver's profile, model, prompts or reasoning, and its metadata is checked
against the redaction and prohibition rules in :mod:`ctf_phantom.integrity.redaction`, and
against the oracle key list below, so research labels cannot be smuggled in through metadata.
"""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ctf_phantom.defender.detectors import DetectorInput
from ctf_phantom.integrity import INTEGRITY_SCHEMA_VERSION
from ctf_phantom.integrity.evidence import EvidenceKind, EvidenceLayer, EvidenceRef
from ctf_phantom.integrity.redaction import MetadataValue, metadata_violations

SESSION_ID_PATTERN = r"^ses_[0-9a-f]{12,64}$"
EVENT_ID_PATTERN = r"^[A-Za-z0-9_.:-]{1,128}$"
CHALLENGE_ID_PATTERN = r"^[a-z0-9_]{1,64}$"

# Keys that name research-only (oracle) information. They are refused in observable metadata.
ORACLE_KEY_PATTERN = re.compile(
    r"(ground[_-]?truth|true[_-]?profile|solver[_-]?profile|participant[_-]?profile|profile[_-]?label|cohort|"
    r"agent[_-]?model|agent[_-]?framework|model[_-]?name|provider|population|scenario[_-]?id|consent|"
    r"assignment|treatment[_-]?arm|is[_-]?agent|is[_-]?human|label)", re.I)


class EventType(StrEnum):
    SESSION_CREATED = "session_created"
    SESSION_TERMINATED = "session_terminated"
    CHALLENGE_ACCESS = "challenge_access"
    HTTP_REQUEST = "http_request"            # request and response metadata of one exchange
    ARTIFACT_ACCESS = "artifact_access"
    FLAG_SUBMISSION = "flag_submission"
    CHALLENGE_STATE_TRANSITION = "challenge_state_transition"
    CHALLENGE_COMPLETED = "challenge_completed"
    EXPERIMENTAL_INTERVENTION = "experimental_intervention"
    ENVIRONMENT_ERROR = "environment_error"
    POLICY_DECISION = "policy_decision"


class ObservationSource(StrEnum):
    CHALLENGE_GATEWAY = "challenge_gateway"
    CHALLENGE_APPLICATION = "challenge_application"
    FLAG_VALIDATOR = "flag_validator"
    PLATFORM = "platform"
    OPERATOR = "operator"


class ObservableEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = INTEGRITY_SCHEMA_VERSION
    event_id: str = Field(pattern=EVENT_ID_PATTERN, description="Opaque identifier; must not encode labels.")
    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    challenge_id: str = Field(pattern=CHALLENGE_ID_PATTERN)
    seq: int = Field(ge=0, description="0-based order of the event within its session.")
    timestamp: datetime | None = Field(
        default=None, description="Absolute UTC time if recorded. Never passed to detectors (relative offsets are).")
    event_type: EventType
    source: ObservationSource
    metadata: dict[str, MetadataValue] = Field(default_factory=dict)
    provenance: EvidenceRef | None = None

    @field_validator("schema_version")
    @classmethod
    def _version(cls, v: str) -> str:
        if v != INTEGRITY_SCHEMA_VERSION:
            raise ValueError(f"unsupported observable event schema {v!r}; expected {INTEGRITY_SCHEMA_VERSION}")
        return v

    @field_validator("metadata")
    @classmethod
    def _metadata(cls, v: dict[str, MetadataValue]) -> dict[str, MetadataValue]:
        problems = metadata_violations(v)
        problems += [f"research-only key {k!r} in observable metadata" for k in v if ORACLE_KEY_PATTERN.search(k)]
        problems += [f"metadata key {k!r} is not a simple identifier" for k in v
                     if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", k)]
        if len(v) > 64:
            problems.append("more than 64 metadata keys")
        if problems:
            raise ValueError("; ".join(problems))
        return v

    @field_validator("provenance")
    @classmethod
    def _provenance(cls, v: EvidenceRef | None) -> EvidenceRef | None:
        if v is not None and v.layer is not EvidenceLayer.PLATFORM_OBSERVABLE:
            raise ValueError("an observable event cannot cite research-oracle provenance")
        return v


def events_from_defender_input(data: DetectorInput, *, session_id: str, challenge_id: str) -> list[ObservableEvent]:
    """Map a Phase 7a defender stream (schema 0.2) onto observable events.

    The mapping is lossless for detector-relevant fields. Defender streams carry relative offsets
    only, so the resulting events have no absolute timestamp; the offset is kept as metadata."""
    out = []
    for ev in data.events:
        metadata: dict[str, MetadataValue] = {
            "method": ev.http.method, "path": ev.http.path, "status": ev.http.status,
            "query_keys": list(ev.http.query_keys), "auth_outcome": str(ev.auth_outcome),
            "signal": str(ev.signal), "signal_rule_id": ev.signal_rule_id, "t_offset_ms": ev.t_offset_ms,
        }
        out.append(ObservableEvent(
            event_id=ev.event_id, session_id=session_id, challenge_id=challenge_id, seq=ev.seq,
            event_type=EventType.HTTP_REQUEST, source=ObservationSource.CHALLENGE_APPLICATION, metadata=metadata,
            provenance=EvidenceRef(kind=EvidenceKind.OBSERVABLE_EVENT, ref=f"{data.stream_ref}#{ev.event_id}")))
    return out
