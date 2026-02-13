from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class RiskConfig:
    max_open_positions: int
    max_daily_loss: float
    max_exposure_per_market: float


class RiskManager:
    def __init__(self, cfg: RiskConfig) -> None:
        self.cfg = cfg

    def validate_portfolio(self, open_positions: int, daily_pnl: float) -> tuple[bool, list[str]]:
        reasons: list[str] = []
        if open_positions >= self.cfg.max_open_positions:
            reasons.append("max_open_positions_reached")
        if daily_pnl <= -abs(self.cfg.max_daily_loss):
            reasons.append("max_daily_loss_hit")
        return (len(reasons) == 0, reasons)


class PositionSizer:
    """Confidence-aware sizing for Signal Curator identity."""

    def __init__(self, high_conf_range: tuple[float, float], low_conf_range: tuple[float, float]) -> None:
        self.high_conf_range = high_conf_range
        self.low_conf_range = low_conf_range

    def size_fraction(self, confidence: int) -> float:
        if confidence > 80:
            low, high = self.high_conf_range
            t = (confidence - 81) / 19 if confidence <= 100 else 1.0
            return low + (high - low) * max(0.0, min(t, 1.0))
        low, high = self.low_conf_range
        t = confidence / 80 if confidence > 0 else 0.0
        return low + (high - low) * max(0.0, min(t, 1.0))
