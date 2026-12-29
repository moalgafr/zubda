"""Two free ways to read captions that already exist on YouTube.

They use different libraries, player clients and response formats, so a change on YouTube's
side that breaks one usually leaves the other working. They do share YouTube's ``timedtext``
endpoint, which is why both declare the same failure ``domain``.
"""

from __future__ import annotations

import asyncio
import itertools
import json
from contextlib import suppress

import httpx
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api import _errors as yta
from youtube_transcript_api.proxies import GenericProxyConfig

from ..audio import ytdlp_options
from ..errors import SourceError, VideoError
from ..models import CaptionTrack, Cue, Transcript, Video
from ..text import arabic_share, base_lang, clean
from .base import Context, Source, raise_for_status

DOMAIN = "youtube-captions"


def choose(tracks: list[CaptionTrack], video: Video, target: str) -> CaptionTrack | None:
    """Pick the track closest to what was actually said.

    1. captions a person wrote in the spoken language,
    2. YouTube's automatic captions of the *original* audio (never of a dub),
    3. any other human captions, which are then a translation.
    """
    if not tracks:
        return None
    spoken = video.spoken
    if not spoken and arabic_share(video.title) > 0.5:
        spoken = "ar"  # Several human tracks and no other hint: trust the title's script.
    manual = [t for t in tracks if not t.auto]
    if spoken:
        for group in (manual, [t for t in tracks if t.auto]):
            for t in group:
                if base_lang(t.lang) == spoken:
                    return t
    for lang in ("en", target):
        for t in manual:
            if base_lang(t.lang) == lang:
                return t
    return manual[0] if manual else tracks[0]


def human_target(tracks: list[CaptionTrack], source: CaptionTrack, target: str):
    """A human-written track in the output language beats any machine translation."""
    if base_lang(source.lang) == target:
        return None
    return next((t for t in tracks if not t.auto and base_lang(t.lang) == target), None)


def _describe(track: CaptionTrack) -> str:
    return "automatic captions" if track.auto else "human captions"


class CaptionsApi(Source):
    id = "captions"
    label = "YouTube captions"
    origin = "captions"
    domain = DOMAIN
    reads_captions = True

    def timeout(self, video: Video) -> float:
        return 20

    async def fetch(self, ctx: Context) -> Transcript:
        return await asyncio.to_thread(self._fetch, ctx)

    def _fetch(self, ctx: Context) -> Transcript:
        proxy = ctx.settings.youtube_proxy
        api = YouTubeTranscriptApi(
            proxy_config=GenericProxyConfig(http_url=proxy, https_url=proxy) if proxy else None
        )
        try:
            listing = list(api.list(ctx.video.id))
            by_key = {(t.language_code, t.is_generated): t for t in listing}
            tracks = [
                CaptionTrack(lang=t.language_code, name=t.language, auto=t.is_generated)
                for t in listing
            ]
            track = choose(tracks, ctx.video, ctx.target)
            if track is None:
                raise SourceError("NO_CAPTIONS")
            cues = self._cues(by_key[(track.lang, track.auto)])
            human = {}
            if other := human_target(tracks, track, ctx.target):
                # A bonus only: machine translation covers it if this fails.
                with suppress(yta.CouldNotRetrieveTranscript, OSError):
                    human[ctx.target] = self._cues(by_key[(other.lang, False)])
        except (yta.TranscriptsDisabled, yta.NoTranscriptFound) as e:
            raise SourceError("NO_CAPTIONS", type(e).__name__) from e
        except (yta.RequestBlocked, yta.PoTokenRequired) as e:
            raise SourceError("BLOCKED", "YouTube refused this server (HTTP 429)") from e
        except yta.AgeRestricted as e:
            raise VideoError("AGE_RESTRICTED") from e
        except yta.CouldNotRetrieveTranscript as e:
            raise SourceError("UPSTREAM", type(e).__name__) from e
        except OSError as e:  # requests' exceptions derive from it
            raise SourceError("UPSTREAM", type(e).__name__) from e
        return Transcript(
            lang=base_lang(track.lang),
            origin="captions",
            route=self.id,
            detail=_describe(track),
            auto=track.auto,
            cues=cues,
            human_translations=human,
        )

    @staticmethod
    def _cues(transcript) -> list[Cue]:
        return [
            Cue(start=s.start, end=s.start + s.duration, text=clean(s.text))
            for s in transcript.fetch()
            if s.text.strip()
        ]


