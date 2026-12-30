"""How hosted services say "slow down" and "wrong key", which they all do a little differently."""

from __future__ import annotations

import asyncio
import re

import httpx

#: Limits per minute clear within this many seconds. A longer wait means the day's quota is gone.
MAX_WAIT = 65.0


async def post(http: httpx.AsyncClient, url: str, *, patience: float, **request) -> httpx.Response:
    """POST until the service answers, waiting at most ``patience`` seconds in between.

    A long video goes out as dozens of requests. Without the waiting, one "too many requests"
    in the last of them would throw away everything the others had already brought back.
    Returns the last answer, good or bad.
    """
    waited, attempt = 0.0, 0
    while True:
        r = await http.post(url, **request)
        if r.status_code not in (429, 500, 502, 503):
            return r
        # Never less than our own growing pause: Gemini can say "1s" when the day is used up.
        wait = max(_asked_to_wait(r), 3.0 * 2**attempt)
        broken = r.status_code != 429 and attempt == 2
        if broken or wait > MAX_WAIT or waited + wait > patience:
            return r
        await asyncio.sleep(wait)
        waited, attempt = waited + wait, attempt + 1


def wrong_key(r: httpx.Response) -> bool:
    """Google answers 400 to a wrong key, where the others say 401 (and Cohere also 498)."""
    return r.status_code in (401, 403, 498) or (r.status_code == 400 and "valid API key" in r.text)


def _asked_to_wait(r: httpx.Response) -> float:
    """Seconds, from the header or, as Gemini does it, from the body. 0 if it doesn't say."""
    hint = re.fullmatch(r"(\d+(?:\.\d+)?)", r.headers.get("retry-after", "").strip())
    hint = hint or re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', r.text)
    return float(hint[1]) if hint else 0.0
