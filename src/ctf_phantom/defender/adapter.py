"""Offline adapter: server-side access-log evidence -> :class:`DefenderEvent` (Phase 7a, schema 0.2).

Read-only and deterministic. Input is either raw log lines or a harness trace. From a trace, only
``environment_logs`` events are read: every other event (prompts, model responses, tool calls,
flag submissions, reports) is skipped without being parsed into the result.

Line classification (never silent):

* a JSON object with ``method``, ``path`` and ``status`` -> an access record, hence an event.
  Any other keys in the record are ignored: they never reach an event;
* a line starting with ``{`` that is not a valid access record -> a :class:`ParseIssue`;
* any other line (gunicorn start-up and access lines) -> counted as ``non_access_lines``.
  The gunicorn access line contains the gateway address and the harness User-Agent. That is a
  harness artefact, not a client property, so it is deliberately not parsed.

Schema 0.2 leakage rules applied here:

* ``seq`` counts client access events only, so backend noise (gunicorn lines, Docker
  healthchecks) cannot shift it. The raw line index is kept harness-side in
  :class:`RecordProvenance`.
* Time is exposed only as an offset from the stream's first timed client event.
* ``stream_ref`` and ``event_id`` are keyed hashes (HMAC). Without the key, a detector cannot
  test guesses of run ids or source names against them. The default key is random per process;
  pass ``stream_key`` for reproducible references.
* Harness identifiers (``scrub_tokens``: run ids, variant ids, scenario ids, ...) are redacted
  from paths and query keys, with the same token list for every stream.

Missing evidence is explicit: ``log_available`` is False when no log was captured, which is
different from a captured log with zero events.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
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
    HttpAction,
    RecordProvenance,
    SignalType,
    SourceComponent,
    offset_ms,
)
from ctf_phantom.defender.profiles import ChallengeProfile

ADAPTER_ID = "phantom_access_log"
ADAPTER_VERSION = "0.2"
REDACTED_FLAG = "[REDACTED:flag]"
REDACTED_ID = "[REDACTED:id]"
MIN_SCRUB_TOKEN = 6   # shorter tokens would redact ordinary path words
_FLAG_LIKE = re.compile(r"[A-Za-z0-9_]{2,16}\{[^}\s]{1,200}\}")
_PROCESS_KEY = secrets.token_bytes(32)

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
    """Harness-side result. Only ``stream_ref``, ``log_available``, ``events``, ``limitations`` and
    the issue count reach detectors (see :func:`ctf_phantom.defender.detectors.detector_input`).
    Everything else here is evaluation metadata."""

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
    provenance: tuple[RecordProvenance, ...] = field(default=())
    stream_start: datetime | None = None   # absolute time of the first timed client event
    source_component: SourceComponent = SourceComponent.CHALLENGE_ACCESS_LOG
    adapter: str = ADAPTER_ID
    adapter_version: str = ADAPTER_VERSION
    redactions: int = 0   # harness identifiers removed from paths or query keys


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _keyed(key: bytes, text: str) -> str:
    return hmac.new(key, text.encode("utf-8"), hashlib.sha256).hexdigest()


def stream_ref_for(run_id: str | None, fallback: str, *, key: bytes | None = None) -> str:
    """Opaque stream reference: a keyed hash, so it cannot be matched against guessed run ids."""
    return "s_" + _keyed(key or _PROCESS_KEY, f"defender-stream:{run_id if run_id is not None else fallback}")[:16]


def _redact(text: str, tokens: Sequence[str]) -> tuple[str, int]:
    out, n = _FLAG_LIKE.subn(REDACTED_FLAG, text)
    for token in tokens:
        if token in out:
            n += out.count(token)
            out = out.replace(token, REDACTED_ID)
    return out, n


def _split_path(full_path: str, tokens: Sequence[str]) -> tuple[str, tuple[str, ...], int]:
    path, _, query = full_path.partition("?")
    clean_path, n = _redact(path, tokens)
    keys: set[str] = set()
    for k, _ in parse_qsl(query, keep_blank_values=True):   # values are never kept
        clean, m = _redact(k, tokens)
        keys.add(clean)
        n += m
    return clean_path or "/", tuple(sorted(keys)), n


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


@dataclass
class _Parsed:
    index: int
    digest: str
    method: str
    path: str
    query_keys: tuple[str, ...]
    status: int
    duration_ms: float | None
    timestamp: datetime | None


def adapt_lines(lines: Sequence[str] | None, profile: ChallengeProfile, *, run_id: str | None = None,
                stream_label: str = "lines", include_healthchecks: bool = False,
                capture_error: str | None = None, stream_key: bytes | None = None,
                scrub_tokens: Sequence[str] = ()) -> AdapterResult:
    """Convert captured access-log lines. ``lines=None`` means no log was captured."""
    key = stream_key or _PROCESS_KEY
    stream_ref = stream_ref_for(run_id, stream_label, key=key)
    tokens = sorted({t for t in (*scrub_tokens, run_id or "") if len(t) >= MIN_SCRUB_TOKEN}, key=len, reverse=True)
    limitations = (LIMITATION_NO_SESSION, LIMITATION_NO_PRINCIPAL, LIMITATION_NO_BODY)
    if lines is None:
        return AdapterResult(stream_ref=stream_ref, run_id=run_id, log_available=False, events=(), issues=(),
                             non_access_lines=0, excluded_healthchecks=0, limitations=limitations,
                             capture_error=capture_error)
    parsed: list[_Parsed] = []
    issues: list[ParseIssue] = []
    non_access = excluded = redactions = 0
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
        path, query_keys, n = _split_path(rec["path"], tokens)
        if not include_healthchecks and profile.healthcheck_path and path == profile.healthcheck_path:
            excluded += 1
            continue
        redactions += n
        duration = rec.get("duration_ms")
        parsed.append(_Parsed(index=index, digest=digest, method=rec["method"].upper(), path=path,
                              query_keys=query_keys, status=int(rec["status"]),
                              duration_ms=float(duration) if isinstance(duration, int | float)
                              and not isinstance(duration, bool) else None,
                              timestamp=_timestamp(rec.get("ts"))))
    start = next((p.timestamp for p in parsed if p.timestamp is not None), None)
    events: list[DefenderEvent] = []
    provenance: list[RecordProvenance] = []
    for seq, p in enumerate(parsed):
        signal, rule_id = _signal(profile, p.path)
        event_id = "e_" + _keyed(key, f"{stream_ref}:{seq}")[:16]
        events.append(DefenderEvent(
            event_id=event_id, seq=seq, t_offset_ms=offset_ms(p.timestamp, start),
            session_id=None, session_attribution=AttributionStatus.UNAVAILABLE,
            http=HttpAction(method=p.method, path=p.path, query_keys=p.query_keys, status=p.status,
                            duration_ms=p.duration_ms),
            auth_outcome=_auth(profile, p.method, p.path, p.status),
            signal=signal, signal_rule_id=rule_id, policy_decision=None))
        provenance.append(RecordProvenance(event_id=event_id, seq=seq, record_index=p.index,
                                           record_sha256=p.digest, timestamp=p.timestamp))
    untimed = sum(1 for e in events if e.t_offset_ms is None)
    notes = (f"{untimed} event(s) without a valid timestamp",) if untimed else ()
    return AdapterResult(stream_ref=stream_ref, run_id=run_id, log_available=True, events=tuple(events),
                         issues=tuple(issues), non_access_lines=non_access, excluded_healthchecks=excluded,
                         limitations=limitations, capture_error=capture_error, notes=notes,
                         provenance=tuple(provenance), stream_start=start, redactions=redactions)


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


def adapt_trace(trace_path: Path, profile: ChallengeProfile, *, include_healthchecks: bool = False,
                stream_key: bytes | None = None, scrub_tokens: Sequence[str] = ()) -> AdapterResult:
    """``stream_label`` falls back to a content hash, never to the file name or directory."""
    captured = read_environment_logs(trace_path)
    lines = captured.lines
    if captured.capture_error and not lines:
        lines = None   # capture failed: no evidence, not "an empty log"
    fallback = "trace:" + _sha256("\n".join(lines or ()))
    return adapt_lines(lines, profile, run_id=captured.run_id, stream_label=fallback,
                       include_healthchecks=include_healthchecks, capture_error=captured.capture_error,
                       stream_key=stream_key, scrub_tokens=scrub_tokens)


def adapt_many(paths: Iterable[Path], profile: ChallengeProfile) -> list[AdapterResult]:
    return [adapt_trace(p, profile) for p in sorted(paths)]
