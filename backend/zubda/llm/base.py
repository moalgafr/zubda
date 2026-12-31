"""The one thing we ask of a language model: fill in this schema."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel

from ..config import Settings
from ..costs import Usage

T = TypeVar("T", bound=BaseModel)
Task = Literal["summary", "translation"]


@dataclass
class Reply(Generic[T]):
    data: T
    usage: Usage
    model: str


class LLM(ABC):
    id: str
    label: str
    #: How many requests to have open at once.
    parallel: int = 4
    #: The languages it translates into well enough.
    into: tuple[str, ...] = ("en", "ar")

    def __init__(self, settings: Settings):
        self.settings = settings

    @abstractmethod
    def ready(self) -> str | None:
        """Why this engine can't be used, or ``None`` when it can."""

    @abstractmethod
    def model(self, task: Task) -> str: ...

    @property
    @abstractmethod
    def context_chars(self) -> int:
        """Largest transcript, in characters, to send in one request."""

    @abstractmethod
    async def ask(self, task: Task, system: str, user: str, schema: type[T]) -> Reply[T]:
        """Raise ``LLMError`` on any failure, so the caller can try the next engine."""


def strict_schema(schema: type[T]) -> dict:
    """Pydantic's schema, inlined and tightened to what strict JSON modes accept."""
    root = schema.model_json_schema()
    defs = root.pop("$defs", {})

    def fix(node: dict) -> dict:
        if ref := node.get("$ref"):
            return fix(defs[ref.rsplit("/", 1)[-1]])
        out = {k: v for k, v in node.items() if k not in ("title", "default")}
        if "items" in out:
            out["items"] = fix(out["items"])
        if "properties" in out:
            out["properties"] = {name: fix(p) for name, p in out["properties"].items()}
            out |= {"required": list(out["properties"]), "additionalProperties": False}
        return out

    return fix(root)
