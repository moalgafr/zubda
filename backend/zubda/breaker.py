"""Circuit breakers: stop asking an upstream that has just told us to go away.

A breaker belongs to a failure *domain* (for example YouTube's caption endpoint), not to a
route, and is stored in SQLite so a restart does not forget that we are rate-limited.
"""

from __future__ import annotations

import time

from .store import Store

BLOCKED_FIRST, BLOCKED_MAX = 15 * 60, 6 * 3600
QUOTA_DEFAULT = 10 * 60
AUTH_PAUSE = 10 * 60
FLAKY_LIMIT, FLAKY_PAUSE = 3, 2 * 60


class Breakers:
    def __init__(self, store: Store, now=time.time):
        self._store = store
        self._now = now

    def open_until(self, *domains: str) -> float | None:
        """When the pause ends, or ``None`` if all of these may be used."""
        until = max(self._store.breaker(d)[1] for d in domains)
        return until if until > self._now() else None

    def success(self, *domains: str) -> None:
        for d in domains:
            if self._store.breaker(d) != (0, 0.0, ""):
                self._store.save_breaker(d, 0, 0.0, "")

    def failure(self, domain: str, code: str, retry_after: float | None = None) -> None:
        count, _, _ = self._store.breaker(domain)
        count += 1
        if code == "BLOCKED":
            # Doubles every time the first attempt after a pause is refused again.
            pause = min(BLOCKED_FIRST * 2 ** (count - 1), BLOCKED_MAX)
        elif code == "QUOTA":
            pause = retry_after or QUOTA_DEFAULT
        elif code == "AUTH":
            pause = AUTH_PAUSE
        elif code in ("TIMEOUT", "UPSTREAM"):
            pause = FLAKY_PAUSE if count >= FLAKY_LIMIT else 0
        else:  # NO_CAPTIONS, UNSUPPORTED, REJECTED say nothing about the upstream's health
            return
        self._store.save_breaker(domain, count, self._now() + pause if pause else 0.0, code)

    #: "It refused us earlier, try again now."
    reset = success
