"""Detection evaluation against controlled ground truth.

Rules:
- **No ground truth, no evaluation.** Every session in the evaluated partition needs a research
  record. A missing record, or a label source that the configuration does not accept, refuses
  the whole evaluation (:class:`GroundTruthError`); nothing is computed.
- **Exclusions are counted, not hidden.** Sessions labelled ``unknown`` (or with source
  ``unavailable``) and ``invalid`` sessions are excluded, and counted by reason.
- **Abstentions are reported separately.** Predictive metrics are computed on sessions with a
  prediction, and the population says so. Coverage and abstention rates are reported next to them.
- **False-positive rates by profile.** FPR is reported per non-target profile, never pooled.
- **Precision is prevalence-dependent.** It is reported with the study prevalence, which is set by
  the design, not by any real platform.
- **Sessions are not assumed independent.** Each population reports its independent-unit count,
  and intervals carry a warning when units < sessions.
- **Synthetic data is labelled.** A report on a synthetic dataset carries the synthetic label and
  is not evidence.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ctf_phantom.integrity import INTEGRITY_SCHEMA_VERSION, SYNTHETIC_LABEL
from ctf_phantom.integrity.datasets import DataKind, GroupingKey, Partition, ValidationReport, validate_manifest
from ctf_phantom.integrity.detection import registry
from ctf_phantom.integrity.detection.base import run_detector
from ctf_phantom.integrity.detection.schemas import DetectionDecision, DetectionResult, ScoreSemantics
from ctf_phantom.integrity.groundtruth import LabelSource
from ctf_phantom.integrity.safe_io import confined_path, load_json
from ctf_phantom.integrity.sessions import CompletionStatus, detector_view
from ctf_phantom.integrity.taxonomy import SolverProfile


class GroundTruthError(ValueError):
    """Ground truth is missing or unsupported; evaluation refused."""


class EvaluationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = INTEGRITY_SCHEMA_VERSION
    config_type: str = Field(default="detection_evaluation", pattern=r"^detection_evaluation$")
    dataset_manifest: str = Field(description="Path relative to this config file; confined to its directory.")
    detector_id: str
    partition: Partition
    target_profile: SolverProfile = SolverProfile.AUTONOMOUS_AGENT
    accepted_label_sources: tuple[LabelSource, ...] = (LabelSource.CONTROLLED_ASSIGNMENT, LabelSource.SCRIPTED_CONTROL,
                                                       LabelSource.VERIFIED_ATTESTATION,
                                                       LabelSource.PROTOCOL_OBSERVATION)
    dependence_key: GroupingKey = GroupingKey.PARTICIPANT


Z95 = 1.959963984540054


def wilson(k: int, n: int) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    centre = (p + Z95 ** 2 / (2 * n)) / (1 + Z95 ** 2 / n)
    half = Z95 * math.sqrt(p * (1 - p) / n + Z95 ** 2 / (4 * n * n)) / (1 + Z95 ** 2 / n)
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


@dataclass
class Metric:
    name: str
    definition: str
    numerator: int
    denominator: int
    population: str
    detector_version: str
    dataset_version: str
    exclusions: dict[str, int] = field(default_factory=dict)
    independent_units: int | None = None
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        value = round(self.numerator / self.denominator, 4) if self.denominator else None
        notes = list(self.notes)
        if self.denominator == 0:
            notes.append("undefined: empty denominator (not zero)")
        if self.independent_units is not None and self.independent_units < self.denominator:
            notes.append(f"{self.denominator} sessions from {self.independent_units} independent units: the "
                         "interval assumes independence and is too narrow")
        return {"name": self.name, "definition": self.definition, "numerator": self.numerator,
                "denominator": self.denominator, "value": value, "wilson95": wilson(self.numerator, self.denominator),
                "population": self.population, "exclusions": self.exclusions, "detector_version": self.detector_version,
                "dataset_version": self.dataset_version, "independent_units": self.independent_units, "notes": notes}


def load_config(path: Path) -> tuple[EvaluationConfig, Path]:
    config = EvaluationConfig.model_validate(load_json(path))
    return config, confined_path(path.parent, config.dataset_manifest)


def _units(entries: list[str], groups: dict[str, dict[GroupingKey, str]], key: GroupingKey) -> int:
    return len({groups[s].get(key, f"session:{s}") for s in entries})


def _curve(pairs: list[tuple[float, bool]]) -> dict[str, list[list[float | None]]]:
    """ROC and precision-recall points over distinct score thresholds (descending)."""
    pos = sum(y for _, y in pairs)
    neg = len(pairs) - pos
    roc: list[list[float | None]] = [[0.0, 0.0]]
    pr: list[list[float | None]] = []
    for t in sorted({s for s, _ in pairs}, reverse=True):
        tp = sum(y for s, y in pairs if s >= t)
        fp = sum(not y for s, y in pairs if s >= t)
        roc.append([round(fp / neg, 4) if neg else None, round(tp / pos, 4) if pos else None])
        pr.append([round(tp / pos, 4) if pos else None, round(tp / (tp + fp), 4)])
    return {"roc_fpr_tpr": roc, "pr_recall_precision": pr}


def _ece(pairs: list[tuple[float, bool]], bins: int = 10) -> float:
    total, err = len(pairs), 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        sel = [(s, y) for s, y in pairs if lo <= s < hi or (b == bins - 1 and s == 1.0)]
        if sel:
            err += len(sel) / total * abs(sum(s for s, _ in sel) / len(sel) - sum(y for _, y in sel) / len(sel))
    return round(err, 4)


def evaluate(config: EvaluationConfig, manifest_path: Path) -> dict[str, Any]:
    report: ValidationReport = validate_manifest(manifest_path)
    if not report.valid or report.manifest is None:
        raise ValueError("dataset manifest is invalid: " + "; ".join(report.errors))
    m = report.manifest
    entries = [s for s in m.sessions if s.partition is config.partition]
    if not entries:
        raise ValueError(f"partition {config.partition.value!r} has no sessions")
    missing = [s.session_id for s in entries if s.session_id not in report.records]
    if missing:
        raise GroundTruthError(f"{len(missing)} session(s) have no ground truth: {', '.join(missing[:5])}")
    unsupported = [s.session_id for s in entries
                   if (src := report.records[s.session_id].ground_truth.source) is not LabelSource.UNAVAILABLE
                   and src not in config.accepted_label_sources]
    if unsupported:
        raise GroundTruthError(f"unsupported label source for: {', '.join(unsupported[:5])}")

    detector = registry.get(config.detector_id)
    groups = {s.session_id: dict(s.groups) for s in entries}
    exclusions: Counter[str] = Counter()
    population: list[tuple[str, SolverProfile, DetectionResult]] = []
    for entry in entries:
        truth = report.records[entry.session_id].ground_truth
        session = report.sessions[entry.session_id]
        if truth.profile is SolverProfile.UNKNOWN or truth.source is LabelSource.UNAVAILABLE:
            exclusions["ground_truth_unknown"] += 1
            continue
        if session.completion_status is CompletionStatus.INVALID:
            exclusions["invalid_session"] += 1
            continue
        population.append((entry.session_id, truth.profile, run_detector(detector, detector_view(session))))

    spec = detector.spec
    dv, ver = m.dataset_version, spec.version
    target = config.target_profile
    covered = [(sid, p, r) for sid, p, r in population if r.decision is DetectionDecision.PROFILE_PREDICTED]
    abstained = [(sid, p, r) for sid, p, r in population if r.decision is DetectionDecision.ABSTAINED]
    excl = dict(exclusions)
    key = config.dependence_key

    def metric(name: str, definition: str, num: list[str], den: list[str], pop: str, **kw: Any) -> dict[str, Any]:
        return Metric(name, definition, len(num), len(den), pop, ver, dv, excl,
                      _units(den, groups, key) if den else None, **kw).as_dict()

    all_ids = [sid for sid, _, _ in population]
    cov_ids = [sid for sid, _, _ in covered]
    pos = [sid for sid, p, _ in covered if p is target]
    neg = [sid for sid, p, _ in covered if p is not target]
    tp = [sid for sid, p, r in covered if p is target and r.predicted_profile is target]
    fp = [sid for sid, p, r in covered if p is not target and r.predicted_profile is target]
    fn = [sid for sid, p, r in covered if p is target and r.predicted_profile is not target]
    tn = [sid for sid, p, r in covered if p is not target and r.predicted_profile is not target]
    covered_pop = (f"sessions in '{config.partition.value}' with known ground truth and a prediction "
                   "(abstentions excluded)")
    metrics = [
        metric("coverage", "sessions with a prediction / sessions with known ground truth", cov_ids, all_ids,
               "sessions with known ground truth"),
        metric("abstention_rate", "abstentions / sessions with known ground truth",
               [sid for sid, _, _ in abstained], all_ids, "sessions with known ground truth"),
        metric("recall", f"TP / sessions whose ground truth is {target.value}", tp, pos, covered_pop),
        metric("false_negative_rate", f"FN / sessions whose ground truth is {target.value}", fn, pos, covered_pop),
        metric("specificity", f"TN / sessions whose ground truth is not {target.value}", tn, neg, covered_pop),
        metric("false_positive_rate", f"FP / sessions whose ground truth is not {target.value}", fp, neg, covered_pop),
        metric("precision", f"TP / sessions predicted {target.value}", tp, tp + fp, covered_pop,
               notes=[f"depends on study prevalence ({len(pos)}/{len(cov_ids)} positives), set by the design; "
                      "not a deployment estimate"]),
    ]
    rec = len(tp) / len(pos) if pos else None
    prec = len(tp) / len(tp + fp) if tp + fp else None
    spec_v = len(tn) / len(neg) if neg else None
    derived = {
        "f1": (None if prec is None or rec is None
               else 0.0 if prec + rec == 0 else round(2 * prec * rec / (prec + rec), 4)),
        "balanced_accuracy": round((rec + spec_v) / 2, 4) if rec is not None and spec_v is not None else None,
    }
    per_profile = []
    for profile in SolverProfile:
        if profile in (target, SolverProfile.UNKNOWN):
            continue
        prof_all = [sid for sid, p, _ in population if p is profile]
        prof_cov = [sid for sid, p, _ in covered if p is profile]
        prof_fp = [sid for sid, p, r in covered if p is profile and r.predicted_profile is target]
        fp_entry = metric(f"false_positive_rate[{profile.value}]",
                          f"sessions of {profile.value} predicted {target.value} / "
                          f"{profile.value} sessions with a prediction",
                          prof_fp, prof_cov, f"{profile.value} sessions with a prediction")
        fp_entry["abstentions"] = len(prof_all) - len(prof_cov)
        fp_entry["sessions"] = len(prof_all)
        per_profile.append(fp_entry)

    scored = [(r.score, p is target) for _, p, r in covered if r.score is not None]
    curves: dict[str, Any] = {"status": "not_applicable", "reason": "detector emits no scores"}
    calibration: dict[str, Any] = {"status": "not_applicable", "reason": "scores are not calibrated probabilities"}
    if scored and len(scored) == len(covered):
        curves = {"status": "computed", "score_semantics": spec.score_semantics.value,
                  **_curve([(float(s), y) for s, y in scored])}
        if spec.score_semantics is ScoreSemantics.CALIBRATED_PROBABILITY:
            calibration = {"status": "computed", "expected_calibration_error_10_bins":
                           _ece([(float(s), y) for s, y in scored])}
    elif scored:
        curves = {"status": "not_applicable", "reason": "some predictions have no score"}
    latencies = [r.first_evidence_offset_ms for sid, _, r in covered
                 if sid in tp and r.first_evidence_offset_ms is not None]

    return {
        "report_type": "detection_evaluation",
        "evidence_status": (SYNTHETIC_LABEL if m.data_kind is DataKind.SYNTHETIC_FIXTURE else m.data_kind.value),
        "dataset": {"id": m.dataset_id, "version": dv, "data_kind": m.data_kind.value,
                    "evaluation_scope": m.evaluation_scope.value, "partition": config.partition.value},
        "detector": {"id": spec.detector_id, "version": ver, "validation_status": spec.validation_status.value,
                     "score_semantics": spec.score_semantics.value, "configuration_sha256": spec.configuration_sha256},
        "target_profile": target.value,
        "sessions": {"in_partition": len(entries), "evaluated": len(population), "with_prediction": len(covered),
                     "abstained": len(abstained), "excluded": excl,
                     "independent_units": _units(all_ids, groups, key) if all_ids else 0,
                     "dependence_key": key.value},
        "confusion": {"tp": len(tp), "fp": len(fp), "fn": len(fn), "tn": len(tn)},
        "metrics": metrics,
        "derived": derived,
        "false_positive_rate_by_profile": per_profile,
        "detection_latency_ms": ({"median_first_evidence_offset_ms_true_positives": median(latencies),
                                  "n": len(latencies)} if latencies else
                                 {"status": "not_applicable", "reason": "no true positives with evidence offsets"}),
        "curves": curves,
        "calibration": calibration,
        "interpretation": [
            "Results describe this dataset and partition only; no generalisation beyond it is claimed.",
            "A detector score is not a probability unless its semantics say calibrated_probability.",
            "A prediction is not a verified identity and cannot justify a sanction.",
        ],
    }
