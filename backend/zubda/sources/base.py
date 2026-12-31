"""What every transcript route has in common."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field

import httpx

from ..audio import AUDIO, AudioFile
from ..config import Settings
from ..errors import SourceError
from ..hosted import wrong_key
from ..models import CostItem, Cue, Lang, Origin, Transcript, Video
from ..store import Pieces

#: (fraction done, or None when unknown; what is happening)
Note = Callable[[float | None, str], None]


@dataclass
class Context:
    """Per-run state shared by routes, so audio is downloaded at most once."""

    video: Video
    target: Lang
    settings: Settings
    http: httpx.AsyncClient
    audio: AudioFile
    note: Note = lambda *_: None
    #: Called with cues as they are recognised, so the transcript can grow on screen.
    partial: Callable[[list[Cue]], None] = lambda _: None
    costs: list[CostItem] = field(default_factory=list)
    #: What an earlier run had recognised before it was cut short.
    pieces: Pieces = field(default_factory=Pieces)


#: Seconds a speech route may spend waiting on one request before the next route has its turn.
PATIENCE = 100.0


class Source(ABC):
    id: str
    label: str
    origin: Origin
    #: Routes that share an upstream fail together. When YouTube rate-limits its caption
    #: endpoint for one route, trying another route on the same endpoint only makes it worse.
    domain: str
    #: Name of the settings key this route needs, if any.
    key: str | None = None
    #: Only finds something when the video already has captions.
    reads_captions: bool = False
    needs_audio: bool = False

    @property
    def upstreams(self) -> tuple[str, ...]:
        """Every failure domain that has to be healthy for this route to work."""
        return (self.domain, AUDIO) if self.needs_audio else (self.domain,)

    def ready(self, settings: Settings) -> str | None:
        """Return why this route can't run at all, or ``None`` when it can."""
        if self.key and not settings.has(self.key):
            return "no API key"
        return None

    def supports(self, ctx: Context) -> str | None:
        """Return why this route can't handle *this video*, or ``None``."""
        return None

    @abstractmethod
    def timeout(self, video: Video) -> float | None:
        """Seconds the router gives this route. ``None``: the route keeps its own time."""

    @abstractmethod
    async def fetch(self, ctx: Context) -> Transcript: ...


def raise_for_status(r: httpx.Response, provider: str) -> None:
    """Translate HTTP status codes into the router's vocabulary."""
    if r.status_code < 400:
        return
    detail = f"{provider} HTTP {r.status_code}"
    if wrong_key(r):
        raise SourceError("AUTH", detail)
    if r.status_code in (402, 429):
        retry = r.headers.get("retry-after", "")
        raise SourceError("QUOTA", detail, float(retry) if retry.isdigit() else None)
    if r.status_code in (400, 413, 415, 422):
        raise SourceError("UNSUPPORTED", detail)
    raise SourceError("UPSTREAM", detail)


async def all_or_nothing(jobs: list[Coroutine]) -> list:
    """Run jobs together; if one fails, cancel the rest and raise *its* error.

    Half a transcript is worse than none, and unlike ``TaskGroup`` this keeps the original
    exception type, which the router needs to choose what to do next.
    """
    tasks = [asyncio.ensure_future(j) for j in jobs]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
