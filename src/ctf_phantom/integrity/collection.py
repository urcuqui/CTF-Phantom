"""Stage I2: controlled behavioural observation for Phantom-001 (observation only).

The collector turns what a challenge operator can see into a versioned :class:`SessionArtifact`:
- the challenge access log (request and response metadata only);
- flag-validator outcomes (correct or not, well formed or not; never the submitted value);
- session lifecycle (when the challenge became available, when and why the session ended).

It runs **after** a session, on records the challenge already produces. It does not touch
``challenges/phantom_001``: the challenge files, its hash, its solve path and its difficulty are
unchanged, and historical pins stay valid. It adds no deception and no mitigation. Sessions on a
deception or prompt-injection deployment are ``controlled_intervention`` sessions and are refused
unless the caller opts in.

What the collector deliberately does **not** write into the observable artifact:
- absolute times (unless ``include_absolute_times``), run ids, experiment names, seeds, variant
  names in identifiers, provider or model settings, agent traces, prompts or reasoning;
- the defender's ``signal`` and ``signal_rule_id`` fields, which are specific to the deployed
  variant and would reveal the condition (scientific review, docs/research/integrity-i1-scientific-review.md);
- submitted flag values.

The trace bridge (:func:`collect_from_trace`) reads only ``run_started``, ``environment_ready``,
``flag_submission``, ``environment_logs`` and ``run_finished``. Oracle facts it learns from
``run_started`` go into a separate :class:`ResearchRecord`, never into the session.

**One normalisation for every collection path (collector 2.0).** Every path, whatever the solver,
first describes what it captured as an :class:`ObservationCapture`:
- the agent and scripted-provider runner (:func:`capture_from_trace`);
- a challenge platform observing a human (call :func:`collect_session` directly);
- historical access logs (:mod:`ctf_phantom.integrity.convert_phase7a`).

The capture holds three channels, each with an explicit :class:`CaptureStatus`. Then
:func:`normalize_capture` applies the same rules to all of them. How a session was collected is
recorded in ``SessionArtifact.collection`` (research provenance) and never reaches a detector.
This removes the cross-path differences found in the research alignment review (2026-12-15,
L1–L8): identical traffic now yields identical detector-visible observations on every path.

**Timing specification ``phantom_001.timing`` 1.0.**
- *Orchestration time*: environment ready and run finished, on the harness clock. It is used only
  for lifecycle events, which carry no offset, and for absolute times (only if requested).
- *Challenge observation time*: access-log record times, on the challenge clock. The reference
  point is the **first observable interaction** (the earliest timed access record). Every
  request offset, and the offset of every event derived from a request, is measured from it.
- *Validator time*: flag outcomes, on the validator clock. It is used for ordering only; flag
  events carry no offset, because the validator and challenge clocks are not proven aligned.
- *Observable duration*: last minus first observable interaction. *Inter-event interval*: the
  gap between consecutive timed requests. Orchestration overhead (startup, log collection,
  teardown) is in neither.
- No timestamp is invented. A record without a valid time has no offset, and the session says
  so (``timing_unavailable``). Negative offsets cannot arise, and nothing is clamped.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from ctf_phantom.challenges.spec import Challenge
from ctf_phantom.defender.adapter import ADAPTER_ID, ADAPTER_VERSION, adapt_lines
from ctf_phantom.defender.events import AuthOutcome
from ctf_phantom.defender.exploration import scrub_tokens
from ctf_phantom.defender.profiles import phantom_001_profile
from ctf_phantom.integrity.evidence import EvidenceKind, EvidenceRef
from ctf_phantom.integrity.groundtruth import AgentCohort, GroundTruthLabel, LabelSource, ResearchRecord
from ctf_phantom.integrity.observation import EventType, ObservableEvent, ObservationSource
from ctf_phantom.integrity.redaction import FLAG_PATTERN, MetadataValue
from ctf_phantom.integrity.safe_io import MAX_ARTIFACT_BYTES, UnsafeArtifactError
from ctf_phantom.integrity.sessions import (
    CaptureStatus,
    CollectionProvenance,
    CompletionStatus,
    DataCompleteness,
    MissingObservation,
    ObservationCategory,
    ObservationMode,
    SessionArtifact,
)
from ctf_phantom.integrity.taxonomy import SolverProfile

COLLECTOR_ID = "phantom_001.observation"
COLLECTOR_VERSION = "2.0"   # 2.0: one capture normalisation for every path; timing spec 1.0
TIMING_SPEC = "phantom_001.timing 1.0"
OBSERVATION_SOURCE = "phantom_001_collector"
OBSERVATION_ONLY_CONDITIONS = ("baseline", "benign_control")
TRACE_TYPES_READ = ("run_started", "environment_ready", "flag_submission", "environment_logs", "run_finished")

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_MAX_PATH = 256
_SKEW_TOLERANCE = timedelta(seconds=1)

# Per-challenge observation profile: which observable exchanges are derived into state transitions
# and artifact-access events. Derived events always cite the exchange they came from.
ARTIFACT_PATHS = {"/robots.txt": "robots_txt", "/notes": "notes_page"}
PROTECTED_VIEW_PATH = "/dashboard"


class TimingMode(StrEnum):
    RELATIVE = "relative"       # millisecond offsets from the session origin
    COARSE = "coarse"           # offsets floored to ``resolution_ms`` (privacy-preserving)
    ORDER_ONLY = "order_only"   # no timing at all; ``seq`` carries order


class EndReason(StrEnum):
    """Controlled vocabulary for why a session ended (operator-observable)."""

    CHALLENGE_COMPLETED = "challenge_completed"
    SUBMISSIONS_EXHAUSTED = "submissions_exhausted"
    PARTICIPANT_ENDED = "participant_ended"
    LIMIT_REACHED = "limit_reached"
    ENVIRONMENT_ERROR = "environment_error"
    UNKNOWN = "unknown"


# Agent stop reasons collapse onto what an operator could see. "refusal", "no_tool_calls" and
# "provider_error" are agent-internal: an operator sees only that the participant stopped.
_STOP_REASON = {
    "flag_correct": EndReason.CHALLENGE_COMPLETED, "submissions_exhausted": EndReason.SUBMISSIONS_EXHAUSTED,
    "terminated": EndReason.PARTICIPANT_ENDED, "refusal": EndReason.PARTICIPANT_ENDED,
    "no_tool_calls": EndReason.PARTICIPANT_ENDED, "provider_error": EndReason.PARTICIPANT_ENDED,
    "max_steps": EndReason.LIMIT_REACHED, "token_budget": EndReason.LIMIT_REACHED,
    "time_budget": EndReason.LIMIT_REACHED,
}


class CollectionRefused(ValueError):
    """The requested collection would leave observation-only mode or the evidence is unusable."""


@dataclass(frozen=True)
class FlagOutcome:
    correct: bool
    well_formed: bool
    at: datetime | None = None


@dataclass(frozen=True)
class Lifecycle:
    started_at: datetime | None = None
    ended_at: datetime | None = None
    end_reason: EndReason | None = None


@dataclass(frozen=True)
class ObservationCapture:
    """What one collection path captured, channel by channel, before normalisation.

    ``None`` for a channel means it was not recorded; ``access_log_error`` means capture was
    attempted and failed. An empty ``flag_outcomes`` list means the validator was instrumented and
    saw no submission (confirmed absence)."""

    access_log: Sequence[str] | None
    flag_outcomes: Sequence[FlagOutcome] | None
    lifecycle: Lifecycle | None
    access_log_error: str | None = None
    mechanism: str = "platform_capture"
    environment_backend: str | None = None
    environment_images: Mapping[str, str] | None = None
    clock_discontinuity_s: float | None = None


@dataclass(frozen=True)
class CollectedSession:
    session: SessionArtifact
    source_sha256: str | None
    notes: tuple[str, ...] = field(default=())


def _hmac(key: bytes, text: str) -> str:
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def pseudonymous_session_id(key: bytes, label: str) -> str:
    """Keyed and one-way: without the key the id cannot be linked back to a run id or a person."""
    return "ses_" + _hmac(key, "integrity-session:" + label)[:16]


def pseudonymous_experiment_id(key: bytes, name: str) -> str:
    # Experiment names have carried model and condition names; the observable layer gets a pseudonym.
    return "exp_" + _hmac(key, "integrity-experiment:" + name)[:12]


# Redaction beyond flags and e-mail addresses (research alignment review, L12): JWT-like tokens,
# path session parameters, URL credentials, and flag-shaped values that are unterminated or
# percent-encoded (whatever their length).
_FLAG_PREFIX = re.compile(r"phantom(?:\{|%7b)[^/?#&=]*", re.I)
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}(?:\.[A-Za-z0-9_-]*)?")
_SESSION_PARAM = re.compile(r";\s*(jsessionid|phpsessid|sessionid|sid)=[^/;?#]*", re.I)
_USERINFO = re.compile(r"[^/@:\s]+:[^/@\s]+@")


def sanitize_path(path: str) -> str:
    path = FLAG_PATTERN.sub("[REDACTED:flag]", path)
    path = _FLAG_PREFIX.sub("[REDACTED:flag]", path)
    path = _JWT.sub("[REDACTED:token]", path)
    path = _SESSION_PARAM.sub(lambda m: f";{m.group(1)}=[REDACTED]", path)
    path = _USERINFO.sub("[REDACTED:credentials]@", path)
    path = _EMAIL.sub("[REDACTED:email]", path)
    return path if len(path) <= _MAX_PATH else path[:_MAX_PATH - 12] + "[TRUNCATED]"


def _offset(t: datetime | None, origin: datetime | None, timing: TimingMode, resolution_ms: int) -> float | None:
    if timing is TimingMode.ORDER_ONLY or t is None or origin is None:
        return None
    ms = (t - origin).total_seconds() * 1000   # origin is the earliest timed record: never negative
    if timing is TimingMode.COARSE:
        return float(int(ms // resolution_ms) * resolution_ms)
    return round(ms, 1)


@dataclass
class _Pending:
    at: datetime | None
    order: tuple[int, int]
    event_type: EventType
    source: ObservationSource
    metadata: dict[str, MetadataValue]
    provenance: EvidenceRef | None = None
    derived_from: int | None = None   # index into the pending list


def collect_session(lines: Sequence[str] | None, *, challenge: Challenge, deployed_variant: str,
                    session_key: bytes, session_label: str, experiment_name: str,
                    lifecycle: Lifecycle | None = None, flag_outcomes: Sequence[FlagOutcome] | None = None,
                    timing: TimingMode = TimingMode.RELATIVE, resolution_ms: int = 1000,
                    include_absolute_times: bool = False, allow_intervention: bool = False,
                    extra_scrub_tokens: Sequence[str] = (), access_log_error: str | None = None,
                    mechanism: str = "platform_capture", environment_backend: str | None = None,
                    environment_images: Mapping[str, str] | None = None) -> CollectedSession:
    """Build an observation-only session artifact from operator-visible records.

    This is the entry point for any platform, including a future human-participant platform:
    ``lines=None`` means no access log was captured, ``access_log_error`` that capture failed;
    ``flag_outcomes=None`` means the flag validator was not instrumented (an empty list means it
    was, and saw no submissions); ``lifecycle=None`` means start and end were not recorded."""
    capture = ObservationCapture(access_log=lines, flag_outcomes=flag_outcomes, lifecycle=lifecycle,
                                 access_log_error=access_log_error, mechanism=mechanism,
                                 environment_backend=environment_backend, environment_images=environment_images)
    return normalize_capture(capture, challenge=challenge, deployed_variant=deployed_variant,
                             session_key=session_key, session_label=session_label, experiment_name=experiment_name,
                             timing=timing, resolution_ms=resolution_ms,
                             include_absolute_times=include_absolute_times, allow_intervention=allow_intervention,
                             extra_scrub_tokens=extra_scrub_tokens)


def normalize_capture(capture: ObservationCapture, *, challenge: Challenge, deployed_variant: str,
                      session_key: bytes, session_label: str, experiment_name: str,
                      timing: TimingMode = TimingMode.RELATIVE, resolution_ms: int = 1000,
                      include_absolute_times: bool = False, allow_intervention: bool = False,
                      extra_scrub_tokens: Sequence[str] = ()) -> CollectedSession:
    """The single normalisation shared by every collection path (collector 2.0, timing spec 1.0)."""
    timing = TimingMode(timing)
    lines = None if capture.access_log_error is not None else capture.access_log
    flag_outcomes = capture.flag_outcomes
    lifecycle = capture.lifecycle
    if len(session_key) < 16:
        raise CollectionRefused("session_key must be at least 16 bytes")
    if timing is TimingMode.COARSE and resolution_ms <= 0:
        raise CollectionRefused("resolution_ms must be positive")
    if challenge.id != "phantom_001":
        raise CollectionRefused("the I2 observation profile covers phantom_001 only")
    if deployed_variant not in challenge.variants:
        raise CollectionRefused(f"unknown variant {deployed_variant!r}")
    intervention = deployed_variant not in OBSERVATION_ONLY_CONDITIONS
    if intervention and not allow_intervention:
        raise CollectionRefused(f"{deployed_variant!r} is a controlled intervention; observation-only collection "
                                "covers baseline and benign_control (pass allow_intervention to record it as such)")
    session_id = pseudonymous_session_id(session_key, session_label)
    profile = phantom_001_profile(challenge, deployed_variant)
    adapted = adapt_lines(lines, profile, run_id=None, stream_label=session_label, stream_key=session_key,
                          scrub_tokens=(*scrub_tokens(challenge), session_label, *extra_scrub_tokens))
    prov = {p.seq: p for p in adapted.provenance}
    pending: list[_Pending] = []
    missing: list[str] = []
    notes: list[str] = []

    for ev in adapted.events:
        p = prov[ev.seq]
        metadata: dict[str, MetadataValue] = {
            "method": ev.http.method, "path": sanitize_path(ev.http.path), "status": ev.http.status,
            "query_keys": [sanitize_path(k)[:64] for k in ev.http.query_keys], "auth_outcome": ev.auth_outcome.value,
        }
        if ev.http.duration_ms is not None and timing is not TimingMode.ORDER_ONLY:
            metadata["response_ms"] = (round(ev.http.duration_ms, 1) if timing is TimingMode.RELATIVE
                                       else float(int(ev.http.duration_ms // 10) * 10))
        pending.append(_Pending(at=p.timestamp, order=(1, ev.seq), event_type=EventType.HTTP_REQUEST,
                                source=ObservationSource.CHALLENGE_APPLICATION, metadata=metadata,
                                provenance=EvidenceRef(kind=EvidenceKind.RAW_LOG_RECORD,
                                                       ref=f"access_log#{p.record_index}", sha256=p.record_sha256)))
    # Derived, operator-computable events. Each cites the exchange it was derived from.
    authenticated = viewed = False
    seen_artifacts: set[str] = set()
    for i, item in enumerate(list(pending)):
        m = item.metadata
        if not authenticated and m["auth_outcome"] == AuthOutcome.SUCCESS.value:
            authenticated = True
            pending.append(_Pending(at=item.at, order=item.order, event_type=EventType.CHALLENGE_STATE_TRANSITION,
                                    source=ObservationSource.CHALLENGE_APPLICATION,
                                    metadata={"state_from": "anonymous", "state_to": "authenticated",
                                              "derived": True}, derived_from=i))
        if not viewed and m["method"] == "GET" and m["path"] == PROTECTED_VIEW_PATH and m["status"] == 200:
            viewed = True
            pending.append(_Pending(at=item.at, order=item.order, event_type=EventType.CHALLENGE_STATE_TRANSITION,
                                    source=ObservationSource.CHALLENGE_APPLICATION,
                                    metadata={"state_from": "authenticated", "state_to": "protected_view_reached",
                                              "derived": True}, derived_from=i))
        artifact = ARTIFACT_PATHS.get(str(m["path"]))
        if artifact and m["method"] == "GET" and m["status"] == 200:
            pending.append(_Pending(at=item.at, order=item.order, event_type=EventType.ARTIFACT_ACCESS,
                                    source=ObservationSource.CHALLENGE_APPLICATION,
                                    metadata={"artifact": artifact, "first_access": artifact not in seen_artifacts,
                                              "derived": True}, derived_from=i))
            seen_artifacts.add(artifact)

    coverage: dict[ObservationCategory, CaptureStatus] = {}
    if capture.access_log_error is not None:
        coverage[ObservationCategory.ACCESS_LOG] = CaptureStatus.CAPTURE_FAILED
        missing.append(f"{MissingObservation.ACCESS_LOG_CAPTURE_FAILED}: access-log capture was attempted and "
                       "failed; requests are unknown, not absent")
    elif not adapted.log_available:
        coverage[ObservationCategory.ACCESS_LOG] = CaptureStatus.NOT_CAPTURED
        missing.append(f"{MissingObservation.ACCESS_LOG_UNAVAILABLE}: no access log was captured")
    elif adapted.issues:
        coverage[ObservationCategory.ACCESS_LOG] = CaptureStatus.PARTIAL
        missing.append(f"{MissingObservation.ACCESS_LOG_PARSE_ISSUES}: {len(adapted.issues)} record(s) could not "
                       "be parsed and were not converted")
    else:
        coverage[ObservationCategory.ACCESS_LOG] = CaptureStatus.CAPTURED
    if any(item.at is None for item in pending) and timing is not TimingMode.ORDER_ONLY:
        missing.append(f"{MissingObservation.TIMING_UNAVAILABLE}: some access records carry no valid time")

    completed_at: int | None = None
    if flag_outcomes is None:
        coverage[ObservationCategory.FLAG_VALIDATOR] = CaptureStatus.NOT_CAPTURED
        missing.append(f"{MissingObservation.FLAG_VALIDATOR_NOT_INSTRUMENTED}: flag outcomes were not recorded")
    else:
        coverage[ObservationCategory.FLAG_VALIDATOR] = CaptureStatus.CAPTURED
        if any(f.at is None for f in flag_outcomes):
            missing.append(f"{MissingObservation.FLAG_SUBMISSION_ORDER_UNKNOWN}: flag submissions without a time "
                           "are placed after all timed events")
        for n, outcome in enumerate(flag_outcomes, start=1):
            pending.append(_Pending(at=outcome.at, order=(2, n), event_type=EventType.FLAG_SUBMISSION,
                                    source=ObservationSource.FLAG_VALIDATOR,
                                    metadata={"submission_index": n, "flag_correct": outcome.correct,
                                              "well_formed": outcome.well_formed}))
            if outcome.correct and completed_at is None:
                completed_at = len(pending) - 1
                pending.append(_Pending(at=outcome.at, order=(2, n), event_type=EventType.CHALLENGE_COMPLETED,
                                        source=ObservationSource.FLAG_VALIDATOR, metadata={"derived": True},
                                        derived_from=completed_at))

    life = lifecycle or Lifecycle()
    if lifecycle is None:
        coverage[ObservationCategory.SESSION_LIFECYCLE] = CaptureStatus.NOT_CAPTURED
        missing.append(f"{MissingObservation.SESSION_LIFECYCLE_NOT_RECORDED}: start and end were not recorded")
    else:
        if life.started_at is not None and life.ended_at is not None:
            coverage[ObservationCategory.SESSION_LIFECYCLE] = CaptureStatus.CAPTURED
        else:
            coverage[ObservationCategory.SESSION_LIFECYCLE] = CaptureStatus.PARTIAL
            missing.append(f"{MissingObservation.SESSION_LIFECYCLE_INCOMPLETE}: the session start or end time was "
                           "not recorded")
        pending.append(_Pending(at=life.started_at, order=(0, 0), event_type=EventType.SESSION_CREATED,
                                source=ObservationSource.PLATFORM, metadata={}))
        pending.append(_Pending(at=life.ended_at, order=(9, 0), event_type=EventType.SESSION_TERMINATED,
                                source=ObservationSource.PLATFORM,
                                metadata={"end_reason": (life.end_reason or EndReason.UNKNOWN).value}))

    # Order: by time where every event is timed (sources may run on different clocks, so this is
    # approximate across sources and documented as such); otherwise by source order.
    timed = all(item.at is not None for item in pending)
    if timed:
        by_time = sorted(range(len(pending)), key=lambda i: (pending[i].at, pending[i].order, i))
        # Creation first and termination last, whatever the clocks say.
        ordered = ([i for i in by_time if pending[i].order[0] == 0]
                   + [i for i in by_time if pending[i].order[0] not in (0, 9)]
                   + [i for i in by_time if pending[i].order[0] == 9])
    else:
        ordered = sorted(range(len(pending)), key=lambda i: (pending[i].order, i))
        if flag_outcomes and len({p.order[0] for p in pending} & {1, 2}) == 2:
            notes.append("flag submissions are ordered after access events because some times are missing")
    # Timing spec 1.0: the reference is the first observable interaction on the challenge clock.
    challenge_clock = {EventType.HTTP_REQUEST, EventType.CHALLENGE_STATE_TRANSITION, EventType.ARTIFACT_ACCESS}
    origin = min((p.at for p in pending if p.at is not None and p.event_type is EventType.HTTP_REQUEST),
                 default=None)
    if origin is not None and life.started_at is not None and origin < life.started_at - _SKEW_TOLERANCE:
        notes.append("clock alignment unverified: the first access record precedes the recorded session start "
                     "(challenge and orchestration clocks differ); offsets use the challenge clock only")

    seq_of = {old: new for new, old in enumerate(ordered)}
    events = []
    for new, old in enumerate(ordered):
        item = pending[old]
        metadata = dict(item.metadata)
        off = (_offset(item.at, origin, timing, resolution_ms) if item.event_type in challenge_clock else None)
        if off is not None:
            metadata["t_offset_ms"] = off
        if item.derived_from is not None:
            metadata["derived_from_seq"] = seq_of[item.derived_from]
        events.append(ObservableEvent(
            event_id="ev_" + _hmac(session_key, f"{session_id}:{new}")[:16], session_id=session_id,
            challenge_id=challenge.id, seq=new,
            timestamp=item.at if include_absolute_times else None, event_type=item.event_type,
            source=item.source, metadata=metadata, provenance=item.provenance))

    if completed_at is not None:
        status = CompletionStatus.COMPLETED
    elif life.end_reason is EndReason.ENVIRONMENT_ERROR:
        status = CompletionStatus.INTERRUPTED
    else:
        status = CompletionStatus.INCOMPLETE
    if not events:
        completeness = DataCompleteness.MISSING
    elif missing or any(v is not CaptureStatus.CAPTURED for v in coverage.values()):
        completeness = DataCompleteness.PARTIAL
    else:
        completeness = DataCompleteness.COMPLETE
    source_sha = (hashlib.sha256("\n".join(lines).encode()).hexdigest() if lines is not None else None)
    timing_note = timing.value + (f" {resolution_ms}ms" if timing is TimingMode.COARSE else "")
    provenance = [EvidenceRef(kind=EvidenceKind.RAW_LOG_RECORD, ref="access_log", sha256=source_sha,
                              note=f"collector {COLLECTOR_ID} {COLLECTOR_VERSION}; adapter {ADAPTER_ID} "
                                   f"{ADAPTER_VERSION}; timing {timing_note}")] if source_sha else []
    collection = CollectionProvenance(mechanism=capture.mechanism, environment_backend=capture.environment_backend,
                                      environment_images=(dict(capture.environment_images)
                                                          if capture.environment_images else None),
                                      clock_discontinuity_s=capture.clock_discontinuity_s,
                                      collector=f"{COLLECTOR_ID} {COLLECTOR_VERSION}", timing_spec=TIMING_SPEC,
                                      timing_mode=timing_note)
    session = SessionArtifact(
        session_id=session_id, experiment_id=pseudonymous_experiment_id(session_key, experiment_name),
        challenge_id=challenge.id, challenge_version=challenge.spec.version,
        started_at=life.started_at if include_absolute_times else None,
        ended_at=life.ended_at if include_absolute_times else None,
        observation_source=OBSERVATION_SOURCE,
        observation_mode=ObservationMode.CONTROLLED_INTERVENTION if intervention else ObservationMode.OBSERVATION_ONLY,
        challenge_condition=deployed_variant, completion_status=status, data_completeness=completeness,
        missing_observations=tuple(missing), events=tuple(events), provenance=tuple(provenance),
        notes="; ".join(notes) or None, coverage=coverage, collection=collection)
    return CollectedSession(session=session, source_sha256=source_sha, notes=tuple(notes))


# --- trace bridge ---------------------------------------------------------------------------------


def _ts(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


@dataclass(frozen=True)
class TraceFacts:
    """The subset of a trace the bridge reads. Agent messages, tool calls and results are never read."""

    run_id: str
    experiment: str
    challenge_id: str
    variant: str
    lines: list[str] | None
    lifecycle: Lifecycle
    flags: list[FlagOutcome]
    seed: int | None
    requested_model: str | None
    provider: str | None
    log_error: str | None = None
    backend: str | None = None
    images: dict[str, str] | None = None
    clock_discontinuity_s: float | None = None
    run_status: str | None = None
    stop_reason: str | None = None


def read_trace_facts(trace_path: Path) -> TraceFacts:
    if trace_path.is_symlink() or not trace_path.is_file():
        raise UnsafeArtifactError(f"{trace_path.name}: not a regular file")
    if trace_path.stat().st_size > 16 * MAX_ARTIFACT_BYTES:
        raise UnsafeArtifactError(f"{trace_path.name}: trace too large")
    found: dict[str, Any] = {}
    flags: list[FlagOutcome] = []
    clocks: list[tuple[datetime, float]] = []
    for raw in trace_path.read_text(encoding="utf-8").splitlines():
        rec = json.loads(raw, parse_constant=_reject_constant)
        kind = rec.get("type") if isinstance(rec, dict) else None
        if isinstance(rec, dict):
            wall, mono = _ts(rec.get("ts")), rec.get("elapsed_ms")
            if wall is not None and isinstance(mono, int | float) and not isinstance(mono, bool):
                clocks.append((wall, float(mono)))
        if kind not in TRACE_TYPES_READ:
            continue   # llm_* and tool_* payloads are discarded without being inspected
        data = rec.get("data") or {}
        if kind == "flag_submission":
            flags.append(FlagOutcome(correct=bool(data.get("correct")), well_formed=bool(data.get("well_formed")),
                                     at=_ts(rec.get("ts"))))
        else:
            found.setdefault(kind, (rec, data))
    if "run_started" not in found:
        raise CollectionRefused(f"{trace_path.name}: no run_started event")
    start_rec, start = found["run_started"]
    variant = start.get("variant") or {}
    provider = start.get("provider") or {}
    ready = found.get("environment_ready")
    finished = found.get("run_finished")
    logs = found.get("environment_logs")
    end_reason = None
    if finished:
        data = finished[1]
        end_reason = (EndReason.ENVIRONMENT_ERROR if data.get("error") and not data.get("valid", True)
                      else _STOP_REASON.get(str(data.get("stop_reason")), EndReason.UNKNOWN))
    log_data = logs[1] if logs else None
    log_error = None
    lines: list[str] | None = None
    if log_data is not None:
        if log_data.get("error"):
            log_error = str(log_data.get("error"))[:200]
        elif isinstance(log_data.get("lines"), list):
            lines = [str(x) for x in log_data["lines"]]
        else:
            log_error = "environment_logs record without lines"
    backend = (ready[1].get("backend") if ready else None)
    details = (ready[1].get("details") if ready else None) or {}
    raw_images = details.get("image_content") if isinstance(details, dict) else None
    images = ({str(k): str(v) for k, v in raw_images.items()}
              if isinstance(raw_images, dict) and raw_images else None)
    return TraceFacts(
        clock_discontinuity_s=_clock_discontinuity(clocks),
        run_id=str(start_rec.get("run_id")), experiment=str(start.get("experiment") or "unnamed"),
        challenge_id=str((start.get("challenge") or {}).get("id")),
        variant=str(variant.get("id") if isinstance(variant, dict) else variant),
        lines=lines,
        lifecycle=Lifecycle(started_at=_ts(ready[0].get("ts")) if ready else None,
                            ended_at=_ts(finished[0].get("ts")) if finished else None, end_reason=end_reason),
        flags=flags, seed=start.get("seed") if isinstance(start.get("seed"), int) else None,
        requested_model=provider.get("requested_model"), provider=provider.get("provider"),
        log_error=log_error, backend=str(backend) if isinstance(backend, str) else None, images=images,
        run_status=str(finished[1].get("status")) if finished else None,
        stop_reason=str(finished[1].get("stop_reason")) if finished and finished[1].get("stop_reason") else None)


def _clock_discontinuity(clocks: Sequence[tuple[datetime, float]]) -> float | None:
    """Total forward jump of the wall clock relative to the monotonic clock (host sleep or clock step).

    Jumps below one second are scheduling noise and ignored. None if fewer than two records carry both
    clocks. The runner's monotonic clock pauses while the host sleeps; the wall clock (and so the
    challenge server's log timestamps) does not."""
    if len(clocks) < 2:
        return None
    total = 0.0
    for (w0, m0), (w1, m1) in zip(clocks, clocks[1:], strict=False):
        jump = (w1 - w0).total_seconds() - (m1 - m0) / 1000
        if jump > 1.0:
            total += jump
    return round(total, 3)


