from __future__ import annotations

import argparse
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from signal_curator_bot.adapters.clob_adapter import ClobAdapter
from signal_curator_bot.adapters.wallet_events_adapter import JsonWalletEventsSource
from signal_curator_bot.app.config_loader import load_config
from signal_curator_bot.app.reporting import build_final_report
from signal_curator_bot.event_bus import EventBus
from signal_curator_bot.execution.paper_execution import PaperExecutionConfig, PaperExecutionEngine
from signal_curator_bot.ledger.immutable_ledger import ImmutableLedger
from signal_curator_bot.models import BotState, CandidateSignal, Decision, DecisionAction, DecisionCard, PolicyContext, PortfolioSnapshot
from signal_curator_bot.policy_engine.policies import (
    ConcentrationPolicy,
    CorrelationPolicy,
    LatencyPolicy,
    LiquidityPolicy,
    PolicyEngine,
    WalletDriftPolicy,
)
from signal_curator_bot.policy_engine.scoring import confidence_score
from signal_curator_bot.risk import PositionSizer, RiskConfig, RiskManager
from signal_curator_bot.state_machine import BotStateMachine


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Signal Curator paper trading bot")
    parser.add_argument("--config", required=True, help="Path to config.yaml")
    parser.add_argument("--duration-minutes", type=float, default=30.0)
    parser.add_argument("--sleep-per-event", type=float, default=0.02)
    return parser.parse_args()


def build_policy_engine(cfg: dict) -> PolicyEngine:
    p1 = LiquidityPolicy(min_depth=float(cfg["liquidity"]["min_depth"]), max_spread_bps=float(cfg["liquidity"]["max_spread_bps"]))
    p2 = LatencyPolicy(
        max_signal_age_s=float(cfg["latency"]["max_signal_age_s"]),
        max_price_move_bps=float(cfg["latency"]["max_price_move_bps"]),
    )
    p3 = ConcentrationPolicy(max_exposure_per_market_pct=float(cfg["concentration"]["max_exposure_per_market_pct"]))
    p4 = CorrelationPolicy()
    p5 = WalletDriftPolicy(
        drift_reject=float(cfg["wallet_drift"]["drift_reject"]),
        drift_reduce=float(cfg["wallet_drift"]["drift_reduce"]),
    )
    p1.set_next(p2).set_next(p3).set_next(p4).set_next(p5)
    return PolicyEngine(chain_head=p1)


