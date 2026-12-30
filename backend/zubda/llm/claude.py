"""Claude through Anthropic's SDK: the default writer when a key or sign-in is present."""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import suppress
from pathlib import Path

from pydantic import ValidationError

from ..costs import Usage
from ..errors import LLMError
from .base import LLM, Reply, T, Task, strict_schema

#: How hard to think. Translation is routine; choosing what matters is not.
EFFORT = {"summary": "medium", "translation": "low"}
#: Seconds for one answer, retries included. The SDK waits as long as the server asks it to,
#: which can be hours when a budget is used up. By then the next engine should have a turn.
PATIENCE = 360


def _maybe_credentials() -> bool:
    """Cheap check before importing the SDK, which is slow to load."""
    names = ("API_KEY", "AUTH_TOKEN", "PROFILE", "FEDERATION_RULE_ID")
    if any(os.environ.get(f"ANTHROPIC_{n}") for n in names):
        return True
    if custom := os.environ.get("ANTHROPIC_CONFIG_DIR"):
        return Path(custom).is_dir()
    if sys.platform == "win32":
        return (Path(os.environ.get("APPDATA", Path.home())) / "Anthropic").is_dir()
    return (Path.home() / ".config" / "anthropic").is_dir()


class Claude(LLM):
    id = "claude"
    label = "Claude"
    context_chars = 1_200_000  # models here take 1M tokens; leave room for Arabic

    _client = None

    def _connect(self):
        if self._client is None:
            from anthropic import AsyncAnthropic

            key = self.settings.key("anthropic")
            # Without an explicit key the SDK finds one itself, including `ant auth login`.
            self._client = AsyncAnthropic(api_key=key) if key else AsyncAnthropic()
        return self._client

    def ready(self) -> str | None:
        if self.settings.has("anthropic"):
            return None
        if not _maybe_credentials():
            return "no API key or sign-in"
        client = self._connect()
        found = client.api_key or client.auth_token or client.credentials
        return None if found else "no API key or sign-in"

    def model(self, task: Task) -> str:
        s = self.settings
        return s.claude_summary_model if task == "summary" else s.claude_translate_model

    async def ask(self, task: Task, system: str, user: str, schema: type[T]) -> Reply[T]:
        usage = Usage()
        for _ in range(2):  # an answer that breaks the schema is rare; asking again helps
            r = await self._send(task, system, user, schema)
            # When another Claude model had to step in, both attempts are paid for, but the
            # totals at the top only cover the last one.
            for u in r.usage.iterations or [r.usage]:
                usage += Usage(
                    input=u.input_tokens + (u.cache_creation_input_tokens or 0),
                    output=u.output_tokens,
                    cached=u.cache_read_input_tokens or 0,
                )
            # Look at why it stopped before reading what it said: a refusal or a cut-off
            # answer must never be mistaken for a summary.
            if r.stop_reason not in ("end_turn", "schema_enforcement_failed"):
                raise LLMError("BAD_OUTPUT", f"Claude stopped early: {r.stop_reason}")
            text = [b.text for b in r.content if b.type == "text"]
            if r.stop_reason == "end_turn" and text:
                with suppress(ValidationError):
                    return Reply(schema.model_validate_json(text[-1]), usage, r.model)
        raise LLMError("BAD_OUTPUT", "Claude's answer did not match the schema")

    async def _send(self, task: Task, system: str, user: str, schema: type[T]):
        client = self._connect()
        import anthropic

        model = self.model(task)
        extra = {}
        if "haiku" not in model:
            # If a safety classifier declines harmless content (news, history...), the API
            # retries on another Claude model by itself instead of returning a refusal.
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        shape = {"type": "json_schema", "schema": strict_schema(schema)}
        try:
            async with asyncio.timeout(PATIENCE):
                return await client.beta.messages.create(
                    model=model,
                    max_tokens=16_000,
                    system=system,
                    messages=[{"role": "user", "content": user}],
                    output_config={"effort": EFFORT[task], "format": shape},
                    timeout=300,
                    **extra,
                )
        except TimeoutError as e:
            raise LLMError("UPSTREAM", "Claude took too long") from e
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            raise LLMError("AUTH", "Claude rejected the credentials") from e
        except (anthropic.RateLimitError, anthropic.PaymentRequiredError) as e:
            raise LLMError("QUOTA", "Claude rate limit or credit reached") from e
        except anthropic.APIStatusError as e:
            # A spending limit the owner set themselves comes back as 400, named only in words.
            if e.status_code == 400 and "API usage limits" in str(e):
                raise LLMError("QUOTA", "Claude spending limit reached") from e
            raise LLMError("UPSTREAM", f"Claude HTTP {e.status_code}") from e
        except anthropic.APIConnectionError as e:
            raise LLMError("UPSTREAM", "Claude could not be reached") from e
        except anthropic.AnthropicError as e:
            raise LLMError("UPSTREAM", type(e).__name__) from e
