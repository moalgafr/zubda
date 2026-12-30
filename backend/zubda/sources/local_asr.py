"""Speech recognition on this machine: the route that never runs out of quota.

Free, and two to four times faster than the video plays on an old laptop. Cohere's Nano
model handles its 14 languages, Arabic included; Whisper identifies the language and covers
everything else.
"""

from __future__ import annotations

import asyncio
import os
import threading
import time

import numpy as np

from .. import local
from ..asr import nano
from ..audio import SR, Span, as_float, group
from ..errors import SourceError, VideoError
from ..models import Transcript, Video
from ..text import clean, spread
from .base import Context, Source


class LocalASR(Source):
    id = "local"
    label = "On-device speech recognition"
    origin = "speech_recognition"
    domain = "this-device"
    needs_audio = True

    def supports(self, ctx: Context) -> str | None:
        limit = ctx.settings.max_local_asr_minutes
        if ctx.video.duration > limit * 60:
            return f"longer than {limit} min"
        return None

    def timeout(self, video: Video) -> None:
        return None  # waiting for another video must not count: see fetch

    def limit(self, video: Video) -> float:
        return 900 + video.duration * 2  # includes a possible first-time model download

    async def fetch(self, ctx: Context) -> Transcript:
        limit = self.limit(ctx.video)
        async with asyncio.timeout(limit):
            segments = group(await ctx.audio.speech(ctx.note))
            if not segments:
                raise VideoError("NO_SPEECH", "no voice detected in the audio")
            samples = await ctx.audio.samples(ctx.note)
        stop = threading.Event()
        if local.turn.locked():
            ctx.note(None, "Waiting for another video to finish")
        async with local.turn, asyncio.timeout(limit):
            work = asyncio.create_task(asyncio.to_thread(self._run, ctx, samples, segments, stop))
            try:
                return await asyncio.shield(work)
            except asyncio.CancelledError:
                stop.set()  # the thread checks this between segments
                await asyncio.wait([work])
                raise

    def _run(
        self, ctx: Context, samples: np.ndarray, segments: list[Span], stop: threading.Event
    ) -> Transcript:
        try:
            lang = ctx.video.spoken or self._detect(ctx, samples, segments)
            speak, name = self._engine(ctx, lang)
        except (OSError, RuntimeError) as e:
            raise SourceError("UPSTREAM", f"model could not be loaded: {type(e).__name__}") from e

        total = sum(b - a for a, b in segments)
        done, began, cues = 0, time.perf_counter(), []
        wait = Countdown(total)
        for a, b in segments:
            if stop.is_set():
                break  # nobody is waiting for the result any more
            text = clean(speak(as_float(samples[a:b])))
            if text:
                found = spread(text, a / SR, b / SR)
                cues.extend(found)
                ctx.partial(found)
            done += b - a
            left = wait.left(done, time.perf_counter() - began)
            ctx.note(done / total, f"about {_human(left)} left" if left and left > 1 else "")
        return Transcript(
            lang=lang,
            origin="speech_recognition",
            route=self.id,
            detail=name,
            cues=cues,
            timing="segment",
        )

    def _threads(self, ctx: Context) -> int:
        return ctx.settings.threads or min(8, os.cpu_count() or 4)

    def _whisper(self, ctx: Context):
        from faster_whisper import WhisperModel

        size = ctx.settings.whisper_model
        ctx.note(None, "Loading Whisper")
        return local.slot.get(
            f"whisper-{size}",
            lambda: WhisperModel(
                size, device="cpu", compute_type="int8", cpu_threads=self._threads(ctx)
            ),
        )

    def _detect(self, ctx: Context, samples: np.ndarray, segments: list[Span]) -> str:
        """YouTube didn't name the language: listen to up to 90 s of speech to find out."""
        model = self._whisper(ctx)
        ctx.note(None, "Identifying the language")
        picks, seconds = [], 0
        for a, b in segments[:: max(1, len(segments) // 6)]:
            picks.append(as_float(samples[a:b]))
            seconds += (b - a) / SR
            if seconds > 85:
                break
        lang, _, _ = model.detect_language(np.concatenate(picks), language_detection_segments=3)
        return lang

    def _engine(self, ctx: Context, lang: str):
        if lang in nano.LANGUAGES:
            if not local.is_downloaded(nano.REPO, nano.REVISION, nano.FILES):
                ctx.note(None, f"Downloading the speech model once ({nano.SIZE_MB} MB)")
            folder = local.download(nano.REPO, nano.REVISION, nano.FILES)
            ctx.note(0.0, "Loading the speech model")
            model = local.slot.get("nano", lambda: nano.Nano(folder, self._threads(ctx)))
            return (lambda x: model.transcribe(x, lang)), model.name

        model = self._whisper(ctx)

        def speak(x: np.ndarray) -> str:
            parts, _ = model.transcribe(
                x, language=lang, beam_size=5, condition_on_previous_text=False
            )
            return " ".join(p.text for p in parts if p.no_speech_prob < 0.6)

        return speak, f"whisper-{ctx.settings.whisper_model}"


class Countdown:
    """How much longer it takes, steady enough to plan by.

    The first moments say little about the rest, so it keeps quiet until it has seen some work.
    After that it follows good news at once, and bad news only when it is worth hearing.
    """

    def __init__(self, total: float):
        self._total = total
        self._said: float | None = None

    def left(self, done: float, spent: float) -> float | None:
        if done < self._total * 0.05 and spent < 10:
            return None
        now = spent / done * (self._total - done)
        if self._said is None or not self._said < now < self._said * 1.3:
            self._said = now
        return self._said


def _human(seconds: float) -> str:
    return f"{seconds / 60:.0f} min" if seconds >= 90 else f"{max(1, round(seconds))} s"
