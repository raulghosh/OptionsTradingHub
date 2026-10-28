// Sample Today responses: the mockup's data (docs/superpowers/specs/…-mockup.html). Used by
// tests, by the browser smoke tests, and by `npm run dev:fixtures` so the UI can be tried with
// no Python process and no broker credentials.
import type { Today } from "./api/types";

const curve = (levels: [number, number, number, number]) =>
  (
    [
      ["9d", 9],
      ["30d", 30],
      ["3m", 91],
      ["6m", 182],
    ] as const
  ).map(([tenor, days], i) => ({ tenor, days, level: levels[i] ?? null }));

export const todayFixture = {
  regime: {
    regime: "CONTANGO_CARRY",
    playbook: "A",
    note: null,
    ivts: 0.882,
    slope_z: 0.6,
    rv10: 0.118,
    as_of: "2026-10-28",
    thresholds: { carry_max: 0.92, backwardation: 1.0, backwardation_strong: 1.05 },
  },
  curves: [
    { label: "today", date: "2026-10-28", points: curve([15.2, 16.4, 18.6, 19.9]) },
    { label: "5d ago", date: "2026-10-21", points: curve([14.1, 15.3, 17.9, 19.3]) },
    { label: "20d ago", date: "2026-09-30", points: curve([17.8, 18.2, 19.4, 20.3]) },
  ],
  trading_day: {
    now: "2026-10-28T18:10:00Z",
    is_trading_day: true,
    slots: [
      { time_et: "09:45", state: "ran" },
      { time_et: "12:30", state: "ran" },
      { time_et: "15:30", state: "due" },
    ],
  },
  last_run: {
    ts: "2026-10-28T16:30:00Z",
    ok: true,
    steps: [
      { name: "vix_history", ok: true, detail: "252 daily rows refreshed from CBOE" },
      { name: "vix_live", ok: true, detail: "live VIX family stored" },
      { name: "spy_daily", ok: true, detail: "SPY bars up to date" },
      { name: "chain:SPX", ok: true, detail: "SPX chain stored" },
      { name: "chain:XSP", ok: true, detail: "XSP chain stored" },
      { name: "chain:SPY", ok: true, detail: "SPY chain stored" },
      { name: "regime", ok: true, detail: "CONTANGO_CARRY → playbook A" },
    ],
    alerts: [],
    stale: false,
    expected_run: "2026-10-28T16:30:00Z",
  },
  freshness: [
    { source: "VIX family", latest: "2026-10-28", fresh: true, note: "" },
    { source: "SPY daily bars", latest: "2026-10-27", fresh: true, note: "" },
    { source: "SPX chain", latest: "2026-10-28T16:30:00+00:00", fresh: true, note: "" },
    { source: "XSP chain", latest: "2026-10-28T16:30:00+00:00", fresh: true, note: "" },
    { source: "SPY chain", latest: "2026-10-28T16:30:00+00:00", fresh: true, note: "" },
    {
      source: "Marks for 2 open position(s)",
      latest: "2026-10-28T16:30:00+00:00",
      fresh: true,
      note: "",
    },
  ],
  credentials: {
    schwab_token_age_days: 3.1,
    schwab_token_lifetime_days: 7,
    alpaca_keys_present: true,
  },
  positions: [
    {
      id: 7,
      product: "SPX",
      side: "put",
      strike: 6700,
      front_expiry: "2026-11-27",
      back_expiry: "2026-12-31",
      contracts: 1,
      playbook: "A",
      mark: {
        ts: "2026-10-28T16:30:00Z",
        pnl_pct: 0.061,
        dist_sigma: 0.88,
        dte1: 30,
        ivts_now: 0.882,
        action: "HOLD",
        reason: "no trigger",
      },
    },
    {
      id: 9,
      product: "XSP",
      side: "call",
      strike: 690,
      front_expiry: "2026-11-27",
      back_expiry: "2026-12-31",
      contracts: 2,
      playbook: "A",
      mark: {
        ts: "2026-10-28T16:30:00Z",
        pnl_pct: 0.274,
        dist_sigma: 0.41,
        dte1: 30,
        ivts_now: 0.882,
        action: "CLOSE_OR_SCALE",
        reason: "target hit",
      },
    },
  ],
  candidates: {
    snapshot_ts: "2026-10-28T16:30:00Z",
    tradeable_by_product: { SPX: 3, XSP: 1, SPY: 0 },
    top: [
      {
        product: "SPX", side: "put", strike: 6750, front_expiry: "2026-11-27",
        back_expiry: "2026-12-31", ratio: 2.13, iv1: 0.159, iv2: 0.168, debit_mid: 48.2,
        net_theta: 4.12, soft_score: 0.81, failed_gates: [],
      },
      {
        product: "SPX", side: "call", strike: 6950, front_expiry: "2026-11-27",
        back_expiry: "2026-12-31", ratio: 2.13, iv1: 0.134, iv2: 0.146, debit_mid: 41.65,
        net_theta: 3.7, soft_score: 0.74, failed_gates: [],
      },
      {
        product: "XSP", side: "put", strike: 675, front_expiry: "2026-11-27",
        back_expiry: "2026-12-31", ratio: 2.13, iv1: 0.161, iv2: 0.169, debit_mid: 4.86,
        net_theta: 0.41, soft_score: 0.69, failed_gates: [],
      },
      {
        product: "SPX", side: "put", strike: 6600, front_expiry: "2026-11-27",
        back_expiry: "2026-12-31", ratio: 2.13, iv1: 0.182, iv2: 0.18, debit_mid: 39.1,
        net_theta: 2.95, soft_score: 0.52, failed_gates: ["forward_var", "open_interest"],
      },
    ],
  },
} satisfies Today;

/** A fresh install: nothing has ever run. */
export const emptyTodayFixture = {
  regime: null,
  curves: [],
  trading_day: todayFixture.trading_day,
  last_run: null,
  freshness: [
    { source: "VIX family", latest: null, fresh: false, note: "expected a close from 2026-10-27" },
    { source: "SPY daily bars", latest: null, fresh: false, note: "expected a close from 2026-10-27" },
    { source: "SPX chain", latest: null, fresh: false, note: "missed the latest scheduled run" },
    { source: "XSP chain", latest: null, fresh: false, note: "missed the latest scheduled run" },
    { source: "SPY chain", latest: null, fresh: false, note: "missed the latest scheduled run" },
  ],
  credentials: todayFixture.credentials,
  positions: [],
  candidates: { snapshot_ts: null, tradeable_by_product: { SPX: 0, XSP: 0, SPY: 0 }, top: [] },
} satisfies Today;
