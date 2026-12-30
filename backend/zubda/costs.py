"""List prices, and the arithmetic that turns usage into dollars.

Checked on 2026-12-29 and 30. Every figure's source and plan are in docs/PROVIDERS.md. Costs are
*list* prices for the usage a run really had: on a free tier the bill is lower, never higher.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import CostItem
from .text import arabic_share


@dataclass(frozen=True)
class TokenPrice:
    """US dollars per million tokens."""

    input: float
    output: float
    cached: float = 0.0

    def of(self, usage: Usage) -> float:
        return (
            usage.input * self.input + usage.output * self.output + usage.cached * self.cached
        ) / 1e6


TOKENS: dict[str, TokenPrice] = {
    "claude-opus-5-6": TokenPrice(4.00, 20.00, 0.20),
    "claude-sonnet-5-6": TokenPrice(2.00, 10.00, 0.10),
    "claude-haiku-5-5": TokenPrice(0.10, 0.50, 0.01),  # prompts up to 100K tokens
    "gemini-3.5-flash-lite": TokenPrice(0.30, 2.50, 0.03),
    "gemini-helium": TokenPrice(1.50, 7.50, 0.075),
    "openai/gpt-oss-120b": TokenPrice(0.33, 0.71),
    "openai/gpt-oss-20b": TokenPrice(0.17, 0.36),
}

#: US dollars per hour of audio.
AUDIO: dict[str, float] = {
    # Pay-as-you-go through OpenRouter. Cohere's own endpoint, which we call, has free test
    # keys and no public price per hour.
    "cohere-transcribe-2.0": 0.09,
    "cohere-transcribe-2.0-nano": 0.03,
    "whisper-large-v3-turbo": 0.04,
    "whisper-large-v3": 0.111,
}

#: One caption request on Supadata's Pro plan ($17 for 3,000 credits).
SUPADATA_CREDIT = 17 / 3000


@dataclass
class Usage:
    input: int = 0
    output: int = 0
    cached: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input + other.input, self.output + other.output, self.cached + other.cached
        )


def token_cost(step: str, provider: str, model: str, usage: Usage) -> CostItem:
    price = TOKENS.get(model)
    label = f"{usage.input + usage.cached:,} in / {usage.output:,} out tokens"
    if price is None:
        return CostItem(
            step=step, provider=f"{provider} {model}", usage=f"{label} (price not listed)", usd=0
        )
    usd = round(price.of(usage), 6)
    return CostItem(step=step, provider=f"{provider} {model}", usage=label, usd=usd)


def audio_cost(provider: str, model: str, seconds: float) -> CostItem:
    return CostItem(
        step="transcript",
        provider=f"{provider} {model}",
        usage=f"{seconds / 60:.1f} audio min",
        usd=round(AUDIO.get(model, 0) * seconds / 3600, 6),
    )


def supadata_cost() -> CostItem:
    return CostItem(
        step="transcript", provider="Supadata", usage="1 credit", usd=round(SUPADATA_CREDIT, 6)
    )


def estimate_tokens(text: str) -> int:
    """Rough token count. Arabic uses about twice as many tokens per letter as English."""
    ar = arabic_share(text)
    return round(len(text) * (ar / 2.0 + (1 - ar) / 3.6))


def typical_summary(source: int) -> Usage:
    """What summarising a transcript of ``source`` tokens usually takes, prompts included."""
    return Usage(input=round(source * 1.15), output=1800)


def typical_translation(source: int, *, from_arabic: bool) -> Usage:
    """The output is the other language, and Arabic needs about 1.5x the tokens of English."""
    ratio = 0.75 if from_arabic else 1.5
    return Usage(input=round(source * 1.2), output=round(source * ratio * 1.15))


def hosted_estimate(
    text: str,
    *,
    seconds: float,
    speech: bool,
    translate: bool,
    summary_model: str,
    translate_model: str,
) -> float:
    """What this video would list at with hosted providers instead of this machine.

    Local runs cost nothing per video, which says little about running the service, so
    each result also carries this figure.
    """
    source = estimate_tokens(text)
    usd = seconds / 3600 * AUDIO["cohere-transcribe-2.0"] if speech else SUPADATA_CREDIT
    summary, translation = TOKENS.get(summary_model), TOKENS.get(translate_model)
    if summary:
        usd += summary.of(typical_summary(source))
    if translate and translation:
        usd += translation.of(typical_translation(source, from_arabic=arabic_share(text) > 0.5))
    return round(usd, 4)
