"""Bounded, confined, inert file loading for research artifacts.

Artifacts are untrusted input. Loading never executes or renders content: files are parsed as
JSON only (no pickle, no YAML tags, no eval). Paths must be relative to an explicit root, may not
traverse upwards, and may not be or pass through a symbolic link. Files are size-limited.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any

MAX_ARTIFACT_BYTES = 8 * 1024 * 1024


class UnsafeArtifactError(ValueError):
    """An artifact path or file broke a confinement or size rule."""


def confined_path(root: Path, relative: str) -> Path:
    """Resolve ``relative`` under ``root`` without following symbolic links."""
    rel = PurePosixPath(relative)
    if rel.is_absolute() or not rel.parts or any(p in ("..", "") for p in rel.parts) or "\\" in relative:
        raise UnsafeArtifactError(f"artifact path must be relative and confined: {relative!r}")
    if root.is_symlink():
        raise UnsafeArtifactError(f"artifact root is a symbolic link: {root}")
    current = root
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            raise UnsafeArtifactError(f"artifact path passes through a symbolic link: {relative!r}")
    resolved_root = root.resolve()
    resolved = current.resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise UnsafeArtifactError(f"artifact path escapes its root: {relative!r}")
    return current


def read_bytes(path: Path, *, limit: int = MAX_ARTIFACT_BYTES) -> bytes:
    if path.is_symlink():
        raise UnsafeArtifactError(f"refusing to read a symbolic link: {path.name}")
    if not path.is_file():
        raise FileNotFoundError(path.name)
    size = path.stat().st_size
    if size > limit:
        raise UnsafeArtifactError(f"{path.name} is {size} bytes; the limit is {limit}")
    return path.read_bytes()


def load_json(path: Path, *, limit: int = MAX_ARTIFACT_BYTES) -> Any:
    """Parse a JSON file. Constants such as NaN and Infinity are rejected."""

    def _reject(value: str) -> Any:
        raise UnsafeArtifactError(f"non-standard JSON constant {value!r}")

    try:
        return json.loads(read_bytes(path, limit=limit).decode("utf-8"), parse_constant=_reject)
    except UnicodeDecodeError as exc:
        raise UnsafeArtifactError(f"{path.name} is not UTF-8") from exc


def sha256_file(path: Path) -> str:
    return hashlib.sha256(read_bytes(path)).hexdigest()
