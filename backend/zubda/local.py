"""Shared handling of models that run on this machine.

A speech model and a translation model together need more memory than an 8 GB laptop has
to spare, so exactly one is loaded at a time and heavy work is done one job at a time.
"""

from __future__ import annotations

import asyncio
import gc
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

#: Only one job may use the CPU models at once; others wait their turn.
turn = asyncio.Semaphore(1)


class _Slot:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._name: str | None = None
        self._model: Any = None

    def get(self, name: str, load: Callable[[], Any]) -> Any:
        with self._lock:
            if self._name != name:
                self._name = self._model = None
                gc.collect()
                self._model = load()
                self._name = name
            return self._model

    def clear(self) -> None:
        with self._lock:
            self._name = self._model = None
            gc.collect()


slot = _Slot()


def download(repo: str, revision: str, files: list[str]) -> Path:
    """Fetch pinned model files once. Later calls are offline and take milliseconds."""
    from huggingface_hub import snapshot_download

    where = {"repo_id": repo, "revision": revision, "allow_patterns": files}
    try:
        return Path(snapshot_download(**where, local_files_only=True))
    except (OSError, ValueError):
        return Path(snapshot_download(**where))


def is_downloaded(repo: str, revision: str, files: list[str]) -> bool:
    """Look where the pinned files belong. The library's own check takes seconds to import."""
    from huggingface_hub.constants import HF_HUB_CACHE

    folder = Path(HF_HUB_CACHE, "models--" + repo.replace("/", "--"), "snapshots", revision)
    return all((folder / f).is_file() for f in files)
