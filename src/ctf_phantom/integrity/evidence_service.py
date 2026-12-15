"""Read-only evidence service for the integrity explorer (Studio integration point).

This module is the data layer for the lightweight evidence explorer in docs/integrity-studio.md.
It is framework-free on purpose. The Research Studio prototype (FastAPI, ``/api/v1``, GET-only,
loopback-only) can expose each function as a GET route. A second web server is not needed.

Rules:
- **Read only.** It opens files under configured roots through ``safe_io`` (no symlinks, size
  limits, confinement) and never writes.
- **Observations and annotations are separate.** A session view returns ``observations``
  (events as recorded) and ``annotations`` (derived events, completeness codes, validation
  findings) under separate keys.
- **No ground truth in ordinary views.** Research records are only returned by
  :func:`research_view`, which must be called explicitly with ``research_mode=True``.
- **Evidence status is always shown**: synthetic, scripted, empirical, historical, missing,
  unvalidated or unknown. Synthetic and scripted data are never shown as human evidence.
- **Plain data only.** Every value is JSON data. Nothing is pre-rendered HTML; the client must
  render values as text (the Studio's React views escape by default).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from ctf_phantom.integrity import SYNTHETIC_LABEL
from ctf_phantom.integrity.datasets import DataKind, ValidationReport, validate_manifest
from ctf_phantom.integrity.detection import registry
from ctf_phantom.integrity.diagnostics import diagnose
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.safe_io import UnsafeArtifactError
from ctf_phantom.integrity.sessions import DataCompleteness, SessionArtifact, effective_coverage, missing_code
from ctf_phantom.integrity.taxonomy import SolverProfile

SERVICE_VERSION = "1.1"   # 1.1: coverage, cohorts, diagnostics, research maturity
MAX_MANIFESTS = 200
MAX_PAGE = 200


class EvidenceStatus(StrEnum):
    SYNTHETIC = "synthetic"        # development fixture; never evidence
    SCRIPTED = "scripted"          # controlled automation evidence (no human, no AI)
    EMPIRICAL = "empirical"        # collected under a study protocol
    HISTORICAL = "historical"      # converted from earlier experiments
    MISSING = "missing"            # the artifact or its observations are absent
    UNVALIDATED = "unvalidated"    # failed or not yet passed validation
    UNKNOWN = "unknown"


class ResearchModeRequired(PermissionError):
    pass


@dataclass(frozen=True)
class _Dataset:
    key: str
    manifest_path: Path
    report: ValidationReport


def _status(report: ValidationReport) -> EvidenceStatus:
    m = report.manifest
    if m is None or not report.valid:
        return EvidenceStatus.UNVALIDATED
    if m.data_kind is DataKind.SYNTHETIC_FIXTURE:
        return EvidenceStatus.SYNTHETIC
    if {c.profile for c in m.cohorts} == {SolverProfile.SCRIPTED_AUTOMATION}:
        return EvidenceStatus.SCRIPTED
    return EvidenceStatus.EMPIRICAL if m.data_kind is DataKind.EMPIRICAL else EvidenceStatus.HISTORICAL


class EvidenceService:
    def __init__(self, roots: list[Path]) -> None:
        self.roots = [r.resolve() for r in roots]
        self._datasets: dict[str, _Dataset] | None = None

    # -- discovery ---------------------------------------------------------------------------------
    def _load(self) -> dict[str, _Dataset]:
        if self._datasets is None:
            found: dict[str, _Dataset] = {}
            for root in self.roots:
                for path in sorted(root.rglob("manifest.json"))[:MAX_MANIFESTS]:
                    if path.is_symlink() or "invalid" in path.relative_to(root).parts:
                        continue
                    try:
                        report = validate_manifest(path)
                    except (UnsafeArtifactError, ValueError, OSError):
                        continue
                    key = report.manifest.dataset_id if report.manifest else path.parent.name
                    found.setdefault(key, _Dataset(key=key, manifest_path=path, report=report))
            self._datasets = found
        return self._datasets

    def _dataset(self, dataset_id: str) -> _Dataset:
        try:
            return self._load()[dataset_id]
        except KeyError:
            raise KeyError(f"unknown dataset {dataset_id!r}") from None

    # -- views -------------------------------------------------------------------------------------
    def overview(self) -> dict[str, Any]:
        datasets = self._load().values()
        by_status: dict[str, int] = {}
        sessions_by_status: dict[str, int] = {}
        for d in datasets:
            s = _status(d.report).value
            by_status[s] = by_status.get(s, 0) + 1
            sessions_by_status[s] = sessions_by_status.get(s, 0) + len(d.report.sessions)
        return {
            "service_version": SERVICE_VERSION, "datasets_by_evidence_status": by_status,
            "sessions_by_evidence_status": sessions_by_status,
            "empirical_sessions": sessions_by_status.get(EvidenceStatus.EMPIRICAL.value, 0),
            "detectors": len(registry.detector_ids()),
            "validated_detectors": sum(1 for i in registry.detector_ids()
                                       if registry.get(i).spec.validation_status.value != "unvalidated"),
            "datasets_by_evidence_category": _categories(datasets),
            "statements": [
                "No human participant sessions have been collected.",
                "No detector is validated; no detection effectiveness is claimed.",
                "Synthetic fixtures are not evidence. Scripted controls are controlled automation evidence only.",
                "Exploratory agents are not Phase 6 qualified; they do not represent capable CTF-solving agents.",
                "Instrumentation equivalence is a precondition for comparison, not evidence of detection.",
            ],
        }

    def maturity(self) -> list[dict[str, str]]:
        """Research maturity by stage, as recorded (docs/research/integrity-i2-instrumentation-parity.md §9).

        Fixed statements, not computed claims: they change only when the documented evidence changes."""
        return [dict(zip(("stage", "status", "basis"), row, strict=True)) for row in RESEARCH_MATURITY]

    def diagnostics(self, dataset_id: str, *, research_mode: bool = False) -> dict[str, Any]:
        """Observation diagnostics for one dataset (data quality; never evidence about solvers).

        Cohorts are grouped by ground truth, so this is a research view."""
        if not research_mode:
            raise ResearchModeRequired("diagnostics group sessions by ground truth; use research mode")
        d = self._dataset(dataset_id)
        m = d.report.manifest
        units: dict[str, str] = {}
        if m is not None and m.grouping_keys:
            units = {e.session_id: e.groups[m.grouping_keys[0]] for e in m.sessions if m.grouping_keys[0] in e.groups}
        report = diagnose(d.report.sessions, d.report.records, units)
        report["dataset_id"] = dataset_id
        report["evidence_status"] = _status(d.report).value
        return report

    def datasets(self) -> list[dict[str, Any]]:
        out = []
        for d in self._load().values():
            m = d.report.manifest
            out.append({
                "dataset_id": d.key, "evidence_status": _status(d.report).value,
                "evidence_label": m.evidence_label if m else None,
                "data_kind": m.data_kind.value if m else None, "dataset_version": m.dataset_version if m else None,
                "evidence_category": m.evidence_category.value if m and m.evidence_category else None,
                "sessions": len(d.report.sessions), "valid": d.report.valid,
                "errors": d.report.errors[:20], "warnings": _public_warnings(d.report.warnings)[:20],
                "partitions": {k.value: v for k, v in m.session_counts.items()} if m else {},
                "grouping_keys": [g.value for g in m.grouping_keys] if m else [],
                "known_limitations": list(m.known_limitations) if m else [],
            })
        return out

    def sessions(self, dataset_id: str, *, completeness: str | None = None, event_type: str | None = None,
                 search: str | None = None, offset: int = 0, limit: int = 50) -> dict[str, Any]:
        d = self._dataset(dataset_id)
        rows = []
        for sid, s in sorted(d.report.sessions.items()):
            if completeness and s.data_completeness.value != completeness:
                continue
            if event_type and not any(e.event_type.value == event_type for e in s.events):
                continue
            if search and not any(search in str(e.metadata.get("path", "")) for e in s.events) and search not in sid:
                continue
            rows.append({"session_id": sid, "events": len(s.events), "data_completeness": s.data_completeness.value,
                         "completion_status": s.completion_status.value, "observation_mode": s.observation_mode.value,
                         "observation_source": s.observation_source,
                         "missing": sorted({missing_code(m).value for m in s.missing_observations})})
        limit = max(1, min(limit, MAX_PAGE))
        return {"dataset_id": dataset_id, "evidence_status": _status(d.report).value, "total": len(rows),
                "offset": offset, "limit": limit, "items": rows[offset:offset + limit]}

    def session(self, dataset_id: str, session_id: str) -> dict[str, Any]:
        d = self._dataset(dataset_id)
        s = d.report.sessions.get(session_id)
        if s is None:
            raise KeyError(f"unknown session {session_id!r}")
        return _session_view(s, _status(d.report))

    def detectors(self) -> list[dict[str, Any]]:
        out = []
        for detector_id in registry.detector_ids():
            spec = registry.get(detector_id).spec
            out.append({"detector_id": spec.detector_id, "version": spec.version,
                        "validation_status": spec.validation_status.value,
                        "score_semantics": spec.score_semantics.value, "output_semantics": spec.output_semantics,
                        "required_observations": list(spec.required_observations),
                        "supported_input_schema": spec.supported_input_schema,
                        "limitations": list(spec.limitations), "configuration_sha256": spec.configuration_sha256})
        return out

    def evidence(self, dataset_id: str, session_id: str, seq: int) -> dict[str, Any]:
        """Evidence inspector: one event, its provenance reference and what was derived from it."""
        s = self._dataset(dataset_id).report.sessions.get(session_id)
        ev = next((e for e in s.events if e.seq == seq), None) if s is not None else None
        if ev is None:
            raise KeyError("unknown session or event")
        derived = [e.seq for e in s.events if e.metadata.get("derived_from_seq") == seq] if s else []
        return {"session_id": session_id, "seq": seq, "event_type": ev.event_type.value,
                "source": ev.source.value, "metadata": dict(ev.metadata),
                "provenance": ev.provenance.model_dump(mode="json") if ev.provenance else None,
                "derived_events": derived,
                "note": "Provenance points to the raw record by index and SHA-256; raw content is not served."}

    def research_view(self, dataset_id: str, *, research_mode: bool = False) -> dict[str, Any]:
        """Ground truth and cohort labels. Never part of an ordinary view."""
        if not research_mode:
            raise ResearchModeRequired("ground truth is available only in explicit research mode")
        d = self._dataset(dataset_id)
        m = d.report.manifest
        return {"dataset_id": dataset_id, "layer": "research_oracle", "evidence_status": _status(d.report).value,
                "cohorts": [c.model_dump(mode="json") for c in m.cohorts] if m else [],
                "labels": {sid: {"profile": r.ground_truth.profile.value, "source": r.ground_truth.source.value,
                                 "agent_cohort": r.agent_cohort.value if r.agent_cohort else None}
                           for sid, r in sorted(d.report.records.items())},
                "warning": "Research-only. Do not show alongside detector output without blinding."}


RESEARCH_MATURITY: tuple[tuple[str, str, str], ...] = (
    ("I1 integrity foundation", "software-tested", "committed d80ade7; unit tests"),
    ("I2 controlled observation", "software-tested",
     "collector 2.0 with instrumentation parity tests; uncommitted pending owner review"),
    ("I3 agent detection", "proposed", "no detector predicts; no qualified agent cohort"),
    ("I4 selective mitigation", "proposed", "design records only"),
    ("I5 integrity studio", "implemented (backend service); views proposed", "Studio prototype not yet wired"),
    ("I6 cross-challenge generalisation", "not started", "Phantom-001 only"),
    ("Qualified agent cohort", "blocked", "no configuration has passed Phase 6 (qwen3:8b Q5 2/5)"),
    ("Exploratory agent cohort", "proposed", "protocol draft 0.1; 5 historical qwen3:8b traces only"),
    ("Human participant cohorts", "blocked", "requires ethics approval and consent; none collected"),
)


def _public_warnings(warnings: list[str]) -> list[str]:
    """Instrumentation warnings name cohorts (research grouping); ordinary views get a generic notice."""
    out, hidden = [], False
    for w in warnings:
        if w.startswith(("instrumentation differs", "comparability limitation")):
            hidden = True
        else:
            out.append(w)
    if hidden:
        out.append("instrumentation differs between groups of sessions; see diagnostics in research mode")
    return out


def _categories(datasets: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for d in datasets:
        m = d.report.manifest
        key = m.evidence_category.value if m and m.evidence_category else "unspecified"
        out[key] = out.get(key, 0) + 1
    return out


def _session_view(s: SessionArtifact, status: EvidenceStatus) -> dict[str, Any]:
    offsets: dict[int, float | None] = {}
    for e in s.events:
        value = e.metadata.get("t_offset_ms")
        offsets[e.seq] = float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None
    observations: list[dict[str, Any]] = []
    annotations: list[dict[str, Any]] = []
    for e in s.events:
        row = {"seq": e.seq, "event_type": e.event_type.value, "source": e.source.value,
               "t_offset_ms": offsets.get(e.seq),
               "metadata": {k: v for k, v in e.metadata.items() if k not in ("t_offset_ms", "derived")},
               "provenance": e.provenance.ref if e.provenance else None}
        (annotations if e.metadata.get("derived") else observations).append(row)
    if s.synthetic:
        status = EvidenceStatus.SYNTHETIC
    elif s.data_completeness is DataCompleteness.MISSING:
        status = EvidenceStatus.MISSING
    return {
        "session_id": s.session_id, "challenge_id": s.challenge_id, "evidence_status": status.value,
        "evidence_label": SYNTHETIC_LABEL if s.synthetic else None,
        "observation_source": s.observation_source, "observation_mode": s.observation_mode.value,
        "completion_status": s.completion_status.value, "data_completeness": s.data_completeness.value,
        "missing_observations": list(s.missing_observations),
        "coverage": {k.value: v.value for k, v in effective_coverage(s).items()},
        "coverage_declared": s.coverage is not None,
        "collection": s.collection.model_dump(mode="json") if s.collection else None,
        "provenance": [p.model_dump(mode="json") for p in s.provenance],
        "observations": observations, "annotations": annotations,
        "event_types": sorted({e.event_type.value for e in s.events}),
        "timing": "relative offsets only" if any(o is not None for o in offsets.values()) else "order only",
        "known_event_types": [t.value for t in EventType],
    }
