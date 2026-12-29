"""Language engines, in the order configured by ``ZUBDA_LLM_ORDER``."""

import httpx

from ..config import Settings
from .base import LLM, Reply
from .claude import Claude
from .openai_compat import OpenAICompatible


def engines(settings: Settings, http: httpx.AsyncClient) -> list[LLM]:
    known = {"claude": Claude(settings), "openai": OpenAICompatible(settings, http)}
    names = [n.strip() for n in settings.llm_order.split(",")]
    return [known[n] for n in names if n in known]


__all__ = ["LLM", "Reply", "engines"]
