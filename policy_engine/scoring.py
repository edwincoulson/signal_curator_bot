from __future__ import annotations

from signal_curator_bot.models import CandidateSignal, DecisionAction, PolicyContext
from signal_curator_bot.policy_engine.policies import PolicyResult


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def confidence_score(signal: CandidateSignal, context: PolicyContext, result: PolicyResult) -> int:
    score = 50.0

    score += _clamp(context.market_depth / 10_000, 0, 20)
    score += _clamp((30 - context.market_spread_bps) / 30 * 10, -10, 10)

    baseline = context.wallet_risk_baseline.get(signal.wallet, 1.0)
    recent = context.wallet_recent_risk.get(signal.wallet, baseline)
    drift = abs(recent - baseline) / max(baseline, 1e-9)
    score += _clamp((1 - drift) * 15, -15, 15)

    if result.action == DecisionAction.REJECT:
        score -= 40
    elif result.action == DecisionAction.DEFER:
        score -= 20

    score *= result.size_multiplier
    return int(round(_clamp(score, 0, 100)))
