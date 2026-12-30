"""Runs videos in the background and lets any number of clients follow along.

In production this becomes a queue with workers (docs/ARCHITECTURE.md). The contract the
UI depends on, a replayable list of numbered events, stays the same.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections.abc import AsyncIterator

from .errors import VideoError
from .pipeline import Pipeline, Request
from .youtube import parse_video_id

log = logging.getLogger("zubda.jobs")

KEEP_SECONDS = 900
HEARTBEAT = 15.0
FINAL = {"result", "failed"}


class Job:
    def __init__(self, req: Request, key: tuple):
        self.id = secrets.token_urlsafe(9)
        self.req = req
        self.key = key
        self.events: list[dict] = []
        self.finished_at: float | None = None
        self.task: asyncio.Task | None = None
        self._news = asyncio.Condition()
        self._loop = asyncio.get_running_loop()

    @property
    def done(self) -> bool:
        return self.finished_at is not None

    @property
    def working(self) -> bool:
        """Not over, nor told to stop: a model that is loading takes a while to obey."""
        return not self.done and not (self.task and self.task.cancelling())

    def emit(self, name: str, data: dict) -> None:
        """Safe from any thread: speech recognition reports from a worker."""
        self._loop.call_soon_threadsafe(self._append, name, data)

    def _append(self, name: str, data: dict) -> None:
        if self.done:
            return
        self.events.append({"id": len(self.events) + 1, "event": name, "data": data})
        if name in FINAL:
            self.finished_at = time.time()
        self._loop.create_task(self._wake())

    async def _wake(self) -> None:
        async with self._news:
            self._news.notify_all()

    async def follow(self, after: int = 0) -> AsyncIterator[dict | None]:
        """Every event past ``after``, then new ones as they come. ``None`` is a heartbeat."""
        while True:
            while after < len(self.events):
                yield self.events[after]
                after += 1
            if self.done:
                return
            async with self._news:
                if after < len(self.events) or self.done:
                    continue
                try:
                    await asyncio.wait_for(self._news.wait(), HEARTBEAT)
                except TimeoutError:
                    yield None


class Jobs:
    def __init__(self, pipeline: Pipeline, limit: int):
        self._pipeline = pipeline
        self._gate = asyncio.Semaphore(limit)
        self._jobs: dict[str, Job] = {}

    def start(self, req: Request) -> Job:
        """Start a run, or join the one already working on exactly the same request."""
        self._forget_old()
        key = (parse_video_id(req.url), req.lang, req.disabled, req.from_audio, req.fresh)
        for job in self._jobs.values():
            if job.key == key and job.working:
                return job
        job = Job(req, key)
        self._jobs[job.id] = job
        job.task = asyncio.create_task(self._work(job))
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def working_on(self, video_id: str, lang: str) -> Job | None:
        """The newest run still busy with this video, for a page that was reloaded."""
        for job in reversed(self._jobs.values()):
            if job.key[:2] == (video_id, lang) and job.working:
                return job
        return None

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job or job.done or not job.task:
            return False
        job.task.cancel()
        return True

    async def close(self) -> None:
        tasks = [j.task for j in self._jobs.values() if j.task and not j.task.done()]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _work(self, job: Job) -> None:
        try:
            if self._gate.locked():
                note = "Waiting for another video to finish"
                job.emit("progress", {"step": "queue", "done": None, "note": note})
            async with self._gate:
                result = await self._pipeline.run(job.req, job.emit)
            job.emit("result", result.model_dump(mode="json"))
        except VideoError as e:
            job.emit("failed", e.to_dict())
        except asyncio.CancelledError:
            job.emit("failed", VideoError("CANCELLED").to_dict())
        except Exception:
            log.exception("run failed for %s", job.key[0])
            job.emit("failed", VideoError("INTERNAL").to_dict())

    def _forget_old(self) -> None:
        cutoff = time.time() - KEEP_SECONDS
        for job_id, job in list(self._jobs.items()):
            if job.finished_at and job.finished_at < cutoff:
                del self._jobs[job_id]
