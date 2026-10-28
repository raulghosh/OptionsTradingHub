# React frontend, phase 1 (API skeleton, hub shell, Today) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the hub shell and the CalendarSpreadsTrading Today page in React, backed by a FastAPI module inside `calscan`, alongside the existing Streamlit app.

**Architecture:** `calscan.api` is a FastAPI app built by `create_app(deps)` around the same `repo`, `domain` and `jobs` calls Streamlit's Home page makes; all dependencies (DB, clock, data sources, credentials health) are injected so tests run on fixture data. `web/` is one Vite + React + TypeScript app: `src/platform/` holds the shell and the display-name rule, `src/services/CalendarSpreadsTrading/` holds this service's pages; TypeScript types are generated from the API's OpenAPI document.

**Tech Stack:** Python 3.12, FastAPI, uvicorn, pydantic 2, pytest. Node 20.11 (installed), Vite 6, React 19, TypeScript 5.8, React Router 7, TanStack Query 5, d3-scale 4 + d3-shape 3, openapi-typescript 7, Vitest 3 + Testing Library, Playwright (installed Chrome), ESLint 9.

**Spec:** [docs/superpowers/specs/2026-10-28-react-frontend-design.md](../specs/2026-10-28-react-frontend-design.md) — read its Visual design section before Tasks 9–11; the mockup HTML beside it is the reference for tokens, spacing and the chart.

## Global Constraints

- No financial or calendar math in TypeScript. P&L, σ distance, IVTS, staleness and slot states arrive computed from the API; TS only formats.
- No credential in any API response. Health is reported as `schwab_token_age_days`, `schwab_token_lifetime_days`, `alpaca_keys_present`.
- API binds to `127.0.0.1` only, port `8601`, under the prefix `/api/CalendarSpreadsTrading`. No auth in v1.
- Datetimes cross the API as UTC with an explicit offset; the UI shows them in `America/New_York` with an "ET" suffix.
- Non-finite floats (NaN, inf) cross the API as `null`.
- Display names derive from ids with the CLAUDE.md regex; never a hand-written name table.
- Copy is sentence case, no all-caps labels; the run button says "Run snapshot now"; the page footer says "Decision support only. Nothing on this page sends an order."
- Colour tokens, type scale and status mapping exactly as the spec's tables (HOLD → good, HEDGE and WING_OR_REDUCE → warning, CLOSE_OR_SCALE → serious, CLOSE → critical); every status has an icon and a word.
- Typeface Archivo variable (weight and width axes), self-hosted via `@fontsource-variable/archivo`.
- `prefers-reduced-motion` disables the curve draw-in.
- Streamlit stays untouched and running in this phase.

**Live checking:** from Task 6 on the UI is runnable (`npm --prefix web run dev:fixtures` needs no backend once Task 7 lands). After Tasks 8, 9 and 10, stop and tell the user what is newly visible and which URL to open, with a screenshot, before continuing.

**Deviation from the spec, deliberate:** the spec lists the session strip under `src/platform/`. It reads CalendarSpreadsTrading's own schedule and no other service has one, so per CLAUDE.md ("graduates to shared when a second service actually needs it") it lives in the service folder and reaches the hub bar through the shell's `headerExtra` slot.

## Review Focus

1. **Empty database** (fresh install, nothing ever run): `/today` returns 200 with `regime: null`, `curves: []`, `last_run: null`; the page shows "No snapshot has run yet." and the run button, never a crash. → Task 3 and Task 10 tests.
2. **NaN inputs** (no SPY history so RV10 is NaN; short VIX history so slope z is NaN): JSON carries `null`, the page shows "unknown". → Task 2 and Task 10 tests.
3. **Weekend or holiday:** `trading_day.is_trading_day` is false and `slots` is empty; the session strip reads "Market closed today". → Task 2 and Task 9 tests.
4. **Double-click or a scheduled run in flight:** a second `POST /snapshot-runs` gets 409 "A snapshot is already running."; the button is disabled while pending and shows that message on 409. → Task 5 and Task 10 tests.
5. **Another website in the same browser** POSTing to the API, or a DNS-rebinding Host: rejected (403 without the `X-Calscan-Client` header, 400 for an unknown Host). → Task 5 tests.

---

### Task 1: API contract, dependencies and app skeleton

**Files:**
- Modify: `services/CalendarSpreadsTrading/pyproject.toml` (add `fastapi>=0.115`, `uvicorn>=0.30` to `dependencies`)
- Modify: `pyproject.toml` (root `dev` group: add `httpx>=0.27`)
- Create: `services/CalendarSpreadsTrading/src/calscan/api/__init__.py` (empty)
- Create: `services/CalendarSpreadsTrading/src/calscan/api/models.py`
- Create: `services/CalendarSpreadsTrading/src/calscan/api/deps.py`
- Create: `services/CalendarSpreadsTrading/src/calscan/api/app.py`
- Create: `services/CalendarSpreadsTrading/src/calscan/api/serve.py`
- Create: `services/CalendarSpreadsTrading/tests/snapshot_fakes.py` (moved from `test_snapshot.py`)
- Modify: `services/CalendarSpreadsTrading/tests/test_snapshot.py` (import the moved helpers)
- Test: `services/CalendarSpreadsTrading/tests/test_api_app.py`

**Interfaces:**
- Produces, in `calscan.api.models` (pydantic `BaseModel`s; this is the whole phase-1 contract):
  ```python
  Tenor = Literal["9d", "30d", "3m", "6m"]
  Action = Literal["CLOSE", "CLOSE_OR_SCALE", "HEDGE", "WING_OR_REDUCE", "HOLD"]
  class CurvePoint:  tenor: Tenor; days: int; level: float | None
  class TermCurve:   label: Literal["today", "5d ago", "20d ago"]; date: date; points: list[CurvePoint]
  class IvtsThresholds: carry_max: float; backwardation: float; backwardation_strong: float
  class Regime:      regime: str; playbook: Literal["A", "B", "NONE"]; note: str | None
                     ivts: float; slope_z: float | None; rv10: float | None; as_of: date
                     thresholds: IvtsThresholds
  class ScheduleSlot: time_et: str; state: Literal["ran", "failed", "missed", "due"]
  class TradingDay:  now: datetime; is_trading_day: bool; slots: list[ScheduleSlot]
  class Step:        name: str; ok: bool; detail: str
  class LastRun:     ts: datetime; ok: bool; steps: list[Step]; alerts: list[str]
                     stale: bool; expected_run: datetime | None
  class Freshness:   source: str; latest: str | None; fresh: bool; note: str
  class Credentials: schwab_token_age_days: float | None; schwab_token_lifetime_days: int
                     alpaca_keys_present: bool
  class Mark:        ts: datetime; pnl_pct: float; dist_sigma: float; dte1: int
                     ivts_now: float | None; action: Action; reason: str
  class PositionRow: id: int; product: str; side: str; strike: float; front_expiry: date
                     back_expiry: date; contracts: int; playbook: str; mark: Mark | None
  class CandidateRow: product: str; side: str; strike: float; front_expiry: date
                     back_expiry: date; ratio: float; iv1: float; iv2: float; debit_mid: float
                     net_theta: float; soft_score: float; failed_gates: list[str]
  class CandidatesSummary: snapshot_ts: datetime | None; tradeable_by_product: dict[str, int]
                     top: list[CandidateRow]
  class TodayResponse: regime: Regime | None; curves: list[TermCurve]; trading_day: TradingDay
                     last_run: LastRun | None; freshness: list[Freshness]
                     credentials: Credentials; positions: list[PositionRow]
                     candidates: CandidatesSummary
  ```
