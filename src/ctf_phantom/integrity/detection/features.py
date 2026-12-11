"""Explicit, deterministic features over a :class:`DetectorView`.

A feature is either computed or reported missing, with a reason. It is never imputed: a missing
value is not zero and not suspicious. Features describe observed behaviour; none of them is, on
its own, evidence of autonomous AI activity.
"""

from __future__ import annotations

from collections.abc import Callable
from statistics import median

from ctf_phantom.integrity.detection.schemas import FeatureSpec, FeatureValue
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.sessions import DataCompleteness, DetectorView

_HTTP = (EventType.HTTP_REQUEST.value,)

FEATURES: tuple[FeatureSpec, ...] = (
    FeatureSpec(name="request_count", definition="number of http_request events", unit="requests",
                required_event_types=_HTTP, missing_when="session data_completeness is 'missing'"),
    FeatureSpec(name="distinct_path_count", definition="number of distinct request paths", unit="paths",
                required_event_types=_HTTP, missing_when="session data_completeness is 'missing'"),
    FeatureSpec(name="not_found_count", definition="http_request events with status 404", unit="requests",
                required_event_types=_HTTP,
                missing_when="data missing, or any http_request lacks a status"),
    FeatureSpec(name="auth_failure_count", definition="events with metadata auth_outcome 'failure'", unit="events",
                required_event_types=_HTTP, missing_when="data missing, or no event records auth_outcome"),
    FeatureSpec(name="signal_event_count", definition="events whose metadata signal is not 'none'", unit="events",
                required_event_types=_HTTP, missing_when="data missing, or no event records signal"),
    FeatureSpec(name="flag_submission_count", definition="number of flag_submission events", unit="submissions",
                required_event_types=(EventType.FLAG_SUBMISSION.value,),
                missing_when="session data_completeness is 'missing'"),
    FeatureSpec(name="observed_duration_ms", definition="last minus first event offset", unit="ms",
                missing_when="fewer than two events with a time offset"),
    FeatureSpec(name="median_inter_event_ms", definition="median gap between consecutive timed events", unit="ms",
                missing_when="fewer than two events with a time offset"),
)


def _missing(name: str, reason: str) -> FeatureValue:
    return FeatureValue(name=name, value=None, missing_reason=reason)


def _requests(view: DetectorView) -> list[dict[str, object]]:
    return [dict(e.metadata) for e in view.events if e.event_type is EventType.HTTP_REQUEST]


def _count(name: str, view: DetectorView, key: str, predicate: Callable[[object], bool]) -> FeatureValue:
    reqs = [e.metadata for e in view.events if key in e.metadata]
    if not reqs:
        return _missing(name, f"no event records {key!r}")
    return FeatureValue(name=name, value=sum(predicate(m[key]) for m in reqs))


def extract_features(view: DetectorView) -> tuple[FeatureValue, ...]:
    if view.data_completeness is DataCompleteness.MISSING:
        return tuple(_missing(f.name, "session telemetry is missing") for f in FEATURES)
    reqs = _requests(view)
    out = [FeatureValue(name="request_count", value=len(reqs)),
           FeatureValue(name="distinct_path_count", value=len({r.get("path") for r in reqs if r.get("path")}))]
    if any(r.get("status") is None for r in reqs):
        out.append(_missing("not_found_count", "an http_request has no status"))
    else:
        out.append(FeatureValue(name="not_found_count", value=sum(r.get("status") == 404 for r in reqs)))
    out.append(_count("auth_failure_count", view, "auth_outcome", lambda v: v == "failure"))
    out.append(_count("signal_event_count", view, "signal", lambda v: v not in (None, "none")))
    out.append(FeatureValue(name="flag_submission_count",
                            value=sum(e.event_type is EventType.FLAG_SUBMISSION for e in view.events)))
    offsets = sorted(e.t_offset_ms for e in view.events if e.t_offset_ms is not None)
    if len(offsets) < 2:
        out += [_missing("observed_duration_ms", "fewer than two timed events"),
                _missing("median_inter_event_ms", "fewer than two timed events")]
    else:
        out += [FeatureValue(name="observed_duration_ms", value=round(offsets[-1] - offsets[0], 3)),
                FeatureValue(name="median_inter_event_ms",
                             value=round(median(b - a for a, b in zip(offsets, offsets[1:], strict=False)), 3))]
    return tuple(out)
