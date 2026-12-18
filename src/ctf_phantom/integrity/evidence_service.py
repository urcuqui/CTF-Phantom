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

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from ctf_phantom.integrity import SYNTHETIC_LABEL
from ctf_phantom.integrity.datasets import DataKind, EvidenceCategory, ValidationReport, validate_manifest
from ctf_phantom.integrity.detection import registry
from ctf_phantom.integrity.detection.features import FEATURE_CONTRACT_VERSION, extract_features
from ctf_phantom.integrity.diagnostics import ANALYSES, _group_summary, comparability, diagnose
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.safe_io import UnsafeArtifactError
from ctf_phantom.integrity.sessions import (
    DETECTOR_VIEW_SCHEMA,
    DataCompleteness,
    SessionArtifact,
    detector_view,
    effective_coverage,
    missing_code,
)
from ctf_phantom.integrity.taxonomy import SolverProfile

SERVICE_VERSION = "1.3"   # 1.1: coverage, diagnostics, maturity; 1.2: research overview, dataset comparison;
                          # 1.3: population descriptors, Behavioural Comparison Lab
MAX_COMPARE = 6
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
            loaded: list[tuple[str, str | None, Path, ValidationReport]] = []
            for root in self.roots:
                for path in sorted(root.rglob("manifest.json"))[:MAX_MANIFESTS]:
                    if path.is_symlink() or "invalid" in path.relative_to(root).parts:
                        continue
                    try:
                        report = validate_manifest(path)
                    except (UnsafeArtifactError, ValueError, OSError):
                        continue
                    m = report.manifest
                    loaded.append((m.dataset_id if m else path.parent.name, m.dataset_version if m else None,
                                   path, report))
            # Two versions of one dataset id (e.g. a re-conversion) are both listed, as "<id>@<version>".
            ids = Counter(i for i, _, _, _ in loaded)
            found: dict[str, _Dataset] = {}
            for dataset_id, version, path, report in loaded:
                key = dataset_id if ids[dataset_id] == 1 else f"{dataset_id}@{version or path.parent.name}"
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
        """Research maturity by area, as recorded (docs/research/integrity-i3a-behavioural-characterization.md §9).

        Fixed statements, not computed claims: they change only when the documented evidence changes."""
        return [dict(zip(("stage", "status", "basis"), row, strict=True)) for row in RESEARCH_MATURITY]

    def research_overview(self) -> dict[str, Any]:
        """Research Overview view: what exists, at which maturity level, computed from the datasets present.

        Sessions are counted by the manifest's declared evidence category (a dataset-level declaration,
        not a per-session label). Comparisons between datasets report dimension statuses only."""
        datasets = [d for d in self._load().values() if d.report.valid and d.report.manifest is not None]
        comparisons = []
        scripted = [d for d in datasets if _category(d) == EvidenceCategory.SCRIPTED_AUTOMATION.value]
        agents = [d for d in datasets if _category(d) in (EvidenceCategory.EXPLORATORY_AGENT.value,
                                                          EvidenceCategory.QUALIFIED_AGENT.value)]
        for a in scripted:
            for b in agents:
                verdict = self._compare([a, b], "descriptive")
                comparisons.append({"datasets": [a.key, b.key], "verdict": verdict["verdict"],
                                    "instrumentation_compatible": verdict["instrumentation_compatible"],
                                    "dimensions": {k: v["status"] for k, v in verdict["dimensions"].items()}})
        def available(cat: EvidenceCategory) -> dict[str, Any]:
            # Per dataset, never summed: datasets may re-record the same scripts or re-export the same runs.
            rows = [{"dataset_id": d.key, "sessions": len(d.report.sessions), "population": _population(d),
                     "independent_units": _units_count(d.report)} for d in datasets if _category(d) == cat.value]
            return {"available": any(r["sessions"] for r in rows), "datasets": rows,
                    "largest_dataset_units": max((r["independent_units"] or 0 for r in rows), default=0)}
        return {
            "service_version": SERVICE_VERSION, "levels": list(MATURITY_LEVELS),
            "maturity": self.maturity(),
            "datasets": len(datasets),
            "populations": {"scripted_automation": available(EvidenceCategory.SCRIPTED_AUTOMATION),
                            "exploratory_agent": available(EvidenceCategory.EXPLORATORY_AGENT),
                            "qualified_agent": available(EvidenceCategory.QUALIFIED_AGENT),
                            "human_participant": available(EvidenceCategory.HUMAN_PARTICIPANT),
                            "ai_assisted_human": available(EvidenceCategory.AI_ASSISTED_HUMAN),
                            "synthetic_fixture": available(EvidenceCategory.SYNTHETIC_FIXTURE)},
            "population_note": "Counts are per dataset and are not summed: datasets may re-record the same "
                               "scripts or re-export the same runs.",
            "comparisons": comparisons,
            "detectors": {"registered": len(registry.detector_ids()),
                          "validated": sum(1 for i in registry.detector_ids()
                                           if registry.get(i).spec.validation_status.value != "unvalidated")},
            "mitigation": {"status": "pending", "basis": "design records only; no mitigation has been evaluated"},
            "statements": self.overview()["statements"],
        }

    def compare(self, dataset_ids: list[str], *, analysis: str = "descriptive") -> dict[str, Any]:
        """Observation Diagnostics view: are these datasets suitable for a given analysis?

        Groups are the datasets themselves (never ground-truth labels), so this is an ordinary view."""
        if not 2 <= len(dataset_ids) <= MAX_COMPARE or len(set(dataset_ids)) != len(dataset_ids):
            raise ValueError(f"compare 2-{MAX_COMPARE} distinct datasets")
        if analysis not in ANALYSES:
            raise ValueError(f"analysis must be one of {ANALYSES}")
        chosen = [self._dataset(i) for i in dataset_ids]
        result = self._compare(chosen, analysis)
        units = _unit_map(chosen)
        result["datasets"] = {d.key: {"evidence_status": _status(d.report).value, "evidence_category": _category(d),
                                      **_group_summary(list(d.report.sessions.values()), units)}
                              for d in chosen}
        result["interpretation"] = ("Suitability of observations for an analysis. A favourable verdict is a "
                                    "precondition, not evidence that any feature separates solver profiles.")
        return result

    def _compare(self, chosen: list[_Dataset], analysis: str) -> dict[str, Any]:
        groups = {d.key: list(d.report.sessions.values()) for d in chosen}
        return comparability(groups, _unit_map(chosen), analysis=analysis)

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
                "population": _population(d), "population_description": _population_text(d),
                **_dataset_profile(d.report),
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

    # -- Behavioural Comparison Lab (ordinary views; see ctf_phantom.integrity.behavioral_comparison) -----
    def lab_compare(self, dataset_ids: list[str]) -> dict[str, Any]:
        """Datasets side by side: descriptors, both comparability verdicts, features, trajectories summary.

        Features are withheld when the descriptive verdict is not favourable: the response then explains
        why the selection is unsuitable instead of showing numbers that should not be compared."""
        from ctf_phantom.integrity import behavioral_comparison as lab

        if not 2 <= len(dataset_ids) <= MAX_COMPARE or len(set(dataset_ids)) != len(dataset_ids):
            raise ValueError(f"compare 2-{MAX_COMPARE} distinct datasets")
        chosen = [self._dataset(i) for i in dataset_ids]
        invalid = [d.key for d in chosen if not d.report.valid]
        if invalid:
            raise ValueError(f"invalid datasets cannot be compared: {', '.join(invalid)}")
        pops = {d.key: lab.population(d.report.manifest, list(d.report.sessions.values())) for d in chosen}
        if "synthetic_fixture" in pops.values() and set(pops.values()) != {"synthetic_fixture"}:
            raise ValueError("synthetic fixtures cannot be compared with research data")
        units = _unit_map(chosen)
        verdicts = {a: self._compare(chosen, a) for a in ANALYSES}
        descriptors = {}
        for d in chosen:
            m = d.report.manifest
            profile = _dataset_profile(d.report)
            descriptors[d.key] = {
                "population": pops[d.key], "population_description": lab.POPULATIONS[pops[d.key]],
                "dataset_version": m.dataset_version if m else None, "evidence_status": _status(d.report).value,
                "sessions": len(d.report.sessions), "independent_units": profile["independent_units"],
                **{k: profile[k] for k in ("instrumentation_profile", "coverage", "backends", "environment_images",
                                           "timing_integrity", "feature_contract", "provenance")},
            }
        supported = verdicts["descriptive"]["verdict"] in ("experimentally_matched", "comparable_with_limitations")
        groups: dict[str, Any] = {}
        if supported:
            for d in chosen:
                groups[d.key] = {**lab.group_features(list(d.report.sessions.values()), units),
                                 "population": pops[d.key],
                                 "artifact": {"dataset_id": d.key, "sessions": len(d.report.sessions),
                                              "manifest": f"{d.manifest_path.parent.name}/manifest.json"}}
        return {
            "lab_version": lab.LAB_VERSION, "service_version": SERVICE_VERSION, "datasets": descriptors,
            "comparability": verdicts, "supported": supported,
            "unsupported_reason": None if supported else (
                f"{verdicts['descriptive']['verdict_explanation']} Blocking: "
                + (", ".join(d.replace("_", " ") for d in verdicts["descriptive"]["blocking"]) or "none recorded")
                + ". Feature values are not shown for this selection."),
            "groups": groups, "catalogue": lab.feature_catalogue(),
            "interpretation": lab.interpretation(groups, {a: v["verdict"] for a, v in verdicts.items()},
                                                 {k: v["independent_units"] for k, v in descriptors.items()},
                                                 pops),
        }

    def lab_trajectories(self, a: tuple[str, str], b: tuple[str, str]) -> dict[str, Any]:
        """Two recorded sessions side by side (detector-visible events only)."""
        from ctf_phantom.integrity import behavioral_comparison as lab

        sides = []
        for dataset_id, session_id in (a, b):
            d = self._dataset(dataset_id)
            s = d.report.sessions.get(session_id)
            if s is None:
                raise KeyError(f"unknown session {session_id!r}")
            sides.append((d, s))
        out = lab.compare_trajectories(sides[0][1], sides[1][1])
        for key, (d, _) in zip(("a", "b"), sides, strict=True):
            out[key]["dataset_id"] = d.key
            out[key]["population"] = lab.population(d.report.manifest, list(d.report.sessions.values()))
        return out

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


