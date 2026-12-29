"""The fallback chain, one failure at a time."""

import asyncio

import httpx
import pytest
from conftest import ARABIC, FakeSource, make_transcript, make_video
from zubda.audio import AudioFile
from zubda.breaker import Breakers
from zubda.errors import SourceError, VideoError
from zubda.models import Cue
from zubda.router import Options, Router
from zubda.sources import Context

GOOD = make_transcript()
SPEECH = make_transcript(origin="speech_recognition")


def ctx_for(settings, video=None):
    video = video or make_video()
    return Context(
        video=video,
        target="en",
        settings=settings,
        http=httpx.AsyncClient(),
        audio=AudioFile(video, settings),
    )


async def run(settings, store, sources, options=None, video=None):
    settings.routes = settings.routes_ar = ",".join(s.id for s in sources)
    router = Router({s.id: s for s in sources}, Breakers(store), settings)
    seen = []
    outcome = await router.run(ctx_for(settings, video), options or Options(), seen.append)
    return outcome, seen


async def test_first_route_wins_and_the_rest_never_run(settings, store):
    a, b = FakeSource("a", GOOD), FakeSource("b", GOOD)
    outcome, _ = await run(settings, store, [a, b])
    assert [x.status for x in outcome.attempts] == ["ok"]
    assert b.calls == 0


async def test_two_failures_in_a_row_still_end_in_a_transcript(settings, store):
    routes = [
        FakeSource("a", SourceError("UPSTREAM", "HTTP 500")),
        FakeSource("b", SourceError("QUOTA")),
        FakeSource("c", SPEECH, origin="speech_recognition"),
    ]
    outcome, _ = await run(settings, store, routes)
    assert [(x.route, x.status) for x in outcome.attempts] == [
        ("a", "failed"),
        ("b", "failed"),
        ("c", "ok"),
    ]
    assert outcome.transcript.origin == "speech_recognition"


async def test_blocked_upstream_is_not_asked_twice(settings, store):
    a = FakeSource("a", SourceError("BLOCKED"), domain="youtube")
    b = FakeSource("b", GOOD, domain="youtube")
    c = FakeSource("c", GOOD)
    outcome, _ = await run(settings, store, [a, b, c])
    assert b.calls == 0
    assert outcome.attempts[1].code == "SAME_UPSTREAM"
    assert outcome.attempts[2].status == "ok"


async def test_a_parser_failure_does_try_the_sibling_route(settings, store):
    a = FakeSource("a", SourceError("UPSTREAM"), domain="youtube")
    b = FakeSource("b", GOOD, domain="youtube")
    outcome, _ = await run(settings, store, [a, b])
    assert outcome.attempts[-1].route == "b"


async def test_one_providers_bad_key_does_not_silence_the_other_speech_routes(settings, store):
    a = FakeSource("a", SourceError("AUTH", "HTTP 401"), origin="speech_recognition")
    b = FakeSource("b", SPEECH, origin="speech_recognition")
    outcome, _ = await run(settings, store, [a, b])
    assert [x.status for x in outcome.attempts] == ["failed", "ok"]


async def test_audio_that_cannot_be_fetched_is_fetched_only_once(settings, store):
    no_audio = SourceError("UPSTREAM", "HTTP 403", domain="youtube-audio")
    a = FakeSource("a", no_audio, origin="speech_recognition")
    b = FakeSource("b", SPEECH, origin="speech_recognition")
    c = FakeSource("c", GOOD)
    outcome, _ = await run(settings, store, [a, b, c])
    assert b.calls == 0
    assert (outcome.attempts[1].code, outcome.attempts[1].detail) == (
        "SAME_UPSTREAM",
        "the audio could not be fetched",
    )
    assert outcome.attempts[2].status == "ok"


async def test_block_is_remembered_by_the_next_run(settings, store):
    a = FakeSource("a", SourceError("BLOCKED"))
    b = FakeSource("b", GOOD)
    await run(settings, store, [a, b])
    outcome, _ = await run(settings, store, [a, b])
    assert a.calls == 1
    assert outcome.attempts[0].code == "COOLING"


async def test_known_captionless_video_skips_caption_routes_at_once(settings, store):
    a = FakeSource("a", GOOD)
    b = FakeSource("b", SPEECH, origin="speech_recognition")
    outcome, _ = await run(settings, store, [a, b], video=make_video(tracks=[], spoken=None))
    assert a.calls == 0
    assert outcome.attempts[0].code == "NO_CAPTIONS"


async def test_unknown_caption_list_still_tries_captions(settings, store):
    a = FakeSource("a", GOOD)
    await run(settings, store, [a], video=make_video(tracks=None))
    assert a.calls == 1


async def test_slow_route_times_out_and_moves_on(settings, store):
    async def hang(_):
        await asyncio.sleep(30)

    a, b = FakeSource("a", hang, limit=0.05), FakeSource("b", GOOD)
    outcome, _ = await run(settings, store, [a, b])
    assert outcome.attempts[0].code == "TIMEOUT"
    assert outcome.attempts[1].status == "ok"


