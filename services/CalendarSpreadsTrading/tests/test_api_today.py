import dataclasses
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from snapshot_fakes import CFG, NO_EVENTS, NOW, seeded_session_factory

from calscan.api.models import IvtsThresholds
from calscan.api.today import (
    curves_section,
    finite,
    freshness_section,
    last_run_section,
    regime_section,
    trading_day_section,
)
from calscan.app.data import MarketSnapshot, load_market_snapshot
from calscan.store.db import get_engine, get_session_factory


def _snapshot(tmp_path: Path) -> MarketSnapshot:
    with seeded_session_factory(tmp_path)() as s:
        snap = load_market_snapshot(s, CFG, NO_EVENTS)
    assert snap is not None
    return snap


def test_regime_matches_market_snapshot(tmp_path: Path) -> None:
    snap = _snapshot(tmp_path)
    r = regime_section(snap, CFG)
    assert r is not None and r.ivts == pytest.approx(snap.ivts)
    assert r.regime == snap.regime.regime and r.playbook == snap.regime.playbook
    assert r.as_of == snap.as_of
    assert r.thresholds == IvtsThresholds(
        carry_max=0.92, backwardation=1.00, backwardation_strong=1.05
    )


def test_regime_nan_becomes_null(tmp_path: Path) -> None:
    snap = dataclasses.replace(_snapshot(tmp_path), rv10=float("nan"), slope_z=float("nan"))
    r = regime_section(snap, CFG)
    assert r is not None and r.rv10 is None and r.slope_z is None


def test_regime_and_curves_empty_without_history() -> None:
    assert regime_section(None, CFG) is None
    assert curves_section(None) == []


def test_curves_today_5d_20d(tmp_path: Path) -> None:
    snap = _snapshot(tmp_path)
    curves = curves_section(snap)
    assert [c.label for c in curves] == ["today", "5d ago", "20d ago"]
    assert curves[0].date == snap.as_of
    assert [(p.tenor, p.days) for p in curves[0].points] == [
        ("9d", 9), ("30d", 30), ("3m", 91), ("6m", 182)
    ]
    assert curves[0].points[1].level == pytest.approx(snap.vix)


def test_slots_after_one_morning_run(tmp_path: Path) -> None:  # seeded run at 10:00 ET
    with seeded_session_factory(tmp_path)() as s:
        day = trading_day_section(s, CFG, NO_EVENTS, NOW)
    assert day.is_trading_day
    assert [(x.time_et, x.state) for x in day.slots] == [
        ("09:45", "ran"), ("12:30", "due"), ("15:30", "due")
    ]


def test_slot_missed_after_grace(tmp_path: Path) -> None:  # 13:00 ET: 12:30 + 20 min, no run
    with seeded_session_factory(tmp_path)() as s:
        day = trading_day_section(s, CFG, NO_EVENTS, NOW + timedelta(hours=3))
    assert day.slots[1].state == "missed"


def test_weekend_has_no_slots(tmp_path: Path) -> None:
    with seeded_session_factory(tmp_path)() as s:
        day = trading_day_section(s, CFG, NO_EVENTS, datetime(2026, 9, 12, 15, 0, tzinfo=UTC))
    assert not day.is_trading_day and day.slots == []


def test_finite() -> None:
    assert [finite(x) for x in (None, float("nan"), float("inf"), 1.5)] == [None, None, None, 1.5]


def test_last_run_after_seed(tmp_path: Path) -> None:
    with seeded_session_factory(tmp_path)() as s:
        run = last_run_section(s, CFG, NO_EVENTS, NOW)
    assert run is not None and run.ok and run.ts.tzinfo is not None
    assert run.stale is False and run.steps[0].name == "vix_history"


def test_last_run_stale_when_slot_missed(tmp_path: Path) -> None:
    with seeded_session_factory(tmp_path)() as s:
        run = last_run_section(s, CFG, NO_EVENTS, NOW + timedelta(hours=3))
    assert run is not None and run.stale


def test_empty_db_has_no_last_run_and_unfresh_rows(tmp_path: Path) -> None:
    with get_session_factory(get_engine(tmp_path / "empty.db"))() as s:
        assert last_run_section(s, CFG, NO_EVENTS, NOW) is None
        rows = freshness_section(s, CFG, NO_EVENTS, NOW)
    assert rows and all(not r.fresh and r.latest is None for r in rows)


def test_freshness_after_seed(tmp_path: Path) -> None:
    with seeded_session_factory(tmp_path)() as s:
        rows = freshness_section(s, CFG, NO_EVENTS, NOW)
    assert [r.source for r in rows][:2] == ["VIX family", "SPY daily bars"]
    assert {r.source for r in rows} >= {f"{p} chain" for p in CFG.products}
    assert all(r.fresh for r in rows)
