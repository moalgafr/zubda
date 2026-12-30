"""Supadata: a paid service that reads YouTube captions from its own network.

It exists for one reason: YouTube blocks data-centre addresses, and here the blocking is
somebody else's problem. ``mode=native`` returns existing captions only (1 credit), which
keeps the cost predictable; speech recognition is done by our own routes instead.
Docs: https://docs.supadata.ai/get-transcript
"""

from __future__ import annotations

import asyncio

import httpx

from ..costs import supadata_cost
from ..errors import SourceError, VideoError
from ..models import Cue, Transcript, Video
from ..text import base_lang, clean
from .base import Context, Source, raise_for_status

URL = "https://api.supadata.ai/v1/transcript"


class Supadata(Source):
    id = "supadata"
    label = "Supadata API"
    origin = "third_party_api"
    domain = "supadata"
    key = "supadata"
    reads_captions = True

    poll_every = 1.5

    def timeout(self, video: Video) -> float:
        return 90

    async def fetch(self, ctx: Context) -> Transcript:
        headers = {"x-api-key": ctx.settings.key("supadata")}
        params = {"url": ctx.video.url, "mode": "native", "text": "false"}
        if ctx.video.spoken:
            params["lang"] = ctx.video.spoken
        data = await self._get(ctx, URL, headers, params)
        # Videos over 20 minutes are answered with a job to poll.
        if job := data.get("jobId"):
            while data.get("status") != "completed":
                await asyncio.sleep(self.poll_every)
                data = await self._get(ctx, f"{URL}/{job}", headers)
                if data.get("status") == "failed":
                    raise SourceError("UPSTREAM", "Supadata job failed")
            data = data.get("result", data)
        content = data.get("content")
        if not isinstance(content, list) or not content:
            raise SourceError("NO_CAPTIONS")
        cues = [
            Cue(
                start=c["offset"] / 1000,
                end=(c["offset"] + c.get("duration", 0)) / 1000,
                text=clean(c["text"]),
            )
            for c in content
            if c.get("text", "").strip()
        ]
        ctx.costs.append(supadata_cost())
        lang = base_lang(data.get("lang") or content[0].get("lang") or ctx.video.spoken or "en")
        known = [t for t in ctx.video.tracks or [] if base_lang(t.lang) == lang]
        return Transcript(
            lang=lang,
            origin="third_party_api",
            route=self.id,
            detail="captions through Supadata",
            # Supadata doesn't say; YouTube's own track list does when we have it.
            auto=bool(known) and all(t.auto for t in known),
            cues=cues,
        )

    @staticmethod
    async def _get(ctx: Context, url: str, headers: dict, params: dict | None = None) -> dict:
        try:
            r = await ctx.http.get(url, headers=headers, params=params, timeout=60)
        except httpx.HTTPError as e:
            raise SourceError("UPSTREAM", type(e).__name__) from e
        if r.status_code == 206:  # documented as "transcript-unavailable", and charged for
            ctx.costs.append(supadata_cost())
            raise SourceError("NO_CAPTIONS")
        if r.status_code == 403:  # about this video, not about our key: a bad key is a 401
            raise SourceError("UNSUPPORTED", "Supadata: this video is restricted")
        if r.status_code == 404:
            raise VideoError("VIDEO_NOT_FOUND", "Supadata 404")
        raise_for_status(r, "Supadata")
        return r.json()
