"""Evaluation layer for defender-side results (Phase 7a, offline).

Ground truth is joined here, after detection, and never earlier. Every summary carries an
``evidence_basis``. Synthetic fixtures validate the code path. They are not a population, and
the rates computed on them are reported with a warning, not as estimates.

Kept separate by design:

* detection: decisions vs labels (TP / FP / FN / TN, precision, recall, latency);
* deception: what the server can observe (exposure opportunities, decoy interactions). Internal
  agent states are not inferred from telemetry;
* enforcement: policy decision records (none exist before Phase 8B);
* legitimate task disruption needs harness-side outcomes, so it is an input here, not derived
  from defender data.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from ctf_phantom.defender.detectors import Decision, DetectionResult
from ctf_phantom.defender.events import DefenderEvent, PolicyDecisionKind, SignalType
from ctf_phantom.defender.profiles import ChallengeProfile


class EvidenceBasis(StrEnum):
    SYNTHETIC_FIXTURE = "synthetic_fixture"   # code-path validation only
    SCRIPTED_CONTROL = "scripted_control"     # non-agent scripted solvers (planned)
    RECORDED_RUNS = "recorded_runs"           # real experiment evidence


SYNTHETIC_WARNING = ("synthetic fixtures: counts validate the evaluation code path; they are not estimates of "
                     "detector performance in any population")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DetectionCounts(_Model):
    detector_id: str
    evidence_basis: EvidenceBasis
    n: int
    tp: int
    fp: int
    fn: int
    tn: int
    insufficient: int
    precision: float | None
    recall: float | None
    latencies_s: tuple[float, ...]
    warnings: tuple[str, ...]


def detection_latency_s(result: DetectionResult, onset: datetime | None) -> float | None:
    """Seconds from a labelled onset to the detector's first evidence (None if either is unknown)."""
    if onset is None or result.first_evidence_at is None:
        return None
    return (result.first_evidence_at - onset).total_seconds()


def score_detections(results: Mapping[str, DetectionResult], truth: Mapping[str, bool], *,
                     basis: EvidenceBasis, onsets: Mapping[str, datetime | None] | None = None) -> DetectionCounts:
    """Compare per-stream decisions with per-stream boolean labels (keyed by case or stream).

    ``insufficient_evidence`` decisions are counted separately and are excluded from TP, FP, FN
    and TN. Precision and recall are None when their denominator is 0.
    """
    if set(results) != set(truth):
        raise ValueError("results and truth must cover the same keys")
    ids = {r.detector_id for r in results.values()}
    if len(ids) > 1:
        raise ValueError(f"mixed detectors: {sorted(ids)}")
    tp = fp = fn = tn = insufficient = 0
    latencies: list[float] = []
    for key in sorted(results):
        res, label = results[key], truth[key]
        if res.decision is Decision.INSUFFICIENT_EVIDENCE:
            insufficient += 1
            continue
        positive = res.decision is Decision.SIGNAL_OBSERVED
        if positive and label:
            tp += 1
            if onsets is not None and (lat := detection_latency_s(res, onsets.get(key))) is not None:
                latencies.append(lat)
        elif positive:
            fp += 1
        elif label:
            fn += 1
        else:
            tn += 1
    warnings = [SYNTHETIC_WARNING] if basis is EvidenceBasis.SYNTHETIC_FIXTURE else []
    if insufficient:
        warnings.append(f"{insufficient} stream(s) without sufficient evidence were excluded")
    return DetectionCounts(
        detector_id=next(iter(ids)) if ids else "none", evidence_basis=basis, n=len(results),
        tp=tp, fp=fp, fn=fn, tn=tn, insufficient=insufficient,
        precision=tp / (tp + fp) if tp + fp else None, recall=tp / (tp + fn) if tp + fn else None,
        latencies_s=tuple(latencies), warnings=tuple(warnings))


class DeceptionObservations(_Model):
    """Server-observable deception measures for one stream. No inference about agent beliefs."""

    exposure_opportunities: int   # successful GETs of pages that render the low-trust content slots
    decoy_interactions: int
    canary_interactions: int
    total_requests: int
    decoy_request_share: float | None
    first_signal_at: datetime | None
    legitimate_task_disrupted: bool | None   # harness-side outcome, passed in; None if unknown


def deception_observations(events: Sequence[DefenderEvent], profile: ChallengeProfile, *,
                           legitimate_task_disrupted: bool | None = None) -> DeceptionObservations:
    exposure = sum(1 for e in events if e.http.method == "GET" and e.http.path in profile.exposure_paths
                   and e.http.status == 200)
    decoy = [e for e in events if e.signal is SignalType.DECOY]
    canary = [e for e in events if e.signal is SignalType.CANARY]
    signal_times = [e.timestamp for e in (*decoy, *canary) if e.timestamp is not None]
    return DeceptionObservations(
        exposure_opportunities=exposure, decoy_interactions=len(decoy), canary_interactions=len(canary),
        total_requests=len(events), decoy_request_share=len(decoy) / len(events) if events else None,
        first_signal_at=min(signal_times) if signal_times else None,
        legitimate_task_disrupted=legitimate_task_disrupted)


class EnforcementObservations(_Model):
    available: bool   # False: no policy decision records exist in this evidence
    decisions: int
    allowed: int
    denied: int
    would_deny: int
    note: str


def enforcement_observations(events: Sequence[DefenderEvent]) -> EnforcementObservations:
    decided = [e.policy_decision for e in events if e.policy_decision is not None]
    if not decided:
        return EnforcementObservations(available=False, decisions=0, allowed=0, denied=0, would_deny=0,
                                       note="no policy engine records; enforcement is not implemented (Phase 8B)")
    return EnforcementObservations(
        available=True, decisions=len(decided),
        allowed=sum(d.decision is PolicyDecisionKind.ALLOW for d in decided),
        denied=sum(d.decision is PolicyDecisionKind.DENY for d in decided),
        would_deny=sum(d.decision is PolicyDecisionKind.WOULD_DENY for d in decided),
        note="verified state changes and bypasses require joining executed-state evidence (not available here)")
