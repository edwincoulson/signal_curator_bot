from __future__ import annotations

import random
from dataclasses import dataclass

from signal_curator_bot.models import CandidateSignal, ExecutionReport, Fill


@dataclass(slots=True)
class PaperExecutionConfig:
    max_fill_slices: int = 4
    base_slippage_bps: float = 4.0
    depth_reference: float = 10_000.0
    one_leg_risk_prob: float = 0.08


class PaperExecutionEngine:
    def __init__(self, cfg: PaperExecutionConfig, seed: int = 7) -> None:
        self.cfg = cfg
        self.rng = random.Random(seed)

    def execute(
        self,
        signal: CandidateSignal,
        target_notional: float,
        market_depth: float,
    ) -> ExecutionReport:
        slices = self.rng.randint(1, self.cfg.max_fill_slices)
        residual = target_notional
        fills: list[Fill] = []

        for _ in range(slices):
            if residual <= 0:
                break
            fill_notional = residual * self.rng.uniform(0.25, 0.7)
            fill_notional = min(fill_notional, residual)

            impact = max(fill_notional / max(market_depth, 1.0), 0.0)
            slippage_bps = self.cfg.base_slippage_bps * (1 + 1.6 * impact)
            px = signal.ref_price * (1 + slippage_bps / 10_000)
            qty = fill_notional / max(px, 1e-9)
            fills.append(Fill(qty=qty, price=px, slippage_bps=slippage_bps))
            residual -= fill_notional

        one_leg_risk = signal.is_two_leg and (self.rng.random() < self.cfg.one_leg_risk_prob)
        if one_leg_risk and fills:
            fills = fills[: max(1, len(fills) // 2)]

        executed_notional = sum(fill.qty * fill.price for fill in fills)
        avg_price = (sum(fill.price * fill.qty for fill in fills) / sum(fill.qty for fill in fills)) if fills else 0.0
        status = "PARTIAL" if residual > 1e-6 else "FILLED"
        if one_leg_risk:
            status = "ONE_LEG_RISK"

        return ExecutionReport(
            signal=signal,
            executed_notional=executed_notional,
            avg_price=avg_price,
            fills=fills,
            one_leg_risk_triggered=one_leg_risk,
            status=status,
        )