- Produces, in `calscan.api.deps`:
  ```python
  @dataclass(frozen=True)
  class ApiDeps:
      session_factory: sessionmaker[Session]
      cfg: AppConfig
      events: EventsCalendar
      sources: Callable[[], Sources]
      notify: Callable[[list[str]], str]
      credentials: Callable[[], Credentials]
      clock: Callable[[], datetime]          # returns aware UTC
  def build_deps(settings: Settings, session_factory: sessionmaker[Session] | None = None) -> ApiDeps
  ```
  `build_deps` wires `sources=lambda: live_sources(settings)` (lazy, so building deps never touches Schwab), `alert_sender(cfg, secrets)`, `load_events()`, `datetime.now(UTC)`, and credentials from `token_age_days(secrets)`, `REFRESH_TOKEN_DAYS`, `bool(secrets.alpaca_api_key and secrets.alpaca_secret_key)`.
- Produces, in `calscan.api.app`: `PREFIX = "/api/CalendarSpreadsTrading"`, `create_app(deps: ApiDeps) -> FastAPI`, `GET {PREFIX}/health -> {"ok": true}`.
- Produces, in `calscan.api.serve`: `HOST = "127.0.0.1"`, `PORT = 8601`, `main() -> None` (calls `uvicorn.run(create_app(build_deps(Settings.load())), host=HOST, port=PORT)`; takes no host argument).
- Produces, in `tests/snapshot_fakes.py`: `CFG`, `NO_EVENTS`, `NOW` (2026-09-09 14:00 UTC, Wed 10:00 ET), `LAST_CLOSE`, `fake_sources(**overrides) -> Sources`, `Recorder`, `seeded_session_factory(tmp_path: Path, now: datetime = NOW) -> sessionmaker[Session]` (creates `tmp_path/"test.db"`, runs one `run_snapshot` with `fake_sources()` at `now`, returns the factory). These are `test_snapshot.py`'s `_vix_csv`, `_spy_bars`, `_fixture_chain`, `_sources`, `Recorder`, constants, moved verbatim and renamed; `test_snapshot.py` imports them (`from snapshot_fakes import ...`).

- [ ] **Step 1: Move the fixtures** into `tests/snapshot_fakes.py`, update `test_snapshot.py` imports, run `uv run pytest services/CalendarSpreadsTrading/tests/test_snapshot.py -q`. Expected: same pass count as before the move.

- [ ] **Step 2: Write the failing tests** in `tests/test_api_app.py`:

```python
def make_deps(tmp_path: Path, **overrides: object) -> ApiDeps:
    base = dict(
        session_factory=seeded_session_factory(tmp_path), cfg=CFG, events=NO_EVENTS,
        sources=fake_sources, notify=Recorder(),
        credentials=lambda: Credentials(schwab_token_age_days=3.1,
                                        schwab_token_lifetime_days=7, alpaca_keys_present=True),
        clock=lambda: NOW,
    )
    base.update(overrides)
    return ApiDeps(**base)  # type: ignore[arg-type]

def test_health(tmp_path: Path) -> None:
    client = TestClient(create_app(make_deps(tmp_path)))
    assert client.get("/api/CalendarSpreadsTrading/health").json() == {"ok": True}

def test_serve_binds_loopback_only(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}
    monkeypatch.setattr(serve.uvicorn, "run", lambda app, **kw: seen.update(kw))
    monkeypatch.setattr(serve.Settings, "load", classmethod(lambda cls: None))  # never read .env
    monkeypatch.setattr(serve, "build_deps", lambda settings: None)
    monkeypatch.setattr(serve, "create_app", lambda deps: object())
    serve.main()
    assert seen == {"host": "127.0.0.1", "port": 8601}

def test_build_deps_credentials_carry_no_secret_values(tmp_path: Path) -> None:
    secrets = Secrets(_env_file=None, schwab_app_key="APPKEY123", schwab_app_secret="APPSECRET456",
                      alpaca_api_key="ALPACAKEY789", alpaca_secret_key="ALPACASECRET0",
                      schwab_token_path=str(tmp_path / "absent.json"))
    deps = build_deps(Settings(config=CFG, secrets=secrets),
                      session_factory=seeded_session_factory(tmp_path))
    dumped = deps.credentials().model_dump_json()
    assert deps.credentials() == Credentials(schwab_token_age_days=None,
                                             schwab_token_lifetime_days=7,
                                             alpaca_keys_present=True)
    for value in ("APPKEY123", "APPSECRET456", "ALPACAKEY789", "ALPACASECRET0"):
        assert value not in dumped
```

- [ ] **Step 3: Run** `uv run pytest services/CalendarSpreadsTrading/tests/test_api_app.py -q`. Expected: FAIL, `ModuleNotFoundError: calscan.api`.

- [ ] **Step 4: Implement** `models.py`, `deps.py`, `app.py`, `serve.py` per the Interfaces block; add the dependencies; run `uv sync --group dev`.

- [ ] **Step 5: Run** the same pytest command, then `uv run ruff check . && (cd services/CalendarSpreadsTrading && uv run mypy src)`. Expected: 3 passed; ruff and mypy clean.

- [ ] **Step 6: Commit** `feat(calscan): API contract, injected dependencies and app skeleton`.

---

### Task 2: Market section — regime, term-structure curves, trading-day slots

**Files:**
- Modify: `services/CalendarSpreadsTrading/src/calscan/store/repo.py` (add one getter)
- Create: `services/CalendarSpreadsTrading/src/calscan/api/today.py`
- Test: `services/CalendarSpreadsTrading/tests/test_api_today.py`

