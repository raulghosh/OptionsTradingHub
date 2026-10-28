"""The Today page's read model: what the four questions on that page need, computed here so the
UI only formats. Mirrors app/Home.py until Streamlit is retired."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from sqlalchemy.orm import Session

from calscan.api.models import (
    CurvePoint,
    Freshness,
    IvtsThresholds,
    LastRun,
    Regime,
    ScheduleSlot,
    Step,
    Tenor,
    TermCurve,
    TradingDay,
)
from calscan.app.data import MarketSnapshot
from calscan.events import EventsCalendar, is_trading_day, previous_trading_day
from calscan.jobs.snapshot import ET, latest_expected_run, snapshot_is_stale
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


def _utc(ts: datetime) -> datetime:
    """DB timestamps are naive UTC; the API always says so explicitly."""
    return ts.replace(tzinfo=UTC)


def last_run_section(
    session: Session, cfg: AppConfig, events: EventsCalendar, now: datetime
) -> LastRun | None:
    run = repo.get_latest_snapshot_run(session)
    if run is None:
        return None
    expected = latest_expected_run(now, cfg.schedule.run_times_et, events)
    return LastRun(
        ts=_utc(run["ts"]),
        ok=run["ok"],
        steps=[Step(**step) for step in run["report"]["steps"]],
        alerts=list(run["report"]["alerts"]),
        stale=snapshot_is_stale(run["ts"], now, cfg, events),
        expected_run=expected.astimezone(UTC) if expected else None,
    )


def freshness_section(
    session: Session, cfg: AppConfig, events: EventsCalendar, now: datetime
) -> list[Freshness]:
    """Each source judged against the trading calendar, as on Home.py's Data freshness table."""
    expected_close = previous_trading_day(now.astimezone(ET).date(), events)

    def daily(source: str, last: date | None) -> Freshness:
        fresh = last is not None and last >= expected_close
        return Freshness(
            source=source,
            latest=last.isoformat() if last else None,
            fresh=fresh,
            note="" if fresh else f"expected a close from {expected_close.isoformat()}",
        )

    def snapshot(source: str, ts: datetime | None) -> Freshness:
        fresh = ts is not None and not snapshot_is_stale(ts, now, cfg, events)
        return Freshness(
            source=source,
            latest=_utc(ts).isoformat() if ts else None,
            fresh=fresh,
            note="" if fresh else "missed the latest scheduled run",
        )

    vix_df = repo.get_vix_family_daily(session)
    spy_df = repo.get_spy_daily(session)
    curves = repo.get_latest_atm_curves(session)
    rows = [
        daily("VIX family", vix_df.index[-1].date() if len(vix_df) else None),
        daily("SPY daily bars", spy_df.index[-1].date() if len(spy_df) else None),
    ]
    rows += [
        snapshot(
            f"{product} chain", curves[product][0]["snapshot_ts"] if product in curves else None
        )
        for product in cfg.products
    ]
    open_ids = [p["id"] for p in repo.get_positions(session, status="open")]
    if open_ids:  # the least recently marked open position sets the status
        marks = repo.get_latest_marks(session)
        oldest = [marks[i]["ts"] if i in marks else None for i in open_ids]
        rows.append(
            snapshot(
                f"Marks for {len(open_ids)} open position(s)",
                None if None in oldest else min(ts for ts in oldest if ts is not None),
            )
        )
    return rows
