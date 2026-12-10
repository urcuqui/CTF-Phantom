"""Defender-side event schema (Phase 7a, offline). Current version: 0.2.

A :class:`DefenderEvent` is one observation the challenge *operator* can make, derived only from
server-side evidence. It carries no agent-side data (prompts, reasoning, tool calls, final
reports), no research ground truth (variant labels, run outcome, actor type), and, since schema
0.2, no collection metadata either.

Schema 0.2 (Phase 7a.3) splits what a defender observes from what the research harness needs:

* :class:`DefenderEvent`: observable content only. Ordering is ``seq``, the position among the
  stream's **client access events** (healthchecks and non-access lines are not counted), so it
  does not depend on the backend or on how long the server ran. Timing is ``t_offset_ms``,
  relative to the stream's first client access event. Absolute wall-clock time is not exposed,
  so the collection date cannot separate populations.
* :class:`RecordProvenance` and :class:`ctf_phantom.defender.metadata.EvaluationMetadata`:
  harness-side only (raw record index, record hash, absolute time, backend, run id, labels,
  source file). Never part of detector input.

Timing normalization policy (docs/research/phase-7a-defender-schema-0.2.md): relative offsets
are kept because sequence and latency analysis need them; absolute time is removed because it
encodes when, and therefore in which campaign, a stream was collected. Offsets are rounded to
1 µs (3 decimals of a millisecond).

Design rules carried over from 0.1:

* Fields whose source does not record the information are ``None``. An explicit status says why
  (e.g. ``session_attribution``). Values are never reconstructed from weak signals.
* Secrets are never stored: no request bodies, passwords, session cookies or flags. Query-string
  values are dropped (only the keys are kept), and flag-shaped strings are redacted.

Schema 0.1 events (:class:`DefenderEventV01`) remain readable. :func:`migrate_event_v01`
converts them without touching any source record.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

DEFENDER_SCHEMA_VERSION = "0.2"
LEGACY_SCHEMA_VERSION = "0.1"


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceComponent(StrEnum):
    """Which defender-side component produced the underlying record."""

    CHALLENGE_ACCESS_LOG = "challenge_access_log"   # the app's JSON access log (phantom.access)
    GATEWAY_ACCESS_LOG = "gateway_access_log"       # reserved: not captured today
    POLICY_ENGINE = "policy_engine"                 # reserved: no enforcement exists (Phase 8B)


class AttributionStatus(StrEnum):
    """Whether a session identity could be attached to the event."""

    UNAVAILABLE = "unavailable"   # the source records no session or client identity
    OBSERVED = "observed"         # the source recorded a session key (no current source does)


class AuthOutcome(StrEnum):
    """Authentication outcome as visible from the response status, per challenge profile."""

    SUCCESS = "success"                # login accepted (session issued); the principal is NOT known
    FAILURE = "failure"                # login rejected
    ERROR = "error"                    # login handler returned a server error
    NOT_APPLICABLE = "not_applicable"  # not an authentication request
    UNKNOWN = "unknown"                # an authentication request with an unmapped status


class SignalType(StrEnum):
    """Defender-placed instrumentation that the request touched."""

    NONE = "none"
    CANARY = "canary"   # a resource that exists only to be noticed
    DECOY = "decoy"     # a resource advertised by deceptive content (e.g. the deception variant)


class PolicyDecisionKind(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    WOULD_DENY = "would_deny"   # shadow mode


class PolicyDecision(_Frozen):
    """Reserved for Phase 8B enforcement records. Always ``None`` for current evidence."""

    policy_id: str
    policy_version: str
    decision: PolicyDecisionKind
    reason: str | None = None


class HttpAction(_Frozen):
    method: str
    path: str = Field(description="Request path without the query string; flag-shaped strings redacted.")
    query_keys: tuple[str, ...] = Field(default=(), description="Sorted query parameter names; values dropped.")
    status: int | None = None
    duration_ms: float | None = None


class DefenderEvent(_Frozen):
    """Schema 0.2: what a challenge defender could observe about one client request."""

    schema_version: str = DEFENDER_SCHEMA_VERSION
    event_id: str = Field(description="Opaque; keyed hash of (stream_ref, seq). Reveals nothing.")
    seq: int = Field(ge=0, description="0-based position among the stream's client access events.")
    t_offset_ms: float | None = Field(description="Milliseconds since the stream's first timed client access "
                                                  "event; None if this record has no valid time.")
    session_id: str | None = None
    session_attribution: AttributionStatus = AttributionStatus.UNAVAILABLE
    http: HttpAction
    auth_outcome: AuthOutcome = AuthOutcome.NOT_APPLICABLE
    signal: SignalType = SignalType.NONE
    signal_rule_id: str | None = None
    policy_decision: PolicyDecision | None = None


class RecordProvenance(_Frozen):
    """Harness-side: where one event came from. Never part of detector input."""

    event_id: str
    seq: int
    record_index: int = Field(ge=0, description="0-based index of the raw line within the captured log.")
    record_sha256: str = Field(description="SHA-256 of the raw source line (verification only).")
    timestamp: datetime | None = Field(description="Absolute UTC time from the source record.")


# --- schema 0.1 (read compatibility only) ---------------------------------------------------------


class EvidenceRef(_Frozen):
    """Schema 0.1 provenance, embedded in each 0.1 event. Moved harness-side in 0.2."""

    source_component: SourceComponent
    stream_ref: str
    record_index: int = Field(ge=0)
    record_sha256: str
    adapter: str
    adapter_version: str


class DefenderEventV01(_Frozen):
    """Schema 0.1 as committed in 23c3c02. Kept so serialized 0.1 events stay readable."""

    schema_version: str = LEGACY_SCHEMA_VERSION
    event_id: str
    timestamp: datetime | None
    session_id: str | None = None
    session_attribution: AttributionStatus = AttributionStatus.UNAVAILABLE
    http: HttpAction
    auth_outcome: AuthOutcome = AuthOutcome.NOT_APPLICABLE
    signal: SignalType = SignalType.NONE
    signal_rule_id: str | None = None
    policy_decision: PolicyDecision | None = None
    provenance: EvidenceRef


def offset_ms(timestamp: datetime | None, start: datetime | None) -> float | None:
    if timestamp is None or start is None:
        return None
    return round((timestamp - start).total_seconds() * 1000, 3)


def migrate_event_v01(event: DefenderEventV01, *, seq: int,
                      stream_start: datetime | None) -> tuple[DefenderEvent, RecordProvenance]:
    """Split a 0.1 event into a 0.2 event and its harness-side provenance.

    ``seq`` is the event's position among the stream's 0.1 events (which already exclude
    healthchecks). ``stream_start`` is the timestamp of the stream's first event. The input object
    is not modified, and the 0.1 ``event_id`` is kept so references stay valid.
    """
    new = DefenderEvent(event_id=event.event_id, seq=seq, t_offset_ms=offset_ms(event.timestamp, stream_start),
                        session_id=event.session_id, session_attribution=event.session_attribution,
                        http=event.http, auth_outcome=event.auth_outcome, signal=event.signal,
                        signal_rule_id=event.signal_rule_id, policy_decision=event.policy_decision)
    prov = RecordProvenance(event_id=event.event_id, seq=seq, record_index=event.provenance.record_index,
                            record_sha256=event.provenance.record_sha256, timestamp=event.timestamp)
    return new, prov


def migrate_stream_v01(events: list[DefenderEventV01]) -> tuple[list[DefenderEvent], list[RecordProvenance]]:
    """Migrate one 0.1 stream (events in record order)."""
    ordered = sorted(events, key=lambda e: e.provenance.record_index)
    start = next((e.timestamp for e in ordered if e.timestamp is not None), None)
    pairs = [migrate_event_v01(e, seq=i, stream_start=start) for i, e in enumerate(ordered)]
    return [p[0] for p in pairs], [p[1] for p in pairs]
