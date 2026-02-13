from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from signal_curator_bot.models import WalletEventType, WalletTradeEvent


class WalletEventsSource:
    """Interface for wallet event sources."""

    def stream_events(self) -> Iterable[WalletTradeEvent]:
        raise NotImplementedError


class JsonWalletEventsSource(WalletEventsSource):
    """Paper source backed by local JSON file."""

    def __init__(self, file_path: str) -> None:
        self.file_path = Path(file_path)

    def stream_events(self) -> Iterable[WalletTradeEvent]:
        data = json.loads(self.file_path.read_text(encoding="utf-8"))
        for row in data:
            event_type = WalletEventType(row["event_type"])
            signal_ts = datetime.fromisoformat(row["event_ts"]).astimezone(timezone.utc)
            received_ts = datetime.fromisoformat(row["received_ts"]).astimezone(timezone.utc)
            yield WalletTradeEvent(
                event_type=event_type,
                wallet=row["wallet"],
                market_id=row["market_id"],
                side=row["side"],
                price=float(row["price"]),
                size=float(row["size"]),
                event_ts=signal_ts,
                received_ts=received_ts,
                correlated_group=row.get("correlated_group"),
                metadata=row.get("metadata", {}),
            )
