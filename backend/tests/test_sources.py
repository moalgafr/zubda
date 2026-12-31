import asyncio
import itertools
import json
import time

import httpx
import numpy as np
import pytest
import respx
from conftest import make_transcript, make_video
from zubda import local
from zubda.audio import SR, AudioFile, chunks, encode_ogg, group, quiet_cut
from zubda.errors import SourceError, VideoError
from zubda.models import CaptionTrack
from zubda.sources import Context
from zubda.sources.captions import choose, human_target, parse_json3
from zubda.sources.gemini_url import GeminiUrl, read_interaction, seconds
from zubda.sources.hosted_asr import CohereASR, GroqASR
from zubda.sources.local_asr import Countdown, LocalASR
from zubda.sources.supadata import URL as SUPADATA
from zubda.sources.supadata import Supadata
from zubda.store import Pieces


def tracks(*spec):
    return [CaptionTrack(lang=s.rstrip("*"), auto=s.endswith("*")) for s in spec]


def pick(spec, target="en", **video):
    t = choose(tracks(*spec), make_video(**video), target)
    return t and t.lang + ("*" if t.auto else "")


def test_human_captions_in_the_spoken_language_win():
    assert pick(["fr", "en*", "en-US"], spoken="en") == "en-US"


def test_auto_captions_of_the_original_audio_beat_those_of_a_dub():
    assert pick(["ar*", "bn*", "en*", "hi*"], target="ar", spoken="en") == "en*"


def test_arabic_title_settles_an_ambiguous_language():
    assert pick(["en", "ar"], spoken=None, title="كيف تتعلم البرمجة") == "ar"


def test_no_tracks():
    assert choose([], make_video(), "en") is None


def test_human_translation_is_preferred_over_machine_translation():
    all_ = tracks("en", "ar", "fr")
    assert human_target(all_, all_[0], "ar").lang == "ar"
    assert human_target(tracks("en", "ar*"), all_[0], "ar") is None
    assert human_target(all_, all_[0], "en") is None


def test_json3_drops_scroll_events_and_trims_overlap():
    body = {
        "events": [
            {"tStartMs": 0, "dDurationMs": 5000, "segs": [{"utf8": "hello "}, {"utf8": "there"}]},
            {"tStartMs": 2000, "dDurationMs": 100, "aAppend": 1, "segs": [{"utf8": "\n"}]},
            {"tStartMs": 2500, "dDurationMs": 4000, "segs": [{"utf8": "general"}]},
            {"tStartMs": 9000},
        ]
    }
    cues = parse_json3(json.dumps(body))
    assert [(c.start, c.end, c.text) for c in cues] == [
        (0, 2.5, "hello there"),
        (2.5, 6.5, "general"),
    ]


def test_empty_caption_file_means_blocked():
    with pytest.raises(SourceError) as e:
        parse_json3("")
    assert e.value.code == "BLOCKED"


# --- Supadata -------------------------------------------------------------------------


@pytest.fixture
async def ctx(settings):
    from pydantic import SecretStr

    for name in ("supadata", "cohere", "groq", "gemini"):
        setattr(settings, f"{name}_api_key", SecretStr("test-value"))
    async with httpx.AsyncClient() as http:
        video = make_video()
        yield Context(
            video=video, target="ar", settings=settings, http=http, audio=AudioFile(video, settings)
        )


CONTENT = {
    "lang": "en",
    "content": [{"text": "hi there", "offset": 1500, "duration": 2000, "lang": "en"}],
}


@respx.mock
async def test_supadata_direct_answer(ctx):
    route = respx.get(url__startswith=SUPADATA).respond(json=CONTENT)
    t = await Supadata().fetch(ctx)
    assert (t.cues[0].start, t.cues[0].end, t.origin) == (1.5, 3.5, "third_party_api")
    assert t.auto  # YouTube's own track list says the only English track is automatic
    assert route.calls[0].request.url.params["mode"] == "native"
    assert ctx.costs[0].usd > 0


