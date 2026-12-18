"""Phase 7a scripted-control conversion and the I1 scientific-review fixes."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from ctf_phantom.challenges import load_challenge
from ctf_phantom.defender.adapter import adapt_lines
from ctf_phantom.defender.controls import SCENARIOS_BY_POPULATION, run_control
from ctf_phantom.defender.profiles import phantom_001_profile
from ctf_phantom.integrity.convert_phase7a import EVIDENCE_LABEL, ConversionError, convert
from ctf_phantom.integrity.datasets import (
    DataKind,
    Partition,
    instrumentation_differences,
    validate_manifest,
)
from ctf_phantom.integrity.detection.base import run_detector
from ctf_phantom.integrity.detection.evaluation import Metric
from ctf_phantom.integrity.detection.schemas import DetectionResult, ScoreSemantics
from ctf_phantom.integrity.groundtruth import GroundTruthLabel, LabelSource
from ctf_phantom.integrity.sessions import (
    DETECTOR_VIEW_SCHEMA,
    CaptureStatus,
    MissingObservation,
    ObservationCategory,
    detector_view,
    missing_code,
)
from ctf_phantom.integrity.taxonomy import SolverProfile

KEY = bytes(range(32))
STREAM_KEY = "ab" * 32


def _digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode() + p.read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="module")
def phase7a_source(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A miniature Phase 7a v2 directory built from real local control runs (same layout, same schema)."""
    ch = load_challenge("phantom_001")
    root = tmp_path_factory.mktemp("phase7a_v2")
    (root / "raw").mkdir()
    (root / "events").mkdir()
    rows = []
    for pop, dep, seed in (("C1", "baseline", 1000), ("C4", "baseline", 1001), ("C8", "deception", 1002)):
        run = run_control(SCENARIOS_BY_POPULATION[pop], dep, seed, challenge=ch, backend="local")
        ref = f"s_{hashlib.sha256(f'{pop}{dep}{seed}'.encode()).hexdigest()[:16]}"
        res = adapt_lines(run.lines, phantom_001_profile(ch, dep), stream_label=ref,
                          stream_key=bytes.fromhex(STREAM_KEY))
        (root / "raw" / f"{ref}.log").write_text("\n".join(run.lines) + "\n")
        (root / "events" / f"{ref}.json").write_text(json.dumps({
            "schema_version": "0.2", "stream_ref": ref, "log_available": True, "limitations": [],
            "parse_issue_count": 0, "events": [e.model_dump(mode="json") for e in res.events]}))
        rows.append({"population": pop, "deployment": dep, "seed": seed, "execution_valid": True, "stream_ref": ref,
                     "quality": {"passes": True, "reasons": []}, "evaluation_metadata": {"secret": "EVAL-SENTINEL"}})
    rows.append({"population": "C2", "deployment": "baseline", "seed": 1, "execution_valid": False,
                 "stream_ref": "s_" + "0" * 16, "quality": {"passes": False}})
    (root / "metadata.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (root / "manifest.json").write_text(json.dumps({
        "kind": "phase7a_heldout_control_evaluation", "status": "complete", "schema_version": "0.2",
        "challenge_hash": ch.challenge_hash, "controls_version": "1.1", "stream_key_hex": STREAM_KEY,
        "scrub_tokens": ["SCRUB-SENTINEL-TOKEN"], "git": {"revision": "0" * 40}, "executions": len(rows)}))
    return root


def test_conversion_preserves_source_and_labels_controls(phase7a_source: Path, tmp_path: Path) -> None:
    before = _digest(phase7a_source)
    out = tmp_path / "ds"
    summary = convert(phase7a_source, out, session_key=KEY)
    assert _digest(phase7a_source) == before
    assert summary == {"dataset": str(out), "sessions": 3, "excluded": 1, "cross_check_mismatches": 0,
                       "observation_modes": {"observation_only": 2, "controlled_intervention": 1}}
    report = validate_manifest(out / "manifest.json")
    assert report.valid, report.errors
    m = report.manifest
    assert m is not None and m.data_kind is DataKind.HISTORICAL and m.evidence_label == EVIDENCE_LABEL
    assert all(s.partition is Partition.UNASSIGNED for s in m.sessions)
    profiles = {r.ground_truth.profile for r in report.records.values()}
    assert profiles == {SolverProfile.SCRIPTED_AUTOMATION}
    assert {r.ground_truth.source for r in report.records.values()} == {LabelSource.SCRIPTED_CONTROL}


def test_conversion_never_invents_or_leaks(phase7a_source: Path, tmp_path: Path) -> None:
    out = tmp_path / "ds"
    convert(phase7a_source, out, session_key=KEY)
    everything = "".join(p.read_text() for p in out.rglob("*") if p.is_file())
    for leaked in (STREAM_KEY, "SCRUB-SENTINEL-TOKEN", "EVAL-SENTINEL"):
        assert leaked not in everything
    report = validate_manifest(out / "manifest.json")
    for s in report.sessions.values():
        assert {e.event_type.value for e in s.events} <= {"http_request", "challenge_state_transition",
                                                          "artifact_access"}
        assert {missing_code(m).value for m in s.missing_observations} >= {"flag_validator_not_instrumented",
                                                                          "session_lifecycle_not_recorded"}
        # Historical access-log-only instrumentation: flags and lifecycle are not captured, never zero.
        assert s.coverage is not None and s.coverage[ObservationCategory.FLAG_VALIDATOR] is CaptureStatus.NOT_CAPTURED
        assert s.collection is not None and s.collection.mechanism == "phase7a_raw_log"
        assert detector_view(s).observed_categories == ("access_log",)
        view = detector_view(s).model_dump_json()
        assert not any(w in view for w in ("C1", "C4", "C8", "baseline", "deception", "scripted", "seed"))
    prov = json.loads((out / "oracle/conversion-provenance.json").read_text())
    assert len(prov["streams"]) == 3 and all(len(s["raw_sha256"]) == 64 for s in prov["streams"])


