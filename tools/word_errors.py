"""How accurate are YouTube's automatic captions, and Zubda's speech recognition?

    python tools/word_errors.py lgyPlO5ydSU pQSzrbIet8Q           compare the captions only
    python tools/word_errors.py lgyPlO5ydSU --listen              also transcribe the audio
    python tools/word_errors.py arj7oStGLkU --lang en --listen    the same for English

Takes videos with captions written by people and counts the word error rate (WER) of each
machine text against them. Results are merged into docs/evidence/word_errors.json. Only
counts are stored, never the videos' text.

Read the numbers as upper bounds. Human captions are edited: captioners drop repetitions and
false starts, and some rewrite dialect as standard Arabic. A machine that wrote down exactly
what was said would still not score 0.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from youtube_transcript_api import CouldNotRetrieveTranscript, YouTubeTranscriptApi  # noqa: E402
from zubda.audio import AudioFile  # noqa: E402
from zubda.config import get_settings  # noqa: E402
from zubda.pipeline import Pipeline  # noqa: E402
from zubda.sources import Context, all_sources  # noqa: E402
from zubda.text import speech_only, words  # noqa: E402

OUT = ROOT / "docs" / "evidence" / "word_errors.json"
UMS = {"um", "uh", "uhm", "umm", "ah", "oh", "er", "hmm", "mm"}


@dataclass
class Text:
    """Words, with the second each is said, assuming an even pace within a line."""

    words: list[str]
    times: list[float]
    line_starts: list[int]  # positions of the words that begin a line

    @classmethod
    def of(cls, lines: Iterable[tuple[str, float, float]]) -> Text:
        text = cls([], [], [])
        for line, start, end in lines:
            if found := words(speech_only(line)):
                text.line_starts.append(len(text.words))
                text.words += found
                text.times += np.linspace(start, end, len(found), endpoint=False).tolist()
        return text

    def fluent(self) -> list[str]:
        return [w for w in self.words if w not in UMS]


def align(ref: list[str], hyp: list[str]) -> list[tuple[int | None, int | None]]:
    """Pair the words of two texts with as few differences as possible (edit distance).
    A word that is missing on one side is paired with None."""
    ids = {w: i for i, w in enumerate(dict.fromkeys(ref + hyp))}
    r, h = (np.array([ids[w] for w in side], dtype=np.int32) for side in (ref, hyp))
    small = max(len(r), len(h)) < 2**15  # an hour of speech needs 300 MB this way, not 600
    rows = np.empty((len(r) + 1, len(h) + 1), dtype=np.int16 if small else np.int32)
    rows[0] = np.arange(len(h) + 1)
    steps = np.arange(len(h) + 1)
    for i, w in enumerate(r, start=1):
        best = np.empty(len(h) + 1, dtype=np.int32)
        best[0] = i
        best[1:] = np.minimum(rows[i - 1, :-1] + (h != w), rows[i - 1, 1:] + 1)
        rows[i] = np.minimum.accumulate(best - steps) + steps  # insertions, all at once
    i, j, pairs = len(r), len(h), []
    while i or j:
        here = rows[i, j]
        if i and j and here == rows[i - 1, j - 1] + (r[i - 1] != h[j - 1]):
            i, j = i - 1, j - 1
            pairs.append((i, j))
        elif i and here == rows[i - 1, j] + 1:
            i -= 1
            pairs.append((i, None))
        else:
            j -= 1
            pairs.append((None, j))
    return pairs[::-1]


def errors(ref: list[str], hyp: list[str], pairs: list | None = None) -> dict:
    pairs = pairs or align(ref, hyp)
    missing = sum(j is None for _, j in pairs)
    extra = sum(i is None for i, _ in pairs)
    wrong = sum(ref[i] != hyp[j] for i, j in pairs if i is not None and j is not None)
    wer = round(100 * (wrong + missing + extra) / max(1, len(ref)), 1)
    return {"wer": wer, "words": len(hyp), "wrong": wrong, "missing": missing, "extra": extra}


def compare(human: Text, machine: Text) -> dict:
    """The errors, how many remain when nobody's "um" and "uh" count, and how far the start
    of a machine-made line is from the moment people put its first word at."""
    pairs = align(human.words, machine.words)
    said_at = {
        j: human.times[i]
        for i, j in pairs
        if i is not None and j is not None and human.words[i] == machine.words[j]
    }
    off = [abs(machine.times[j] - said_at[j]) for j in machine.line_starts if j in said_at]
    return errors(human.words, machine.words, pairs) | {
        "wer_without_ums": errors(human.fluent(), machine.fluent())["wer"],
        "seconds_off": {
            "half_within": round(float(np.median(off)), 1),
            "95%_within": round(float(np.percentile(off, 95)), 1),
        },
    }


async def listen(video_id: str) -> tuple[Text, str, float]:
    """The words our on-device route hears, whatever captions exist."""
    settings = get_settings()
    pipe = Pipeline(settings)
    try:
        video = await pipe.youtube.probe(video_id)
        ctx = Context(video, "ar", settings, pipe.http, AudioFile(video, settings))
        began = time.perf_counter()
        try:
            heard = await all_sources()["local"].fetch(ctx)
        finally:
            ctx.audio.close()
        took = time.perf_counter() - began
        return Text.of((c.text, c.start, c.end) for c in heard.cues), heard.detail, round(took, 1)
    finally:
        await pipe.close()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("videos", nargs="+")
    parser.add_argument("--lang", choices=("ar", "en"), default="ar", help="spoken language")
    parser.add_argument("--listen", action="store_true", help="also run speech recognition")
    args = parser.parse_args()

    for video_id in args.videos:
        text = {}
        try:
            for t in YouTubeTranscriptApi().list(video_id):
                if t.language_code[:2] == args.lang:
                    text["automatic" if t.is_generated else "human"] = Text.of(
                        (s.text, s.start, s.start + s.duration) for s in t.fetch()
                    )
                    time.sleep(2)
        except CouldNotRetrieveTranscript as e:
            sys.exit(f"{video_id}: YouTube gave no captions ({type(e).__name__}). Try again later.")
        if "human" not in text:
            sys.exit(f"{video_id}: nobody wrote captions in this language, so nothing to compare.")
        human = text["human"]
        record = {"spoken": args.lang, "human_words": len(human.words)}
        if "automatic" in text:
            record["youtube_automatic"] = compare(human, text["automatic"])
        if args.listen:
            heard, engine, seconds = asyncio.run(listen(video_id))
            record[engine] = compare(human, heard) | {"seconds": seconds}
        saved = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
        saved[video_id] = saved.get(video_id, {}) | record
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(saved, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(video_id, json.dumps(record))


if __name__ == "__main__":
    main()
