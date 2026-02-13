from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import urlopen
from typing import Any

from signal_curator_bot.utils import RateLimiter, retry


class GammaAdapter:
    """Read-only adapter for Polymarket Gamma endpoints."""

    def __init__(self, base_url: str, timeout_s: float = 8.0, rps: int = 5) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.rate_limiter = RateLimiter(max_calls=rps, period_s=1.0)

    @retry(attempts=3, base_delay=0.25)
    def fetch_markets(self, limit: int = 50) -> list[dict[str, Any]]:
        self.rate_limiter.acquire()
        query = urlencode({"limit": limit})
        url = f"{self.base_url}/markets?{query}"
        with urlopen(url, timeout=self.timeout_s) as resp:  # noqa: S310
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, dict) and "data" in data:
            return list(data["data"])
        if isinstance(data, list):
            return data
        return []
