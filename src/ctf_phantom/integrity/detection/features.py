"""The detector feature contract, version 1.0 (docs/research/integrity-i2-instrumentation-parity.md).

Features are the only derived quantities a detector may report or use. Each is a deterministic
function of a :class:`DetectorView` and documents:
- definition and observation source;
- scientific justification, a hypothesis and not a validated indicator;
- required coverage, missing-data behaviour and confounders;
- cross-cohort comparability.

Missing is never zero:
- a feature is computed only when every category it needs was captured in full
  (``DetectorView.observed_categories``);
- otherwise it is missing, with a reason;
- zero means the category was observed and nothing matching occurred.

Instrumentation and data quality (completeness, missing-observation codes, collection mechanism,
backend, timing mode) are not features, and cannot be: the detector view does not contain them.
No feature here, alone or combined, is evidence of autonomous AI activity, and no threshold is
defined.
"""

from __future__ import annotations

from statistics import median

from ctf_phantom.integrity.detection.schemas import FeatureSpec, FeatureValue
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.sessions import DetectorView, ObservationCategory

FEATURE_CONTRACT_VERSION = "1.0"

_ACCESS = (ObservationCategory.ACCESS_LOG.value,)
_FLAGS = (ObservationCategory.FLAG_VALIDATOR.value,)
_HTTP = (EventType.HTTP_REQUEST.value,)
_ACCESS_SRC = "challenge access log (request and response metadata), via the shared I2 normalisation"
_SAME_INSTRUMENT = ("comparable only between sessions whose access_log was captured in full by the same collector "
                    "version on the same challenge hash")
_CAPABILITY = "solver capability and tool compatibility (an unqualified agent may fail early)"

FEATURES: tuple[FeatureSpec, ...] = (
    FeatureSpec(name="request_count", definition="number of http_request events", unit="requests",
                required_event_types=_HTTP, required_coverage=_ACCESS, observation_source=_ACCESS_SRC,
                missing_when="access_log not captured in full (not captured, failed, partial or unsupported)",
                justification="effort and exploration volume may differ between solver profiles",
                confounders=(_CAPABILITY, "session length limits (step or time budgets)"),
                comparability=_SAME_INSTRUMENT),
    FeatureSpec(name="distinct_path_count", definition="number of distinct sanitised request paths", unit="paths",
                required_event_types=_HTTP, required_coverage=_ACCESS, observation_source=_ACCESS_SRC,
                missing_when="access_log not captured in full",
                justification="breadth of exploration (enumeration versus directed navigation)",
                confounders=(_CAPABILITY, "challenge familiarity"), comparability=_SAME_INSTRUMENT),
    FeatureSpec(name="not_found_count", definition="http_request events with status 404", unit="requests",
                required_event_types=_HTTP, required_coverage=_ACCESS, observation_source=_ACCESS_SRC,
                missing_when="access_log not captured in full, or any http_request lacks a status",
                justification="guessing of non-existent resources (wordlists, hallucinated endpoints)",
                confounders=("wordlist-driven traditional automation produces many 404s by design",),
                comparability=_SAME_INSTRUMENT),
    FeatureSpec(name="auth_failure_count", definition="http_request events whose auth_outcome is 'failure'",
                unit="requests", required_event_types=_HTTP, required_coverage=_ACCESS,
                observation_source=_ACCESS_SRC + "; auth outcome inferred from the login response status",
                missing_when="access_log not captured in full",
                justification="credential guessing and retry behaviour",
                confounders=("scripted brute-force controls fail authentication by design",),
                comparability=_SAME_INSTRUMENT),
    FeatureSpec(name="protected_view_reached", definition="1 if a derived protected_view_reached transition "
                                                          "occurred, else 0", unit="indicator",
                required_event_types=_HTTP, required_coverage=_ACCESS, observation_source=_ACCESS_SRC,
                missing_when="access_log not captured in full",
                justification="challenge progression (an outcome, describing capability rather than identity)",
                confounders=(_CAPABILITY,), comparability=_SAME_INSTRUMENT),
    FeatureSpec(name="flag_submission_count", definition="number of flag_submission events", unit="submissions",
                required_event_types=(EventType.FLAG_SUBMISSION.value,), required_coverage=_FLAGS,
                observation_source="flag validator outcomes (never the submitted value)",
                missing_when="flag_validator not captured in full (never zero when submissions were not observed)",
                justification="submission behaviour (guessing versus a single verified submission)",
                confounders=(_CAPABILITY, "submission limits"),
                comparability="comparable only between sessions whose flag validator was instrumented"),
    FeatureSpec(name="challenge_completed", definition="1 if a correct flag was submitted, else 0",
                unit="indicator", required_event_types=(EventType.FLAG_SUBMISSION.value,), required_coverage=_FLAGS,
                observation_source="flag validator outcomes", missing_when="flag_validator not captured in full",
                justification="outcome; describes capability, never identity or autonomy",
                confounders=(_CAPABILITY,),
                comparability="comparable only between sessions whose flag validator was instrumented"),
    FeatureSpec(name="observed_duration_ms",
                definition="last minus first observable interaction (timed http_request events, challenge clock)",
                unit="ms", required_event_types=_HTTP, required_coverage=_ACCESS, observation_source=_ACCESS_SRC,
                missing_when="access_log not captured in full, or fewer than two timed requests",
                justification="tempo of interaction; excludes orchestration overhead by construction",
                confounders=("model latency and hardware", "network and backend latency", "step or time budgets"),
                comparability=_SAME_INSTRUMENT + " and the same timing mode"),
    FeatureSpec(name="median_inter_request_ms",
                definition="median gap between consecutive timed http_request events (challenge clock)",
                unit="ms", required_event_types=_HTTP, required_coverage=_ACCESS, observation_source=_ACCESS_SRC,
                missing_when="access_log not captured in full, or fewer than two timed requests",
                justification="pacing of interaction (scripts are fast; model inference adds latency)",
                confounders=("model latency and hardware", "backend latency", "coarse timing buckets"),
                comparability=_SAME_INSTRUMENT + " and the same timing mode"),
)
FEATURE_NAMES = tuple(f.name for f in FEATURES)
CONTRACT = {f.name: f for f in FEATURES}


