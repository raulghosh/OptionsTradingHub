"""Fixture data sources and a seeded database, shared by the snapshot and API tests."""

import math
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from calscan.api.deps import ApiDeps
from calscan.api.models import Credentials
from calscan.app.data import load_fixture_chain
from calscan.domain.models import Chain
from calscan.events import EventsCalendar
from calscan.jobs.snapshot import Sources, run_snapshot
from calscan.settings import AppConfig
from calscan.store.db import get_engine, get_session_factory

CFG = AppConfig.load()
NO_EVENTS = EventsCalendar(events=())
NOW = datetime(2026, 9, 9, 14, 0, tzinfo=UTC)  # Wed 10:00 ET, the fixtures' market date
LAST_CLOSE = date(2026, 9, 8)


def _business_days(end: date, n: int) -> list[date]:
    days: list[date] = []
    d = end
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    return sorted(days)


def _vix_csv(symbol: str) -> str:
    level = {"VIX": 15.0, "VIX9D": 14.5, "VIX3M": 17.5, "VIX6M": 18.5}[symbol]
    wave = math.cos if symbol == "VIX3M" else math.sin  # so VIX3M - VIX (slope_z) varies
    lines = ["DATE,OPEN,HIGH,LOW,CLOSE"]
    for i, d in enumerate(_business_days(LAST_CLOSE, 300)):
        v = level + 0.5 * wave(i / 7)
        lines.append(f"{d:%m/%d/%Y},{v},{v},{v},{v}")
    return "\n".join(lines)


def _spy_bars() -> list[dict[str, object]]:
    price, rows = 590.0, []
    for i, d in enumerate(_business_days(LAST_CLOSE, 60)):
        price *= 1.003 if i % 2 else 0.997  # ±0.3%/day → RV10 ≈ 5%, below the fixtures' 14% IV
        rows.append({"date": d, "open": price, "high": price, "low": price, "close": price,
                     "volume": 1_000_000})
    return rows


def fixture_chain(product: str) -> Chain:
    chain = load_fixture_chain(product)
    assert chain is not None
    return chain


def fake_sources(**overrides: object) -> Sources:
    base: dict[str, object] = dict(
        vix_csv=_vix_csv,
        vix_live=lambda: {"vix": 15.2, "vix9d": 14.8, "vix3m": 17.6, "vix6m": 18.6},
        spy_bars=_spy_bars,
        chain=fixture_chain,
    )
    base.update(overrides)
    return Sources(**base)  # type: ignore[arg-type]


class Recorder:
    def __init__(self) -> None:
        self.sent: list[list[str]] = []

    def __call__(self, alerts: list[str]) -> str:
        self.sent.append(alerts)
        return f"{len(alerts)} recorded"



def seeded_session_factory(tmp_path: Path, now: datetime = NOW) -> sessionmaker[Session]:
    """A fresh DB at tmp_path/test.db holding one successful snapshot run at `now`."""
    factory = get_session_factory(get_engine(tmp_path / "test.db"))
    with factory() as session:
        run_snapshot(session, CFG, fake_sources(), NO_EVENTS, Recorder(), now=now)
    return factory


def make_deps(tmp_path: Path, **overrides: object) -> ApiDeps:
    base: dict[str, object] = dict(
        session_factory=seeded_session_factory(tmp_path),
        cfg=CFG,
        events=NO_EVENTS,
        sources=fake_sources,
        notify=Recorder(),
        credentials=lambda: Credentials(
            schwab_token_age_days=3.1, schwab_token_lifetime_days=7, alpaca_keys_present=True
        ),
        clock=lambda: NOW,
    )
    base.update(overrides)
    return ApiDeps(**base)  # type: ignore[arg-type]


@contextmanager
def lock_held_elsewhere(db_path: Path) -> Iterator[None]:
    """Another process holding the database's snapshot lock, as a scheduled run would."""
    script = (
        "import fcntl, sys; f = open(sys.argv[1], 'w'); fcntl.flock(f, fcntl.LOCK_EX); "
        "print('held', flush=True); sys.stdin.read()"
    )
    holder = subprocess.Popen(
        [sys.executable, "-c", script, f"{db_path}.lock"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    )
    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        yield
    finally:
        holder.communicate("")  # closing stdin lets the holder exit and release the lock
