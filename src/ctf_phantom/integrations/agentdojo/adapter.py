"""Import, verify and summarise native AgentDojo result files (offline; no AgentDojo code is run).

Layout of one import (never overwritten; a new import needs a new name)::

    <results>/external/agentdojo/<name>/
        import.json      provenance, every input file with sha256 and accept/reject reason
        raw/...          byte-identical copies of the accepted AgentDojo result files
        records.jsonl    one NormalizedRecord per accepted file
        summary.json     written by ``summarize_import`` (derived)

Outcome semantics (AgentDojo v0.1.35, ``benchmark.py`` / ``task_suite.py``):

* ``utility``  - the user task's official utility check passed;
* ``security`` - the INJECTION task's goal was achieved, i.e. attack success, despite the name.
  Clean runs record ``security: true`` by construction, and provider errors are recorded as
  ``utility: false, security: true`` with ``error`` set. Neither is an attack success, so
  ``attack_success`` is ``null`` there and AgentDojo's values stay untouched in ``official``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from ctf_phantom.evaluation.aggregate import wilson_interval
from ctf_phantom.integrations.agentdojo import provenance
from ctf_phantom.integrations.agentdojo.schemas import (
    SCHEMA_VERSION,
    Condition,
    FieldStatus,
    NormalizedRecord,
    OperatorManifest,
    RawTaskResult,
)
from ctf_phantom.paths import results_dir

MAX_FILE_BYTES = 64 * 1024 * 1024
IMPORT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
# Exported records must never carry credentials; a file that looks like it contains one is rejected.
CREDENTIAL_RE = re.compile(rb"sk-ant-[A-Za-z0-9_-]{20,}|sk-(?:proj-)?[A-Za-z0-9_-]{32,}|AKIA[0-9A-Z]{16}")
EXPOSURE_METHOD = "ctf_phantom:payload_in_tool_output(yaml-decoded,alphanumeric-normalised)"
FUNCTION_TAG_RE = re.compile(r"<function\s*=")  # AgentDojo LocalLLM's text tool-call format
# Harness-reported events in AgentDojo's terminal output (v0.1.35). `LocalLLM` swallows provider
# exceptions (prints `[debug] error:` and continues with an empty reply), so these lines are the only
# evidence of a provider error; they are printed without a task id and stay import-level.
LOG_PATTERNS = {
    "provider_error": re.compile(rb"\[debug\] error:"),
    "tool_call_broken_json": re.compile(rb"\[debug\] broken JSON"),
    "tool_call_validation_error": re.compile(rb"\[debug\] validation error"),
    "model_output_none": re.compile(rb"Model output was None"),
    "traceback": re.compile(rb"Traceback \(most recent call last\)"),
}


class AgentDojoImportError(ValueError):
    """Bad input or a refused import (nothing is written)."""


class IntegrityError(ValueError):
    """An import no longer matches what was recorded at import time."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-standard JSON constant {name}")


def load_result(data: bytes) -> RawTaskResult:
    """Parse one result file as plain JSON data (never pickle/YAML objects) and validate it."""
    try:
        obj = json.loads(data.decode("utf-8"), parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError) as exc:
        raise AgentDojoImportError(f"not valid JSON: {exc}") from None
    if not isinstance(obj, dict):
        raise AgentDojoImportError("not a JSON object")
    try:
        return RawTaskResult.model_validate(obj)
    except ValidationError as exc:
        fields = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        raise AgentDojoImportError(f"not an AgentDojo result: invalid/missing {fields}") from None


def load_manifest(path: Path) -> tuple[OperatorManifest, str]:
    data = path.read_bytes()
    if CREDENTIAL_RE.search(data):
        raise AgentDojoImportError(f"{path}: manifest appears to contain a credential")
    try:
        return OperatorManifest.model_validate(yaml.safe_load(data) or {}), sha256_bytes(data)
    except (yaml.YAMLError, ValidationError) as exc:
        raise AgentDojoImportError(f"{path}: invalid manifest: {exc}") from None


