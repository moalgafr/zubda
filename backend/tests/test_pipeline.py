"""One video from link to summary, with everything outside this process faked."""

import asyncio
import re

import pytest
from conftest import ENGLISH, FakeLLM, FakeSource, cues_from, make_transcript, make_video
from zubda.breaker import Breakers
from zubda.errors import LLMError, SourceError, VideoError
from zubda.llm import offline_mt
from zubda.models import Cue
from zubda.pipeline import MODEL_REST_S, Pipeline, Request
from zubda.router import Router
from zubda.store import Pieces, Store

ID = "abcdefghijk"
URL = f"https://youtu.be/{ID}"


class FakeYouTube:
    def __init__(self, answer):
        self.answer = answer
        self.calls = 0

    async def probe(self, video_id):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer.model_copy(deep=True)

    async def close(self): ...


def writer(task, user, schema):
    if task == "translation":
        ids = re.findall(r"^\[(\d+)\]", user, re.M)
        return {
            "lines": [
                {"id": i, "translation": f"ترجمة عربية طويلة بما يكفي للسطر {i}"} for i in ids
            ]
        }
    quotes = {
        "at least six hours of sun": 0,
        "Water the roots, never the leaves": 1,
        "Mix compost into the bed": 1,
        "about seventy days after planting": 2,
    }
    return {
        "paragraph": "زراعة الطماطم من البذور تحتاج إلى الشمس والتربة الجيدة.",
        "points": [
            {"passage": i, "quote": q, "title": "نقطة", "detail": "تفصيل"}
            for q, i in quotes.items()
        ],
    }


@pytest.fixture
def build(settings):
    pipes = []

    def make(sources, *, video=None, llm=writer, store=None):
        settings.routes = settings.routes_ar = ",".join(s.id for s in sources)
        store = store or Store(":memory:")
        router = Router({s.id: s for s in sources}, Breakers(store), settings)
        llms = [FakeLLM(llm)] if llm else []
        p = Pipeline(settings, store, youtube=FakeYouTube(video or make_video()), router=router, llms=llms)  # fmt: skip
        pipes.append(p)
        return p

    yield make
    for p in pipes:
        p.store.close()


async def test_link_to_summary_then_straight_from_cache(build):
    source = FakeSource("captions", make_transcript())
    pipe = build([source])
    events = []
    r = await pipe.run(Request(URL, "ar"), lambda name, data: events.append(name))
    assert r.translation.status == "done"
    assert r.summary.mode == "written"
    assert len(r.summary.points) == 4
    assert all(p.translation for p in r.passages)
    assert r.run.cost_usd > 0
    assert r.run.timings.total_ms >= r.run.timings.transcript_ms
    first = [events.index(e) for e in ("video", "attempt", "transcript", "summary")]
    assert first == sorted(first)

    again = await pipe.run(Request(f"https://www.youtube.com/watch?v={ID}&t=9", "ar"))
    assert again.cached
    assert again.served_ms < 200
    assert (source.calls, pipe.youtube.calls) == (1, 1)
    assert again.summary == r.summary


async def test_second_language_reuses_the_transcript(build):
    source = FakeSource("captions", make_transcript())
    pipe = build([source])
    await pipe.run(Request(URL, "ar"))
    r = await pipe.run(Request(URL, "en"))
    assert not r.cached
    assert r.run.transcript_cached
    assert r.translation.status == "not_needed"
    assert (source.calls, pipe.youtube.calls) == (1, 1)


async def test_two_languages_at_once_fetch_one_transcript(build):
    async def slow(_):
        await asyncio.sleep(0.05)
        return make_transcript()

    def second(name, data):
        if name == "progress":
            notes.append(data["note"])

    notes = []
    source = FakeSource("captions", slow)
    pipe = build([source])
    await asyncio.gather(pipe.run(Request(URL, "ar")), pipe.run(Request(URL, "en"), second))
    assert source.calls == 1
    assert notes[0] == "Another run is getting the words of this video"


