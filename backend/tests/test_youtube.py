import json

import httpx
import pytest
import respx
from zubda.errors import VideoError
from zubda.youtube import YouTube, classify, parse_video_id

ID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        ID,
        f"https://www.youtube.com/watch?v={ID}",
        f"youtube.com/watch?v={ID}&t=30s&list=PL123",
        f"https://m.youtube.com/watch?feature=share&v={ID}",
        f"https://music.youtube.com/watch?v={ID}",
        f"https://youtu.be/{ID}?si=abc",
        f"https://www.youtube.com/shorts/{ID}",
        f"https://www.youtube.com/live/{ID}?feature=shared",
        f"https://www.youtube-nocookie.com/embed/{ID}",
        f"  https://youtu.be/{ID}  ",
    ],
)
def test_accepts_every_shape_of_video_link(url):
    assert parse_video_id(url) == ID


@pytest.mark.parametrize(
    "url",
    [
        "",
        "hello",
        "https://vimeo.com/123456",
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/@channel",
        f"https://evil.example/watch?v={ID}",
        f"https://youtube.com.evil.example/watch?v={ID}",
        "https://youtu.be/short",
        "http://127.0.0.1:8000/watch?v=" + ID,
    ],
)
def test_rejects_everything_else(url):
    with pytest.raises(VideoError) as e:
        parse_video_id(url)
    assert e.value.code == "INVALID_URL"


@pytest.mark.parametrize(
    ("status", "reason", "code"),
    [
        ("OK", "", None),
        ("LOGIN_REQUIRED", "Private video", "VIDEO_PRIVATE"),
        ("LOGIN_REQUIRED", "Sign in to confirm your age", "AGE_RESTRICTED"),
        # The one that matters: a refused *server* must not look like a private *video*.
        ("LOGIN_REQUIRED", "Sign in to confirm you\u2019re not a bot", "BLOCKED"),
        ("ERROR", "This video is unavailable", "VIDEO_NOT_FOUND"),
        ("ERROR", "This video has been removed by the uploader", "VIDEO_REMOVED"),
        ("ERROR", "This video is no longer available because the account was terminated",
         "VIDEO_REMOVED"),
        ("UNPLAYABLE", "Video unavailable", "VIDEO_UNAVAILABLE"),
        ("UNPLAYABLE", "Join this channel to get access to members-only content", "MEMBERS_ONLY"),
        ("LIVE_STREAM_OFFLINE", "This live event will begin in 3 hours.", "LIVE_NOT_ENDED"),
    ],
)  # fmt: skip
def test_classifies_youtubes_answers(status, reason, code):
    assert classify(status, reason) == code


def page(player: dict) -> str:
    return f"<html><script>var ytInitialPlayerResponse = {json.dumps(player)};</script></html>"


def player(tracks=(), audio=(), **details) -> dict:
    return {
        "playabilityStatus": {"status": "OK"},
        "videoDetails": {"title": "T", "author": "A", "lengthSeconds": "61"} | details,
        "captions": {
            "playerCaptionsTracklistRenderer": {
                "captionTracks": [
                    {"languageCode": lang} | ({"kind": "asr"} if auto else {})
                    for lang, auto in tracks
                ],
                "audioTracks": [{"audioTrackId": a} for a in audio],
            }
        },
    }


@respx.mock
async def test_spoken_language_ignores_ai_dubs(settings):
    """YouTube adds an auto-caption track for every dub; only ``.4`` is the original."""
    tracks = [("ar", True), ("bn", True), ("en", True), ("en-US", False)]
    respx.get(url__startswith="https://www.youtube.com/watch").respond(
        text=page(player(tracks, audio=["ar.10", "bn.10", "en-US.4"]))
    )
    yt = YouTube(settings)
    video = await yt.probe(ID)
    await yt.close()
    assert video.spoken == "en"
    assert video.duration == 61
    assert len(video.tracks) == 4


@respx.mock
async def test_no_caption_tracks_is_a_fact_not_unknown(settings):
    respx.get(url__startswith="https://www.youtube.com/watch").respond(text=page(player()))
    yt = YouTube(settings)
    video = await yt.probe(ID)
    await yt.close()
    assert video.tracks == []
    assert video.spoken is None


@respx.mock
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (403, "VIDEO_PRIVATE"),
        (404, "VIDEO_NOT_FOUND"),
        (400, "VIDEO_NOT_FOUND"),
        (200, "YOUTUBE_UNREACHABLE"),  # a sign-in page of the network, not an answer
    ],
)
async def test_bot_check_falls_back_to_oembed(settings, status, code):
    blocked = {
        "playabilityStatus": {
            "status": "LOGIN_REQUIRED",
            "reason": "Sign in to confirm you're not a bot",
        }
    }
    respx.get(url__startswith="https://www.youtube.com/watch").respond(text=page(blocked))
    respx.get(url__startswith="https://www.youtube.com/oembed").respond(status)
    yt = YouTube(settings)
    with pytest.raises(VideoError) as e:
        await yt.probe(ID)
    await yt.close()
    assert e.value.code == code


@respx.mock
async def test_bot_check_on_a_public_video_still_gives_a_title(settings):
    respx.get(url__startswith="https://www.youtube.com/watch").respond(429)
    respx.get(url__startswith="https://www.youtube.com/oembed").respond(
        json={"title": "Hello", "author_name": "Me"}
    )
    yt = YouTube(settings)
    video = await yt.probe(ID)
    await yt.close()
    assert (video.title, video.tracks) == ("Hello", None)


@respx.mock
async def test_offline_server_is_not_blamed_on_the_video(settings):
    respx.get(url__startswith="https://www.youtube.com/watch").mock(
        side_effect=httpx.ConnectError("down")
    )
    yt = YouTube(settings)
    with pytest.raises(VideoError) as e:
        await yt.probe(ID)
    await yt.close()
    assert e.value.code == "YOUTUBE_UNREACHABLE"


@respx.mock
async def test_running_live_stream(settings):
    respx.get(url__startswith="https://www.youtube.com/watch").respond(
        text=page(player(isLive=True))
    )
    yt = YouTube(settings)
    with pytest.raises(VideoError) as e:
        await yt.probe(ID)
    await yt.close()
    assert e.value.code == "LIVE_NOT_ENDED"
