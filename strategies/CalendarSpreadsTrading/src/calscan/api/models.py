"""Response models: the whole contract between calscan's API and the web UI.

TypeScript types are generated from the OpenAPI document these produce, so a change here is a
change to the frontend's types too (`npm run gen:api` in web/).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

Tenor = Literal["9d", "30d", "3m", "6m"]
Action = Literal["CLOSE", "CLOSE_OR_SCALE", "HEDGE", "WING_OR_REDUCE", "HOLD"]


class CurvePoint(BaseModel):
    tenor: Tenor
    days: int
    level: float | None


class TermCurve(BaseModel):
    label: Literal["today", "5d ago", "20d ago"]
    date: date
    points: list[CurvePoint]


class IvtsThresholds(BaseModel):
    carry_max: float
    backwardation: float
    backwardation_strong: float


class Regime(BaseModel):
    regime: str
    playbook: Literal["A", "B", "NONE"]
    note: str | None
    ivts: float
    slope_z: float | None
    rv10: float | None
    as_of: date
    thresholds: IvtsThresholds


class ScheduleSlot(BaseModel):
    time_et: str
    state: Literal["ran", "failed", "missed", "due"]


class TradingDay(BaseModel):
    now: datetime
    is_trading_day: bool
    slots: list[ScheduleSlot]


class Step(BaseModel):
    name: str
    ok: bool
    detail: str


class LastRun(BaseModel):
    ts: datetime
    ok: bool
    steps: list[Step]
    alerts: list[str]
    stale: bool
    expected_run: datetime | None


class Freshness(BaseModel):
    source: str
    latest: str | None
    fresh: bool
    note: str


class Credentials(BaseModel):
    """Facts about credentials, never the credentials themselves."""

    schwab_token_age_days: float | None
    schwab_token_lifetime_days: int
    alpaca_keys_present: bool


class Mark(BaseModel):
    ts: datetime
    pnl_pct: float
    dist_sigma: float
    dte1: int
    ivts_now: float | None
    action: Action
    reason: str


class PositionRow(BaseModel):
    id: int
    product: str
    side: str
    strike: float
    front_expiry: date
    back_expiry: date
    contracts: int
    playbook: str
    mark: Mark | None


class CandidateRow(BaseModel):
    product: str
    side: str
    strike: float
    front_expiry: date
    back_expiry: date
    ratio: float
    iv1: float
    iv2: float
    debit_mid: float
    net_theta: float
    soft_score: float
    failed_gates: list[str]


class CandidatesSummary(BaseModel):
    snapshot_ts: datetime | None
    tradeable_by_product: dict[str, int]
    top: list[CandidateRow]


class TodayResponse(BaseModel):
    regime: Regime | None
    curves: list[TermCurve]
    trading_day: TradingDay
    last_run: LastRun | None
    freshness: list[Freshness]
    credentials: Credentials
    positions: list[PositionRow]
    candidates: CandidatesSummary
