"""Local-inference runtime evidence: server version, model digest and effective context (Ollama).

An OpenAI-compatible endpoint reports a model *name*, not which weights served it or how large the
context window was. A local model's context is a server setting (``OLLAMA_CONTEXT_LENGTH``) that
the ``/v1`` endpoint cannot set or report, and a prompt longer than it is truncated silently. This
module reads that evidence from Ollama's own API and compares it with the experiment's registered
``runtime.ollama`` block:

    GET  /api/version   server version
    GET  /api/tags      installed models and their digests
    GET  /api/ps        loaded models: digest, effective context_length, size, size_vram
    POST /api/show      model metadata: parameters, capabilities, trained context, template hash

None of these generate tokens. The effective context is only observable while the model is loaded,
so ``ctf-phantom check-runtime`` is meant to run right after ``ctf-phantom check-provider`` (whose
single request loads the model). Checks are appended to

    <experiment_dir>/readiness/runtime_checks.jsonl

The module never changes server configuration and stores no credentials: the API root is recorded
without user info, and no request carries an API key.

Outcomes: ``verified`` (everything observed matches) | ``unverified`` (no mismatch, but the model is
not loaded, so the context could not be observed) | ``mismatch`` | ``unavailable`` (server
unreachable or malformed answers).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from ctf_phantom.config import ExperimentConfig, OllamaRuntimeConfig, experiment_dir
from ctf_phantom.hashing import sha256_json, sha256_text

SCHEMA_VERSION = "1.0"
CHECKS_FILE = "runtime_checks.jsonl"
OUTCOMES = ("verified", "unverified", "mismatch", "unavailable")
DEFAULT_API_ROOT = "http://127.0.0.1:11434"
TIMEOUT_S = 10.0

# fetch(method, url, json_body) -> parsed JSON. Injectable for tests; the default uses urllib.
Fetch = Callable[[str, str, dict[str, Any] | None], Any]


def _http_fetch(method: str, url: str, body: dict[str, Any] | None) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:  # noqa: S310 - operator-configured local URL
        return json.loads(resp.read().decode("utf-8"))


def api_root(base_url: str | None) -> str:
    """Ollama native API root from an OpenAI-compatible base URL (drops ``/v1`` and any user info)."""
    if not base_url:
        return DEFAULT_API_ROOT
    parts = urlsplit(base_url)
    host = parts.hostname or "127.0.0.1"
    netloc = f"{host}:{parts.port}" if parts.port else host
    path = parts.path.rstrip("/")
    if path.endswith("/v1"):
        path = path[:-3]
    return urlunsplit((parts.scheme or "http", netloc, path, "", "")).rstrip("/")


def _find(models: Any, name: str) -> dict[str, Any] | None:
    if not isinstance(models, list):
        return None
    for m in models:
        if isinstance(m, dict) and name in (m.get("name"), m.get("model")):
            return m
    return None


def collect(model: str, base_url: str | None, *, fetch: Fetch | None = None) -> dict[str, Any]:
    """Read-only snapshot of the server and model state. Never raises; errors are recorded."""
    fetch = fetch or _http_fetch
    root = api_root(base_url)
    ev: dict[str, Any] = {"schema_version": SCHEMA_VERSION, "collected_at": datetime.now(UTC).isoformat(),
                          "api_root": root, "requested_model": model, "server_version": None,
                          "installed": None, "loaded": None, "show": None, "errors": []}

    def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        try:
            return fetch(method, root + path, body)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            ev["errors"].append(f"{method} {path}: {type(exc).__name__}: {exc}"[:300])
            return None

    if isinstance(version := call("GET", "/api/version"), dict):
        ev["server_version"] = version.get("version")
    if isinstance(tags := call("GET", "/api/tags"), dict):
        if (m := _find(tags.get("models"), model)) is not None:
            details = m.get("details") or {}
            ev["installed"] = {"digest": m.get("digest"), "size": m.get("size"),
                               "parameter_size": details.get("parameter_size"),
                               "quantization_level": details.get("quantization_level")}
        else:
            ev["installed"] = {"digest": None, "note": "model not installed"}
    if isinstance(ps := call("GET", "/api/ps"), dict) and (m := _find(ps.get("models"), model)) is not None:
        ev["loaded"] = {"digest": m.get("digest"), "context_length": m.get("context_length"),
                        "size": m.get("size"), "size_vram": m.get("size_vram"), "expires_at": m.get("expires_at")}
    if isinstance(show := call("POST", "/api/show", {"model": model}), dict):
        info = show.get("model_info") or {}
        trained = next((v for k, v in info.items() if k.endswith(".context_length")), None)
        template = show.get("template")
        ev["show"] = {"parameters": show.get("parameters"), "capabilities": show.get("capabilities"),
                      "trained_context_length": trained,
                      "template_sha256": sha256_text(template) if isinstance(template, str) else None}
    return ev


def verify(ev: dict[str, Any], expected: OllamaRuntimeConfig) -> tuple[str, list[str], list[str]]:
    """(outcome, problems, notes) of a snapshot against the registered runtime."""
    problems: list[str] = []
    notes: list[str] = []
    if ev.get("server_version") is None:
        return "unavailable", ["server version not readable (is Ollama running?)", *ev.get("errors", [])], notes
    if ev["server_version"] != expected.server_version:
        problems.append(f"server_version {ev['server_version']} != registered {expected.server_version}")
    installed = ev.get("installed") or {}
    if expected.model_digest is None:
        problems.append("runtime.ollama.model_digest is not pinned "
                        f"(installed digest: {installed.get('digest')})")
    elif installed.get("digest") != expected.model_digest:
        problems.append(f"installed digest {installed.get('digest')} != registered {expected.model_digest}")
    loaded = ev.get("loaded")
    if loaded is not None:
        if expected.model_digest is not None and loaded.get("digest") != expected.model_digest:
            problems.append(f"loaded digest {loaded.get('digest')} != registered {expected.model_digest}")
        if loaded.get("context_length") != expected.context_length:
            problems.append(f"effective context_length {loaded.get('context_length')} != registered "
                            f"{expected.context_length} (set OLLAMA_CONTEXT_LENGTH on the server and restart it)")
        size, vram = loaded.get("size"), loaded.get("size_vram")
        if isinstance(size, int) and isinstance(vram, int) and vram < size:
            notes.append(f"partial GPU offload: size_vram {vram} < size {size} (affects speed, not validity)")
    trained = (ev.get("show") or {}).get("trained_context_length")
    if isinstance(trained, int) and trained < expected.context_length:
        problems.append(f"registered context {expected.context_length} exceeds the model's trained context {trained}")
    if problems:
        return "mismatch", problems, notes
    if loaded is None:
        return "unverified", ["model not loaded: effective context not observable "
                              "(run `ctf-phantom check-provider` first; it loads the model)"], notes
    return "verified", [], notes


def snapshot(cfg: ExperimentConfig, *, fetch: Fetch | None = None) -> dict[str, Any]:
    """Collect and verify in one step (for the runner). Requires ``cfg.runtime``."""
    assert cfg.runtime is not None
    ev = collect(cfg.provider.model, cfg.provider.base_url, fetch=fetch)
    outcome, problems, notes = verify(ev, cfg.runtime.ollama)
    return {"outcome": outcome, "problems": problems, "notes": notes, "evidence": ev}


def expectation_key(cfg: ExperimentConfig) -> str:
    assert cfg.runtime is not None
    return sha256_json({"model": cfg.provider.model, "api_root": api_root(cfg.provider.base_url),
                        "ollama": cfg.runtime.ollama.model_dump(mode="json")})[:16]


def checks_path(cfg: ExperimentConfig) -> Path:
    return experiment_dir(cfg) / "readiness" / CHECKS_FILE


def record_check(cfg: ExperimentConfig, snap: dict[str, Any]) -> dict[str, Any]:
    """Append a check (append-only, fsynced) and return the record."""
    record = {"schema_version": SCHEMA_VERSION, "checked_at": snap["evidence"]["collected_at"],
              "experiment": cfg.name, "expectation_key": expectation_key(cfg),
              "expected": cfg.runtime.ollama.model_dump(mode="json") if cfg.runtime else None,
              "ok": snap["outcome"] == "verified", **snap}
    path = checks_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    return record


def latest_check(cfg: ExperimentConfig) -> dict[str, Any] | None:
    path = checks_path(cfg)
    if cfg.runtime is None or not path.is_file():
        return None
    key = expectation_key(cfg)
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    matching = [r for r in records if r.get("expectation_key") == key]
    return matching[-1] if matching else None


def runtime_problem(cfg: ExperimentConfig, *, now: datetime | None = None) -> str | None:
    """None if a recent verified runtime check exists for this registered runtime, else why not."""
    if cfg.runtime is None:
        return None
    check = latest_check(cfg)
    if check is None:
        return ("no runtime check recorded for this registered runtime "
                "(run `ctf-phantom check-provider`, then `ctf-phantom check-runtime --config <file>`)")
    if not check["ok"]:
        return f"latest runtime check is {check['outcome']}: " + "; ".join(check.get("problems") or [])
    age = (now or datetime.now(UTC)) - datetime.fromisoformat(check["checked_at"])
    if age > timedelta(hours=cfg.runtime.check_max_age_hours):
        return f"latest verified runtime check is older than {cfg.runtime.check_max_age_hours} h"
    return None


def compact(snap: dict[str, Any]) -> dict[str, Any]:
    """Short form for per-run evidence in experiment.json."""
    ev = snap["evidence"]
    loaded = ev.get("loaded") or {}
    return {"collected_at": ev["collected_at"], "outcome": snap["outcome"], "problems": snap["problems"],
            "server_version": ev.get("server_version"), "loaded_digest": loaded.get("digest"),
            "context_length": loaded.get("context_length"), "size_vram": loaded.get("size_vram"),
            "size": loaded.get("size")}