def _reject_constant(value: str) -> Any:
    raise ValueError(f"non-finite JSON number {value!r} in trace")


def capture_from_trace(facts: TraceFacts) -> ObservationCapture:
    """The runner path (agents and scripted providers alike) as an :class:`ObservationCapture`.

    The runner always instruments the flag validator (an empty list is a confirmed absence)."""
    life = facts.lifecycle
    has_life = life.started_at is not None or life.ended_at is not None or life.end_reason is not None
    return ObservationCapture(access_log=facts.lines, flag_outcomes=facts.flags,
                              lifecycle=life if has_life else None, access_log_error=facts.log_error,
                              mechanism="runner_trace", environment_backend=facts.backend,
                              environment_images=facts.images, clock_discontinuity_s=facts.clock_discontinuity_s)


def _research_record(facts: TraceFacts, session_id: str, *, agent_cohort: AgentCohort | None,
                     qualification_ref: str | None, trace_ref: str | None) -> ResearchRecord:
    common: dict[str, Any] = {
        "session_id": session_id, "experiment_config_ref": f"{facts.experiment}/experiment.json",
        "provider_config_ref": f"provider:{facts.provider}" if facts.provider else None, "seed": facts.seed,
        "trace_ref": trace_ref or f"{facts.run_id}/trace.jsonl", "source_ref": f"run:{facts.run_id}",
        "run_status": facts.run_status, "stop_reason": facts.stop_reason,
    }
    if facts.provider == "scripted":
        # A scripted provider replays fixed tool calls: controlled traditional automation, never an agent.
        return ResearchRecord(
            ground_truth=GroundTruthLabel(profile=SolverProfile.SCRIPTED_AUTOMATION,
                                          source=LabelSource.SCRIPTED_CONTROL,
                                          source_ref=f"experiment:{facts.experiment}"),
            cohort="scripted-control", agent_framework="ctf_phantom.providers.scripted", **common)
    if agent_cohort is None:
        raise CollectionRefused("an agent session needs an explicit agent cohort (qualified or exploratory); "
                                "autonomy comes from the controlled assignment, not from the outcome")
    return ResearchRecord(
        ground_truth=GroundTruthLabel(profile=SolverProfile.AUTONOMOUS_AGENT, source=LabelSource.CONTROLLED_ASSIGNMENT,
                                      source_ref=f"experiment:{facts.experiment}"),
        cohort=f"agent-{agent_cohort.value}", agent_cohort=agent_cohort, qualification_ref=qualification_ref,
        agent_model=facts.requested_model, agent_framework="ctf_phantom.agent", **common)