@pytest.mark.parametrize(
    ("parallel", "order"),
    [
        (4, ["summary asked", "translation asked", "summary done", "translation done"]),
        (1, ["summary asked", "summary done", "translation asked", "translation done"]),
    ],
)
async def test_the_summary_comes_first_from_a_model_that_does_one_thing_at_a_time(
    build, monkeypatch, parallel, order
):
    """Both at once would make the reader wait for the translation to see the summary."""
    pipe = build([FakeSource("captions", make_transcript())])
    engine, answer, seen = pipe.engines[0], pipe.engines[0].ask, []

    async def slow(task, *about):
        seen.append(f"{task} asked")
        await asyncio.sleep(0.02)
        seen.append(f"{task} done")
        return await answer(task, *about)

    monkeypatch.setattr(engine, "ask", slow)
    engine.parallel = parallel
    r = await pipe.run(Request(URL, "ar"))
    assert seen[:4] == order
    assert (r.summary.mode, r.translation.status) == ("written", "done")


async def test_a_model_with_clumsy_arabic_leaves_the_wording_to_the_translator(build, monkeypatch):
    def in_english(task, user, schema):
        answer = writer(task, user, schema)
        points = [p | {"title": "A point", "detail": "Some detail."} for p in answer["points"]]
        return {"paragraph": "Tomatoes grown from seed need sun and good soil.", "points": points}

    asked = []

    def fake(texts, source, target, on_done, stopped, threads):
        asked.append((source, target, len(texts)))
        for k, _ in enumerate(texts):
            on_done(k, f"جملة عربية من المترجم رقم {k}")

    monkeypatch.setattr(offline_mt, "translate", fake)
    monkeypatch.setattr(offline_mt, "is_downloaded", lambda *_: True)
    pipe = build([FakeSource("captions", make_transcript(lang="fr"))], llm=in_english)
    pipe.engines[0].into = ("en",)
    r = await pipe.run(Request(URL, "ar"))
    assert [task for task, _ in pipe.engines[0].asked] == ["summary"]
    assert asked == [("en", "ar", 9)], "from English, whatever the video is in"
    assert r.summary.paragraph.startswith("جملة عربية")
    assert r.summary.engine == f"gemini-3.5-flash-lite + {offline_mt.NAME}"


async def test_private_video_fails_clearly_and_is_remembered(build):
    pipe = build([FakeSource("captions", make_transcript())], video=VideoError("VIDEO_PRIVATE"))
    for _ in range(2):
        with pytest.raises(VideoError) as e:
            await pipe.run(Request(URL, "en"))
        assert e.value.code == "VIDEO_PRIVATE"
    assert pipe.youtube.calls == 1
    assert pipe.engines[0].asked == []


async def test_speechless_video_never_reaches_a_language_model(build):
    """The brief's hard rule: no speech, no summary."""
    music = make_transcript(
        origin="speech_recognition", cues=[Cue(start=0, end=300, text="Thanks for watching!")]
    )
    source = FakeSource("local", music, origin="speech_recognition")
    pipe = build([source], video=make_video(duration=300, tracks=[], spoken=None))
    with pytest.raises(VideoError) as e:
        await pipe.run(Request(URL, "en"))
    assert e.value.code == "NO_SPEECH"
    assert pipe.engines[0].asked == []
    assert pipe.store.history() == []


async def test_our_own_outage_is_not_held_against_the_video(build):
    source = FakeSource("captions", SourceError("UPSTREAM"))
    pipe = build([source])
    with pytest.raises(VideoError) as e:
        await pipe.run(Request(URL, "en"))
    assert e.value.code == "NO_TRANSCRIPT"
    source.result = make_transcript()
    assert (await pipe.run(Request(URL, "en"))).passages


async def test_human_translation_beats_the_machine(build):
    human = [
        Cue(start=c.start, end=c.end, text=f"سطر {i}") for i, c in enumerate(cues_from(ENGLISH))
    ]
    pipe = build([FakeSource("captions", make_transcript(human_translations={"ar": human}))])
    r = await pipe.run(Request(URL, "ar"))
    assert r.translation.engine == "human captions"
    assert "سطر 0" in r.passages[0].translation
    assert [task for task, _ in pipe.engines[0].asked] == ["summary"]


