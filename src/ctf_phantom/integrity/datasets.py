"""Dataset manifests, schema 1.0 (docs/dataset-specification.md).

A manifest describes a set of session artifacts and, in separate files, their research records.
:func:`validate_manifest` checks:
- every referenced file is confined to the manifest's directory, is not a symbolic link, and
  matches its recorded SHA-256;
- every session file is a valid :class:`SessionArtifact` whose id matches the manifest entry;
- no grouping unit (participant, agent configuration, seed, trajectory, challenge instance)
  spans two partitions, so repeated or dependent sessions cannot leak across them;
- declared session counts equal the listed sessions;
- every label source used is declared, and each session has at most one research record;
- synthetic datasets carry the synthetic-fixture label;
- empirical human data declares consent, an ethics approval reference and a retention policy.

Validation reads and parses only. It never executes or renders artifact content.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ctf_phantom.integrity import INTEGRITY_SCHEMA_VERSION, SYNTHETIC_LABEL
from ctf_phantom.integrity.groundtruth import LabelSource, ResearchRecord, load_research_records
from ctf_phantom.integrity.observation import CHALLENGE_ID_PATTERN, SESSION_ID_PATTERN
from ctf_phantom.integrity.safe_io import UnsafeArtifactError, confined_path, load_json, sha256_file
from ctf_phantom.integrity.sessions import SessionArtifact, load_session
from ctf_phantom.integrity.taxonomy import TAXONOMY_VERSION, SolverProfile


class DataKind(StrEnum):
    SYNTHETIC_FIXTURE = "synthetic_fixture"
    EMPIRICAL = "empirical"
    HISTORICAL = "historical"


class Partition(StrEnum):
    TRAIN = "train"
    VALIDATION = "validation"
    TEST = "test"
    UNASSIGNED = "unassigned"


class GroupingKey(StrEnum):
    PARTICIPANT = "participant"
    AGENT_CONFIGURATION = "agent_configuration"
    SEED = "seed"
    TRAJECTORY = "trajectory"
    CHALLENGE_INSTANCE = "challenge_instance"


class EvaluationScope(StrEnum):
    WITHIN_CHALLENGE = "within_challenge"
    UNSEEN_CHALLENGE = "unseen_challenge"
    NOT_APPLICABLE = "not_applicable"


HUMAN_PROFILES = frozenset({SolverProfile.HUMAN_ONLY, SolverProfile.HUMAN_TRADITIONAL_AUTOMATION,
                            SolverProfile.AI_ASSISTED_HUMAN, SolverProfile.HUMAN_SUPERVISED_AGENT})


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ChallengeVersion(_Model):
    challenge_id: str = Field(pattern=CHALLENGE_ID_PATTERN)
    challenge_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    variant_ids: tuple[str, ...] = ()


class Cohort(_Model):
    cohort_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    profile: SolverProfile
    description: str
    planned_size: int | None = Field(default=None, ge=0)


class Consent(_Model):
    required: bool
    consent_procedure_ref: str | None = None
    ethics_approval_ref: str | None = None


class Retention(_Model):
    raw_data_days: int | None = Field(default=None, ge=0, description="None means 'keep until the dataset is retired'.")
    derived_data_days: int | None = Field(default=None, ge=0)
    deletion_procedure: str


class SessionEntry(_Model):
    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    partition: Partition
    groups: dict[GroupingKey, str] = Field(default_factory=dict)


class FileEntry(_Model):
    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class DatasetManifest(_Model):
    schema_version: str = INTEGRITY_SCHEMA_VERSION
    manifest_type: str = Field(default="dataset_manifest", pattern=r"^dataset_manifest$")
    dataset_id: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,128}$")
    dataset_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    data_kind: DataKind
    evidence_label: str | None = None
    taxonomy_version: str = TAXONOMY_VERSION
    collection_protocol: str
    challenge_versions: tuple[ChallengeVersion, ...]
    cohorts: tuple[Cohort, ...]
    consent: Consent
    label_sources: tuple[LabelSource, ...]
    grouping_keys: tuple[GroupingKey, ...]
    evaluation_scope: EvaluationScope
    missing_data_rules: tuple[str, ...]
    session_counts: dict[Partition, int]
    sessions: tuple[SessionEntry, ...]
    research_records: tuple[FileEntry, ...] = ()
    retention: Retention
    known_limitations: tuple[str, ...]
    license: str
    publication_restrictions: str

    @model_validator(mode="after")
    def _rules(self) -> DatasetManifest:
        problems = []
        if self.schema_version != INTEGRITY_SCHEMA_VERSION:
            problems.append(f"unsupported manifest schema {self.schema_version!r}")
        if self.data_kind is DataKind.SYNTHETIC_FIXTURE and self.evidence_label != SYNTHETIC_LABEL:
            problems.append(f"synthetic datasets must set evidence_label to {SYNTHETIC_LABEL!r}")
        if self.data_kind is not DataKind.SYNTHETIC_FIXTURE and self.evidence_label == SYNTHETIC_LABEL:
            problems.append("only synthetic datasets may carry the synthetic-fixture label")
        humans = any(c.profile in HUMAN_PROFILES for c in self.cohorts)
        if self.data_kind is DataKind.EMPIRICAL and humans:
            c = self.consent
            if not c.required or not c.consent_procedure_ref or not c.ethics_approval_ref:
                problems.append("empirical human data requires consent, a consent procedure and an ethics approval ref")
            if self.retention.raw_data_days is None:
                problems.append("empirical human data requires a finite raw-data retention period")
        if not self.grouping_keys:
            problems.append("declare at least one grouping key for dependence accounting")
        ids = [s.session_id for s in self.sessions]
        if len(ids) != len(set(ids)):
            problems.append("duplicate session ids")
        actual = Counter(s.partition for s in self.sessions)
        if {p: n for p, n in self.session_counts.items() if n} != dict(actual):
            problems.append(f"session_counts {dict(self.session_counts)} do not match listed sessions {dict(actual)}")
        if problems:
            raise ValueError("; ".join(problems))
        return self


@dataclass
class ValidationReport:
    manifest_path: str
    valid: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    manifest: DatasetManifest | None = None
    sessions: dict[str, SessionArtifact] = field(default_factory=dict)
    records: dict[str, ResearchRecord] = field(default_factory=dict)

    def error(self, message: str) -> None:
        self.valid = False
        self.errors.append(message)


def partition_overlaps(manifest: DatasetManifest) -> list[str]:
    """Grouping units that appear in more than one partition (unassigned sessions excluded)."""
    seen: dict[tuple[GroupingKey, str], set[Partition]] = defaultdict(set)
    for s in manifest.sessions:
        if s.partition is Partition.UNASSIGNED:
            continue
        for key in manifest.grouping_keys:
            if key in s.groups:
                seen[(key, s.groups[key])].add(s.partition)
    return [f"{key.value}={value} spans partitions {sorted(p.value for p in parts)}"
            for (key, value), parts in sorted(seen.items()) if len(parts) > 1]


def _load_file(root: Path, rel: str, expected_sha: str, report: ValidationReport) -> Path | None:
    try:
        path = confined_path(root, rel)
        actual = sha256_file(path)
    except (UnsafeArtifactError, FileNotFoundError) as exc:
        report.error(f"{rel}: {exc}")
        return None
    if actual != expected_sha:
        report.error(f"{rel}: sha256 mismatch (recorded {expected_sha[:12]}…, found {actual[:12]}…)")
        return None
    return path


def validate_manifest(manifest_path: Path) -> ValidationReport:
    report = ValidationReport(manifest_path=manifest_path.name)
    try:
        data: Any = load_json(manifest_path)
        manifest = DatasetManifest.model_validate(data)
    except (ValidationError, UnsafeArtifactError, ValueError, FileNotFoundError) as exc:
        report.error(f"manifest: {exc}")
        return report
    report.manifest = manifest
    root = manifest_path.parent
    for problem in partition_overlaps(manifest):
        report.error(f"partition leakage: {problem}")
    for key in manifest.grouping_keys:
        missing = [s.session_id for s in manifest.sessions if key not in s.groups]
        if missing:
            report.warnings.append(f"{len(missing)} session(s) lack grouping key {key.value!r}")
    declared_challenges = {c.challenge_id for c in manifest.challenge_versions}
    for entry in manifest.sessions:
        path = _load_file(root, entry.path, entry.sha256, report)
        if path is None:
            continue
        try:
            session = load_session(path)
        except (ValidationError, UnsafeArtifactError, ValueError) as exc:
            report.error(f"{entry.path}: invalid session artifact: {exc}")
            continue
        if session.session_id != entry.session_id:
            report.error(f"{entry.path}: session_id {session.session_id} != manifest entry {entry.session_id}")
            continue
        if session.challenge_id not in declared_challenges:
            report.error(f"{entry.path}: challenge {session.challenge_id!r} is not declared")
        if session.synthetic != (manifest.data_kind is DataKind.SYNTHETIC_FIXTURE):
            report.error(f"{entry.path}: synthetic flag disagrees with the manifest data_kind")
        report.sessions[session.session_id] = session
    for entry_file in manifest.research_records:
        path = _load_file(root, entry_file.path, entry_file.sha256, report)
        if path is None:
            continue
        try:
            records = load_research_records(path)
        except (ValidationError, UnsafeArtifactError, ValueError) as exc:
            report.error(f"{entry_file.path}: invalid research records: {exc}")
            continue
        for rec in records.records:
            if rec.session_id in report.records:
                report.error(f"{rec.session_id}: more than one research record")
            if rec.session_id not in {s.session_id for s in manifest.sessions}:
                report.error(f"{rec.session_id}: research record for a session not in the manifest")
            src = rec.ground_truth.source
            if src not in manifest.label_sources and src is not LabelSource.UNAVAILABLE:
                report.error(f"{rec.session_id}: label source {src.value!r} is not declared")
            if rec.synthetic != (manifest.data_kind is DataKind.SYNTHETIC_FIXTURE):
                report.error(f"{rec.session_id}: research record synthetic flag disagrees with data_kind")
            report.records[rec.session_id] = rec
    unlabelled = [s.session_id for s in manifest.sessions if s.session_id not in report.records]
    if unlabelled:
        report.warnings.append(f"{len(unlabelled)} session(s) have no research record (ground truth unavailable)")
    return report


def inspect_summary(report: ValidationReport) -> dict[str, Any]:
    """Descriptive counts. Sessions are counted next to independent units, never instead of them."""
    m = report.manifest
    if m is None:
        return {"valid": False, "errors": report.errors}
    by_partition: dict[str, Counter[str]] = defaultdict(Counter)
    for s in m.sessions:
        rec = report.records.get(s.session_id)
        by_partition[s.partition.value][rec.ground_truth.profile.value if rec else "no_record"] += 1
    primary = m.grouping_keys[0] if m.grouping_keys else None
    units = {s.groups.get(primary) for s in m.sessions if primary and primary in s.groups}
    completeness = Counter(sess.data_completeness.value for sess in report.sessions.values())
    status = Counter(sess.completion_status.value for sess in report.sessions.values())
    return {
        "dataset": f"{m.dataset_id} {m.dataset_version}", "data_kind": m.data_kind.value,
        "evidence_label": m.evidence_label, "valid": report.valid,
        "sessions": len(m.sessions),
        "independent_units": {"key": primary.value if primary else None, "count": len(units)},
        "ground_truth_by_partition": {p: dict(c) for p, c in sorted(by_partition.items())},
        "data_completeness": dict(completeness), "completion_status": dict(status),
        "label_sources": [s.value for s in m.label_sources], "evaluation_scope": m.evaluation_scope.value,
        "known_limitations": list(m.known_limitations), "errors": report.errors, "warnings": report.warnings,
    }
