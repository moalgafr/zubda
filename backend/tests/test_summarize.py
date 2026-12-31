"""The promise under test: nothing reaches the user that the transcript does not support."""

import pytest
from conftest import ENGLISH, FakeLLM, cues_from, make_video
from zubda.errors import LLMError
from zubda.models import Passage
from zubda.summarize import headline, how_many, summarize
from zubda.text import merge_cues

CUES = cues_from(ENGLISH)
PASSAGES = merge_cues(CUES, target=5)
PARAGRAPH = "Tomatoes are grown from seed with six hours of sun, good soil and regular care."


def point(passage, quote, title="A point", detail="Some detail."):
    return {"passage": passage, "quote": quote, "title": title, "detail": detail}


GOOD = [
    point(2, "at least six hours of sun every day"),
    point(3, "Water the roots, never the leaves"),
    point(5, "Mix compost into the bed two weeks before"),
    point(8, "about seventy days after planting"),
]
EARLY = [
    point(1, PASSAGES[1].text),
    point(2, "at least six hours of sun every day"),
    point(3, "Water the roots, never the leaves"),
    point(3, "Water the roots"),
]


async def same(texts):
    return texts


async def run(*engines, **kw):
    return await summarize(
        make_video(), PASSAGES, CUES, "en", "en", list(engines), to_target=same, **kw
    )


