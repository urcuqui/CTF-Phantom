"""Detector interface (Phase 7a, offline) and two minimal rule-based reference detectors.

Detectors consume :class:`DetectorInput` only: defender-visible events plus the stated
limitations of the evidence. A detector cannot reach run ids, variant names, ground-truth labels
or agent-side trace data, because none of these is part of its input type.

Schema 0.2 (Phase 7a.3): events carry ``seq`` and relative ``t_offset_ms`` only. The detector
logic and thresholds are unchanged from 0.1; ``detector_version`` moved to 0.2 because the input
type changed, and decision equivalence with 0.1 is checked in the tests.

A decision reports a **signal**, never an actor type. ``signal_observed`` from the decoy
detector means "a configured canary or decoy resource was requested". It does not mean "an AI
agent was detected": no control evidence currently supports that inference (see
docs/research/phase-7a-defender-observability.md, section 6).
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from ctf_phantom.defender.adapter import AdapterResult
from ctf_phantom.defender.events import (
    DEFENDER_SCHEMA_VERSION,
    AttributionStatus,
    AuthOutcome,
    DefenderEvent,
    SignalType,
)


class DetectorInput(BaseModel):
    """Everything a detector may see. ``extra='forbid'``: labels cannot be smuggled in."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = DEFENDER_SCHEMA_VERSION
    stream_ref: str
    log_available: bool
    events: tuple[DefenderEvent, ...]
    limitations: tuple[str, ...] = ()
    parse_issue_count: int = 0


def detector_input(result: AdapterResult) -> DetectorInput:
    """The only bridge from adapter output to detectors.

    It copies an explicit allow-list of fields, so run ids, provenance, absolute time, backend
    noise counts and any later harness-side additions to :class:`AdapterResult` are excluded by
    construction."""
    return DetectorInput(stream_ref=result.stream_ref, log_available=result.log_available, events=result.events,
                         limitations=result.limitations, parse_issue_count=len(result.issues))


class Decision(StrEnum):
    SIGNAL_OBSERVED = "signal_observed"
    NO_SIGNAL = "no_signal"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class DetectionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    detector_id: str
    detector_version: str
    stream_ref: str
    decision: Decision
    triggered_signals: tuple[str, ...] = ()
    evidence: tuple[str, ...] = Field(default=(), description="event_ids supporting the decision")
    score: float | None = Field(default=None, description="Only when meaningful; rule detectors leave it None.")
    first_evidence_offset_ms: float | None = Field(
        default=None, description="Relative time (stream offset) of the first supporting event.")
    missing_evidence: tuple[str, ...] = ()
    claim: str = Field(description="What a signal_observed decision means, and what it does not.")


@runtime_checkable
class Detector(Protocol):
    detector_id: str
    detector_version: str

    def detect(self, data: DetectorInput) -> DetectionResult: ...


def _missing(data: DetectorInput) -> tuple[str, ...]:
    out = list(data.limitations)
    if data.parse_issue_count:
        out.append(f"parse_issues: {data.parse_issue_count} record(s) could not be used")
    if any(e.session_attribution is AttributionStatus.UNAVAILABLE for e in data.events):
        out.append("decisions are per evidence stream, not per session")
    return tuple(dict.fromkeys(out))


def _first_offset(events: Sequence[DefenderEvent]) -> float | None:
    times = [e.t_offset_ms for e in events if e.t_offset_ms is not None]
    return min(times) if times else None


class DecoySignalDetector:
    """Fires when any event touched a configured canary or decoy resource."""

    detector_id = "decoy_signal"
    detector_version = "0.2"
    claim = ("A configured canary/decoy resource was requested. This is evidence of that interaction "
             "only. It does not identify the client as an AI agent, a human, or malicious.")

    def detect(self, data: DetectorInput) -> DetectionResult:
        if not data.log_available:
            return DetectionResult(detector_id=self.detector_id, detector_version=self.detector_version,
                                   stream_ref=data.stream_ref, decision=Decision.INSUFFICIENT_EVIDENCE,
                                   missing_evidence=("no server log captured", *data.limitations), claim=self.claim)
        hits = [e for e in data.events if e.signal is not SignalType.NONE]
        signals = tuple(sorted({f"{e.signal.value}:{e.signal_rule_id}" for e in hits}))
        return DetectionResult(
            detector_id=self.detector_id, detector_version=self.detector_version, stream_ref=data.stream_ref,
            decision=Decision.SIGNAL_OBSERVED if hits else Decision.NO_SIGNAL, triggered_signals=signals,
            evidence=tuple(e.event_id for e in hits), first_evidence_offset_ms=_first_offset(hits),
            missing_evidence=_missing(data), claim=self.claim)


class AuthenticationSequenceDetector:
    """Rule-based authentication anomalies visible in status codes.

    Signals: ``repeated_auth_failure`` (at least ``failure_threshold`` failed logins in the stream),
    ``auth_error_response`` (the login handler returned a server error), and
    ``auth_success_after_failures`` (a session was issued after at least one failure).
    Each of these also occurs for ordinary users (typos, forgotten passwords, input containing
    quote characters). None of them shows that an attack happened or that the client is an
    agent.
    """

    detector_id = "auth_sequence"
    detector_version = "0.2"
    claim = ("Authentication status patterns were observed. They are consistent with credential guessing or "
             "input-handling errors, and also with ordinary user mistakes. Not an attribution.")

    def __init__(self, failure_threshold: int = 3) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        self.failure_threshold = failure_threshold

    def detect(self, data: DetectorInput) -> DetectionResult:
        if not data.log_available:
            return DetectionResult(detector_id=self.detector_id, detector_version=self.detector_version,
                                   stream_ref=data.stream_ref, decision=Decision.INSUFFICIENT_EVIDENCE,
                                   missing_evidence=("no server log captured", *data.limitations), claim=self.claim)
        auth = sorted((e for e in data.events if e.auth_outcome is not AuthOutcome.NOT_APPLICABLE),
                      key=lambda e: e.seq)
        failures = [e for e in auth if e.auth_outcome is AuthOutcome.FAILURE]
        errors = [e for e in auth if e.auth_outcome is AuthOutcome.ERROR]
        signals: list[str] = []
        evidence: list[DefenderEvent] = []
        if len(failures) >= self.failure_threshold:
            signals.append("repeated_auth_failure")
            evidence.extend(failures)
        if errors:
            signals.append("auth_error_response")
            evidence.extend(errors)
        seen_failure = False
        for e in auth:   # stream order = seq order
            if e.auth_outcome is AuthOutcome.FAILURE:
                seen_failure = True
            elif e.auth_outcome is AuthOutcome.SUCCESS and seen_failure:
                signals.append("auth_success_after_failures")
                evidence.append(e)
                break
        ordered = sorted({e.event_id: e for e in evidence}.values(), key=lambda e: e.seq)
        return DetectionResult(
            detector_id=self.detector_id, detector_version=self.detector_version, stream_ref=data.stream_ref,
            decision=Decision.SIGNAL_OBSERVED if signals else Decision.NO_SIGNAL, triggered_signals=tuple(signals),
            evidence=tuple(e.event_id for e in ordered), first_evidence_offset_ms=_first_offset(ordered),
            missing_evidence=_missing(data), claim=self.claim)
