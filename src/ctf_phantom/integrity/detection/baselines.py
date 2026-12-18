"""Transparent reference baselines.

Neither baseline classifies. No validated mapping from observable features to solver profiles
exists yet (no labelled dataset, no evaluation record), so both abstain on every session:

* ``abstain-reference``: the null baseline. It always abstains and observes nothing. Any future
  detector must be compared against its coverage (zero) and its error rate (zero errors, because
  it makes no predictions).
* ``observable-signals`` (0.2.0): reports the contract features (feature contract 1.0) with
  evidence references to the requests they were computed from, and abstains on the profile. It
  shows what a detector can see; it does not decide anything. Since 0.2.0 it no longer reports
  defender ``signal`` fields: they named the deployed variant (research alignment review, A1) and
  are not part of the detector view.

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
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.sessions import DetectorView, ObservationCategory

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
        detector_id="observable-signals", version="0.2.0", required_observations=("http_request",),
        features=FEATURES,
        output_semantics=("Reports the contract features (feature contract 1.0) with evidence references to the "
                          "requests they describe. Always abstains on the solver profile."),
        limitations=(NO_VALIDATED_MAPPING,
                     "A feature describes observed behaviour. It does not identify the client as an AI agent, a "
                     "human, a script or malicious.",
                     "Unobserved data is reported as missing, never as zero and never as suspicious."),
        configuration_sha256=configuration_sha256({}))

    def detect(self, view: DetectorView) -> DetectionResult:
        requests = [e for e in view.events if e.event_type is EventType.HTTP_REQUEST]
        observed = ObservationCategory.ACCESS_LOG.value in view.observed_categories
        reason = "no validated profile mapping" if observed else "access log not captured in full"
        return DetectionResult(
            session_id=view.session_id, detector_id=self.spec.detector_id, detector_version=self.spec.version,
            decision=DetectionDecision.ABSTAINED, abstention_reason=reason, observed_signals=(),
            features=extract_features(view),
            evidence=tuple(EvidenceRef(kind=EvidenceKind.OBSERVABLE_EVENT, ref=e.event_id) for e in requests),
            first_evidence_offset_ms=None, limitations=self.spec.limitations)
