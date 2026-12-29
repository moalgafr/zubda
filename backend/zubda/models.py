"""Data passed between pipeline stages, and returned by the API unchanged."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, computed_field

Lang = Literal["en", "ar"]

#: The three text sources the brief asks us to report.
Origin = Literal["captions", "third_party_api", "speech_recognition"]


class CaptionTrack(BaseModel):
    lang: str
    name: str = ""
    auto: bool = False


class Video(BaseModel):
    id: str
    title: str = ""
    channel: str = ""
    duration: float = 0.0
    #: Language of the original audio, never of an AI-dubbed track. ``None`` if unknown.
    spoken: str | None = None
    #: ``None`` when YouTube would not tell us; ``[]`` when it says there are none.
    tracks: list[CaptionTrack] | None = None

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.id}"


class Cue(BaseModel):
    """A caption as the source gave it. Kept for SRT/VTT export."""

    start: float
    end: float
    text: str


class Passage(BaseModel):
    """Cues merged into a readable unit: what we display, translate, cite and seek to."""

    i: int
    start: float
    end: float
    text: str
    translation: str | None = None


class Transcript(BaseModel):
    lang: str
    origin: Origin
    #: Route id, e.g. ``captions``, ``supadata``, ``local``.
    route: str
    #: Human-readable detail, e.g. "manual captions" or "cohere-transcribe-2.0-nano".
    detail: str = ""
    auto: bool = False
    cues: list[Cue]
    #: How precise ``start`` is: per caption/word, or per speech segment.
    timing: Literal["cue", "word", "segment"] = "cue"
    flags: list[str] = Field(default_factory=list)
    #: Human captions in other languages found along the way; better than machine translation.
    human_translations: dict[str, list[Cue]] = Field(default_factory=dict)


class KeyPoint(BaseModel):
    start: float
    passage: int
    title: str
    detail: str = ""
    #: The words in the transcript that support this point, in the spoken language.
    quote: str
    #: exact   - the quote is in the cited passage word for word
    #: close   - found after ignoring punctuation, diacritics and small spelling differences
    #: extract - the point *is* a transcript sentence (offline mode), so nothing to verify
    evidence: Literal["exact", "close", "extract"]


class ModelFailure(BaseModel):
    """A language model that was asked for the summary and could not deliver it."""

    engine: str
    label: str
    code: str


class Summary(BaseModel):
    paragraph: str
    points: list[KeyPoint]
    mode: Literal["written", "extractive"]
    engine: str
    #: Points the model proposed whose evidence we could not find. Dropped, but counted.
    dropped: int = 0
    #: Numbers in the paragraph that never occur in the transcript.
    unverified_numbers: list[str] = Field(default_factory=list)
    #: Models that were tried before the one that delivered.
    failed: list[ModelFailure] = Field(default_factory=list)


class Translation(BaseModel):
    status: Literal["done", "not_needed", "unavailable", "partial"]
    engine: str = ""
    detail: str = ""


class CostItem(BaseModel):
    step: Literal["transcript", "translation", "summary"]
    provider: str
    #: e.g. "3,120 in / 1,480 out tokens" or "12.6 audio min"
    usage: str
    usd: float


class Attempt(BaseModel):
    """One route's turn. The list of these is the audit trail of a run."""

    route: str
    label: str
    status: Literal["running", "ok", "failed", "skipped", "held"]
    code: str = ""
    detail: str = ""
    ms: int = 0


class Timings(BaseModel):
    probe_ms: int = 0
    transcript_ms: int = 0
    translation_ms: int = 0
    summary_ms: int = 0
    total_ms: int = 0
    #: When these two began, counted from the start: with a hosted model they overlap.
    translation_from_ms: int = 0
    summary_from_ms: int = 0


class Run(BaseModel):
    attempts: list[Attempt] = Field(default_factory=list)
    timings: Timings = Field(default_factory=Timings)
    costs: list[CostItem] = Field(default_factory=list)
    #: What the same work would list at with the hosted providers we recommend.
    estimate_usd: float = 0.0
    transcript_cached: bool = False

    @computed_field
    @property
    def cost_usd(self) -> float:
        return round(sum(c.usd for c in self.costs), 6)


class Result(BaseModel):
    video: Video
    lang: Lang
    transcript: Transcript
    passages: list[Passage]
    translation: Translation
    summary: Summary
    run: Run
    created_at: float
    version: int
    #: Some routes were switched off on purpose. Kept apart from the real result.
    simulated: bool = False
    cached: bool = False
    #: Time spent answering *this* request when it came from the cache.
    served_ms: int = 0
