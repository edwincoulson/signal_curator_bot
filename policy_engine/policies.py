from __future__ import annotations

from dataclasses import dataclass

from signal_curator_bot.models import CandidateSignal, DecisionAction, PolicyContext


@dataclass(slots=True)
class PolicyResult:
    action: DecisionAction
    reasons: list[str]
    risks: list[str]
    size_multiplier: float = 1.0


class BasePolicy:
    name = "BasePolicy"

    def __init__(self) -> None:
        self._next: BasePolicy | None = None

    def set_next(self, policy: BasePolicy) -> BasePolicy:
        self._next = policy
        return policy

    def evaluate(self, signal: CandidateSignal, context: PolicyContext) -> PolicyResult:
        raise NotImplementedError

    def handle(self, signal: CandidateSignal, context: PolicyContext) -> PolicyResult:
        current = self.evaluate(signal, context)
        if current.action in {DecisionAction.REJECT, DecisionAction.DEFER}:
            return current
        if self._next is None:
            return current
        nxt = self._next.handle(signal, context)
        return PolicyResult(
            action=nxt.action,
            reasons=current.reasons + nxt.reasons,
            risks=current.risks + nxt.risks,
            size_multiplier=current.size_multiplier * nxt.size_multiplier,
        )


class LiquidityPolicy(BasePolicy):
    name = "LiquidityPolicy"

    def __init__(self, min_depth: float, max_spread_bps: float) -> None:
        super().__init__()
        self.min_depth = min_depth
        self.max_spread_bps = max_spread_bps

    def evaluate(self, signal: CandidateSignal, context: PolicyContext) -> PolicyResult:
        reasons = [f"{self.name}: depth={context.market_depth:.2f}, spread_bps={context.market_spread_bps:.2f}"]
        if context.market_depth < self.min_depth:
            return PolicyResult(DecisionAction.REJECT, reasons + ["insufficient_depth"], ["liquidity_thin"])
        if context.market_spread_bps > self.max_spread_bps:
            return PolicyResult(DecisionAction.DEFER, reasons + ["spread_too_wide"], ["execution_cost_high"])
        return PolicyResult(DecisionAction.ACCEPT, reasons, [])


class LatencyPolicy(BasePolicy):
    name = "LatencyPolicy"

    def __init__(self, max_signal_age_s: float, max_price_move_bps: float) -> None:
        super().__init__()
        self.max_signal_age_s = max_signal_age_s
        self.max_price_move_bps = max_price_move_bps

    def evaluate(self, signal: CandidateSignal, context: PolicyContext) -> PolicyResult:
        age_s = max((signal.received_ts - signal.signal_ts).total_seconds(), 0.0)
        px_move_bps = abs(context.current_price - signal.ref_price) / max(signal.ref_price, 1e-9) * 10_000
        reasons = [f"{self.name}: age_s={age_s:.2f}, move_bps={px_move_bps:.2f}"]
        if age_s > self.max_signal_age_s and px_move_bps > self.max_price_move_bps:
            return PolicyResult(DecisionAction.REJECT, reasons + ["late_signal_and_price_moved"], ["stale_signal"])
        if age_s > self.max_signal_age_s:
            return PolicyResult(DecisionAction.DEFER, reasons + ["signal_is_old"], ["timing_risk"])
        return PolicyResult(DecisionAction.ACCEPT, reasons, [])


class ConcentrationPolicy(BasePolicy):
    name = "ConcentrationPolicy"

    def __init__(self, max_exposure_per_market_pct: float) -> None:
        super().__init__()
        self.max_exposure_per_market_pct = max_exposure_per_market_pct

    def evaluate(self, signal: CandidateSignal, context: PolicyContext) -> PolicyResult:
        current = context.exposure_by_market.get(signal.market_id, 0.0)
        current_pct = current / max(context.capital, 1e-9)
        reasons = [f"{self.name}: current_pct={current_pct:.4f}"]
        if current_pct >= self.max_exposure_per_market_pct:
            return PolicyResult(DecisionAction.REJECT, reasons + ["market_cap_reached"], ["concentration_risk"])
        if current_pct >= self.max_exposure_per_market_pct * 0.8:
            return PolicyResult(DecisionAction.ACCEPT, reasons + ["near_market_cap_reduce_size"], ["concentration_risk"], 0.5)
        return PolicyResult(DecisionAction.ACCEPT, reasons, [])


class CorrelationPolicy(BasePolicy):
    name = "CorrelationPolicy"

    def evaluate(self, signal: CandidateSignal, context: PolicyContext) -> PolicyResult:
        related = context.correlation_map.get(signal.market_id, set())
        conflicting = [market for market in related if context.open_positions.get(market, 0.0) > 0]
        reasons = [f"{self.name}: related={len(related)}, conflicting={len(conflicting)}"]
        if conflicting:
            return PolicyResult(
                DecisionAction.REJECT,
                reasons + [f"high_correlation_with_open={','.join(conflicting)}"],
                ["correlation_risk"],
            )
        return PolicyResult(DecisionAction.ACCEPT, reasons, [])


class WalletDriftPolicy(BasePolicy):
    name = "WalletDriftPolicy"

    def __init__(self, drift_reject: float, drift_reduce: float) -> None:
        super().__init__()
        self.drift_reject = drift_reject
        self.drift_reduce = drift_reduce

    def evaluate(self, signal: CandidateSignal, context: PolicyContext) -> PolicyResult:
        baseline = context.wallet_risk_baseline.get(signal.wallet, 1.0)
        recent = context.wallet_recent_risk.get(signal.wallet, baseline)
        drift = abs(recent - baseline) / max(baseline, 1e-9)
        reasons = [f"{self.name}: baseline={baseline:.2f}, recent={recent:.2f}, drift={drift:.2f}"]
        if drift >= self.drift_reject:
            return PolicyResult(DecisionAction.REJECT, reasons + ["wallet_profile_shift_too_high"], ["style_drift"])
        if drift >= self.drift_reduce:
            return PolicyResult(DecisionAction.ACCEPT, reasons + ["wallet_drift_reduce_size"], ["style_drift"], 0.6)
        return PolicyResult(DecisionAction.ACCEPT, reasons, [])


class PolicyEngine:
    def __init__(self, chain_head: BasePolicy) -> None:
        self.chain_head = chain_head

    def decide(self, signal: CandidateSignal, context: PolicyContext) -> PolicyResult:
        return self.chain_head.handle(signal, context)
