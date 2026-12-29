"""Arabic-English translation on this machine (OPUS-MT, run by CTranslate2).

Used when no language model is configured, or for lines one failed to translate. It covers
only the brief's two languages, and it translates sentence by sentence without context.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from pathlib import Path

from .. import local
from ..text import clean, phrases, smooth
from ..wordlists import STOP_WORDS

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
_MAX_WORDS = 24
_BATCH = 24
_COMMON = frozenset(STOP_WORDS.split())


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

    def __call__(self, texts: list[str]) -> list[str]:
        batch = [[*self._prefix, *self._encode.encode(t, out_type=str), "</s>"] for t in texts]
        found = self._engine.translate_batch(
            batch,
            beam_size=2,
            max_batch_size=1024,
            batch_type="tokens",
            max_decoding_length=320,
            repetition_penalty=1.1,
            no_repeat_ngram_size=5,
            disable_unk=True,  # else foreign names come out as "⁇ ndrej"
        )
        spoken = (self._decode.decode(r.hypotheses[0]) for r in found)
        return [re.sub(r"\s+(?=[،؛؟,;:.!?])", "", clean(t)) for t in spoken]


def without_strays(said: str, line: str) -> str:
    """Latin words in an Arabic line should be names the speaker used. Now and then the
    model invents others ("Meme it") or leaves an "it" untranslated; those are taken out."""
    names = set(re.findall(r"[a-z]+", said.lower())) - _COMMON
    kept = re.sub(r"[A-Za-z]+", lambda m: m[0] if m[0].lower() in names else "", line)
    return line if kept == line else re.sub(r"\s+", " ", kept).strip()


def translate(
    texts: list[str],
    source: str,
    target: str,
    on_done: Callable[[int, str], None] = lambda *_: None,
    stopped: Callable[[], bool] = lambda: False,
    threads: int = 0,
) -> list[str]:
    """Translate each text. Blocking: call it from a worker thread."""
    engine = local.slot.get(
        f"mt-{source}-{target}",
        lambda: _Translator(source, target, threads or min(8, os.cpu_count() or 4)),
    )
    # Ums and stutters send a sentence-level model astray, and so do very long runs of words.
    split = [phrases(smooth(t, source), _MAX_WORDS) for t in texts]
    flat = [(i, piece) for i, parts in enumerate(split) for piece in parts]
    waiting = [len(parts) for parts in split]
    done: list[list[str]] = [[] for _ in texts]
    for k in range(0, len(flat), _BATCH):
        if stopped():
            break
        batch = flat[k : k + _BATCH]
        for (i, said), text in zip(batch, engine([p for _, p in batch]), strict=True):
            done[i].append(without_strays(said, text) if target == "ar" else text)
            waiting[i] -= 1
            if waiting[i] == 0:
                on_done(i, " ".join(done[i]))
    return [" ".join(parts) for parts in done]