async def test_supported_points_keep_the_time_they_were_said():
    s = await run(FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": GOOD}))
    assert s.mode == "written"
    assert [p.start for p in s.points] == [12, 18, 30, 48]
    assert {p.evidence for p in s.points} == {"exact"}
    assert s.dropped == 0


async def test_invented_point_is_sent_back_and_then_dropped():
    fake = point(4, "tomatoes were first grown by the Aztecs in Mexico")
    llm = FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": [*GOOD[:3], fake]})
    s = await run(llm)
    assert "Aztecs" in llm.asked[1][1]  # the repair request names what could not be found
    assert all("Aztecs" not in p.quote for p in s.points)
    assert s.dropped == 2
    assert len(s.points) >= 4  # topped up with the speaker's own sentences
    assert any(p.evidence == "extract" for p in s.points)


async def test_repair_round_is_used_when_it_is_better():
    answers = iter(
        [
            {"paragraph": "They sold 900 plants.", "points": GOOD},
            {"paragraph": PARAGRAPH, "points": GOOD},
        ]
    )
    llm = FakeLLM(lambda *_: next(answers))
    s = await run(llm)
    assert "900" in llm.asked[1][1]
    assert s.paragraph == PARAGRAPH
    assert s.unverified_numbers == []


async def test_number_that_survives_repair_is_flagged_for_the_reader():
    s = await run(FakeLLM(lambda *_: {"paragraph": "They sold 900 plants.", "points": GOOD}))
    assert s.unverified_numbers == ["900"]


async def test_a_number_nobody_said_costs_a_point_its_place():
    """The quote is real, but the sentence written around it is not."""
    wrong = point(
        2, "at least six hours of sun every day", "Nine hours of sun", "They need 9 hours."
    )
    llm = FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": [wrong, *GOOD[1:]]})
    s = await run(llm)
    assert 'never mentions 9, which this point states: "Nine hours of sun"' in llm.asked[1][1]
    assert not any("9" in p.detail for p in s.points)
    assert s.dropped == 2


async def test_one_point_in_the_wrong_language_is_asked_for_again():
    titled = [p | {"title": "نقطة مهمة عن الزراعة", "detail": "تفاصيل بالعربية."} for p in GOOD]
    answers = [
        {"paragraph": ARABIC_PARAGRAPH, "points": [*titled[:3], GOOD[3]]},
        {"paragraph": ARABIC_PARAGRAPH, "points": titled},
    ]
    llm = FakeLLM(lambda *_: answers.pop(0))
    s = await summarize(make_video(), PASSAGES, CUES, "en", "ar", [llm], to_target=same)
    assert 'not written in Modern Standard Arabic: "A point"' in llm.asked[1][1]
    assert [p.title for p in s.points] == ["نقطة مهمة عن الزراعة"] * 4
    assert (s.mode, s.dropped) == ("written", 1)


async def test_a_summary_that_stops_halfway_is_asked_for_again():
    answers = [
        {"paragraph": "Half of it.", "points": EARLY},
        {"paragraph": PARAGRAPH, "points": GOOD},
    ]
    llm = FakeLLM(lambda *_: answers.pop(0))
    s = await run(llm)
    assert len(PASSAGES) == 10
    assert "one each from passages 0 to 1, 2 to 4, 5 to 6 and 7 to 9" in llm.systems[0]
    assert "from passage 0 to passage 9" in llm.asked[0][1]
    assert "No key point came from passages 5 to 9." in llm.asked[1][1]
    assert (s.paragraph, [p.start for p in s.points]) == (PARAGRAPH, [12, 18, 30, 48])

    # If the model insists, its points still count: each of them has its quote.
    llm = FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": EARLY})
    s = await run(llm)
    assert (len(llm.asked), len(s.points), s.dropped) == (2, 4, 0)


async def test_a_repaired_summary_never_covers_less_than_the_first():
    answers = [
        {"paragraph": "They sold 900 plants.", "points": GOOD},
        {"paragraph": PARAGRAPH, "points": EARLY},
    ]
    s = await run(FakeLLM(lambda *_: answers.pop(0)))
    assert (s.paragraph, [p.start for p in s.points]) == (PARAGRAPH, [12, 18, 30, 48])


async def test_filling_up_costs_no_checked_point_its_place():
    """Points used to be added from everywhere and then cut off at the end of the list."""
    s = await run(FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": GOOD[2:]}))
    assert [p.start for p in s.points if p.evidence == "exact"] == [30, 48]
    added = [p.passage for p in s.points if p.evidence == "extract"]
    assert len(added) == 2
    assert min(added) < len(PASSAGES) // 2, "taken from the half that had no point yet"


async def test_too_many_points_are_thinned_out_evenly():
    everything = [point(p.i, p.text) for p in PASSAGES]
    s = await run(FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": everything}))
    assert len(PASSAGES) == 10
    assert [p.passage for p in s.points] == [0, 3, 6, 9]


async def test_points_come_out_in_order_without_repeats():
    s = await run(
        FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": [*reversed(GOOD), GOOD[0]]})
    )
    assert [p.start for p in s.points] == sorted({p.start for p in s.points})


async def test_long_transcript_is_split_for_small_models():
    def answer(task, user, schema):
        if "keep" in schema.model_fields:
            return {"paragraph": PARAGRAPH, "keep": [0, 1, 2, 3, 999]}
        shown = [g for g in GOOD if f"[{g['passage']}]" in user]
        return {"paragraph": "Part of it.", "points": shown}

    llm = FakeLLM(answer, context=260)
    s = await run(llm)
    assert len(llm.asked) > 2
    assert s.paragraph == PARAGRAPH
    assert len(s.points) >= 4


async def test_parts_are_equal_and_the_merge_may_not_leave_one_out():
    """A short part at the end would get as many points as the others."""

    def answer(task, user, schema):
        if "keep" in schema.model_fields:
            return {"paragraph": PARAGRAPH, "keep": [0, 1, 4, 5]}
        return {
            "paragraph": "Part.",
            "points": [point(p.i, p.text) for p in PASSAGES if f"[{p.i}]" in user],
        }

    size = sum(len(p.text) + 8 for p in PASSAGES)
    llm = FakeLLM(answer, context=size // 2 - 1)
    s = await run(llm)
    shown = [sum(f"[{p.i}]" in user for p in PASSAGES) for _, user in llm.asked[:-1]]
    assert (sum(shown), len(shown), max(shown) - min(shown) <= 1) == (len(PASSAGES), 3, True)
    offered = llm.asked[-1][1].count("A point: Some detail.")
    assert offered == len(PASSAGES), "three were asked for, and the merge can choose from more"
    assert [p.passage for p in s.points] == [0, 3, 6, 9]


async def test_failed_model_falls_back_to_the_next():
    down = FakeLLM(lambda *_: LLMError("UPSTREAM"))
    s = await run(down, FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": GOOD}))
    assert s.mode == "written"
    assert [(f.label, f.code) for f in s.failed] == [("Fake", "UPSTREAM")]


async def test_without_any_model_the_speakers_sentences_are_used():
    s = await run(FakeLLM(None, down="no API key"))
    assert s.mode == "extractive"
    assert 4 <= len(s.points) <= 8
    said = " ".join(p.text for p in PASSAGES)
    assert all(p.quote in said and p.evidence == "extract" for p in s.points)
    assert [p.start for p in s.points] == sorted(p.start for p in s.points)
    assert not any("Welcome back" in p.quote for p in s.points)


async def test_the_model_is_told_which_language_to_quote_in():
    """A small model given an Arabic talk quoted it in English, so no quote could be found."""
    invented = [point(0, "words that were never said")]
    llm = FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": invented})
    await summarize(make_video(), PASSAGES, CUES, "ar-SA", "en", [llm], to_target=same)
    _, repair = llm.asked[1]
    assert "the quote is in Arabic, never translated" in llm.systems[0]
    assert "in Arabic, from the passages above" in repair


ARABIC_PARAGRAPH = "تُزرع الطماطم من البذور وتحتاج إلى ست ساعات من الشمس وتربة جيدة وعناية منتظمة."


ARABIC_POINTS = [
    p | {"title": "نقطة مهمة عن الزراعة", "detail": "تفاصيل النقطة بالعربية."} for p in GOOD
]


async def test_an_answer_in_the_wrong_language_is_asked_for_again():
    answers = [
        {"paragraph": PARAGRAPH, "points": GOOD},
        {"paragraph": ARABIC_PARAGRAPH, "points": ARABIC_POINTS},
    ]
    llm = FakeLLM(lambda *_: answers.pop(0))
    s = await summarize(make_video(), PASSAGES, CUES, "en", "ar", [llm], to_target=same)
    assert "not written in Modern Standard Arabic" in llm.asked[1][1]
    assert (s.mode, s.paragraph, len(s.points)) == ("written", ARABIC_PARAGRAPH, 4)
    assert all(p.title.startswith("نقطة") for p in s.points)


async def test_a_model_that_keeps_to_the_wrong_language_is_given_up():
    llm = FakeLLM(lambda *_: {"paragraph": PARAGRAPH, "points": GOOD})
    s = await summarize(make_video(), PASSAGES, CUES, "en", "ar", [llm], to_target=same)
    assert (s.mode, [f.code for f in s.failed], len(llm.asked)) == ("extractive", ["BAD_OUTPUT"], 2)


def weak_in_arabic(answer) -> FakeLLM:
    llm = FakeLLM(lambda *_: answer)
    llm.into = ("en",)
    return llm


async def test_a_model_with_clumsy_arabic_writes_english_and_a_translator_the_arabic():
    arabic = {
        PARAGRAPH: ARABIC_PARAGRAPH,
        "A point.": "عنوان النقطة.",
        "They sold it.": "بيعت 900 نبتة.",
    }
    asked = []

    async def to_target(texts, lang="?"):
        asked.append((lang, texts))
        return [arabic.get(t, "تفاصيل.") for t in texts]

    sold = GOOD[3] | {"detail": "They sold it."}
    llm = weak_in_arabic({"paragraph": PARAGRAPH, "points": [*GOOD[:3], sold]})
    s = await summarize(make_video(), PASSAGES, CUES, "en", "ar", [llm], to_target=to_target)
    assert "Write in English." in llm.systems[0]
    assert (asked[0][0], len(asked[0][1]), len(llm.asked)) == ("en", 9, 1)
    assert (s.mode, s.paragraph) == ("written", ARABIC_PARAGRAPH)
    written = [p for p in s.points if p.evidence == "exact"]
    assert [p.title for p in written] == ["عنوان النقطة"] * 3
    assert all(g["quote"] in p.quote for p, g in zip(written, GOOD, strict=False))
    assert s.dropped == 1, "nobody said 900, so the translator may not say it either"


async def test_a_sentence_that_got_lost_does_not_cost_the_whole_summary():
    first, second = "Tomatoes need six hours of sun.", "Water the roots, never the leaves."
    arabic = {
        first: "تحتاج الطماطم إلى ست ساعات من الشمس.",
        "A point.": "هذه نقطة.",
        "Some detail.": "تفاصيل.",
    }

    async def to_target(texts, lang="?"):
        return [arabic.get(t, t) for t in texts]

    points = [*GOOD[:3], GOOD[3] | {"title": "Nobody could translate this title"}]
    llm = weak_in_arabic({"paragraph": f"{first} {second}", "points": points})
    s = await summarize(make_video(), PASSAGES, CUES, "en", "ar", [llm], to_target=to_target)
    assert (s.mode, s.paragraph) == ("written", arabic[first])
    assert [p.title for p in s.points if p.evidence == "exact"] == ["هذه نقطة"] * 3


async def test_about_an_arabic_video_the_same_model_writes_arabic():
    llm = weak_in_arabic({"paragraph": ARABIC_PARAGRAPH, "points": ARABIC_POINTS})
    s = await summarize(make_video(), PASSAGES, CUES, "ar", "ar", [llm], to_target=same)
    assert "Write in Modern Standard Arabic." in llm.systems[0]
    assert (s.mode, s.paragraph) == ("written", ARABIC_PARAGRAPH)


async def test_a_summary_nobody_can_translate_is_not_shown_in_the_wrong_language():
    async def nothing(texts, lang="en"):
        return texts

    llm = weak_in_arabic({"paragraph": PARAGRAPH, "points": GOOD})
    s = await summarize(make_video(), PASSAGES, CUES, "en", "ar", [llm], to_target=nothing)
    assert (s.mode, [f.code for f in s.failed]) == ("extractive", ["BAD_OUTPUT"])


async def test_a_sentence_that_continues_another_is_never_the_gist():
    talk = " ".join(
        [
            "Tomatoes need six hours of sun and plenty of water.",
            "Which ends with tomatoes that taste of sun and water and soil.",
            "Good garden soil feeds the tomatoes better than any fertiliser.",
            "Pruning side shoots gives tomatoes more light, air and water.",
        ]
    )
    cues = cues_from(talk)
    s = await summarize(
        make_video(), merge_cues(cues, target=5), cues, "en", "en", [], to_target=same
    )
    assert not any(p.quote.startswith("Which ends") for p in s.points)


async def test_ums_and_unfinished_sentences_are_never_the_gist():
    talk = " ".join(
        [
            "Um, uh, this is, uh, yeah.",
            "So, um, tomatoes need six hours of sun and plenty of water.",
            "And, uh, let's see, um...",
            "Good garden soil feeds the tomatoes better than any fertiliser.",
            "The, uh, the tomatoes, um, uh, you know.",
            "Pruning side shoots gives every plant more light and air.",
            "Uh, it was, um, uh, that, uh, right.",
            "Compost mixed into the soil in spring keeps roots healthy.",
            "Seeds planted in cold ground rot before they ever sprout.",
        ]
    )
    cues = cues_from(talk)
    s = await summarize(
        make_video(), merge_cues(cues, target=5), cues, "en", "en", [], to_target=same
    )
    shown = " ".join([s.paragraph, *(p.title for p in s.points)]).lower()
    assert not {"um", "uh", "yeah"} & set(shown.replace(",", " ").replace(".", " ").split())
    assert any(p.title.startswith("Tomatoes need six hours") for p in s.points)
    assert any(p.quote.startswith("So, um, tomatoes") for p in s.points)  # the quote is verbatim


async def test_introducing_a_guest_is_not_the_gist():
    news = " ".join(
        [
            "With us from the university campus tonight is the virus researcher Dr Lee, a warm "
            "welcome to the evening virus programme, Dr Lee.",
            "Researchers at the university built the most detailed model of the virus so far.",
            "The model shows every protein on the surface of the virus.",
            "Laboratories can use the virus model to test new medicines.",
        ]
    )
    cues = cues_from(news)
    s = await summarize(
        make_video(), merge_cues(cues, target=5), cues, "en", "en", [], to_target=same
    )
    assert "welcome" not in s.paragraph.lower()
    assert "most detailed model" in s.paragraph + " ".join(p.title for p in s.points)


def test_headline_stands_on_its_own():
    assert headline("So, um, and the, the sun matters most.", "en") == "The sun matters most."
    assert headline("طيب، بس الشمس مهمة.", "ar") == "الشمس مهمة."
    assert headline("Und so ist es.", "de") == "Und so ist es."
    assert headline("So.", "en") == "So."


@pytest.mark.parametrize(("minutes", "n"), [(3, 4), (10, 5), (30, 6), (60, 7), (120, 8)])
def test_number_of_points_grows_with_length(minutes, n):
    many = [Passage(i=i, start=i, end=i + 1, text="One. Two.") for i in range(20)]
    assert how_many(minutes * 60, many) == n


def test_tiny_transcript_is_not_padded_to_four_points():
    assert how_many(10, [Passage(i=0, start=0, end=9, text="Just one sentence here")]) == 1
