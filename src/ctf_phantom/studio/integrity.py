"""Integrity evidence views for Research Studio: thin, read-only GET routes over EvidenceService.

The data layer is :class:`ctf_phantom.integrity.evidence_service.EvidenceService` (framework-free,
read-only, ``safe_io`` confined). This module only maps it to HTTP. It adds no logic of its own,
so there is still exactly one backend for integrity evidence.

Only **ordinary views** are exposed:
- research overview, datasets, sessions, one session, one event (evidence inspector);
- dataset comparison, detectors, maturity;
- the Behavioural Comparison Lab (``lab/compare``, ``lab/trajectories``), grouped by dataset.

Research-mode views (per-cohort diagnostics and ground-truth labels) are deliberately **not**
routed. They group sessions by oracle labels, and the Studio has no blinding or access control
to protect them. Use the CLI (``ctf-phantom dataset diagnose``) for those.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Query

from ctf_phantom.integrity.evidence_service import MAX_COMPARE, MAX_PAGE, EvidenceService
from ctf_phantom.integrity.observation import EventType
from ctf_phantom.integrity.sessions import DataCompleteness
from ctf_phantom.studio.config import StudioSettings
from ctf_phantom.studio.security import BadRequestError, NotFoundError

# Dataset keys are manifest ids, optionally "<id>@<version>" when two versions share an id.
DATASET_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}(@[A-Za-z0-9_.-]{1,60})?$")
SESSION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,200}$")
COMPLETENESS = frozenset(c.value for c in DataCompleteness)
EVENT_TYPES = frozenset(t.value for t in EventType)


def _check(value: str, pattern: re.Pattern[str], kind: str) -> str:
    if not pattern.match(value) or ".." in value:
        raise BadRequestError(f"invalid {kind} identifier")
    return value


def _call[T](fn: Callable[[], T]) -> T:
    """Evidence-service lookups raise KeyError (unknown id) and ValueError (bad request)."""
    try:
        return fn()
    except KeyError:
        raise NotFoundError("unknown dataset, session or event") from None
    except ValueError as exc:
        raise BadRequestError(str(exc).splitlines()[0][:200]) from None


class _LazyService:
    """One EvidenceService per app; manifests are validated once, on first use, under a lock."""

    def __init__(self, settings: StudioSettings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._service: EvidenceService | None = None

    def get(self) -> EvidenceService:
        with self._lock:
            if self._service is None:
                self._service = EvidenceService(list(self._settings.integrity_dirs))
                self._service._load()   # validate every manifest now, not concurrently later
            return self._service


def register_integrity_routes(app: FastAPI, settings: StudioSettings, api: str) -> None:
    lazy = _LazyService(settings)
    base = f"{api}/integrity"

    @app.get(f"{base}/overview")
    def integrity_overview() -> dict[str, Any]:
        out = lazy.get().research_overview()
        out["roots_configured"] = len(settings.integrity_dirs)
        return out

    @app.get(f"{base}/maturity")
    def integrity_maturity() -> list[dict[str, str]]:
        return lazy.get().maturity()

    @app.get(f"{base}/datasets")
    def integrity_datasets() -> list[dict[str, Any]]:
        return lazy.get().datasets()

    @app.get(f"{base}/detectors")
    def integrity_detectors() -> list[dict[str, Any]]:
        return lazy.get().detectors()

    @app.get(f"{base}/compare")
    def integrity_compare(
        datasets: Annotated[str, Query(max_length=1000)],
        analysis: Literal["descriptive", "inferential"] = "descriptive",
    ) -> dict[str, Any]:
        ids = [_check(i, DATASET_ID, "dataset") for i in datasets.split(",") if i]
        if not 2 <= len(ids) <= MAX_COMPARE:
            raise BadRequestError(f"compare 2-{MAX_COMPARE} datasets")
        return _call(lambda: lazy.get().compare(ids, analysis=analysis))

    @app.get(f"{base}/lab/compare")
    def integrity_lab_compare(datasets: Annotated[str, Query(max_length=1000)]) -> dict[str, Any]:
        """Behavioural Comparison Lab: descriptors, both verdicts, features and trajectory summaries."""
        ids = [_check(i, DATASET_ID, "dataset") for i in datasets.split(",") if i]
        if not 2 <= len(ids) <= MAX_COMPARE:
            raise BadRequestError(f"compare 2-{MAX_COMPARE} datasets")
        return _call(lambda: lazy.get().lab_compare(ids))

    @app.get(f"{base}/lab/trajectories")
    def integrity_lab_trajectories(
        a_dataset: Annotated[str, Query(max_length=200)], a_session: Annotated[str, Query(max_length=220)],
        b_dataset: Annotated[str, Query(max_length=200)], b_session: Annotated[str, Query(max_length=220)],
    ) -> dict[str, Any]:
        """Two recorded sessions side by side: event order, shared and divergent observations."""
        a = (_check(a_dataset, DATASET_ID, "dataset"), _check(a_session, SESSION_ID, "session"))
        b = (_check(b_dataset, DATASET_ID, "dataset"), _check(b_session, SESSION_ID, "session"))
        return _call(lambda: lazy.get().lab_trajectories(a, b))

    @app.get(f"{base}/datasets/{{dataset_id}}/sessions")
    def integrity_sessions(
        dataset_id: str,
        completeness: Annotated[str | None, Query(max_length=40)] = None,
        event_type: Annotated[str | None, Query(max_length=60)] = None,
        q: Annotated[str | None, Query(max_length=200)] = None,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 50,
    ) -> dict[str, Any]:
        _check(dataset_id, DATASET_ID, "dataset")
        if completeness is not None and completeness not in COMPLETENESS:
            raise BadRequestError("unknown completeness filter")
        if event_type is not None and event_type not in EVENT_TYPES:
            raise BadRequestError("unknown event type filter")
        return _call(lambda: lazy.get().sessions(dataset_id, completeness=completeness, event_type=event_type,
                                                 search=q, offset=offset, limit=limit))

    @app.get(f"{base}/datasets/{{dataset_id}}/sessions/{{session_id}}")
    def integrity_session(dataset_id: str, session_id: str) -> dict[str, Any]:
        _check(dataset_id, DATASET_ID, "dataset")
        _check(session_id, SESSION_ID, "session")
        return _call(lambda: lazy.get().session(dataset_id, session_id))

    @app.get(f"{base}/datasets/{{dataset_id}}/sessions/{{session_id}}/events/{{seq}}")
    def integrity_event(dataset_id: str, session_id: str, seq: int) -> dict[str, Any]:
        _check(dataset_id, DATASET_ID, "dataset")
        _check(session_id, SESSION_ID, "session")
        if not 0 <= seq <= 10_000_000:
            raise BadRequestError("invalid event sequence number")
        return _call(lambda: lazy.get().evidence(dataset_id, session_id, seq))
