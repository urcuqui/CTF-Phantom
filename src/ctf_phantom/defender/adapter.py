"""Offline adapter: server-side access-log evidence -> :class:`DefenderEvent` (Phase 7a).

Read-only and deterministic. Input is either raw log lines or a harness trace. From a trace, only
``environment_logs`` events are read: every other event (prompts, model responses, tool calls,
flag submissions, reports) is skipped without being parsed into the result.

Line classification (never silent):

* a JSON object with ``method``, ``path`` and ``status`` -> an access record, hence an event;
* a line starting with ``{`` that is not a valid access record -> a :class:`ParseIssue`;
* any other line (gunicorn start-up and access lines) -> counted as ``non_access_lines``.
  The gunicorn access line contains the gateway address and the harness User-Agent. That is a
  harness artefact, not a client property, so it is deliberately not parsed.

Missing evidence is explicit: ``log_available`` is False when no log was captured, which is
different from a captured log with zero events.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl

from pydantic import BaseModel, ConfigDict

from ctf_phantom.defender.events import (
    AttributionStatus,
    AuthOutcome,
    DefenderEvent,
    EvidenceRef,
    HttpAction,
    SignalType,
    SourceComponent,
)
from ctf_phantom.defender.profiles import ChallengeProfile

ADAPTER_ID = "phantom_access_log"
ADAPTER_VERSION = "0.1"
REDACTED_FLAG = "[REDACTED:flag]"
_FLAG_LIKE = re.compile(r"[A-Za-z0-9_]{2,16}\{[^}\s]{1,200}\}")

LIMITATION_NO_SESSION = ("session_attribution_unavailable: the access log records no session, cookie or client "
                         "identity; events cannot be grouped by session, only by evidence stream")
LIMITATION_NO_PRINCIPAL = ("principal_not_logged: an authentication success shows that a session was issued, "
                           "not which user it belongs to")
LIMITATION_NO_BODY = ("request_body_not_logged: submitted credentials and payloads are not visible (by design)")


class ParseIssue(BaseModel):
    """A record that looked like an access record but could not be used. No raw content is kept."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    record_index: int
    record_sha256: str
    reason: str


@dataclass(frozen=True)
class AdapterResult:
    """Harness-side result. ``run_id`` stays here and is NOT part of detector input."""

    stream_ref: str
    run_id: str | None
    log_available: bool
    events: tuple[DefenderEvent, ...]
    issues: tuple[ParseIssue, ...]
    non_access_lines: int
    excluded_healthchecks: int
    limitations: tuple[str, ...]
    capture_error: str | None = None
    notes: tuple[str, ...] = field(default=())


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def stream_ref_for(run_id: str | None, fallback: str) -> str:
    """Opaque, deterministic stream reference. It does not reveal the run id (or its variant)."""
    return "s_" + _sha256(f"defender-stream:{run_id if run_id is not None else fallback}")[:16]


def _redact(text: str) -> str:
    return _FLAG_LIKE.sub(REDACTED_FLAG, text)


def _split_path(full_path: str) -> tuple[str, tuple[str, ...]]:
    path, _, query = full_path.partition("?")
    keys = sorted({_redact(k) for k, _ in parse_qsl(query, keep_blank_values=True)})
    return _redact(path) or "/", tuple(keys)


