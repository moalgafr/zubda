from conftest import ARABIC, ENGLISH, make_transcript
from zubda.models import Cue
from zubda.quality import drop_phantoms, judge


def lines(*texts):
    return [Cue(start=i * 5, end=i * 5 + 5, text=t) for i, t in enumerate(texts)]


def test_real_speech_passes():
    assert judge(make_transcript(ENGLISH), 60).ok
    assert judge(make_transcript(ARABIC, "ar"), 40).ok


def test_music_only_video_is_speechless():
    t = make_transcript(cues=lines("[Music]", "[Applause]", "[Music]", "oh"))
    verdict = judge(t, 300)
    assert not verdict.ok
    assert verdict.speechless


def test_a_few_stray_words_in_a_long_video_are_not_a_transcript():
    t = make_transcript(cues=lines("one two three four five six", "seven eight nine ten eleven"))
    assert judge(t, 1800).speechless


def test_very_short_clip_with_a_few_words_is_fine():
    t = make_transcript(cues=lines("All right, so here we are in front of the elephants."))
    assert judge(t, 19).ok


def test_stuck_decoder_is_rejected_but_not_called_speechless():
    t = make_transcript(cues=lines(*["and then we go to the next one"] * 30))
    verdict = judge(t, 150)
    assert not verdict.ok
    assert not verdict.speechless


def test_wrong_script_is_rejected():
    assert not judge(make_transcript(ENGLISH, "ar"), 60).ok
    assert not judge(make_transcript(ARABIC, "en"), 40).ok


def test_arabic_auto_captions_are_flagged():
    assert "arabic_auto" in judge(make_transcript(ARABIC, "ar", auto=True), 40).flags


def test_transcript_that_stops_halfway_is_flagged():
    assert "ends_early" in judge(make_transcript(ENGLISH), 600).flags


def test_phantom_credits_are_removed_only_when_alone():
    kept = drop_phantoms(
        lines(
            "ترجمة نانسي قنقر",
            "Thanks for watching!",
            "So thanks for watching the first experiment, now the second.",
            "[Music]",
        )
    )
    assert [c.text for c in kept] == [
        "So thanks for watching the first experiment, now the second."
    ]


def test_repeated_line_is_collapsed():
    kept = drop_phantoms(lines("نعم صحيح", "نعم صحيح", "نعم صحيح", "نعم صحيح", "ثم ذهبنا"))
    assert [c.text for c in kept] == ["نعم صحيح", "نعم صحيح", "ثم ذهبنا"]
