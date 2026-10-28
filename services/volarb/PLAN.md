# Volatility Arbitrage on SPX/SPY — Production Plan

## 0. Strategy thesis (read this first)

**Definition.** Volatility arbitrage = trading implied vol against realized vol
on the *same underlying*: take an option position at some implied vol, hedge
away the delta, and the remaining P&L is approximately

```
P&L ≈ ∫ ½ · Γ · S² · (σ²_realized − σ²_implied) dt
```

Sell options when implied > your realized-vol forecast (collect the gap via
theta exceeding gamma losses); buy when implied < forecast. That IV-vs-RV
engine is the core of this system. SPX and SPY are two listings of the same
underlying vol — the cross-listing spread is a minor overlay, not the strategy.

1. **Core engine — implied vs realized (VRP harvest).**
   Implied vol persistently exceeds subsequently-realized vol on SP500 (~2-4 vol
   pts long-run). Sell delta-hedged SPX premium when `IV − forecast RV` z-score
   is high; stand down (or buy vol) when it's low/negative.
   *Structure choice:* the purest expression is a delta-hedged short
   straddle/strangle, but that's naked-short (unbounded tail, portfolio margin
   required). We start with **iron condors** — the same short-gamma/long-theta
   trade with wings capping the tail — at Level 3 approval, and graduate to
   delta-hedged strangles only if/when portfolio margin is in place and live
   results justify it.
2. **Overlay — SPX vs SPY relative value.**
   Compute dividend/exercise-adjusted IV spread between SPX and SPY at matched
   moneyness/tenor. When z-score of the residual spread is extreme (>2σ), tilt:
   sell the rich listing, buy the cheap one, vega-matched (1 SPX ≈ 10 SPY).
   This is a *tilt on which instrument carries the short leg*, not standalone P&L.
3. **Overlay — term structure.**
   Front/back IV ratio filter: only sell front-month premium in contango regimes;
   in backwardation (stress), flatten or go long vol via cheap wings.

**Why SPX for the short leg:** European exercise (no early assignment), cash
settlement (no pin/delivery risk), 60/40 tax treatment, 10x notional = fewer
contracts/fees. **Why SPY for hedging/long legs:** penny-wide markets, shares
available for delta hedging on Alpaca.

**Broker split:**
- **Schwab** (Trader API): SPX options — signals data (chains) + SPX order
  execution. Requires options approval Level 3+ (spreads) and ideally portfolio
  margin.
- **Alpaca** (Trading API): SPY options + SPY shares for delta hedging; also the
  paper-trading environment for the whole pipeline (Alpaca has first-class paper
  accounts; Schwab does not).

Cross-broker legging is a real risk — see §7.

---

## 1. Architecture

Single Python process (asyncio), supervised, one box. No microservices, no
Kafka, no k8s. State in SQLite (WAL mode); flat parquet files for market-data
history. Everything restartable from persisted state.

```
┌─────────────────────────────────────────────────────┐
│                    strategy daemon                   │
│                                                      │
│  data feed ──► vol surface ──► signal ──► portfolio │
│  (Schwab MD)    (SVI fit)      engine     target    │
│                     │                        │       │
│  RV forecaster ─────┘                        ▼       │
│  (HAR-RV on SPY 5-min bars, Alpaca data)  executor  │
│                                          (Schwab +  │
│  risk manager ◄──── positions/greeks ──── Alpaca)   │
│  (limits, kill switch)                               │
└─────────────────────────────────────────────────────┘
         │                          │
      SQLite (orders, fills,     alerts (email/
      positions, signals,        pushover) + EOD
      risk events — journal)     reconciliation
```

Modules (one file each to start):
- `md.py` — Schwab option chains + quotes, Alpaca bars/quotes; normalize to one schema
- `surface.py` — IV computation, SVI fit per expiry, dividend/forward handling
- `rv.py` — realized-vol estimators + HAR-RV forecast
- `signal.py` — VRP z-score, SPX/SPY residual spread, term-structure regime
- `portfolio.py` — target position construction + sizing
- `exec.py` — order state machine, both brokers
- `risk.py` — pre-trade checks, greek limits, kill switch, margin monitor
- `journal.py` — append-only event log (every quote used, signal, order, fill)
- `recon.py` — EOD broker-vs-local position/cash reconciliation
- `main.py` — scheduler + supervision

---

## 2. Phase plan

### Phase 0 — Accounts & access (external, start now; weeks of lead time)
- [ ] Schwab developer account → register app → Trader API keys (individual
      "Trader API" access; OAuth token refresh every 7 days — must be automated).
- [ ] Schwab brokerage: options approval Level 3 (spreads). Apply for portfolio
      margin only if account > $125k and after paper results justify it.
