"""Fetch a video's audio, find where people speak, and cut it into usable pieces.

The file lives only for the duration of a run: it is never cached, exported or served.
Read "Getting the audio" in docs/ARCHITECTURE.md before using this path in production.
"""

from __future__ import annotations

import asyncio
import importlib.util
import io
import logging
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from .config import Settings
from .errors import SourceError
from .models import Video

log = logging.getLogger("zubda.audio")

SR = 16_000
RETRY_PAUSE = 1.5
Span = tuple[int, int]  # sample offsets

#: Failure domain of the audio download, which every speech route depends on.
AUDIO = "youtube-audio"

#: One entry per try. Speech needs little bandwidth, so small files come first. yt-dlp ranks
#: the original language above dubs.
FORMATS = ("ba[abr<=72]/ba/worst[acodec!=none]",) * 2 + ("ba/worst[acodec!=none]",)


class _Quiet:
    """Takes the messages yt-dlp would print. It prints every failed try as an error, even one
    we are about to repeat, and then raises the same message for us to handle."""

    def debug(self, message: str) -> None:
        log.debug("yt-dlp: %s", message)

    warning = error = debug


def ytdlp_options(settings: Settings) -> dict:
    """Options shared by both yt-dlp routes.

    yt-dlp needs a JavaScript runtime to read YouTube's player. ``pip install deno`` puts
    one inside the virtual environment; a system Deno or Node 22+ works as well.
    """
    runtimes: dict[str, dict] = {"deno": {}, "node": {}}
    if importlib.util.find_spec("deno"):
        import deno

        runtimes["deno"] = {"path": deno.find_deno_bin()}
    options = {
        "quiet": True,
        "noprogress": True,
        "logger": _Quiet(),
        "color": "never",  # colour codes would end up in the reason shown for a failed route
        "noplaylist": True,
        "socket_timeout": 20,
        "retries": 2,
        "js_runtimes": runtimes,
    }
    if settings.youtube_proxy:
        options["proxy"] = settings.youtube_proxy
    return options


class AudioFile:
    """A video's audio, downloaded on first use and shared by every speech route."""

    def __init__(self, video: Video, settings: Settings):
        self.video = video
        self.settings = settings
        self._dir: Path | None = None
        self._samples: np.ndarray | None = None
        self._speech: list[Span] | None = None
        self._lock = asyncio.Lock()

    async def samples(self, note: Callable[[float | None, str], None]) -> np.ndarray:
        """16 kHz mono samples, memory-mapped so a 4-hour video does not need 1 GB of RAM."""
        async with self._lock:
            if self._samples is None:
                note(None, "Fetching the audio")
                path = await asyncio.to_thread(self._download)
                note(None, "Reading the audio")
                self._samples = await asyncio.to_thread(decode, path, path.with_suffix(".s16"))
                path.unlink(missing_ok=True)
            return self._samples

    async def speech(self, note: Callable[[float | None, str], None]) -> list[Span]:
        samples = await self.samples(note)
        async with self._lock:
            if self._speech is None:
                note(None, "Finding where people speak")
                self._speech = await asyncio.to_thread(find_speech, samples)
            return self._speech

    def _download(self) -> Path:
        import yt_dlp

        self._dir = Path(tempfile.mkdtemp(prefix="zubda-"))
        options = ytdlp_options(self.settings) | {"outtmpl": str(self._dir / "audio.%(ext)s")}
        for tries_left, formats in zip(reversed(range(len(FORMATS))), FORMATS, strict=True):
            try:
                with yt_dlp.YoutubeDL(options | {"format": formats}) as ydl:
                    ydl.download([self.video.url])
                break
            except yt_dlp.utils.YoutubeDLError as e:
                text = str(e)
                # Now and then YouTube refuses a media link it has only just issued, and a new
                # link works. A bot check or a rate limit does not go away by asking again.
                if "403" in text and tries_left:
                    log.info("%s: media link refused, asking for a new one", self.video.id)
                    time.sleep(RETRY_PAUSE)
                    continue
                blocked = "not a bot" in text or "429" in text or "403" in text
                code = "BLOCKED" if blocked else "UPSTREAM"
                raise SourceError(code, _short(text), domain=AUDIO) from e
        files = list(self._dir.glob("audio.*"))
        if not files:
            raise SourceError("UPSTREAM", "no audio file was produced", domain=AUDIO)
        return files[0]

    def close(self) -> None:
        self._speech = None
        if isinstance(self._samples, np.memmap):
            self._samples._mmap.close()  # Windows can't delete a mapped file
        self._samples = None
        if self._dir:
            shutil.rmtree(self._dir, ignore_errors=True)
            self._dir = None


