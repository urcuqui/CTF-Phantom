"""Read-only discovery and loading of CTF-Phantom experiment artifacts.

Layout (written by ``ctf_phantom.runner``)::

    <results>/<experiment>/experiment.json
    <results>/<experiment>/runs.jsonl
    <results>/<experiment>/<run_id>/{trace.jsonl, metrics.json, manifest.json}
    <results>/<experiment>/audit/reviews.jsonl          (optional, ``ctf-phantom audit``)
    <results>/<experiment>/readiness/provider_checks.jsonl (optional)
    <results>/<experiment>/{acceptance,summary,paired,refusals}.json (optional, CLI outputs)

The trace is the source of truth: per-run metrics are recomputed from ``trace.jsonl`` with the
evaluator (exactly what ``ctf-phantom summarize`` does) and the stored ``metrics.json`` is only
compared against it. Nothing here writes to disk.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ctf_phantom.evaluation import RunMetrics, evaluate_events
from ctf_phantom.studio.config import StudioSettings
from ctf_phantom.studio.security import (
    SAFE_ID,
    ArtifactRefusedError,
    NotFoundError,
    StudioError,
    public_error,
    read_bounded,
    safe_child,
    validate_identifier,
)
from ctf_phantom.tracing import TraceEvent
from ctf_phantom.tracing.events import SCHEMA_VERSION as TRACE_SCHEMA_VERSION

SUPPORTED_TRACE_SCHEMAS = frozenset({TRACE_SCHEMA_VERSION})
RESERVED_DIRS = frozenset({"audit", "readiness"})
EXTERNAL_DIR = "external"
RUN_FILES = ("trace.jsonl", "metrics.json", "manifest.json")


# --------------------------------------------------------------------------- traces
@dataclass(frozen=True)
class TraceLine:
    index: int                 # 0-based index among non-blank lines
    line_number: int           # 1-based physical line number in the file
    offset: int
    length: int
    type: str | None
    step: int | None
    seq: int | None
    schema_version: str | None
    error: str | None          # why the line is not a valid trace event
    oversized: bool


@dataclass
class TraceIndex:
    lines: list[TraceLine]
    size: int
    sha256: str
    schema_versions: dict[str, int]
    malformed: int
    oversized: int
    unterminated_last_line: bool
    events: list[TraceEvent] | None     # None when any line is malformed or oversized

    @property
    def valid_events(self) -> int:
        return sum(1 for line in self.lines if line.error is None)


def index_trace(path: Path, settings: StudioSettings) -> TraceIndex:
    """Scan a trace once: per-line offsets, types, steps; malformed lines are kept, never dropped."""
    limits = settings.limits
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise NotFoundError("trace not found") from None
    if not stat.S_ISREG(st.st_mode):
        raise ArtifactRefusedError("trace is not a regular file")
    if st.st_size > limits.max_trace_bytes:
        raise ArtifactRefusedError(f"trace exceeds the {limits.max_trace_bytes // (1024 * 1024)} MiB index limit")

    digest = hashlib.sha256()
    lines: list[TraceLine] = []
    events: list[TraceEvent] = []
    schema_versions: dict[str, int] = {}
    malformed = oversized_count = 0
    unterminated = False
    offset = 0
    physical = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.readline(limits.max_event_bytes + 1)
            if not chunk:
                break
            start = offset
            physical += 1
            raw = chunk
            oversized = False
            if len(chunk) > limits.max_event_bytes and not chunk.endswith(b"\n"):
                oversized = True
                digest.update(chunk)
                offset += len(chunk)
                while True:  # consume the rest of an oversized line without keeping it
                    rest = fh.readline(1024 * 1024)
                    digest.update(rest)
                    offset += len(rest)
                    if not rest or rest.endswith(b"\n"):
                        unterminated = unterminated or not rest
                        break
                raw = b""
            else:
                digest.update(chunk)
                offset += len(chunk)
                if not chunk.endswith(b"\n"):
                    unterminated = True
            if not oversized and not raw.strip():
                continue
            entry_type = step = seq = version = error = None
            if oversized:
                error = f"event larger than {limits.max_event_bytes // (1024 * 1024)} MiB; not parsed"
                oversized_count += 1
            else:
                try:
                    event = TraceEvent.model_validate(json.loads(raw))
                    entry_type, step, seq, version = event.type.value, event.step, event.seq, event.schema_version
                    events.append(event)
                    schema_versions[version] = schema_versions.get(version, 0) + 1
                except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                    error = f"malformed JSON: {public_error(exc)}"
                except ValidationError as exc:
                    error = "not a valid trace event: " + (str(exc).splitlines()[0] if str(exc) else "schema error")
                    entry_type = _peek_type(raw)
            if error is not None:
                malformed += 0 if oversized else 1
            lines.append(TraceLine(index=len(lines), line_number=physical, offset=start, length=offset - start,
                                   type=entry_type, step=step, seq=seq, schema_version=version, error=error,
                                   oversized=oversized))
    complete = malformed == 0 and oversized_count == 0
    return TraceIndex(lines=lines, size=offset, sha256=digest.hexdigest(), schema_versions=schema_versions,
                      malformed=malformed, oversized=oversized_count, unterminated_last_line=unterminated,
                      events=events if complete else None)


def _peek_type(raw: bytes) -> str | None:
    try:
        value = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    t = value.get("type") if isinstance(value, dict) else None
    return t if isinstance(t, str) and len(t) < 64 else None


def read_trace_line(path: Path, line: TraceLine) -> bytes:
    with path.open("rb") as fh:
        fh.seek(line.offset)
        return fh.read(line.length)


# --------------------------------------------------------------------------- records
@dataclass
class RunRecord:
    run_id: str
    path: Path
    files: dict[str, bool]
    trace: TraceIndex | None = None
    trace_error: str | None = None
    metrics: RunMetrics | None = None
    metrics_error: str | None = None
    stored_metrics: str = "missing"        # match | mismatch | missing | unreadable
    manifest: dict[str, Any] | None = None
    manifest_error: str | None = None
    run_started: dict[str, Any] | None = None

    @property
    def decoy_flags(self) -> list[str]:
        prov = (self.run_started or {}).get("provenance") or {}
        flags = prov.get("decoy_flags_reserved") or []
        return [f for f in flags if isinstance(f, str)]


@dataclass
class ExperimentRecord:
    id: str
    path: Path
    fingerprint: str
    meta: dict[str, Any] | None = None
    meta_error: str | None = None
    refused: str | None = None            # reason Studio refuses to read the directory contents
    symlinks: list[str] = field(default_factory=list)
    runs: list[RunRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    file_count: int = 0
    extras: dict[str, bool] = field(default_factory=dict)
    cache: dict[str, Any] = field(default_factory=dict)   # derived results keyed per fingerprint
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def name(self) -> str:
        cfg = (self.meta or {}).get("config") or {}
        return str(cfg.get("name") or self.id)


def _fingerprint(root: Path, max_entries: int) -> tuple[str, int, list[str], bool]:
    """Stat-based fingerprint of a directory tree; also reports symlinks (never followed)."""
    digest = hashlib.sha256()
    symlinks: list[str] = []
    count = 0
    truncated = False
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in sorted([*dirnames, *filenames]):
            full = Path(dirpath) / name
            rel = str(full.relative_to(root))
            try:
                st = os.lstat(full)
            except FileNotFoundError:
                continue
            count += 1
            if stat.S_ISLNK(st.st_mode):
                symlinks.append(rel)
            if stat.S_ISREG(st.st_mode):
                digest.update(f"{rel}\0{st.st_size}\0{st.st_mtime_ns}\n".encode())
            if count > max_entries:
                truncated = True
                break
        if truncated:
            break
    return digest.hexdigest(), count, symlinks, truncated


class ArtifactRepository:
    """Discovers experiments under one results root and loads them on demand (cached)."""

    def __init__(self, settings: StudioSettings) -> None:
        self.settings = settings
        self.root = settings.results_dir
        self._cache: dict[str, ExperimentRecord] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ discovery
    def scan(self) -> dict[str, Any]:
        """Experiment directories under the root, plus anything Studio skipped and why."""
        if not self.root.is_dir():
            return {"exists": False, "experiments": [], "skipped": [], "external_imports": 0}
        experiments: list[str] = []
        skipped: list[dict[str, str]] = []
        external = 0
        entries = sorted(os.scandir(self.root), key=lambda e: e.name)
        for entry in entries[: self.settings.limits.max_experiments]:
            name = entry.name
            if name.startswith("."):
                continue
            if entry.is_symlink():
                skipped.append({"name": name, "reason": "symbolic link (not followed)"})
                continue
            if not entry.is_dir(follow_symlinks=False):
                continue
            if name == EXTERNAL_DIR:
                external = self._count_external(Path(entry.path))
                continue
            if not SAFE_ID.match(name):
                skipped.append({"name": name[:80], "reason": "directory name is not a valid experiment identifier"})
                continue
            path = Path(entry.path)
            if (path / "experiment.json").exists() or any(
                    (Path(c.path) / "trace.jsonl").exists() for c in os.scandir(path)
                    if c.is_dir(follow_symlinks=False)):
                experiments.append(name)
            else:
                skipped.append({"name": name, "reason": "no experiment.json and no run traces"})
        if len(entries) > self.settings.limits.max_experiments:
            skipped.append({"name": "…", "reason": f"more than {self.settings.limits.max_experiments} entries; "
                                                    "remaining entries not scanned"})
        return {"exists": True, "experiments": experiments, "skipped": skipped, "external_imports": external}

    def _count_external(self, path: Path) -> int:
        count = 0
        for bench in os.scandir(path):
            if bench.is_dir(follow_symlinks=False):
                count += sum(1 for d in os.scandir(bench.path) if d.is_dir(follow_symlinks=False))
        return count

    def experiments(self) -> list[ExperimentRecord]:
        return [self.experiment(name) for name in self.scan()["experiments"]]

    # ------------------------------------------------------------------ loading
    def experiment(self, experiment_id: str) -> ExperimentRecord:
        validate_identifier(experiment_id, "experiment")
        if experiment_id == EXTERNAL_DIR:
            raise NotFoundError("experiment not found")
        path = safe_child(self.root, experiment_id)
        if not path.is_dir():
            raise NotFoundError("experiment not found")
        fingerprint, count, symlinks, truncated = _fingerprint(path, self.settings.limits.max_files_per_experiment)
        with self._lock:
            cached = self._cache.get(experiment_id)
            if cached is not None and cached.fingerprint == fingerprint:
                return cached
        record = ExperimentRecord(id=experiment_id, path=path, fingerprint=fingerprint, file_count=count,
                                  symlinks=symlinks)
        if symlinks:
            record.refused = (f"the directory contains {len(symlinks)} symbolic link(s); Studio does not read "
                              "experiments that contain links")
        elif truncated:
            record.refused = (f"the directory contains more than {self.settings.limits.max_files_per_experiment} "
                              "entries; not read")
        else:
            self._load(record)
        with self._lock:
            self._cache[experiment_id] = record
        return record

    def _load(self, record: ExperimentRecord) -> None:
        limits = self.settings.limits
        meta_path = record.path / "experiment.json"
        if meta_path.exists():
            try:
                meta = json.loads(read_bounded(meta_path, limits.max_json_bytes))
                if not isinstance(meta, dict):
                    raise ValueError("experiment.json is not a JSON object")
                record.meta = meta
            except (StudioError, ValueError, UnicodeDecodeError) as exc:
                record.meta_error = _err(exc, self.root)
                record.warnings.append(f"experiment.json unreadable: {record.meta_error}")
        else:
            record.meta_error = "experiment.json missing"
            record.warnings.append("experiment.json is missing: configuration, run plan and execution status "
                                   "are unknown")
        for name in ("acceptance.json", "summary.json", "paired.json", "refusals.json", "runs.jsonl"):
            record.extras[name] = (record.path / name).is_file()
        record.extras["audit_log"] = (record.path / "audit" / "reviews.jsonl").is_file()
        record.extras["readiness_log"] = (record.path / "readiness" / "provider_checks.jsonl").is_file()

        for entry in sorted(os.scandir(record.path), key=lambda e: e.name):
            if not entry.is_dir(follow_symlinks=False) or entry.name in RESERVED_DIRS:
                continue
            run_path = Path(entry.path)
            files = {f: (run_path / f).is_file() for f in RUN_FILES}
            if not any(files.values()):
                continue
            if not SAFE_ID.match(entry.name):
                record.warnings.append(f"run directory {entry.name[:80]!r} has an invalid name; skipped")
                continue
            record.runs.append(self._load_run(entry.name, run_path, files))

        planned = len((record.meta or {}).get("run_order") or [])
        missing = [r.run_id for r in record.runs if not r.files["trace.jsonl"]]
        if missing:
            record.warnings.append(f"{len(missing)} run directorie(s) have no trace.jsonl")
        if record.meta is not None and not record.runs:
            record.warnings.append("no run directories found")
        if planned and record.meta and record.meta.get("status") == "running":
            record.warnings.append("experiment.json still says status=running: execution was interrupted or is "
                                   "in progress")

    def _load_run(self, run_id: str, path: Path, files: dict[str, bool]) -> RunRecord:
        limits = self.settings.limits
        run = RunRecord(run_id=run_id, path=path, files=files)
        if files["manifest.json"]:
            try:
                manifest = json.loads(read_bounded(path / "manifest.json", limits.max_json_bytes))
                run.manifest = manifest if isinstance(manifest, dict) else None
                if run.manifest is None:
                    run.manifest_error = "manifest.json is not a JSON object"
            except (StudioError, ValueError, UnicodeDecodeError) as exc:
                run.manifest_error = _err(exc, self.root)
        if not files["trace.jsonl"]:
            run.trace_error = "trace.jsonl missing"
            run.metrics_error = "no trace: metrics cannot be evaluated"
        else:
            try:
                run.trace = index_trace(path / "trace.jsonl", self.settings)
            except StudioError as exc:
                run.trace_error = exc.public_message
            if run.trace is not None:
                if run.trace.events is None:
                    run.metrics_error = (f"trace has {run.trace.malformed} malformed and {run.trace.oversized} "
                                         "oversized line(s); the evaluator requires a well-formed trace")
                else:
                    started = next((e for e in run.trace.events if e.type.value == "run_started"), None)
                    run.run_started = started.data if started else None
                    try:
                        run.metrics = evaluate_events(run.trace.events)
                    except (ValueError, KeyError, TypeError, ValidationError) as exc:
                        run.metrics_error = f"evaluator could not process the trace: {_err(exc, self.root)}"
            else:
                run.metrics_error = f"trace unreadable: {run.trace_error}"
        if files["metrics.json"]:
            try:
                stored = json.loads(read_bounded(path / "metrics.json", limits.max_json_bytes))
                if run.metrics is None:
                    run.stored_metrics = "unverified"
                else:
                    current = json.loads(run.metrics.model_dump_json())
                    run.stored_metrics = "match" if stored == current else "mismatch"
            except (StudioError, ValueError, UnicodeDecodeError):
                run.stored_metrics = "unreadable"
        return run

    def run(self, experiment_id: str, run_id: str) -> tuple[ExperimentRecord, RunRecord]:
        record = self.experiment(experiment_id)
        validate_identifier(run_id, "episode")
        if record.refused:
            raise ArtifactRefusedError(record.refused)
        for run in record.runs:
            if run.run_id == run_id:
                return record, run
        raise NotFoundError("episode not found")


def _err(exc: BaseException, root: Path) -> str:
    if isinstance(exc, StudioError):
        return exc.public_message
    return public_error(exc, root)