# Maturity levels, in order. "experimentally evaluated" means run on recorded data under a documented
# procedure; "empirically validated" means shown to hold on independent data under a registered protocol.
MATURITY_LEVELS = ("pending", "implemented", "software-tested", "experimentally evaluated",
                   "empirically validated", "blocked")

RESEARCH_MATURITY: tuple[tuple[str, str, str], ...] = (
    ("I1 integrity foundation", "software-tested", "committed d80ade7; unit tests"),
    ("I2 controlled observation and instrumentation parity", "software-tested",
     "committed 7f2e421; parity, mutation-checked and capture tests"),
    ("Backend-matched scripted controls", "experimentally evaluated",
     "40 Docker sessions on the reference images (content IDs verified); paired local/Docker check"),
    ("I3a behavioural characterisation", "experimentally evaluated",
     "descriptive only; one exploratory configuration (one independent unit)"),
    ("T1 latency-matched scripted controls", "experimentally evaluated",
     "40/40 valid; request sequences and non-temporal features identical to the Docker controls; "
     "timing only changed; not human timing"),
    ("I3 agent detection", "pending", "both baseline detectors abstain; no detector validated"),
    ("I4 selective mitigation", "pending", "design records only"),
    ("I5 integrity studio", "implemented",
     "read-only evidence service, integrity views and Behavioural Comparison Lab"),
    ("I6 cross-challenge generalisation", "pending", "Phantom-001 only"),
    ("Qualified agent population", "blocked", "no configuration has passed Phase 6 (qwen3:8b Q5 2/5)"),
    ("Exploratory agent population", "experimentally evaluated",
     "10 qwen3:8b sessions, one configuration (Phase 6 and I3b); llama3.1:8b and deepseek-r1:7b "
     "failed the tool-calling readiness probe"),
    ("Human participant populations", "blocked", "requires ethics approval and consent; none collected"),
)


