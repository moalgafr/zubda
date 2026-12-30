"""Run the test videos through the real pipeline and record what happened.

    python tools/matrix.py                      every case (long: two are over an hour)
    python tools/matrix.py r_Yrf3KmgdU rain     only cases whose id or description matches
    python tools/matrix.py --table              print docs/evidence/runs.json as Markdown

Each case runs without the cache, then is asked for once more to time the cache. Results are
merged into docs/evidence/runs.json, so cases can be run in batches. A run in which YouTube
refused us is filed next to the normal one, not over it. Only measurements are stored, never
the videos' text.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from zubda.config import get_settings  # noqa: E402
from zubda.errors import VideoError  # noqa: E402
from zubda.pipeline import Pipeline, Request  # noqa: E402

OUT = ROOT / "docs" / "evidence" / "runs.json"
CAPTION_ROUTES = "captions,ytdlp,supadata"
REFUSED = ":refused"
#: YouTube turned us away in this run, or so recently that we did not ask again.
REFUSALS = {"BLOCKED", "COOLING"}


@dataclass(frozen=True)
class Case:
    id: str
    lang: str
    what: str
    without: str = ""

    @property
    def key(self) -> str:
        return ":".join(filter(None, (self.id, self.lang, self.without)))


CASES = [
    Case("arj7oStGLkU", "ar", "English talk, captions by people"),
    Case("lgyPlO5ydSU", "en", "Arabic talk, captions by people"),
    Case("foBHMKhSHu4", "en", "Arabic talk, automatic captions only"),
    Case("r_Yrf3KmgdU", "en", "Arabic news report, no captions"),
    Case("Dgj9fQYbCZY", "en", "Arabic talk in Egyptian dialect, no captions"),
    Case("now2Yu5WduU", "ar", "Arabic talk, no captions, answered in Arabic"),
    Case("dh0pJdgY6Lc", "ar", "English talk, no captions"),
    Case("HLDiiaXmg5o", "en", "Arabic lecture in demo.html, automatic captions only"),
    Case("6W0MHZ4jb4A", "ar", "English lecture in demo.html, captions by people"),
    Case("jGwO_UgTS7I", "ar", "English lecture over an hour, captions by people"),
    Case("6GI89f8TuCc", "ar", "Arabic podcast over an hour, captions by people"),
    Case("jGwO_UgTS7I", "en", "The same lecture, caption routes switched off", CAPTION_ROUTES),
    Case("vw8WxcIoixY", "en", "Rain, no speech"),
    Case("yZIXLfi8CZQ", "en", "Private"),
    Case("6SJNVb0GnPI", "en", "Removed"),
    Case("HtVdAasjOgU", "en", "Age-restricted"),
    Case("Q39EVAstoRM", "en", "Does not exist"),
]


async def measure(pipe: Pipeline, case: Case) -> dict:
    without = frozenset(filter(None, case.without.split(",")))
    record: dict = {
        "id": case.id,
        "asked": case.lang,
        "what": case.what,
        "without": case.without,
        "when": time.strftime("%Y-%m-%d %H:%M"),
    }
    attempts: list[dict] = []

    def emit(event: str, data: dict) -> None:
        if event == "attempt" and data["status"] != "running":
            attempts.append(data)
            print(
                f"    {data['label']}: {data['status']} {data['code']} {data['ms']} ms", flush=True
            )
        if event == "video":
            record.update(title=data["title"], minutes=round(data["duration"] / 60, 1))

    began = time.perf_counter()
    try:
        r = await pipe.run(Request(case.id, case.lang, without, fresh=True), emit)
    except VideoError as e:
        record |= {"outcome": e.code, "seconds": {"total": round(time.perf_counter() - began, 1)}}
        record["attempts"] = _short(attempts)
        return record

    t = r.run.timings
    seconds = {
        "look_up": t.probe_ms,
        "transcript": t.transcript_ms,
        "translation": t.translation_ms,
        "summary": t.summary_ms,
        "total": t.total_ms,
    }
    record |= {
        "outcome": "ok",
        "spoken": r.transcript.lang,
        "source": r.transcript.origin,
        "route": r.transcript.route,
        "detail": r.transcript.detail,
        "flags": r.transcript.flags,
        "attempts": _short(attempts),
        "words": sum(len(p.text.split()) for p in r.passages),
        "passages": len(r.passages),
        "translation": {"status": r.translation.status, "engine": r.translation.engine},
        "summary": {
            "mode": r.summary.mode,
            "engine": r.summary.engine,
            "points": len(r.summary.points),
            "evidence": dict(Counter(p.evidence for p in r.summary.points)),
            "dropped": r.summary.dropped,
        },
        "seconds": {k: round(ms / 1000, 1) for k, ms in seconds.items()},
        "cost_usd": r.run.cost_usd,
        "hosted_estimate_usd": round(r.run.estimate_usd, 4),
    }
    if not without and (hit := pipe.cached(Request(case.id, case.lang))):
        record["cached_ms"] = hit.served_ms
    return record


def _short(attempts: list[dict]) -> list[dict]:
    return [{k: a[k] for k in ("route", "status", "code", "ms") if a[k]} for a in attempts]


def load() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}


async def run(cases: list[Case]) -> None:
    pipe = Pipeline(get_settings())
    try:
        for case in cases:
            print(f"{case.id} -> {case.lang}  {case.what}", flush=True)
            record = await measure(pipe, case)
            refused = any(a.get("code") in REFUSALS for a in record["attempts"])
            runs = load() | {case.key + REFUSED * refused: record}
            OUT.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(runs, ensure_ascii=False, indent=1)
            OUT.write_text(text + "\n", encoding="utf-8", newline="\n")
            print(f"    {record['outcome']} in {record['seconds']['total']} s", flush=True)
    finally:
        await pipe.close()


def took(seconds: float) -> str:
    whole = round(seconds)
    if whole >= 100:
        return f"{whole // 60} min {whole % 60} s"
    return f"{seconds:.1f} s" if seconds >= 0.1 else "under 0.1 s"


def table() -> str:
    """Two Markdown tables: videos with speech, and videos that must end with a reason."""
    done = ["Video,Length,Output,Text from,Transcript,Translation,Summary,Total,Again,Hosted price"]
    ended = ["Video,Ends with,After"]
    runs = load()
    for case, note in itertools.product(CASES, ("", REFUSED)):
        r = runs.get(case.key + note)
        if r is None:
            continue
        name = f"[{case.what}](https://www.youtube.com/watch?v={case.id})"
        s = r["seconds"]
        if r["outcome"] != "ok":
            ended.append(f"{name}|`{r['outcome']}`|{took(s['total'])}")
            continue
        cells = [
            name + "; YouTube refused us" * bool(note),
            f"{r['minutes']} min",
            {"ar": "Arabic", "en": "English"}[case.lang],
            r["detail"] if r["source"] == "captions" else "speech recognition",
            took(s["transcript"]),
            "not needed" if r["translation"]["status"] == "not_needed" else took(s["translation"]),
            took(s["summary"]),
            took(s["total"]),
            f"{r['cached_ms']} ms" if "cached_ms" in r else "not measured",
            f"${r['hosted_estimate_usd']:.2f}",
        ]
        done.append("|".join(cells))

    def markdown(rows: list[str]) -> str:
        head = rows[0].split(",")
        lines = [head, ["---"] * len(head), *(row.split("|") for row in rows[1:])]
        return "\n".join("| " + " | ".join(cells) + " |" for cells in lines)

    return f"{markdown(done)}\n\n{markdown(ended)}"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("match", nargs="*", help="part of a case's id or description")
    parser.add_argument("--table", action="store_true", help="print the saved results")
    args = parser.parse_args()
    if args.table:
        print(table())
        return
    wanted = [
        c for c in CASES if not args.match or any(m in c.key or m in c.what for m in args.match)
    ]
    asyncio.run(run(wanted))


if __name__ == "__main__":
    main()