**Interfaces:**
- Consumes: `models.*`, `ApiDeps` (Task 1); `load_market_snapshot(session, cfg, events) -> MarketSnapshot | None` (existing, `calscan.app.data`); `latest_expected_run`, `snapshot_is_stale`, `ET` (existing, `calscan.jobs.snapshot`); `is_trading_day(day, events)` (existing).
- Produces, in `repo`: `get_snapshot_runs_since(session: Session, since: datetime) -> list[dict[str, Any]]` — runs with `ts >= since` (naive UTC), ascending.
- Produces, in `calscan.api.today`:
  - `finite(x: float | None) -> float | None` — `None` for `None`, NaN, ±inf.
  - `regime_section(snap: MarketSnapshot | None, cfg: AppConfig) -> Regime | None`
  - `curves_section(snap: MarketSnapshot | None) -> list[TermCurve]` — rows at offsets 0, 5, 20 from the end of `snap.vix_family_df` (same offsets as `pages/1_Regime.py`), labels `"today"`, `"5d ago"`, `"20d ago"`, tenors/days `("9d", 9), ("30d", 30), ("3m", 91), ("6m", 182)`; an offset past the start is skipped.
  - `trading_day_section(session: Session, cfg: AppConfig, events: EventsCalendar, now: datetime) -> TradingDay` — for each `cfg.schedule.run_times_et` slot on today's ET date: `"due"` if the slot is after `now`; otherwise the first run with `slot <= ts < next slot` decides `"ran"` (ok) or `"failed"` (not ok); with no such run, `"missed"` once `now >= slot + stale_after_minutes`, else `"due"`. Non-trading day → `is_trading_day=False`, `slots=[]`.

- [ ] **Step 1: Write the failing tests** (fixtures from Task 1; `seeded` = `seeded_session_factory(tmp_path)()`):

```python
def test_regime_matches_market_snapshot(tmp_path): 
    with seeded_session_factory(tmp_path)() as s:
        snap = load_market_snapshot(s, CFG, NO_EVENTS)
    r = regime_section(snap, CFG)
    assert r is not None and r.ivts == pytest.approx(snap.ivts)
    assert r.regime == snap.regime.regime and r.playbook == snap.regime.playbook
    assert r.thresholds == IvtsThresholds(carry_max=0.92, backwardation=1.00,
                                          backwardation_strong=1.05)

def test_regime_nan_becomes_null(tmp_path):
    with seeded_session_factory(tmp_path)() as s:
        snap = load_market_snapshot(s, CFG, NO_EVENTS)
    r = regime_section(dataclasses.replace(snap, rv10=float("nan"), slope_z=float("nan")), CFG)
    assert r is not None and r.rv10 is None and r.slope_z is None

def test_regime_and_curves_empty_without_history():
    assert regime_section(None, CFG) is None and curves_section(None) == []

def test_curves_today_5d_20d(tmp_path):
    with seeded_session_factory(tmp_path)() as s:
        snap = load_market_snapshot(s, CFG, NO_EVENTS)
    curves = curves_section(snap)
    assert [c.label for c in curves] == ["today", "5d ago", "20d ago"]
    assert curves[0].date == snap.as_of
    assert [(p.tenor, p.days) for p in curves[0].points] == [("9d", 9), ("30d", 30), ("3m", 91), ("6m", 182)]
    assert curves[0].points[1].level == pytest.approx(snap.vix)

def test_slots_after_one_morning_run(tmp_path):  # seeded run at 10:00 ET
    with seeded_session_factory(tmp_path)() as s:
        day = trading_day_section(s, CFG, NO_EVENTS, NOW)
    assert day.is_trading_day
    assert [(x.time_et, x.state) for x in day.slots] == [("09:45", "ran"), ("12:30", "due"), ("15:30", "due")]

def test_slot_missed_after_grace(tmp_path):  # 13:00 ET: 12:30 + 20 min passed, no run
    with seeded_session_factory(tmp_path)() as s:
        day = trading_day_section(s, CFG, NO_EVENTS, NOW + timedelta(hours=3))
    assert day.slots[1].state == "missed"

def test_weekend_has_no_slots(tmp_path):
    with seeded_session_factory(tmp_path)() as s:
        day = trading_day_section(s, CFG, NO_EVENTS, datetime(2026, 9, 12, 15, 0, tzinfo=UTC))
    assert not day.is_trading_day and day.slots == []

def test_finite():
    assert [finite(x) for x in (None, float("nan"), float("inf"), 1.5)] == [None, None, None, 1.5]
```

- [ ] **Step 2: Run** `uv run pytest services/CalendarSpreadsTrading/tests/test_api_today.py -q`. Expected: FAIL on import of `calscan.api.today`.
- [ ] **Step 3: Implement** the four functions and the repo getter per Interfaces. `Regime.as_of` is `snap.as_of`; `playbook` is passed through (`"NONE"` when standing aside).
- [ ] **Step 4: Run** the same command. Expected: 8 passed.
- [ ] **Step 5: Commit** `feat(calscan-api): regime, term-structure curves and schedule slots`.

---

### Task 3: Health section — last run, freshness, credentials

**Files:**
- Modify: `services/CalendarSpreadsTrading/src/calscan/api/today.py`
- Test: `services/CalendarSpreadsTrading/tests/test_api_today.py`

**Interfaces:**
- Consumes: Task 2's `finite`; `repo.get_latest_snapshot_run`, `repo.get_vix_family_daily`, `repo.get_spy_daily`, `repo.get_latest_atm_curves`, `repo.get_latest_marks`, `repo.get_positions` (existing); `previous_trading_day` (existing).
- Produces:
  - `last_run_section(session, cfg, events, now) -> LastRun | None` — `ts` made UTC-aware; `stale` from `snapshot_is_stale`; `expected_run` from `latest_expected_run` (UTC).
  - `freshness_section(session, cfg, events, now) -> list[Freshness]` — same rows, sources and rules as `app/Home.py` lines "Data freshness" (VIX family daily, SPY daily bars, one row per `cfg.products` chain, one "Marks for N open position(s)" row when any are open). `latest` is an ISO date or an ISO UTC datetime string, `None` when absent. This duplicates Home.py until Streamlit is deleted in phase 6; do not refactor Home.py.

- [ ] **Step 1: Write the failing tests:**

