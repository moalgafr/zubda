"""Settings, read from the environment or a ``.env`` file. Nothing here has a secret default."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT / ".env", ".env"),
        env_prefix="ZUBDA_",
        env_ignore_empty=True,
        extra="ignore",
        populate_by_name=True,
    )

    # --- Provider keys. All optional: with none set, everything runs on this machine. ---
    supadata_api_key: SecretStr | None = Field(None, validation_alias="SUPADATA_API_KEY")
    cohere_api_key: SecretStr | None = Field(
        None, validation_alias=AliasChoices("COHERE_API_KEY", "CO_API_KEY")
    )
    groq_api_key: SecretStr | None = Field(None, validation_alias="GROQ_API_KEY")
    gemini_api_key: SecretStr | None = Field(
        None, validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY")
    )

    # --- Transcript routes, tried left to right. ---
    routes: str = "captions,ytdlp,supadata,cohere,groq,gemini,local"
    #: Speech routes are re-ordered for Arabic, where Whisper is much weaker (docs/ARCHITECTURE.md).
    routes_ar: str = "captions,ytdlp,supadata,cohere,gemini,local,groq"
    #: Optional HTTP proxy for YouTube requests only, e.g. a rotating residential proxy.
    youtube_proxy: str | None = None
    #: What to do with YouTube's Arabic auto-captions: accept them (and offer a re-run from
    #: the audio) or go straight to speech recognition, keeping them as a safety net.
    arabic_auto_captions: str = Field("accept", pattern="^(accept|escalate)$")

    # --- Models. One setting per job so cost and quality can be tuned separately. ---
    #: Who writes and translates, tried left to right: a self-hosted AI model, two hosted
    #: services, and the offline method, which always works.
    llm_order: str = "own,gemini,groq,offline"
    cohere_asr_model: str = "cohere-transcribe-2.0"
    groq_asr_model: str = "whisper-large-v3-turbo"
    gemini_model: str = "gemini-3.5-flash-lite"
    whisper_model: str = "base"
    #: The self-hosted AI model, behind any server that speaks the OpenAI chat format: llama.cpp or
    #: Ollama on a laptop, vLLM on a graphics card.
    openai_base_url: str | None = None
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    #: How many requests that server answers at once: one on a laptop, many on a graphics card.
    openai_parallel: int = Field(1, ge=1)
    #: For a model of a few billion parameters: it gets the text in short parts, and turning
    #: English into Arabic is left to the offline translator (docs/TEST_RESULTS.md).
    openai_small: bool = False

    # --- Limits. ---
    max_local_asr_minutes: int = 240
    max_hosted_asr_minutes: int = 360
    max_jobs: int = 3
    cache_days: int = 30
    threads: int = 0

    # --- Server. ---
    data_dir: Path = ROOT / "data"
    host: str = "127.0.0.1"
    port: int = 8000

    def has(self, name: str) -> bool:
        key = getattr(self, f"{name}_api_key", None)
        return bool(key and key.get_secret_value().strip())

    def key(self, name: str) -> str:
        secret = getattr(self, f"{name}_api_key")
        return secret.get_secret_value().strip() if secret else ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
