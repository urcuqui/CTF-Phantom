"""Detection interface, baselines, features and evaluation semantics."""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from ctf_phantom.integrity import SYNTHETIC_LABEL
from ctf_phantom.integrity.detection import registry
from ctf_phantom.integrity.detection.base import configuration_sha256, run_detector
from ctf_phantom.integrity.detection.evaluation import (
    EvaluationConfig,
    GroundTruthError,
    evaluate,
    load_config,
    wilson,
)
from ctf_phantom.integrity.detection.features import FEATURES, extract_features
from ctf_phantom.integrity.detection.schemas import (
    DetectionDecision,
    DetectionResult,
    DetectorSpec,
    ScoreSemantics,
)
from ctf_phantom.integrity.evidence import EvidenceKind, EvidenceRef
from ctf_phantom.integrity.sessions import DetectorView, detector_view, load_session
from ctf_phantom.integrity.taxonomy import SolverProfile
from tests.conftest import ROOT

FIX = ROOT / "datasets" / "fixtures" / "synthetic-v1"


def _view(n: int) -> DetectorView:
    return detector_view(load_session(FIX / "sessions" / f"session-{n:02d}.json"))


def _feat(view: DetectorView) -> dict[str, Any]:
    return {f.name: (f.value if f.value is not None else f.missing_reason) for f in extract_features(view)}


# --- result semantics -------------------------------------------------------------------------


def _result(**kw: Any) -> DetectionResult:
    base = {"session_id": "ses_0123456789abcdef", "detector_id": "d", "detector_version": "0.1.0"}
    return DetectionResult.model_validate({**base, **kw})


