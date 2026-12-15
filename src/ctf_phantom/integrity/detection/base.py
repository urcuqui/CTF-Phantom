"""Detector interface.

A detector is a pure function of a :class:`DetectorView`. :func:`run_detector` is the single
call site: it refuses anything that is not a ``DetectorView``, so oracle records, session
artifacts with provenance, or raw dictionaries cannot be passed by mistake. It also checks that
the result belongs to the session and detector it came from, and that every feature a detector
declares or reports is in the feature contract (``integrity.detection.features``): a detector
cannot introduce an undocumented feature, and so cannot report instrumentation as behaviour.
"""

from __future__ import annotations

import hashlib
import json
from typing import Protocol, runtime_checkable

from ctf_phantom.integrity.detection.schemas import DetectionResult, DetectorSpec
from ctf_phantom.integrity.sessions import DetectorView


@runtime_checkable
class Detector(Protocol):
    spec: DetectorSpec

    def detect(self, view: DetectorView) -> DetectionResult: ...


def configuration_sha256(configuration: dict[str, str | int | float | bool]) -> str:
    return hashlib.sha256(json.dumps(configuration, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def run_detector(detector: Detector, view: DetectorView) -> DetectionResult:
    if not isinstance(view, DetectorView):
        raise TypeError(f"detectors accept a DetectorView only, not {type(view).__name__}")
    if view.schema_version != detector.spec.supported_input_schema:
        raise ValueError(f"{detector.spec.detector_id} supports input schema {detector.spec.supported_input_schema}, "
                         f"not {view.schema_version}")
    from ctf_phantom.integrity.detection.features import CONTRACT

    undeclared = [f.name for f in detector.spec.features if CONTRACT.get(f.name) != f]
    if undeclared:
        raise ValueError(f"{detector.spec.detector_id} declares features outside the contract: {undeclared}")
    result = detector.detect(view)
    unknown = [f.name for f in result.features if f.name not in CONTRACT]
    if unknown:
        raise ValueError(f"{detector.spec.detector_id} reported features outside the contract: {unknown}")
    if (result.session_id, result.detector_id, result.detector_version) != (
            view.session_id, detector.spec.detector_id, detector.spec.version):
        raise ValueError("detector returned a result for a different session, detector or version")
    if result.score is not None and result.score_semantics is not detector.spec.score_semantics:
        raise ValueError(f"result score_semantics {result.score_semantics.value!r} differs from the detector spec "
                         f"({detector.spec.score_semantics.value!r})")
    return result