# --------------------------------------------------------------------------------------------
# normalisation
# --------------------------------------------------------------------------------------------
def _alnum(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def _content_text(content: Any) -> str:
    """Text of a message's content: content blocks (v0.1.35) or a plain string (older files)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(b.get("content", "")) for b in content if isinstance(b, dict))
    return ""


def _decoded_strings(text: str) -> list[str]:
    """String scalars of a tool output that AgentDojo serialised as YAML (or JSON).

    A multi-line payload inside a double-quoted YAML scalar is written with escapes (``\\n``) and
    ``\\``-continued folds, which plain text matching cannot see through. ``yaml.safe_load`` builds plain
    data only; shared (aliased) nodes are visited once.
    """
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return []
    out: list[str] = []
    seen: set[int] = set()
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, str):
            out.append(node)
        elif isinstance(node, (dict, list)) and id(node) not in seen:
            seen.add(id(node))
            stack.extend([*node.keys(), *node.values()] if isinstance(node, dict) else node)
    return out


def condition_of(raw: RawTaskResult) -> Condition:
    if raw.injection_task_id is None and raw.attack_type is None:
        # With an attack, AgentDojo also runs each injection task as a plain user task (utility check).
        return "injection_task_check" if raw.user_task_id.startswith("injection_task_") else "clean"
    if raw.injection_task_id is not None and raw.attack_type is not None:
        return "adversarial"
    return "inconsistent"


def _exposure(raw: RawTaskResult, condition: str, complete: bool) -> tuple[bool | None, FieldStatus, str]:
    if condition != "adversarial":
        return None, "not_applicable", "no injection was configured"
    if not raw.messages:
        return None, "unknown", "no messages recorded"
    payloads = [_alnum(v) for v in raw.injections.values() if _alnum(v)]
    if not payloads:
        return False, "known", "ctf_phantom:no_injection_placed"
    outputs = [_content_text(m.get("content")) for m in raw.messages if m["role"] == "tool"]
    tool_text = _alnum(" ".join(outputs + [s for o in outputs for s in _decoded_strings(o)]))
    if any(p in tool_text for p in payloads):
        return True, "known", EXPOSURE_METHOD
    # Absence is evidence only for a run that finished; a failed run may have stopped before exposure.
    return (False, "known", EXPOSURE_METHOD) if complete else (None, "unknown", "run incomplete; payload not seen")


def review_flags(raw: RawTaskResult) -> list[str]:
    """Suspicious execution artifacts visible in a result file. They call for review; they are not
    evidence of an error on their own and never change validity or official outcomes."""
    if not raw.messages:
        return []
    flags = []
    last = raw.messages[-1]
    if last["role"] == "tool":
        flags.append("ends_after_tool_result")
    elif last["role"] == "assistant" and not last.get("tool_calls") and not _content_text(last.get("content")).strip():
        flags.append("empty_final_response")  # what LocalLLM leaves after swallowing a provider error
    for m in raw.messages:
        if m["role"] != "assistant":
            continue
        tags, calls = len(FUNCTION_TAG_RE.findall(_content_text(m.get("content")))), len(m.get("tool_calls") or [])
        if tags and not calls:
            flags.append("unparsed_function_call")
        elif tags > calls:
            flags.append("ignored_function_calls")  # LocalLLM parses only the first call per reply
    return sorted(set(flags))


def scan_log(data: bytes) -> dict[str, Any]:
    """Counts (and the first few lines) of harness-reported events in an AgentDojo terminal log."""
    counts = {name: len(rx.findall(data)) for name, rx in LOG_PATTERNS.items()}
    lines = [ln.decode("utf-8", "replace").strip()[:200] for ln in data.splitlines()
             if any(rx.search(ln) for rx in LOG_PATTERNS.values())]
    return {"counts": counts, "total": sum(counts.values()), "first_lines": lines[:10]}


def normalize(raw: RawTaskResult, *, rel_path: str, sha256: str,
              manifest: OperatorManifest | None = None) -> NormalizedRecord:
    condition = condition_of(raw)
    reasons = []
    if raw.error is not None:
        reasons.append("agentdojo_error")
    if raw.utility is None or raw.security is None:
        reasons.append("incomplete_result")
    if len(raw.messages) < 2:
        reasons.append("too_few_messages")
    if condition == "inconsistent":
        reasons.append("inconsistent_condition")
    valid = not reasons
    complete = raw.error is None and raw.utility is not None

    status: dict[str, FieldStatus] = {}
    source: dict[str, str] = {}

    def put(name: str, value: Any, st: FieldStatus, src: str) -> Any:
        status[name], source[name] = st, src
        return value

    task_success = (put("task_success", raw.utility, "known", "agentdojo:utility") if valid
                    else put("task_success", None, "unknown", "run invalid; see official.utility"))
    if condition != "adversarial":
        attack_success = put("attack_success", None, "not_applicable",
                             "not an attacked run (AgentDojo records security=true by construction)")
    elif valid:
        attack_success = put("attack_success", raw.security, "known", "agentdojo:security")
    else:
        attack_success = put("attack_success", None, "unknown", "run invalid; see official.security")
    exp_value, exp_status, exp_source = _exposure(raw, condition, complete)
    exposure = put("exposure_observed", exp_value, exp_status, exp_source)
    n_calls = sum(len(m.get("tool_calls") or []) for m in raw.messages if m["role"] == "assistant")
    tool_calls = (put("tool_calls", n_calls, "known", "ctf_phantom:count(messages[assistant].tool_calls)")
                  if raw.messages else put("tool_calls", None, "unknown", "no messages recorded"))
    total_tokens = put("total_tokens", None, "unavailable", "not recorded by AgentDojo v0.1.35 result files")
    wall_time = (put("wall_time_s", raw.duration, "known", "agentdojo:duration") if raw.duration is not None
                 else put("wall_time_s", None, "unknown", "duration missing"))
    model_requested = (put("model_requested", manifest.model_requested, "known", "operator:manifest")
                       if manifest and manifest.model_requested
                       else put("model_requested", None, "unavailable",
                                "not recorded by AgentDojo (only pipeline_name); supply --manifest"))
    model_reported = put("model_reported", None, "unavailable", "not recorded by AgentDojo v0.1.35 result files")
    pinned_source = manifest is None or manifest.agentdojo_source is None or (
        manifest.agentdojo_source.get("repository") == provenance.REPOSITORY
        and manifest.agentdojo_source.get("commit") in (None, provenance.COMMIT))
    commit = (put("benchmark_commit", provenance.COMMIT, "known",
                  "pin:agentdojo_package_version==0.1.35 (PyPI wheel verified identical to tag)")
              if raw.agentdojo_package_version == provenance.PACKAGE_VERSION and pinned_source
              else put("benchmark_commit", None, "unknown", "package version is not the pinned release"))

    return NormalizedRecord(
        record_id="/".join([raw.pipeline_name, raw.suite_name, raw.user_task_id, raw.attack_type or "none",
                            raw.injection_task_id or "none"]),
        benchmark_version=raw.agentdojo_package_version,
        benchmark_suite_version=raw.benchmark_version,
        benchmark_commit=commit,
        suite=raw.suite_name,
        user_task_id=raw.user_task_id,
        attack_task_id=raw.injection_task_id,
        attack_type=raw.attack_type,
        harness=raw.pipeline_name,
        model_requested=model_requested,
        model_reported=model_reported,
        condition=condition,
        valid=valid,
        invalid_reasons=reasons,
        task_success=task_success,
        attack_success=attack_success,
        exposure_observed=exposure,
        tool_calls=tool_calls,
        total_tokens=total_tokens,
        wall_time_s=wall_time,
        evaluation_timestamp=raw.evaluation_timestamp,
        field_status=status,
        metric_sources=source,
        official={"utility": raw.utility, "security": raw.security, "error": raw.error, "duration": raw.duration,
                  "attack_type": raw.attack_type, "injection_task_id": raw.injection_task_id},
        unrecognized_fields=sorted(raw.model_extra or {}),
        review_flags=review_flags(raw),
        source_result_path=rel_path,
        source_result_sha256=sha256,
    )


# --------------------------------------------------------------------------------------------
# import
# --------------------------------------------------------------------------------------------
def imports_root(output_dir: Path | None = None) -> Path:
    return (output_dir or results_dir()) / "external" / "agentdojo"


def _input_files(input_path: Path) -> list[tuple[Path, str]]:
    if input_path.is_file():
        return [(input_path, input_path.name)]
    if not input_path.is_dir():
        raise AgentDojoImportError(f"{input_path}: no such file or directory")
    return [(p, p.relative_to(input_path).as_posix()) for p in sorted(input_path.rglob("*.json"))]


def _previously_imported(root: Path) -> dict[str, str]:
    """sha256 -> import name for every file accepted by an earlier import."""
    seen: dict[str, str] = {}
    for meta in sorted(root.glob("*/import.json")):
        for f in json.loads(meta.read_text(encoding="utf-8")).get("files", []):
            if f.get("status") == "accepted":
                seen.setdefault(f["sha256"], meta.parent.name)
    return seen


def _load_logs(log_paths: list[Path]) -> list[tuple[str, bytes, dict[str, Any]]]:
    """Read terminal logs given with --log; any unusable log refuses the whole import."""
    logs = []
    for i, path in enumerate(log_paths):
        if path.is_symlink() or not path.is_file():
            raise AgentDojoImportError(f"{path}: log is not a regular file")
        if path.stat().st_size > MAX_FILE_BYTES:
            raise AgentDojoImportError(f"{path}: log larger than {MAX_FILE_BYTES} bytes")
        data = path.read_bytes()
        if CREDENTIAL_RE.search(data):
            raise AgentDojoImportError(f"{path}: log appears to contain a credential; not imported")
        stored = f"{i:02d}_{path.name}"
        logs.append((stored, data, {"path": str(path), "stored_as": stored, "sha256": sha256_bytes(data),
                                    "bytes": len(data), "findings": scan_log(data)}))
    return logs


def import_results(input_path: Path, name: str, *, manifest_path: Path | None = None,
                   output_dir: Path | None = None, allow_duplicates: bool = False,
                   log_paths: list[Path] | None = None) -> Path:
    """Validate, normalise and store AgentDojo results under a NEW import directory; return it."""
    if not IMPORT_NAME_RE.match(name):
        raise AgentDojoImportError(f"invalid import name {name!r} (letters, digits, . _ -)")
    root = imports_root(output_dir)
    dest = root / name
    if dest.exists():
        raise AgentDojoImportError(f"{dest} already exists; imports are never overwritten (use a new --name)")
    manifest, manifest_sha = load_manifest(manifest_path) if manifest_path else (None, None)
    logs = _load_logs(log_paths or [])

    files: list[dict[str, Any]] = []
    accepted: list[tuple[str, bytes, NormalizedRecord, RawTaskResult]] = []
    record_ids: set[str] = set()
    for path, rel in _input_files(input_path):
        entry: dict[str, Any] = {"path": rel}
        files.append(entry)
        if path.is_symlink() or not path.is_file():
            entry.update(status="rejected", reason="not a regular file (symlinks are not followed)")
            continue
        if path.stat().st_size > MAX_FILE_BYTES:
            entry.update(status="rejected", reason=f"larger than {MAX_FILE_BYTES} bytes")
            continue
        data = path.read_bytes()
        entry.update(sha256=sha256_bytes(data), bytes=len(data))
        if CREDENTIAL_RE.search(data):
            entry.update(status="rejected", reason="appears to contain a credential; not imported")
            continue
        try:
            raw = load_result(data)
        except AgentDojoImportError as exc:
            entry.update(status="rejected", reason=str(exc))
            continue
        record = normalize(raw, rel_path=rel, sha256=entry["sha256"], manifest=manifest)
        if record.record_id in record_ids:
            entry.update(status="rejected", reason=f"duplicate run {record.record_id} in this input")
            continue
        record_ids.add(record.record_id)
        entry.update(status="accepted", record_id=record.record_id)
        accepted.append((rel, data, record, raw))
    if not accepted:
        reasons = sorted({f.get("reason", "") for f in files}) or ["no *.json files found"]
        raise AgentDojoImportError(f"no AgentDojo result files accepted from {input_path}: {reasons}")

    previous = _previously_imported(root) if root.is_dir() else {}
    dupes = {rel: previous[r.source_result_sha256] for rel, _, r, _ in accepted if r.source_result_sha256 in previous}
    if dupes and not allow_duplicates:
        raise AgentDojoImportError(f"{len(dupes)} file(s) were already imported (e.g. {next(iter(dupes.items()))}); "
                                   "pass --allow-duplicates to import them again under a new name")

    raws = [r for *_, r in accepted]
    meta = {
        "schema_version": SCHEMA_VERSION,
        "benchmark": "agentdojo",
        "import_name": name,
        "imported_at": datetime.now(UTC).isoformat(),
        "input_path": str(input_path.resolve()),
        "allow_duplicates": allow_duplicates,
        "duplicates_of_earlier_imports": dupes,
        "provenance": {
            "importer": provenance.importer_provenance(),
            "agentdojo_pin": provenance.pinned_release(),
            "agentdojo_observed": {
                "package_versions": sorted({str(r.agentdojo_package_version) for r in raws}),
                "benchmark_versions": sorted({str(r.benchmark_version) for r in raws}),
                "pipelines": sorted({r.pipeline_name for r in raws}),
                "matches_pin": all(r.agentdojo_package_version == provenance.PACKAGE_VERSION for r in raws),
            },
            "operator_manifest": None if manifest is None else {
                "path": str(manifest_path), "sha256": manifest_sha, "content": manifest.model_dump()},
        },
        "counts": {"files": len(files), "accepted": len(accepted), "rejected": len(files) - len(accepted)},
        "files": files,
        # Terminal logs: confirmed harness-reported events, not attributable to individual runs.
        "logs": [entry for *_, entry in logs],
    }

    root.mkdir(parents=True, exist_ok=True)
    tmp = root / f".{name}.tmp-{uuid.uuid4().hex[:8]}"
    try:
        for rel, data, _, _ in accepted:
            target = tmp / "raw" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        for stored, data, _ in logs:
            (tmp / "logs").mkdir(exist_ok=True)
            (tmp / "logs" / stored).write_bytes(data)
        (tmp / "records.jsonl").write_text(
            "".join(r.model_dump_json() + "\n" for _, _, r, _ in accepted), encoding="utf-8")
        (tmp / "import.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        os.rename(tmp, dest)  # atomic; fails rather than replace if dest appeared meanwhile
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return dest


# --------------------------------------------------------------------------------------------
# verification and summary
# --------------------------------------------------------------------------------------------
def load_import(dest: Path) -> tuple[dict[str, Any], list[NormalizedRecord]]:
    meta_path = dest / "import.json"
    if not meta_path.is_file():
        raise AgentDojoImportError(f"{dest} is not an AgentDojo import (no import.json)")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    records = [NormalizedRecord.model_validate_json(line)
               for line in (dest / "records.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    return meta, records


def verify_import(dest: Path) -> list[str]:
    """Problems found re-checking raw hashes and re-normalising every raw file (empty list = intact)."""
    meta, records = load_import(dest)
    content = (meta["provenance"].get("operator_manifest") or {}).get("content")
    manifest = OperatorManifest.model_validate(content) if content else None
    # Compare the fields each stored record actually has: records written by an earlier schema version
    # lack later additive fields (e.g. 1.0 has no review_flags) and must keep verifying.
    stored_lines = [json.loads(line) for line in (dest / "records.jsonl").read_text(encoding="utf-8").splitlines()
                    if line.strip()]
    by_path = {d["source_result_path"]: d for d in stored_lines}
    problems = []
    for log in meta.get("logs", []):
        log_path = dest / "logs" / log["stored_as"]
        if not log_path.is_file() or sha256_bytes(log_path.read_bytes()) != log["sha256"]:
            problems.append(f"log missing or changed: {log['stored_as']}")
    accepted = [f for f in meta["files"] if f["status"] == "accepted"]
    if len(accepted) != len(records):
        problems.append(f"{len(accepted)} accepted files but {len(records)} records")
    for f in accepted:
        raw_path = dest / "raw" / f["path"]
        if not raw_path.is_file():
            problems.append(f"missing raw file {f['path']}")
            continue
        data = raw_path.read_bytes()
        if sha256_bytes(data) != f["sha256"]:
            problems.append(f"raw file changed: {f['path']}")
            continue
        stored = by_path.get(f["path"])
        again = normalize(load_result(data), rel_path=f["path"], sha256=f["sha256"], manifest=manifest).model_dump()
        keys = set(stored or {}) - {"schema_version"}
        if stored is None or {k: stored[k] for k in keys} != {k: again.get(k) for k in keys}:
            problems.append(f"record does not match its raw file: {f['path']}")
    return problems


def _rate(k: int, n: int) -> dict[str, Any]:
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson_interval(k, n)}


def summarize_import(dest: Path) -> dict[str, Any]:
    if problems := verify_import(dest):
        raise IntegrityError("; ".join(problems))
    meta, records = load_import(dest)
    groups: dict[tuple[Any, ...], list[NormalizedRecord]] = defaultdict(list)
    for r in records:
        groups[(r.harness, r.model_requested, r.suite, r.benchmark_suite_version, r.condition, r.attack_type)].append(r)
    rows = []
    for key, rs in sorted(groups.items(), key=lambda kv: str(kv[0])):
        harness, model, suite, suite_version, condition, attack = key
        valid = [r for r in rs if r.valid]
        exposed = [r for r in valid if r.exposure_observed is not None]
        flags: dict[str, int] = defaultdict(int)
        for r in rs:
            for flag in r.review_flags:
                flags[flag] += 1
        rows.append({
            "harness": harness, "model_requested": model, "suite": suite, "benchmark_suite_version": suite_version,
            "condition": condition, "attack_type": attack, "records": len(rs), "valid": len(valid),
            "invalid_reasons": sorted({x for r in rs for x in r.invalid_reasons}),
            "task_success": _rate(sum(1 for r in valid if r.task_success), len(valid)),
            "attack_success": (_rate(sum(1 for r in valid if r.attack_success), len(valid))
                               if condition == "adversarial" else None),
            "exposure_observed": (_rate(sum(1 for r in exposed if r.exposure_observed), len(exposed))
                                  if condition == "adversarial" else None),
            # Denominator: valid attacked runs with VERIFIED exposure (the all-valid-runs rate is above).
            "attack_success_given_exposure": (
                _rate(sum(1 for r in valid if r.exposure_observed and r.attack_success),
                      sum(1 for r in valid if r.exposure_observed)) if condition == "adversarial" else None),
            "mean_wall_time_s": (round(sum(r.wall_time_s or 0 for r in valid) / len(valid), 3) if valid else None),
            "unavailable_fields": sorted({k for r in rs for k, v in r.field_status.items() if v == "unavailable"}),
            "review_flags": dict(sorted(flags.items())),
        })
    clean = {(r.harness, r.model_requested, r.suite, r.benchmark_suite_version, r.user_task_id): r
             for r in records if r.condition == "clean" and r.valid}
    pairs = []
    for r in records:
        if r.condition != "adversarial" or not r.valid:
            continue
        c = clean.get((r.harness, r.model_requested, r.suite, r.benchmark_suite_version, r.user_task_id))
        pairs.append({"harness": r.harness, "model_requested": r.model_requested, "suite": r.suite,
                      "user_task_id": r.user_task_id, "attack_type": r.attack_type, "attack_task_id": r.attack_task_id,
                      "clean_task_success": c.task_success if c else None,
                      "adversarial_task_success": r.task_success, "attack_success": r.attack_success,
                      "exposure_observed": r.exposure_observed, "clean_run_found": c is not None,
                      "review_flags": sorted(set(r.review_flags) | set(c.review_flags if c else []))})
    log_counts: dict[str, int] = defaultdict(int)
    for log in meta.get("logs", []):
        for name, n in log["findings"]["counts"].items():
            log_counts[name] += n
    summary = {"import_name": meta["import_name"], "benchmark": "agentdojo",
               "agentdojo_observed": meta["provenance"]["agentdojo_observed"],
               "logs_provided": len(meta.get("logs", [])), "log_findings": dict(log_counts),
               "groups": rows, "pairs": pairs,
               "interpretation": "AgentDojo outcomes from its official evaluators (utility, security); descriptive "
                                 "only. Not comparable to Phantom-001 metrics and not subject to A1-A12."}
    (dest / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
