import asyncio
import json
import re
import threading

import pytest
from conftest import FakeLLM, FakeSource, make_transcript, make_video
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_pipeline import ID, URL, FakeYouTube, writer
from zubda.api import create_app
from zubda.breaker import Breakers
from zubda.errors import SourceError, VideoError
from zubda.export import export
from zubda.models import Result
from zubda.pipeline import Pipeline
from zubda.router import Router
from zubda.store import Store


@pytest.fixture
def serve(settings):
    """A running app whose routes, YouTube and language model are fakes."""
    open_clients = []

    def make(sources=None, video=None):
        sources = sources or [FakeSource("captions", make_transcript())]
        settings.routes = settings.routes_ar = ",".join(s.id for s in sources)
        store = Store(":memory:")
        pipe = Pipeline(
            settings,
            store,
            youtube=FakeYouTube(video or make_video()),
            router=Router({s.id: s for s in sources}, Breakers(store), settings),
            llms=[FakeLLM(writer)],
        )
        client = TestClient(create_app(settings, pipe))
        client.__enter__()
        client.pipe = pipe
        open_clients.append(client)
        return client

    yield make
    for c in open_clients:
        c.__exit__(None, None, None)


def follow(client, job_id, **headers) -> list[tuple[int, str, dict]]:
    body = client.get(f"/api/jobs/{job_id}/events", headers=headers).text
    found = re.findall(r"id: (\d+)\nevent: (\w+)\ndata: (.*)\n\n", body)
    return [(int(i), name, json.loads(data)) for i, name, data in found]


def test_run_then_cache(serve):
    c = serve()
    r = c.post("/api/jobs", json={"url": URL, "lang": "ar"})
    assert r.status_code == 202
    events = follow(c, r.json()["id"])
    names = [n for _, n, _ in events]
    assert names[-1] == "result"
    assert {"video", "attempt", "transcript", "lines", "translation", "summary"} <= set(names)
    assert events[-1][2]["run"]["cost_usd"] > 0

    again = c.post("/api/jobs", json={"url": URL, "lang": "ar"}).json()
    assert again["status"] == "done"
    assert again["result"]["cached"]
    assert c.get("/api/history").json()[0]["id"] == ID

    by_link = c.get(f"/api/results/{ID}?lang=ar").json()
    assert by_link["cached"]
    assert by_link["served_ms"] >= 1
    assert by_link["run"] == again["result"]["run"], "the first run's figures stay visible"


def test_reconnecting_client_resumes_where_it_stopped(serve):
    c = serve()
    job = c.post("/api/jobs", json={"url": URL}).json()["id"]
    everything = follow(c, job)
    rest = follow(c, job, **{"Last-Event-ID": "3"})
    assert [i for i, _, _ in rest] == [i for i, _, _ in everything[3:]]


def test_bad_link_is_refused_in_both_languages(serve):
    r = serve().post("/api/jobs", json={"url": "https://vimeo.com/1"})
    assert r.status_code == 400
    error = r.json()["error"]
    assert error["code"] == "INVALID_URL"
    assert error["title"]["en"]
    assert error["title"]["ar"]


def test_private_video_ends_the_stream_with_a_reason(serve):
    c = serve(video=VideoError("VIDEO_PRIVATE"))
    job = c.post("/api/jobs", json={"url": URL}).json()["id"]
    _, name, data = follow(c, job)[-1]
    assert (name, data["code"]) == ("failed", "VIDEO_PRIVATE")
    assert c.get(f"/api/results/{ID}").status_code == 404


def test_crash_is_reported_without_internals(serve):
    class Broken(FakeYouTube):
        async def probe(self, video_id):
            raise RuntimeError("secret path C:/x")

    c = serve()
    c.pipe.youtube = Broken(None)
    job = c.post("/api/jobs", json={"url": URL}).json()["id"]
    _, name, data = follow(c, job)[-1]
    assert (name, data["code"]) == ("failed", "INTERNAL")
    assert "secret" not in json.dumps(data)


def test_same_request_joins_the_running_job_and_can_be_cancelled(serve):
    async def slow(_):
        await asyncio.sleep(30)

    c = serve([FakeSource("captions", slow, limit=60)])
    first, second = (c.post("/api/jobs", json={"url": URL}).json()["id"] for _ in range(2))
    other = c.post("/api/jobs", json={"url": URL, "lang": "ar"}).json()["id"]
    assert first == second != other
    assert c.delete(f"/api/jobs/{first}").json() == {"cancelled": True}
    assert follow(c, first)[-1][2]["code"] == "CANCELLED"
    c.delete(f"/api/jobs/{other}")