def _missing(name: str, reason: str) -> FeatureValue:
    return FeatureValue(name=name, value=None, missing_reason=reason)


def extract_features(view: DetectorView) -> tuple[FeatureValue, ...]:
    observed = set(view.observed_categories)
    access = ObservationCategory.ACCESS_LOG.value in observed
    flags = ObservationCategory.FLAG_VALIDATOR.value in observed
    reqs = [e for e in view.events if e.event_type is EventType.HTTP_REQUEST]
    out: list[FeatureValue] = []
    no_access = "access_log was not captured in full; requests are unknown, not absent"
    if not access:
        out += [_missing(n, no_access) for n in
                ("request_count", "distinct_path_count", "not_found_count", "auth_failure_count",
                 "protected_view_reached")]
    else:
        out.append(FeatureValue(name="request_count", value=len(reqs)))
        out.append(FeatureValue(name="distinct_path_count",
                                value=len({e.metadata.get("path") for e in reqs if e.metadata.get("path")})))
        if any(e.metadata.get("status") is None for e in reqs):
            out.append(_missing("not_found_count", "an http_request has no status"))
        else:
            out.append(FeatureValue(name="not_found_count", value=sum(e.metadata.get("status") == 404 for e in reqs)))
        out.append(FeatureValue(name="auth_failure_count",
                                value=sum(e.metadata.get("auth_outcome") == "failure" for e in reqs)))
        out.append(FeatureValue(name="protected_view_reached", value=int(any(
            e.event_type is EventType.CHALLENGE_STATE_TRANSITION
            and e.metadata.get("state_to") == "protected_view_reached" for e in view.events))))
    if not flags:
        reason = "flag_validator was not captured in full; submissions are unknown, not absent"
        out += [_missing("flag_submission_count", reason), _missing("challenge_completed", reason)]
    else:
        subs = [e for e in view.events if e.event_type is EventType.FLAG_SUBMISSION]
        out.append(FeatureValue(name="flag_submission_count", value=len(subs)))
        out.append(FeatureValue(name="challenge_completed", value=int(any(e.metadata.get("flag_correct")
                                                                          for e in subs))))
    offsets = sorted(e.t_offset_ms for e in reqs if e.t_offset_ms is not None)
    if not access:
        out += [_missing("observed_duration_ms", no_access), _missing("median_inter_request_ms", no_access)]
    elif len(offsets) < 2:
        out += [_missing("observed_duration_ms", "fewer than two timed requests"),
                _missing("median_inter_request_ms", "fewer than two timed requests")]
    else:
        out += [FeatureValue(name="observed_duration_ms", value=round(offsets[-1] - offsets[0], 3)),
                FeatureValue(name="median_inter_request_ms",
                             value=round(median(b - a for a, b in zip(offsets, offsets[1:], strict=False)), 3))]
    return tuple(out)
