from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import urlopen
from typing import Any

from signal_curator_bot.utils import RateLimiter, retry


class ClobAdapter:
    """Read-only adapter for prices and orderbook snapshots."""

    def __init__(self, base_url: str, timeout_s: float = 8.0, rps: int = 10) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.rate_limiter = RateLimiter(max_calls=rps, period_s=1.0)

    @retry(attempts=3, base_delay=0.2)
    def fetch_mid_price(self, market_id: str, fallback: float = 0.5) -> float:
        self.rate_limiter.acquire()
        query = urlencode({"token_id": market_id})
        url = f"{self.base_url}/midpoint?{query}"
        try:
            with urlopen(url, timeout=self.timeout_s) as resp:  # noqa: S310
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return fallback
        try:
            return float(data.get("mid", fallback))
        except Exception:  # noqa: BLE001
            return fallback

    @retry(attempts=3, base_delay=0.2)
    def fetch_orderbook(self, market_id: str) -> dict[str, Any]:
        self.rate_limiter.acquire()
        query = urlencode({"token_id": market_id})
        url = f"{self.base_url}/book?{query}"
        with urlopen(url, timeout=self.timeout_s) as resp:  # noqa: S310
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, dict):
            return data
        return {"bids": [], "asks": []}

    @staticmethod
    def summarize_orderbook(book: dict[str, Any]) -> tuple[float, float]:
        bids = book.get("bids", [])
        asks = book.get("asks", [])

        def _sum_qty(levels: list[dict[str, Any]], n: int = 5) -> float:
            return sum(float(item.get("size", 0.0)) for item in levels[:n])

        bid_depth = _sum_qty(bids)
        ask_depth = _sum_qty(asks)
        depth = bid_depth + ask_depth

        if bids and asks:
            best_bid = float(bids[0].get("price", 0.0))
            best_ask = float(asks[0].get("price", 1.0))
            mid = max((best_bid + best_ask) / 2, 1e-9)
            spread_bps = ((best_ask - best_bid) / mid) * 10_000
        else:
            spread_bps = 200.0

        return depth, spread_bps