def test_a_run_that_is_stopping_is_not_joined(serve):
    began = threading.Event()

    async def stubborn(_):
        began.set()
        try:
            await asyncio.sleep(30)
        finally:
            await asyncio.sleep(1)

    c = serve([FakeSource("captions", stubborn, limit=60)])
    first = c.post("/api/jobs", json={"url": URL}).json()["id"]
    assert began.wait(5)
    c.delete(f"/api/jobs/{first}")
    assert c.get("/api/jobs", params={"video": ID, "lang": "en"}).json() == {"id": None}
    second = c.post("/api/jobs", json={"url": URL}).json()["id"]
    assert second != first
    c.delete(f"/api/jobs/{second}")


def test_a_reloaded_page_finds_the_run_it_was_watching(serve):
    async def slow(_):
        await asyncio.sleep(30)

    def look(lang):
        return c.get("/api/jobs", params={"video": ID, "lang": lang}).json()

    c = serve([FakeSource("captions", slow, limit=60)])
    job = c.post("/api/jobs", json={"url": URL, "lang": "ar"}).json()["id"]
    assert look("en") == {"id": None}
    assert (look("ar")["id"], look("ar")["ask"]["url"]) == (job, ID)
    c.delete(f"/api/jobs/{job}")
    follow(c, job)
    assert look("ar") == {"id": None}


def test_unknown_job(serve):
    assert serve().get("/api/jobs/nope").status_code == 404


def test_system_reports_health_but_never_keys(serve, settings):
    settings.groq_api_key = SecretStr("gsk-very-secret")
    c = serve([FakeSource("captions", SourceError("BLOCKED")), FakeSource("supadata", make_transcript())])  # fmt: skip
    follow(c, c.post("/api/jobs", json={"url": URL}).json()["id"])
    r = c.get("/api/system")
    assert "very-secret" not in r.text
    routes = {x["id"]: x for x in r.json()["routes"]}
    assert routes["captions"]["origin"] == "captions"
    assert routes["supadata"]["unavailable"] == "no API key"


def test_paused_route_can_be_resumed(serve):
    c = serve()
    c.pipe.breakers.failure("youtube-captions", "BLOCKED")
    assert c.get("/api/system").json()["routes"][0]["paused_until"]
    assert c.post("/api/routes/captions/resume").status_code == 200
    assert c.get("/api/system").json()["routes"][0]["paused_until"] is None
    assert c.post("/api/routes/unknown/resume").status_code == 404


def test_downloads(serve):
    c = serve()
    follow(c, c.post("/api/jobs", json={"url": URL, "lang": "ar"}).json()["id"])
    base = f"/api/results/{ID}/export?lang=ar"
    srt = c.get(f"{base}&format=srt")
    assert srt.text.startswith("1\n00:00:00,000 --> 00:00:06,000\nWelcome back")
    assert f'filename="{ID}.en.srt"' in srt.headers["content-disposition"]
    vtt = c.get(f"{base}&format=vtt&text=translation")
    assert vtt.text.startswith("WEBVTT\n\n00:00:00.000 --> ")
    assert "ترجمة" in vtt.text
    r = Result.model_validate(c.get(f"{base}&format=json").json())
    assert r.video.id == ID
    page = c.get(f"{base}&format=md").text
    assert "&t=12s" in page
    assert "\n  > at least six hours of sun\n" in page  # the words behind a point
    assert "| language model gemini-3.5-flash-lite |" in page
    r.run.timings.total_ms = 630_220
    assert "| 10 min 30 s |" in export(r, "md")
    assert c.get(f"{base}&format=txt").text.startswith("[0:00] ")
    assert c.get(f"{base}&format=exe").status_code == 422


def test_forgetting_a_video_removes_everything_about_it(serve):
    c = serve()
    follow(c, c.post("/api/jobs", json={"url": URL}).json()["id"])
    c.delete(f"/api/results/{ID}")
    assert c.get(f"/api/results/{ID}").status_code == 404
    assert c.pipe.store.transcript(ID) is None


def test_security_headers(serve):
    h = serve().get("/api/health").headers
    assert "default-src 'self'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"


def test_unknown_export_format():
    with pytest.raises(ValueError):
        export(None, "exe")
