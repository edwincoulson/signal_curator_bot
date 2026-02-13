from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from signal_curator_bot.models import CandidateSignal, DecisionAction, PolicyContext
from signal_curator_bot.policy_engine.policies import (
    ConcentrationPolicy,
    CorrelationPolicy,
    LatencyPolicy,
    LiquidityPolicy,
    PolicyEngine,
    WalletDriftPolicy,
)


class PolicyEngineTests(unittest.TestCase):
    def _signal(self, wallet: str = "wallet_alpha", market: str = "m1") -> CandidateSignal:
        now = datetime.now(timezone.utc)
        return CandidateSignal(
            wallet=wallet,
            market_id=market,
            side="buy",
            ref_price=0.5,
            notional=1000,
            signal_ts=now,
            received_ts=now + timedelta(seconds=2),
        )

    def _context(self) -> PolicyContext:
        return PolicyContext(
            capital=100000,
            daily_pnl=0,
            open_positions={},
            exposure_by_market={},
            correlation_map={},
            wallet_risk_baseline={"wallet_alpha": 1.0},
            wallet_recent_risk={"wallet_alpha": 1.0},
            market_depth=12000,
            market_spread_bps=20,
            current_price=0.5,
        )

    def test_liquidity_reject_on_low_depth(self) -> None:
        p = LiquidityPolicy(min_depth=5000, max_spread_bps=40)
        signal = self._signal()
        context = self._context()
        context.market_depth = 1000
        out = p.handle(signal, context)
        self.assertEqual(out.action, DecisionAction.REJECT)

    def test_latency_reject_stale_and_moved(self) -> None:
        p = LatencyPolicy(max_signal_age_s=10, max_price_move_bps=20)
        signal = self._signal()
        signal.signal_ts = signal.received_ts - timedelta(seconds=20)
        context = self._context()
        context.current_price = 0.53
        out = p.handle(signal, context)
        self.assertEqual(out.action, DecisionAction.REJECT)

    def test_concentration_reduce_size_near_cap(self) -> None:
        p = ConcentrationPolicy(max_exposure_per_market_pct=0.05)
        signal = self._signal(market="mcap")
        context = self._context()
        context.exposure_by_market = {"mcap": 4500}
        out = p.handle(signal, context)
        self.assertEqual(out.action, DecisionAction.ACCEPT)
        self.assertLess(out.size_multiplier, 1.0)

    def test_correlation_reject_if_related_open(self) -> None:
        p = CorrelationPolicy()
        signal = self._signal(market="m1")
        context = self._context()
        context.correlation_map = {"m1": {"m2"}}
        context.open_positions = {"m2": 100}
        out = p.handle(signal, context)
        self.assertEqual(out.action, DecisionAction.REJECT)

    def test_chain_accept(self) -> None:
        p1 = LiquidityPolicy(min_depth=5000, max_spread_bps=40)
        p2 = LatencyPolicy(max_signal_age_s=10, max_price_move_bps=40)
        p3 = ConcentrationPolicy(max_exposure_per_market_pct=0.05)
        p4 = CorrelationPolicy()
        p5 = WalletDriftPolicy(drift_reject=0.8, drift_reduce=0.3)
        p1.set_next(p2).set_next(p3).set_next(p4).set_next(p5)

        engine = PolicyEngine(chain_head=p1)
        signal = self._signal()
        context = self._context()

        decision = engine.decide(signal, context)
        self.assertEqual(decision.action, DecisionAction.ACCEPT)
        self.assertTrue(len(decision.reasons) >= 5)

    def test_wallet_drift_reject(self) -> None:
        p = WalletDriftPolicy(drift_reject=0.5, drift_reduce=0.3)
        signal = self._signal(wallet="wallet_alpha")
        context = self._context()
        context.wallet_recent_risk = {"wallet_alpha": 1.8}
        out = p.handle(signal, context)
        self.assertEqual(out.action, DecisionAction.REJECT)


if __name__ == "__main__":
    unittest.main()
