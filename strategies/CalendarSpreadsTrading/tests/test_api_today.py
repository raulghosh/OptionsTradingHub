import dataclasses
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from snapshot_fakes import CFG, NO_EVENTS, NOW, make_deps, seeded_session_factory

from calscan.api.models import IvtsThresholds
from calscan.api.today import (
    build_today,
    candidates_section,
    curves_section,
    finite,
    freshness_section,
    last_run_section,
    positions_section,
    regime_section,
    trading_day_section,
)
from calscan.app.data import MarketSnapshot, load_market_snapshot
from calscan.store import repo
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


POSITION = dict(
    opened_ts=datetime(2026, 9, 1, 15), product="SPX", side="put", strike=6400.0,
    front_expiry=date(2026, 10, 9), back_expiry=date(2026, 11, 20), contracts=1,
    debit_paid=48.2, iv1_entry=0.159, iv2_entry=0.168, sigma_entry_pts=110.0,
    playbook="A", thesis=None, status="open",
)


def test_positions_carry_latest_mark(tmp_path: Path) -> None:
    with seeded_session_factory(tmp_path)() as s:
        pid = repo.insert_position(s, POSITION)
        repo.insert_position_mark(s, dict(
            ts=datetime(2026, 9, 9, 14), position_id=pid, spot=6450.0, mark_mid=61.4,
            pnl_pct=0.274, dist_sigma=0.41, dte1=30, ivts_now=0.88,
            verdict="CLOSE_OR_SCALE", verdict_reason="target hit",
        ))
        rows = positions_section(s)
    assert [(r.id, r.mark and r.mark.action, r.mark and r.mark.reason) for r in rows] == [
        (pid, "CLOSE_OR_SCALE", "target hit")
    ]


def test_unmarked_position_has_null_mark(tmp_path: Path) -> None:
    with seeded_session_factory(tmp_path)() as s:
        repo.insert_position(s, POSITION)
        assert positions_section(s)[0].mark is None


def test_candidates_summary(tmp_path: Path) -> None:
    with seeded_session_factory(tmp_path)() as s:
        summary = candidates_section(s, CFG)
        stored = {p: repo.get_candidates(s, p)[1] for p in CFG.products}
    assert summary.tradeable_by_product == {
        p: sum(all(c["gates_passed"].values()) for c in rows) for p, rows in stored.items()
    }
    assert len(summary.top) == min(4, sum(len(rows) for rows in stored.values()))
    tradeable = [not r.failed_gates for r in summary.top]
    assert tradeable == sorted(tradeable, reverse=True)  # tradeable rows first


def test_build_today_on_empty_db(tmp_path: Path) -> None:
    deps = make_deps(tmp_path, session_factory=get_session_factory(get_engine(tmp_path / "e.db")))
    with deps.session_factory() as s:
        today = build_today(s, deps, NOW)
    assert today.regime is None and today.curves == [] and today.last_run is None
    assert today.positions == [] and today.candidates.top == []
