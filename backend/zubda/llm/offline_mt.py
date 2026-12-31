"""Arabic-English translation on this machine (OPUS-MT, run by CTranslate2).

Used when no language model is configured, or for lines one failed to translate. It covers
only the brief's two languages, and it translates sentence by sentence without context.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from .. import local
from ..text import clean, phrases, sentences, smooth
from ..wordlists import NOT, OTHER_NOT, STOP_WORDS

#: pair -> (converted model, revision, original model with the tokenizer, revision)
MODELS = {
    ("en", "ar"): (
        "ai-path/opus-mt-tc-big-en-ar-ct2",
        "23362640d4d30b63f4a7c8ea6d403896b6c5c135",
        "Helsinki-NLP/opus-mt-tc-big-en-ar",
        "53f066fc65e67359551bc4c62e2e0b62fe727f2e",
    ),
    ("ar", "en"): (
        "ai-path/opus-mt-tc-big-ar-en-ct2",
        "787b4410734b7e9b21ef27b9011e37b09c0b00c6",
        "Helsinki-NLP/opus-mt-tc-big-ar-en",
        "8f4f4178db371474eaead293ec8afc2946034b94",
    ),
}
WEIGHTS = ["config.json", "model.bin", "*vocabulary*"]
TOKENIZER = ["source.spm", "target.spm"]
SIZE_MB = 485
NAME = "OPUS-MT (on this device)"
#: Longer sentences are cut. We compared 98 both ways: up to this length they read better whole,
#: but of twelve longer Arabic ones three lost more than half of what was said.
_MAX_WORDS = 40
_BATCH = 24
_COMMON = frozenset(STOP_WORDS.split())
#: A wider search is slower and reads better. For a transcript; for a summary, or a phrase the
#: model was unsure of; for one it was lost in.
_NARROW, _WIDE, _WIDEST = 2, 5, 10
_SHORT = 50  # phrases
#: How sure the model was of a phrase. In nine of our test videos, 42 of 1,546 phrases came out
#: below the first mark, and saying them together with a neighbour mostly helped. A phrase that
#: stays below the second mark has lost touch with the text: one about a candle's cup became a
#: line on who had narrated something from whom. Such a text is left untranslated.
_UNSURE = -1.0
_LOST = -1.3
#: The model doesn't know the Gulf word for "not": it gave 14 of 16 everyday sentences the
#: opposite meaning. With the standard word all 16 kept theirs. "Mo Salah" is a name.
_GULF_NOT = re.compile(r"(?<!\w)([وف]?)(?:مو|مب|موب|مهب|مهوب)(?!\w|\s+صلاح)")
#: "No matter" and "no doubt", and in Arabic "must", "especially", "surely", "all right",
#: "namely", "right?" and "still".
_NOT_A_NOT = r"(?:matter|doubt|بد|سيما|شك|بأس|وه[وي]|كده|[يت]?زال\w*)(?!\w)"
_NOT = {
    lang: re.compile(rf"(?<!\w)(?:{'|'.join(found.split())})(?!\w|\s+{_NOT_A_NOT})|n['’]t\b", re.I)
    for lang, found in NOT.items()
}
_SOME_NOT = {
    lang: re.compile(
        rf"(?<!\w)[وف]?[أا]?(?:{'|'.join([*NOT[lang].split(), *found.split()])})(?!\w)|n['’]t\b",
        re.I,
    )
    for lang, found in OTHER_NOT.items()
}


class Phrase(NamedTuple):
    said: str
    text: str
    sure: float  # the model's own view: the mean log-probability of the words it chose


def supports(source: str, target: str) -> bool:
    return (source, target) in MODELS


def is_downloaded(source: str, target: str) -> bool:
    repo, rev, _, _ = MODELS[(source, target)]
    return local.is_downloaded(repo, rev, ["model.bin"])


class _Translator:
    def __init__(self, source: str, target: str, threads: int):
        import ctranslate2
        import sentencepiece

        weights, w_rev, tokenizer, t_rev = MODELS[(source, target)]
        folder = local.download(weights, w_rev, WEIGHTS)
        pieces = Path(local.download(tokenizer, t_rev, TOKENIZER))
        self._engine = ctranslate2.Translator(
            str(folder), device="cpu", compute_type="int8", intra_threads=threads
        )
        self._encode = sentencepiece.SentencePieceProcessor(str(pieces / "source.spm"))
        self._decode = sentencepiece.SentencePieceProcessor(str(pieces / "target.spm"))
        self._prefix = [">>ara<<"] if target == "ar" else []
        self._pair = (source, target)

    def __call__(self, texts: list[str], beam: int) -> list[Phrase]:
        batch = [[*self._prefix, *self._encode.encode(t, out_type=str), "</s>"] for t in texts]
        found = self._engine.translate_batch(
            batch,
            beam_size=beam,
            num_hypotheses=beam,
            max_batch_size=1024,
            batch_type="tokens",
            max_decoding_length=320,
            repetition_penalty=1.1,
            no_repeat_ngram_size=5,
            disable_unk=True,  # else foreign names come out as "⁇ ndrej"
            return_scores=True,
        )
        return [
            _chosen([Phrase(t, self._line(h), s) for h, s in zip(*r, strict=True)], *self._pair)
            for t, r in zip(texts, ((f.hypotheses, f.scores) for f in found), strict=True)
        ]

    def _line(self, pieces: list[str]) -> str:
        return re.sub(r"\s+(?=[،؛؟,;:.!?])", "", clean(self._decode.decode(pieces)))


def _chosen(answers: list[Phrase], source: str, target: str) -> Phrase:
    """The model's first choice, or the first that keeps every "not": without it a line says the
    opposite, and the model is no less sure of it."""
    needed = sum(bool(_NOT[source].search(s)) for s in sentences(answers[0].said))
    for answer in answers:
        if len(_SOME_NOT[target].findall(answer.text)) >= needed:
            return answer
    return answers[0]._replace(sure=_LOST)


def without_strays(said: str, line: str) -> str:
    """Latin words in an Arabic line should be names the speaker used. Now and then the
    model invents others ("Meme it") or leaves an "it" untranslated; those are taken out."""
    names = set(re.findall(r"[a-z]+", said.lower())) - _COMMON
    kept = re.sub(r"[A-Za-z]+", lambda m: m[0] if m[0].lower() in names else "", line)
    return line if kept == line else re.sub(r"\s+", " ", kept).strip()


def _settled(phrases: list[Phrase], engine: Callable) -> list[Phrase]:
    """Try an unsure phrase again with a wider search: alone, and together with the one before or
    after it. A few more words often give the model the sense that it missed."""
    k = 0
    while k < len(phrases):
        unsure = phrases[k]
        if unsure.sure < _UNSURE:
            spans = [(a, b) for a, b in ((k, k + 1), (k - 1, k + 1), (k, k + 2)) if a >= 0]
            spans = [(a, b) for a, b in spans if b <= len(phrases)]
            beam = _WIDE if unsure.sure > _LOST else _WIDEST
            again = engine([" ".join(p.said for p in phrases[a:b]) for a, b in spans], beam)
            tried = [(unsure, k, k + 1)]
            for found, (a, b) in zip(again, spans, strict=True):
                beside = sum(len(p.text) for p in phrases[a:b] if p is not unsure)
                # Not if it only sounds surer because it left something out.
                if len(found.text) > beside + 0.45 * len(unsure.said):
                    tried.append((found, a, b))
            best, a, b = max(tried, key=lambda t: t[0].sure)
            phrases = [*phrases[:a], best, *phrases[b:]]
            k = a
        k += 1
    return phrases


def translate(
    texts: list[str],
    source: str,
    target: str,
    on_done: Callable[[int, str], None],
    stopped: Callable[[], bool] = lambda: False,
    threads: int = 0,
) -> None:
    """Translate each text and hand it to ``on_done``, unless the model lost the sense of it.

    Blocking: call it from a worker thread.
    """
    engine = local.slot.get(
        f"mt-{source}-{target}",
        lambda: _Translator(source, target, threads or min(8, os.cpu_count() or 4)),
    )
    # Ums and stutters send a sentence-level model astray, and so do very long runs of words.
    split = [phrases(_GULF_NOT.sub(r"\1ليس", smooth(t, source)), _MAX_WORDS) for t in texts]
    flat = [(i, piece) for i, parts in enumerate(split) for piece in parts]
    beam = _WIDE if len(flat) <= _SHORT else _NARROW
    waiting = [len(parts) for parts in split]
    done: list[list[Phrase]] = [[] for _ in texts]
    for k in range(0, len(flat), _BATCH):
        if stopped():
            break
        batch = flat[k : k + _BATCH]
        for (i, _), phrase in zip(batch, engine([p for _, p in batch], beam), strict=True):
            done[i].append(phrase)
            waiting[i] -= 1
            if waiting[i]:
                continue
            settled = _settled(done[i], engine)
            if all(p.sure > _LOST for p in settled):
                tidy = without_strays if target == "ar" else lambda _, line: line
                on_done(i, " ".join(tidy(p.said, p.text) for p in settled))
