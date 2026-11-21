import asyncio
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from agent_adoption.api.app import create_app
from agent_adoption.models import (
    AdoptionReport,
    AdoptionTrial,
    AnalysisResult,
    MeasurementSet,
)
from agent_adoption.pipeline import Progress, RunResult
from agent_adoption.store import ANALYSIS_FILE, save_model

from ..pages import URL, PageBuilder

PUBLIC = {"shop.example.com": ["93.184.215.14"], "inside.example.com": ["10.1.2.3"]}


async def resolve(host: str) -> list[str]:
    if host not in PUBLIC:
        raise OSError("no such host")
    return PUBLIC[host]


def adoption() -> MeasurementSet:
    run = AdoptionTrial(
        trial=0,
        target_position=1,
        opened=(URL,),
        recommended_url=URL,
        adopted=True,
        visited=True,
        reason="싸다",
        calls=2,
    )
    report = AdoptionReport(
        model="m",
        query="두유 추천",
        trials=1,
        selected=1,
        visited=1,
        adoption_rate=1.0,
        visit_rate=1.0,
        runs=(run,),
    )
    return MeasurementSet(adoption=(report,))


class Runner:
    """Writes an analysis.json like the pipeline; can be held or made to fail."""

    def __init__(self, pages: PageBuilder, *, fail: bool = False) -> None:
        self.pages, self.fail = pages, fail
        self.release = asyncio.Event()
        self.release.set()
        self.urls: list[str] = []

    async def __call__(self, url: str, progress: Progress, run_id: str) -> RunResult:
        self.urls.append(url)
        progress("collect")
        await self.release.wait()
        if self.fail:
            raise RuntimeError("브라우저가 죽었습니다")
        directory, snapshot = self.pages.build("<p>두유</p>", "두유")
        result = AnalysisResult(
            run_id=run_id,
            url=url,
            created_at=datetime.now(UTC),
            snapshot=snapshot,
            baseline=adoption(),
        )
        save_model(directory, ANALYSIS_FILE, result)
        return RunResult(directory=directory, result=result)


def client_for(runner: Runner, **options: object) -> tuple[httpx.AsyncClient, object]:
    app = create_app(runner, resolver=resolve, **options)  # type: ignore[arg-type]
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://api")
    return client, app.state.queue


async def test_start_poll_and_read_an_analysis(pages: PageBuilder) -> None:
    runner = Runner(pages)
    client, queue = client_for(runner)
    async with client:
        assert (await client.get("/api/health")).json()["data"] == {"status": "ok"}
        started = await client.post("/api/analyses", json={"url": " HTTPS://Shop.Example.com/p/1 "})
        assert started.status_code == 202
        job = started.json()["data"]
        assert job["status"] == "queued" and "result_dir" not in job
        await queue.drain()  # type: ignore[attr-defined]

        status = (await client.get(f"/api/analyses/{job['id']}")).json()
        assert status["success"] and status["data"]["status"] == "done"
        assert status["data"]["step"] == "collect" and status["data"]["finished_at"]
        result = (await client.get(f"/api/analyses/{job['id']}/result")).json()["data"]
        assert result["url"] == "https://shop.example.com/p/1" and result["run_id"] == job["id"]
        trace = (await client.get(f"/api/analyses/{job['id']}/trace")).json()["data"]
        assert trace["baseline"][0]["runs"][0]["reason"] == "싸다"
        assert "improved" not in trace
    assert runner.urls == ["https://shop.example.com/p/1"]


@pytest.mark.parametrize(
    ("body", "status", "message"),
    [
        ({"url": "ftp://shop.example.com/p"}, 400, "http 또는 https"),
        ({"url": "http://127.0.0.1/admin"}, 400, "내부망"),
        ({"url": "https://inside.example.com/p"}, 400, "10.1.2.3"),
        ({"url": "https://nowhere.example.com/p"}, 400, "찾지 못했습니다"),
        ({"link": "x"}, 422, "요청 형식"),
    ],
)
async def test_unsafe_or_malformed_input_is_refused(
    pages: PageBuilder, body: dict[str, str], status: int, message: str
) -> None:
    runner = Runner(pages)
    client, _ = client_for(runner)
    async with client:
        response = await client.post("/api/analyses", json=body)
    payload = response.json()
    assert response.status_code == status and not payload["success"] and payload["data"] is None
    assert message in payload["error"]
    assert runner.urls == []


async def test_running_jobs_answer_409_and_a_full_queue_429(pages: PageBuilder) -> None:
    runner = Runner(pages)
    runner.release.clear()
    client, queue = client_for(runner, max_pending=1)
    async with client:
        job = (await client.post("/api/analyses", json={"url": URL})).json()["data"]
        await asyncio.sleep(0)
        busy = await client.get(f"/api/analyses/{job['id']}/result")
        assert busy.status_code == 409 and "running" in busy.json()["error"]
        full = await client.post("/api/analyses", json={"url": URL})
        assert full.status_code == 429
        runner.release.set()
        await queue.drain()  # type: ignore[attr-defined]
        assert (await client.post("/api/analyses", json={"url": URL})).status_code == 202
        await queue.drain()  # type: ignore[attr-defined]


