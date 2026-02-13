from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class AppConfig:
    initial_capital: float
    max_open_positions: int
    max_daily_loss: float
    max_exposure_per_market: float
    cooldown_seconds: float
    high_conf_range: tuple[float, float]
    low_conf_range: tuple[float, float]
    gamma_base_url: str
    clob_base_url: str
    wallet_events_path: str
    output_dir: str
    correlation_map: dict[str, set[str]]
    wallet_risk_baseline: dict[str, float]
    wallet_recent_risk: dict[str, float]
    policies: dict[str, Any]
    enable_live_market_reads: bool


def load_config(path: str) -> AppConfig:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))

    corr = {k: set(v) for k, v in raw.get("correlation_map", {}).items()}
    sizing = raw.get("position_sizing", {})

    return AppConfig(
        initial_capital=float(raw["initial_capital"]),
        max_open_positions=int(raw["risk"]["max_open_positions"]),
        max_daily_loss=float(raw["risk"]["max_daily_loss"]),
        max_exposure_per_market=float(raw["risk"]["max_exposure_per_market"]),
        cooldown_seconds=float(raw.get("cooldown_seconds", 0.2)),
        high_conf_range=(float(sizing["high_conf"][0]), float(sizing["high_conf"][1])),
        low_conf_range=(float(sizing["low_conf"][0]), float(sizing["low_conf"][1])),
        gamma_base_url=str(raw["adapters"]["gamma_base_url"]),
        clob_base_url=str(raw["adapters"]["clob_base_url"]),
        wallet_events_path=str(raw["adapters"]["wallet_events_path"]),
        output_dir=str(raw["output_dir"]),
        correlation_map=corr,
        wallet_risk_baseline={k: float(v) for k, v in raw.get("wallet_risk_baseline", {}).items()},
        wallet_recent_risk={k: float(v) for k, v in raw.get("wallet_recent_risk", {}).items()},
        policies=raw.get("policies", {}),
        enable_live_market_reads=bool(raw.get("enable_live_market_reads", False)),
    )
