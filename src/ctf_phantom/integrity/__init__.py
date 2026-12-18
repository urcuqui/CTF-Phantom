"""Integrity research foundation (stage I1): schemas and validation for detecting, characterising
and mitigating autonomous CTF-solving agents.

The package separates two telemetry layers, and the separation is enforced by types and tests:

* **platform-observable** (``observation``, ``sessions``): what a CTF operator could see;
* **research-only oracle** (``groundtruth``): controlled assignments and ground-truth labels.

Detectors receive a :class:`~ctf_phantom.integrity.sessions.DetectorView` built from a session
artifact alone. Oracle records never reach a detector. Nothing here is a validated detector:
see ``docs/detection-framework.md``.
"""

INTEGRITY_SCHEMA_VERSION = "1.0"
SYNTHETIC_LABEL = "SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE"
