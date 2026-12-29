"""Any other model behind the common ``/chat/completions`` shape.

Covers Gemini and Groq (both have free tiers), OpenRouter, and local servers such as
Ollama or llama.cpp. Plain HTTP on purpose: one small request does not need another SDK.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass

import httpx
from pydantic import ValidationError

from ..config import Settings
from ..costs import Usage
from ..errors import LLMError
from .base import LLM, Reply, T, Task, strict_schema

#: Limits per minute clear within this many seconds. A longer wait means the day's quota is gone.
MAX_WAIT = 65.0
#: Seconds to spend waiting on one request before the next engine takes over.
PATIENCE = 180.0


@dataclass(frozen=True)
class Server:
    label: str
    url: str
    model: str
    context: int  # characters per request
    parallel: int
    timeout: int = 300
    #: Longest answer in tokens, if we need to say so. Hosted services have sensible limits.
    longest: int | None = None


#: By the name of the key in the settings. Sized for the free tiers.
PRESETS = {
    "gemini": Server(
        "Gemini",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-3.5-flash-lite",
        context=900_000,
        parallel=3,
    ),
    # 8,000 tokens a minute, and a single request above that is refused outright.
    "groq": Server(
        "Groq",
        "https://api.groq.com/openai/v1",
        "openai/gpt-oss-120b",
        context=12_000,
        parallel=1,
    ),
}


class OpenAICompatible(LLM):
    id = "openai"

    def __init__(self, settings: Settings, http: httpx.AsyncClient):
        super().__init__(settings)
        self._http = http
        self._json_schema = True
        self._server, self._key = self._choose()
        self.label = self._server.label
        self.parallel = self._server.parallel

    def _choose(self) -> tuple[Server, str]:
        s = self.settings
        if s.openai_base_url:
            # A model on someone's laptop: a few words a second, one request at a time, and
            # a small model can ramble without end.
            custom = Server(
                "Custom model",
                s.openai_base_url.rstrip("/"),
                s.openai_model or "",
                context=24_000,
                parallel=1,
                timeout=1800,
                longest=6000,
            )
            return custom, s.key("openai") or "none"
        for name, server in PRESETS.items():
            if s.has(name):
                return server, s.key(name)
        return Server("OpenAI-compatible model", "", "", 0, 1), ""

    def ready(self) -> str | None:
        if not self._server.url:
            return "no API key"
        return None if self.model("summary") else "ZUBDA_OPENAI_MODEL is not set"

    def model(self, task: Task) -> str:
        return self.settings.openai_model or self._server.model

    @property
    def context_chars(self) -> int:
        return self._server.context

    async def ask(self, task: Task, system: str, user: str, schema: type[T]) -> Reply[T]:
        shape = strict_schema(schema)
        usage = Usage()
        problem = ""
        for _ in range(3):
            body = {
                "model": self.model(task),
                "messages": [
                    {"role": "system", "content": self._instructions(system, shape)},
                    {"role": "user", "content": user + problem},
                ],
                "response_format": self._format(schema.__name__, shape),
            }
            if self._server.longest:
                body["max_tokens"] = self._server.longest
            r = await self._post(body)
            if r.status_code in (400, 422) and self._json_schema:
                self._json_schema = False  # this server only knows plain JSON mode
                continue
            if r.status_code >= 400:
                raise LLMError(_code(r.status_code), f"{self.label} HTTP {r.status_code}")
            try:
                data = r.json()
            except ValueError as e:
                raise LLMError("UPSTREAM", f"{self.label} did not answer in JSON") from e
            spent = data.get("usage") or {}
            usage += Usage(spent.get("prompt_tokens", 0), spent.get("completion_tokens", 0))
            try:
                choice = data["choices"][0]
                if choice.get("finish_reason") == "length":
                    raise LLMError("BAD_OUTPUT", "the answer was cut off")
                return Reply(
                    schema.model_validate_json(_json_in(choice["message"]["content"] or "")),
                    usage,
                    self.model(task),
                )
            except (KeyError, IndexError, TypeError, ValidationError) as e:
                problem = (
                    f"\n\nYour last answer did not fit the JSON schema ({_brief(e)}). Try again."
                )
        raise LLMError("BAD_OUTPUT", f"{self.label} never matched the schema")

    def _instructions(self, system: str, shape: dict) -> str:
        if self._json_schema:
            return system
        return (
            f"{system}\n\nAnswer with one JSON object that fits this schema:\n{json.dumps(shape)}"
        )

    def _format(self, name: str, shape: dict) -> dict:
        if self._json_schema:
            return {
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": shape},
            }
        return {"type": "json_object"}

    async def _post(self, body: dict) -> httpx.Response:
        waited, attempt = 0.0, 0
        while True:
            try:
                r = await self._http.post(
                    f"{self._server.url}/chat/completions",
                    json=body,
                    headers={"Authorization": f"Bearer {self._key}"},
                    timeout=self._server.timeout,
                )
            except httpx.HTTPError as e:
                raise LLMError("UPSTREAM", f"{self.label}: {type(e).__name__}") from e
            if r.status_code not in (429, 500, 502, 503):
                return r
            # Never less than our own growing pause: Gemini can say "1s" when the day is used up.
            wait = max(_asked_to_wait(r), 3.0 * 2**attempt)
            broken = r.status_code != 429 and attempt == 2
            if broken or wait > MAX_WAIT or waited + wait > PATIENCE:
                return r
            await asyncio.sleep(wait)
            waited, attempt = waited + wait, attempt + 1


def _asked_to_wait(r: httpx.Response) -> float:
    """Seconds, from the header or, as Gemini does it, from the body. 0 if it doesn't say."""
    hint = re.fullmatch(r"(\d+(?:\.\d+)?)", r.headers.get("retry-after", "").strip())
    hint = hint or re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', r.text)
    return float(hint[1]) if hint else 0.0


def _code(status: int) -> str:
    if status in (401, 403):
        return "AUTH"
    return "QUOTA" if status in (402, 429) else "UPSTREAM"


def _brief(e: Exception) -> str:
    if isinstance(e, ValidationError):
        first = e.errors()[0]
        return f"{'.'.join(map(str, first['loc']))}: {first['msg']}"
    return type(e).__name__


def _json_in(text: str) -> str:
    """Some models wrap JSON in a code fence or add a sentence before it."""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start >= 0 else text
