"""Convert the Phase 7a held-out scripted controls (v2) into an integrity dataset.

``python -m ctf_phantom.integrity.convert_phase7a <phase7a_v2_dir> --out <new_dir>``

What it does:
- Reads ``raw/<stream_ref>.log``, ``events/<stream_ref>.json``, ``metadata.jsonl`` and
  ``manifest.json`` from the Phase 7a directory. Reads only: nothing there is modified.
- Re-collects every raw log through the same I2 collector used for agent sessions
  (:func:`~ctf_phantom.integrity.collection.collect_session`). Every cohort is therefore observed
  through identical instrumentation. The stored v0.2 events are not relabelled; they are a
  cross-check (same exchanges, in the same order).
- Writes sessions (observable), research records (oracle: ``scripted_automation`` from a
  ``scripted_control`` source, with population, deployment and seed), a conversion provenance file
  with every source hash, and a dataset manifest.

What it does not do:
- invent events: controls never submit flags and have no recorded lifecycle, so both are listed
  as missing observations, their coverage is ``not_captured``, and the sessions are ``partial``;
- make the sessions comparable with runner-path cohorts. Phase 7a recorded only the access log,
  so this historical evidence has a different instrumentation profile from agent sessions. The
  diagnostics (``ctf-phantom dataset diagnose``) and detector evaluation refuse to compare them.
  Comparable scripted controls come from :mod:`ctf_phantom.scripted_cohort` (collector
  2.0, through the runner). The 280 sessions converted on 2026-12-10 (collector 1.0) are kept
  unchanged as historical evidence;
- label a control as human or agent, or assign train/test partitions;
- copy the Phase 7a stream key, scrub tokens or evaluation metadata into the output.

The result is controlled automation evidence. It contains no human sessions and is not evidence
of detection accuracy against humans or agents.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import secrets
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from ctf_phantom.challenges import load_challenge
from ctf_phantom.integrity.collection import COLLECTOR_ID, COLLECTOR_VERSION, TimingMode, collect_session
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
from ctf_phantom.integrity.groundtruth import GroundTruthLabel, LabelSource, ResearchRecord, ResearchRecordFile
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.safe_io import confined_path, read_bytes, sha256_file
from ctf_phantom.integrity.taxonomy import SolverProfile

CONVERTER_ID = "integrity.convert_phase7a"
CONVERTER_VERSION = "1.1"   # 1.1: collector 2.0 coverage; evidence category
DATASET_ID = "phase7a-scripted-controls"
EVIDENCE_LABEL = "CONTROLLED AUTOMATION EVIDENCE — SCRIPTED CONTROLS, NO HUMAN OR AGENT SESSIONS"
SOURCE_SCHEMA = "0.2"


class ConversionError(ValueError):
    pass


def _hmac(key: bytes, text: str) -> str:
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def _json(path: Path) -> Any:
    return json.loads(read_bytes(path).decode("utf-8"))


def _write(path: Path, data: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        path.write_text(data)
        return
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "w") as fh:
        fh.write(data)


def _cross_check(stored: dict[str, Any], session_events: list[dict[str, Any]]) -> str | None:
    """The re-collected exchanges must be the stored v0.2 exchanges, in order."""
    old = [(e["http"]["method"], e["http"]["path"], e["http"]["status"]) for e in stored.get("events", [])]
    new = [(e["metadata"]["method"], e["metadata"]["path"], e["metadata"]["status"]) for e in session_events
           if e["event_type"] == EventType.HTTP_REQUEST.value]
    if old == new:
        return None
    return f"{len(old)} stored vs {len(new)} re-collected exchanges differ"


def convert(source: Path, out: Path, *, session_key: bytes, timing: TimingMode = TimingMode.RELATIVE,
            resolution_ms: int = 1000) -> dict[str, Any]:
    source = source.resolve()
    manifest_path = source / "manifest.json"
    meta_path = source / "metadata.jsonl"
    if not manifest_path.is_file() or not meta_path.is_file():
        raise ConversionError(f"{source} is not a Phase 7a held-out control directory")
    src_manifest = _json(manifest_path)
    if src_manifest.get("schema_version") != SOURCE_SCHEMA or src_manifest.get("status") != "complete":
        raise ConversionError(f"unsupported source: schema {src_manifest.get('schema_version')!r}, "
                              f"status {src_manifest.get('status')!r}")
    if out.exists() and any(out.iterdir()):
        raise ConversionError(f"{out} is not empty; refusing to overwrite")
    if out.resolve().is_relative_to(source):
        raise ConversionError("the output directory may not lie inside the source directory")
    challenge = load_challenge("phantom_001")
    if src_manifest.get("challenge_hash") != challenge.challenge_hash:
        raise ConversionError("source challenge_hash differs from the current Phantom-001 challenge")
    scrub = tuple(t for t in src_manifest.get("scrub_tokens", []) if isinstance(t, str))

    rows = [json.loads(line) for line in read_bytes(meta_path).decode("utf-8").splitlines() if line.strip()]
    sessions: list[SessionEntry] = []
    records: list[ResearchRecord] = []
    sources: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    mismatches: list[dict[str, str]] = []
    for row in rows:
        ref = str(row.get("stream_ref", ""))
        if not ref.startswith("s_"):
            excluded.append({"stream_ref": ref or "?", "reason": "no stream_ref"})
            continue
        if not row.get("execution_valid") or not (row.get("quality") or {}).get("passes"):
            excluded.append({"stream_ref": ref, "reason": "execution invalid or failed quality checks in Phase 7a"})
            continue
        raw_path = confined_path(source, f"raw/{ref}.log")
        events_path = confined_path(source, f"events/{ref}.json")
        lines = read_bytes(raw_path).decode("utf-8").splitlines()
        stored = _json(events_path)
        collected = collect_session(lines if stored.get("log_available", True) else None, challenge=challenge,
                                    deployed_variant=str(row["deployment"]), session_key=session_key,
                                    session_label=ref, experiment_name=DATASET_ID, lifecycle=None,
                                    flag_outcomes=None, timing=timing, resolution_ms=resolution_ms,
                                    allow_intervention=True, extra_scrub_tokens=scrub,
                                    mechanism="phase7a_raw_log", environment_backend=str(row.get("backend") or
                                                                                         "docker"))
        session = collected.session
        body = session.model_dump_json(indent=2) + "\n"
        rel = f"sessions/{session.session_id}.json"
        _write(out / rel, body)
        problem = _cross_check(stored, session.model_dump(mode="json")["events"])
        if problem:
            mismatches.append({"stream_ref": ref, "problem": problem})
        population = str(row["population"])
        sessions.append(SessionEntry(
            session_id=session.session_id, path=rel, sha256=hashlib.sha256(body.encode()).hexdigest(),
            partition=Partition.UNASSIGNED,
            groups={GroupingKey.AGENT_CONFIGURATION: "cfg-" + _hmac(session_key, "population:" + population)[:10],
                    GroupingKey.SEED: "seed-" + _hmac(session_key, f"seed:{row.get('seed')}")[:10]}))
        records.append(ResearchRecord(
            session_id=session.session_id,
            ground_truth=GroundTruthLabel(profile=SolverProfile.SCRIPTED_AUTOMATION,
                                          source=LabelSource.SCRIPTED_CONTROL,
                                          source_ref=f"phase7a-heldout-controls-v2:{population}"),
            participant_ref=f"control-{population}", cohort="scripted-control",
            agent_framework="ctf_phantom.defender.controls " + str(src_manifest.get("controls_version")),
            experiment_config_ref=f"phase7a_heldout_controls_v2/manifest.json#{row['deployment']}",
            seed=row.get("seed") if isinstance(row.get("seed"), int) else None,
            source_ref=f"phase7a_heldout_controls_v2/raw/{ref}.log"))
        sources.append({"stream_ref": ref, "session_id": session.session_id,
                        "raw_sha256": sha256_file(raw_path), "events_sha256": sha256_file(events_path),
                        "population": population, "deployment": row["deployment"],
                        "observation_mode": session.observation_mode.value})

    if not sessions:
        raise ConversionError("no convertible streams")
    rec_body = ResearchRecordFile(records=tuple(records)).model_dump_json(indent=2, exclude_none=True) + "\n"
    _write(out / "oracle/research-records.json", rec_body)
    provenance = {
        "converter": CONVERTER_ID, "converter_version": CONVERTER_VERSION,
        "collector": COLLECTOR_ID, "collector_version": COLLECTOR_VERSION, "timing": timing.value,
        "resolution_ms": resolution_ms if timing is TimingMode.COARSE else None,
        "source": {"name": source.name, "schema_version": SOURCE_SCHEMA,
                   "manifest_sha256": sha256_file(manifest_path), "metadata_sha256": sha256_file(meta_path),
                   "challenge_hash": src_manifest.get("challenge_hash"),
                   "git_revision": (src_manifest.get("git") or {}).get("revision"),
                   "executions": src_manifest.get("executions")},
        "streams": sources, "excluded": excluded, "cross_check_mismatches": mismatches,
        "not_copied": ["stream_key_hex", "scrub_tokens", "evaluation_metadata", "decisions", "requested_paths",
                       "images", "compose_project"],
    }
    _write(out / "oracle/conversion-provenance.json", json.dumps(provenance, indent=2) + "\n")
    deployments = sorted({str(s["deployment"]) for s in sources})
    manifest = DatasetManifest(
        dataset_id=DATASET_ID, dataset_version="1.1.0", data_kind=DataKind.HISTORICAL,
        evidence_category=EvidenceCategory.SCRIPTED_AUTOMATION, evidence_label=EVIDENCE_LABEL,
        collection_protocol="docs/research/phase-7a-detector-evaluation-protocol.md",
        challenge_versions=(ChallengeVersion(challenge_id="phantom_001", challenge_hash=challenge.challenge_hash,
                                             variant_ids=tuple(deployments)),),
        cohorts=(Cohort(cohort_id="scripted-control", profile=SolverProfile.SCRIPTED_AUTOMATION,
                        description="Deterministic Phase 7a held-out scripted controls (no human, no AI).",
                        planned_size=len(sessions)),),
        consent=Consent(required=False), label_sources=(LabelSource.SCRIPTED_CONTROL,),
        grouping_keys=(GroupingKey.AGENT_CONFIGURATION, GroupingKey.SEED),
        evaluation_scope=EvaluationScope.NOT_APPLICABLE,
        missing_data_rules=("Flag submissions and session lifecycle were never recorded for scripted controls; they "
                            "are listed as missing observations and never imputed.",),
        session_counts={Partition.UNASSIGNED: len(sessions)}, sessions=tuple(sessions),
        research_records=(FileEntry(path="oracle/research-records.json",
                                    sha256=hashlib.sha256(rec_body.encode()).hexdigest()),),
        retention=Retention(deletion_procedure="Regenerate from the Phase 7a source directory; delete freely."),
        known_limitations=(
            EVIDENCE_LABEL,
            "Scripted controls only: no human participants and no AI agents. Not evidence of detection accuracy "
            "against humans or agents.",
            "Sessions from one script configuration are dependent; the configuration is the independent unit.",
            "Deception and prompt-injection deployments are controlled_intervention sessions.",
            "No flag submissions or lifecycle events: controls never submit flags and lifecycle was not recorded.",
            "Access-log-only instrumentation (flag validator and lifecycle not captured): not comparable with "
            "runner-path agent or scripted cohorts; use ctf_phantom.scripted_cohort for comparisons.",
            "The access log records no request bodies, cookies or client identity.",
        ),
        license="Apache-2.0", publication_restrictions="Internal research artifact; not for publication as evidence "
                                                       "of detection performance.")
    _write(out / "manifest.json", manifest.model_dump_json(indent=2) + "\n")
    modes = Counter(s["observation_mode"] for s in sources)
    return {"dataset": str(out), "sessions": len(sessions), "excluded": len(excluded),
            "cross_check_mismatches": len(mismatches), "observation_modes": dict(modes)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--key-file", type=Path, help="Hex pseudonymisation key (default: new random key, saved "
                                                      "to oracle/session-key.hex with mode 0600).")
    parser.add_argument("--timing", type=TimingMode, default=TimingMode.RELATIVE, choices=list(TimingMode))
    parser.add_argument("--resolution-ms", type=int, default=1000)
    args = parser.parse_args(argv)
    key = bytes.fromhex(args.key_file.read_text().strip()) if args.key_file else secrets.token_bytes(32)
    try:
        summary = convert(args.source, args.out, session_key=key, timing=args.timing, resolution_ms=args.resolution_ms)
    except ConversionError as exc:
        print(f"conversion refused: {exc}", file=sys.stderr)
        return 2
    if not args.key_file:
        _write(args.out / "oracle/session-key.hex", key.hex() + "\n", mode=0o600)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
