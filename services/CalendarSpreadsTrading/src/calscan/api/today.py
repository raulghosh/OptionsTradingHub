"""The Today page's read model: what the four questions on that page need, computed here so the
UI only formats. Mirrors app/Home.py until Streamlit is retired."""

from __future__ import annotations

import math
from datetime import UTC, datetime, time, timedelta
from typing import Literal

from sqlalchemy.orm import Session

from calscan.api.models import (
    CurvePoint,
    IvtsThresholds,
    Regime,
    ScheduleSlot,
    TermCurve,
    Tenor,
    TradingDay,
)
from calscan.app.data import MarketSnapshot
from calscan.events import EventsCalendar, is_trading_day
from calscan.jobs.snapshot import ET
from calscan.settings import AppConfig
from calscan.store import repo

TENORS: list[tuple[Tenor, str, int]] = [
    ("9d", "vix9d", 9),
    ("30d", "vix", 30),
    ("3m", "vix3m", 91),
    ("6m", "vix6m", 182),
]
CURVE_OFFSETS: list[tuple[Literal["today", "5d ago", "20d ago"], int]] = [
    ("today", 0),
    ("5d ago", 5),
    ("20d ago", 20),
]


def finite(x: float | None) -> float | None:
    return x if x is not None and math.isfinite(x) else None


def regime_section(snap: MarketSnapshot | None, cfg: AppConfig) -> Regime | None:
    if snap is None:
        return None
    return Regime(
        regime=snap.regime.regime,
        playbook=snap.regime.playbook,  # type: ignore[arg-type]  # "A" | "B" | "NONE"
        note=snap.regime.note,
        ivts=snap.ivts,
        slope_z=finite(snap.slope_z),
        rv10=finite(snap.rv10),
        as_of=snap.as_of,
        thresholds=IvtsThresholds(
            carry_max=cfg.regime.ivts_carry_max,
            backwardation=cfg.regime.ivts_backwardation,
            backwardation_strong=cfg.regime.ivts_backwardation_strong,
        ),
    )


def curves_section(snap: MarketSnapshot | None) -> list[TermCurve]:
    """Today, 5 and 20 trading days back: the same offsets as the Regime page."""
    if snap is None:
        return []
    df = snap.vix_family_df
    curves: list[TermCurve] = []
    for label, offset in CURVE_OFFSETS:
        idx = len(df) - 1 - offset
        if idx < 0:
            continue
        row = df.iloc[idx]
        points = [
            CurvePoint(tenor=tenor, days=days, level=finite(float(row[col])))
            for tenor, col, days in TENORS
        ]
        curves.append(TermCurve(label=label, date=df.index[idx].date(), points=points))
    return curves


def trading_day_section(
    session: Session, cfg: AppConfig, events: EventsCalendar, now: datetime
) -> TradingDay:
    day = now.astimezone(ET).date()
    if not is_trading_day(day, events):
        return TradingDay(now=now, is_trading_day=False, slots=[])

    starts = [
        datetime.combine(day, time.fromisoformat(t), tzinfo=ET)
        for t in sorted(cfg.schedule.run_times_et)
    ]
    end_of_day = datetime.combine(day + timedelta(days=1), time(0), tzinfo=ET)
    runs = repo.get_snapshot_runs_since(session, starts[0].astimezone(UTC).replace(tzinfo=None))
    grace = timedelta(minutes=cfg.schedule.stale_after_minutes)

    slots: list[ScheduleSlot] = []
    for i, start in enumerate(starts):
        until = starts[i + 1] if i + 1 < len(starts) else end_of_day
        in_window = [r for r in runs if start <= r["ts"].replace(tzinfo=UTC) < until]
        state: Literal["ran", "failed", "missed", "due"]
        if start > now:
            state = "due"
        elif in_window:  # the latest run decides, so a manual rerun after a failure counts
            state = "ran" if in_window[-1]["ok"] else "failed"
        else:
            state = "missed" if now >= start + grace else "due"
        slots.append(ScheduleSlot(time_et=f"{start:%H:%M}", state=state))
    return TradingDay(now=now, is_trading_day=True, slots=slots)
