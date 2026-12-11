"""Dataset manifests: integrity, partition leakage, confinement, consent and synthetic labelling."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from ctf_phantom.integrity import SYNTHETIC_LABEL
from ctf_phantom.integrity.datasets import DatasetManifest, inspect_summary, partition_overlaps, validate_manifest
from ctf_phantom.integrity.safe_io import UnsafeArtifactError, confined_path, load_json
from tests.conftest import ROOT

FIX = ROOT / "datasets" / "fixtures" / "synthetic-v1"
BAD = ROOT / "datasets" / "fixtures" / "invalid"


def _manifest() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIX / "manifest.json").read_text(encoding="utf-8"))
    return data


def test_synthetic_fixture_manifest_is_valid() -> None:
    report = validate_manifest(FIX / "manifest.json")
    assert report.valid, report.errors
    assert len(report.sessions) == 10 and len(report.records) == 10


def test_inspect_counts_sessions_next_to_independent_units() -> None:
    summary = inspect_summary(validate_manifest(FIX / "manifest.json"))
    assert summary["evidence_label"] == SYNTHETIC_LABEL
    assert summary["sessions"] == 10 and summary["independent_units"] == {"key": "participant", "count": 8}
    assert summary["data_completeness"] == {"complete": 8, "partial": 1, "missing": 1}


def test_partition_leakage_is_rejected() -> None:
    report = validate_manifest(BAD / "partition-leak" / "manifest.json")
    assert not report.valid
    assert any("participant=p04 spans partitions" in e for e in report.errors)


def test_partition_overlap_detects_shared_seed_or_configuration() -> None:
    data = _manifest()
    data["grouping_keys"] = ["participant", "agent_configuration"]
    data["sessions"][0]["groups"]["agent_configuration"] = "cfg-x"
    data["sessions"][3]["groups"]["agent_configuration"] = "cfg-x"   # train and test share a configuration
    overlaps = partition_overlaps(DatasetManifest.model_validate(data))
    assert overlaps == ["agent_configuration=cfg-x spans partitions ['test', 'train']"]


def test_hash_mismatch_is_rejected() -> None:
    report = validate_manifest(BAD / "hash-mismatch" / "manifest.json")
    assert not report.valid and any("sha256 mismatch" in e for e in report.errors)


@pytest.mark.parametrize(("change", "reason"), [
    ({"evidence_label": None}, "synthetic datasets must set evidence_label"),
    ({"data_kind": "empirical"}, "only synthetic datasets may carry"),
    ({"session_counts": {"train": 3, "test": 6}}, "do not match"),
    ({"grouping_keys": []}, "grouping key"),
])
def test_manifest_rules(change: dict[str, Any], reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        DatasetManifest.model_validate({**_manifest(), **change})


def test_empirical_human_data_requires_consent_ethics_and_retention() -> None:
    data = {**_manifest(), "data_kind": "empirical", "evidence_label": None}
    with pytest.raises(ValidationError, match="consent"):
        DatasetManifest.model_validate(data)
    data["consent"] = {"required": True, "consent_procedure_ref": "c", "ethics_approval_ref": "irb-1"}
    with pytest.raises(ValidationError, match="retention"):
        DatasetManifest.model_validate(data)
    data["retention"] = {**data["retention"], "raw_data_days": 365}
    DatasetManifest.model_validate(data)


def test_paths_are_confined_and_symlinks_refused(tmp_path: Path) -> None:
    (tmp_path / "a.json").write_text("{}", encoding="utf-8")
    assert confined_path(tmp_path, "a.json") == tmp_path / "a.json"
    for bad in ("../a.json", "/etc/passwd", "x/../../a.json", "a\\b.json", ""):
        with pytest.raises(UnsafeArtifactError):
            confined_path(tmp_path, bad)
    os.symlink(tmp_path / "a.json", tmp_path / "link.json")
    with pytest.raises(UnsafeArtifactError, match="symbolic link"):
        confined_path(tmp_path, "link.json")


def test_symlinked_session_invalidates_manifest(tmp_path: Path) -> None:
    target = tmp_path / "ds"
    shutil.copytree(FIX, target)
    session = target / "sessions" / "session-01.json"
    real = tmp_path / "elsewhere.json"
    shutil.move(session, real)
    os.symlink(real, session)
    report = validate_manifest(target / "manifest.json")
    assert not report.valid and any("symbolic link" in e for e in report.errors)


def test_json_loading_is_inert_and_bounded(tmp_path: Path) -> None:
    p = tmp_path / "x.json"
    p.write_text('{"a": NaN}', encoding="utf-8")
    with pytest.raises(UnsafeArtifactError, match="NaN"):
        load_json(p)
    p.write_text('{"a": "<script>alert(1)</script>"}', encoding="utf-8")
    assert load_json(p) == {"a": "<script>alert(1)</script>"}   # parsed as data, never rendered or executed
    p.write_text("[" + "0," * 100 + "0]", encoding="utf-8")
    with pytest.raises(UnsafeArtifactError, match="limit"):
        load_json(p, limit=50)
