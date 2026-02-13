from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BotState(str, Enum):
    IDLE = "IDLE"
    SCANNING = "SCANNING"
    VALIDATING = "VALIDATING"
    EXECUTING = "EXECUTING"
    COOLDOWN = "COOLDOWN"
    HALTED = "HALTED"


class DecisionAction(str, Enum):
    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    DEFER = "DEFER"


class WalletEventType(str, Enum):
    OPENED = "WalletTradeOpened"
    CLOSED = "WalletTradeClosed"


@dataclass(slots=True)
class WalletTradeEvent:
    event_type: WalletEventType
    wallet: str
    market_id: str
    side: str
    price: float
    size: float
    event_ts: datetime
    received_ts: datetime
    correlated_group: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class CandidateSignal:
    wallet: str
    market_id: str
    side: str
    ref_price: float
    notional: float
    signal_ts: datetime
    received_ts: datetime
    correlated_group: str | None = None
    is_two_leg: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PolicyContext:
    capital: float
    daily_pnl: float
    open_positions: dict[str, float]
    exposure_by_market: dict[str, float]
    correlation_map: dict[str, set[str]]
    wallet_risk_baseline: dict[str, float]
    wallet_recent_risk: dict[str, float]
    market_depth: float
    market_spread_bps: float
    current_price: float


@dataclass(slots=True)
class Decision:
    action: DecisionAction
    reasons: list[str]
    risks: list[str]
    confidence: int
    size_multiplier: float = 1.0


@dataclass(slots=True)
class DecisionCard:
    ts: datetime
    wallet: str
    market: str
    action: str
    reasons: list[str]
    risks: list[str]
    metrics: dict[str, Any]


@dataclass(slots=True)
class Fill:
    qty: float
    price: float
    slippage_bps: float


@dataclass(slots=True)
class ExecutionReport:
    signal: CandidateSignal
    executed_notional: float
    avg_price: float
    fills: list[Fill]
    one_leg_risk_triggered: bool
    status: str


@dataclass(slots=True)
class Position:
    market_id: str
    side: str
    qty: float
    avg_price: float
    wallet_source: str


@dataclass(slots=True)
class PortfolioSnapshot:
    ts: datetime
    equity: float
    cash: float
    exposure_total: float
    exposure_by_market: dict[str, float]
    open_positions: int
    drawdown: float
