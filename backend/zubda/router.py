"""The fallback chain.

Walks the configured routes in order and returns the first transcript that passes the
quality gate. Every route gets an ``Attempt`` with the reason it was used, skipped or
rejected, so "why did it do that?" always has an answer on screen and in the saved result.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .audio import AUDIO
from .breaker import Breakers
from .config import Settings
from .errors import SourceError, VideoError
from .models import Attempt, Transcript, Video
from .quality import drop_phantoms, judge
from .sources import Context, Source
from .text import base_lang

log = logging.getLogger("zubda.router")

#: One refusal from these means every route on the same upstream would be refused too.
SHARED = {"BLOCKED", "AUTH", "QUOTA"}

OnAttempt = Callable[[Attempt], None]


@dataclass
class Options:
    #: Routes switched off for this run. The UI uses it to demonstrate the fallbacks.
    disabled: frozenset[str] = frozenset()
    #: Skip captions and transcribe the audio ("captions look wrong, listen again").
    from_audio: bool = False


@dataclass
class Outcome:
    transcript: Transcript
    attempts: list[Attempt] = field(default_factory=list)


class Router:
    def __init__(self, sources: dict[str, Source], breakers: Breakers, settings: Settings):
        self._sources = sources
        self._breakers = breakers
        self._settings = settings

    def order(self, video: Video) -> list[Source]:
        arabic = base_lang(video.spoken) == "ar"
        names = self._settings.routes_ar if arabic else self._settings.routes
        return [self._sources[n.strip()] for n in names.split(",") if n.strip() in self._sources]

    async def run(self, ctx: Context, options: Options, on_attempt: OnAttempt) -> Outcome:
        attempts: list[Attempt] = []
        down: dict[str, str] = {}  # failure domain -> why it is no use trying again
        held: Transcript | None = None
        silent = False
        order = self.order(ctx.video)

        def record(source: Source, status: str, code: str = "", detail: str = "", ms: int = 0):
            attempt = Attempt(
                route=source.id, label=source.label, status=status, code=code, detail=detail, ms=ms
            )
            attempts.append(attempt)
            on_attempt(attempt)
            log.info("%s %s: %s %s %s", ctx.video.id, source.id, status, code, detail)

        for index, source in enumerate(order):
            if skip := self._skip(source, ctx, options, down):
                record(source, "skipped", *skip)
                continue

            on_attempt(Attempt(route=source.id, label=source.label, status="running"))
            began = time.perf_counter()

            def ms(began=began) -> int:
                return round((time.perf_counter() - began) * 1000)

            try:
                async with asyncio.timeout(source.timeout(ctx.video)):
                    transcript = await source.fetch(ctx)
            except TimeoutError:
                self._breakers.failure(source.domain, "TIMEOUT")
                record(source, "failed", "TIMEOUT", "took too long", ms())
                continue
            except SourceError as e:
                domain = e.domain or source.domain
                self._breakers.failure(domain, e.code, e.retry_after)
                if domain == AUDIO:
                    down[domain] = "the audio could not be fetched"
                elif e.code in SHARED:
                    down[domain] = f"{source.label} was just refused by the same service"
                record(source, "failed", e.code, e.detail, ms())
                continue
            except VideoError as e:
                record(source, "failed", e.code, e.detail, ms())
                if e.code == "NO_SPEECH" and held:
                    break
                raise
            except Exception as e:  # a bug in one route must not take the others down
                log.exception("route %s crashed", source.id)
                self._breakers.failure(source.domain, "UPSTREAM")
                record(source, "failed", "UPSTREAM", type(e).__name__, ms())
                continue

            self._breakers.success(*source.upstreams)
            if transcript.origin == "speech_recognition":
                transcript.cues = drop_phantoms(transcript.cues)
            verdict = judge(transcript, ctx.video.duration)
            if not verdict.ok:
                record(source, "failed", "REJECTED", verdict.reason, ms())
                if verdict.speechless:
                    if transcript.origin == "speech_recognition":
                        raise VideoError("NO_SPEECH", verdict.reason)
                    silent = True  # captions say so; let the audio confirm it
                continue
            transcript.flags = verdict.flags
            if self._should_hold(transcript, order[index + 1 :], ctx, options, down):
                held = transcript
                record(source, "held", "", "automatic Arabic captions: checking the audio", ms())
                continue
            record(source, "ok", "", transcript.detail, ms())
            return Outcome(transcript, attempts)

        if held:
            held.flags.append("held")
            return Outcome(held, attempts)
        if silent:
            raise VideoError("NO_SPEECH", "the captions contain no speech")
        if any(a.code == "UNSUPPORTED" and "longer than" in a.detail for a in attempts):
            raise VideoError("TOO_LONG", f"{ctx.video.duration / 60:.0f} min")
        raise VideoError("NO_TRANSCRIPT")

    def _skip(
        self, source: Source, ctx: Context, options: Options, down: dict[str, str]
    ) -> tuple[str, str] | None:
        if source.id in options.disabled:
            return "DISABLED", "switched off for this run"
        if source.reads_captions and options.from_audio:
            return "NOT_WANTED", "you asked to transcribe the audio"
        if source.reads_captions and ctx.video.tracks == []:
            return "NO_CAPTIONS", "YouTube lists no captions for this video"
        if reason := source.ready(self._settings):
            return "NO_KEY", reason
        if reason := source.supports(ctx):
            return "UNSUPPORTED", reason
        if reasons := [down[d] for d in source.upstreams if d in down]:
            return "SAME_UPSTREAM", reasons[0]
        if until := self._breakers.open_until(*source.upstreams):
            minutes = max(1, round((until - time.time()) / 60))
            return "COOLING", f"refused earlier; next try in {minutes} min"
        return None

    def _should_hold(
        self,
        transcript: Transcript,
        rest: list[Source],
        ctx: Context,
        options: Options,
        down: dict[str, str],
    ) -> bool:
        """Arabic auto-captions are often poor. If configured, listen before trusting them."""
        return (
            "arabic_auto" in transcript.flags
            and self._settings.arabic_auto_captions == "escalate"
            and any(
                s.origin == "speech_recognition" and not self._skip(s, ctx, options, down)
                for s in rest
            )
        )