```python
def test_last_run_after_seed(tmp_path):
    with seeded_session_factory(tmp_path)() as s:
        run = last_run_section(s, CFG, NO_EVENTS, NOW)
    assert run is not None and run.ok and run.ts.tzinfo is not None
    assert run.stale is False and [st.name for st in run.steps][0] == "vix_history"

def test_last_run_stale_when_slot_missed(tmp_path):
    with seeded_session_factory(tmp_path)() as s:
        run = last_run_section(s, CFG, NO_EVENTS, NOW + timedelta(hours=3))
    assert run is not None and run.stale

def test_empty_db_has_no_last_run_and_unfresh_rows(tmp_path):
    with get_session_factory(get_engine(tmp_path / "empty.db"))() as s:
        assert last_run_section(s, CFG, NO_EVENTS, NOW) is None
        rows = freshness_section(s, CFG, NO_EVENTS, NOW)
    assert rows and all(not r.fresh and r.latest is None for r in rows)

def test_freshness_after_seed(tmp_path):
    with seeded_session_factory(tmp_path)() as s:
        rows = freshness_section(s, CFG, NO_EVENTS, NOW)
    assert [r.source for r in rows][:2] == ["VIX family", "SPY daily bars"]
    assert {r.source for r in rows} >= {f"{p} chain" for p in CFG.products}
    assert all(r.fresh for r in rows)
```

- [ ] **Step 2: Run** `uv run pytest services/CalendarSpreadsTrading/tests/test_api_today.py -q`. Expected: the 4 new tests FAIL (ImportError on the new names).
- [ ] **Step 3: Implement** both functions. Source labels exactly: `"VIX family"`, `"SPY daily bars"`, `"{product} chain"`, `"Marks for {n} open position(s)"`.
- [ ] **Step 4: Run** the same command. Expected: 12 passed.
- [ ] **Step 5: Commit** `feat(calscan-api): last run, freshness and credentials health`.

---

### Task 4: Positions and candidates sections, `build_today`

**Files:**
- Modify: `services/CalendarSpreadsTrading/src/calscan/api/today.py`
- Test: `services/CalendarSpreadsTrading/tests/test_api_today.py`

**Interfaces:**
- Consumes: Tasks 2–3; `repo.get_positions(session, status="open")`, `repo.get_latest_marks(session)`, `repo.get_candidates(session, product)` (existing).
- Produces:
  - `positions_section(session) -> list[PositionRow]` — open positions by id; `mark.action` is the stored `verdict`, `mark.reason` the stored `verdict_reason`.
  - `candidates_section(session, cfg) -> CandidatesSummary` — `tradeable_by_product` has a key for every `cfg.products` product (0 when none); `failed_gates` are the keys of `gates_passed` that are false, in stored order; `top` is at most 4 rows across products, tradeable rows first, then by `soft_score` descending; `snapshot_ts` is the newest candidate snapshot (UTC-aware) or `None`.
  - `build_today(session: Session, deps: ApiDeps, now: datetime) -> TodayResponse` — calls `load_market_snapshot(session, deps.cfg, deps.events)` once and composes every section, with `credentials=deps.credentials()`.

- [ ] **Step 1: Write the failing tests:**

```python
POSITION = dict(opened_ts=datetime(2026, 9, 1, 15), product="SPX", side="put", strike=6400.0,
                front_expiry=date(2026, 10, 9), back_expiry=date(2026, 11, 20), contracts=1,
                debit_paid=48.2, iv1_entry=0.159, iv2_entry=0.168, sigma_entry_pts=110.0,
                playbook="A", thesis=None, status="open")

def test_positions_carry_latest_mark(tmp_path):
    with seeded_session_factory(tmp_path)() as s:
        pid = repo.insert_position(s, POSITION)
        repo.insert_position_mark(s, dict(ts=datetime(2026, 9, 9, 14), position_id=pid,
            spot=6450.0, mark_mid=61.4, pnl_pct=0.274, dist_sigma=0.41, dte1=30,
            ivts_now=0.88, verdict="CLOSE_OR_SCALE", verdict_reason="target hit"))
        rows = positions_section(s)
    assert [(r.id, r.mark.action, r.mark.reason) for r in rows] == [(pid, "CLOSE_OR_SCALE", "target hit")]

def test_unmarked_position_has_null_mark(tmp_path):
    with seeded_session_factory(tmp_path)() as s:
        repo.insert_position(s, POSITION)
        assert positions_section(s)[0].mark is None

def test_candidates_summary(tmp_path):
    with seeded_session_factory(tmp_path)() as s:
        summary = candidates_section(s, CFG)
        stored = {p: repo.get_candidates(s, p)[1] for p in CFG.products}
    assert summary.tradeable_by_product == {
        p: sum(all(c["gates_passed"].values()) for c in rows) for p, rows in stored.items()}
    assert len(summary.top) == min(4, sum(len(rows) for rows in stored.values()))
    tradeable = [not r.failed_gates for r in summary.top]
    assert tradeable == sorted(tradeable, reverse=True)  # tradeable rows first

def test_build_today_on_empty_db(tmp_path):
    deps = make_deps(tmp_path, session_factory=get_session_factory(get_engine(tmp_path / "e.db")))
    with deps.session_factory() as s:
        today = build_today(s, deps, NOW)
    assert today.regime is None and today.curves == [] and today.last_run is None
    assert today.positions == [] and today.candidates.top == []
```

(`make_deps` moves from `test_api_app.py` into `snapshot_fakes.py` in this step so both test files share it.)

- [ ] **Step 2: Run** `uv run pytest services/CalendarSpreadsTrading/tests/test_api_today.py -q`. Expected: the 4 new tests FAIL.
- [ ] **Step 3: Implement** the three functions. If `repo.insert_position` / `insert_position_mark` need fields the dicts above lack, add them to the test dicts rather than changing the repo.
- [ ] **Step 4: Run** the same command. Expected: 16 passed.
- [ ] **Step 5: Commit** `feat(calscan-api): positions, candidates and the Today read model`.

---

### Task 5: Endpoints, single-flight snapshot run, cross-site guards, OpenAPI export

**Files:**
- Modify: `services/CalendarSpreadsTrading/src/calscan/api/app.py`
- Create: `services/CalendarSpreadsTrading/src/calscan/api/openapi_export.py`
- Test: `services/CalendarSpreadsTrading/tests/test_api_app.py`

