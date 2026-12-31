import itertools

import pytest
from conftest import cues_from
from zubda.models import Cue, Passage
from zubda.text import (
    align,
    clock,
    fold,
    guess_lang,
    merge_cues,
    phrases,
    sentences,
    smooth,
    speech_only,
    spread,
)


def test_fold_makes_arabic_spelling_variants_equal():
    assert fold("أَهْلًا بالمدرسةِ، إلى") == fold("اهلا بالمدرسه الي")
    assert fold("١٢٬٥٠٠") == fold("12,500") == "12500"


def test_sound_tags_are_not_speech():
    assert speech_only("[Music] hello (applause) ♪♪ [موسيقى]") == "hello"


def test_captioners_credits_are_not_speech():
    assert speech_only("Translator: A. Name Reviewer: B. Name") == ""
    assert speech_only("المترجم: A. Name المدقّق: B. Name") == ""
    assert speech_only("The translator: a hard job") == "The translator: a hard job"


def test_cues_merge_into_readable_passages():
    cues = [Cue(start=i * 2, end=i * 2 + 2, text=f"word{i} goes here") for i in range(40)]
    passages = merge_cues(cues)
    assert [p.i for p in passages] == list(range(len(passages)))
    assert all(p.end - p.start <= 28 for p in passages)
    assert " ".join(p.text for p in passages) == " ".join(c.text for c in cues)


def test_passages_prefer_to_end_with_a_sentence():
    passages = merge_cues(cues_from("One two three. Four five six. Seven eight. Nine ten.", 8))
    assert all(p.text.endswith(".") for p in passages)


def test_a_sentence_that_starts_inside_a_caption_starts_the_next_passage():
    """Captions break lines by width: "shape. The flame" is the end of one and half of another."""
    said = "The wax melts and makes a cup of that shape. The flame then draws it up the wick. " * 6
    words = said.split()
    lines = [" ".join(words[k : k + 7]) for k in range(0, len(words), 7)]
    cues = [Cue(start=i * 3, end=i * 3 + 3, text=line) for i, line in enumerate(lines)]
    passages = merge_cues(cues)
    assert len(passages) > 1
    assert all(p.text.startswith("The ") and p.text.endswith(".") for p in passages)
    assert " ".join(p.text for p in passages) == said.strip()


def test_a_sentence_too_long_for_a_passage_is_still_cut():
    cues = [Cue(start=i * 5, end=i * 5 + 5, text=f"and then part {i}") for i in range(12)]
    passages = merge_cues([Cue(start=0, end=0, text="Short."), *cues])
    assert all(p.end - p.start <= 26 for p in passages)
    assert " ".join(p.text for p in passages).endswith("and then part 11")


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("He left. She stayed.", ["He left.", "She stayed."]),
        (
            "“Why? How?” and you will know. Then go.",
            ["“Why?", "How?” and you will know.", "Then go."],
        ),
        ("He said “no.” Then he left.", ["He said “no.”", "Then he left."]),
        ("Dr. Smith of the U.S. Army knows J. Doe.", ["Dr. Smith of the U.S. Army knows J. Doe."]),
        ("Cats, dogs, etc. are fine.", ["Cats, dogs, etc. are fine."]),
        (
            "all in small letters. as some engines do.",
            ["all in small letters.", "as some engines do."],
        ),
        ("هل تعلم؟ نعم. شكرا", ["هل تعلم؟", "نعم.", "شكرا"]),
    ],
)
def test_sentences_end_where_a_reader_would_say(said, expected):
    assert sentences(said) == expected


def test_passages_break_at_long_pauses():
    cues = [Cue(start=0, end=6, text="before"), Cue(start=20, end=26, text="after")]
    assert [p.text for p in merge_cues(cues)] == ["before", "after"]


def test_overlapping_auto_captions_never_run_backwards():
    cues = [Cue(start=i * 3, end=i * 3 + 6, text=f"line {i}.") for i in range(20)]
    passages = merge_cues(cues)
    assert all(a.end <= b.start for a, b in itertools.pairwise(passages))


@pytest.mark.parametrize(
    ("said", "written"),
    [
        ("Uh, and so, um, uh, we use, um, Python.", "And so we use Python."),
        ("It's, it's a very, very good idea, um.", "It's a very good idea."),
        ("Uh-huh, they had had enough.", "Uh-huh, they had had enough."),
        ("Call 555 555 now", "Call 555 555 now"),
        ("Um", "Um"),
    ],
)
def test_smoothing_removes_ums_and_stutters_only(said, written):
    assert smooth(said, "en") == written


def test_smoothing_knows_which_language_it_is_in():
    assert smooth("أروح أروح أروح لقيت نفسي", "ar") == "أروح لقيت نفسي"
    assert smooth("um dia, um homem", "pt") == "um dia, um homem"  # "a day, a man"


def test_run_on_speech_is_cut_where_a_thought_may_end():
    run = "we planted the seeds in the cold ground because spring was late and nothing grew at all"
    parts = phrases(f"Short one. {run}", 12)
    assert parts[0] == "Short one."
    assert " ".join(parts[1:]) == run
    assert parts[2].split()[0] in {"because", "and"}
    assert all(len(p.split()) <= 12 for p in parts)


def test_spread_times_sentences_inside_a_segment():
    cues = spread("Short one. A much longer second sentence here.", 10, 20)
    assert cues[0].start == 10
    assert cues[-1].end == 20
    assert cues[1].end - cues[1].start > cues[0].end - cues[0].start


def test_human_translation_lands_on_the_right_passage():
    passages = [Passage(i=0, start=0, end=10, text="a"), Passage(i=1, start=10, end=20, text="b")]
    other = [Cue(start=1, end=4, text="أ"), Cue(start=9, end=13, text="ب"), Cue(start=15, end=18, text="ج")]  # fmt: skip
    assert align(passages, other) == {0: "أ", 1: "ب ج"}


def test_language_guess():
    assert guess_lang("the cat is on the table and it is happy") == "en"
    assert guess_lang("كيف حالك اليوم يا صديقي") == "ar"
    assert guess_lang("le chat est dans la maison avec une souris") == "fr"
    assert guess_lang("یہ ایک اچھا دن ہے اور ہم خوش ہیں") == "ur"
    assert guess_lang("Привет, как дела сегодня") == "ru"
    assert guess_lang("") is None


def test_clock():
    assert (clock(5), clock(65), clock(3725)) == ("0:05", "1:05", "1:02:05")