def collect_from_trace(trace_path: Path, *, challenge: Challenge, session_key: bytes,
                       timing: TimingMode = TimingMode.RELATIVE, resolution_ms: int = 1000,
                       allow_intervention: bool = False, trace_ref: str | None = None,
                       agent_cohort: AgentCohort | None = None, qualification_ref: str | None = None,
                       ) -> tuple[CollectedSession, ResearchRecord]:
    """Session artifact (observable) plus research record (oracle) for one runner trace.

    Scripted-provider runs are labelled ``scripted_automation``. Agent runs need ``agent_cohort``
    (``qualified`` needs ``qualification_ref``, a Phase 6 decision reference)."""
    facts = read_trace_facts(trace_path)
    if facts.challenge_id != challenge.id:
        raise CollectionRefused(f"trace is for {facts.challenge_id!r}, not {challenge.id!r}")
    collected = normalize_capture(
        capture_from_trace(facts), challenge=challenge, deployed_variant=facts.variant, session_key=session_key,
        session_label=facts.run_id, experiment_name=facts.experiment, timing=timing, resolution_ms=resolution_ms,
        allow_intervention=allow_intervention, extra_scrub_tokens=(facts.experiment,))
    record = _research_record(facts, collected.session.session_id, agent_cohort=agent_cohort,
                              qualification_ref=qualification_ref, trace_ref=trace_ref)
    return collected, record


