"""Shared fakes. No test here touches the network unless it is marked ``live``."""

from __future__ import annotations

import socket

import pytest
from zubda.config import Settings
from zubda.costs import Usage
from zubda.errors import LLMError
from zubda.llm import LLM, Reply
from zubda.models import CaptionTrack, Cue, Transcript, Video
from zubda.sources import Source
from zubda.store import Store

ENGLISH = (
    "Welcome back to the garden. Today we plant tomatoes from seed. "
    "Tomatoes need at least six hours of sun every day. "
    "Water the roots, never the leaves, because wet leaves invite disease. "
    "Good soil matters more than fertiliser. "
    "Mix compost into the bed two weeks before planting. "
    "Space the plants fifty centimetres apart so air can move between them. "
    "Pinch out the side shoots once a week. "
    "The first fruit appears about seventy days after planting. "
    "Pick tomatoes when they are fully red and come off easily."
)
ARABIC = (
    "أهلا بكم في الحديقة. اليوم نزرع الطماطم من البذور. "
    "تحتاج الطماطم إلى ست ساعات من الشمس كل يوم. "
    "اسقوا الجذور ولا تسقوا الأوراق لأن الأوراق المبللة تجلب المرض. "
    "التربة الجيدة أهم من السماد. "
    "اخلطوا السماد العضوي في التربة قبل الزراعة بأسبوعين. "
    "اتركوا مسافة خمسين سنتيمترا بين النباتات حتى يتحرك الهواء."
)


def cues_from(text: str, seconds: float = 6.0) -> list[Cue]:
    parts = [s.strip() + "." for s in text.split(".") if s.strip()]
    return [Cue(start=i * seconds, end=(i + 1) * seconds, text=p) for i, p in enumerate(parts)]


def make_video(**kw) -> Video:
    base = {
        "id": "abcdefghijk",
        "title": "Growing tomatoes",
        "channel": "Garden",
        "duration": 60.0,
        "spoken": "en",
        "tracks": [CaptionTrack(lang="en", auto=True)],
    }
    return Video(**(base | kw))


def make_transcript(text: str = ENGLISH, lang: str = "en", **kw) -> Transcript:
    base = {"lang": lang, "origin": "captions", "route": "fake", "cues": cues_from(text)}
    return Transcript(**(base | kw))


class FakeSource(Source):
    """A route that returns, or raises, whatever the test asks for."""

    def __init__(self, id: str, result, *, origin="captions", domain=None, **kw):
        self.id = id
        self.label = id.title()
        self.origin = origin
        self.domain = domain or id
        self.reads_captions = kw.get("reads_captions", origin == "captions")
        self.needs_audio = origin == "speech_recognition"
        self.key = kw.get("key")
        self.limit = kw.get("limit", 5.0)
        self.result = result
        self.calls = 0

    def timeout(self, video):
        return self.limit

    async def fetch(self, ctx):
        self.calls += 1
        result = self.result
        if callable(result):
            result = await result(ctx)
        if isinstance(result, BaseException):
            raise result
        return result.model_copy(deep=True)


class FakeLLM(LLM):
    """Answers each request with ``answer(task, user, schema)``."""

    id = "fake"
    label = "Fake"

    def __init__(self, answer, *, context=1_000_000, down=None):
        super().__init__(Settings(_env_file=None))
        self.answer = answer
        self.down = down
        self._context = context
        self.asked: list[tuple[str, str]] = []
        self.systems: list[str] = []

    @property
    def context_chars(self):
        return self._context

    def ready(self):
        return self.down

    def model(self, task):
        return "claude-opus-5-6"

    async def ask(self, task, system, user, schema):
        self.asked.append((task, user))
        self.systems.append(system)
        data = self.answer(task, user, schema)
        if isinstance(data, LLMError):
            raise data
        return Reply(schema.model_validate(data), Usage(1000, 200), "claude-opus-5-6")


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, data_dir=tmp_path)


@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.close()


@pytest.fixture
def naps(monkeypatch):
    """How long the code chose to wait, without the waiting."""
    slept = []

    async def nap(seconds):
        slept.append(seconds)

    monkeypatch.setattr("zubda.hosted.asyncio.sleep", nap)
    return slept


@pytest.fixture(autouse=True)
def no_network(request, monkeypatch):
    """A mock that silently misses must fail the test, not call the real service."""
    if request.node.get_closest_marker("live"):
        return
    real = socket.getaddrinfo

    def only_this_machine(host, *args, **kw):
        if host not in (None, "localhost", "127.0.0.1", "::1"):
            raise AssertionError(f"a test tried to reach {host}")
        return real(host, *args, **kw)

    monkeypatch.setattr(socket, "getaddrinfo", only_this_machine)


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    """The developer's own keys must never leak into a test run."""
    for name in ("ANTHROPIC", "GROQ", "GEMINI", "GOOGLE", "COHERE", "CO", "SUPADATA"):
        monkeypatch.delenv(f"{name}_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