- [ ] Alpaca account: live + paper keys; options approval Level 2+ on Alpaca.
- [ ] Decide risk capital. Strategy needs ≥ $30-50k to trade one defined-risk
      SPX structure with sane buffer; below that, run SPY-only on Alpaca
      (identical pipeline, 1/10 size).

### Phase 1 — Data layer (week 1-2)
- Schwab MD: full SPX + SPY chains every 60s during RTH (front 3 monthlies +
  weeklies out to 45 DTE), NBBO, OI, volume. Store raw snapshots → parquet.
- Alpaca MD: SPY 1-min bars (live + 5 years history), corporate actions/dividends.
- SPX spot, SPY spot, expected dividend stream (from SPY futures-implied or
  scraped estimates), SOFR curve for rates.
- Buy 2-3 years of historical SPX/SPY EOD option chains (CBOE DataShop or
  ORATS, ~$300-1500 one-time). **Non-negotiable — you cannot backtest options
  on bars you don't have.**
- Acceptance: 5 straight trading days of gap-free capture; snapshot lag p99 < 5s.

### Phase 2 — Vol engine (week 2-4)
- IV: Black-76 on forward for SPX (European), binomial/BAW for SPY (American,
  discrete dividends). Solve from mid; reject crossed/stale quotes.
- Surface: fit SVI per expiry, arbitrage checks (butterfly/calendar). Keep it
  simple — we need clean ATM IV and 25Δ wings, not an exotic desk surface.
- RV forecast: Yang-Zhang on daily OHLC + HAR-RV on 5-min SPY returns →
  h-day-ahead forecast matched to option tenor.
- SPX/SPY adjusted spread: `IV_SPY_adj = f(IV_SPY, PV(divs), early-ex premium)`;
  residual = `IV_SPX − IV_SPY_adj` at matched moneyness/tenor; rolling z-score.
- Acceptance: our ATM IV within 0.3 vol pts of broker-reported IV; SVI fit RMSE
  < 0.5 vol pts inside 25Δ wings; RV forecast beats trailing-20d-RV baseline
  (QLIKE) out of sample.

### Phase 3 — Signal & sizing (week 4-5)
- Entry: VRP z-score (IV30 − forecastRV30, normalized over 1y) > threshold AND
  term structure in contango AND no scheduled macro event inside tenor
  (FOMC/CPI/NFP calendar — hardcode the calendar, refresh monthly).
- Structure: SPX iron condor, short strikes ≈ 15-20Δ, wings 25-50 pts, 30-45
  DTE, exit at 50% max profit or 21 DTE or 2x credit stop.
- RV tilt: if SPX rich vs SPY (z > 2), short leg on SPX; if SPY rich, short leg
  as SPY condor on Alpaca instead. Vega-matched sizing.
- Delta hedge: band rebalance — hedge with SPY shares on Alpaca when net
  portfolio delta > ±0.3% of NAV per 1% SPX move.
- Sizing: risk ≤ 1-2% NAV max loss per structure; total short vega ≤ 0.1% NAV
  per vol point; scale by signal z-score, cap at 3 concurrent structures.

### Phase 4 — Backtest (week 5-8) — gate for everything after
- Event-driven backtester over the purchased chain history. Fills at
  mid ± k·half-spread (k=0.4 entry, 0.6 exit — calibrate later vs live),
  fees: SPX $0.66/contract + index fees; SPY per Alpaca schedule.
- Must survive: Feb 2018 (Volmageddon), Mar 2020, 2022 grind, Aug 5 2024.
- Report: Sharpe, max DD, worst month, tail loss vs margin, turnover, fee drag,
  P&L attribution (theta vs gamma vs vega vs hedge slippage).
- **Kill criteria: if net-of-cost Sharpe < 0.8 or max DD > 20% at target
  sizing, the strategy does not go live. Decide this threshold now, in writing,
  so live-money hope doesn't renegotiate it.**

### Phase 5 — Execution engine (week 8-10)
- Order state machine, journaled to SQLite before/after every transition:
  `PENDING → ROUTED → PARTIAL → FILLED / CANCELLED / REJECTED / UNKNOWN`.
  `UNKNOWN` (timeout, API error) → immediate reconcile-by-query, never retry
  blind. Client order IDs = idempotency keys.
- Multi-leg: SPX condors as native 4-leg complex orders on Schwab (single
  fill, no leg risk). Start at mid, walk toward marketable by $0.05 every 15s,
  give up past a max-slippage budget and cancel.
- Cross-broker (RV overlay only): route the *long-vega* leg first, short leg
  second; if leg 2 unfilled in 60s, unwind leg 1 at market and alert.
- Schwab OAuth: refresh-token automation + 7-day expiry alarm 24h ahead.
- Rate limits: token bucket per broker; MD and orders on separate budgets.

