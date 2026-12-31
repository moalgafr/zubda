import re

import pytest
from conftest import ENGLISH, FakeLLM, cues_from
from zubda import translate as module
from zubda.errors import LLMError
from zubda.store import Pieces
from zubda.text import merge_cues
from zubda.translate import acceptable, translate

AR = "هذه ترجمة عربية كاملة للسطر رقم"


def passages():
    return merge_cues(cues_from(ENGLISH), target=5)


def ids(user: str) -> list[int]:
    return [int(n) for n in re.findall(r"^\[(\d+)\]", user, re.M)]


def everything(task, user, schema):
    return {"lines": [{"id": i, "translation": f"{AR} {i}"} for i in ids(user)]}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Stand in for the 485 MB offline model."""
    calls = []

    def fake(texts, source, target, on_done, stopped, threads):
        calls.append(texts)
        for k, _ in enumerate(texts):
            on_done(k, f"ترجمة محلية {k}")

    monkeypatch.setattr(module.offline_mt, "translate", fake)
    monkeypatch.setattr(module.offline_mt, "is_downloaded", lambda *_: True)
    return calls


async def test_every_line_keeps_its_own_translation(offline):
    ps, costs = passages(), []
    t = await translate(ps, "en", "ar", [FakeLLM(everything)], costs=costs)
    assert t.status == "done"
    assert [p.translation for p in ps] == [f"{AR} {p.i}" for p in ps]
    assert offline == []
    assert costs[0].usd > 0


async def test_the_language_is_the_last_thing_the_model_reads(offline):
    llm = FakeLLM(everything)
    await translate(passages(), "en", "ar", [llm])
    assert llm.asked[0][1].endswith(module.REMINDER["ar"])


async def test_lines_the_model_skipped_are_asked_for_again(offline):
    def forgetful(task, user, schema):
        wanted = ids(user)
        return {"lines": [{"id": i, "translation": f"{AR} {i}"} for i in wanted if len(wanted) == 1 or i != 3]}  # fmt: skip

    ps = passages()
    llm = FakeLLM(forgetful)
    t = await translate(ps, "en", "ar", [llm])
    assert t.status == "done"
    assert ids(llm.asked[1][1]) == [3]
    assert ps[3].translation.endswith("3")


async def test_untranslated_and_invented_lines_are_refused(offline):
    def lazy(task, user, schema):
        echo = passages()[2].text  # line 2 always comes back in English
        lines = [{"id": i, "translation": echo if i == 2 else f"{AR} {i}"} for i in ids(user)]
        return {"lines": [*lines, {"id": 99, "translation": "سطر غير موجود"}]}

    ps = passages()
    t = await translate(ps, "en", "ar", [FakeLLM(lazy)])
    assert ps[2].translation == "ترجمة محلية 0"  # the offline model filled the gap
    assert len(offline) == 1
    assert len(offline[0]) == 1
    assert t.status == "done"
    assert "+" in t.engine


async def test_failed_engine_hands_over_to_the_next(offline):
    down = FakeLLM(lambda *_: LLMError("QUOTA", "out of credit"))
    ps = passages()
    t = await translate(ps, "en", "ar", [down, FakeLLM(everything)])
    assert t.status == "done"
    assert ps[0].translation.endswith("0")
    assert offline == []


async def test_lines_from_a_run_that_was_cut_short_are_not_translated_again(offline, store):
    pieces, shown, notes = Pieces(store, "v", "translation ar"), {}, []

    await translate(passages()[:3], "en", "ar", [FakeLLM(everything)], pieces=pieces)

    ps, llm = passages(), FakeLLM(everything)
    note = lambda done, text: notes.append((done, text))  # noqa: E731
    t = await translate(ps, "en", "ar", [llm], pieces=pieces, note=note, on_lines=shown.update)
    assert ids(llm.asked[0][1]) == [p.i for p in ps[3:]]
    assert [p.translation for p in ps] == [f"{AR} {p.i}" for p in ps]
    assert set(shown) == {p.i for p in ps}, "the page is told about the old lines too"
    assert notes[-1] == (1.0, f"Translated {len(ps)} of {len(ps)} passages")
    assert t.status == "done"

    # The offline model goes on from its own lines, not from those of the better model.
    await translate(passages()[:2], "en", "ar", [], pieces=pieces)
    offline.clear()
    ps = passages()
    await translate(ps, "en", "ar", [], pieces=pieces)
    assert [len(texts) for texts in offline] == [len(ps) - 2]


async def test_unconfigured_engines_are_not_called(offline):
    off = FakeLLM(everything, down="no API key")
    t = await translate(passages(), "en", "ar", [off])
    assert off.asked == []
    assert t.engine == module.offline_mt.NAME


async def test_a_model_is_not_asked_for_a_language_it_writes_badly(offline):
    llm = FakeLLM(everything)
    llm.into = ("en",)
    t = await translate(passages(), "en", "ar", [llm])
    assert (llm.asked, t.engine) == ([], module.offline_mt.NAME)


async def test_same_language_needs_no_translation():
    ps = passages()
    assert (await translate(ps, "en-US", "en", [])).status == "not_needed"
    assert ps[0].translation is None


async def test_unsupported_pair_is_reported_not_faked(offline):
    t = await translate(passages(), "ja", "ar", [])
    assert t.status == "unavailable"
    assert "ja" in t.detail
    assert offline == []


async def test_existing_human_translation_is_kept(offline):
    ps = passages()
    ps[1].translation = "ترجمة بشرية"
    llm = FakeLLM(everything)
    await translate(ps, "en", "ar", [llm])
    assert ps[1].translation == "ترجمة بشرية"
    assert 1 not in ids(llm.asked[0][1])


def test_acceptable():
    long_source = "a long english sentence that says quite a lot about tomatoes"
    assert acceptable(long_source, "جملة عربية طويلة تقول الكثير عن الطماطم", "ar")
    assert not acceptable(long_source, long_source, "ar")
    assert not acceptable(long_source, "نعم", "ar")
    assert not acceptable("x", "  ", "ar")


def test_a_translation_that_leaves_out_a_sentence_is_not_acceptable():
    said = (
        "I trust therefore I shall not disappoint you in choosing this for my subject. Notice "
        "that when the flame runs down the wick to the wax it gets extinguished, but it goes on "
        "burning in the part above."
    )
    first = "أعتقد أنني لن أخيب ظنكم في اختيار هذا الموضوع."
    second = "لاحظوا أن اللهب ينطفئ حين ينزل على الفتيل إلى الشمع، لكنه يظل مشتعلا في الجزء الأعلى."
    assert acceptable(said, f"{first} {second}", "ar")
    assert not acceptable(said, first, "ar")
