"""Fetching audio: which refusals are worth a second try."""

import sys
from typing import ClassVar

import pytest
import yt_dlp
from zubda import audio
from zubda.audio import AUDIO, AudioFile, ytdlp_options
from zubda.config import Settings
from zubda.errors import SourceError
from zubda.models import Video

REFUSED = "ERROR: unable to download video data: HTTP Error 403: Forbidden"


@pytest.fixture
def youtube(monkeypatch):
    """A stand-in for yt-dlp that fails with each of ``errors`` in turn, then delivers a file."""

    class FakeYoutubeDL:
        errors: ClassVar[list[str]] = []
        formats: ClassVar[list[str]] = []

        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def download(self, _):
            self.formats.append(self.options["format"])
            if self.errors:
                raise yt_dlp.utils.DownloadError(self.errors.pop(0))
            with open(self.options["outtmpl"] % {"ext": "m4a"}, "wb") as f:
                f.write(b"audio")

    FakeYoutubeDL.errors, FakeYoutubeDL.formats = [], []
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(audio, "RETRY_PAUSE", 0)
    return FakeYoutubeDL


@pytest.fixture
def file():
    f = AudioFile(Video(id="x" * 11), Settings(_env_file=None))
    yield f
    f.close()


def test_a_refused_media_link_is_replaced(youtube, file):
    youtube.errors = [REFUSED]
    assert file._download().read_bytes() == b"audio"
    assert len(youtube.formats) == 2


def test_the_last_try_asks_for_another_file(youtube, file):
    youtube.errors = [REFUSED, REFUSED]
    file._download()
    assert youtube.formats[2] != youtube.formats[1]


def test_giving_up_blames_the_audio_download(youtube, file):
    youtube.errors = [REFUSED] * 3
    with pytest.raises(SourceError) as e:
        file._download()
    assert (e.value.code, e.value.domain) == ("BLOCKED", AUDIO)


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("ERROR: Sign in to confirm you're not a bot", "BLOCKED"),
        ("ERROR: HTTP Error 429: Too Many Requests", "BLOCKED"),
        ("ERROR: The read operation timed out", "UPSTREAM"),
    ],
)
def test_other_refusals_are_not_repeated(youtube, file, message, code):
    youtube.errors = [message]
    with pytest.raises(SourceError) as e:
        file._download()
    assert e.value.code == code
    assert len(youtube.formats) == 1


def test_a_failed_try_prints_nothing_and_its_reason_is_plain_text(monkeypatch, capsys):
    """In a terminal, yt-dlp prints every failure and colours the message it raises."""
    monkeypatch.setattr(
        sys.modules["yt_dlp.YoutubeDL"], "supports_terminal_sequences", lambda _: True
    )
    with (
        yt_dlp.YoutubeDL(ytdlp_options(Settings(_env_file=None))) as ydl,
        pytest.raises(yt_dlp.utils.DownloadError) as e,
    ):
        ydl.report_error("HTTP Error 403: Forbidden")
    assert str(e.value) == "ERROR: HTTP Error 403: Forbidden"
    assert capsys.readouterr() == ("", "")