class CaptionsYtDlp(Source):
    id = "ytdlp"
    label = "yt-dlp captions"
    origin = "captions"
    domain = DOMAIN
    reads_captions = True

    def timeout(self, video: Video) -> float:
        return 45

    async def fetch(self, ctx: Context) -> Transcript:
        info = await asyncio.to_thread(self._extract, ctx)
        urls: dict[tuple[str, bool], str] = {}
        for auto, group in ((False, "subtitles"), (True, "automatic_captions")):
            for lang, formats in (info.get(group) or {}).items():
                if lang == "live_chat":
                    continue
                for f in formats:
                    # ``tlang`` marks YouTube's on-the-fly machine translation: not a source.
                    if f.get("ext") == "json3" and "tlang=" not in f["url"]:
                        urls[(lang.removesuffix("-orig"), auto)] = f["url"]
        tracks = [CaptionTrack(lang=lang, auto=auto) for lang, auto in urls]
        track = choose(tracks, ctx.video, ctx.target)
        if track is None:
            raise SourceError("NO_CAPTIONS")
        cues = await self._cues(ctx, urls[(track.lang, track.auto)])
        human = {}
        if other := human_target(tracks, track, ctx.target):
            with suppress(SourceError):
                human[ctx.target] = await self._cues(ctx, urls[(other.lang, False)])
        return Transcript(
            lang=base_lang(track.lang),
            origin="captions",
            route=self.id,
            detail=_describe(track),
            auto=track.auto,
            cues=cues,
            human_translations=human,
        )

    @staticmethod
    def _extract(ctx: Context) -> dict:
        import yt_dlp  # slow to import, and only needed when the first route failed

        options = ytdlp_options(ctx.settings) | {
            "extractor_args": {"youtube": {"skip": ["hls", "dash"]}}
        }
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                return ydl.extract_info(ctx.video.url, download=False, process=False) or {}
        except yt_dlp.utils.YoutubeDLError as e:
            blocked = "not a bot" in str(e) or "429" in str(e)
            raise SourceError("BLOCKED" if blocked else "UPSTREAM", str(e)[:160]) from e

    @staticmethod
    async def _cues(ctx: Context, url: str) -> list[Cue]:
        try:
            r = await ctx.http.get(url)
        except httpx.HTTPError as e:
            raise SourceError("UPSTREAM", type(e).__name__) from e
        if r.status_code == 429:
            raise SourceError("BLOCKED", "YouTube refused this server (HTTP 429)")
        raise_for_status(r, "YouTube")
        return parse_json3(r.text)


def parse_json3(body: str) -> list[Cue]:
    """YouTube's own caption format. Unlike its VTT, it does not repeat rolling lines."""
    if not body.strip():
        raise SourceError("BLOCKED", "YouTube sent an empty caption file")
    try:
        events = json.loads(body).get("events", [])
    except json.JSONDecodeError as e:
        raise SourceError("UPSTREAM", "caption file is not JSON") from e
    cues = []
    for ev in events:
        text = clean("".join(s.get("utf8", "") for s in ev.get("segs") or []))
        if text and not ev.get("aAppend"):
            start = ev.get("tStartMs", 0) / 1000
            cues.append(Cue(start=start, end=start + ev.get("dDurationMs", 0) / 1000, text=text))
    # Automatic captions stay on screen while the next line scrolls in: trim the overlap.
    for a, b in itertools.pairwise(cues):
        a.end = min(a.end, b.start) if b.start > a.start else a.end
    return cues
