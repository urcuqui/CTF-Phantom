"""Export the integrity schemas as JSON Schema files under ``datasets/schemas/``.

``python -m ctf_phantom.integrity.schema_export [--check]``. A test runs ``--check`` so the
committed files cannot drift from the models.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from ctf_phantom.integrity.datasets import DatasetManifest
from ctf_phantom.integrity.detection.evaluation import EvaluationConfig
from ctf_phantom.integrity.detection.schemas import DetectionResult, DetectorSpec
from ctf_phantom.integrity.groundtruth import ResearchRecordFile
from ctf_phantom.integrity.mitigation import MitigationRecord
from ctf_phantom.integrity.observation import ObservableEvent
from ctf_phantom.integrity.policy import PolicyAssessment, PolicySpec
from ctf_phantom.integrity.sessions import DetectorView, SessionArtifact
from ctf_phantom.paths import project_root

SCHEMAS: dict[str, type[BaseModel]] = {
    "observable-event": ObservableEvent,
    "session-artifact": SessionArtifact,
    "detector-view": DetectorView,
    "research-records": ResearchRecordFile,
    "dataset-manifest": DatasetManifest,
    "detector-spec": DetectorSpec,
    "detection-result": DetectionResult,
    "detection-evaluation-config": EvaluationConfig,
    "policy-spec": PolicySpec,
    "policy-assessment": PolicyAssessment,
    "mitigation-record": MitigationRecord,
}


def render(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def export(target: Path, *, check: bool) -> list[str]:
    stale = []
    if not check:
        target.mkdir(parents=True, exist_ok=True)
    for name, model in SCHEMAS.items():
        path = target / f"{name}.v1.schema.json"
        text = render(model)
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                stale.append(path.name)
        else:
            path.write_text(text, encoding="utf-8")
    return stale


def main() -> int:
    target = project_root() / "datasets" / "schemas"
    check = "--check" in sys.argv[1:]
    stale = export(target, check=check)
    if stale:
        print("stale schemas: " + ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
