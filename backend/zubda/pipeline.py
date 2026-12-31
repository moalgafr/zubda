"""The whole journey of one video, from link to checked summary.

Stages report through ``emit`` as they happen, so a client can show the route being
chosen, the transcript growing and the summary arriving, instead of a spinner.
"""

from __future__ import annotations

import asyncio
import logging
import time
import weakref
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

from . import PIPELINE_VERSION
from .audio import AudioFile
from .breaker import Breakers
from .config import Settings
from .costs import hosted_estimate
from .errors import VideoError
from .llm import engines
from .models import (
    Attempt,
    CostItem,
    Cue,
    Lang,
    Passage,
    Result,
    Run,
    Timings,
    Transcript,
    Translation,
    Video,
)
from .router import Options, Router
from .sources import Context, all_sources
from .store import Pieces, Store
from .summarize import summarize
from .text import align, base_lang, merge_cues
from .translate import translate
from .youtube import YouTube, parse_video_id

log = logging.getLogger("zubda.pipeline")

#: How long a language model that failed at a summary is not asked for that summary again.
MODEL_REST_S = 10 * 60

#: Receives (event name, JSON-ready payload). May be called from a worker thread.
Emit = Callable[[str, dict], None]


@dataclass(frozen=True)
class Request:
    url: str
    lang: Lang
    disabled: frozenset[str] = field(default_factory=frozenset)
    from_audio: bool = False
    #: Ignore the cache.
    fresh: bool = False
    #: Translate and summarise again, from the saved transcript.
    rewrite: bool = False

    @property
    def options(self) -> Options:
        return Options(self.disabled, self.from_audio)

    @property
    def wants_cache(self) -> bool:
        return not (self.fresh or self.from_audio or self.disabled)


