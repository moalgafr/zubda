"""What the service would cost to run each month, from the prices in zubda/costs.py.

    python tools/monthly_cost.py

Every assumption is a named value below, so it can be argued with and changed. Usage figures
come from docs/evidence/yousumm_pages.json where YouSumm's public pages show them.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from zubda.costs import (
    AUDIO,
    TOKENS,
    estimate_tokens,
    typical_summary,
    typical_translation,
)

VIDEOS = 500 * 30
REPEATS = 0.08  # evidence: 8% of YouSumm's pages reused a saved transcript
MINUTES = 36  # evidence: their mean length, counting nothing beyond 4 hours
LETTERS_PER_MINUTE = {"en": 907, "ar": 600}  # evidence: their median
ARABIC = 0.5  # assumption: share of videos spoken in Arabic, the rest in English
TRANSLATED = 2 / 3  # assumption: share that need the other language
NO_CAPTIONS = 0.10  # assumption: share that need speech recognition

TRANSCRIPT_PLAN = 47  # Supadata Mega: 30,000 credits a month
ASR = AUDIO["cohere-transcribe-2.0"]
INFRASTRUCTURE = {  # Render and Sentry list prices, checked 2026-12-30
    "two web instances, 1 CPU and 2 GB each": 2 * 25,
    "one worker, 2 CPU and 4 GB": 85,
    "Postgres, 4 GB and 20 GB of storage": 55 + 20 * 0.30,
    "workspace": 25,
    "error tracking": 29,
}

MODELS = {
    "Opus 5.6 for both (the code's default)": ("claude-opus-5-6", "claude-opus-5-6"),
    "Sonnet 5.6 for both": ("claude-sonnet-5-6", "claude-sonnet-5-6"),
    "Opus 5.6 to summarise, Haiku 5.5 to translate": ("claude-opus-5-6", "claude-haiku-5-5"),
    "Gemini 3.5 Flash-Lite for both": ("gemini-3.5-flash-lite", "gemini-3.5-flash-lite"),
}


def per_video(summary_model: str, translation_model: str) -> tuple[float, float]:
    """Average language-model cost of one new video: (summary, translation)."""
    summary = translation = 0.0
    for lang, share in (("en", 1 - ARABIC), ("ar", ARABIC)):
        letter = "\u0627" if lang == "ar" else "a"
        source = estimate_tokens(letter * LETTERS_PER_MINUTE[lang] * MINUTES)
        summary += share * TOKENS[summary_model].of(typical_summary(source))
        usage = typical_translation(source, from_arabic=lang == "ar")
        translation += share * TRANSLATED * TOKENS[translation_model].of(usage)
    return summary, translation


def main() -> None:
    new = VIDEOS * (1 - REPEATS)
    asr = new * NO_CAPTIONS * MINUTES / 60 * ASR
    infra = sum(INFRASTRUCTURE.values())
    print(f"{VIDEOS:,} requests a month, {new:,.0f} of them new videos\n")
    columns = "Language model,Transcripts,Speech,Summaries,Translation,Servers,Month,Video"
    print("| " + columns.replace(",", " | ") + " |\n|" + "---|" * 8)
    for name, models in MODELS.items():
        s, t = (new * x for x in per_video(*models))
        total = TRANSCRIPT_PLAN + asr + s + t + infra
        cells = [TRANSCRIPT_PLAN, asr, s, t, infra, total]
        print(
            f"| {name} | " + " | ".join(f"${c:,.0f}" for c in cells) + f" | ${total / VIDEOS:.3f} |"
        )
    ten = new * 0.10 * MINUTES / 60 * ASR
    print(f"\nEach further 10% of videos without captions adds ${ten:,.0f} a month.")


if __name__ == "__main__":
    main()