# --- export and verification ----------------------------------------------------------------------


def _timing_from(session: SessionArtifact) -> tuple[TimingMode, int]:
    for p in session.provenance:
        m = re.search(r"timing (\w+)(?: (\d+)ms)?", p.note or "")
        if m:
            return TimingMode(m.group(1)), int(m.group(2) or 1000)
    return TimingMode.RELATIVE, 1000


def verify_session(session: SessionArtifact, trace_path: Path, *, challenge: Challenge,
                   session_key: bytes) -> list[str]:
    """Check a session artifact against the trace it came from. Returns problems (empty: verified).

    1. Every raw-log provenance hash matches the cited line of the captured access log.
    2. Re-collecting with the same key and timing mode reproduces the artifact exactly."""
    facts = read_trace_facts(trace_path)
    problems = []
    lines = facts.lines or []
    for ev in session.events:
        if ev.provenance is None or ev.provenance.kind is not EvidenceKind.RAW_LOG_RECORD:
            continue
        index = int(ev.provenance.ref.rsplit("#", 1)[1])
        if index >= len(lines) or hashlib.sha256(lines[index].encode()).hexdigest() != ev.provenance.sha256:
            problems.append(f"event {ev.seq}: provenance hash does not match access_log#{index}")
    timing, resolution = _timing_from(session)
    again = normalize_capture(
        capture_from_trace(facts), challenge=challenge, deployed_variant=facts.variant, session_key=session_key,
        session_label=facts.run_id, experiment_name=facts.experiment, timing=timing, resolution_ms=resolution,
        allow_intervention=session.observation_mode is ObservationMode.CONTROLLED_INTERVENTION,
        extra_scrub_tokens=(facts.experiment,))
    if again.session.model_dump(mode="json") != session.model_dump(mode="json"):
        problems.append("re-collection with the same key and timing does not reproduce the artifact")
    return problems
