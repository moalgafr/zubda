"""Every transcript route, by id. Order is configuration, not code: see ``Settings.routes``."""

from .base import Context, Source
from .captions import CaptionsApi, CaptionsYtDlp
from .gemini_url import GeminiUrl
from .hosted_asr import CohereASR, GroqASR
from .local_asr import LocalASR
from .supadata import Supadata


def all_sources() -> dict[str, Source]:
    routes = (
        CaptionsApi(),
        CaptionsYtDlp(),
        Supadata(),
        CohereASR(),
        GroqASR(),
        GeminiUrl(),
        LocalASR(),
    )
    return {r.id: r for r in routes}


__all__ = ["Context", "Source", "all_sources"]
