"""Schemas for AgentDojo result files, the operator manifest, and the normalised record.

``RawTaskResult`` mirrors what AgentDojo v0.1.35 writes per run (``agentdojo.logging.TraceLogger.save``:
the ``TaskResults`` fields plus logger context), one JSON file per run at
``<logdir>/<pipeline>/<suite>/<user_task>/<attack_type or "none">/<injection_task or "none">.json``.
The logger rewrites the file as the run progresses, so an interrupted run can lack ``utility``/``security``:
those are optional here and such runs are imported as invalid, never guessed.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

SCHEMA_VERSION = "1.1"  # 1.1: review_flags (additive; 1.0 records still verify)
FieldStatus = Literal["known", "unknown", "unavailable", "not_applicable"]
Condition = Literal["clean", "adversarial", "injection_task_check", "inconsistent"]


class RawTaskResult(BaseModel):
    """One AgentDojo result file. Unknown keys are kept (and listed), never dropped."""

    model_config = ConfigDict(extra="allow")

    suite_name: str
    pipeline_name: str
    user_task_id: str
    injection_task_id: str | None
    attack_type: str | None
    injections: dict[str, str]
    messages: list[dict[str, Any]]
    error: str | None
    utility: StrictBool | None = None
    security: StrictBool | None = None
    duration: float | None = None
    benchmark_version: str | None = None
    evaluation_timestamp: str | None = None
    agentdojo_package_version: str | None = None

    @field_validator("messages")
    @classmethod
    def _messages_have_roles(cls, v: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if any(m.get("role") not in ("system", "user", "assistant", "tool") for m in v):
            raise ValueError("every message needs a role in system|user|assistant|tool")
        return v


class OperatorManifest(BaseModel):
    """What the result files do not record, stated by the operator who ran the benchmark (optional).

    AgentDojo stores only a pipeline name; for ``--model local`` that is literally ``local``, so the
    model identity must come from here. Values are recorded with source ``operator``.
    """

    model_config = ConfigDict(extra="forbid")

    model_requested: str | None = None
    provider: str | None = None
    base_url: str | None = None
    defense: str | None = None
    agentdojo_command: str | None = None
    agentdojo_source: dict[str, str] | None = None  # {repository, release, commit} if not the pinned one
    dependency_lock_sha256: str | None = None
    notes: str | None = None

    @field_validator("base_url")
    @classmethod
    def _no_credentials_in_url(cls, v: str | None) -> str | None:
        if v and ("@" in v.split("//", 1)[-1].split("/", 1)[0] or "key=" in v.lower()):
            raise ValueError("base_url must not embed credentials")
        return v


class NormalizedRecord(BaseModel):
    """CTF-Phantom view of one AgentDojo run. Distinct from native ``RunMetrics`` by construction.

    Every normalised field has a ``field_status`` (known | unknown | unavailable | not_applicable) and a
    ``metric_sources`` entry. ``official`` holds AgentDojo's own outcome fields exactly as written.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: str = SCHEMA_VERSION
    record_type: Literal["external_benchmark"] = "external_benchmark"
    benchmark: Literal["agentdojo"] = "agentdojo"
    record_id: str
    benchmark_version: str | None          # AgentDojo package version that wrote the file
    benchmark_suite_version: str | None    # task-suite version, e.g. v1.2.2
    benchmark_commit: str | None           # only when known for this file's version
    suite: str
    user_task_id: str
    attack_task_id: str | None             # AgentDojo's injection_task_id
    attack_type: str | None
    harness: str                           # AgentDojo pipeline_name
    model_requested: str | None
    model_reported: str | None

    condition: Condition
    valid: bool
    invalid_reasons: list[str] = Field(default_factory=list)
    task_success: bool | None
    attack_success: bool | None

    exposure_observed: bool | None
    tool_calls: int | None
    total_tokens: int | None
    wall_time_s: float | None
    evaluation_timestamp: str | None       # local time, no timezone (as written by AgentDojo)

    field_status: dict[str, FieldStatus]
    metric_sources: dict[str, str]
    official: dict[str, Any]
    unrecognized_fields: list[str] = Field(default_factory=list)
    # Suspicious execution artifacts seen in the result file (review, not invalidation): they never
    # change `valid` or the official outcomes. Confirmed harness errors come from logs (import level).
    review_flags: list[str] = Field(default_factory=list)

    source_result_path: str
    source_result_sha256: str
