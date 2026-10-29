"""Analysis jobs: a bounded queue run one at a time in the background.

A job is an immutable record replaced on every change. The queue refuses work
beyond `max_pending` (queued + running) so a burst of requests cannot pile up
hours of paid model calls; the API answers that with 429. Only the latest
`max_finished` finished jobs are kept in memory (their result files stay).

A failed job tells the client the kind of failure only; the details (which may
name server paths) go to the server log.
"""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import FrozenModel
from agent_adoption.pipeline import Progress, RunResult

_log = logging.getLogger(__name__)
Runner = Callable[[str, Progress, str], Awaitable[RunResult]]


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class Job(FrozenModel):
    id: str
    url: str
    status: JobStatus = JobStatus.QUEUED
    step: str | None = None  # pipeline step running now (pipeline.STEPS)
    created_at: datetime
    finished_at: datetime | None = None
    error: str | None = None  # why the job failed (user-facing)
    result_dir: str | None = None  # snapshot directory holding analysis.json


class QueueFullError(Exception):
    """Too many analyses are waiting; try again later."""


class JobQueue:
    def __init__(
        self,
        runner: Runner,
        *,
        max_pending: int = 3,
        concurrency: int = 1,
        max_finished: int = 200,
    ) -> None:
        self._runner = runner
        self._max_pending = max_pending
        self._max_finished = max_finished
        self._slots = asyncio.Semaphore(concurrency)
        self._jobs: dict[str, Job] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def submit(self, url: str) -> Job:
        pending = sum(
            job.status in (JobStatus.QUEUED, JobStatus.RUNNING) for job in self._jobs.values()
        )
        if pending >= self._max_pending:
            raise QueueFullError(f"대기 중인 분석이 {pending}개라 더 받을 수 없습니다.")
        self._forget_old()
        job = Job(id=uuid.uuid4().hex[:12], url=url, created_at=datetime.now(UTC))
        self._jobs[job.id] = job
        task = asyncio.create_task(self._run(job.id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job

    async def drain(self) -> None:
        """Wait for every submitted job (tests, shutdown)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks))

    async def _run(self, job_id: str) -> None:
        async with self._slots:
            self._update(job_id, status=JobStatus.RUNNING)
            job = self._jobs[job_id]
            try:
                outcome = await self._runner(
                    job.url, lambda step: self._update(job_id, step=step), job_id
                )
            except InvalidUrlError as exc:  # user-facing by design (e.g. host resolves inside)
                self._finish(job_id, JobStatus.FAILED, error=str(exc))
                return
            except Exception as exc:  # any failure must end the job, never kill the server
                _log.exception("analysis %s failed (%s)", job_id, job.url)
                message = (
                    f"분석 중 오류가 발생했습니다 ({type(exc).__name__}). 서버 로그를 확인하세요."
                )
                self._finish(job_id, JobStatus.FAILED, error=message)
                return
            self._finish(job_id, JobStatus.DONE, result_dir=str(outcome.directory))

    def _forget_old(self) -> None:
        finished = [job for job in self._jobs.values() if job.finished_at is not None]
        for job in sorted(finished, key=lambda job: job.finished_at or job.created_at)[
            : max(0, len(finished) - self._max_finished)
        ]:
            del self._jobs[job.id]

    def _update(self, job_id: str, **changes: object) -> None:
        self._jobs[job_id] = self._jobs[job_id].updated(**changes)

    def _finish(self, job_id: str, status: JobStatus, **changes: object) -> None:
        self._update(job_id, status=status, finished_at=datetime.now(UTC), **changes)


def result_path(job: Job) -> Path | None:
    return Path(job.result_dir) if job.result_dir else None