@respx.mock
async def test_supadata_long_video_is_polled(ctx):
    source = Supadata()
    source.poll_every = 0
    respx.get(f"{SUPADATA}/job-1").mock(
        side_effect=[
            httpx.Response(200, json={"status": "active"}),
            httpx.Response(200, json={"status": "completed"} | CONTENT),
        ]
    )
    respx.get(SUPADATA).respond(202, json={"jobId": "job-1"})
    assert (await source.fetch(ctx)).cues[0].text == "hi there"


@respx.mock
@pytest.mark.parametrize(
    ("status", "code", "charges"),
    [
        (206, "NO_CAPTIONS", 1),
        (401, "AUTH", 0),
        (402, "QUOTA", 0),
        (403, "UNSUPPORTED", 0),  # a restricted video must not switch the service off for others
        (429, "QUOTA", 0),
        (500, "UPSTREAM", 0),
    ],
)
async def test_supadata_errors(ctx, status, code, charges):
    respx.get(url__startswith=SUPADATA).respond(status)
    with pytest.raises(SourceError) as e:
        await Supadata().fetch(ctx)
    assert e.value.code == code
    assert len(ctx.costs) == charges


# --- Audio ------------------------------------------------------------------------------


def tone(seconds, level=8000):
    t = np.arange(int(seconds * SR)) / SR
    return (np.sin(2 * np.pi * 220 * t) * level).astype(np.int16)


def test_long_audio_is_cut_in_silence():
    audio = np.concatenate([tone(9), np.zeros(SR, np.int16), tone(12)])
    cut = quiet_cut(audio, 11 * SR)
    assert 9 * SR <= cut <= 10 * SR
    spans = chunks(audio, 10)
    assert spans[0][0] == 0
    assert spans[-1][1] == len(audio)
    assert all(a[1] == b[0] for a, b in itertools.pairwise(spans))