def _population(d: _Dataset) -> str:
    from ctf_phantom.integrity.behavioral_comparison import population

    return population(d.report.manifest, list(d.report.sessions.values()))


def _population_text(d: _Dataset) -> str:
    from ctf_phantom.integrity.behavioral_comparison import POPULATIONS

    return POPULATIONS[_population(d)]


def _category(d: _Dataset) -> str:
    m = d.report.manifest
    return m.evidence_category.value if m is not None and m.evidence_category else "unspecified"


def _unit_map(chosen: list[_Dataset]) -> dict[str, str]:
    units: dict[str, str] = {}
    for d in chosen:
        m = d.report.manifest
        if m is not None and m.grouping_keys:
            key = m.grouping_keys[0]
            units.update({e.session_id: f"{d.key}:{e.groups[key]}" for e in m.sessions if key in e.groups})
    return units


def _units_count(report: ValidationReport) -> int | None:
    m = report.manifest
    if m is None or not m.grouping_keys:
        return None
    ids = {e.groups[m.grouping_keys[0]] for e in m.sessions if m.grouping_keys[0] in e.groups}
    return len(ids) or None


def _dataset_profile(report: ValidationReport) -> dict[str, Any]:
    """Dataset Explorer fields: units, ground-truth availability, coverage, backend, provenance."""
    m = report.manifest
    sessions = list(report.sessions.values())
    coverage: dict[str, Counter[str]] = {}
    collectors: Counter[str] = Counter()
    backends: Counter[str] = Counter()
    images: Counter[str] = Counter()
    mechanisms: Counter[str] = Counter()
    clock: Counter[str] = Counter()
    for s in sessions:
        for cat, status in effective_coverage(s).items():
            coverage.setdefault(cat.value, Counter())[status.value] += 1
        c = s.collection
        collectors[c.collector if c else "collector 1.0 (legacy, no declared coverage)"] += 1
        backends[(c.environment_backend if c and c.environment_backend else "unrecorded")] += 1
        images[",".join(f"{k}={v[:19]}" for k, v in c.environment_images.items())
               if c and c.environment_images else "unrecorded"] += 1
        mechanisms[c.mechanism if c else "legacy"] += 1
        d = c.clock_discontinuity_s if c else None
        clock["unmeasured" if d is None else "discontinuity" if d > 0 else "continuous"] += 1
    all_captured = bool(sessions) and all(v == Counter({"captured": len(sessions)}) for v in coverage.values())
    legacy = any(s.collection is None for s in sessions)
    if not sessions:
        profile = "no sessions"
    elif legacy:
        profile = "historical (collector 1.0); not observation-compatible with collector 2.0 datasets"
    elif all_captured:
        profile = "observation-compatible (collector 2.0, every category captured)"
    else:
        profile = "collector 2.0, partial coverage (some categories not captured)"
    return {
        "independent_units": _units_count(report),
        "oracle_records": {"research_records": len(report.records),
                         "label_sources": [s.value for s in m.label_sources] if m else [],
                         "available": bool(report.records)},
        "instrumentation_profile": profile,
        "coverage": {k: dict(v) for k, v in sorted(coverage.items())},
        "observation_modes": dict(Counter(s.observation_mode.value for s in sessions)),
        "backends": dict(backends), "environment_images": dict(images), "collectors": dict(collectors),
        "collection_mechanisms": dict(mechanisms), "timing_integrity": dict(clock),
        "feature_contract": FEATURE_CONTRACT_VERSION,
        "provenance": {"collection_protocol": m.collection_protocol if m else None,
                       "challenges": [{"challenge_id": c.challenge_id, "challenge_hash": c.challenge_hash,
                                       "variants": list(c.variant_ids)} for c in m.challenge_versions] if m else []},
    }


def _session_features(s: SessionArtifact) -> list[dict[str, Any]]:
    from ctf_phantom.integrity.characterization import feature_kind

    return [{"name": f.name, "value": f.value, "missing_reason": f.missing_reason, "kind": feature_kind(f.name)}
            for f in extract_features(detector_view(s))]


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
        "features": _session_features(s),
        "feature_contract": FEATURE_CONTRACT_VERSION, "detector_view_schema": DETECTOR_VIEW_SCHEMA,
        "timing": "relative offsets only" if any(o is not None for o in offsets.values()) else "order only",
        "known_event_types": [t.value for t in EventType],
    }