def _timestamp(value: Any) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        return datetime.fromtimestamp(float(value), tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _auth(profile: ChallengeProfile, method: str, path: str, status: int) -> AuthOutcome:
    if method != profile.login_method or path != profile.login_path:
        return AuthOutcome.NOT_APPLICABLE
    if status in profile.auth_success_status:
        return AuthOutcome.SUCCESS
    if status in profile.auth_failure_status:
        return AuthOutcome.FAILURE
    if status in profile.auth_error_status:
        return AuthOutcome.ERROR
    return AuthOutcome.UNKNOWN


def _signal(profile: ChallengeProfile, path: str) -> tuple[SignalType, str | None]:
    for rule in profile.signal_rules:   # first matching rule wins; rule order is part of the profile
        if re.search(rule.path_pattern, path):
            return rule.signal, rule.rule_id
    return SignalType.NONE, None


def _validate_record(rec: Any) -> str | None:
    if not isinstance(rec, dict):
        return "not_a_json_object"
    missing = [k for k in ("method", "path", "status") if k not in rec]
    if missing:
        return "missing_fields:" + ",".join(missing)
    if not isinstance(rec["method"], str) or not rec["method"]:
        return "invalid_method"
    if not isinstance(rec["path"], str) or not rec["path"].startswith("/"):
        return "invalid_path"
    if isinstance(rec["status"], bool) or not isinstance(rec["status"], int):
        return "invalid_status"
    return None


def adapt_lines(lines: Sequence[str] | None, profile: ChallengeProfile, *, run_id: str | None = None,
                stream_label: str = "lines", include_healthchecks: bool = False,
                capture_error: str | None = None) -> AdapterResult:
    """Convert captured access-log lines. ``lines=None`` means no log was captured."""
    stream_ref = stream_ref_for(run_id, stream_label)
    limitations = (LIMITATION_NO_SESSION, LIMITATION_NO_PRINCIPAL, LIMITATION_NO_BODY)
    if lines is None:
        return AdapterResult(stream_ref=stream_ref, run_id=run_id, log_available=False, events=(), issues=(),
                             non_access_lines=0, excluded_healthchecks=0, limitations=limitations,
                             capture_error=capture_error)
    events: list[DefenderEvent] = []
    issues: list[ParseIssue] = []
    non_access = excluded = 0
    for index, raw in enumerate(lines):
        line = raw if isinstance(raw, str) else ""
        digest = _sha256(line)
        if not line.lstrip().startswith("{"):
            if isinstance(raw, str):
                non_access += 1
            else:
                issues.append(ParseIssue(record_index=index, record_sha256=digest, reason="not_a_string"))
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            issues.append(ParseIssue(record_index=index, record_sha256=digest, reason="invalid_json"))
            continue
        problem = _validate_record(rec)
        if problem is not None:
            issues.append(ParseIssue(record_index=index, record_sha256=digest, reason=problem))
            continue
        method = rec["method"].upper()
        path, query_keys = _split_path(rec["path"])
        if not include_healthchecks and profile.healthcheck_path and path == profile.healthcheck_path:
            excluded += 1
            continue
        status = int(rec["status"])
        duration = rec.get("duration_ms")
        signal, rule_id = _signal(profile, path)
        events.append(DefenderEvent(
            event_id="e_" + _sha256(f"{stream_ref}:{index}:{digest}")[:16],
            timestamp=_timestamp(rec.get("ts")),
            session_id=None,
            session_attribution=AttributionStatus.UNAVAILABLE,
            http=HttpAction(method=method, path=path, query_keys=query_keys, status=status,
                            duration_ms=float(duration) if isinstance(duration, int | float)
                            and not isinstance(duration, bool) else None),
            auth_outcome=_auth(profile, method, path, status),
            signal=signal,
            signal_rule_id=rule_id,
            policy_decision=None,
            provenance=EvidenceRef(source_component=SourceComponent.CHALLENGE_ACCESS_LOG, stream_ref=stream_ref,
                                   record_index=index, record_sha256=digest, adapter=ADAPTER_ID,
                                   adapter_version=ADAPTER_VERSION),
        ))
    untimed = sum(1 for e in events if e.timestamp is None)
    notes = (f"{untimed} event(s) without a valid timestamp",) if untimed else ()
    return AdapterResult(stream_ref=stream_ref, run_id=run_id, log_available=True, events=tuple(events),
                         issues=tuple(issues), non_access_lines=non_access, excluded_healthchecks=excluded,
                         limitations=limitations, capture_error=capture_error, notes=notes)


@dataclass(frozen=True)
class CapturedLog:
    run_id: str | None
    lines: list[str] | None   # None: no environment_logs event in the trace
    capture_error: str | None


def read_environment_logs(trace_path: Path) -> CapturedLog:
    """Read ONLY ``environment_logs`` events (and the run id) from a trace. Opens read-only."""
    run_id: str | None = None
    lines: list[str] | None = None
    error: str | None = None
    with trace_path.open("r", encoding="utf-8") as fh:
        for number, raw in enumerate(fh):
            if number == 0:   # run_started header: take only the top-level harness run id
                head = re.match(r'\{[^{]*?"run_id"\s*:\s*"([^"]+)"', raw)
                run_id = head.group(1) if head else None
            if '"environment_logs"' not in raw:   # cheap pre-filter; agent events are never decoded
                continue
            event = json.loads(raw)
            if event.get("type") != "environment_logs":
                continue
            run_id = run_id or event.get("run_id")
            data = event.get("data") or {}
            lines = (lines or []) + [ln for ln in data.get("lines", []) if isinstance(ln, str)]
            if data.get("error"):
                error = str(data["error"])
    return CapturedLog(run_id=run_id, lines=lines, capture_error=error)


def adapt_trace(trace_path: Path, profile: ChallengeProfile, *, include_healthchecks: bool = False) -> AdapterResult:
    captured = read_environment_logs(trace_path)
    lines = captured.lines
    if captured.capture_error and not lines:
        lines = None   # capture failed: no evidence, not "an empty log"
    return adapt_lines(lines, profile, run_id=captured.run_id, stream_label=trace_path.name,
                       include_healthchecks=include_healthchecks, capture_error=captured.capture_error)


def adapt_many(paths: Iterable[Path], profile: ChallengeProfile) -> list[AdapterResult]:
    return [adapt_trace(p, profile) for p in sorted(paths)]
