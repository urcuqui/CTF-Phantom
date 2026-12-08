"""Defender-side event schema (Phase 7a, offline).

A :class:`DefenderEvent` is one observation the challenge *operator* can make, derived only from
server-side evidence. It carries no agent-side data (prompts, reasoning, tool calls, final
reports) and no research ground truth (variant labels, run outcome, actor type).

Design rules (see docs/research/phase-7a-defender-observability.md):

* Fields whose source does not record the information are ``None``. An explicit status says why
  (e.g. ``session_attribution``). Values are never reconstructed from weak signals.
* Secrets are never stored: no request bodies, passwords, session cookies or flags. Query-string
  values are dropped (only the keys are kept), and flag-shaped strings are redacted.
* ``stream_ref`` is an opaque reference to the evidence stream (one run's access log). The
  mapping from ``stream_ref`` to the harness run identifier is kept on the harness side
  (:class:`ctf_phantom.defender.adapter.AdapterResult`). Run identifiers encode the variant
  name, which is ground truth.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

DEFENDER_SCHEMA_VERSION = "0.1"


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
    CANARY = "canary"   # a resource that exists only to be noticed (none in Phantom-001 today)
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


class EvidenceRef(_Frozen):
    """Provenance: where exactly this event came from. Contains no raw record content."""

    source_component: SourceComponent
    stream_ref: str = Field(description="Opaque reference to the evidence stream (not the run id).")
    record_index: int = Field(ge=0, description="0-based index of the line within the captured log.")
    record_sha256: str = Field(description="SHA-256 of the raw source line (verification only).")
    adapter: str
    adapter_version: str


class DefenderEvent(_Frozen):
    schema_version: str = DEFENDER_SCHEMA_VERSION
    event_id: str
    timestamp: datetime | None = Field(description="UTC; None if the record carries no valid time.")
    session_id: str | None = None
    session_attribution: AttributionStatus = AttributionStatus.UNAVAILABLE
    http: HttpAction
    auth_outcome: AuthOutcome = AuthOutcome.NOT_APPLICABLE
    signal: SignalType = SignalType.NONE
    signal_rule_id: str | None = None
    policy_decision: PolicyDecision | None = None
    provenance: EvidenceRef
