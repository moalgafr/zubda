"""Everything we ask YouTube *about* a video, before trying to read what is said in it."""

from __future__ import annotations

import json
import logging
import re
from urllib.parse import parse_qs, urlsplit

import httpx

from .config import Settings
from .errors import VideoError
from .models import CaptionTrack, Video
from .text import base_lang

log = logging.getLogger("zubda.youtube")

_ID = re.compile(r"^[\w-]{11}$")
_HOSTS = {"youtube.com", "youtube-nocookie.com", "music.youtube.com", "youtu.be"}
_PATHS = {"shorts", "live", "embed", "v", "e"}
_PLAYER = re.compile(r"ytInitialPlayerResponse\s*=\s*(?=\{)")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/143.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def parse_video_id(url: str) -> str:
    """Accept every shape of single-video link; reject everything else.

    Only the 11-character id leaves this function, so user input never becomes a URL
    that the server fetches.
    """
    url = url.strip()
    if _ID.match(url):
        return url
    parts = urlsplit(url if "//" in url else f"https://{url}")
    host = (parts.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    if host not in _HOSTS:
        raise VideoError("INVALID_URL", f"host {host or 'missing'}")
    path = [p for p in parts.path.split("/") if p]
    candidate = ""
    if host == "youtu.be" and path:
        candidate = path[0]
    elif path and path[0] in _PATHS and len(path) > 1:
        candidate = path[1]
    elif path and path[0] == "watch":
        candidate = parse_qs(parts.query).get("v", [""])[0]
    if not _ID.match(candidate):
        raise VideoError("INVALID_URL", "no single video in this link")
    return candidate


def _spoken_language(player: dict, tracks: list[CaptionTrack]) -> str | None:
    """Find the language of the original audio.

    YouTube now auto-dubs videos and adds an auto-caption track *per dub*, so "the auto
    track" no longer identifies the spoken language. Audio track ids do: ``en-US.4`` is
    the original and ``ar.10`` is a dub.
    """
    captions = player.get("captions", {}).get("playerCaptionsTracklistRenderer", {})
    ids = [a.get("audioTrackId", "") for a in captions.get("audioTracks", [])]
    for fmt in player.get("streamingData", {}).get("adaptiveFormats", []):
        audio = fmt.get("audioTrack") or {}
        ids.append(audio.get("id", ""))
    for track_id in ids:
        if track_id.endswith(".4"):
            return base_lang(track_id.rsplit(".", 1)[0])
    auto = {base_lang(t.lang) for t in tracks if t.auto}
    if len(auto) == 1:
        return auto.pop()
    every = {base_lang(t.lang) for t in tracks}
    return every.pop() if len(every) == 1 else None


def classify(status: str, reason: str) -> str | None:
    """Map YouTube's playability answer to our error code. ``None`` means playable.

    ``"BLOCKED"`` is special: YouTube distrusts *this server*, which says nothing about
    the video, so it must never be reported to the user as "private".
    """
    if status == "OK":
        return None
    r = reason.lower().replace("\u2019", "'")
    if "not a bot" in r or "unusual traffic" in r:
        return "BLOCKED"
    if "private" in r:
        return "VIDEO_PRIVATE"
    if "confirm your age" in r or "age-restricted" in r or "inappropriate" in r:
        return "AGE_RESTRICTED"
    if "member" in r or "requires payment" in r or "purchase" in r or "premium" in r:
        return "MEMBERS_ONLY"
    if status == "LIVE_STREAM_OFFLINE":
        return "LIVE_NOT_ENDED"
    if "removed" in r or "terminated" in r or "no longer available" in r or "deleted" in r:
        return "VIDEO_REMOVED"
    if status == "ERROR":
        return "VIDEO_NOT_FOUND"
    if status == "LOGIN_REQUIRED":
        return "BLOCKED"
    return "VIDEO_UNAVAILABLE"


class YouTube:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self._client = client or httpx.AsyncClient(
            headers=HEADERS, timeout=15, follow_redirects=True, proxy=settings.youtube_proxy
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def probe(self, video_id: str) -> Video:
        """One request for title, length, spoken language, caption list and availability."""
        try:
            page = await self._client.get(
                "https://www.youtube.com/watch", params={"v": video_id, "hl": "en"}
            )
        except httpx.HTTPError as e:
            raise VideoError("YOUTUBE_UNREACHABLE", type(e).__name__) from e

        player = self._player(page.text) if page.status_code == 200 else None
        if player is None:
            log.info("watch page unreadable (HTTP %s), using oEmbed", page.status_code)
            return await self._oembed(video_id)

        play = player.get("playabilityStatus", {})
        code = classify(play.get("status", ""), play.get("reason", ""))
        if code == "BLOCKED":
            return await self._oembed(video_id)
        if code:
            raise VideoError(code, play.get("reason", ""))

        info = player.get("videoDetails", {})
        if info.get("isLive") or (info.get("isUpcoming") and not info.get("lengthSeconds")):
            raise VideoError("LIVE_NOT_ENDED")
        renderer = player.get("captions", {}).get("playerCaptionsTracklistRenderer", {})
        tracks = [
            CaptionTrack(
                lang=t["languageCode"],
                name=t.get("name", {}).get("simpleText", ""),
                auto=t.get("kind") == "asr",
            )
            for t in renderer.get("captionTracks", [])
        ]
        return Video(
            id=video_id,
            title=info.get("title", ""),
            channel=info.get("author", ""),
            duration=float(info.get("lengthSeconds") or 0),
            spoken=_spoken_language(player, tracks),
            tracks=tracks,
        )

    @staticmethod
    def _player(page: str) -> dict | None:
        m = _PLAYER.search(page)
        if not m:
            return None
        try:
            return json.JSONDecoder().raw_decode(page, m.end())[0]
        except json.JSONDecodeError:
            return None

    async def _oembed(self, video_id: str) -> Video:
        """Public endpoint that keeps working when the watch page is bot-checked.

        It gives a title and tells private from missing, but no duration or caption list.
        """
        try:
            r = await self._client.get(
                "https://www.youtube.com/oembed",
                params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"},
            )
        except httpx.HTTPError as e:
            raise VideoError("YOUTUBE_UNREACHABLE", type(e).__name__) from e
        if r.status_code in (400, 404):
            raise VideoError("VIDEO_NOT_FOUND", f"oEmbed {r.status_code}")
        if r.status_code == 403:
            raise VideoError("VIDEO_PRIVATE", "oEmbed 403")
        if r.status_code == 401:  # embedding disabled: the video exists and may be readable
            return Video(id=video_id)
        if r.status_code != 200:
            raise VideoError("YOUTUBE_UNREACHABLE", f"oEmbed {r.status_code}")
        try:
            data = r.json()
        except ValueError as e:
            raise VideoError("YOUTUBE_UNREACHABLE", "oEmbed did not answer in JSON") from e
        return Video(id=video_id, title=data.get("title", ""), channel=data.get("author_name", ""))
