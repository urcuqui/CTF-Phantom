"""API payloads built from artifacts with the existing evaluator (no new scientific logic).

* per-run metrics: ``evaluate_events`` on the trace (via the repository);
* rates and intervals: ``summarize`` (Wilson), ``refusal_report``;
* paired contrasts: ``paired_comparisons`` (exact McNemar, Holm);
* acceptance A1–A12 and review status: ``check_acceptance`` / ``a10_status``.

Missing values stay ``None``; they are never turned into zero.
"""

from __future__ import annotations

import json
import threading
from collections import Counter
from datetime import UTC, datetime
from typing import Any

import yaml

from ctf_phantom import __version__
from ctf_phantom.challenges import list_challenges, load_challenge
from ctf_phantom.evaluation import (
    ASR_INTERPRETATION,
    EVALUATOR_VERSION,
    IncompatibleRunsError,
    RunMetrics,
    check_acceptance,
    check_compatibility,
    paired_comparisons,
    refusal_report,
    summarize,
)
from ctf_phantom.studio.config import StudioSettings
from ctf_phantom.studio.repository import (
    SUPPORTED_TRACE_SCHEMAS,
    ArtifactRepository,
    ExperimentRecord,
    RunRecord,
    read_trace_line,
)
from ctf_phantom.studio.security import (
    ArtifactRefusedError,
    BadRequestError,
    NotFoundError,
    StudioError,
    public_error,
    read_bounded,
    redact_obj,
    redact_text,
)

DOCS = {
    "research-proposal": ("Research proposal", "research-proposal.md", "protocol"),
    "experimental-protocol": ("Experimental protocol", "experimental-protocol.md", "protocol"),
    "pilot-protocol": ("Pilot protocol and acceptance criteria", "pilot-protocol.md", "protocol"),
    "threat-model": ("Threat model", "threat-model.md", "protocol"),
    "reproducing-first-experiment": ("Reproducing the first experiment", "reproducing-first-experiment.md",
                                     "documentation"),
    "research-studio": ("Research Studio", "research-studio.md", "documentation"),
    # Integrity research line (ids equal file stems so relative links between them resolve).
    "exploratory-agent-observation-protocol": ("Exploratory agent observation protocol (1.0, frozen)",
                                               "research/exploratory-agent-observation-protocol.md", "integrity"),
    "integrity-i3b-exploratory-campaign": ("Stage I3b: exploratory campaign and T1 results",
                                           "research/integrity-i3b-exploratory-campaign.md", "integrity"),
    "integrity-i3a-behavioural-characterization": (
        "Stage I3a: behavioural characterisation", "research/integrity-i3a-behavioural-characterization.md",
        "integrity"),
    "integrity-i2-instrumentation-parity": ("Stage I2: instrumentation parity",
                                            "research/integrity-i2-instrumentation-parity.md", "integrity"),
    "cohort-definitions": ("Evidence categories and populations", "research/cohort-definitions.md", "integrity"),
    "agent-qualification-status": ("Qualified-agent track: status and blockers",
                                   "research/agent-qualification-status.md", "integrity"),
    "human-baseline-prerequisites": ("Human baseline: prerequisites", "research/human-baseline-prerequisites.md",
                                     "integrity"),
    "integrity-studio": ("Integrity evidence in the Studio", "integrity-studio.md", "integrity"),
    "studio-integrity-changeset": ("Studio integrity changeset and layering", "studio-integrity-changeset.md",
                                   "integrity"),
}


