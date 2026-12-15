"""Research Studio settings (local, read-only presentation layer)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ctf_phantom.paths import project_root, results_dir

MiB = 1024 * 1024


@dataclass(frozen=True)
class Limits:
    """Resource limits applied to every artifact read."""

    max_json_bytes: int = 32 * MiB          # experiment.json, metrics.json, manifest.json, acceptance.json
    max_trace_bytes: int = 512 * MiB        # traces are indexed line by line, never loaded whole
    max_event_bytes: int = 4 * MiB          # a single served trace line
    max_doc_bytes: int = 2 * MiB
    max_files_per_experiment: int = 50_000
    max_experiments: int = 5_000
    max_page_size: int = 500
    max_concurrent_evaluations: int = 4


@dataclass(frozen=True)
class StudioSettings:
    results_dir: Path
    docs_dir: Path | None
    limits: Limits = field(default_factory=Limits)
    # Integrity dataset roots (directories holding dataset manifest.json files), read by the
    # integrity evidence views. Default: <results_dir>/integrity_datasets when it exists.
    integrity_dirs: tuple[Path, ...] = ()

    @classmethod
    def create(cls, results: Path | None = None, docs: Path | None = None,
               integrity: list[Path] | None = None) -> StudioSettings:
        root = (results or results_dir()).expanduser().resolve()
        default_docs = project_root() / "docs"
        docs_dir = (docs or default_docs).expanduser().resolve()
        candidates = integrity if integrity else [root / "integrity_datasets"]
        dirs = tuple(d.expanduser().resolve() for d in candidates if d.expanduser().is_dir())
        return cls(results_dir=root, docs_dir=docs_dir if docs_dir.is_dir() else None, integrity_dirs=dirs)
