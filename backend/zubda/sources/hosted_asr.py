"""Hosted speech recognition: Cohere Transcribe and Groq's Whisper.

Both take the same multipart upload, so they share one implementation. Long audio is cut
at quiet moments into 10-minute pieces that are sent three at a time.
"""

from __future__ import annotations

import asyncio

import httpx

from ..audio import SR, chunks, encode_ogg, group
from ..costs import audio_cost
from ..errors import SourceError, VideoError
from ..hosted import post
from ..models import Cue, Transcript, Video
from ..text import SENTENCE_END, base_lang, clean, guess_lang, spread
from .base import PATIENCE, Context, Source, all_or_nothing, raise_for_status

CHUNK_SECONDS = 600
PARALLEL = 3
_WHISPER_LANGS = {"arabic": "ar", "english": "en", "french": "fr", "spanish": "es", "german": "de"}


class HostedASR(Source):
    origin = "speech_recognition"
    needs_audio = True
    url: str
    timing = "segment"

    def model(self, ctx: Context) -> str:
        raise NotImplementedError

    def form(self, ctx: Context) -> dict[str, str]:
        raise NotImplementedError

    def cues(self, data: dict, start: float, end: float) -> list[Cue]:
        raise NotImplementedError

    def supports(self, ctx: Context) -> str | None:
        limit = ctx.settings.max_hosted_asr_minutes
        if ctx.video.duration > limit * 60:
            return f"longer than {limit} min"
        return None

    def timeout(self, video: Video) -> float:
        return 120 + video.duration * 0.25

    async def fetch(self, ctx: Context) -> Transcript:
        speech = group(await ctx.audio.speech(ctx.note))
        if not speech:
            # Checked before paying anyone, and before a model can imagine words.
            raise VideoError("NO_SPEECH", "no voice detected in the audio")
        samples = await ctx.audio.samples(ctx.note)
        pieces = chunks(samples, CHUNK_SECONDS)
        gate, finished = asyncio.Semaphore(PARALLEL), 0

        async def one(lo: int, hi: int) -> tuple[list[Cue], str]:
            nonlocal finished
            async with gate:
                body = await asyncio.to_thread(encode_ogg, samples[lo:hi])
                data = await self._post(ctx, body)
            finished += 1
            ctx.note(finished / len(pieces), f"Recognised {finished} of {len(pieces)} parts")
            found = self.cues(data, lo / SR, hi / SR)
            ctx.partial(found)
            return found, str(data.get("language") or "")

        ctx.note(0.0, f"Sending {len(pieces)} parts to {self.label}")
        parts = await all_or_nothing([one(lo, hi) for lo, hi in pieces])
        cues = [c for found, _ in parts for c in found]
        text = " ".join(c.text for c in cues)
        named = _WHISPER_LANGS.get(parts[0][1].lower())
        model = self.model(ctx)
        ctx.costs.append(audio_cost(self.label, model, len(samples) / SR))
        return Transcript(
            lang=ctx.video.spoken or named or guess_lang(text) or "en",
            origin="speech_recognition",
            route=self.id,
            detail=model,
            cues=cues,
            timing=self.timing,
        )

    async def _post(self, ctx: Context, body: bytes) -> dict:
        try:
            r = await post(
                ctx.http,
                self.url,
                patience=PATIENCE,
                headers={"Authorization": f"Bearer {ctx.settings.key(self.key)}"},
                data=self.form(ctx),
                files={"file": ("audio.ogg", body, "audio/ogg")},
                timeout=180,
            )
        except httpx.HTTPError as e:
            raise SourceError("UPSTREAM", type(e).__name__) from e
        raise_for_status(r, self.label)
        return r.json()


class CohereASR(HostedASR):
    """Best published Arabic accuracy of the affordable options, with word timestamps."""

    id = "cohere"
    label = "Cohere Transcribe"
    domain = key = "cohere"
    url = "https://api.cohere.com/v2/audio/transcriptions"
    timing = "word"

    def model(self, ctx: Context) -> str:
        return ctx.settings.cohere_asr_model

    def form(self, ctx: Context) -> dict[str, str]:
        return {
            "model": self.model(ctx),
            "language": ctx.video.spoken or "auto",
            "response_format": "verbose_json",
            "timestamp_granularities[]": "word",
            "transcript_mode": "clean",
        }

    def cues(self, data: dict, start: float, end: float) -> list[Cue]:
        words = data.get("words") or []
        if not words:
            text = clean(data.get("text", ""))
            return spread(text, start, end) if text else []
        out: list[Cue] = []
        for w in words:
            cue = Cue(start=start + w["start"], end=start + w["end"], text=clean(w["word"]))
            last = out[-1] if out else None
            if (
                last
                and not SENTENCE_END.search(last.text)
                and cue.end - last.start <= 7
                and cue.start - last.end < 0.8
            ):
                last.end, last.text = cue.end, f"{last.text} {cue.text}"
            else:
                out.append(cue)
        return out


class GroqASR(HostedASR):
    """Whisper on fast hardware: cheapest and quickest, weaker on dialectal Arabic."""

    id = "groq"
    label = "Groq Whisper"
    domain = key = "groq"
    url = "https://api.groq.com/openai/v1/audio/transcriptions"

    def model(self, ctx: Context) -> str:
        return ctx.settings.groq_asr_model

    def form(self, ctx: Context) -> dict[str, str]:
        form = {
            "model": self.model(ctx),
            "response_format": "verbose_json",
            "timestamp_granularities[]": "segment",
            "temperature": "0",
        }
        if ctx.video.spoken:
            form["language"] = base_lang(ctx.video.spoken)
        return form

    def cues(self, data: dict, start: float, end: float) -> list[Cue]:
        out = []
        for s in data.get("segments") or []:
            # Whisper's own signals for text it made up over silence or got stuck on.
            silent = s.get("no_speech_prob", 0) > 0.6 and s.get("avg_logprob", 0) < -0.8
            if silent or s.get("compression_ratio", 0) > 2.6:
                continue
            if text := clean(s.get("text", "")):
                out.append(Cue(start=start + s["start"], end=start + s["end"], text=text))
        return out