def _short(message: str) -> str:
    return message.replace("ERROR: ", "").split(";")[0].strip()[:160]


def decode(src: Path, dst: Path) -> np.ndarray:
    """Any container to 16-bit mono at 16 kHz, streamed to disk. PyAV bundles FFmpeg."""
    import av

    try:
        with av.open(str(src)) as box, dst.open("wb") as out:
            to_mono = av.AudioResampler(format="s16", layout="mono", rate=SR)
            for frame in box.decode(box.streams.audio[0]):
                for part in to_mono.resample(frame):
                    out.write(part.to_ndarray().tobytes())
            for part in to_mono.resample(None):
                out.write(part.to_ndarray().tobytes())
    except (av.FFmpegError, IndexError) as e:
        why = f"audio could not be decoded: {type(e).__name__}"
        raise SourceError("UPSTREAM", why, domain=AUDIO) from e
    if dst.stat().st_size < SR // 5:
        raise SourceError("UPSTREAM", "the audio track is empty", domain=AUDIO)
    return np.memmap(dst, dtype=np.int16, mode="r")


def as_float(samples: np.ndarray) -> np.ndarray:
    return np.asarray(samples, dtype=np.float32) / 32768.0


def quiet_cut(samples: np.ndarray, around: int, radius: int = 10 * SR) -> int:
    """The quietest instant near ``around``: a place to cut without splitting a word."""
    lo, hi = max(0, around - radius), min(len(samples), around + radius)
    window = SR // 5
    if hi - lo < 2 * window:
        return min(around, len(samples))
    x = as_float(samples[lo:hi])
    n = len(x) // window
    energy = (x[: n * window].reshape(n, window) ** 2).mean(axis=1)
    return lo + int(energy.argmin()) * window + window // 2


def chunks(samples: np.ndarray, seconds: int) -> list[Span]:
    """Cut long audio into pieces of roughly ``seconds``, always at a quiet moment."""
    size, out, start = seconds * SR, [], 0
    while len(samples) - start > size * 1.25:
        cut = quiet_cut(samples, start + size)
        out.append((start, cut))
        start = cut
    out.append((start, len(samples)))
    return out


def find_speech(samples: np.ndarray) -> list[Span]:
    """Voice activity detection (Silero). Free, local, and about 300x real time."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    options = VadOptions(
        min_silence_duration_ms=350,
        min_speech_duration_ms=250,
        speech_pad_ms=120,
        max_speech_duration_s=24,
    )
    spans = []
    for lo, hi in chunks(samples, 600):
        for s in get_speech_timestamps(as_float(samples[lo:hi]), options):
            spans.append((lo + s["start"], lo + s["end"]))
    return spans


def group(spans: list[Span], longest: float = 20.0, gap: float = 1.2) -> list[Span]:
    """Join neighbouring speech into segments long enough to give the model context."""
    out: list[Span] = []
    for start, end in spans:
        if out and end - out[-1][0] <= longest * SR and start - out[-1][1] < gap * SR:
            out[-1] = (out[-1][0], end)
        else:
            out.append((start, end))
    return out


def encode_ogg(samples: np.ndarray, bitrate: int = 24_000) -> bytes:
    """Opus at 24 kbit/s: 10 minutes of speech in under 2 MB, well inside upload limits."""
    import av

    buf = io.BytesIO()
    with av.open(buf, "w", format="ogg") as box:
        stream = box.add_stream("libopus", rate=SR, layout="mono")
        stream.bit_rate = bitrate
        step = SR
        for i in range(0, len(samples), step):
            block = np.ascontiguousarray(samples[i : i + step]).reshape(1, -1)
            frame = av.AudioFrame.from_ndarray(block, format="s16", layout="mono")
            frame.sample_rate, frame.pts = SR, i
            box.mux(stream.encode(frame))
        box.mux(stream.encode(None))
    return buf.getvalue()