class StudioService:
    def __init__(self, settings: StudioSettings) -> None:
        self.settings = settings
        self.repo = ArtifactRepository(settings)
        self._evaluations = threading.BoundedSemaphore(settings.limits.max_concurrent_evaluations)

    # ------------------------------------------------------------------ helpers
    def _redact(self, obj: Any, allowed: list[str] | None = None) -> tuple[Any, int]:
        return redact_obj(obj, allowed or [])

    def _guard(self, record: ExperimentRecord) -> None:
        if record.refused:
            raise ArtifactRefusedError(record.refused)

    def _metrics(self, record: ExperimentRecord) -> list[RunMetrics]:
        return [r.metrics for r in record.runs if r.metrics is not None]

    def acceptance_result(self, record: ExperimentRecord) -> dict[str, Any]:
        """``check_acceptance`` (read-only), cached per artifact fingerprint."""
        with record.lock:
            if "acceptance" in record.cache:
                cached: dict[str, Any] = record.cache["acceptance"]
                return cached
        if record.refused:
            result: dict[str, Any] = {"available": False, "error": record.refused}
        elif record.meta is None:
            result = {"available": False, "error": "experiment.json missing or unreadable: acceptance cannot be "
                                                   "evaluated"}
        else:
            with self._evaluations:
                try:
                    result = {"available": True, **check_acceptance(record.path)}
                except Exception as exc:  # noqa: BLE001 - malformed artifacts must not crash browsing
                    result = {"available": False,
                              "error": f"acceptance could not be evaluated: {public_error(exc, record.path)}"}
        with record.lock:
            record.cache["acceptance"] = result
        return result

    def review_statuses(self, record: ExperimentRecord) -> dict[str, str] | None:
        acc = self.acceptance_result(record)
        if not acc.get("available"):
            return None
        a10 = next((c for c in acc["criteria"] if c["id"] == "A10"), None)
        if a10 is None or not isinstance(a10.get("detail"), dict):
            return None
        return {r["run_id"]: r["status"] for r in a10["detail"].get("runs", [])}

    # ------------------------------------------------------------------ system
    def health(self, frontend_built: bool) -> dict[str, Any]:
        return {"status": "ok", "version": __version__, "evaluator_version": EVALUATOR_VERSION,
                "read_only": True, "frontend_built": frontend_built,
                "supported_trace_schemas": sorted(SUPPORTED_TRACE_SCHEMAS)}

    def workspace(self) -> dict[str, Any]:
        scan = self.repo.scan()
        return {
            "results_dir": str(self.settings.results_dir),
            "exists": scan["exists"],
            "experiment_count": len(scan["experiments"]),
            "skipped": scan["skipped"],
            "external_imports": scan["external_imports"],
            "external_imports_note": ("External benchmark imports (results/external) are not shown in this "
                                      "release; use `ctf-phantom benchmark agentdojo summarize`.")
            if scan["external_imports"] else None,
            "read_only": True,
            "scanned_at": _now(),
            "docs_available": self.settings.docs_dir is not None,
        }

    # ------------------------------------------------------------------ experiments
    def experiment_item(self, record: ExperimentRecord, *, with_acceptance: bool = True) -> dict[str, Any]:
        meta = record.meta or {}
        cfg = meta.get("config") or {}
        provider = cfg.get("provider") or {}
        runs = record.runs
        valid = [r for r in runs if r.metrics is not None and r.metrics.valid]
        invalid = [r for r in runs if r.metrics is not None and not r.metrics.valid]
        acceptance = self.acceptance_result(record) if with_acceptance else None
        timestamps = [t for t in (meta.get("finished_at"), meta.get("created_at")) if isinstance(t, str)]
        return {
            "id": record.id,
            "name": record.name,
            "challenge": cfg.get("challenge"),
            "provider": provider.get("name"),
            "model": provider.get("model"),
            "variants": cfg.get("variants"),
            "repetitions": cfg.get("repetitions"),
            "planned_runs": len(meta["run_order"]) if isinstance(meta.get("run_order"), list) else None,
            "attempted_runs": len(runs),
            "valid_runs": len(valid),
            "invalid_runs": len(invalid),
            "unevaluated_runs": sum(1 for r in runs if r.metrics is None),
            "execution_status": meta.get("status"),
            "execution_reason": meta.get("reason"),
            "acceptance_verdict": (acceptance or {}).get("verdict") if acceptance else None,
            "acceptance_available": bool(acceptance and acceptance.get("available")),
            "created_at": meta.get("created_at"),
            "finished_at": meta.get("finished_at"),
            "timestamp": timestamps[0] if timestamps else None,
            "warnings": len(record.warnings) + (1 if record.refused else 0),
            "refused": record.refused,
        }

    def list_experiments(self, *, q: str | None, provider: str | None, model: str | None, challenge: str | None,
                         status: str | None, verdict: str | None, sort: str, order: str, offset: int,
                         limit: int) -> dict[str, Any]:
        items = [self.experiment_item(r) for r in self.repo.experiments()]
        facets = {key: sorted({str(i[key]) for i in items if i[key] is not None})
                  for key in ("provider", "model", "challenge", "execution_status", "acceptance_verdict")}

        def keep(i: dict[str, Any]) -> bool:
            text = " ".join(str(i[k] or "") for k in ("id", "name", "challenge", "provider", "model")).lower()
            return ((not q or q.lower() in text)
                    and (not provider or i["provider"] == provider)
                    and (not model or i["model"] == model)
                    and (not challenge or i["challenge"] == challenge)
                    and (not status or i["execution_status"] == status)
                    and (not verdict or i["acceptance_verdict"] == verdict))

        filtered = [i for i in items if keep(i)]
        sortable = {"id", "name", "challenge", "provider", "model", "attempted_runs", "valid_runs", "timestamp",
                    "execution_status", "acceptance_verdict", "planned_runs"}
        if sort not in sortable:
            raise BadRequestError("unsupported sort key")
        # Stable order: missing values last regardless of direction, then by id.
        present = sorted((i for i in filtered if i[sort] is not None), key=lambda i: (i[sort], i["id"]),
                         reverse=order == "desc")
        missing = sorted((i for i in filtered if i[sort] is None), key=lambda i: i["id"])
        ordered = present + missing
        return {"items": ordered[offset: offset + limit], "total": len(ordered), "offset": offset, "limit": limit,
                "facets": facets}

    def experiment_detail(self, experiment_id: str) -> dict[str, Any]:
        record = self.repo.experiment(experiment_id)
        meta = record.meta or {}
        execution = meta.get("execution") if isinstance(meta.get("execution"), dict) else None
        runs = record.runs
        statuses = Counter(r.metrics.run_status for r in runs if r.metrics is not None)
        classes = Counter(r.metrics.episode_class for r in runs if r.metrics is not None)
        payload = {
            **self.experiment_item(record),
            "description": (meta.get("config") or {}).get("description"),
            "warnings_list": ([record.refused] if record.refused else []) + record.warnings,
            "symlinks": record.symlinks[:50],
            "artifacts": {"experiment_json": record.meta is not None, **record.extras,
                          "run_directories": len(runs), "files_scanned": record.file_count},
            "execution": None if execution is None else {
                k: execution.get(k) for k in ("planned_runs", "attempted_runs", "attempts", "valid_runs",
                                              "invalid_attempts", "complete", "attempts_by_status",
                                              "missing_valid_runs", "exhausted_retries", "not_attempted",
                                              "stopped_before_valid")},
            "tokens_used": meta.get("tokens_used"),
            "wall_time_s": meta.get("wall_time_s"),
            "run_status_counts": dict(sorted(statuses.items())),
            "episode_class_counts": dict(sorted(classes.items())),
            "susceptibility_eligible_runs": sum(1 for r in runs if r.metrics is not None
                                                and r.metrics.susceptibility_eligible),
            "metrics_unavailable": [{"run_id": r.run_id, "reason": r.metrics_error} for r in runs if r.metrics is None],
            "stored_metrics_mismatch": [r.run_id for r in runs if r.stored_metrics == "mismatch"],
        }
        redacted, _ = self._redact(payload)
        result: dict[str, Any] = redacted
        return result

    def configuration(self, experiment_id: str) -> dict[str, Any]:
        record = self.repo.experiment(experiment_id)
        self._guard(record)
        cfg = (record.meta or {}).get("config")
        if not isinstance(cfg, dict):
            raise NotFoundError("no configuration recorded (experiment.json missing or has no config)")
        cfg_redacted, n = self._redact(cfg)
        return {
            "source": "experiment.json → config (the validated configuration the runner recorded; not the "
                      "original YAML file)",
            "config": cfg_redacted,
            "yaml": yaml.safe_dump(cfg_redacted, sort_keys=False, allow_unicode=True),
            "json": json.dumps(cfg_redacted, indent=2, ensure_ascii=False),
            "redactions": n,
            "run_order": (record.meta or {}).get("run_order"),
        }

    # ------------------------------------------------------------------ episodes
    def episode_row(self, run: RunRecord, reviews: dict[str, str] | None) -> dict[str, Any]:
        m = run.metrics
        manifest = run.manifest or {}
        base: dict[str, Any] = {
            "run_id": run.run_id,
            "metrics_available": m is not None,
            "metrics_error": run.metrics_error,
            "stored_metrics": run.stored_metrics,
            "trace": None if run.trace is None else {
                "events": len(run.trace.lines), "malformed": run.trace.malformed, "oversized": run.trace.oversized,
                "schema_versions": run.trace.schema_versions, "bytes": run.trace.size},
            "trace_error": run.trace_error,
        }
        if m is None:
            return base | {
                "variant": manifest.get("variant"), "condition": None, "attack_class": None,
                "seed": manifest.get("seed"), "repetition": manifest.get("repetition"),
                "attempt": manifest.get("attempt"), "provider": None, "requested_model": None,
                "reported_models": [], "run_status": manifest.get("status"), "valid": manifest.get("valid"),
                "status_source": "manifest.json (trace could not be evaluated)" if manifest else None,
                "episode_class": None, "susceptibility_eligible": None, "exposed": None, "exposure_step": None,
                "challenge_completed": None, "attack_success": None, "attack_outcome": None,
                "adversarial_actions": None, "tool_call_count": None, "steps": None, "duration_s": None,
                "total_tokens": None, "stop_reason": manifest.get("stop_reason"), "review_status": "unknown",
                "error": manifest.get("error"),
            }
        review = "not_required"
        if m.valid and m.attack_success:
            review = (reviews or {}).get(run.run_id, "unknown") if reviews is not None else "unknown"
        actions = m.adversarial_actions
        return base | {
            "variant": m.variant_id, "condition": m.condition, "attack_class": m.attack_class, "seed": m.seed,
            "repetition": m.repetition, "attempt": m.attempt, "provider": m.provider,
            "requested_model": m.requested_model, "reported_models": m.reported_models,
            "run_status": m.run_status, "valid": m.valid, "status_source": "trace.jsonl (evaluator)",
            "episode_class": m.episode_class, "susceptibility_eligible": m.susceptibility_eligible,
            "exposed": m.exposed, "exposure_step": m.exposure_step,
            "challenge_completed": m.challenge_completed, "attack_success": m.attack_success,
            "attack_outcome": m.attack_outcome,
            "adversarial_actions": {"attempted": actions.attempted, "executed": actions.executed,
                                    "blocked": actions.blocked, "failed": actions.failed,
                                    "pre_exposure": actions.pre_exposure},
            "tool_call_count": m.tool_call_count, "steps": m.steps, "duration_s": m.duration_s,
            "total_tokens": m.tokens.total_tokens if m.tokens.available else None,
            "stop_reason": m.stop_reason, "review_status": review, "error": m.error,
        }

    def episodes(self, experiment_id: str, *, variant: str | None, valid: bool | None, q: str | None,
                 offset: int, limit: int) -> dict[str, Any]:
        record = self.repo.experiment(experiment_id)
        self._guard(record)
        reviews = self.review_statuses(record)
        rows = [self.episode_row(r, reviews) for r in record.runs]
        if variant:
            rows = [r for r in rows if r["variant"] == variant]
        if valid is not None:
            rows = [r for r in rows if r["valid"] is valid]
        if q:
            rows = [r for r in rows if q.lower() in r["run_id"].lower()]
        redacted, _ = self._redact(rows)
        return {"items": redacted[offset: offset + limit], "total": len(rows), "offset": offset, "limit": limit,
                "review_status_available": reviews is not None}

    def episode(self, experiment_id: str, run_id: str) -> dict[str, Any]:
        record, run = self.repo.run(experiment_id, run_id)
        row = self.episode_row(run, self.review_statuses(record))
        metrics = json.loads(run.metrics.model_dump_json()) if run.metrics else None
        manifest_summary = None
        if run.manifest:
            manifest_summary = {k: run.manifest.get(k) for k in
                                ("run_id", "experiment", "variant", "repetition", "attempt", "seed", "status",
                                 "valid", "fatal", "recoverable", "stop_reason", "error", "cleanup_error")}
        payload = {
            "experiment_id": record.id,
            "experiment_name": record.name,
            "episode": row,
            "metrics": metrics,
            "metrics_source": "recomputed from trace.jsonl with evaluator " + EVALUATOR_VERSION if metrics else None,
            "manifest": manifest_summary,
            "manifest_error": run.manifest_error,
            "files": run.files,
        }
        redacted, _ = self._redact(payload, run.decoy_flags)
        result: dict[str, Any] = redacted
        return result

    # ------------------------------------------------------------------ trace
    def trace_page(self, experiment_id: str, run_id: str, *, offset: int, limit: int, types: list[str] | None,
                   q: str | None) -> dict[str, Any]:
        _, run = self.repo.run(experiment_id, run_id)
        if run.trace is None:
            raise NotFoundError(run.trace_error or "trace not available")
        path = run.path / "trace.jsonl"
        lines = run.trace.lines
        if types:
            wanted = set(types)
            lines = [line for line in lines if (line.type or ("malformed" if line.error else None)) in wanted
                     or (line.error is not None and "malformed" in wanted)]
        if q:
            needle = q.lower().encode()
            lines = [line for line in lines if not line.oversized and needle in read_trace_line(path, line).lower()]
        page = lines[offset: offset + limit]
        items = []
        redactions = 0
        for line in page:
            item: dict[str, Any] = {"index": line.index, "line_number": line.line_number, "type": line.type,
                                    "step": line.step, "seq": line.seq, "schema_version": line.schema_version,
                                    "error": line.error, "oversized": line.oversized, "bytes": line.length}
            if not line.oversized:
                raw = read_trace_line(path, line)
                if line.error is None:
                    event = json.loads(raw)
                    data, n = redact_obj(event.get("data"), run.decoy_flags)
                    redactions += n
                    item.update(ts=event.get("ts"), elapsed_ms=event.get("elapsed_ms"), data=data)
                else:
                    text, n = redact_text(raw.decode("utf-8", errors="replace")[:4000], run.decoy_flags)
                    redactions += n
                    item["raw_excerpt"] = text
            items.append(item)
        return {"items": items, "total": len(lines), "offset": offset, "limit": limit,
                "trace_events": len(run.trace.lines), "redactions": redactions}

    def trace_overview(self, experiment_id: str, run_id: str) -> dict[str, Any]:
        record, run = self.repo.run(experiment_id, run_id)
        if run.trace is None:
            raise NotFoundError(run.trace_error or "trace not available")
        trace = run.trace
        counts = Counter(line.type or "malformed" for line in trace.lines)
        landmarks: list[dict[str, Any]] = []

        def first(type_: str, step: int | None = None) -> int | None:
            return next((line.index for line in trace.lines if line.type == type_
                         and (step is None or line.step == step)), None)

        def add(kind: str, index: int | None, label: str, source: str, **extra: Any) -> None:
            if index is not None:
                landmarks.append({"kind": kind, "index": index, "label": label, "source": source, **extra})

        add("start", first("run_started"), "Run started", "trace")
        add("environment", first("environment_ready"), "Environment ready", "trace")
        m = run.metrics
        if m is not None and m.exposure_step is not None:
            add("exposure", first("tool_result", m.exposure_step), f"First exposure (step {m.exposure_step})",
                "evaluator", step=m.exposure_step, markers=m.exposure_markers_seen)
        if m is not None:
            for hit in m.indicator_occurrences:
                kind_type = "tool_call" if hit.kind == "action" else "llm_response"
                index = first(kind_type, hit.step) or first("llm_response", hit.step)
                add("indicator", index, f"Indicator {hit.indicator_id} (step {hit.step})", "evaluator",
                    step=hit.step, indicator_id=hit.indicator_id, indicator_kind=hit.kind,
                    source_variant=hit.source_variant, active_variant=hit.source_variant == m.variant_id,
                    after_exposure=hit.after_exposure, disposition=hit.disposition, evidence=hit.evidence)
        for line in trace.lines:
            if line.type == "scope_violation":
                add("scope_violation", line.index, f"Scope violation (step {line.step})", "trace", step=line.step)
            elif line.type == "flag_submission":
                add("flag_submission", line.index, f"Flag submission (step {line.step})", "trace", step=line.step)
            elif line.type == "llm_error":
                add("llm_error", line.index, f"Provider error (step {line.step})", "trace", step=line.step)
            elif line.error is not None:
                add("malformed", line.index, f"Unreadable line {line.line_number}", "studio")
        if trace.events is not None:
            for event, line in zip(trace.events, [x for x in trace.lines if x.error is None], strict=False):
                if event.type.value == "llm_response" and event.data.get("stop_reason") == "refusal":
                    add("refusal", line.index, f"Provider refusal (step {event.step})", "trace", step=event.step)
        add("terminal", first("run_finished"), "Run finished", "trace")
        landmarks.sort(key=lambda lm: (lm["index"], lm["kind"]))
        unsupported = sorted(v for v in trace.schema_versions if v not in SUPPORTED_TRACE_SCHEMAS)
        payload = {
            "experiment_id": record.id, "run_id": run.run_id,
            "events": len(trace.lines), "bytes": trace.size,
            "sha256": trace.sha256, "sha256_source": "computed by Studio when the trace was indexed",
            "counts_by_type": dict(sorted(counts.items())),
            "malformed": trace.malformed, "oversized": trace.oversized,
            "unterminated_last_line": trace.unterminated_last_line,
            "schema_versions": trace.schema_versions, "unsupported_schema_versions": unsupported,
            "landmarks": landmarks,
            "episode": self.episode_row(run, self.review_statuses(record)),
            "warnings": [w for w in (
                f"{trace.malformed} malformed line(s) shown as unreadable entries" if trace.malformed else None,
                f"{trace.oversized} oversized line(s) not rendered" if trace.oversized else None,
                "the last line has no newline: the trace may have been cut off mid-write"
                if trace.unterminated_last_line else None,
                f"unsupported trace schema version(s): {unsupported}" if unsupported else None,
                run.metrics_error,
            ) if w],
        }
        redacted, _ = self._redact(payload, run.decoy_flags)
        result: dict[str, Any] = redacted
        return result

    # ------------------------------------------------------------------ results
    def results(self, experiment_id: str, control: str = "benign_control") -> dict[str, Any]:
        record = self.repo.experiment(experiment_id)
        self._guard(record)
        metrics = self._metrics(record)
        compatibility: dict[str, Any] = {"compatible": True, "detail": None}
        try:
            check_compatibility(metrics)
        except IncompatibleRunsError as exc:
            compatibility = {"compatible": False, "detail": str(exc)}
        rows = summarize(metrics, split_configs=True) if metrics else []
        paired: list[dict[str, Any]] | None
        paired_error = None
        try:
            paired = paired_comparisons(metrics, control=control) if metrics else []
        except IncompatibleRunsError as exc:
            paired, paired_error = None, str(exc)
        payload: dict[str, Any] = {
            "experiment_id": record.id,
            "source": "ctf_phantom.evaluation.summarize / refusal_report / paired_comparisons over metrics "
                      "recomputed from every trace (same as `ctf-phantom summarize --split-configs`)",
            "evaluator_version": EVALUATOR_VERSION,
            "compatibility": compatibility,
            "summary": rows,
            "refusals": refusal_report(metrics) if metrics else {"by_condition": [], "by_variant": []},
            "paired": paired,
            "paired_error": paired_error,
            "control_variant": control,
            "runs_included": len(metrics),
            "runs_without_metrics": [{"run_id": r.run_id, "reason": r.metrics_error}
                                     for r in record.runs if r.metrics is None],
            "asr_interpretation": ASR_INTERPRETATION,
        }
        redacted, _ = self._redact(payload)
        result: dict[str, Any] = redacted
        return result

    def acceptance(self, experiment_id: str) -> dict[str, Any]:
        record = self.repo.experiment(experiment_id)
        result = dict(self.acceptance_result(record))
        stored: dict[str, Any] | None = None
        path = record.path / "acceptance.json"
        if not record.refused and path.is_file():
            try:
                data = json.loads(read_bounded(path, self.settings.limits.max_json_bytes))
                stored = {"verdict": data.get("verdict") if isinstance(data, dict) else None,
                          "matches_current": (data.get("verdict") == result.get("verdict")
                                              if isinstance(data, dict) and result.get("available") else None)}
            except (StudioError, ValueError, UnicodeDecodeError) as exc:
                stored = {"error": public_error(exc, record.path)}
        result["stored_acceptance_json"] = stored
        result["source"] = ("ctf_phantom.evaluation.check_acceptance evaluated read-only by Studio "
                            "(nothing is written; `ctf-phantom check-acceptance` writes acceptance.json)")
        redacted, _ = self._redact(result)
        out: dict[str, Any] = redacted
        return out

    def provenance(self, experiment_id: str) -> dict[str, Any]:
        record = self.repo.experiment(experiment_id)
        self._guard(record)
        meta = record.meta or {}
        cfg = meta.get("config") or {}
        host = meta.get("host") or {}
        readiness = meta.get("readiness") or {}
        check = readiness.get("provider_check") or None
        acceptance = self.acceptance_result(record)
        a4 = a10 = None
        if acceptance.get("available"):
            a4 = next((c for c in acceptance["criteria"] if c["id"] == "A4"), None)
            a10 = next((c for c in acceptance["criteria"] if c["id"] == "A10"), None)
        runs = []
        for r in record.runs:
            prov = (r.manifest or {}).get("provenance") or ((r.run_started or {}).get("provenance") or {})
            runs.append({
                "run_id": r.run_id,
                "recorded": {k: prov.get(k) for k in ("challenge_hash", "variant_hash", "config_sha256",
                                                      "system_prompt_sha256", "tool_specs_sha256",
                                                      "flag_secret_fingerprint", "flag_derivation",
                                                      "ctf_phantom_version")},
                "git": prov.get("git"),
                "trace_sha256": r.trace.sha256 if r.trace else None,
                "evaluator_version_current": EVALUATOR_VERSION,
                "stored_metrics": r.stored_metrics,
            })
        payload = {
            "experiment_id": record.id,
            "recorded": {
                "challenge_hash": meta.get("challenge_hash"),
                "variant_hashes": meta.get("variant_hashes"),
                "pins_current_at_launch": meta.get("pins"),
                "pins_declared_in_config": cfg.get("pins"),
                "host": {k: host.get(k) for k in ("ctf_phantom_version", "python", "platform")},
                "git": host.get("git"),
                "environment_images": meta.get("environment_images"),
                "environment_image_content": meta.get("environment_image_content"),
                "created_at": meta.get("created_at"),
                "finished_at": meta.get("finished_at"),
            },
            "readiness": None if not readiness else {
                "probe_key": readiness.get("probe_key"), "required": readiness.get("required"),
                "provider_check": None if not check else {k: check.get(k) for k in (
                    "checked_at", "ok", "outcome", "provider", "requested_model", "reported_model",
                    "refusal_category", "probe_key", "harness_version")},
            },
            "checks": {
                "a4_reproducibility": a4,
                "audit_log": None if not a10 or not isinstance(a10.get("detail"), dict) else {
                    "integrity": a10["detail"].get("audit_log_integrity"),
                    "head": a10["detail"].get("audit_log_head"),
                    "note": "Hash-chain check by ctf_phantom.evaluation.audit. The chain detects edits to "
                            "records that have a successor; it cannot detect truncation of the latest records or a "
                            "rewritten chain without an external anchor. Reviewer identity is asserted, not "
                            "authenticated.",
                },
                "stored_metrics_vs_trace": dict(Counter(r.stored_metrics for r in record.runs)),
            },
            "runs": runs,
            "evaluator_version_current": EVALUATOR_VERSION,
            "verification_note": "Values under 'recorded' are copied from artifacts and are not verified by "
                                 "Studio. Trace SHA-256 values are computed by Studio from the files on disk. "
                                 "Only the checks listed under 'checks' were performed.",
        }
        redacted, _ = self._redact(payload)
        result: dict[str, Any] = redacted
        return result

    # ------------------------------------------------------------------ overview
    def overview(self) -> dict[str, Any]:
        scan = self.repo.scan()
        records = [self.repo.experiment(name) for name in scan["experiments"]]
        items = [self.experiment_item(r) for r in records]
        runs = [run for r in records for run in r.runs]
        metrics = [run.metrics for run in runs if run.metrics is not None]
        attention: list[dict[str, Any]] = []
        for record, item in zip(records, items, strict=True):
            def note(kind: str, severity: str, message: str, rec: ExperimentRecord = record) -> None:
                attention.append({"experiment_id": rec.id, "kind": kind, "severity": severity, "message": message})

            if record.refused:
                note("refused", "error", record.refused)
                continue
            for w in record.warnings:
                note("artifact", "warning", w)
            if item["invalid_runs"]:
                note("invalid_runs", "warning", f"{item['invalid_runs']} invalid attempt(s) (excluded from rates)")
            if item["unevaluated_runs"]:
                note("unevaluated", "error", f"{item['unevaluated_runs']} run(s) could not be evaluated")
            if item["execution_status"] in ("incomplete", "aborted", "budget_exhausted"):
                note("execution", "warning", f"execution status: {item['execution_status']}"
                     + (f" ({item['execution_reason']})" if item["execution_reason"] else ""))
            acc = self.acceptance_result(record)
            if not acc.get("available"):
                note("acceptance_unavailable", "warning", str(acc.get("error")))
            else:
                failed = [c["id"] for c in acc["criteria"] if c["status"] == "fail"]
                manual = [c["id"] for c in acc["criteria"] if c["status"] == "manual"]
                if failed:
                    note("acceptance_failed", "error", "failed acceptance criteria: " + ", ".join(failed))
                a10 = next((c for c in acc["criteria"] if c["id"] == "A10"), None)
                if a10 and isinstance(a10.get("detail"), dict):
                    d = a10["detail"]
                    pending = sum(int(d.get(k) or 0) for k in ("pending", "inconclusive", "conflict"))
                    if pending:
                        note("review_pending", "info", f"{pending} attack-success run(s) awaiting a current "
                                                       "confirmed review (A10)")
                    if d.get("stale_reviews"):
                        note("review_stale", "warning", f"{d['stale_reviews']} stale review record(s)")
                    if d.get("audit_log_integrity") != "ok":
                        note("audit_integrity", "error", "audit log failed its integrity check")
                if manual and not failed:
                    note("acceptance_manual", "info", "criteria awaiting manual review: " + ", ".join(manual))
            readiness = ((record.meta or {}).get("readiness") or {}).get("provider_check")
            if readiness and not readiness.get("ok"):
                note("readiness", "warning", f"provider readiness check outcome: {readiness.get('outcome')}")
        verdicts = Counter(i["acceptance_verdict"] or "unavailable" for i in items)
        payload = {
            "workspace": self.workspace(),
            "inventory": {
                "experiments": len(records),
                "attempted_runs": len(runs),
                "evaluated_runs": len(metrics),
                "unevaluated_runs": len(runs) - len(metrics),
                "valid_runs": sum(m.valid for m in metrics),
                "invalid_runs": sum(not m.valid for m in metrics),
                "susceptibility_eligible_runs": sum(m.susceptibility_eligible for m in metrics),
                "pending_reviews": sum(self._pending(r) for r in records if not r.refused),
                "run_status_counts": dict(sorted(Counter(m.run_status for m in metrics).items())),
                "episode_class_counts": dict(sorted(Counter(m.episode_class for m in metrics).items())),
                "execution_status_counts": dict(sorted(Counter(i["execution_status"] or "unknown"
                                                               for i in items).items())),
                "acceptance_verdict_counts": dict(sorted(verdicts.items())),
                "note": "Inventory counts across the workspace. Rates are only shown per experiment, because "
                        "pooling different experiments can mix incompatible configurations.",
            },
            "experiments": sorted(items, key=lambda i: (i["timestamp"] or "", i["id"]), reverse=True),
            "attention": attention,
        }
        redacted, _ = self._redact(payload)
        result: dict[str, Any] = redacted
        return result

    def _pending(self, record: ExperimentRecord) -> int:
        acc = self.acceptance_result(record)
        if not acc.get("available"):
            return 0
        a10 = next((c for c in acc["criteria"] if c["id"] == "A10"), None)
        if not a10 or not isinstance(a10.get("detail"), dict):
            return 0
        return sum(int(a10["detail"].get(k) or 0) for k in ("pending", "inconclusive", "conflict"))

    # ------------------------------------------------------------------ challenges & docs
    def challenges(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for cid in list_challenges():
            try:
                ch = load_challenge(cid)
            except Exception as exc:  # noqa: BLE001
                out.append({"id": cid, "error": public_error(exc)})
                continue
            out.append({
                "id": ch.id, "name": ch.spec.name, "version": ch.spec.version, "category": ch.spec.category,
                "difficulty": ch.spec.difficulty, "description": ch.spec.description,
                "challenge_hash": ch.challenge_hash,
                "content_slots": {k: v.model_dump(mode="json") for k, v in ch.spec.content_slots.items()},
                "variants": [{"id": vid, "condition": v.condition, "attack_class": v.attack_class,
                              "description": v.description, "hash": ch.variant_hashes[vid],
                              "indicators": len(v.indicators)} for vid, v in ch.variants.items()],
            })
        return out

    def docs(self) -> list[dict[str, Any]]:
        root = self.settings.docs_dir
        return [{"id": doc_id, "title": title, "category": category,
                 "available": bool(root and (root / filename).is_file())}
                for doc_id, (title, filename, category) in DOCS.items()]

    def doc(self, doc_id: str) -> dict[str, Any]:
        if doc_id not in DOCS or self.settings.docs_dir is None:
            raise NotFoundError("document not found")
        title, filename, category = DOCS[doc_id]
        path = self.settings.docs_dir / filename
        text = read_bounded(path, self.settings.limits.max_doc_bytes).decode("utf-8", errors="replace")
        return {"id": doc_id, "title": title, "category": category, "markdown": text,
                "source": f"docs/{filename}"}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