### Phase 6 — Risk manager (week 8-10, parallel with 5)
Pre-trade (hard rejects): per-order max notional, resulting greeks within
limits, margin usage < 40% post-trade, instrument whitelist (SPX/SPY only),
market hours, no trading within 10 min of open/close.
Continuous (30s loop): net delta/gamma/vega vs limits, margin vs threshold,
broker-position vs local-position divergence → freeze.
Kill switch (any → cancel all open orders, hedge delta flat, alert, require
human restart):
- daily loss > 3% NAV, or drawdown > 10% NAV
- data staleness > 2 min during RTH
- reconciliation break > 1 contract or > $500 cash
- VIX front future +20% intraday (regime break — flatten, don't "buy the dip
  in vol")
Manual kill: a file `KILL` in the run dir + a phone-reachable endpoint.

### Phase 7 — Ops (week 10-12)
- Deploy: one VPS or always-on Mac mini; `launchd`/`systemd` supervision;
  process must crash-recover to a safe state (reload positions from broker,
  re-derive state from journal, resume or stay frozen if mismatch).
- Alerts (Pushover/email): fills, rejects, kill-switch, OAuth expiry, recon
  breaks, daily P&L summary.
- EOD job: reconcile positions/cash/fills vs both brokers, archive market
  data, compute realized slippage vs model (feeds back into backtest k).
- Runbook in `RUNBOOK.md`: what every alert means, how to flatten everything
  manually in both broker UIs in < 5 minutes. Write it before go-live; test it.

### Phase 8 — Rollout (weeks 12+)
1. **4+ weeks paper** on Alpaca (full pipeline, SPY-only) + Schwab dry-run mode
   (log intended SPX orders, don't send). Gate: paper P&L within noise of
   backtest expectation; zero unexplained recon breaks; kill switch fired in a
   drill and worked.
2. **8+ weeks live at 1 contract / minimum size.** Measure real slippage;
   recalibrate fill model; expect worse than backtest.
3. Scale in thirds toward target size only after a full expiry cycle at each
   step with clean ops. Any kill-switch event resets the clock.

---

## 3. Tech stack (deliberately boring)

| Concern | Choice | Not chosen |
|---|---|---|
| Language | Python 3.12, asyncio | Rust/C++ — latency doesn't matter at 60s cadence |
| Broker APIs | `schwab-py`, `alpaca-py` | hand-rolled REST clients |
| Math | numpy/scipy/pandas; `py_vollib` for BS/greeks | QuantLib (overkill; use only if American-exercise adj proves inadequate) |
| Storage | SQLite (state/journal) + parquet (history) | Postgres, Timescale — add if SQLite measurably hurts |
| Scheduler | APScheduler in-process | Airflow, cron sprawl |
| Backtest | own event loop (~500 lines) | vectorbt/zipline — none handle option chains + complex orders well |
| Monitoring | structured JSON logs + Pushover | Grafana/Prometheus — add at scale-up if wanted |

## 4. Cost & edge budget (sanity check before writing code)

Round trip on one SPX iron condor: ~8 contracts × ($0.66 + ~$0.65 index fee)
+ slippage ~$0.05-0.10/leg ≈ **$50-90 per structure round trip**, on typical
credit $800-1500. Fees+slippage eat ~5-8% of gross credit. VRP edge must clear
that plus tail losses. This is why the strategy is "harvest premium
systematically with strict risk control," not "high-frequency arb."

## 5. Top risks (ranked)

1. **Short-vol tail risk** — the strategy's nature. Mitigation: defined-risk
   structures only, vega cap, regime filter, kill switch. Accept: it will have
   losing months and an ugly worst-week.
2. **Cross-broker leg risk** — mitigated by keeping core strategy single-broker
   native complex orders; RV overlay is optional and small.
3. **Schwab OAuth 7-day expiry** silently killing the feed → staleness kill
   switch covers the failure, automation + alarm covers the cause.
4. **SPY early assignment** on short ITM calls near ex-div — never hold short
   SPY calls < 1 week to ex-div with extrinsic < dividend; automated check.
5. **Backtest overfit** — fixed kill criteria (Phase 4), out-of-sample split,
   parameters chosen on 2016-2021, validated 2022-2025, never re-tuned on
   validation.
6. **Ops rot** — recon + runbook + drills are first-class deliverables, not
   afterthoughts.

## 6. Decision points for you (defaults chosen, override any)

- **Capital tier:** plan assumes ≥ $50k. Under that → SPY-only variant on
  Alpaca, same code, skip Schwab until scaled.
- **Portfolio margin:** deferred until live results justify the application.
- **RV overlay (cross-broker):** built but OFF by default at go-live; enable
  after core engine has a clean expiry cycle.
- **Historical data vendor:** ORATS ($) vs CBOE DataShop ($$) — ORATS default.
