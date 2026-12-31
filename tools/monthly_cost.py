"""What 500 videos a day cost each month, and what the money is for.

    python tools/monthly_cost.py

Every assumption is a named value below, so it can be argued with and changed. Usage figures
come from docs/evidence/yousumm_pages.json where YouSumm's public pages show them.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from zubda.costs import TOKENS, Usage, estimate_tokens, typical_summary, typical_translation

VIDEOS = 500 * 30
REPEATS = 0.08  # evidence: 8% of YouSumm's pages reused a saved transcript
MINUTES = 36  # evidence: their mean length, counting nothing beyond 4 hours
LETTERS_PER_MINUTE = {"en": 907, "ar": 600}  # evidence: their median
ARABIC = 0.5  # assumption: share of videos spoken in Arabic, the rest in English
TRANSLATED = 2 / 3  # assumption: share that need the other language
NO_CAPTIONS = 0.10  # assumption: share that need speech recognition

CAPTIONS, CAPTIONS_FOR = 47, 30_000  # Supadata Mega: dollars a month, credits in it
SERVERS = {  # Render and Sentry list prices, checked 2026-12-30
    "two web instances, 1 CPU and 2 GB each": 2 * 25,
    "one worker, 2 CPU and 4 GB": 85,
    "Postgres, 4 GB and 20 GB of storage": 55 + 20 * 0.30,
    "workspace": 25,
    "error tracking": 29,
}

# AWS g6.xlarge, checked 2026-12-31: a whole machine with one L4 card (24 GB).
HOURS = 730
CARD_BY_THE_HOUR = 0.8048 * HOURS
CARD_FOR_A_YEAR = 0.524 * HOURS
#: Assumption: a third of the 851 that a published test reached with an 8B model on an A10 card.
CARD_TOKENS_PER_SECOND = 300
#: Assumption: a fiftieth of the 4,310 times real time that Cohere measured on an H100 card.
CARD_SPEECH_SPEED = 86
#: Assumption: a new computer with a 24 GB card. The card alone was $2,770 to $3,400 on 2026-12-30.
COMPUTER = 6_000
#: Measured with Qwen3 4B (docs/TEST_RESULTS.md): 16:47 and 17:22 for a lecture of 11:47.
LAPTOP_MINUTES = (16 + 47 / 60 + 17 + 22 / 60) / 2 / (11 + 47 / 60)

# Gemini listening to a link: 32 tokens for each second of sound (Google's figure).
SOUND_TOKENS = 32
WRAPPING = 1.3  # assumption: the times and the JSON around every line it writes

PAID = {
    "Paid: Gemini 3.5 Flash-Lite": "gemini-3.5-flash-lite",
    "Paid: gpt-oss-120b on Groq": "openai/gpt-oss-120b",
}


def per_video() -> tuple[Usage, float]:
    """What an average new video asks of the AI model, and how long its transcript is."""
    total, words = [0.0, 0.0], 0.0
    for lang, share in (("en", 1 - ARABIC), ("ar", ARABIC)):
        letter = "\u0627" if lang == "ar" else "a"
        source = estimate_tokens(letter * LETTERS_PER_MINUTE[lang] * MINUTES)
        summary = typical_summary(source)
        translation = typical_translation(source, from_arabic=lang == "ar")
        total[0] += share * (summary.input + TRANSLATED * translation.input)
        total[1] += share * (summary.output + TRANSLATED * translation.output)
        words += share * source
    return Usage(round(total[0]), round(total[1])), words


def main() -> None:
    new = VIDEOS * (1 - REPEATS)
    usage, words = per_video()
    listening = TOKENS["gemini-3.5-flash-lite"].of(
        Usage(round(MINUTES * 60 * SOUND_TOKENS), round(words * WRAPPING))
    )
    silent = new * NO_CAPTIONS * listening

    def captions(videos: float) -> float:
        return math.ceil(videos / CAPTIONS_FOR) * CAPTIONS

    servers = sum(SERVERS.values())
    bill = {
        "Graphics card": CARD_BY_THE_HOUR,
        "App, queue and database": servers,
        "Captions": captions(new),
        "Videos without captions": silent,
    }
    month = sum(bill.values())
    print(f"{VIDEOS:,} requests a month, {new:,.0f} of them new videos\n")
    print("| We pay for | A month |\n|---|---|")
    for name, dollars in bill.items():
        print(f"| {name} | ${dollars:,.0f} |")
    print(f"| Together, ${month / VIDEOS:.3f} a video | ${month:,.0f} |")

    models = {
        "Rented card, by the hour": CARD_BY_THE_HOUR,
        "Rented card, one-year contract": CARD_FOR_A_YEAR,
        "Our own computer, without its electricity": 0,
    } | {name: new * TOKENS[model].of(usage) for name, model in PAID.items()}
    print("\n| AI model | A month, everything included |\n|---|---|")
    for name, dollars in models.items():
        print(f"| {name} | ${month - CARD_BY_THE_HOUR + dollars:,.0f} |")
    print(
        f"\nA computer for ${COMPUTER:,} beats the hourly card after "
        f"{COMPUTER / CARD_BY_THE_HOUR:.0f} months, the contract after "
        f"{COMPUTER / CARD_FOR_A_YEAR:.0f}"
    )

    more = captions(2 * new) - captions(new) + silent
    print(f"\nTwice the videos: ${more:,.0f} more with our own card")
    for name in PAID:
        even = CARD_FOR_A_YEAR / models[name] * VIDEOS / 30
        print(
            f"  {name}: ${more + models[name]:,.0f} more; dearer than our card with "
            f"a one-year contract from {even:,.0f} videos a day"
        )

    writing = new / 30 * usage.output / CARD_TOKENS_PER_SECOND / 3600
    hearing = new / 30 * NO_CAPTIONS * MINUTES / 60 / CARD_SPEECH_SPEED
    print(
        f"\nThe card in a day: {new / 30 * usage.output / 1e6:.1f} million tokens written in "
        f"{writing:.1f} hours, and {hearing:.1f} hours of listening"
    )
    laptop = new / 30 * MINUTES * LAPTOP_MINUTES / 60
    print(
        f"The laptop of our tests: {laptop:.0f} hours of work a day, or {laptop / 24:.0f} laptops"
    )
    print(f"One video without captions costs ${listening:.3f} with Gemini by link")


if __name__ == "__main__":
    main()
