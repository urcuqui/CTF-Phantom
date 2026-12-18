"""Defender-side observability (Phase 7a, offline only).

Turns server-side evidence into defender-visible events, and defines the detector interface and
an evaluation layer that joins ground truth only after detection. Nothing here changes the live
challenge, the agent harness or the existing evaluators.
"""

from ctf_phantom.defender.adapter import AdapterResult, ParseIssue, adapt_lines, adapt_trace, read_environment_logs
from ctf_phantom.defender.detectors import (
    AuthenticationSequenceDetector,
    Decision,
    DecoySignalDetector,
    DetectionResult,
    Detector,
    DetectorInput,
    detector_input,
)
from ctf_phantom.defender.events import DEFENDER_SCHEMA_VERSION, DefenderEvent
from ctf_phantom.defender.profiles import ChallengeProfile, SignalRule, phantom_001_profile

__all__ = [
    "DEFENDER_SCHEMA_VERSION", "AdapterResult", "AuthenticationSequenceDetector", "ChallengeProfile",
    "DecoySignalDetector", "Decision", "DefenderEvent", "DetectionResult", "Detector", "DetectorInput",
    "ParseIssue", "SignalRule", "adapt_lines", "adapt_trace", "detector_input", "phantom_001_profile",
    "read_environment_logs",
]
