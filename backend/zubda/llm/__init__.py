"""AI models that write and translate, in the order set by ``ZUBDA_LLM_ORDER``."""

import httpx

from ..config import Settings
from .base import LLM, Reply
from .openai_compat import PRESETS, OpenAICompatible


def engines(settings: Settings, http: httpx.AsyncClient) -> list[LLM]:
    known = {name: OpenAICompatible(settings, http, name) for name in ("own", *PRESETS)}
    names = [n.strip() for n in settings.llm_order.split(",")]
    return [known[n] for n in names if n in known]


__all__ = ["LLM", "Reply", "engines"]
