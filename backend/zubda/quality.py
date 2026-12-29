"""Decides whether text that came back from a route is a real transcript.

This gate is what stops the pipeline from summarising music, silence or a speech model's
hallucinations. It runs on every route's output, before anything is translated.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .models import Cue, Transcript
from .text import arabic_share, base_lang, fold, speech_only, words

#: Phrases speech models are known to emit over silence or music, learned from subtitle
#: credits in their training data. Only dropped when they are the *entire* segment.
PHANTOMS = {
    fold(p)
    for p in (
        "Thank you.",
        "Thanks for watching!",
        "Thank you for watching.",
        "Please subscribe to my channel.",
        "Subtitles by the Amara.org community",
        "you",
        "Bye.",
        "ترجمة نانسي قنقر",
        "اشتركوا في القناة",
        "شكرا للمشاهدة",
        "شكرا لكم على المشاهدة",
        "لا تنسوا الاشتراك في القناة",
    )
}

MIN_WORDS = 12


@dataclass
class Verdict:
    ok: bool
    reason: str = ""
    speechless: bool = False
    flags: list[str] = field(default_factory=list)


def drop_phantoms(cues: list[Cue]) -> list[Cue]:
    """Remove hallucinated credits and collapse a line repeated many times in a row."""
    out: list[Cue] = []
    run = 0
    for cue in cues:
        key = fold(speech_only(cue.text))
        if not key or key in PHANTOMS:
            continue
        run = run + 1 if out and fold(out[-1].text) == key else 0
        if run >= 2:
            continue
        out.append(cue)
    return out


def looped(tokens: list[str]) -> bool:
    """True when a few phrases make up most of the text, the signature of a stuck decoder."""
    if len(tokens) < 60:
        return False
    grams = Counter(tuple(tokens[i : i + 4]) for i in range(len(tokens) - 3))
    top = sum(n for _, n in grams.most_common(3))
    return top / (len(tokens) - 3) > 0.35


def judge(t: Transcript, duration: float) -> Verdict:
    text = " ".join(speech_only(c.text) for c in t.cues)
    tokens = words(text)
    minutes = max(duration, t.cues[-1].end if t.cues else 0, 1) / 60
    wpm = len(tokens) / minutes

    if len(tokens) < MIN_WORDS and (minutes > 0.5 or len(tokens) < 3):
        return Verdict(False, f"only {len(tokens)} words in {minutes:.1f} min", speechless=True)
    # Real speech is 100-180 wpm. Under 5 across a whole video is stray noise or lyrics.
    if minutes > 2 and wpm < 5:
        return Verdict(False, f"{wpm:.1f} words per minute", speechless=True)
    if looped(tokens):
        return Verdict(False, "the same phrase repeats through most of the text")

    flags = []
    if base_lang(t.lang) == "ar" and arabic_share(text) < 0.5:
        return Verdict(False, "labelled Arabic but mostly not in Arabic script")
    if base_lang(t.lang) == "en" and arabic_share(text) > 0.5:
        return Verdict(False, "labelled English but mostly in Arabic script")
    if t.auto and base_lang(t.lang) == "ar":
        flags.append("arabic_auto")
    elif t.auto:
        flags.append("auto")
    if wpm < 40:
        flags.append("sparse")
    if duration > 120 and t.cues[-1].end < duration * 0.6:
        flags.append("ends_early")
    return Verdict(True, flags=flags)
