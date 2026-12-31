"""Text handling shared by every stage, for both scripts."""

from __future__ import annotations

import html
import itertools
import re
import unicodedata

from .models import Cue, Passage
from .wordlists import FILLERS, JOINERS

ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
LATIN = re.compile(r"[A-Za-z]")
_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_ARABIC_FOLD = str.maketrans(
    {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي", "ء": ""}
)
_DIGIT_FOLD = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

#: [Music], (applause), ♪ ... : sounds, not speech.
SOUND = re.compile(r"[\[(（【]\s*[^\])）】]{0,40}\s*[\])）】]|[♪♫♬♩]+", re.UNICODE)
#: TED's volunteers sign the first caption: "Translator: A. Name Reviewer: B. Name".
_CREDIT = re.compile(r"(transcriber|translator|reviewer|الناسخ|المترجم|المدقق)\s*:", re.IGNORECASE)
SENTENCE_END = re.compile(r"[.!?؟…。]['\"»”)\]]*$")
#: Not after "Dr.", "etc." or a single letter ("U.S. Army"), nor where a sentence goes on after
#: a quotation: “Why?” and then.
_SENTENCE_SPLIT = re.compile(
    r"(?:(?<=[.!?؟…。])(?<!\b[^\W\d_]\.)(?<!\b(?:Dr|Mr|Ms|St|vs)\.)(?<!\b(?:Mrs|etc)\.)(?<!\bProf\.)"
    r"|(?<=[.!?؟…。]['\"»”)\]])(?!\s+[a-z]))\s+"
)
#: "in, um, Python": the commas belong to the "um". "uh-huh" is an answer and stays.
_FILLER = {
    lang: re.compile(
        rf"[,،]?\s*(?<![\w'’-])(?:{'|'.join(found.split())})(?![\w'’]|-\w)(?:\s*[,،…-]+)?", re.I
    )
    for lang, found in FILLERS.items()
}
#: One to four words said twice or more in a row: "I went, I went". "Had had" is grammar.
_STUTTER = re.compile(
    r"(?<![\w'’])(?!(?:had|that)\s+(?:had|that)\b)((?:[^\W\d_][\w'’]*[,،]?\s+){0,3}[^\W\d_][\w'’]*)(?:[,،-]*\s+\1(?![\w'’]))+",
    re.I,
)


def clean(text: str) -> str:
    text = html.unescape(text).replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", text).strip()


def speech_only(text: str) -> str:
    """One caption without [Music], (Applause) and the captioners' own credits."""
    text = clean(SOUND.sub(" ", text))
    return "" if _CREDIT.match(_DIACRITICS.sub("", text)) else text


def smooth(text: str, lang: str) -> str:
    """Speech without its ums and stutters, as a careful person would write it down."""
    if lang not in _FILLER:
        return text
    out = _STUTTER.sub(r"\1", _FILLER[lang].sub("", text)).lstrip(" ,،-")
    return out[:1].upper() + out[1:] if out and text[:1].isupper() else out or text


def fold(text: str) -> str:
    """Reduce text to what matters when asking "is this the same wording?".

    Removes case, punctuation, Arabic diacritics and the spelling variants Arabic
    writers use interchangeably (أ/ا, ة/ه, ى/ي), and unifies Arabic and Latin digits.
    """
    text = unicodedata.normalize("NFKC", text).lower()
    text = _DIACRITICS.sub("", text).translate(_ARABIC_FOLD).translate(_DIGIT_FOLD)
    text = re.sub(r"(?<=\d)[,٬](?=\d{3})", "", text)
    text = re.sub(r"[^\w\s]|_", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def words(text: str) -> list[str]:
    return fold(text).split()


def arabic_share(text: str) -> float:
    a, latin = len(ARABIC.findall(text)), len(LATIN.findall(text))
    return a / (a + latin) if a + latin else 0.0


def written_in(text: str, lang: str) -> bool:
    """Whether a text is in Arabic or English as asked. Names in the other script are fine."""
    if sum(ch.isalpha() for ch in text) <= 12:
        return True
    return (arabic_share(text) >= 0.4) == (lang == "ar")


def base_lang(code: str | None) -> str:
    return (code or "").split("-")[0].split("_")[0].lower()


def merge_cues(
    cues: list[Cue], *, target: float = 14.0, longest: float = 26.0, pause: float = 1.6
) -> list[Passage]:
    """Turn 2-second caption fragments into passages of roughly 15 seconds.

    A passage closes at a sentence end once it is long enough, or at a real pause. Before it
    would become too long to read or cite precisely, it closes at its last sentence end, and
    the sentence that was begun goes into the next one.
    """
    out: list[Passage] = []
    buf: list[Cue] = []

    def lasts(upto: float) -> float:
        return upto - buf[0].start

    def close(k: int) -> None:
        text = clean(" ".join(c.text for c in buf[:k]))
        out.append(Passage(i=len(out), start=buf[0].start, end=buf[k - 1].end, text=text))
        del buf[:k]

    # A caption often holds the end of one sentence and the start of another.
    for cue in (s for c in cues for s in spread(speech_only(c.text), c.start, max(c.end, c.start))):
        if not cue.text:
            continue
        if buf and cue.start - buf[-1].end > pause and lasts(buf[-1].end) > target / 3:
            close(len(buf))
        while buf and lasts(cue.end) > longest:
            ends = [k for k, c in enumerate(buf, 1) if SENTENCE_END.search(c.text)]
            ends = [k for k in ends if lasts(buf[k - 1].end) > target / 3]
            close(ends[-1] if ends else len(buf))
        buf.append(cue)
        if lasts(cue.end) >= target and SENTENCE_END.search(cue.text):
            close(len(buf))
    if buf:
        close(len(buf))
    # Auto-captions overlap the next line; clamp so the timeline never runs backwards.
    for a, b in itertools.pairwise(out):
        a.end = min(a.end, b.start) if b.start > a.start else a.end
    return out


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT.split(text) if s.strip()]


_JOINERS = {fold(w) for w in JOINERS.split()}


def _cut(ws: list[str], goal: float, longest: int) -> int:
    """Where to break a run of words: near ``goal``, and if possible where a thought ends."""

    def cost(k: int) -> float:
        at_comma, before_joiner = ws[k - 1][-1] in ",،;؛:", fold(ws[k]) in _JOINERS
        return abs(k - goal) + (0 if at_comma else 4 if before_joiner else 12)

    return min(range(max(1, int(goal * 0.6)), min(longest, len(ws) - 1) + 1), key=cost)


def phrases(text: str, longest: int) -> list[str]:
    """Sentences, with run-on ones (unpunctuated captions) broken into readable lengths."""
    out = []
    for s in sentences(text):
        ws = s.split()
        while (parts := -(-len(ws) // longest)) > 1:
            k = _cut(ws, len(ws) / parts, longest)
            out.append(" ".join(ws[:k]))
            ws = ws[k:]
        out.append(" ".join(ws))
    return out


def spread(text: str, start: float, end: float) -> list[Cue]:
    """Time a block of text by splitting it into sentences, in proportion to their length.

    Used for speech models that return text per audio segment without word times. Segment
    edges come from detected pauses, so the error is bounded by one segment.
    """
    parts = sentences(text) or [text]
    total = sum(len(p) for p in parts) or 1
    cues, t = [], start
    for part in parts:
        dt = (end - start) * len(part) / total
        cues.append(Cue(start=round(t, 2), end=round(t + dt, 2), text=part))
        t += dt
    return cues


def align(passages: list[Passage], cues: list[Cue]) -> dict[int, str]:
    """Place a human translation, which has its own timing, onto our passages."""
    out: dict[int, list[str]] = {p.i: [] for p in passages}
    k = 0
    for cue in sorted(cues, key=lambda c: c.start):
        mid = (cue.start + cue.end) / 2
        while k + 1 < len(passages) and mid >= passages[k + 1].start:
            k += 1
        text = speech_only(cue.text)
        if text:
            out[passages[k].i].append(text)
    return {i: clean(" ".join(parts)) for i, parts in out.items() if parts}


def clock(seconds: float) -> str:
    s = int(seconds)
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


_SCRIPTS = (
    ("ja", re.compile(r"[\u3040-\u30FF]")),
    ("ko", re.compile(r"[\uAC00-\uD7AF]")),
    ("zh", re.compile(r"[\u4E00-\u9FFF]")),
    ("ru", re.compile(r"[\u0400-\u04FF]")),
    ("el", re.compile(r"[\u0370-\u03FF]")),
    ("hi", re.compile(r"[\u0900-\u097F]")),
)
_COMMON = {
    "en": "the and to of that is it you this with for was are have",
    "fr": "le la les et est que une dans pour pas vous avec des nous",
    "es": "el los las que una por con para como pero esta es se del",
    "de": "der die das und ist nicht ich ein mit auf wir auch sie es",
    "pt": "que uma não para com mas isso você ele muito são os das em",
    "it": "che non una per con sono della questo anche gli è ma come di",
    "nl": "het een van dat niet met voor zijn ook maar wij naar deze is",
    "tr": "bir ve bu için çok ama daha ne var gibi değil ben o da",
}


def guess_lang(text: str) -> str | None:
    """Name the language of a transcript when neither YouTube nor the provider did."""
    if not text.strip():
        return None
    if arabic_share(text) > 0.5:
        if re.search(r"[ٹڈڑںے]", text):
            return "ur"
        return "fa" if len(re.findall(r"[پچژگ]", text)) > len(text) / 100 else "ar"
    for lang, pattern in _SCRIPTS:
        if len(pattern.findall(text)) > len(text) * 0.2:
            return lang
    seen = set(text.lower().split())
    scores = {lang: len(seen & set(ws.split())) for lang, ws in _COMMON.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] >= 3 else None