class _Clock:
    """Milliseconds since the last lap, and since the start."""

    def __init__(self) -> None:
        self._start = self._lap = time.perf_counter()

    def lap(self) -> int:
        now = time.perf_counter()
        ms, self._lap = round((now - self._lap) * 1000), now
        return ms

    def total(self) -> int:
        return round((time.perf_counter() - self._start) * 1000)


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        store: Store | None = None,
        *,
        http: httpx.AsyncClient | None = None,
        youtube: YouTube | None = None,
        router: Router | None = None,
        llms: list | None = None,
    ):
        self.settings = settings
        self.store = store or Store(settings.data_dir / "zubda.db", settings.cache_days)
        self.http = http or httpx.AsyncClient(timeout=60, follow_redirects=True)
        self.youtube = youtube or YouTube(settings)
        self.breakers = Breakers(self.store)
        self.router = router or Router(all_sources(), self.breakers, settings)
        self.engines = llms if llms is not None else engines(settings, self.http)
        self._locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()

    async def close(self) -> None:
        await self.http.aclose()
        await self.youtube.close()
        self.store.close()

    def has_llm(self) -> bool:
        return any(e.ready() is None for e in self.engines)

    def _takes_several(self) -> bool:
        """Whether the model whose turn it is answers more than one request at a time."""
        return next((e.parallel > 1 for e in self.engines if e.ready() is None), False)

    # --- Cache -----------------------------------------------------------------------

    def cached(self, req: Request) -> Result | None:
        """A finished result, straight from SQLite. Milliseconds, no network."""
        if req.rewrite or not req.wants_cache:
            return None
        began = time.perf_counter()
        result = self.store.result(parse_video_id(req.url), req.lang)
        if result is None or self._can_improve(result):
            return None
        result.cached = True
        result.served_ms = max(1, round((time.perf_counter() - began) * 1000))
        self.store.log_run(
            result.video.id,
            req.lang,
            "ok",
            route=result.transcript.route,
            cached=True,
            total_ms=result.served_ms,
        )
        return result

    def _can_improve(self, result: Result) -> bool:
        """An offline summary is rewritten, from the saved transcript, once a language model
        is available. One that has just failed at it is left alone for a while, so that an
        expired key doesn't cost every visitor the wait."""
        if result.summary.mode != "extractive":
            return False
        recent = time.time() - result.created_at < MODEL_REST_S
        failed = {f.engine for f in result.summary.failed} if recent else set()
        return any(e.ready() is None and e.id not in failed for e in self.engines)

    # --- Run ---------------------------------------------------------------------------

    async def run(self, req: Request, emit: Emit = lambda *_: None) -> Result:
        clock = _Clock()
        video_id = ""
        try:
            video_id = parse_video_id(req.url)
            if hit := self.cached(req):
                return hit
            if req.wants_cache and (known := self.store.failure(video_id)):
                raise VideoError(*known)
            result = await self._produce(video_id, req, emit, clock)
        except VideoError as e:
            self.store.log_run(video_id, req.lang, e.code, total_ms=clock.total())
            if video_id and e.message.cache_s and not req.disabled:
                self.store.save_failure(video_id, e.code, e.detail, e.message.cache_s)
            raise
        except Exception:
            self.store.log_run(video_id, req.lang, "INTERNAL", total_ms=clock.total())
            raise
        self.store.save_result(result)
        self._translated(req.lang, video_id).clear()
        self.store.log_run(
            video_id,
            req.lang,
            "ok",
            route=result.transcript.route,
            total_ms=result.run.timings.total_ms,
            cost_usd=result.run.cost_usd,
        )
        return result

    async def _produce(self, video_id: str, req: Request, emit: Emit, clock: _Clock) -> Result:
        run = Run()
        timings = Timings()
        kept = self._translated(req.lang, video_id)
        if req.fresh:
            kept.clear()

        # Two people asking for the same video in different languages share one transcript.
        lock = self._locks.setdefault(video_id, asyncio.Lock())
        if lock.locked():
            note = "Another run is getting the words of this video"
            emit("progress", {"step": "probe", "done": None, "note": note})
        async with lock:
            video, transcript = await self._transcript(video_id, req, emit, clock, run, timings)

        passages = merge_cues(transcript.cues)
        human = transcript.human_translations.get(req.lang)
        if human:
            for i, text in align(passages, human).items():
                passages[i].translation = text
        emit(
            "transcript",
            {
                "lang": transcript.lang,
                "origin": transcript.origin,
                "route": transcript.route,
                "detail": transcript.detail,
                "auto": transcript.auto,
                "flags": transcript.flags,
                "timing": transcript.timing,
                "passages": [p.model_dump() for p in passages],
            },
        )

        async def translation() -> Translation:
            began = time.perf_counter()
            timings.translation_from_ms = clock.total()
            missing = [p for p in passages if p.translation is None]
            about = (video.title, transcript.lang, req.lang, emit, run.costs, kept)
            if human and len(missing) < len(passages):
                done = await self._translate(missing, *about)
                done = Translation(
                    status="done" if done.status in ("done", "not_needed") else done.status,
                    engine=" + ".join(filter(None, ["human captions", done.engine])),
                    detail=done.detail,
                )
            else:
                done = await self._translate(passages, *about)
            timings.translation_ms = round((time.perf_counter() - began) * 1000)
            emit("translation", done.model_dump())
            return done

        async def summary():
            began = time.perf_counter()
            timings.summary_from_ms = clock.total()

            translators: list[str] = []

            async def to_target(texts: list[str], lang: str = transcript.lang) -> list[str]:
                lines = [Passage(i=i, start=0, end=0, text=t) for i, t in enumerate(texts)]
                done = await self._translate(lines, video.title, lang, req.lang, None, run.costs)
                if done.engine and done.engine not in translators:
                    translators.append(done.engine)
                return [p.translation or p.text for p in lines]

            made = await summarize(
                video,
                passages,
                transcript.cues,
                transcript.lang,
                req.lang,
                self.engines,
                to_target=to_target,
                costs=run.costs,
                note=lambda f, t: emit("progress", {"step": "summary", "done": f, "note": t}),
            )
            if made.mode == "written":  # say who found the words, not only who chose the facts
                made.engine = " + ".join([made.engine, *translators])
            timings.summary_ms = round((time.perf_counter() - began) * 1000)
            emit("summary", made.model_dump())
            return made

        if self._takes_several():
            made, translated = await asyncio.gather(summary(), translation())
        else:  # both would compete for the same computer: show the summary first
            made = await summary()
            translated = await translation()

        timings.total_ms = clock.total()
        run.timings = timings
        run.costs = _merged(run.costs)
        run.estimate_usd = hosted_estimate(
            " ".join(p.text for p in passages),
            seconds=video.duration or passages[-1].end,
            speech=transcript.origin == "speech_recognition",
            translate=translated.status != "not_needed" and not human,
            summary_model=self.settings.claude_summary_model,
            translate_model=self.settings.claude_translate_model,
        )
        return Result(
            video=video,
            lang=req.lang,
            transcript=transcript,
            passages=passages,
            translation=translated,
            summary=made,
            run=run,
            created_at=time.time(),
            version=PIPELINE_VERSION,
            simulated=bool(req.disabled),
        )

    async def _transcript(
        self, video_id: str, req: Request, emit: Emit, clock: _Clock, run: Run, timings: Timings
    ) -> tuple[Video, Transcript]:
        if req.wants_cache and (saved := self.store.transcript(video_id)):
            video, transcript = saved
            emit("video", video.model_dump(exclude={"tracks"}))
            run.transcript_cached = True
            run.attempts = [
                Attempt(
                    route=transcript.route,
                    label="Saved transcript",
                    status="ok",
                    code="CACHED",
                    detail="reused from an earlier run",
                    ms=clock.lap(),
                )
            ]
            emit("attempt", run.attempts[0].model_dump())
            return video, transcript

        emit("progress", {"step": "probe", "done": None, "note": "Asking YouTube about the video"})
        video = await self.youtube.probe(video_id)
        timings.probe_ms = clock.lap()
        emit("video", video.model_dump(exclude={"tracks"}) | {"tracks": _track_counts(video)})

        def partial(cues: list[Cue]) -> None:
            emit("partial", {"cues": [c.model_dump() for c in cues]})

        heard = Pieces(self.store, video_id, "transcript")
        if req.fresh:
            heard.clear()
        ctx = Context(
            video=video,
            target=req.lang,
            settings=self.settings,
            http=self.http,
            audio=AudioFile(video, self.settings),
            note=lambda f, t: emit("progress", {"step": "transcript", "done": f, "note": t}),
            partial=partial,
            costs=run.costs,
            pieces=heard,
        )
        try:
            outcome = await self.router.run(
                ctx, req.options, lambda a: emit("attempt", a.model_dump())
            )
        finally:
            ctx.audio.close()
        run.attempts = outcome.attempts
        timings.transcript_ms = clock.lap()
        transcript = outcome.transcript
        if not video.duration:
            video.duration = transcript.cues[-1].end
        if not req.disabled:  # a simulated failure should not degrade what others reuse
            self.store.save_transcript(video, transcript)
        heard.clear()
        return video, transcript

    def _translated(self, lang: Lang, video_id: str) -> Pieces:
        return Pieces(self.store, video_id, f"translation {lang}")

    async def _translate(
        self,
        passages: list[Passage],
        title: str,
        spoken: str,
        target: Lang,
        emit: Emit | None,
        costs: list[CostItem],
        pieces: Pieces | None = None,
    ) -> Translation:
        quiet = emit is None
        return await translate(
            passages,
            base_lang(spoken),
            target,
            self.engines,
            title=title,
            offline="offline" in self.settings.llm_order,
            threads=self.settings.threads,
            costs=costs,
            pieces=pieces,
            note=(lambda *_: None)
            if quiet
            else (lambda f, t: emit("progress", {"step": "translation", "done": f, "note": t})),
            on_lines=(lambda _: None)
            if quiet
            else (lambda lines: emit("lines", {"lines": {str(k): v for k, v in lines.items()}})),
        )


def _track_counts(video: Video) -> dict | None:
    if video.tracks is None:
        return None
    return {
        "manual": sum(not t.auto for t in video.tracks),
        "auto": sum(t.auto for t in video.tracks),
    }


def _merged(costs: list[CostItem]) -> list[CostItem]:
    """One line per step and provider, even when a stage made several calls."""
    out: dict[tuple[str, str], CostItem] = {}
    for c in costs:
        key = (c.step, c.provider)
        if key in out:
            out[key].usd = round(out[key].usd + c.usd, 6)
            out[key].usage = f"{out[key].usage} + {c.usage}"
        else:
            out[key] = c.model_copy()
    return list(out.values())
