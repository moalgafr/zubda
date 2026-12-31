import sqlite3
import time

from conftest import make_transcript, make_video
from zubda.breaker import BLOCKED_FIRST, Breakers
from zubda.store import Pieces, Store


class Clock:
    def __init__(self):
        self.t = time.time()

    def __call__(self):
        return self.t


def test_block_pauses_and_the_pause_doubles(store):
    clock = Clock()
    b = Breakers(store, clock)
    b.failure("yt", "BLOCKED")
    assert b.open_until("yt") == clock.t + BLOCKED_FIRST
    clock.t += BLOCKED_FIRST + 1
    assert b.open_until("yt") is None  # one trial request is allowed again
    b.failure("yt", "BLOCKED")
    assert b.open_until("yt") == clock.t + 2 * BLOCKED_FIRST
    clock.t += 2 * BLOCKED_FIRST + 1
    b.success("yt")
    b.failure("yt", "BLOCKED")
    assert b.open_until("yt") == clock.t + BLOCKED_FIRST


def test_single_hiccup_does_not_pause_a_route(store):
    b = Breakers(store)
    b.failure("x", "UPSTREAM")
    b.failure("x", "TIMEOUT")
    assert b.open_until("x") is None
    b.failure("x", "UPSTREAM")
    assert b.open_until("x")


def test_retry_after_is_respected(store):
    clock = Clock()
    b = Breakers(store, clock)
    b.failure("groq", "QUOTA", retry_after=42)
    assert b.open_until("groq") == clock.t + 42


def test_missing_captions_say_nothing_about_health(store):
    b = Breakers(store)
    for _ in range(5):
        b.failure("yt", "NO_CAPTIONS")
    assert b.open_until("yt") is None


def test_breaker_survives_a_restart(tmp_path):
    first = Store(tmp_path / "z.db")
    Breakers(first).failure("yt", "BLOCKED")
    first.close()
    second = Store(tmp_path / "z.db")
    assert Breakers(second).open_until("yt")
    second.close()


def test_transcript_round_trip_and_expiry(tmp_path):
    s = Store(tmp_path / "z.db")
    video, transcript = make_video(), make_transcript()
    s.save_transcript(video, transcript)
    assert s.transcript(video.id) == (video, transcript)
    s._run("UPDATE transcripts SET created = created - 31 * 86400")
    assert s.transcript(video.id) is None
    s.purge()
    assert s._run("SELECT COUNT(*) n FROM transcripts")[0]["n"] == 0
    s.close()


def test_unfinished_work_survives_a_restart(tmp_path):
    first = Store(tmp_path / "z.db")
    Pieces(first, "v", "transcript").save("nano ar", "piece 1", "كلمات")
    first.close()

    second = Store(tmp_path / "z.db")
    pieces = Pieces(second, "v", "transcript")
    assert pieces.load("nano ar") == {"piece 1": "كلمات"}
    assert pieces.load("whisper ar") == {}, "another model may have heard something else"
    assert Pieces(second, "v", "translation en").load("nano ar") == {}
    assert Pieces(second, "w", "transcript").load("nano ar") == {}

    pieces.clear()
    assert pieces.load("nano ar") == {}
    second.close()


def test_unfinished_work_is_not_kept_for_good(store):
    pieces = Pieces(store, "v", "transcript")
    pieces.save("nano ar", "piece 1", "words")
    store._run("UPDATE pieces SET created = created - 31 * 86400")
    assert pieces.load("nano ar") == {}
    store.purge()
    assert store._run("SELECT COUNT(*) n FROM pieces")[0]["n"] == 0
    pieces.save("nano ar", "piece 1", "words")
    store.forget("v")
    assert pieces.load("nano ar") == {}


def test_cache_file_from_an_older_version_is_rebuilt(tmp_path):
    old = sqlite3.connect(tmp_path / "z.db")
    old.execute("CREATE TABLE results (video_id TEXT, lang TEXT, body TEXT)")
    old.commit()
    old.close()
    s = Store(tmp_path / "z.db")
    assert s.result("v", "en") is None
    assert s.history() == []
    s.close()


def test_known_failures_expire(store):
    store.save_failure("v", "VIDEO_PRIVATE", "", 60)
    assert store.failure("v") == ("VIDEO_PRIVATE", "")
    store.save_failure("v", "VIDEO_PRIVATE", "", -1)
    assert store.failure("v") is None