def test_speech_segments_are_joined_up_to_a_limit():
    spans = [(i * 3 * SR, (i * 3 + 2) * SR + SR // 2) for i in range(12)]
    grouped = group(spans)
    assert all((b - a) / SR <= 20 for a, b in grouped)
    assert len(grouped) < len(spans)


def test_encoded_audio_is_small_and_valid():
    data = encode_ogg(tone(30))
    assert data[:4] == b"OggS"
    assert len(data) < 200_000


def test_the_time_left_does_not_jump_about():
    wait = Countdown(total=1000)
    assert wait.left(done=20, spent=2) is None  # too early to tell
    assert wait.left(done=100, spent=20) == 180
    assert wait.left(done=110, spent=24) == 180  # a little slower is not worth a word
    assert wait.left(done=200, spent=40) == 160
    assert wait.left(done=210, spent=84) == 316  # much slower is
    assert wait.left(done=1000, spent=200) == 0


# --- Hosted speech ------------------------------------------------------------------------


def with_audio(ctx, seconds=30, speech=True):
    samples = tone(seconds)
    ctx.audio._samples = samples
    ctx.audio._speech = [(0, len(samples))] if speech else []
    return ctx


@respx.mock
async def test_no_voice_means_no_request_and_no_charge(ctx):
    """A speech model given silence may invent words, so it is never given silence."""
    route = respx.post(CohereASR.url)
    with pytest.raises(VideoError) as e:
        await CohereASR().fetch(with_audio(ctx, speech=False))
    assert e.value.code == "NO_SPEECH"
    assert not route.called
    assert ctx.costs == []


@respx.mock
async def test_cohere_words_become_captions(ctx):
    words = [
        {"word": "Hello", "start": 0.5, "end": 0.9},
        {"word": "there.", "start": 1.0, "end": 1.4},
        {"word": "Next", "start": 1.6, "end": 1.9},
        {"word": "bit", "start": 2.0, "end": 2.2},
        {"word": "later", "start": 9.0, "end": 9.4},
    ]
    respx.post(CohereASR.url).respond(json={"text": "x", "language": "en", "words": words})
    t = await CohereASR().fetch(with_audio(ctx))
    assert [c.text for c in t.cues] == ["Hello there.", "Next bit", "later"]
    assert t.timing == "word"
    assert ctx.costs[0].usd == pytest.approx(0.09 * 30 / 3600, abs=1e-6)


@respx.mock
async def test_whisper_segments_it_doubts_itself_are_dropped(ctx):
    segments = [
        {"start": 0, "end": 4, "text": " Real speech.", "no_speech_prob": 0.01, "avg_logprob": -0.2},
        {"start": 4, "end": 8, "text": " Made up.", "no_speech_prob": 0.9, "avg_logprob": -1.4},
        {"start": 8, "end": 9, "text": " na na na", "compression_ratio": 5.1},
    ]  # fmt: skip
    respx.post(GroqASR.url).respond(json={"language": "English", "segments": segments})
    t = await GroqASR().fetch(with_audio(ctx))
    assert [c.text for c in t.cues] == ["Real speech."]


@respx.mock
async def test_long_audio_is_sent_in_parts_with_correct_times(ctx):
    segment = {"start": 1, "end": 3, "text": "part"}
    route = respx.post(GroqASR.url).respond(json={"language": "English", "segments": [segment]})
    t = await GroqASR().fetch(with_audio(ctx, seconds=1500))
    assert route.call_count == len(t.cues) >= 2
    assert t.cues[1].start > 550


@respx.mock
async def test_one_failed_part_fails_the_route_with_its_reason(ctx):
    respx.post(GroqASR.url).respond(429, headers={"retry-after": "900"})
    with pytest.raises(SourceError) as e:
        await GroqASR().fetch(with_audio(ctx, seconds=1500))
    assert (e.value.code, e.value.retry_after) == ("QUOTA", 900)


@respx.mock
async def test_a_limit_per_minute_does_not_lose_the_parts_already_done(ctx, naps):
    heard = httpx.Response(200, json={"segments": [{"start": 1, "end": 3, "text": "part"}]})
    busy = httpx.Response(429, headers={"retry-after": "20"})
    respx.post(GroqASR.url).mock(side_effect=[heard, busy, httpx.Response(503), heard, heard])
    t = await GroqASR().fetch(with_audio(ctx, seconds=1500))
    assert len(t.cues) == 3
    assert sorted(naps) in ([3.0, 20.0], [6.0, 20.0])  # the pause grows if one part met both


# --- On this computer -----------------------------------------------------------------------


async def test_waiting_in_line_does_not_use_up_the_time_limit(ctx, monkeypatch):
    """One video is recognised at a time, and the one before may take half an hour."""
    monkeypatch.setattr(local, "turn", asyncio.Semaphore(1))
    monkeypatch.setattr(LocalASR, "limit", lambda *_: 0.1)
    monkeypatch.setattr(LocalASR, "_run", lambda *_: make_transcript(origin="speech_recognition"))
    source, notes = LocalASR(), []
    ctx.note = lambda _, text: notes.append(text)
    async with local.turn:
        next_in_line = asyncio.create_task(source.fetch(with_audio(ctx)))
        await asyncio.sleep(0.3)
    assert (await next_in_line).cues
    assert notes == ["Waiting for another video to finish"]
    assert source.timeout(ctx.video) is None, "the router would count the wait"


@pytest.mark.parametrize("ended_by", ["the user", "the time limit"])
async def test_ending_recognition_early_is_quick_and_quiet(ctx, monkeypatch, ended_by):
    heard, errors = [], []

    def speak(_):
        time.sleep(0.02)
        heard.append("words")
        return "words"

    def watched(*args, work=LocalASR._run):
        try:
            return work(*args)
        except Exception as e:
            errors.append(e)  # nobody is left to handle it: asyncio would print it
            raise

    monkeypatch.setattr(local, "turn", asyncio.Semaphore(1))
    monkeypatch.setattr(LocalASR, "_engine", lambda *_: (speak, "fake"))
    monkeypatch.setattr(LocalASR, "_run", watched)
    if ended_by == "the time limit":
        monkeypatch.setattr(LocalASR, "limit", lambda *_: 0.1)
    with_audio(ctx, seconds=600)
    ctx.audio._speech = [(i * 6 * SR, (i * 6 + 4) * SR) for i in range(100)]
    run = asyncio.create_task(LocalASR().fetch(ctx))
    if ended_by == "the user":
        await asyncio.sleep(0.1)
        run.cancel()
    with pytest.raises(asyncio.CancelledError if ended_by == "the user" else TimeoutError):
        await run
    assert len(heard) < 50
    assert errors == []
    assert not local.turn.locked()


async def test_a_run_that_was_cut_short_goes_on_where_it_stopped(ctx, store, monkeypatch):
    """Listening to an hour takes a quarter of one, and by then the laptop may be closed."""
    spoken = []
    monkeypatch.setattr(local, "turn", asyncio.Semaphore(1))
    noise = np.random.default_rng(1).integers(-9000, 9000, 40 * SR, np.int16)  # no two alike

    async def listen(until=None):
        progress, loop, enough = [], asyncio.get_running_loop(), asyncio.Event()

        def speak(samples):
            time.sleep(0.01)
            spoken.append(len(samples))
            if len(spoken) == until:
                loop.call_soon_threadsafe(enough.set)
            return f"Words from piece {abs(int(samples[0] * 1e6))}."

        monkeypatch.setattr(LocalASR, "_engine", lambda *_: (speak, "fake"))
        with_audio(ctx, seconds=1)
        ctx.audio._samples = noise
        ctx.audio._speech = [(i * 2 * SR, i * 2 * SR + SR // 2) for i in range(20)]
        ctx.note = lambda done, text: progress.append((done, text))
        spoken.clear()
        run = asyncio.create_task(LocalASR().fetch(ctx))
        if until:
            await enough.wait()
            run.cancel()
        return (await asyncio.gather(run, return_exceptions=True))[0], progress

    whole, _ = await listen()
    assert len(spoken) == 20

    ctx.pieces = Pieces(store, ctx.video.id, "transcript")
    cut_short, _ = await listen(until=8)
    assert isinstance(cut_short, asyncio.CancelledError)
    before = len(spoken)
    assert 8 <= before < 20

    rest, progress = await listen()
    assert len(spoken) == 20 - before, "nothing is listened to twice"
    assert rest.cues == whole.cues
    assert progress[0] == (before / 20, "Continuing where it stopped")


# --- Gemini ---------------------------------------------------------------------------------


def interaction(lines, status="completed"):
    text = json.dumps({"language": "ar", "lines": lines})
    return {
        "status": status,
        "steps": [
            {"type": "thought"},
            {"type": "model_output", "content": [{"type": "text", "text": text}]},
        ],
        "usage": {"total_input_tokens": 100, "total_output_tokens": 20, "total_thought_tokens": 5},
    }


def test_gemini_times_are_placed_on_the_videos_clock():
    lines = [{"start": "00:05", "text": "أ"}, {"start": "01:10", "text": "ب"}]
    cues, lang, usage = read_interaction(interaction(lines), 1200, 2400)
    assert [c.start for c in cues] == [1205, 1270]
    assert (lang, usage.input, usage.output) == ("ar", 100, 25)
    absolute = [{"start": "20:05", "text": "أ"}, {"start": "21:10", "text": "ب"}]
    assert [c.start for c in read_interaction(interaction(absolute), 1200, 2400)[0]] == [1205, 1270]


def test_gemini_bad_answers():
    for data in (interaction([], "failed"), {"status": "completed", "steps": []}):
        with pytest.raises(SourceError):
            read_interaction(data, 0, 60)


def test_gemini_stamps():
    assert (seconds("01:05"), seconds("1:01:05"), seconds("soon")) == (65, 3665, None)


@respx.mock
async def test_gemini_with_a_wrong_key(ctx):
    no = [{"error": {"code": 400, "message": "API key not valid. Please pass a valid API key."}}]
    respx.post(url__startswith="https://generativelanguage").respond(400, json=no)
    with pytest.raises(SourceError) as e:
        await GeminiUrl().fetch(ctx)
    assert e.value.code == "AUTH"


@respx.mock
async def test_gemini_is_asked_for_audio_only(ctx):
    route = respx.post(url__startswith="https://generativelanguage").respond(
        json=interaction([{"start": "00:01", "text": "hello"}])
    )
    t = await GeminiUrl().fetch(ctx)
    sent = json.loads(route.calls[0].request.content)
    assert sent["input"][0]["processing"]["content_layers"] == ["audio"]
    assert sent["input"][0]["uri"] == ctx.video.url
    assert t.origin == "speech_recognition"
