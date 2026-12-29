"""Money: the figures people will quote back at us."""

import pytest
from zubda.costs import (
    AUDIO,
    SUPADATA_CREDIT,
    Usage,
    audio_cost,
    estimate_tokens,
    hosted_estimate,
    token_cost,
)

OPUS = "claude-opus-5-6"


def estimate(text="word " * 1500, **changes):
    asked = {
        "seconds": 600,
        "speech": False,
        "translate": False,
        "summary_model": OPUS,
        "translate_model": OPUS,
    }
    return hosted_estimate(text, **(asked | changes))


def test_tokens_are_billed_at_list_price():
    item = token_cost("summary", "Claude", OPUS, Usage(1_000_000, 100_000, 500_000))
    assert item.usd == pytest.approx(4 + 2 + 0.10)
    assert item.usage == "1,500,000 in / 100,000 out tokens"


def test_a_model_without_a_price_says_so():
    item = token_cost("summary", "Ollama", "my-model", Usage(1000, 1000))
    assert item.usd == 0
    assert "price not listed" in item.usage


def test_audio_is_billed_by_length():
    item = audio_cost("Cohere", "cohere-transcribe-2.0", 1800)
    assert item.usd == pytest.approx(AUDIO["cohere-transcribe-2.0"] / 2)
    assert item.usage == "30.0 audio min"


def test_arabic_letters_take_more_tokens():
    assert estimate_tokens("كلام" * 100) > estimate_tokens("word" * 100)


def test_the_hosted_estimate_adds_up_step_by_step():
    captions, speech = estimate(), estimate(speech=True)
    assert captions > SUPADATA_CREDIT
    assert speech - captions == pytest.approx(0.09 / 6 - SUPADATA_CREDIT, abs=1e-4)
    assert estimate(translate=True) > 2 * captions
