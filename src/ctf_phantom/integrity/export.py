"""Write a collected cohort as a validated dataset (sessions, oracle records, manifest).

Shared by ``ctf-phantom session export --dataset-id`` and the scripted-control cohort generator.
- Sessions and records are written in session-id order, never in population, seed or execution
  order: file order carries no label (research alignment review, L10).
- The oracle directory is created with mode 0700 and its files with 0600 (L11).
- The output directory must be new or empty.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ctf_phantom.challenges.spec import Challenge
from ctf_phantom.integrity.datasets import (
    ChallengeVersion,
    Cohort,
    Consent,
    DataKind,
    DatasetManifest,
    EvaluationScope,
    EvidenceCategory,
    FileEntry,
    GroupingKey,
    Partition,
    Retention,
    SessionEntry,
)
from ctf_phantom.integrity.groundtruth import LabelSource, ResearchRecord, ResearchRecordFile
from ctf_phantom.integrity.sessions import SessionArtifact


class ExportError(ValueError):
    """The dataset could not be written safely."""


@dataclass(frozen=True)
class CohortItem:
    session: SessionArtifact
    record: ResearchRecord
    groups: dict[GroupingKey, str]


def _write(path: Path, text: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)


def prepare_output(out: Path) -> None:
    if out.is_symlink():
        raise ExportError(f"{out} is a symbolic link; refusing to write through it")
    if out.exists() and any(out.iterdir()):
        raise ExportError(f"{out} is not empty; refusing to overwrite")
    out.mkdir(parents=True, exist_ok=True)
    (out / "oracle").mkdir(mode=0o700, exist_ok=True)
    os.chmod(out / "oracle", 0o700)


def write_key(out: Path, key: bytes) -> Path:
    path = out / "oracle" / "session-key.hex"
    _write(path, key.hex() + "\n", mode=0o600)
    return path


def write_dataset(out: Path, items: Sequence[CohortItem], *, dataset_id: str, dataset_version: str,
                  data_kind: DataKind, evidence_category: EvidenceCategory, evidence_label: str | None,
                  cohorts: Sequence[Cohort], label_sources: Sequence[LabelSource], collection_protocol: str,
                  challenge: Challenge, grouping_keys: Sequence[GroupingKey], missing_data_rules: Sequence[str],
                  known_limitations: Sequence[str], publication_restrictions: str) -> Path:
    """Write sessions, research records and the manifest into ``out`` (prepared with :func:`prepare_output`)."""
    if not items:
        raise ExportError("no sessions to write")
    ordered = sorted(items, key=lambda i: i.session.session_id)
    entries = []
    for item in ordered:
        body = item.session.model_dump_json(indent=2) + "\n"
        rel = f"sessions/{item.session.session_id}.json"
        _write(out / rel, body)
        entries.append(SessionEntry(session_id=item.session.session_id, path=rel,
                                    sha256=hashlib.sha256(body.encode()).hexdigest(),
                                    partition=Partition.UNASSIGNED, groups=item.groups))
    rec_body = ResearchRecordFile(records=tuple(i.record for i in ordered)).model_dump_json(
        indent=2, exclude_none=True) + "\n"
    _write(out / "oracle/research-records.json", rec_body, mode=0o600)
    variants = sorted({i.session.challenge_condition for i in ordered if i.session.challenge_condition})
    manifest = DatasetManifest(
        dataset_id=dataset_id, dataset_version=dataset_version, data_kind=data_kind,
        evidence_category=evidence_category, evidence_label=evidence_label,
        collection_protocol=collection_protocol,
        challenge_versions=(ChallengeVersion(challenge_id=challenge.id, challenge_hash=challenge.challenge_hash,
                                             variant_ids=tuple(variants)),),
        cohorts=tuple(cohorts), consent=Consent(required=False), label_sources=tuple(label_sources),
        grouping_keys=tuple(grouping_keys), evaluation_scope=EvaluationScope.NOT_APPLICABLE,
        missing_data_rules=tuple(missing_data_rules), session_counts={Partition.UNASSIGNED: len(entries)},
        sessions=tuple(entries),
        research_records=(FileEntry(path="oracle/research-records.json",
                                    sha256=hashlib.sha256(rec_body.encode()).hexdigest()),),
        retention=Retention(deletion_procedure="Regenerate from the source traces; delete freely."),
        known_limitations=tuple(known_limitations), license="Apache-2.0",
        publication_restrictions=publication_restrictions)
    path = out / "manifest.json"
    _write(path, manifest.model_dump_json(indent=2) + "\n")
    return path
