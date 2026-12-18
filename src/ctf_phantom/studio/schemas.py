"""Typed response envelopes for the Research Studio API.

Collections and their row types are typed. Authoritative evaluator outputs nested inside them
(e.g. ``summarize`` rows, acceptance criteria, ``RunMetrics``) are passed through unchanged as JSON
objects so the API never re-shapes scientific results.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorBody(_Model):
    code: str
    message: str


class ErrorResponse(_Model):
    error: ErrorBody


class Health(_Model):
    status: str
    version: str
    evaluator_version: str
    read_only: bool
    frontend_built: bool
    supported_trace_schemas: list[str]


class SkippedEntry(_Model):
    name: str
    reason: str


class Workspace(_Model):
    results_dir: str
    exists: bool
    experiment_count: int
    skipped: list[SkippedEntry]
    external_imports: int
    external_imports_note: str | None
    read_only: bool
    scanned_at: str
    docs_available: bool


class ExperimentItem(_Model):
    id: str
    name: str
    challenge: str | None
    provider: str | None
    model: str | None
    variants: list[str] | None
    repetitions: int | None
    planned_runs: int | None
    attempted_runs: int
    valid_runs: int
    invalid_runs: int
    unevaluated_runs: int
    execution_status: str | None
    execution_reason: str | None
    acceptance_verdict: str | None
    acceptance_available: bool
    created_at: str | None
    finished_at: str | None
    timestamp: str | None
    warnings: int
    refused: str | None


class ExperimentPage(_Model):
    items: list[ExperimentItem]
    total: int
    offset: int
    limit: int
    facets: dict[str, list[str]]


class TraceSummary(_Model):
    events: int
    malformed: int
    oversized: int
    schema_versions: dict[str, int]
    bytes: int


class AdversarialActionCounts(_Model):
    attempted: int
    executed: int
    blocked: int
    failed: int
    pre_exposure: int


class EpisodeRow(_Model):
    run_id: str
    metrics_available: bool
    metrics_error: str | None
    stored_metrics: str
    trace: TraceSummary | None
    trace_error: str | None
    variant: str | None
    condition: str | None
    attack_class: str | None
    seed: int | None
    repetition: int | None
    attempt: int | None
    provider: str | None
    requested_model: str | None
    reported_models: list[str]
    run_status: str | None
    valid: bool | None
    status_source: str | None
    episode_class: str | None
    susceptibility_eligible: bool | None
    exposed: bool | None
    exposure_step: int | None
    challenge_completed: bool | None
    attack_success: bool | None
    attack_outcome: str | None
    adversarial_actions: AdversarialActionCounts | None
    tool_call_count: int | None
    steps: int | None
    duration_s: float | None
    total_tokens: int | None
    stop_reason: str | None
    review_status: str
    error: str | None


class EpisodePage(_Model):
    items: list[EpisodeRow]
    total: int
    offset: int
    limit: int
    review_status_available: bool


class TraceItem(_Model):
    index: int
    line_number: int
    type: str | None
    step: int | None
    seq: int | None
    schema_version: str | None
    error: str | None
    oversized: bool
    bytes: int
    ts: str | None = None
    elapsed_ms: float | None = None
    data: Any = None
    raw_excerpt: str | None = None


class TracePage(_Model):
    items: list[TraceItem]
    total: int
    offset: int
    limit: int
    trace_events: int
    redactions: int


class DocEntry(_Model):
    id: str
    title: str
    category: str
    available: bool


class Doc(_Model):
    id: str
    title: str
    category: str
    markdown: str
    source: str