def main() -> None:
    args = parse_args()
    cfg = load_config(args.config)

    output_dir = Path(cfg.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    ledger = ImmutableLedger(
        jsonl_path=str(output_dir / "immutable_ledger.jsonl"),
        csv_path=str(output_dir / "portfolio_summary.csv"),
    )

    bus = EventBus()
    sm = BotStateMachine()
    source = JsonWalletEventsSource(cfg.wallet_events_path)
    clob = ClobAdapter(cfg.clob_base_url)

    policy_engine = build_policy_engine(cfg.policies)
    risk_mgr = RiskManager(
        RiskConfig(
            max_open_positions=cfg.max_open_positions,
            max_daily_loss=cfg.max_daily_loss,
            max_exposure_per_market=cfg.max_exposure_per_market,
        )
    )
    sizer = PositionSizer(cfg.high_conf_range, cfg.low_conf_range)
    execution = PaperExecutionEngine(PaperExecutionConfig())

    equity = cfg.initial_capital
    cash = cfg.initial_capital
    peak_equity = equity
    daily_pnl = 0.0
    positions: dict[str, float] = {}
    exposure_by_market: dict[str, float] = {}

    def safe_transition(to_state: BotState, reason: str) -> None:
        if sm.state == to_state:
            return
        sm.transition(to_state, reason)

    def wallet_event_handler(evt: object) -> None:
        nonlocal equity, cash, peak_equity, daily_pnl, positions, exposure_by_market

        e = evt
        if e.event_type.value == "WalletTradeClosed":
            card = DecisionCard(
                ts=datetime.now(timezone.utc),
                wallet=e.wallet,
                market=e.market_id,
                action="CLOSE_SYNC",
                reasons=["wallet_position_closed_signal"],
                risks=[],
                metrics={"price": e.price, "size": e.size},
            )
            ledger.append_decision_card(card)
            if e.market_id in positions:
                released = exposure_by_market.get(e.market_id, 0.0) * 0.9
                cash += released
                exposure_by_market[e.market_id] = 0.0
                del positions[e.market_id]
            return

        if sm.state == BotState.IDLE:
            safe_transition(BotState.SCANNING, "event_received")
        elif sm.state == BotState.COOLDOWN:
            safe_transition(BotState.SCANNING, "cooldown_complete")

        safe_transition(BotState.VALIDATING, "candidate_build")

        signal = CandidateSignal(
            wallet=e.wallet,
            market_id=e.market_id,
            side=e.side,
            ref_price=e.price,
            notional=e.size * e.price,
            signal_ts=e.event_ts,
            received_ts=e.received_ts,
            correlated_group=e.correlated_group,
            is_two_leg=bool(e.metadata.get("is_two_leg", False)),
            metadata=e.metadata,
        )

        if cfg.enable_live_market_reads:
            try:
                book = clob.fetch_orderbook(signal.market_id)
                depth, spread_bps = clob.summarize_orderbook(book)
                current_price = clob.fetch_mid_price(signal.market_id, fallback=signal.ref_price)
            except Exception:  # noqa: BLE001
                depth = float(signal.metadata.get("depth", 10000))
                spread_bps = float(signal.metadata.get("spread_bps", 20))
                current_price = float(signal.metadata.get("current_price", signal.ref_price))
        else:
            depth = float(signal.metadata.get("depth", 10000))
            spread_bps = float(signal.metadata.get("spread_bps", 20))
            current_price = float(signal.metadata.get("current_price", signal.ref_price))

        context = PolicyContext(
            capital=equity,
            daily_pnl=daily_pnl,
            open_positions=positions,
            exposure_by_market=exposure_by_market,
            correlation_map=cfg.correlation_map,
            wallet_risk_baseline=cfg.wallet_risk_baseline,
            wallet_recent_risk=cfg.wallet_recent_risk,
            market_depth=depth,
            market_spread_bps=spread_bps,
            current_price=current_price,
        )

        healthy, risk_reasons = risk_mgr.validate_portfolio(open_positions=len(positions), daily_pnl=daily_pnl)
        policy_result = policy_engine.decide(signal, context)
        conf = confidence_score(signal, context, policy_result)

        decision = Decision(
            action=policy_result.action if healthy else DecisionAction.REJECT,
            reasons=policy_result.reasons + ([] if healthy else risk_reasons),
            risks=policy_result.risks,
            confidence=conf,
            size_multiplier=policy_result.size_multiplier,
        )

        target_frac = sizer.size_fraction(confidence=decision.confidence) * decision.size_multiplier
        market_cap_frac = cfg.max_exposure_per_market - (exposure_by_market.get(signal.market_id, 0.0) / max(equity, 1e-9))
        target_frac = max(0.0, min(target_frac, market_cap_frac))
        target_notional = equity * target_frac

        card = DecisionCard(
            ts=datetime.now(timezone.utc),
            wallet=signal.wallet,
            market=signal.market_id,
            action=decision.action.value,
            reasons=decision.reasons,
            risks=decision.risks,
            metrics={
                "confidence": decision.confidence,
                "size_fraction": round(target_frac, 6),
                "market_depth": depth,
                "spread_bps": spread_bps,
                "price": current_price,
                "daily_pnl": daily_pnl,
            },
        )
        ledger.append_decision_card(card)

        if decision.action != DecisionAction.ACCEPT or target_notional <= 0:
            safe_transition(BotState.COOLDOWN, "decision_not_executed")
            time.sleep(cfg.cooldown_seconds)
            safe_transition(BotState.SCANNING, "resume")
            return

        safe_transition(BotState.EXECUTING, "accepted_signal")
        report = execution.execute(signal, target_notional, market_depth=depth)
        exposure_by_market[signal.market_id] = exposure_by_market.get(signal.market_id, 0.0) + report.executed_notional
        positions[signal.market_id] = positions.get(signal.market_id, 0.0) + report.executed_notional
        cash -= report.executed_notional

        mtm = report.executed_notional * (1 if signal.side.lower() == "buy" else -1) * 0.002
        daily_pnl += mtm
        equity = cash + sum(exposure_by_market.values()) + daily_pnl
        peak_equity = max(peak_equity, equity)
        drawdown = (peak_equity - equity) / max(peak_equity, 1e-9)

        ledger.append_trade(
            {
                "market_id": signal.market_id,
                "wallet": signal.wallet,
                "status": report.status,
                "executed_notional": round(report.executed_notional, 4),
                "avg_price": round(report.avg_price, 6),
                "one_leg_risk": report.one_leg_risk_triggered,
                "fills": [asdict(f) for f in report.fills],
            }
        )

        snapshot = PortfolioSnapshot(
            ts=datetime.now(timezone.utc),
            equity=equity,
            cash=cash,
            exposure_total=sum(exposure_by_market.values()),
            exposure_by_market=exposure_by_market.copy(),
            open_positions=len([v for v in positions.values() if v > 0]),
            drawdown=drawdown,
        )
        ledger.append_snapshot(snapshot)

        safe_transition(BotState.COOLDOWN, "post_execution")
        time.sleep(cfg.cooldown_seconds)
        safe_transition(BotState.SCANNING, "resume")

    bus.subscribe("wallet_event", wallet_event_handler)

    end_time = time.monotonic() + args.duration_minutes * 60
    events = list(source.stream_events())
    if not events:
        raise RuntimeError("No wallet events loaded")

    idx = 0
    while time.monotonic() < end_time:
        evt = events[idx % len(events)]
        bus.publish("wallet_event", evt)
        idx += 1
        time.sleep(args.sleep_per_event)

    report = build_final_report(
        jsonl_path=str(output_dir / "immutable_ledger.jsonl"),
        csv_path=str(output_dir / "portfolio_summary.csv"),
        out_path=str(output_dir / "final_report.json"),
    )
    print("Simulation completed")
    print(f"Decisions: {report['decisions_total']}")
    print(f"Max drawdown: {report['max_drawdown']}")


if __name__ == "__main__":
    main()
