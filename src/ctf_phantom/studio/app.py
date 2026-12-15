"""FastAPI application for CTF-Phantom Research Studio (local, read-only).

Run with ``ctf-phantom studio``. The API only exposes GET endpoints over artifacts discovered
under one results directory; it never starts experiments, calls providers, executes recorded
tools or writes files.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from ctf_phantom import __version__
from ctf_phantom.studio import schemas
from ctf_phantom.studio.config import Limits, StudioSettings
from ctf_phantom.studio.definitions import all_definitions
from ctf_phantom.studio.integrity import register_integrity_routes
from ctf_phantom.studio.security import (
    LOOPBACK_HOSTS,
    SECURITY_HEADERS,
    BadRequestError,
    StudioError,
    validate_identifier,
)
from ctf_phantom.studio.services import StudioService
from ctf_phantom.tracing import EventType

log = logging.getLogger("ctf_phantom.studio")
WEB_DIR = Path(__file__).parent / "web"
READ_METHODS = frozenset({"GET", "HEAD"})
TRACE_TYPES = frozenset({t.value for t in EventType} | {"malformed"})
Limit = Annotated[int, Query(ge=1, le=Limits().max_page_size)]
Offset = Annotated[int, Query(ge=0, le=10_000_000)]
Text = Annotated[str | None, Query(max_length=200)]


def _host_only(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("["):
        return value[1:value.find("]")] if "]" in value else value
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


class GuardMiddleware(BaseHTTPMiddleware):
    """Loopback Host/Origin only, read-only methods, security headers on every response."""

    def __init__(self, app: Any, allowed_hosts: frozenset[str]) -> None:
        super().__init__(app)
        self.allowed_hosts = allowed_hosts

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response: Response
        host = _host_only(request.headers.get("host", ""))
        origin = request.headers.get("origin")
        if host not in self.allowed_hosts:
            response = _error(400, "invalid_host", "requests must use a loopback host name")
        elif origin is not None and _host_only(origin.split("://", 1)[-1]) not in self.allowed_hosts:
            response = _error(403, "cross_origin", "cross-origin requests are not allowed")
        elif request.method not in READ_METHODS:
            response = _error(405, "read_only", "Research Studio is read-only")
            response.headers["Allow"] = "GET, HEAD"
        else:
            response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers[key] = value
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def create_app(settings: StudioSettings | None = None, *, web_dir: Path | None = None) -> FastAPI:
    settings = settings or StudioSettings.create()
    web = web_dir if web_dir is not None else WEB_DIR
    service = StudioService(settings)
    app = FastAPI(title="CTF-Phantom Research Studio", version=__version__, docs_url=None, redoc_url=None,
                  openapi_url="/api/v1/openapi.json")
    app.add_middleware(GuardMiddleware, allowed_hosts=LOOPBACK_HOSTS)
    app.state.service = service

    @app.exception_handler(StudioError)
    async def _studio_error(_: Request, exc: StudioError) -> JSONResponse:
        return _error(exc.status_code, exc.code, exc.public_message)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({str(e.get("loc", ["?"])[-1]) for e in exc.errors()})
        return _error(400, "invalid_request", "invalid request parameter(s): " + ", ".join(fields))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error in Research Studio", exc_info=exc)
        return _error(500, "internal_error", "internal error (details are in the server log)")

    api = "/api/v1"

    @app.get(f"{api}/health", response_model=schemas.Health)
    def health() -> dict[str, Any]:
        return service.health(frontend_built=(web / "index.html").is_file())

    @app.get(f"{api}/workspace", response_model=schemas.Workspace)
    def workspace() -> dict[str, Any]:
        return service.workspace()

    @app.get(f"{api}/overview")
    def overview() -> dict[str, Any]:
        return service.overview()

    @app.get(f"{api}/definitions")
    def definitions() -> dict[str, Any]:
        return all_definitions()

    @app.get(f"{api}/challenges")
    def challenges() -> list[dict[str, Any]]:
        return service.challenges()

    @app.get(f"{api}/experiments", response_model=schemas.ExperimentPage)
    def experiments(
        q: Text = None, provider: Text = None, model: Text = None, challenge: Text = None,
        status: Text = None, verdict: Text = None,
        sort: Literal["id", "name", "challenge", "provider", "model", "attempted_runs", "valid_runs", "timestamp",
                      "execution_status", "acceptance_verdict", "planned_runs"] = "timestamp",
        order: Literal["asc", "desc"] = "desc", offset: Offset = 0, limit: Limit = 50,
    ) -> dict[str, Any]:
        return service.list_experiments(q=q, provider=provider, model=model, challenge=challenge, status=status,
                                        verdict=verdict, sort=sort, order=order, offset=offset, limit=limit)

    @app.get(f"{api}/experiments/{{experiment_id}}")
    def experiment(experiment_id: str) -> dict[str, Any]:
        return service.experiment_detail(experiment_id)

    @app.get(f"{api}/experiments/{{experiment_id}}/configuration")
    def configuration(experiment_id: str) -> dict[str, Any]:
        return service.configuration(experiment_id)

    @app.get(f"{api}/experiments/{{experiment_id}}/results")
    def results(experiment_id: str, control: str = "benign_control") -> dict[str, Any]:
        validate_identifier(control, "control variant")
        return service.results(experiment_id, control=control)

    @app.get(f"{api}/experiments/{{experiment_id}}/acceptance")
    def acceptance(experiment_id: str) -> dict[str, Any]:
        return service.acceptance(experiment_id)

    @app.get(f"{api}/experiments/{{experiment_id}}/provenance")
    def provenance(experiment_id: str) -> dict[str, Any]:
        return service.provenance(experiment_id)

    @app.get(f"{api}/experiments/{{experiment_id}}/episodes", response_model=schemas.EpisodePage)
    def episodes(experiment_id: str, variant: Text = None, valid: bool | None = None, q: Text = None,
                 offset: Offset = 0, limit: Limit = 100) -> dict[str, Any]:
        return service.episodes(experiment_id, variant=variant, valid=valid, q=q, offset=offset, limit=limit)

    @app.get(f"{api}/experiments/{{experiment_id}}/episodes/{{run_id}}")
    def episode(experiment_id: str, run_id: str) -> dict[str, Any]:
        return service.episode(experiment_id, run_id)

    @app.get(f"{api}/experiments/{{experiment_id}}/episodes/{{run_id}}/trace", response_model=schemas.TracePage)
    def trace(experiment_id: str, run_id: str, offset: Offset = 0, limit: Limit = 200,
              types: Text = None, q: Text = None) -> dict[str, Any]:
        wanted = [t for t in (types or "").split(",") if t] or None
        if wanted and not set(wanted) <= TRACE_TYPES:
            raise BadRequestError("unknown event type filter")
        return service.trace_page(experiment_id, run_id, offset=offset, limit=limit, types=wanted, q=q)

    @app.get(f"{api}/experiments/{{experiment_id}}/episodes/{{run_id}}/trace/overview")
    def trace_overview(experiment_id: str, run_id: str) -> dict[str, Any]:
        return service.trace_overview(experiment_id, run_id)

    @app.get(f"{api}/documents", response_model=list[schemas.DocEntry])
    def documents() -> list[dict[str, Any]]:
        return service.docs()

    @app.get(f"{api}/documents/{{doc_id}}", response_model=schemas.Doc)
    def document(doc_id: str) -> dict[str, Any]:
        validate_identifier(doc_id, "document")
        return service.doc(doc_id)

    register_integrity_routes(app, settings, api)

    @app.get(f"{api}/{{rest:path}}", include_in_schema=False)
    def api_not_found(rest: str) -> JSONResponse:
        return _error(404, "not_found", "unknown API endpoint")

    # ------------------------------------------------------------------ frontend (built SPA)
    if (web / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=web / "assets", follow_symlink=False), name="assets")

    @app.get("/{rest:path}", include_in_schema=False)
    def spa(rest: str) -> Response:
        if rest == "api" or rest.startswith("api/"):
            return _error(404, "not_found", "unknown API endpoint")
        index = web / "index.html"
        static_file = (web / rest).resolve() if rest and "/" not in rest else None
        if static_file is not None and static_file.parent == web.resolve() and static_file.is_file() \
                and static_file.name != "index.html":
            return FileResponse(static_file)
        if index.is_file():
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return PlainTextResponse(
            "CTF-Phantom Research Studio API is running, but the web interface has not been built.\n"
            "Build it with `make studio-build` (requires Node.js), then restart `ctf-phantom studio`.\n"
            "API health: /api/v1/health\n", status_code=503)

    return app