**Interfaces:**
- Consumes: `build_today`, `last_run_section` (Tasks 3–4); `run_snapshot(session, cfg, sources, events, notify, now=None)` (existing).
- Produces:
  - `GET {PREFIX}/today -> TodayResponse` (uses `deps.clock()`).
  - `POST {PREFIX}/snapshot-runs -> LastRun` — runs `run_snapshot(session, deps.cfg, deps.sources(), deps.events, deps.notify, now=deps.clock())` while holding `RUN_LOCK` (module-level `threading.Lock`, acquired non-blocking); when it is held, `409 {"detail": "A snapshot is already running."}`. This single-flight lock is phase 1's answer to the spec's "write endpoints are idempotency-keyed"; idempotency keys arrive with "Record as opened" in phase 2, where a duplicate would create a second position.
  - Every non-GET request must carry header `X-Calscan-Client: web`, else `403 {"detail": "Missing X-Calscan-Client header."}` (a custom header forces a CORS preflight, which this API never grants, so another site cannot POST from the user's browser).
  - `TrustedHostMiddleware(allowed_hosts=["127.0.0.1", "localhost", "testserver"])`.
  - `calscan.api.openapi_export.main(argv: list[str] | None = None) -> None` — writes `create_app(...).openapi()` as sorted, 2-space-indented JSON plus a trailing newline to the path in `argv[0]` (defaulting to `sys.argv[1:]`; the module ends with `if __name__ == "__main__": main()`). Build the app with a stub `ApiDeps` whose callables raise if called; the schema doesn't depend on them.

- [ ] **Step 1: Write the failing tests:**

```python
H = {"X-Calscan-Client": "web"}

def test_today_endpoint_shape(tmp_path):
    body = TestClient(create_app(make_deps(tmp_path))).get(f"{PREFIX}/today").json()
    assert set(body) == {"regime", "curves", "trading_day", "last_run", "freshness",
                         "credentials", "positions", "candidates"}
    assert body["last_run"]["ts"].endswith("+00:00") or body["last_run"]["ts"].endswith("Z")

def test_run_snapshot(tmp_path):
    client = TestClient(create_app(make_deps(tmp_path, clock=lambda: NOW + timedelta(hours=3))))
    r = client.post(f"{PREFIX}/snapshot-runs", headers=H)
    assert r.status_code == 200 and r.json()["ok"] is True

def test_second_run_while_one_is_running_gets_409(tmp_path):
    client = TestClient(create_app(make_deps(tmp_path)))
    assert app_module.RUN_LOCK.acquire(blocking=False)   # stands in for a run in flight
    try:
        r = client.post(f"{PREFIX}/snapshot-runs", headers=H)
    finally:
        app_module.RUN_LOCK.release()
    assert r.status_code == 409 and r.json() == {"detail": "A snapshot is already running."}

def test_post_without_client_header_is_refused(tmp_path):
    r = TestClient(create_app(make_deps(tmp_path))).post(f"{PREFIX}/snapshot-runs")
    assert r.status_code == 403

def test_unknown_host_is_refused(tmp_path):
    r = TestClient(create_app(make_deps(tmp_path))).get(f"{PREFIX}/health", headers={"Host": "evil.example"})
    assert r.status_code == 400

def test_committed_openapi_is_current(tmp_path):
    committed = Path(__file__).resolve().parents[3] / "web/src/services/CalendarSpreadsTrading/api/openapi.json"
    out = tmp_path / "openapi.json"
    openapi_export.main([str(out)])
    assert out.read_text() == committed.read_text(), "run `npm run gen:api` in web/"
```

- [ ] **Step 2: Run** `uv run pytest services/CalendarSpreadsTrading/tests/test_api_app.py -q`. Expected: the new tests FAIL (404s, and the openapi test on the missing module).
- [ ] **Step 3: Implement** the endpoints, lock, header guard (a small middleware), trusted hosts and the exporter. Endpoint functions are plain `def` so FastAPI runs them in its threadpool.
- [ ] **Step 4: Generate** the committed schema once: `mkdir -p web/src/services/CalendarSpreadsTrading/api && uv run python -m calscan.api.openapi_export web/src/services/CalendarSpreadsTrading/api/openapi.json`.
- [ ] **Step 5: Run** the same pytest command, plus ruff and mypy as in Task 1. Expected: all pass, clean.
- [ ] **Step 6: Commit** `feat(calscan-api): today and snapshot-run endpoints with cross-site guards`.

---

### Task 6: Web scaffold, tooling and the display-name rule

**Files:**
- Create: `web/package.json`, `web/package-lock.json`, `web/index.html`, `web/vite.config.ts`, `web/tsconfig.json`, `web/eslint.config.js`, `web/src/main.tsx`, `web/src/test-setup.ts`
- Create: `web/src/platform/displayName.ts`, `web/src/platform/displayName.test.ts`
- Create: `web/src/platform/theme.css`
- Create: `web/src/services/CalendarSpreadsTrading/api/schema.d.ts` (generated)

**Interfaces:**
- Produces: `displayName(serviceId: string): string`; npm scripts `dev`, `build`, `test` (`vitest run`), `lint` (`eslint . && tsc --noEmit`), `gen:api`, `e2e`; CSS custom properties named exactly as the spec's colour table (`--paper`, `--surface`, `--ink`, `--ink-2`, `--rule`, `--focus`) plus `--carry`, `--mid`, `--backw`, `--curve-0`, `--curve-5`, `--curve-20`, `--good`, `--good-text`, `--warning`, `--serious`, `--critical`, with light values on `:root`, dark values under both `@media (prefers-color-scheme: dark) :root:not([data-theme="light"])` and `:root[data-theme="dark"]` (copy the blocks from the mockup).

- [ ] **Step 1: Scaffold** with `npm create vite@6 web -- --template react-ts`, then install: runtime `react@19 react-dom@19 react-router@7 @tanstack/react-query@5 d3-scale@4 d3-shape@3 @fontsource-variable/archivo`; dev `vitest@3 jsdom @testing-library/react @testing-library/jest-dom @testing-library/user-event openapi-typescript@7 @playwright/test @types/d3-scale @types/d3-shape eslint@9 typescript-eslint eslint-plugin-react-hooks`. Commit `package-lock.json`.
- [ ] **Step 2: Configure:**
  - `vite.config.ts`: dev proxy `"/api/CalendarSpreadsTrading" → "http://127.0.0.1:8601"`; Vitest `environment: "jsdom"`, `setupFiles: ["src/test-setup.ts"]`.
  - `eslint.config.js`: `no-restricted-imports` so files under `src/services/CalendarSpreadsTrading/**` cannot import `**/services/VolatilityArbitrage/**` and vice versa, and `src/platform/**` cannot import `**/services/**`.
  - `gen:api`: `cd .. && uv run python -m calscan.api.openapi_export web/src/services/CalendarSpreadsTrading/api/openapi.json && cd web && openapi-typescript src/services/CalendarSpreadsTrading/api/openapi.json -o src/services/CalendarSpreadsTrading/api/schema.d.ts`.
  - `main.tsx` imports `@fontsource-variable/archivo/wdth.css` and `platform/theme.css`.
- [ ] **Step 3: Write the failing test** `displayName.test.ts`:

```ts
it.each([
  ["CalendarSpreadsTrading", "Calendar Spreads Trading"],
  ["VolatilityArbitrage", "Volatility Arbitrage"],
  ["SPXTermStructure", "SPX Term Structure"],
  ["HARForecaster", "HAR Forecaster"],
  ["SPYDeltaHedge", "SPY Delta Hedge"],
])("%s -> %s", (id, name) => expect(displayName(id)).toBe(name));
```

- [ ] **Step 4: Run** `cd web && npx vitest run src/platform`. Expected: FAIL (module not found).
- [ ] **Step 5: Implement** `displayName` with the CLAUDE.md regex `/(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])/g` replaced by `" "`.
- [ ] **Step 6: Add launch configs** to `.claude/launch.json` so the UI can be opened from here on: `calscan-api` → `uv run python -m calscan.api.serve` (port 8601); `web` → `npm --prefix web run dev` (port 5173).
- [ ] **Step 7: Run** `npm run gen:api && npm test && npm run lint && npm run build`. Expected: 5 passed; lint and build clean; `schema.d.ts` generated.
- [ ] **Step 8: Commit** `feat(web): Vite React scaffold, theme tokens, display-name rule`.

---

### Task 7: API client and formatting helpers

**Files:**
- Create: `web/src/platform/http.ts`, `web/src/platform/http.test.ts`
- Create: `web/src/services/CalendarSpreadsTrading/api/client.ts`
- Create: `web/src/services/CalendarSpreadsTrading/format.ts`, `format.test.ts`
- Create: `web/src/services/CalendarSpreadsTrading/fixtures.ts`

**Interfaces:**
- Consumes: `schema.d.ts` (Task 6): `type Today = components["schemas"]["TodayResponse"]` etc.
- Produces:
  - `platform/http.ts`: `class ApiError extends Error { status: number; detail: string }`; `getJson<T>(url: string): Promise<T>`; `postJson<T>(url: string): Promise<T>` (sends `X-Calscan-Client: web`); a network failure throws `ApiError` with `status: 0`.
  - `api/client.ts`: `useToday(): UseQueryResult<Today, ApiError>` (key `["calscan", "today"]`, refetch every 60 s); `useRunSnapshot(): UseMutationResult<LastRun, ApiError, void>` (invalidates `["calscan", "today"]` on settle).
  - `format.ts`: `regimeLabel(code: string): string`; `playbookLine(playbook: "A" | "B" | "NONE"): string`; `actionLabel(a: Action): string`; `actionStatus(a: Action): "good" | "warning" | "serious" | "critical"`; `pct(x: number | null, digits = 1, opts?: { signed?: boolean }): string` (`"unknown"` for null); `et(isoUtc: string): string`; `gateLabel(key: string): string`.
  - `fixtures.ts`: `todayFixture: Today` (typed with `satisfies Today`, values from the mockup: regime `CONTANGO_CARRY`, IVTS 0.882, the two positions, four candidates) and `emptyTodayFixture: Today`.
  - **Fixture mode:** npm script `dev:fixtures` = `VITE_FIXTURES=1 vite`. When `import.meta.env.VITE_FIXTURES === "1"`, `useToday` resolves `todayFixture` (or `emptyTodayFixture` when the URL has `?empty`) without a request, and `useRunSnapshot` resolves `todayFixture.last_run` after 1.5 s, so the UI can be tried with no Python process and no broker credentials. Add a `web-fixtures` entry to `.claude/launch.json`.

- [ ] **Step 1: Write the failing tests:**

```ts
// format.test.ts
expect(regimeLabel("CONTANGO_CARRY")).toBe("Contango carry");
expect(regimeLabel("BACKWARDATION_STRONG")).toBe("Backwardation strong");
expect(playbookLine("A")).toBe("Playbook A");
expect(playbookLine("NONE")).toBe("No playbook: stand aside");
expect(actionLabel("CLOSE_OR_SCALE")).toBe("Close or scale");
expect(actionLabel("WING_OR_REDUCE")).toBe("Wing or reduce");
expect(["HOLD", "HEDGE", "WING_OR_REDUCE", "CLOSE_OR_SCALE", "CLOSE"].map(actionStatus))
  .toEqual(["good", "warning", "warning", "serious", "critical"]);
expect(pct(0.274, 1, { signed: true })).toBe("+27.4%");
expect(pct(null)).toBe("unknown");
expect(et("2026-10-28T16:30:00+00:00")).toBe("12:30 ET");
expect(gateLabel("rv10_below_front_iv")).toBe("RV10 below front IV");
expect(gateLabel("open_interest")).toBe("open interest");

// http.test.ts (stub global fetch)
await expect(postJson("/x")).rejects.toMatchObject({ status: 409, detail: "A snapshot is already running." });
expect(fetchMock).toHaveBeenCalledWith("/x", expect.objectContaining({
  method: "POST", headers: expect.objectContaining({ "X-Calscan-Client": "web" }) }));
await expect(getJson("/down")).rejects.toMatchObject({ status: 0 });  // fetch rejects
```

- [ ] **Step 2: Run** `npx vitest run src/platform src/services`. Expected: FAIL (modules missing).
- [ ] **Step 3: Implement.** `gateLabel` has an explicit map for the six gate keys (`spread`, `open_interest`, `forward_var` → "forward var", `rv10_below_front_iv`, `debit_within_nav` → "debit within NAV", `ex_dividend` → "ex-dividend"), falling back to underscores → spaces. `et()` uses `Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })`.
- [ ] **Step 4: Run** the same command and `npm run lint`. Expected: pass, clean (the fixtures type-check against the generated schema).
- [ ] **Step 5: Commit** `feat(web): API client, formatting and Today fixtures`.

---

### Task 8: Hub shell, landing page and routes

**Files:**
- Create: `web/src/platform/services.ts`, `web/src/platform/Shell.tsx`, `web/src/platform/Landing.tsx`, `web/src/platform/Landing.test.tsx`, `web/src/platform/shell.css`
- Create: `web/src/App.tsx` (routes; the one file allowed to import both platform and services)
- Create: `web/src/services/CalendarSpreadsTrading/ServiceLayout.tsx`, `ServiceLayout.test.tsx`

**Interfaces:**
- Produces:
  - `platform/services.ts`: `type ServiceEntry = { id: string; mandate: string; path: string | null }` and `SERVICES: ServiceEntry[]` = CalendarSpreadsTrading (`"Decision support. Never places orders."`, `/CalendarSpreadsTrading/today`), VolatilityArbitrage (`"Harvests the variance risk premium on SPX/SPY."`, `null`).
  - `Shell({ serviceId, headerExtra, children })` — hub bar with "Options Trading Hub" linking to `/`, the service's `displayName`, and `headerExtra` on the right.
  - `Landing({ statusFor })` where `statusFor: Record<string, React.ReactNode>` — one row per `SERVICES` entry: display name (a link when `path` is set), mandate, status node or "Foundations only — no live data yet" for entries with `path: null`.
  - `ServiceLayout` (CalendarSpreadsTrading): `Shell` + tab row `Today · Regime · Scanner · Positions · Journal · Sigma`; Today is a router link, the other five are plain links to `http://127.0.0.1:8501/{Regime,Scanner,Positions,Journal,Sigma_Calculator}` with an "opens Streamlit" `title`; `headerExtra` is `<SessionStrip/>` (Task 9).
  - Routes: `/` → `Landing`, `/CalendarSpreadsTrading/today` → `Today`, `/CalendarSpreadsTrading` → redirect to `today`.

- [ ] **Step 1: Write the failing tests:**

```tsx
// Landing.test.tsx
render(<MemoryRouter><Landing statusFor={{ CalendarSpreadsTrading: "Contango carry" }} /></MemoryRouter>);
expect(screen.getByRole("link", { name: "Calendar Spreads Trading" })).toHaveAttribute("href", "/CalendarSpreadsTrading/today");
expect(screen.getByText("Volatility Arbitrage")).not.toHaveAttribute("href");
expect(screen.getByText("Foundations only — no live data yet")).toBeInTheDocument();
expect(screen.queryByText("CalendarSpreadsTrading")).toBeNull();   // never a raw id

// ServiceLayout.test.tsx
expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
expect(screen.getByRole("link", { name: "Regime" })).toHaveAttribute("href", "http://127.0.0.1:8501/Regime");
```

- [ ] **Step 2: Run** `npx vitest run src/platform src/services`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** Layout and styles follow the mockup's `.hub` and `.tabs` rules. The landing page's CalendarSpreadsTrading status is `regimeLabel(today.regime.regime)` plus open-position and tradeable counts from `useToday()`, wired in `App.tsx`.
- [ ] **Step 4: Run** the same command and `npm run lint`. Expected: pass, clean.
- [ ] **Step 5: Commit** `feat(web): hub shell, landing page and routes`.

---

### Task 9: Regime hero — IVTS gauge, term-structure chart, session strip

**Files:**
- Create in `web/src/services/CalendarSpreadsTrading/`: `RegimeHero.tsx`, `IvtsGauge.tsx`, `TermStructureChart.tsx`, `SessionStrip.tsx`, `useMeasure.ts`, `today.css`, and tests `RegimeHero.test.tsx`, `TermStructureChart.test.tsx`, `SessionStrip.test.tsx`

**Interfaces:**
- Consumes: `Today["regime"]`, `Today["curves"]`, `Today["trading_day"]`; `format.ts` (Task 7).
- Produces: `RegimeHero({ regime, curves, asOf })`, `IvtsGauge({ ivts, thresholds })`, `TermStructureChart({ curves })`, `SessionStrip({ day })`, `useMeasure<T extends Element>(): [RefObject<T>, { width: number }]` (ResizeObserver).
- Chart rules (spec, Visual design and Architecture): x positions by `log(days)`; y domain padded 1 point around min/max; gridlines at even integers; one y-axis; series colours `--curve-0/5/20` with `today` at 2.5px stroke and dots; direct labels at the right end separated by ≥ 14px; a hover/focus crosshair with a tooltip listing all three values for the nearest tenor; a visually hidden `<table>` with the same data; axis text stays 12px at every width (re-layout from `useMeasure`, never a scaled viewBox); the `today` line draws in over 400ms unless `prefers-reduced-motion`.
- Gauge rules: IVTS domain 0.80–1.10 (clamped marker), carry band ≤ `carry_max`, grey band to `backwardation`, red band above; zone names above the bar, threshold numbers below (the mockup's fixed version).

- [ ] **Step 1: Write the failing tests:**

```tsx
// RegimeHero.test.tsx
render(<RegimeHero regime={todayFixture.regime} curves={todayFixture.curves} asOf="12:30 ET" />);
expect(screen.getByRole("heading", { level: 1, name: "Contango carry" })).toBeInTheDocument();
expect(screen.getByText("Playbook A")).toBeInTheDocument();
expect(screen.getByRole("img", { name: /IVTS 0\.882, inside the carry zone/ })).toBeInTheDocument();
render(<RegimeHero regime={{ ...todayFixture.regime!, rv10: null, slope_z: null }} curves={[]} asOf="" />);
expect(screen.getAllByText("unknown")).toHaveLength(2);

// TermStructureChart.test.tsx
const { container } = render(<TermStructureChart curves={todayFixture.curves} />);
expect(container.querySelectorAll("path.series")).toHaveLength(3);
expect(screen.getByText("today")).toBeInTheDocument();
expect(screen.getByRole("table", { name: "VIX term structure" })).toBeInTheDocument(); // hidden table view

// SessionStrip.test.tsx
render(<SessionStrip day={todayFixture.trading_day} />);
expect(screen.getByLabelText(/09:45 ran, 12:30 ran, 15:30 due/)).toBeInTheDocument();
render(<SessionStrip day={{ ...todayFixture.trading_day, is_trading_day: false, slots: [] }} />);
expect(screen.getByText("Market closed today")).toBeInTheDocument();
```

- [ ] **Step 2: Run** `npx vitest run src/services`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** per the rules above, using `d3-scale` (`scaleLog`, `scaleLinear`) and `d3-shape` (`line`). Missed slots render as red open dots and are included in the strip's `aria-label` as "missed".
- [ ] **Step 4: Run** the same command and `npm run lint`. Expected: pass, clean.
- [ ] **Step 5: Commit** `feat(web): regime hero with term-structure chart and session strip`.

---

### Task 10: Today page — last run, positions, candidates, run snapshot

**Files:**
- Create in `web/src/services/CalendarSpreadsTrading/`: `Today.tsx`, `LastRunPanel.tsx`, `PositionsTable.tsx`, `CandidatesSummary.tsx`, `StatusMark.tsx`, and tests `Today.test.tsx`, `LastRunPanel.test.tsx`

**Interfaces:**
- Consumes: `useToday`, `useRunSnapshot` (Task 7); `RegimeHero`, `SessionStrip` (Task 9); `ServiceLayout` (Task 8).
- Produces: `Today()` (route component); `LastRunPanel({ run, freshness, credentials, mutation })`; `PositionsTable({ rows })`; `CandidatesSummary({ summary })`; `StatusMark({ level, children })` (icon + word, status colour).
- Copy, exactly:
  - no run: "No snapshot has run yet." + the run button
  - ok run: "{et(ts)}, all {n} steps ok"; failed: "{et(ts)}, {k} of {n} steps failed" with the failed steps' names and details listed
  - stale: "The {et(expected_run)} run hasn't happened. Is the schedule installed and the Mac awake?"
  - 409: "A snapshot is already running."; API unreachable (`status 0`): "Can't reach the Calendar Spreads Trading API. Start it with `uv run python -m calscan.api.serve`."
  - Schwab token: "Schwab token {age} days old"; ≥ lifetime − 1: warning "Schwab token expires in about {n} day(s). Run `scripts/schwab_login.py`."; ≥ lifetime or null: critical "Schwab isn't signed in. Run `uv run python scripts/schwab_login.py`, then refresh."; no Alpaca keys: critical "Alpaca keys aren't set, so there's no SPY history or SPY chain."
  - no positions: "No open positions. Record one from the Scanner."; unmarked: "Not marked yet: it will be on the next snapshot."
  - candidates header: "{n} tradeable in SPX, {n} in XSP, {n} in SPY"; footer: "Decision support only. Nothing on this page sends an order."
- Below 600px, positions and candidates render one stacked block per row (CSS grid on `tr`), not a sideways-scrolling table.

- [ ] **Step 1: Write the failing tests** (wrap in `QueryClientProvider` + `MemoryRouter`; stub `fetch` to return the fixtures):

```tsx
// Today.test.tsx
it("renders the four questions in order", async () => {
  stubFetch({ "/api/CalendarSpreadsTrading/today": todayFixture });
  renderToday();
  const headings = await screen.findAllByRole("heading");
  expect(headings.map(h => h.textContent)).toEqual(
    ["Contango carry", "Last run", "Open positions", "Candidates"]);
  expect(screen.getByText("Close or scale")).toBeInTheDocument();
  expect(screen.getByText("Decision support only. Nothing on this page sends an order.")).toBeInTheDocument();
});
it("guides the first run on an empty database", async () => {
  stubFetch({ "/api/CalendarSpreadsTrading/today": emptyTodayFixture });
  renderToday();
  expect(await screen.findByText("No snapshot has run yet.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Run snapshot now" })).toBeEnabled();
});
it("explains an unreachable API", async () => {
  stubFetchReject();
  renderToday();
  expect(await screen.findByText(/Can't reach the Calendar Spreads Trading API/)).toBeInTheDocument();
});

// LastRunPanel.test.tsx
it("disables the button while running and reports 409", async () => {
  stubFetch({ "/api/CalendarSpreadsTrading/snapshot-runs": [409, { detail: "A snapshot is already running." }] });
  renderPanel();
  await userEvent.click(screen.getByRole("button", { name: "Run snapshot now" }));
  expect(await screen.findByText("A snapshot is already running.")).toBeInTheDocument();
});
it("button is disabled while the mutation is pending", async () => {
  stubFetchPending("/api/CalendarSpreadsTrading/snapshot-runs");
  renderPanel();
  await userEvent.click(screen.getByRole("button", { name: "Run snapshot now" }));
  expect(screen.getByRole("button", { name: /Running snapshot/ })).toBeDisabled();
});
```

- [ ] **Step 2: Run** `npx vitest run src/services`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** per Interfaces; the run button reads "Running snapshot…" while pending. The test helpers `stubFetch`, `stubFetchReject`, `stubFetchPending`, `renderToday`, `renderPanel` live in `web/src/services/CalendarSpreadsTrading/testing.tsx`.
- [ ] **Step 4: Run** `npm test && npm run lint && npm run build`. Expected: all pass, clean.
- [ ] **Step 5: Commit** `feat(web): Today page with run snapshot, positions and candidates`.

---

### Task 11: Browser smoke test, launch configs, docs

**Files:**
- Create: `web/playwright.config.ts`, `web/e2e/today.spec.ts`
- Modify: `.claude/launch.json` (add `calscan-api` and `web`)
- Modify: `README.md` (Development section, layout tree), `CLAUDE.md` (Modularity paragraph about Streamlit)

**Interfaces:**
- Consumes: everything above; `todayFixture` for route interception.
- Produces: `npm run e2e` (Playwright, `channel: "chrome"`, `webServer: npm run dev`, all `/api/CalendarSpreadsTrading/**` requests fulfilled from fixtures via `page.route` — no Python backend needed).

- [ ] **Step 1: Write the smoke tests** `e2e/today.spec.ts`:

```ts
for (const [name, viewport] of [["desktop", { width: 1280, height: 900 }], ["phone", { width: 390, height: 844 }]] as const) {
  test(`today renders without horizontal overflow on ${name}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.route("**/api/CalendarSpreadsTrading/today", r => r.fulfill({ json: todayFixture }));
    await page.goto("/CalendarSpreadsTrading/today");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Contango carry");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(0);
    const tick = page.locator("svg text").first();
    expect(await tick.evaluate(el => parseFloat(getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(12);
  });
}
test("landing links to the service by display name", async ({ page }) => {
  await page.route("**/api/CalendarSpreadsTrading/today", r => r.fulfill({ json: todayFixture }));
  await page.goto("/");
  await page.getByRole("link", { name: "Calendar Spreads Trading" }).click();
  await expect(page).toHaveURL(/\/CalendarSpreadsTrading\/today$/);
});
```

- [ ] **Step 2: Run** `cd web && npm run e2e`. Expected: 3 passed. Fix any overflow or font-size failure in the components, not in the test.
- [ ] **Step 3: Update docs:**
  - `README.md` Development block: add `uv run python -m calscan.api.serve`, `npm --prefix web run dev`, `npm --prefix web run dev:fixtures` and `npm --prefix web test`; add `web/` and `docs/` to the layout tree.
  - `CLAUDE.md` Modularity: replace the paragraph beginning "This is why `CalendarSpreadsTrading` keeps its own Streamlit app" with: each service owns its UI as a folder under `web/src/services/<Id>/` and its own API module; the hub shell (`web/src/platform/`) provides login, landing page and display names; cross-service imports are blocked by ESLint. Streamlit remains until each page reaches parity.
- [ ] **Step 4: Run the whole workspace check:** `uv run pytest -q && uv run ruff check . && (cd services/CalendarSpreadsTrading && uv run mypy src) && cd web && npm test && npm run lint && npm run build && npm run e2e`. Expected: everything passes.
- [ ] **Step 5: Commit** `feat(web): browser smoke tests, launch configs and docs`.