async def test_failures_and_unknown_jobs(pages: PageBuilder, tmp_path: Path) -> None:
    client, queue = client_for(Runner(pages, fail=True))
    async with client:
        job = (await client.post("/api/analyses", json={"url": URL})).json()["data"]
        await queue.drain()  # type: ignore[attr-defined]
        status = (await client.get(f"/api/analyses/{job['id']}")).json()["data"]
        assert status["status"] == "failed" and "RuntimeError" in status["error"]
        assert "브라우저가 죽었습니다" not in status["error"]  # details stay in the server log
        assert (await client.get(f"/api/analyses/{job['id']}/trace")).status_code == 409
        for path in ("/api/analyses/nope", "/api/analyses/nope/result"):
            assert (await client.get(path)).status_code == 404


async def test_a_missing_result_file_is_a_server_error(pages: PageBuilder) -> None:
    runner = Runner(pages)
    client, queue = client_for(runner)
    async with client:
        job = (await client.post("/api/analyses", json={"url": URL})).json()["data"]
        await queue.drain()  # type: ignore[attr-defined]
        stored = queue.get(job["id"])  # type: ignore[attr-defined]
        (Path(stored.result_dir) / ANALYSIS_FILE).unlink()
        response = await client.get(f"/api/analyses/{job['id']}/result")
    assert response.status_code == 500


async def test_user_facing_failures_pass_through_and_old_jobs_are_forgotten() -> None:
    from agent_adoption.api.jobs import JobQueue, JobStatus
    from agent_adoption.errors import InvalidUrlError

    async def refuse(url: str, progress: Progress, run_id: str) -> RunResult:
        raise InvalidUrlError("내부망 주소로 연결되는 호스트입니다")

    queue = JobQueue(refuse, max_finished=1)
    first = queue.submit(URL)
    await queue.drain()
    stored = queue.get(first.id)
    assert stored is not None and stored.status is JobStatus.FAILED
    assert stored.error == "내부망 주소로 연결되는 호스트입니다"
    second = queue.submit(URL)
    await queue.drain()
    queue.submit(URL)
    await queue.drain()
    assert queue.get(first.id) is None and queue.get(second.id) is not None


async def test_an_access_token_guards_everything_but_health(pages: PageBuilder) -> None:
    runner = Runner(pages)
    client, queue = client_for(runner, access_token="open-sesame")
    async with client:
        assert (await client.get("/api/health")).status_code == 200
        missing = await client.post("/api/analyses", json={"url": URL})
        assert missing.status_code == 401 and "접근 코드가 필요" in missing.json()["error"]
        assert missing.json() == {"success": False, "data": None, "error": missing.json()["error"]}
        for header in ("Bearer wrong-code", "open-sesame", "Basic open-sesame"):
            wrong = await client.get("/api/analyses/nope", headers={"Authorization": header})
            assert wrong.status_code == 401 and "맞지 않습니다" in wrong.json()["error"]
        assert runner.urls == []

        allowed = {"Authorization": "Bearer open-sesame"}
        started = await client.post("/api/analyses", json={"url": URL}, headers=allowed)
        assert started.status_code == 202
        await queue.drain()  # type: ignore[attr-defined]
        job_id = started.json()["data"]["id"]
        assert (await client.get(f"/api/analyses/{job_id}/result")).status_code == 401
        assert (
            await client.get(f"/api/analyses/{job_id}/result", headers=allowed)
        ).status_code == 200


async def test_a_browser_preflight_passes_without_the_token(pages: PageBuilder) -> None:
    client, _ = client_for(Runner(pages), access_token="code")
    async with client:
        preflight = await client.options(
            "/api/analyses",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert preflight.status_code == 200
        assert "authorization" in preflight.headers["access-control-allow-headers"].lower()
        refused = await client.get("/api/analyses/x", headers={"Origin": "http://localhost:5173"})
        assert refused.status_code == 401
        assert refused.headers["access-control-allow-origin"] == "http://localhost:5173"


async def test_the_built_web_ui_is_served_next_to_the_api(
    pages: PageBuilder, tmp_path: Path
) -> None:
    ui = tmp_path / "dist"
    (ui / "assets").mkdir(parents=True)
    (ui / "index.html").write_text("<!doctype html><title>화면</title>", encoding="utf-8")
    (ui / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    client, _ = client_for(Runner(pages), access_token="code", ui_dir=ui)
    async with client:
        home = await client.get("/")
        assert home.status_code == 200 and "화면" in home.text
        assert home.headers["content-type"].startswith("text/html")
        assert (await client.get("/?job=abc")).status_code == 200  # the UI routes by query string
        assert (await client.get("/assets/app.js")).text == "console.log(1)"
        assert (await client.get("/nothing.js")).status_code == 404
        # The API keeps its own answers, and only the API asks for the access code.
        assert (await client.get("/api/health")).json()["data"] == {"status": "ok"}
        assert (await client.get("/api/analyses/x")).status_code == 401


async def test_without_a_built_ui_only_the_api_answers(pages: PageBuilder, tmp_path: Path) -> None:
    client, _ = client_for(Runner(pages), ui_dir=tmp_path / "missing")
    async with client:
        assert (await client.get("/")).status_code == 404
        assert (await client.get("/api/health")).status_code == 200
