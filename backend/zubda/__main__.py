"""Command line.

python -m zubda serve                          start the web app
python -m zubda run "<youtube link>" --lang ar process one video in the terminal
python -m zubda doctor                         show what is configured and what will run
python -m zubda setup                          download the offline models (1.9 GB)
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import socket
import sys
import webbrowser
from contextlib import suppress

from .config import get_settings
from .errors import VideoError
from .models import Result
from .text import clock

ICONS = {"ok": "+", "failed": "x", "skipped": "-", "held": "~", "running": ">"}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to a legacy code page
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="zubda", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command")

    serve = commands.add_parser("serve", help="start the web app")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.add_argument("--open", action="store_true", help="open the browser once it is ready")

    run = commands.add_parser("run", help="process one video")
    run.add_argument("url")
    run.add_argument("--lang", choices=["en", "ar"], default="en", help="output language")
    run.add_argument("--without", default="", help="routes to switch off, e.g. captions,ytdlp")
    run.add_argument("--from-audio", action="store_true", help="ignore captions")
    run.add_argument("--fresh", action="store_true", help="ignore the cache")
    run.add_argument("--json", action="store_true", help="print the full result as JSON")

    commands.add_parser("doctor", help="show configuration and route health")
    commands.add_parser("setup", help="download the offline models")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    if args.command == "run":
        return asyncio.run(_run(args))
    if args.command == "doctor":
        return asyncio.run(_doctor())
    if args.command == "setup":
        return _setup()
    if args.command is None:
        args = parser.parse_args(["serve"])
    return _serve(args.host, args.port, args.open)


def _serve(host: str | None, port: int | None, browser: bool) -> int:
    import uvicorn

    s = get_settings()
    host, port = host or s.host, port or s.port
    v6 = ":" in host
    here = host in ("127.0.0.1", "0.0.0.0", "::1", "::")
    url = f"http://{'localhost' if here else f'[{host}]' if v6 else host}:{port}"
    try:
        socket.create_server((host, port), family=socket.AF_INET6 if v6 else socket.AF_INET).close()
    except OSError:
        print(
            f"Port {port} is taken. If Zubda is already running, open {url}\n"
            "Otherwise choose another port with the setting ZUBDA_PORT, for example 8080.",
            file=sys.stderr,
        )
        return 1

    class Server(uvicorn.Server):
        async def startup(self, sockets=None) -> None:
            await super().startup(sockets)
            if self.started:
                print(
                    f"Zubda is running at {url}\nTo stop it, close this window or press Ctrl+C.",
                    flush=True,
                )
                if browser:
                    webbrowser.open(url)

    app = "zubda.api:create_app"
    server = Server(uvicorn.Config(app, factory=True, host=host, port=port, log_level="warning"))
    with suppress(KeyboardInterrupt):  # Ctrl+C is how people stop it, not a crash
        server.run()
    return 0 if server.started else 1


async def _run(args) -> int:
    from .pipeline import Pipeline, Request

    pipe = Pipeline(get_settings())
    say = (lambda *_: None) if args.json else print
    last = ""

    def emit(name: str, data: dict) -> None:
        nonlocal last
        if name == "video":
            say(f"\n{data['title']}\n{data['channel']} | {clock(data['duration'])}\n")
        elif name == "attempt" and data["status"] != "running":
            took = f" {data['ms'] / 1000:.1f}s" if data["ms"] else ""
            why = " ".join(filter(None, [data["code"], data["detail"]]))
            say(f"  {ICONS[data['status']]} {data['label']:<30}{data['status']}{took}  {why}")
        elif name == "progress" and data["done"] is not None:
            line = f"    {data['step']} {data['done']:.0%}"
            if line != last and round(data["done"] * 100) % 10 == 0:
                say(f"{line} {data['note']}")
                last = line

    try:
        lost = frozenset(filter(None, args.without.split(",")))
        req = Request(args.url, args.lang, lost, args.from_audio, args.fresh)
        result = await pipe.run(req, emit)
    except VideoError as e:
        m = e.message
        print(f"\n{m.title_en} [{e.code}]\n{m.help_en}", file=sys.stderr)
        return 1
    finally:
        await pipe.close()
    print(result.model_dump_json(indent=2)) if args.json else _show(result)
    return 0


def _show(r: Result) -> None:
    print(f"\n{r.summary.paragraph}\n")
    for p in r.summary.points:
        print(f"  {clock(p.start):>8}  {p.title}{': ' + p.detail if p.detail else ''}")
    t = r.run.timings
    print(f"\nText source   {r.transcript.origin.replace('_', ' ')}: {r.transcript.detail}")
    print(f"Languages     {r.transcript.lang} -> {r.lang} ({r.translation.status})")
    print(f"Summary       {r.summary.mode}, {r.summary.engine}")
    for f in r.summary.failed:
        print(f"              {f.label} was tried and failed: {f.code}")
    if r.cached:
        print(f"Time          {r.served_ms} ms, from cache")
    else:
        print(
            f"Time          {t.total_ms / 1000:.1f}s (transcript {t.transcript_ms / 1000:.1f}s, "
            f"translation {t.translation_ms / 1000:.1f}s, summary {t.summary_ms / 1000:.1f}s)"
        )
    print(f"Cost          ${r.run.cost_usd:.4f} (hosted equivalent ${r.run.estimate_usd:.4f})")


async def _doctor() -> int:
    from .pipeline import Pipeline
    from .sources import all_sources

    s = get_settings()
    pipe = Pipeline(s)
    print("Transcript routes, in order (Arabic order:", s.routes_ar + ")")
    sources = all_sources()
    for name in s.routes.split(","):
        source = sources[name.strip()]
        why = source.ready(s)
        until = pipe.breakers.open_until(*source.upstreams)
        state = why or ("paused after being refused" if until else "ready")
        print(f"  {'-' if why else '+'} {source.label:<30} {state}")
    print("Language engines, in order")
    for e in pipe.engines:
        why = e.ready()
        print(f"  {'-' if why else '+'} {e.label:<30} {why or e.model('summary')}")
    print("  + Offline (OPUS-MT, LexRank)     always available")
    await pipe.close()
    return 0


def _setup() -> int:
    from . import local
    from .asr import nano
    from .llm import offline_mt

    print(f"Speech recognition ({nano.SIZE_MB} MB)...")
    local.download(nano.REPO, nano.REVISION, nano.FILES)
    for (a, b), (weights, w, tokenizer, t) in offline_mt.MODELS.items():
        print(f"Translation {a} to {b} ({offline_mt.SIZE_MB} MB)...")
        local.download(weights, w, offline_mt.WEIGHTS)
        local.download(tokenizer, t, offline_mt.TOKENIZER)
    print("Whisper base, for language detection (145 MB)...")
    from faster_whisper import download_model

    download_model(get_settings().whisper_model)
    print("Done. Zubda now works without any API key.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
