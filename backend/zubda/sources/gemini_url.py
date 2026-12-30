"""Gemini listens to a public YouTube link itself, so this server downloads nothing.

That makes it the only speech route that still works when YouTube refuses our audio
download. Google labels the feature a preview, so it is a fallback, not a foundation.
Docs: https://ai.google.dev/gemini-api/docs/video-understanding#youtube
"""

from __future__ import annotations

import asyncio
import itertools
import json
import re

import httpx

from ..costs import Usage, token_cost
from ..errors import SourceError
from ..hosted import post
from ..models import Cue, Transcript, Video
from ..text import base_lang, clean, guess_lang
from .base import PATIENCE, Context, Source, all_or_nothing, raise_for_status

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
WINDOW = 1200  # 20 minutes per request keeps the answer inside the output limit
PARALLEL = 3

PROMPT = """Transcribe the speech in this video word for word, in the language spoken.
Return one line per sentence or natural phrase, each with the time it starts, as MM:SS \
counted from the start of this clip.
Write down only what is said. If nobody speaks, return an empty list. Never describe \
images, music or sounds, and never translate."""

SCHEMA = {
    "type": "object",
    "properties": {
        "language": {"type": "string", "description": "ISO 639-1 code of the spoken language"},
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"start": {"type": "string"}, "text": {"type": "string"}},
                "required": ["start", "text"],
            },
        },
    },
    "required": ["language", "lines"],
}


def seconds(stamp: str) -> float | None:
    if not re.fullmatch(r"\d{1,3}(:\d{2}){1,2}(\.\d+)?", stamp.strip()):
        return None
    total = 0.0
    for part in stamp.strip().split(":"):
        total = total * 60 + float(part)
    return total


class GeminiUrl(Source):
    id = "gemini"
    label = "Gemini (by link)"
    origin = "speech_recognition"
    domain = "gemini"
    key = "gemini"

    def supports(self, ctx: Context) -> str | None:
        if not ctx.video.duration:
            return "video length unknown"
        return None

    def timeout(self, video: Video) -> float:
        return 180 + video.duration * 0.15

    async def fetch(self, ctx: Context) -> Transcript:
        length = ctx.video.duration
        count = max(1, round(length / WINDOW))
        edges = [length * i / count for i in range(count + 1)]
        gate, finished = asyncio.Semaphore(PARALLEL), 0

        async def one(lo: float, hi: float) -> tuple[list[Cue], str, Usage]:
            nonlocal finished
            async with gate:
                found = await self._window(ctx, lo, hi)
            finished += 1
            ctx.note(finished / count, f"Listened to {finished} of {count} parts")
            ctx.partial(found[0])
            return found

        ctx.note(0.0, "Gemini is listening to the video")
        parts = await all_or_nothing([one(a, b) for a, b in itertools.pairwise(edges)])
        cues = [c for p in parts for c in p[0]]
        usage = sum((p[2] for p in parts), Usage())
        model = ctx.settings.gemini_model
        ctx.costs.append(token_cost("transcript", "Gemini", model, usage))
        text = " ".join(c.text for c in cues)
        return Transcript(
            lang=ctx.video.spoken or guess_lang(text) or base_lang(parts[0][1]) or "en",
            origin="speech_recognition",
            route=self.id,
            detail=model,
            cues=cues,
            timing="segment",
        )

    async def _window(self, ctx: Context, lo: float, hi: float) -> tuple[list[Cue], str, Usage]:
        body = {
            "model": ctx.settings.gemini_model,
            "input": [
                {
                    "type": "video",
                    "uri": ctx.video.url,
                    "processing": {
                        "type": "static",
                        "start_offset": f"{lo:.0f}s",
                        "end_offset": f"{hi:.0f}s",
                        "content_layers": ["audio"],  # a third of the tokens of full video
                    },
                },
                {"type": "text", "text": PROMPT},
            ],
            "response_format": {"type": "text", "mime_type": "application/json", "schema": SCHEMA},
            "generation_config": {"max_output_tokens": 65536, "thinking_level": "low"},
        }
        try:
            r = await post(
                ctx.http,
                URL,
                patience=PATIENCE,
                json=body,
                headers={"x-goog-api-key": ctx.settings.key("gemini")},
                timeout=300,
            )
        except httpx.HTTPError as e:
            raise SourceError("UPSTREAM", type(e).__name__) from e
        raise_for_status(r, "Gemini")
        return read_interaction(r.json(), lo, hi)


def read_interaction(data: dict, lo: float, hi: float) -> tuple[list[Cue], str, Usage]:
    if data.get("status") != "completed":
        raise SourceError("UPSTREAM", f"Gemini status {data.get('status')}")
    text = "".join(
        part.get("text", "")
        for step in data.get("steps", [])
        if step.get("type") == "model_output"
        for part in step.get("content", [])
    )
    try:
        answer = json.loads(text)
        lines = [(seconds(x["start"]), clean(x["text"])) for x in answer["lines"]]
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        raise SourceError("UPSTREAM", "Gemini's answer did not match the schema") from e
    lines = [(t, s) for t, s in lines if t is not None and s]
    # We ask for clip-relative times. If they come back on the video's clock, detect it.
    shift = 0.0 if lines and lo > 0 and lines[0][0] >= lo - 5 else lo
    starts = [min(max(t + shift, lo), hi) for t, _ in lines]
    cues = [
        Cue(start=s, end=max(s, e), text=line)
        for s, e, (_, line) in zip(starts, [*starts[1:], hi], lines, strict=True)
    ]
    u = data.get("usage", {})
    usage = Usage(
        input=u.get("total_input_tokens", 0),
        output=u.get("total_output_tokens", 0) + u.get("total_thought_tokens", 0),
    )
    return cues, answer.get("language", ""), usage