async def test_crash_in_one_route_does_not_stop_the_chain(settings, store):
    a, b = FakeSource("a", ZeroDivisionError()), FakeSource("b", GOOD)
    outcome, _ = await run(settings, store, [a, b])
    assert outcome.attempts[0].detail == "ZeroDivisionError"
    assert outcome.attempts[1].status == "ok"


async def test_garbage_transcript_is_rejected_and_the_next_route_tried(settings, store):
    loop = make_transcript(cues=[Cue(start=i, end=i + 1, text="la la la la la") for i in range(60)])
    a, b = FakeSource("a", loop), FakeSource("b", GOOD)
    outcome, _ = await run(settings, store, [a, b])
    assert outcome.attempts[0].code == "REJECTED"
    assert outcome.transcript.cues == GOOD.cues


async def test_silent_captions_are_confirmed_by_listening(settings, store):
    music = make_transcript(cues=[Cue(start=0, end=60, text="[Music]")])
    a = FakeSource("a", music)
    b = FakeSource("b", VideoError("NO_SPEECH"), origin="speech_recognition")
    with pytest.raises(VideoError) as e:
        await run(settings, store, [a, b], video=make_video(duration=300))
    assert e.value.code == "NO_SPEECH"
    assert b.calls == 1


async def test_silent_captions_alone_still_never_become_a_transcript(settings, store):
    music = make_transcript(cues=[Cue(start=0, end=60, text="[Music]")])
    a = FakeSource("a", music)
    b = FakeSource("b", GOOD, key="groq")  # no key: can't confirm
    with pytest.raises(VideoError) as e:
        await run(settings, store, [a, b], video=make_video(duration=300))
    assert e.value.code == "NO_SPEECH"


async def test_all_routes_down_is_our_problem_not_the_videos(settings, store):
    a, b = FakeSource("a", SourceError("BLOCKED")), FakeSource("b", SourceError("QUOTA"))
    with pytest.raises(VideoError) as e:
        await run(settings, store, [a, b])
    assert e.value.code == "NO_TRANSCRIPT"


async def test_routes_can_be_switched_off_to_demonstrate_fallbacks(settings, store):
    a, b, c = FakeSource("a", GOOD), FakeSource("b", GOOD), FakeSource("c", GOOD)
    outcome, _ = await run(settings, store, [a, b, c], Options(disabled=frozenset({"a", "b"})))
    assert [x.code for x in outcome.attempts] == ["DISABLED", "DISABLED", ""]


async def test_from_audio_skips_captions(settings, store):
    a, b = FakeSource("a", GOOD), FakeSource("b", SPEECH, origin="speech_recognition")
    outcome, _ = await run(settings, store, [a, b], Options(from_audio=True))
    assert outcome.attempts[0].code == "NOT_WANTED"
    assert outcome.attempts[1].status == "ok"


ARABIC_AUTO = make_transcript(ARABIC, "ar", auto=True)
ARABIC_SPEECH = make_transcript(ARABIC, "ar", origin="speech_recognition")


async def test_arabic_auto_captions_are_accepted_by_default(settings, store):
    a = FakeSource("a", ARABIC_AUTO)
    b = FakeSource("b", ARABIC_SPEECH, origin="speech_recognition")
    outcome, _ = await run(settings, store, [a, b], video=make_video(spoken="ar"))
    assert outcome.transcript.flags == ["arabic_auto"]
    assert b.calls == 0


async def test_arabic_auto_captions_can_be_replaced_by_listening(settings, store):
    settings.arabic_auto_captions = "escalate"
    a = FakeSource("a", ARABIC_AUTO)
    b = FakeSource("b", ARABIC_SPEECH, origin="speech_recognition")
    outcome, _ = await run(settings, store, [a, b], video=make_video(spoken="ar"))
    assert [x.status for x in outcome.attempts] == ["held", "ok"]
    assert outcome.transcript.origin == "speech_recognition"


async def test_held_captions_are_the_safety_net_when_listening_fails(settings, store):
    settings.arabic_auto_captions = "escalate"
    a = FakeSource("a", ARABIC_AUTO)
    b = FakeSource("b", SourceError("BLOCKED"), origin="speech_recognition")
    outcome, _ = await run(settings, store, [a, b], video=make_video(spoken="ar"))
    assert outcome.transcript.origin == "captions"
    assert "held" in outcome.transcript.flags


async def test_routes_have_their_own_order_for_arabic(settings, store):
    settings.routes, settings.routes_ar = "a,b", "b,a"
    router = Router(
        {n: FakeSource(n, GOOD) for n in "ab"}, Breakers(store), settings
    )  # fmt: skip
    assert [s.id for s in router.order(make_video(spoken="en"))] == ["a", "b"]
    assert [s.id for s in router.order(make_video(spoken="ar"))] == ["b", "a"]
