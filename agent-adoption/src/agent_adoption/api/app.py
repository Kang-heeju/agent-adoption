"""HTTP API (week 5) for the web UI: start an analysis, poll it, read the result.

POST /api/analyses               {"url": "..."} -> 202, the queued job
GET  /api/analyses/{id}          job status and the pipeline step running now
GET  /api/analyses/{id}/result   AnalysisResult (409 until the job is done)
GET  /api/analyses/{id}/trace    every adoption run: results opened, link recommended
GET  /api/health

Every response is an envelope {success, data, error}. URLs come from the web, so
each is checked twice before it is queued: its text (`validate_url`) and what its
host resolves to (`ensure_public_url`); the pipeline then checks every redirect,
site file and browser request the same way.

With `access_token` set (week 7, for a server other people can reach) every
/api call except /api/health must carry `Authorization: Bearer <token>`:
without it anyone who finds the address could start paid analyses.

With `ui_dir` (the built web UI, `frontend/dist`) the same server also answers
"/" with the page, so one process and one address are enough to deploy.
"""

import hmac
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent_adoption.api.jobs import Job, JobQueue, JobStatus, QueueFullError, Runner, result_path
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import AnalysisResult, MeasurementSet
from agent_adoption.net_guard import Resolver, ensure_public_url, system_resolver
from agent_adoption.store import ANALYSIS_FILE
from agent_adoption.urls import MAX_URL_LENGTH, validate_url

DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")  # Vite dev server (week 6)


class AnalysisRequest(BaseModel):
    url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)


def create_app(
    runner: Runner,
    *,
    resolver: Resolver = system_resolver,
    max_pending: int = 3,
    allowed_origins: tuple[str, ...] = DEV_ORIGINS,
    access_token: str | None = None,
    ui_dir: Path | None = None,
) -> FastAPI:
    app = FastAPI(title="agent-adoption", version="0.5.0")

    @app.middleware("http")
    async def require_access_token(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        refusal = access_refusal(request, access_token)
        return failure(401, refusal) if refusal else await call_next(request)

    # Added last, so it wraps the token check: preflights pass, refusals carry CORS headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
    queue = JobQueue(runner, max_pending=max_pending)
    app.state.queue = queue

    @app.exception_handler(RequestValidationError)
    async def invalid_body(request: Request, exc: RequestValidationError) -> JSONResponse:
        return failure(422, '요청 형식이 올바르지 않습니다: {"url": "https://..."}')

    @app.get("/api/health")
    async def health() -> JSONResponse:
        return success({"status": "ok"})

    @app.post("/api/analyses")
    async def start(body: AnalysisRequest) -> JSONResponse:
        try:
            url = validate_url(body.url)
            await ensure_public_url(url, resolver)
        except InvalidUrlError as exc:
            return failure(400, str(exc))
        try:
            job = queue.submit(url)
        except QueueFullError as exc:
            return failure(429, f"{exc} 잠시 후 다시 시도하세요.")
        return success(_job(job), status=202)

    @app.get("/api/analyses/{job_id}")
    async def status(job_id: str) -> JSONResponse:
        job = queue.get(job_id)
        return success(_job(job)) if job else failure(404, "없는 분석입니다.")

    @app.get("/api/analyses/{job_id}/result")
    async def result(job_id: str) -> JSONResponse:
        loaded = _load_result(queue.get(job_id))
        if isinstance(loaded, JSONResponse):
            return loaded
        return success(loaded.model_dump(mode="json"))

    @app.get("/api/analyses/{job_id}/trace")
    async def trace(job_id: str) -> JSONResponse:
        loaded = _load_result(queue.get(job_id))
        if isinstance(loaded, JSONResponse):
            return loaded
        return success(adoption_trace(loaded))

    if ui_dir is not None and (ui_dir / "index.html").is_file():
        # Mounted last: the routes above win, everything else is a file of the UI.
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
    return app


def access_refusal(request: Request, access_token: str | None) -> str | None:
    """Why this request may not pass, or None when it may."""
    open_path = not request.url.path.startswith("/api/") or request.url.path == "/api/health"
    if access_token is None or open_path or request.method == "OPTIONS":
        return None
    header = request.headers.get("authorization")
    if header is None:
        return "접근 코드가 필요합니다."
    scheme, _, given = header.partition(" ")
    matches = hmac.compare_digest(given.strip().encode(), access_token.encode())
    if scheme.lower() != "bearer" or not matches:
        return "접근 코드가 맞지 않습니다."
    return None


def adoption_trace(result: AnalysisResult) -> dict[str, list[dict[str, Any]]]:
    """Per condition, the agent's call path in every adoption run."""
    conditions: dict[str, MeasurementSet | None] = {
        "baseline": result.baseline,
        "improved": result.comparison.after if result.comparison else None,
    }
    return {
        name: [
            {"query": report.query, "runs": [run.model_dump(mode="json") for run in report.runs]}
            for report in measured.adoption
        ]
        for name, measured in conditions.items()
        if measured is not None
    }


def _load_result(job: Job | None) -> AnalysisResult | JSONResponse:
    if job is None:
        return failure(404, "없는 분석입니다.")
    if job.status is not JobStatus.DONE:
        return failure(409, f"분석이 아직 끝나지 않았습니다 ({job.status}).")
    directory = result_path(job)
    if directory is None or not (directory / ANALYSIS_FILE).is_file():
        return failure(500, "분석 결과 파일을 찾지 못했습니다.")
    text = (directory / ANALYSIS_FILE).read_text(encoding="utf-8")
    return AnalysisResult.model_validate_json(text)


def _job(job: Job) -> dict[str, Any]:
    # The server-side path of the result stays on the server.
    return job.model_dump(mode="json", exclude={"result_dir"})


def success(data: object, *, status: int = 200) -> JSONResponse:
    return JSONResponse({"success": True, "data": data, "error": None}, status_code=status)


def failure(status: int, message: str) -> JSONResponse:
    return JSONResponse({"success": False, "data": None, "error": message}, status_code=status)
