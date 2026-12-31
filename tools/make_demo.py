"""Make demo.html: Zubda's own page with a few finished videos inside, for a computer that
has nothing installed. Run it again whenever the interface or the samples change.

    python tools/make_demo.py

The page is the built interface plus the real server's answers for the results saved in
docs/samples/json. tools/demo.js replays them. Only videos whose licence allows it are included.
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from zubda.api import create_app  # noqa: E402
from zubda.config import Settings  # noqa: E402
from zubda.errors import VideoError  # noqa: E402
from zubda.models import Result  # noqa: E402
from zubda.pipeline import Pipeline  # noqa: E402
from zubda.store import Store  # noqa: E402

SAMPLES = ROOT / "docs" / "samples" / "json"
STATIC = ROOT / "backend" / "zubda" / "static"
#: Two of the start page's examples end without a result, so they can be shown as well.
FAILURES = {"vw8WxcIoixY": "NO_SPEECH", "yZIXLfi8CZQ": "VIDEO_PRIVATE"}

#: The videos opened before are the finished ones here.
HEADINGS = {"Opened before": "Finished videos", "فُتحت من قبل": "فيديوهات جاهزة"}

STYLE = """
/* What was made from other people's videos is not in here. The finished videos come first. */
.tries section:first-child { order: 1; }
.tries section:first-child li:nth-child(-n + 3) { display: none; }
.credit { max-width: var(--wide); margin-inline: auto; padding: 0 var(--gutter) 2rem; }
.credit p { color: var(--soft); font-size: 0.8125rem; }
html[lang="en"] .credit [lang="ar"], html[lang="ar"] .credit [lang="en"] { display: none; }
"""
YOUTUBE = "https://www.youtube.com/watch?v="
ARABIC = f'<a href="{YOUTUBE}HLDiiaXmg5o"><bdi>المقررات المفتوحة</bdi></a>'
ENGLISH = f'<a href="{YOUTUBE}6W0MHZ4jb4A"><bdi>engineerguy</bdi></a>'
LICENCE = '<a href="https://creativecommons.org/licenses/by/3.0/"><bdi>CC BY 3.0</bdi></a>'
#: The licence of the two lectures asks for this line.
CREDIT = f"""<footer class="credit">
<p lang="en" dir="ltr">Lectures by {ARABIC} and {ENGLISH}, licensed {LICENCE}.
Zubda added the translations, the summaries and the text of the Arabic one.</p>
<p lang="ar" dir="rtl">المحاضرتان من قناتي {ARABIC} و{ENGLISH}، برخصة {LICENCE}.
أما الترجمات والملخصات ونص المحاضرة العربية فمن عمل زبدة.</p>
</footer>"""


def record(results: list[Result]) -> dict[str, Any]:
    """What the server answers when these results, and nothing else, are saved."""
    store = Store(":memory:")
    # The page shows what anyone gets without keys, whatever this computer has.
    for name in [n for n in os.environ if n.endswith("_API_KEY")]:
        del os.environ[name]
    settings = Settings(_env_file=None, data_dir=ROOT / "data")
    answers: dict[str, Any] = {}
    with TestClient(create_app(settings, Pipeline(settings, store))) as server:

        def keep(path: str, as_text: bool = False) -> None:
            r = server.get(path)
            r.raise_for_status()
            answers[path] = r.text if as_text else r.json()

        for r in results:
            store.save_result(r)
            path = f"/api/results/{r.video.id}"
            keep(f"{path}?lang={r.lang}")
            # Time and cost are those of the run, not those of looking it up again.
            answers[f"{path}?lang={r.lang}"]["cached"] = False
            for fmt in ("srt", "vtt", "txt", "md", "json"):
                for text in ("original", "translation"):
                    keep(f"{path}/export?lang={r.lang}&format={fmt}&text={text}", as_text=True)
        keep("/api/history")
        answers["/api/history"].sort(key=lambda past: (past["duration"], past["lang"]))
        keep("/api/system")
        # Nothing here can write a new summary.
        answers["/api/system"]["engines"] = []
    return answers


def data_uri(file: Path, kind: str) -> str:
    return f"data:{kind};base64,{base64.b64encode(file.read_bytes()).decode()}"


def build(saved: dict[str, Any]) -> str:
    """The built page with every file it refers to moved inside."""

    def read(link: str) -> str:
        return (STATIC / link.lstrip("/")).read_text(encoding="utf-8")

    html = read("index.html")
    script = re.search(r'<script type="module"[^>]* src="([^"]+)"></script>', html)
    app = read(script[1])
    for old, new in HEADINGS.items():
        assert app.count(old) == 1, old
        app = app.replace(old, new)
    style = re.search(r'<link rel="stylesheet"[^>]* href="([^"]+)">', html)
    css = re.sub(
        r"url\((/assets/[^)]+\.woff2)\)",
        lambda m: f"url({data_uri(STATIC / m[1].lstrip('/'), 'font/woff2')})",
        read(style[1]),
    )
    # "<" never appears in the data as such, so no text in it can end the script early.
    data = json.dumps(saved, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    replay = (ROOT / "tools" / "demo.js").read_text(encoding="utf-8")
    for old, new in (
        ('"/icon.svg"', f'"{data_uri(STATIC / "icon.svg", "image/svg+xml")}"'),
        ('<script src="/boot.js"></script>', f"<script>{read('boot.js')}</script>"),
        (style[0], f"<style>{css}{STYLE}</style>"),
        (script[0], f"<script>const SAVED = {data};\n{replay}</script>"),
        ('<div id="root"></div>', f'<div id="root"></div>\n{CREDIT}'),
        ("</body>", f'<script type="module">{app}</script>\n</body>'),
    ):
        assert html.count(old) == 1, old
        html = html.replace(old, new)
    return html


def main() -> None:
    files = sorted(SAMPLES.glob("*.json"))
    results = [Result.model_validate_json(f.read_text(encoding="utf-8")) for f in files]
    failures = {id: VideoError(code).to_dict() for id, code in FAILURES.items()}
    page = build({"answers": record(results), "failures": failures})
    out = ROOT / "demo.html"
    out.write_text(page, encoding="utf-8", newline="\n")
    print(f"{out.name}: {len(results)} results, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
