"""Transparent reference baselines.

Neither baseline classifies. No validated mapping from observable features to solver profiles
exists yet (no labelled dataset, no evaluation record), so both abstain on every session:

* ``abstain-reference``: the null baseline. It always abstains and observes nothing. Any future
  detector must be compared against its coverage (zero) and its error rate (zero errors, because
  it makes no predictions).
* ``observable-signals``: reports explicit features and the platform signals present in the
  session, with evidence references, and abstains on the profile. It shows what a detector can
  see; it does not decide anything.

Neither has a threshold. None is invented here.
"""

from __future__ import annotations

from ctf_phantom.integrity.detection.base import configuration_sha256
from ctf_phantom.integrity.detection.features import FEATURES, extract_features
from ctf_phantom.integrity.detection.schemas import (
    DetectionDecision,
    DetectionResult,
    DetectorSpec,
)
from ctf_phantom.integrity.evidence import EvidenceKind, EvidenceRef
from ctf_phantom.integrity.sessions import DataCompleteness, DetectorView

NO_VALIDATED_MAPPING = ("No validated mapping from observable behaviour to solver profiles exists: there is no "
                        "labelled dataset and no evaluation record.")


class AbstainReference:
    spec = DetectorSpec(
        detector_id="abstain-reference", version="1.0.0", required_observations=(),
        output_semantics="Always abstains. Reference point for coverage and error accounting.",
        limitations=("Makes no predictions by design.",), configuration_sha256=configuration_sha256({}))

    def detect(self, view: DetectorView) -> DetectionResult:
        return DetectionResult(session_id=view.session_id, detector_id=self.spec.detector_id,
                               detector_version=self.spec.version, decision=DetectionDecision.ABSTAINED,
                               abstention_reason="reference baseline: never predicts",
                               limitations=self.spec.limitations)


class ObservableSignals:
    spec = DetectorSpec(
        detector_id="observable-signals", version="0.1.0", required_observations=("http_request",),
        features=FEATURES,
        output_semantics=("Reports explicit features and observed platform signals (for example decoy or canary "
                          "requests) with evidence references. Always abstains on the solver profile."),
        limitations=(NO_VALIDATED_MAPPING,
                     "A signal records an interaction. It does not identify the client as an AI agent, a human, "
                     "a script or malicious.",
                     "Missing telemetry is reported as missing, never as suspicious."),
        configuration_sha256=configuration_sha256({}))

    def detect(self, view: DetectorView) -> DetectionResult:
        signal_events = [e for e in view.events if e.metadata.get("signal") not in (None, "none")]
        signals = sorted({str(e.metadata.get("signal_rule_id") or e.metadata.get("signal")) for e in signal_events})
        limitations = list(self.spec.limitations)
        if view.data_completeness is not DataCompleteness.COMPLETE:
            missing = ", ".join(view.missing_observations)
            limitations.append(f"session data is {view.data_completeness.value}: {missing}")
        reason = ("session telemetry is missing" if view.data_completeness is DataCompleteness.MISSING
                  else "no validated profile mapping")
        return DetectionResult(
            session_id=view.session_id, detector_id=self.spec.detector_id, detector_version=self.spec.version,
            decision=DetectionDecision.ABSTAINED, abstention_reason=reason, observed_signals=tuple(signals),
            features=extract_features(view),
            evidence=tuple(EvidenceRef(kind=EvidenceKind.OBSERVABLE_EVENT, ref=e.event_id) for e in signal_events),
            first_evidence_offset_ms=signal_events[0].t_offset_ms if signal_events else None,
            limitations=tuple(limitations))