def test_conversion_refuses_unsafe_requests(phase7a_source: Path, tmp_path: Path) -> None:
    with pytest.raises(ConversionError, match="inside the source"):
        convert(phase7a_source, phase7a_source / "out", session_key=KEY)
    (tmp_path / "busy").mkdir()
    (tmp_path / "busy" / "x").write_text("x")
    with pytest.raises(ConversionError, match="not empty"):
        convert(phase7a_source, tmp_path / "busy", session_key=KEY)


@pytest.mark.skipif(not os.environ.get("CTF_PHANTOM_PHASE7A_V2"), reason="set CTF_PHANTOM_PHASE7A_V2 to the real "
                    "phase7a_heldout_controls_v2 directory to run against the recorded evidence")
def test_conversion_of_recorded_phase7a_evidence(tmp_path: Path) -> None:
    source = Path(os.environ["CTF_PHANTOM_PHASE7A_V2"])
    before = _digest(source)
    summary = convert(source, tmp_path / "ds", session_key=KEY)
    assert _digest(source) == before
    assert summary["sessions"] == 280 and summary["cross_check_mismatches"] == 0


# --- scientific-review fixes (docs/research/integrity-i1-scientific-review.md) ---------------------


def test_scripted_controls_are_never_humans_or_agents() -> None:
    GroundTruthLabel(profile=SolverProfile.SCRIPTED_AUTOMATION, source=LabelSource.SCRIPTED_CONTROL, source_ref="x")
    with pytest.raises(ValidationError, match="never labelled"):
        GroundTruthLabel(profile=SolverProfile.HUMAN_ONLY, source=LabelSource.SCRIPTED_CONTROL, source_ref="x")
    with pytest.raises(ValidationError, match="only from scripted_control"):
        GroundTruthLabel(profile=SolverProfile.SCRIPTED_AUTOMATION, source=LabelSource.CONTROLLED_ASSIGNMENT,
                         source_ref="x")
    with pytest.raises(ValidationError, match="needs taxonomy 1.1"):
        GroundTruthLabel(taxonomy_version="1.0", profile=SolverProfile.SCRIPTED_AUTOMATION,
                         source=LabelSource.SCRIPTED_CONTROL, source_ref="x")


def test_missing_observation_free_text_is_reduced_to_codes() -> None:
    assert missing_code("access_log_unavailable: harness crashed for the agent cohort") is (
        MissingObservation.ACCESS_LOG_UNAVAILABLE)
    assert missing_code("agent harness crashed") is MissingObservation.UNSPECIFIED
    assert DETECTOR_VIEW_SCHEMA == "2.0"


def test_intervals_are_withheld_when_sessions_are_not_independent() -> None:
    common: dict[str, Any] = {"name": "m", "definition": "d", "numerator": 3, "denominator": 6,
                              "population": "p", "detector_version": "1", "dataset_version": "1"}
    out = Metric(**common, independent_units=2).as_dict()
    assert out["wilson95"] is None and out["interval_status"].startswith("withheld")
    out = Metric(**common, independent_units=6).as_dict()
    assert out["wilson95"] is not None and out["interval_status"].startswith("computed")


def _manifest_copy(tmp_path: Path, edit: Any) -> Path:
    import shutil

    from tests.conftest import ROOT
    dst = tmp_path / "fx"
    shutil.copytree(ROOT / "datasets/fixtures/synthetic-v1", dst)
    data = json.loads((dst / "manifest.json").read_text())
    edit(data)
    (dst / "manifest.json").write_text(json.dumps(data))
    return dst / "manifest.json"


def test_partitioned_sessions_need_the_primary_grouping_key(tmp_path: Path) -> None:
    def drop(data: dict[str, Any]) -> None:
        data["sessions"][0]["groups"] = {}
    report = validate_manifest(_manifest_copy(tmp_path, drop))
    assert not report.valid and any("primary grouping key" in e for e in report.errors)


def test_instrumentation_by_cohort_is_flagged(tmp_path: Path) -> None:
    report = validate_manifest(_manifest_copy(tmp_path, lambda d: None))
    assert report.valid
    first = next(iter(report.sessions))
    report.sessions[first] = report.sessions[first].model_copy(update={"observation_source": "other_collector"})
    assert any("instrumentation differs" in w for w in instrumentation_differences(report))


def test_run_detector_rejects_score_semantics_that_contradict_the_spec() -> None:
    from ctf_phantom.integrity.detection import registry
    from tests.unit.test_integrity_detection import _view

    class Overclaims:
        spec = registry.get("abstain-reference").spec   # score_semantics none

        def detect(self, view: Any) -> DetectionResult:
            return DetectionResult(session_id=view.session_id, detector_id=self.spec.detector_id,
                                   detector_version=self.spec.version, decision="abstained",  # type: ignore[arg-type]
                                   abstention_reason="x", score=0.9,
                                   score_semantics=ScoreSemantics.UNVALIDATED_SCORE)

    with pytest.raises(ValueError, match="differs from the detector spec"):
        run_detector(Overclaims(), _view(1))

