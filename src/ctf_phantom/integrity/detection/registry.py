"""Registry of detectors available to ``ctf-phantom detection``.

Only reference baselines are registered. Experimental detectors register explicitly, in code
under review. There is no dynamic loading from configuration files: an evaluation config names
a detector id, it cannot import code.
"""

from __future__ import annotations

from collections.abc import Callable

from ctf_phantom.integrity.detection.base import Detector
from ctf_phantom.integrity.detection.baselines import AbstainReference, ObservableSignals

_REGISTRY: dict[str, Callable[[], Detector]] = {
    AbstainReference.spec.detector_id: AbstainReference,
    ObservableSignals.spec.detector_id: ObservableSignals,
}


def register(detector_id: str, factory: Callable[[], Detector]) -> None:
    if detector_id in _REGISTRY:
        raise ValueError(f"detector {detector_id!r} is already registered")
    _REGISTRY[detector_id] = factory


def unregister(detector_id: str) -> None:
    _REGISTRY.pop(detector_id, None)


def detector_ids() -> list[str]:
    return sorted(_REGISTRY)


def get(detector_id: str) -> Detector:
    try:
        return _REGISTRY[detector_id]()
    except KeyError:
        raise KeyError(f"unknown detector {detector_id!r}; registered: {', '.join(detector_ids())}") from None
