import pytest
from zubda.llm import offline_mt
from zubda.llm.offline_mt import Phrase

SAID = "Here is a cup of wax. It has a bad shape. The flame burns above it."


@pytest.fixture
def translated(monkeypatch):
    """Translate with a stand-in for the model: ``answers`` maps a phrase to (text, sureness),
    and ``wide`` to what a wider search finds."""

    def run(texts, answers, wide=None, source="en"):
        def engine(phrases, beam):
            known = answers | (wide or {}) if beam > 2 else answers
            return [Phrase(p, *known.get(p, (f"<{p}>", -0.4))) for p in phrases]

        monkeypatch.setattr(offline_mt.local.slot, "get", lambda *_: engine)
        out = {}
        monkeypatch.setattr(offline_mt, "_SHORT", 0)  # start with the narrow search
        offline_mt.translate(texts, source, "en", out.__setitem__)  # the stand-in writes English
        return out

    return run


def test_every_text_is_translated_phrase_by_phrase(translated):
    lines = translated([SAID, "And one more."], {})
    assert lines[0].count("<") == 3
    assert lines[1] == "<And one more.>"


@pytest.mark.parametrize("sure", [-1.1, -1.6])
def test_an_unsure_phrase_is_said_again_with_a_neighbour(translated, sure):
    answers = {
        "It has a bad shape.": ("He narrated from him.", sure),
        "Here is a cup of wax. It has a bad shape.": ("A cup of wax, and it is misshapen.", -0.5),
        "It has a bad shape. The flame burns above it.": ("Bad is it, the flame above.", -0.8),
    }
    line = translated([SAID], answers)[0]
    assert line == "A cup of wax, and it is misshapen. <The flame burns above it.>"


def test_sounding_surer_by_leaving_something_out_does_not_count(translated):
    answers = {
        "It has a bad shape.": ("It is misshapen.", -1.1),
        "Here is a cup of wax. It has a bad shape.": ("Here is a cup of wax.", -0.2),
        "It has a bad shape. The flame burns above it.": ("The flame burns above it.", -0.2),
    }
    line = translated([SAID], answers)[0]
    assert line == "<Here is a cup of wax.> It is misshapen. <The flame burns above it.>"


def test_a_phrase_without_neighbours_gets_a_wider_search(translated):
    lost, found = ("He narrated from him.", -1.6), ("It is misshapen.", -0.8)
    alone = "It has a bad shape."
    assert translated([alone], {alone: lost}, wide={alone: found}) == {0: "It is misshapen."}


def test_a_text_the_model_is_lost_in_stays_untranslated(translated):
    lost = "It has a bad shape."
    lines = translated([lost, "And one more."], {lost: ("He narrated from him.", -1.6)})
    assert lines == {1: "<And one more.>"}


def test_a_line_that_lost_its_not_is_not_the_one_to_use():
    said = "The flame never goes into the wax."
    lost, kept = "اللهب أبدا يذهب إلى الشمع.", "اللهب لا يذهب أبدا إلى الشمع."
    answers = [Phrase(said, lost, -0.4), Phrase(said, kept, -0.6)]
    assert offline_mt._chosen(answers, "en", "ar") == answers[1]
    assert offline_mt._chosen(answers[:1], "en", "ar").sure == offline_mt._LOST


@pytest.mark.parametrize(
    ("said", "line", "pair"),
    [
        ("No matter how you light it, it burns.", "مهما أشعلتها فإنها تحترق.", ("en", "ar")),
        ("It burns without smoke.", "تحترق بدون دخان.", ("en", "ar")),
        ("It burns without smoke.", "تحترق دون دخان.", ("en", "ar")),
        ("لا بد أن نبدأ الآن.", "We have to start now.", ("ar", "en")),
        ("لا يحدث هذا إلا في الشتاء.", "This only happens in winter.", ("ar", "en")),
        ("لا أستطيع النوم.", "I am unable to sleep.", ("ar", "en")),
        ("ألم شديد في الصدر.", "A severe pain in the chest.", ("ar", "en")),
        ("حلوة، مش كده؟", "Nice, right?", ("ar", "en")),
    ],
)
def test_there_are_many_ways_to_say_not(said, line, pair):
    answer = Phrase(said, line, -0.4)
    assert offline_mt._chosen([answer], *pair) == answer


def test_the_gulf_word_for_not_is_put_into_standard_arabic(translated):
    said = ["مو لازم نكون مثاليين.", "سجل مو صلاح هدفا."]
    lines = translated(said, {}, source="ar")
    assert lines == {0: "<ليس لازم نكون مثاليين.>", 1: "<سجل مو صلاح هدفا.>"}


def test_lines_lose_words_nobody_said():
    said = "We led Google Brain for two and a half hours and it grew"
    line = "قدنا Google Brain لاثنين Meme ونصف ساعة وقد نما it"
    kept = "قدنا Google Brain لاثنين ونصف ساعة وقد نما"
    assert offline_mt.without_strays(said, line) == kept
