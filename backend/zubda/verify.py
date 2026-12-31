"""Checks a model's claims against the transcript.

The rule: a language model may choose and phrase key points, but it never supplies facts we
can look up ourselves. It must quote the words that support each point. We find that quote
in the transcript, take the timestamp from there, and drop the point if it isn't there.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from .models import Cue, Passage
from .text import fold
from .wordlists import BIG, TENS, UNITS

MIN_QUOTE_WORDS = 3
CLOSE = 0.82


def locate(quote: str, cited: int, passages: list[Passage]) -> tuple[int, str] | None:
    """Find a quote. Returns (passage index, "exact" | "close"), or ``None`` if it isn't there.

    Looks in the cited passage first, then its neighbours, then everywhere, because models
    often quote correctly but miscount the passage number.
    """
    needle = fold(quote)
    if len(needle.split()) < MIN_QUOTE_WORDS:
        return None
    order = sorted(range(len(passages)), key=lambda i: abs(i - cited))
    folded = [fold(p.text) for p in passages]
    for i in order:
        if needle in folded[i]:
            return i, "exact"
    for i in order:  # the quote may run across the boundary between two passages
        if i + 1 < len(passages) and needle in f"{folded[i]} {folded[i + 1]}":
            return i, "exact"
    # Tolerate small spelling differences, but only near the citation: a loose match found
    # anywhere in an hour of speech proves nothing.
    best, where = 0.0, -1
    for i in order[:5]:
        score, _, _ = _closest(needle, folded[i].split(), len(needle.split()))
        if score > best:
            best, where = score, i
    return (where, "close") if best >= CLOSE else None


def as_said(quote: str, index: int, passages: list[Passage]) -> str:
    """The speaker's own words for a quote found at ``index``. A model may change a word
    ending as it copies; what is shown as a quote has to be what was said."""
    text = " ".join(p.text for p in passages[index : index + 2])
    spoken = [w for w in text.split() if fold(w)]
    _, a, b = _closest(fold(quote), [fold(w) for w in spoken], len(quote.split()))
    return " ".join(spoken[a:b]).strip(" ,،;؛:")


def _closest(needle: str, said: list[str], size: int) -> tuple[float, int, int]:
    """The run of about ``size`` words most like ``needle``: (likeness, start, end)."""
    best = (0.0, 0, 0)
    for n in (size, size + 1, max(1, size - 1)):
        for i in range(max(1, len(said) - n + 1)):
            matcher = SequenceMatcher(None, needle, " ".join(said[i : i + n]), autojunk=False)
            if matcher.real_quick_ratio() > best[0] and matcher.quick_ratio() > best[0]:
                best = max(best, (matcher.ratio(), i, i + n), key=lambda found: found[0])
    return best


def moment(quote: str, passage: Passage, cues: list[Cue]) -> float:
    """The start of the caption where the quote begins, more precise than its passage."""
    inside = [c for c in cues if passage.start - 0.05 <= c.start < passage.end]
    needle = fold(quote)
    text, starts = "", []
    for cue in inside:
        starts.append((len(text), cue.start))
        text += fold(cue.text) + " "
    at = text.find(needle)
    if at < 0:
        return passage.start
    return max((s for offset, s in starts if offset <= at), default=passage.start)


_WORD_VALUES = {fold(w): str(i) for ws in UNITS for i, w in enumerate(ws.split())}
_WORD_VALUES |= {fold(w): str(20 + 10 * i) for ws in TENS for i, w in enumerate(ws.split())}
_WORD_VALUES |= {fold(w): value for w, value in BIG.items()}
#: A number of its own. The 2 in "CO2" belongs to a name.
_NUMBER = re.compile(r"(?<![A-Za-z\d])(?<!\d\.)\d+(?:\.\d+)?")


def missing_numbers(claim: str, source: str) -> list[str]:
    """Numbers stated in a summary that the transcript never says, in digits or in words."""
    spoken = fold(source)
    said = set(re.findall(r"\d+", spoken)) | {
        _WORD_VALUES[w] for w in spoken.split() if w in _WORD_VALUES
    }
    out = []
    for number in dict.fromkeys(_NUMBER.findall(_digits(claim))):
        parts = number.split(".")
        # "75" is fine if someone said "seventy ... five".
        composed = len(number) == 2 and number[0] + "0" in said and number[1] in said
        if not all(p in said for p in parts) and not composed:
            out.append(number)
    return out


def _digits(text: str) -> str:
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return re.sub(r"(?<=\d)[,٬](?=\d{3})", "", text)
