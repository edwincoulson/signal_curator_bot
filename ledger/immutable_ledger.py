from __future__ import annotations

import csv
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from signal_curator_bot.models import DecisionCard, PortfolioSnapshot


class ImmutableLedger:
    """Append-only JSONL log + CSV summary."""

    def __init__(self, jsonl_path: str, csv_path: str) -> None:
        self.jsonl_path = Path(jsonl_path)
        self.csv_path = Path(csv_path)
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)

        if not self.csv_path.exists():
            with self.csv_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(
                    [
                        "ts",
                        "equity",
                        "cash",
                        "exposure_total",
                        "open_positions",
                        "drawdown",
                    ]
                )

    def append_decision_card(self, card: DecisionCard) -> None:
        payload = {
            "record_type": "decision_card",
            "ts": card.ts.isoformat(),
            "wallet": card.wallet,
            "market": card.market,
            "action": card.action,
            "reasons": card.reasons,
            "risks": card.risks,
            "metrics": card.metrics,
        }
        with self.jsonl_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=True) + "\n")

    def append_trade(self, payload: dict[str, Any]) -> None:
        envelope = {
            "record_type": "trade",
            "ts": datetime.utcnow().isoformat(),
            **payload,
        }
        with self.jsonl_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(envelope, ensure_ascii=True) + "\n")

    def append_snapshot(self, snapshot: PortfolioSnapshot) -> None:
        with self.csv_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    snapshot.ts.isoformat(),
                    round(snapshot.equity, 2),
                    round(snapshot.cash, 2),
                    round(snapshot.exposure_total, 2),
                    snapshot.open_positions,
                    round(snapshot.drawdown, 4),
                ]
            )

        payload = asdict(snapshot)
        payload["record_type"] = "snapshot"
        payload["ts"] = snapshot.ts.isoformat()
        with self.jsonl_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=True, default=str) + "\n")
