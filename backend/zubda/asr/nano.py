"""Cohere Transcribe 2 Nano on a plain CPU.

A 450M-parameter open model (Apache 2.0) with an encoder and a decoder exported to ONNX.
Why it is here: on Arabic it makes far fewer mistakes than Whisper large-v3 while being
small enough for a laptop (figures and our own listening test are in docs/PROVIDERS.md).

The released sherpa-onnx runtime cannot decode this export yet, so this module does the
three missing steps itself: log-mel features, the six-token prompt and a greedy loop.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

REPO = "csukuangfj/sherpa-onnx-cohere-transcribe-2.0-nano-int8"
REVISION = "e8087fbfca7657daa7b26e19b91f4c4ce4f366ac"
FILES = ["cohere-encoder.int8.onnx", "cohere-decoder.int8.onnx", "tokens.txt"]
SIZE_MB = 955
LANGUAGES = frozenset(
    ("ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh")
)

_SR, _FFT, _WIN, _HOP, _MELS = 16_000, 512, 400, 160, 128
_END = 3
_BYTE = re.compile(r"<0x([0-9A-Fa-f]{2})>")


def _mel_filters() -> np.ndarray:
    """Slaney-style mel filterbank, 0-8 kHz (what NeMo-family models are trained on)."""
    step, knee, log_step = 200 / 3, 1000 / (200 / 3), np.log(6.4) / 27

    def to_hz(m):
        return np.where(m >= knee, 1000 * np.exp(log_step * (m - knee)), step * m)

    top = knee + np.log(8000 / 1000) / log_step
    edges = to_hz(np.linspace(0, top, _MELS + 2))
    freqs = np.linspace(0, _SR / 2, _FFT // 2 + 1)
    ramps = edges[:, None] - freqs[None]
    width = np.diff(edges)[:, None]
    bank = np.maximum(0, np.minimum(-ramps[:-2] / width[:-1], ramps[2:] / width[1:]))
    return (bank * (2 / (edges[2:] - edges[:-2]))[:, None]).astype(np.float32)


_BANK = _mel_filters()
_WINDOW = np.zeros(_FFT, np.float32)
_WINDOW[(_FFT - _WIN) // 2 : (_FFT + _WIN) // 2] = np.hanning(_WIN)


def features(x: np.ndarray) -> np.ndarray:
    """(1, 128, frames) log-mel features, normalised per band."""
    x = np.concatenate([x[:1], x[1:] - 0.97 * x[:-1]])
    x = np.pad(x, _FFT // 2)
    frames = np.lib.stride_tricks.sliding_window_view(x, _FFT)[::_HOP] * _WINDOW
    power = np.abs(np.fft.rfft(frames, axis=1)).astype(np.float32) ** 2
    mel = np.log(power @ _BANK.T + 2.0**-24)
    mel = (mel - mel.mean(0)) / (mel.std(0, ddof=1) + 1e-5)
    return mel.T[None].astype(np.float32)


class Nano:
    name = "cohere-transcribe-2.0-nano (int8)"

    def __init__(self, folder: Path, threads: int = 0):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.log_severity_level = 3
        options.intra_op_num_threads = threads

        def load(name: str):
            return ort.InferenceSession(
                str(folder / name), options, providers=["CPUExecutionProvider"]
            )

        self._encoder = load(FILES[0])
        self._decoder = load(FILES[1])
        ids: dict[str, int] = {}
        for line in (folder / FILES[2]).read_text(encoding="utf-8").splitlines():
            token, _, number = line.rpartition(" ")
            ids[token] = int(number)
        self._ids = ids
        self._tokens = {i: t for t, i in ids.items()}
        shape = self._decoder.get_inputs()[1].shape
        self._cache_shape = tuple(d if isinstance(d, int) else 1 for d in shape)

    def transcribe(self, samples: np.ndarray, lang: str) -> str:
        """Text for one segment of up to ~30 s. Longer input should be split first."""
        if len(samples) < _SR // 10:
            return ""
        mel = features(samples)
        cross_k, cross_v = self._encoder.run(None, {"mel": mel})
        prompt = (
            "\u2581",
            "<|startofcontext|>",
            "<|startoftranscript|>",
            "<|pnc|>",
            "<|clean|>",  # leaves out "uh" and repeated words
            f"<|{lang}|>",
        )
        tokens = np.array([[self._ids[t] for t in prompt]], np.int64)
        k = np.zeros(self._cache_shape, np.float32)
        v = np.zeros(self._cache_shape, np.float32)
        out: list[int] = []
        offset = 0
        # No one speaks faster than ~12 tokens a second; beyond that the decoder is stuck.
        for _ in range(max(32, int(mel.shape[2] / 100 * 12))):
            logits, k, v = self._decoder.run(
                None,
                {
                    "tokens": tokens,
                    "in_n_layer_self_k_cache": k,
                    "in_n_layer_self_v_cache": v,
                    "n_layer_cross_k": cross_k,
                    "n_layer_cross_v": cross_v,
                    "offset": np.array(offset, np.int64),
                },
            )
            offset += tokens.shape[1]
            best = int(logits[0, -1].argmax())
            if best == _END:
                break
            out.append(best)
            tokens = np.array([[best]], np.int64)
        return self._text(out)

    def _text(self, ids: list[int]) -> str:
        pieces = (self._tokens[i] for i in ids)
        text = "".join(p for p in pieces if not (p.startswith("<|") and p.endswith("|>")))
        raw, last = bytearray(), 0
        for m in _BYTE.finditer(text):  # rare characters arrive as single UTF-8 bytes
            raw += text[last : m.start()].encode() + bytes([int(m.group(1), 16)])
            last = m.end()
        raw += text[last:].encode()
        return raw.decode("utf-8", "replace").replace("\u2581", " ").strip()
