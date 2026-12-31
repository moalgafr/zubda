"""HTTP interface: start a run, follow it live, read results, and serve the web page."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, local, pipeline
from .asr import nano
from .config import Settings, get_settings
from .errors import VideoError
from .export import TYPES, export
from .jobs import Jobs
from .llm import offline_mt
from .models import Lang
from .pipeline import Pipeline
from .sources import all_sources

log = logging.getLogger("zubda.api")
STATIC = Path(__file__).parent / "static"

#: The page may only talk to itself and embed YouTube's player and thumbnails.
CSP = "; ".join(
    (
        "default-src 'self'",
        "script-src 'self' https://www.youtube.com",
        "frame-src https://www.youtube.com https://www.youtube-nocookie.com",
        "img-src 'self' data: https://i.ytimg.com",
        "style-src 'self' 'unsafe-inline'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
    )
)


class JobRequest(BaseModel):
    url: str = Field(min_length=1, max_length=500)
    lang: Lang = "en"
    #: Route ids to switch off for this run, to watch the fallbacks work.
    disabled: list[str] = Field(default_factory=list, max_length=12)
    #: Ignore captions and transcribe the audio.
    from_audio: bool = False
    #: Ignore the cache.
    fresh: bool = False
    #: Translate and summarise again, from the saved transcript.
    rewrite: bool = False


def create_app(settings: Settings | None = None, pipe: Pipeline | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pipeline = pipe or Pipeline(settings)
        app.state.jobs = Jobs(app.state.pipeline, settings.max_jobs)
        yield
        await app.state.jobs.close()
        await app.state.pipeline.close()

    app = FastAPI(title="Zubda", version=__version__, lifespan=lifespan)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        if not request.url.path.startswith(("/docs", "/openapi")):
            response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        # YouTube's player refuses to start without a referrer.
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(VideoError)
    async def video_error(_: Request, e: VideoError):
        return JSONResponse({"error": e.to_dict()}, status_code=e.message.http)

    # --- Runs ----------------------------------------------------------------------

    @app.post("/api/jobs")
    async def start(body: JobRequest, request: Request):
        """Answer at once from the cache, or start a run to follow at ``/events``."""
        req = pipeline.Request(
            url=body.url,
            lang=body.lang,
            disabled=frozenset(body.disabled) & set(all_sources()),
            from_audio=body.from_audio,
            fresh=body.fresh,
            rewrite=body.rewrite,
        )
        if hit := request.app.state.pipeline.cached(req):
            return {"status": "done", "result": hit.model_dump(mode="json")}
        job = request.app.state.jobs.start(req)
        return JSONResponse({"status": "running", "id": job.id}, status_code=202)

    @app.get("/api/jobs")
    async def working_on(request: Request, video: str, lang: Lang = "en"):
        """Whether a run is busy with this video, so that a reloaded page can join it again."""
        job = request.app.state.jobs.working_on(video, lang)
        if not job:
            return {"id": None}
        req = job.req
        ask = {"url": video, "lang": lang, "disabled": sorted(req.disabled)}
        return {"id": job.id, "ask": ask | {"from_audio": req.from_audio, "rewrite": req.rewrite}}

    @app.get("/api/jobs/{job_id}")
    async def state(job_id: str, request: Request):
        """For clients that prefer polling to a stream."""
        job = _job(request, job_id)
        last = job.events[-1] if job.events else None
        return {"id": job.id, "done": job.done, "events": len(job.events), "last": last}

    @app.get("/api/jobs/{job_id}/events")
    async def events(job_id: str, request: Request, after: int = Query(0, ge=0)):
        """Server-sent events. Reconnecting clients resume where they left off."""
        job = _job(request, job_id)
        seen = request.headers.get("last-event-id", "")
        after = int(seen) if seen.isdigit() else after

        async def stream():
            async for ev in job.follow(after):
                if ev is None:
                    yield ": still working\n\n"
                    continue
                data = json.dumps(ev["data"], ensure_ascii=False)
                yield f"id: {ev['id']}\nevent: {ev['event']}\ndata: {data}\n\n"

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.delete("/api/jobs/{job_id}")
    async def cancel(job_id: str, request: Request):
        return {"cancelled": request.app.state.jobs.cancel(job_id)}

    # --- Results ---------------------------------------------------------------------

    @app.get("/api/results/{video_id}")
    async def result(video_id: str, request: Request, lang: Lang = "en", simulated: bool = False):
        began = time.perf_counter()
        r = _result(request, video_id, lang, simulated)
        r.cached, r.served_ms = True, max(1, round((time.perf_counter() - began) * 1000))
        return r.model_dump(mode="json")

    @app.get("/api/results/{video_id}/export")
    async def download(
        video_id: str,
        request: Request,
        lang: Lang = "en",
        format: Literal["srt", "vtt", "txt", "md", "json"] = "srt",
        text: Literal["original", "translation"] = "original",
        simulated: bool = False,
    ):
        r = _result(request, video_id, lang, simulated)
        spoken = r.transcript.lang if text == "original" else r.lang
        name = f"{video_id}.{spoken}.{format}"
        return Response(
            export(r, format, translated=text == "translation"),
            media_type=f"{TYPES[format]}; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )

    @app.delete("/api/results/{video_id}")
    async def forget(video_id: str, request: Request):
        request.app.state.pipeline.store.forget(video_id)
        return {"forgotten": True}

    @app.get("/api/history")
    async def history(request: Request):
        return request.app.state.pipeline.store.history()

    # --- What this server can do right now ---------------------------------------------

    @app.get("/api/system")
    async def system(request: Request):
        """Routes in order with their health, AI models, and the models on this computer."""
        pipe: Pipeline = request.app.state.pipeline
        sources = all_sources()

        def describe(names: str) -> list[dict]:
            out = []
            for name in names.split(","):
                s = sources.get(name.strip())
                if s is None:
                    continue
                out.append(
                    {
                        "id": s.id,
                        "label": s.label,
                        "origin": s.origin,
                        "domain": s.domain,
                        "reads_captions": s.reads_captions,
                        "needs_audio": s.needs_audio,
                        "needs_key": s.key,
                        "unavailable": s.ready(settings),
                        "paused_until": pipe.breakers.open_until(*s.upstreams),
                    }
                )
            return out

        return {
            "version": __version__,
            "routes": describe(settings.routes),
            "routes_ar": describe(settings.routes_ar),
            "engines": [
                {
                    "id": e.id,
                    "label": e.label,
                    "summary_model": e.model("summary"),
                    "translation_model": e.model("translation"),
                    "unavailable": await asyncio.to_thread(e.ready),
                }
                for e in pipe.engines
            ],
            "local_models": {
                "speech": local.is_downloaded(nano.REPO, nano.REVISION, nano.FILES),
                "en-ar": offline_mt.is_downloaded("en", "ar"),
                "ar-en": offline_mt.is_downloaded("ar", "en"),
            },
            "stats": pipe.store.stats(),
        }

    @app.post("/api/routes/{route}/resume")
    async def resume(route: str, request: Request):
        """Close a circuit breaker by hand: "YouTube blocked us earlier, try it again now"."""
        source = all_sources().get(route)
        if source is None:
            raise HTTPException(404)
        request.app.state.pipeline.breakers.reset(*source.upstreams)
        return {"resumed": route}

    @app.get("/api/health")
    async def health():
        return {"ok": True, "version": __version__}

    if STATIC.is_dir():
        app.mount("/", StaticFiles(directory=STATIC, html=True), name="ui")
    return app


def _job(request: Request, job_id: str):
    job = request.app.state.jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "This run is no longer in memory. Start it again.")
    return job


def _result(request: Request, video_id: str, lang: Lang, simulated: bool):
    r = request.app.state.pipeline.store.result(video_id, lang, simulated)
    if r is None:
        raise HTTPException(404, "Not processed yet")
    return r
