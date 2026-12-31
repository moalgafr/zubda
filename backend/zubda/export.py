"""Turn a finished result into files people actually use."""

from __future__ import annotations

from .models import Cue, Result
from .text import base_lang, clock, spread

TYPES = {
    "srt": "application/x-subrip",
    "vtt": "text/vtt",
    "txt": "text/plain",
    "md": "text/markdown",
    "json": "application/json",
}


def _cues(r: Result, translated: bool) -> list[Cue]:
    if not translated:
        return r.transcript.cues
    # Translations are per passage; split them into subtitle-sized sentences.
    return [c for p in r.passages if p.translation for c in spread(p.translation, p.start, p.end)]


def _stamp(seconds: float, comma: bool) -> str:
    ms = round(seconds * 1000)
    h, m, s, ms = ms // 3_600_000, ms // 60_000 % 60, ms // 1000 % 60, ms % 1000
    return f"{h:02}:{m:02}:{s:02}{',' if comma else '.'}{ms:03}"


def _took(ms: int) -> str:
    s = round(ms / 1000)
    return f"{s} s" if s < 90 else f"{s // 60} min {s % 60} s"


def export(r: Result, fmt: str, translated: bool = False) -> str:
    if fmt == "json":
        return r.model_dump_json(indent=2)
    if fmt == "srt":
        return "\n".join(
            f"{i}\n{_stamp(c.start, True)} --> {_stamp(c.end, True)}\n{c.text}\n"
            for i, c in enumerate(_cues(r, translated), 1)
        )
    if fmt == "vtt":
        return "WEBVTT\n\n" + "\n".join(
            f"{_stamp(c.start, False)} --> {_stamp(c.end, False)}\n{c.text}\n"
            for c in _cues(r, translated)
        )
    if fmt == "txt":
        lines = [(p.start, p.translation if translated else p.text) for p in r.passages]
        return "\n".join(f"[{clock(t)}] {text}" for t, text in lines if text)
    if fmt == "md":
        return _markdown(r)
    raise ValueError(fmt)


def _markdown(r: Result) -> str:
    """Everything a run produced, in one page: summary, evidence, how it was made, transcript."""

    def link(t: float) -> str:
        return f"[{clock(t)}]({r.video.url}&t={int(t)}s)"

    out = [
        f"# {r.video.title}",
        "",
        f"[{r.video.channel}]({r.video.url}), {clock(r.video.duration)}",
    ]
    out += ["", r.summary.paragraph, ""]
    written = r.summary.mode == "written"
    for p in r.summary.points:
        out.append(f"- {link(p.start)} **{p.title}**" + (f": {p.detail}" if p.detail else ""))
        if p.quote and (written or base_lang(r.transcript.lang) != r.lang):
            out.append(f"  > {p.quote}")
    facts = {
        "Text from": f"{r.transcript.origin.replace('_', ' ')}: {r.transcript.detail}",
        "Translation": r.translation.engine or r.translation.status.replace("_", " "),
        "Summary": f"{'language model' if written else 'sentences chosen by'} {r.summary.engine}",
        "Time": _took(r.run.timings.total_ms),
        "Cost": f"${r.run.cost_usd:.2f}" if r.run.cost_usd >= 1 else f"${r.run.cost_usd:.2g}",
    }
    for row in (facts, ["---"] * len(facts), facts.values()):
        out.append(("\n" if row is facts else "") + f"| {' | '.join(row)} |")
    out += ["", "## Transcript", ""]
    for p in r.passages:
        out.append(f"{link(p.start)} {p.text}")
        if p.translation:
            out.append(f"\n> {p.translation}")
        out.append("")
    return "\n".join(out)