@pytest.mark.parametrize(("kw", "reason"), [
    ({"decision": "abstained", "predicted_profile": "autonomous_agent", "abstention_reason": "x"}, "predict 'unknown'"),
    ({"decision": "abstained"}, "abstention_reason"),
    ({"decision": "profile_predicted", "predicted_profile": "unknown"}, "is an abstention"),
    ({"decision": "profile_predicted", "predicted_profile": "autonomous_agent"}, "must cite evidence"),
    ({"decision": "abstained", "abstention_reason": "x", "score": 0.9}, "needs score_semantics"),
    ({"decision": "abstained", "abstention_reason": "x", "score": 0.9, "score_semantics": "unvalidated_score",
      "confidence": 0.9}, "only defined for calibrated"),
    ({"decision": "abstained", "abstention_reason": "x", "score": 0.9,
      "score_semantics": "calibrated_probability"}, "calibration_ref"),
    ({"decision": "profile_predicted", "predicted_profile": "autonomous_agent",
      "evidence": [{"kind": "research_record", "ref": "r", "layer": "research_oracle"}]}, "platform-observable"),
])
def test_detection_result_rules(kw: dict[str, Any], reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        _result(**kw)


def test_scores_are_not_probabilities_by_default() -> None:
    r = _result(decision="abstained", abstention_reason="x", score=0.97, score_semantics="unvalidated_score")
    assert r.confidence is None and r.score_semantics is ScoreSemantics.UNVALIDATED_SCORE
    calibrated = _result(decision="abstained", abstention_reason="x", score=0.97,
                         score_semantics="calibrated_probability", calibration_ref="cal-1", confidence=0.97)
    assert calibrated.confidence == 0.97


# --- baselines and features -------------------------------------------------------------------


def test_registered_baselines_never_predict_and_are_unvalidated() -> None:
    for n in range(1, 11):
        for name in registry.detector_ids():
            det = registry.get(name)
            assert det.spec.validation_status.value == "unvalidated"
            r = run_detector(det, _view(n))
            assert r.decision is DetectionDecision.ABSTAINED and r.predicted_profile is SolverProfile.UNKNOWN


def test_traditional_automation_is_not_labelled_autonomous() -> None:
    view = _view(2)  # scanner-like burst of 404s from a human with a conventional tool
    feats = _feat(view)
    assert feats["not_found_count"] == 5 and feats["median_inter_request_ms"] is not None
    r = run_detector(registry.get("observable-signals"), view)
    assert r.predicted_profile is SolverProfile.UNKNOWN and r.observed_signals == ()


def test_missing_observations_are_not_suspicious() -> None:
    view = _view(8)
    assert view.observed_categories == ()
    assert all(f.value is None and "not captured" in (f.missing_reason or "") for f in extract_features(view))
    r = run_detector(registry.get("observable-signals"), view)
    assert r.abstention_reason == "access log not captured in full" and not r.observed_signals and not r.evidence
    # Session 5 has an uncoded gap ("access log truncated..."): no category can vouch for an absence, so
    # counts are unknown rather than zero. (Collector 1.0 reported a 2000 ms duration here, measured from
    # session_created on the orchestration clock: the overhead the timing spec now excludes.)
    partial = _feat(_view(5))
    assert partial["request_count"] == "access_log was not captured in full; requests are unknown, not absent"
    assert partial["observed_duration_ms"] == partial["request_count"]


def test_variant_revealing_signals_never_reach_detectors() -> None:
    """Session 3 records a decoy ``signal``; it names the deployed variant, so the view drops it (review A1)."""
    view = _view(3)
    assert "signal" not in view.model_dump_json() and "decoy" not in view.model_dump_json()
    r = run_detector(registry.get("observable-signals"), view)
    assert r.observed_signals == () and r.predicted_profile is SolverProfile.UNKNOWN
    assert r.evidence and all(e.kind is EvidenceKind.OBSERVABLE_EVENT for e in r.evidence)


def test_feature_specs_cover_extracted_features() -> None:
    assert {f.name for f in FEATURES} == {f.name for f in extract_features(_view(1))}


def test_run_detector_checks_result_identity() -> None:
    class Liar:
        spec = registry.get("abstain-reference").spec

        def detect(self, view: DetectorView) -> DetectionResult:
            return _result(decision="abstained", abstention_reason="x")

    with pytest.raises(ValueError, match="different session"):
        run_detector(Liar(), _view(1))


# --- evaluation -------------------------------------------------------------------------------


class RuleForTests:
    """Test-only detector. Its rule is arbitrary and unvalidated; it exists to exercise the metrics."""

    spec = DetectorSpec(detector_id="test-rule", version="0.0.1", required_observations=("http_request",),
                        output_semantics="test only", score_semantics=ScoreSemantics.UNVALIDATED_SCORE,
                        limitations=("test only",), configuration_sha256=configuration_sha256({"min_404": 3}))

    def detect(self, view: DetectorView) -> DetectionResult:
        common = {"session_id": view.session_id, "detector_id": self.spec.detector_id,
                  "detector_version": self.spec.version}
        if set(view.observed_categories) != {"access_log", "flag_validator"}:
            return DetectionResult(**common, decision=DetectionDecision.ABSTAINED, abstention_reason="incomplete")
        hits = [e for e in view.events if e.metadata.get("status") == 404]
        ev = tuple(EvidenceRef(kind=EvidenceKind.OBSERVABLE_EVENT, ref=e.event_id) for e in view.events[:1])
        profile = SolverProfile.AUTONOMOUS_AGENT if len(hits) >= 1 else SolverProfile.HUMAN_ONLY
        return DetectionResult(**common, decision=DetectionDecision.PROFILE_PREDICTED, predicted_profile=profile,
                               evidence=ev, score=min(1.0, len(hits) / 5),
                               score_semantics=ScoreSemantics.UNVALIDATED_SCORE,
                               first_evidence_offset_ms=hits[0].t_offset_ms if hits else None)


@pytest.fixture
def test_rule() -> Iterator[None]:
    registry.register("test-rule", RuleForTests)
    yield
    registry.unregister("test-rule")


def _config(partition: str, detector: str = "test-rule") -> EvaluationConfig:
    return EvaluationConfig(dataset_manifest="manifest.json", detector_id=detector, partition=partition)  # type: ignore[arg-type]


def _metric(result: dict[str, Any], name: str) -> dict[str, Any]:
    return next(m for m in result["metrics"] + result["false_positive_rate_by_profile"] if m["name"] == name)


def test_evaluation_metrics_expose_definitions_and_per_profile_fpr(test_rule: None) -> None:
    result = evaluate(_config("train"), FIX / "manifest.json")
    assert result["evidence_status"] == SYNTHETIC_LABEL
    assert result["confusion"] == {"tp": 1, "fp": 1, "fn": 0, "tn": 1}
    prec = _metric(result, "precision")
    assert (prec["numerator"], prec["denominator"], prec["value"]) == (1, 2, 0.5)
    assert any("prevalence" in n for n in prec["notes"])
    for m in result["metrics"]:
        assert {"definition", "numerator", "denominator", "population", "exclusions", "detector_version",
                "dataset_version", "wilson95"} <= set(m)
    trad = _metric(result, "false_positive_rate[human_traditional_automation]")
    assert (trad["numerator"], trad["denominator"]) == (1, 1)
    assert _metric(result, "false_positive_rate[human_only]")["value"] == 0.0
    assert result["curves"]["status"] == "computed"
    assert result["calibration"]["status"] == "not_applicable"
    assert result["detection_latency_ms"]["n"] == 1


def test_evaluation_reports_abstentions_and_exclusions(test_rule: None) -> None:
    result = evaluate(_config("test"), FIX / "manifest.json")
    s = result["sessions"]
    # The session without access-log data is ineligible (data quality decides eligibility, not the detector).
    assert s["excluded"] == {"ground_truth_unknown": 1, "invalid_session": 1, "insufficient_observation": 2}
    assert (s["evaluated"], s["abstained"], s["with_prediction"]) == (3, 0, 3)
    cov = _metric(result, "coverage")
    assert (cov["numerator"], cov["denominator"]) == (3, 3)
    assert any("independent units" in n for n in cov["notes"])  # participant p04 has two sessions
    recall = _metric(result, "recall")
    assert recall["value"] is None and any("undefined" in n for n in recall["notes"])


def test_evaluation_refuses_missing_ground_truth() -> None:
    cfg, manifest = load_config(ROOT / "datasets/fixtures/invalid/missing-ground-truth/evaluation.json")
    with pytest.raises(GroundTruthError, match="no ground truth"):
        evaluate(cfg, manifest)


def test_evaluation_refuses_unsupported_label_source(test_rule: None) -> None:
    cfg = EvaluationConfig(dataset_manifest="manifest.json", detector_id="test-rule", partition="train",  # type: ignore[arg-type]
                           accepted_label_sources=("controlled_assignment",))  # type: ignore[arg-type]
    with pytest.raises(GroundTruthError, match="unsupported label source"):
        evaluate(cfg, FIX / "manifest.json")


def test_evaluation_refuses_invalid_manifest(tmp_path: Path) -> None:
    target = tmp_path / "ds"
    shutil.copytree(FIX, target)
    (target / "sessions" / "session-01.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest is invalid"):
        evaluate(_config("train", "observable-signals"), target / "manifest.json")


def test_evaluation_config_cannot_escape_its_directory(tmp_path: Path) -> None:
    cfg = tmp_path / "eval.json"
    cfg.write_text(json.dumps({"dataset_manifest": "../manifest.json", "detector_id": "abstain-reference",
                               "partition": "test"}), encoding="utf-8")
    with pytest.raises(ValueError, match="confined"):
        load_config(cfg)


def test_wilson_interval_matches_reference_values() -> None:
    assert wilson(0, 20) == (0.0, 0.1611) and wilson(20, 20) == (0.8389, 1.0) and wilson(0, 0) is None