async def test_demonstrating_a_failure_does_not_replace_the_real_result(build):
    a = FakeSource("captions", make_transcript())
    b = FakeSource("local", make_transcript(origin="speech_recognition"), origin="speech_recognition")  # fmt: skip
    pipe = build([a, b])
    demo = await pipe.run(Request(URL, "en", disabled=frozenset({"captions"})))
    assert demo.simulated
    assert demo.transcript.origin == "speech_recognition"
    assert pipe.store.result(ID, "en") is None
    assert pipe.store.result(ID, "en", simulated=True)
    real = await pipe.run(Request(URL, "en"))
    assert not real.simulated
    assert real.transcript.origin == "captions"


async def test_listening_again_replaces_the_captions_for_everyone(build):
    a = FakeSource("captions", make_transcript())
    b = FakeSource("local", make_transcript(origin="speech_recognition"), origin="speech_recognition")  # fmt: skip
    pipe = build([a, b])
    await pipe.run(Request(URL, "en"))
    r = await pipe.run(Request(URL, "en", from_audio=True))
    assert r.transcript.origin == "speech_recognition"
    other = await pipe.run(Request(URL, "ar"))
    assert other.transcript.origin == "speech_recognition"
    assert b.calls == 1


async def test_adding_a_model_later_upgrades_an_offline_summary(build):
    store = Store(":memory:")
    source = FakeSource("captions", make_transcript())
    offline = build([source], llm=None, store=store)
    first = await offline.run(Request(URL, "ar"))
    assert first.summary.mode == "extractive"
    assert first.run.cost_usd == 0
    assert first.run.estimate_usd > 0
    assert (await offline.run(Request(URL, "ar"))).cached

    second = await build([source], store=store).run(Request(URL, "ar"))
    assert second.summary.mode == "written"
    assert source.calls == 1


async def test_a_dead_key_does_not_cost_every_visitor_the_wait(build):
    asked = []

    def refuses(task, *_):
        asked.append(task)
        return LLMError("AUTH", "bad key")

    source = FakeSource("captions", make_transcript())
    pipe = build([source], llm=refuses)
    first = await pipe.run(Request(URL, "en"))
    assert first.summary.mode == "extractive"
    assert [f.code for f in first.summary.failed] == ["AUTH"]
    assert (await pipe.run(Request(URL, "en"))).cached
    assert asked.count("summary") == 1
    assert not (await pipe.run(Request(URL, "en", rewrite=True))).cached
    assert asked.count("summary") == 2

    first.created_at -= MODEL_REST_S  # later, the key may work again
    pipe.store.save_result(first)
    assert not (await pipe.run(Request(URL, "en"))).cached
    assert asked.count("summary") == 3
    assert source.calls == 1, "the transcript is reused every time"


async def test_unfinished_work_is_kept_until_the_step_is_done(build):
    found = []

    async def listens(ctx):
        found.append(ctx.pieces.load("model"))
        ctx.pieces.save("model", "piece 1", "words")
        if len(found) == 1:
            raise SourceError("UPSTREAM", "cut short")
        return make_transcript()

    def left():
        return pipe.store._run("SELECT COUNT(*) n FROM pieces")[0]["n"]

    pipe = build([FakeSource("captions", listens)])
    with pytest.raises(VideoError):
        await pipe.run(Request(URL, "ar"))
    assert left() == 1
    await pipe.run(Request(URL, "ar"))
    assert found == [{}, {"piece 1": "words"}]
    assert left() == 0

    # A fresh run starts from nothing, and a demonstration leaves nothing behind.
    Pieces(pipe.store, ID, "transcript").save("model", "piece 1", "words")
    await pipe.run(Request(URL, "ar", fresh=True))
    await pipe.run(Request(URL, "ar", disabled=frozenset({"ytdlp"})))
    assert found[2:] == [{}, {}]
    assert left() == 0


async def test_every_run_is_logged(build):
    pipe = build([FakeSource("captions", make_transcript())])
    await pipe.run(Request(URL, "en"))
    await pipe.run(Request(URL, "en"))
    with pytest.raises(VideoError):
        await pipe.run(Request("nonsense", "en"))
    stats = pipe.store.stats()
    assert (stats["runs"], stats["from_cache"]) == (3, 1)
    assert {o["outcome"] for o in stats["by_outcome"]} == {"ok", "INVALID_URL"}
