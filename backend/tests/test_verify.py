import pytest
from conftest import ARABIC, ENGLISH, cues_from
from zubda.models import Cue, Passage
from zubda.text import merge_cues
from zubda.verify import as_said, locate, missing_numbers, moment

EN = merge_cues(cues_from(ENGLISH), target=5)
AR = merge_cues(cues_from(ARABIC), target=5)


def test_exact_quote_in_the_cited_passage():
    assert locate("at least six hours of sun", 2, EN) == (2, "exact")


def test_punctuation_and_case_do_not_matter():
    assert locate("Water the ROOTS never the leaves", 3, EN)[1] == "exact"


def test_arabic_quote_matches_across_spelling_variants():
    index, evidence = locate("تحتاج الطماطم الى ست ساعات", 0, AR)
    assert "الشمس" in AR[index].text
    assert evidence == "exact"


def test_wrong_passage_number_is_corrected():
    assert locate("Good soil matters more than fertiliser", 0, EN)[0] == 4


def test_quote_running_over_a_passage_boundary():
    assert locate("fully red", 0, EN) is None  # two words prove nothing
    assert locate("sun every day. Water the roots", 2, EN) == (2, "exact")


def test_small_misspelling_is_close():
    assert locate("Mix composte into the bed two weeks before", 5, EN) == (5, "close")


@pytest.mark.parametrize(
    "quote",
    [
        "tomatoes were first grown in Mexico by the Aztecs",
        "you should fertilise the plants every single day",
        "النباتات تحتاج إلى أضواء صناعية قوية جدا",
        "",
    ],
)
def test_invented_quotes_are_not_found(quote):
    assert locate(quote, 3, EN) is None


def test_the_quote_shown_is_what_was_said_not_what_the_model_wrote():
    assert as_said("Mix composte into the bed two week before", 5, EN).startswith(
        "Mix compost into the bed two weeks before"
    )
    lesson = [
        Passage(i=0, start=0, end=9, text="أما الثاني فهو الغشاء الداخلي، والثانية الأكسدة."),
        Passage(i=1, start=9, end=12, text="I don't think it's easy, do you?"),
    ]
    assert as_said("أما الثانية فهو الغشاء الداخلي", 0, lesson) == "أما الثاني فهو الغشاء الداخلي"
    assert as_said("i dont think its easy", 1, lesson) == "I don't think it's easy"


def test_timestamp_comes_from_the_caption_not_the_passage():
    passage = Passage(i=0, start=0, end=20, text="first part here then the key idea is this")
    cues = [
        Cue(start=0, end=8, text="first part here"),
        Cue(start=8, end=20, text="then the key idea is this"),
    ]
    assert moment("the key idea is this", passage, cues) == 8


def test_numbers_must_have_been_said():
    said = "we raised 12,500 dollars in 2019 from twenty people and seventy five shops"
    assert missing_numbers("They raised 12,500 dollars from 20 people and 75 shops.", said) == []
    assert missing_numbers("They raised 15,000 dollars in 2021.", said) == ["15000", "2021"]
    assert missing_numbers("جمعوا ١٢٬٥٠٠ دولار", said) == []


def test_a_digit_in_a_name_is_not_a_number():
    said = "the water and the carbon dioxide leave the cell"
    assert missing_numbers("H2O and CO2 leave the cell, as in v1.5.", said) == []
    assert missing_numbers("They leave after 1.5 hours, و20 دقيقة.", said) == ["1.5", "20"]
