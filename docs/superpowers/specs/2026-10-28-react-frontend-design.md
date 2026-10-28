# React frontend for OptionsTradingHub — design

Status: proposal, 2026-10-28. Mockup of the main screen:
[2026-10-28-react-frontend-mockup.html](2026-10-28-react-frontend-mockup.html).

## Intent

Replace CalendarSpreadsTrading's Streamlit UI, and give the hub its first
shell, with a React frontend that can do what Streamlit can't: a candidate
row that opens its own scenario grid in place, charts drawn for this domain
rather than Plotly defaults, a persistent hub shell around every service, and
interaction that doesn't re-run a whole Python script on every click.

The backend stays Python. All money math (sigma, Greeks, scenario repricing,
exit tree, gates) already lives in `calscan` with tests behind it; the
frontend calls it through a thin API and never re-implements it.

## Who it's for and the job it does

One user, quant-literate, checking in around the three scheduled snapshots
(09:45, 12:30, 15:30 ET). Each visit has to answer four questions in about
ten seconds, in this order:

1. Is my data fresh, and did the last run work?
2. What regime are we in, and which playbook does it point to?
3. Does any open position need action?
4. Is there anything worth entering?

Everything else (regime history, the full scanner table, the sigma
calculator, the journal) is one click deeper.

## Goals, non-goals, anti-goals

Goals
- Hub shell: landing page with one row per service, service header,
  display names derived from ids by the CLAUDE.md rule (one TS function).
- Full parity with the six Streamlit pages, then delete Streamlit.
- Scanner and Scenario Grid merge: picking a candidate opens its grid beside
  the table instead of on another page.
- Light and dark themes, usable at phone width for a glance (the Today page
  at least), keyboard-navigable tables.

Non-goals (for this phase)
- Order placement. CalendarSpreadsTrading never sends an order; nothing in
  the UI may look like it does. "Record as opened" is the verb, never "Buy",
  "Trade" or "Execute".
- A VolatilityArbitrage UI. It has no data to show yet; it gets a landing-page
  row saying so.
- Login and multi-user auth. v1 binds to 127.0.0.1 only (see Security).

Anti-goals (it fails even if it works)
- Any financial number computed in TypeScript. A second implementation of
  sigma or P&L that drifts from the tested Python one is worse than a slow
  page.
- Any secret reaching the browser. The API reports *that* the Schwab token is
  8.2 days old, never the token.
- A generic dark "trading terminal". This is a calm decision-support desk
  checked three times a day, not a tick screen.

## Visual design

### Plan, reviewed against the brief

First draft, and why it was revised:

| First draft | Why it was generic | Revised to |
|---|---|---|
| Near-black background, neon green/red, monospace numbers | The default "finance terminal"; mono-for-data is template chrome; green/red P&L is unreadable for deuteranopes | Light mineral paper, slate ink, colour reserved for data; one sans family with tabular figures |
| Left sidebar listing pages, KPI cards on Today | The SaaS-card kit; identical cards flatten the four questions into one rank | Top hub bar + a service tab row; Today is one column ordered by the four questions |
| Big number + small label hero ("IVTS 0.882") | The default hero treatment | The regime *word* set wide, beside the term-structure curve that produced it: the curve is the subject's most characteristic picture |
| RdYlGn scenario heatmap (current Plotly) | Rainbow diverging scale with a yellow midpoint | Blue↔red diverging with a grey midpoint and the % in every cell |

### Colour

UI chrome is monochrome. Colour appears only where it means something:
data, regime polarity, and status. Buttons are solid ink, not a brand hue.

| Token | Light | Dark | Role |
|---|---|---|---|
| `paper` | `#F3F5F4` | `#0F1719` | page plane — a cool mineral grey, not cream |
| `surface` | `#FBFCFC` | `#162125` | panels, charts, tables |
| `ink` | `#14232B` | `#E6ECEA` | primary text, primary buttons |
| `ink-2` | `#4A5A62` | `#A3B1B0` | secondary text, axis labels |
| `rule` | `#D5DCDA` | `#26343A` | hairlines, gridlines |
| `focus` | `#2A78D6` | `#3987E5` | keyboard focus ring |

Data colours (all validated with the dataviz validator, both modes):
- **Regime polarity** is diverging, because IVTS is: blue = contango/carry
  (`#2A78D6`), grey midpoint = transition band 0.92–1.00, red =
  backwardation (`#D03B3B` family). The same blue↔red scale drives the
  scenario heatmap (P&L % of debit, grey at 0).
- **Term-structure curve, today vs 5d vs 20d ago** is ordinal, one hue:
  `#1C5CAB` / `#5598E7` / `#86B6EF` light, `#86B6EF` / `#3987E5` / `#256ABF`
  dark. Today is darkest.
- **Products** (SPX / XSP / SPY) are categorical slots 1–3: `#2A78D6`,
  `#EB6834`, `#1BAF7A` (dark `#3987E5`, `#D95926`, `#199E70`). SPY's aqua is
  under 3:1 on light, so product lines are always direct-labelled.
- **Status** (freshness, gates, exit-tree actions) uses the fixed status set
  — good `#0CA30C`, warning `#FAB219`, serious `#EC835A`, critical `#D03B3B`
  — always with an icon and a word, never colour alone.

Exit-tree actions map to status: HOLD → good, HEDGE and WING_OR_REDUCE →
warning, CLOSE_OR_SCALE → serious ("target hit" — act, but not an alarm),
CLOSE → critical.

### Type

One family: **Archivo** (variable; weight 100–900, width 62–125), from Google
Fonts with a `system-ui` fallback. Width, not a second typeface, carries the
hierarchy — which suits a product whose densest screen is a 25-column table:

| Use | Size / line | Width | Weight |
|---|---|---|---|
| Regime word (the one loud element) | 48 / 1.0 | 125 | 650 |
| Page title | 24 / 1.2 | 112 | 600 |
| Section heading | 17 / 1.3 | 100 | 600 |
| Body, form labels | 15 / 1.45 | 100 | 400 |
| Table cells, axis ticks | 13 / 1.35 | 82 | 400, `tabular-nums` |
| Captions, provenance | 13 / 1.4 | 100 | 400, `ink-2` |

Sentence case everywhere. No all-caps labels, no eyebrow text above
headings. Numbers in tables are right-aligned with tabular figures so
decimals line up; prose and headings are left-aligned. Body copy is capped
at 70ch.

### Layout

Hub shell, present on every page:

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Options Trading Hub   Calendar Spreads Trading ▾      09:30 ●──●──○ 16:00│  hub bar
├──────────────────────────────────────────────────────────────────────────┤
│ Today   Regime   Scanner   Positions   Journal   Sigma                   │  service tabs
└──────────────────────────────────────────────────────────────────────────┘
```

The session strip on the right is a real sequence: today's three scheduled
snapshots on the 09:30–16:00 ET session, each one ran / failed / due, with a
"now" tick. It is quiet (hairline, 8px dots) and turns red only when a run
was missed.

Today (CalendarSpreadsTrading), one column in the order of the four
questions; wide screens put the hero side by side, everything else stacks:

```
┌─ hero ───────────────────────────────────────────────────────────────────┐
│  Contango carry            │   VIX term structure                         │
│  Playbook A                │    20 ┤                       ·──·  today    │
│  IVTS 0.882  (carry ≤ 0.92)│    18 ┤           ·─────·──·                 │
│  slope z +0.6              │    16 ┤     ·──·                              │
│  as of 12:30 ET            │       9d   30d        3m        6m           │
├─ last run ───────────────────────────────────────────────────────────────┤
│ ✓ 12:30 ET, all 7 steps ok       Next run 15:30 ET      [Run snapshot now]│
│ Freshness: VIX ✓  SPY bars ✓  SPX ✓  XSP ✓  SPY chain ✓  Marks ✓          │
├─ open positions ─────────────────────────────────────────────────────────┤
│ ◆ Close or scale  #9 XSP call 690  Nov 27 / Dec 31   +27.4%  target hit   │
│ ✓ Hold            #7 SPX put 6700  Nov 27 / Dec 31    +6.1%  no trigger   │
├─ candidates ─────────────────────────────────────────────────────────────┤
│ 3 tradeable in SPX, 1 in XSP          top: SPX put 6750 Nov 27/Dec 31 ... │
└──────────────────────────────────────────────────────────────────────────┘
```

Scanner: product switch (SPX / XSP / SPY), then the table with grouped
columns — Structure · Vol · Liquidity · Greeks · Gates — set in the
condensed width. Tradeable rows sort first; failed gates show as named
chips ("open interest", "spread"), not a ✗ column. Selecting a row opens a
right-hand panel (full screen under 900px) with the scenario heatmap,
horizon slider, weighted-vega table and the "Record as opened" form.

Positions: one row per open position, the exit-tree action leading in its
status colour and word, then P&L %, distance in σ (against the 1.25σ stop),
front DTE (against the 10-day time stop), IVTS. "Mark closed" and "Record
hedge P&L" open inline forms on the row.

Hub landing (`/`): a short list, one row per service — display name, its
mandate in a line ("Decision support. Never places orders."), and a live
status line pulled from that service's API ("Contango carry · 2 positions ·
3 tradeable"). VolatilityArbitrage reads "Foundations only — no live data
yet".

### Motion

One moment: on load and after "Run snapshot now", the term-structure curve
draws in left to right (400ms), so a fresh snapshot is visibly fresh.
Otherwise motion only answers actions — the detail panel slides in, forms
expand. `prefers-reduced-motion` turns all of it off.

### Copy

Plain verbs that say exactly what happens: "Run snapshot now", "Record as
opened — no order is sent", "Mark closed", "Record hedge P&L", "Export
journal as CSV". Errors say what failed and how to fix it, e.g. "Schwab isn't
signed in. Run `uv run python scripts/schwab_login.py`, then refresh."

## Architecture

```
web/                                 Vite + React + TypeScript (one app)
  src/platform/                      shared: shell, theme tokens, displayName(),
                                     API client, session strip
  src/services/CalendarSpreadsTrading/   this service's pages, charts, hooks
  src/services/VolatilityArbitrage/      landing row only, for now
services/CalendarSpreadsTrading/src/calscan/api/   FastAPI app, owned by the service
```

- **One Vite app, one folder per service.** A service's UI imports from
  `platform/` and from its own folder, never from another service's; an
  ESLint import-boundary rule enforces it. This keeps CLAUDE.md's "each
  service owns its UI" in code while shipping one bundle and one
  `node_modules`. CLAUDE.md's paragraph about Streamlit needs updating to
  say this.
- **Each service owns its API.** `calscan.api` is a FastAPI module inside the
  service that wraps the same `repo`, `domain` and `jobs` calls the Streamlit
  pages make today. Endpoints map to what the pages need (`/today`,
  `/regime`, `/scanner/{product}`, `/scenario`, `/positions`, `/journal`,
  `/sigma`) plus the five writes (run snapshot, record opened, mark closed,
  record hedge P&L, add note). Pydantic response models generate the
  TypeScript types (`openapi-typescript`), so the two sides can't drift.
- **Routing.** `/` is the hub; `/CalendarSpreadsTrading/today` and siblings
  are the service. In dev, Vite proxies `/api/CalendarSpreadsTrading/*` to
  the calscan API.
- **Libraries.** React Router, TanStack Query (caching, refetch after a
  snapshot), TanStack Table (sorting, column groups, keyboard nav),
  d3-scale + d3-shape with hand-written SVG for the charts — the curve and the
  heatmap are custom enough that a chart kit would fight them. Vitest for
  units, Playwright for a smoke test per page.
- **Charts follow the dataviz rules:** one y-axis per chart, hover tooltip on
  every chart, a table view behind each, legends plus direct labels.
- **Charts measure their container** (ResizeObserver) and re-lay-out, rather
  than scaling a fixed SVG viewBox: the mockup's scaled chart shrinks axis
  text to ~8px at phone width. Below 600px, the positions and candidates
  tables become one stacked block per row instead of scrolling sideways.

## Security

- The API binds to 127.0.0.1 and has no auth in v1; it is not to be exposed
  beyond the machine until the planned shared auth exists.
- No endpoint returns a credential. Health is reported as facts: token age in
  days, "Alpaca keys present: yes/no".
- Write endpoints are idempotency-keyed (double-clicking "Record as opened"
  must not open two positions).

## Migration order

Streamlit keeps running until each page reaches parity, then it is deleted
in the same change.

1. API skeleton + hub shell + Today
2. Scanner with the scenario panel (replaces two pages)
3. Positions
4. Regime
5. Journal, Sigma calculator
6. Delete Streamlit and its dependencies; update README and CLAUDE.md

## Calls made without asking

- React + TypeScript on Vite; Python stays as the backend (FastAPI).
- One frontend app with per-service folders, rather than one app per service.
- Scanner and Scenario Grid merge into one page.
- Archivo as the single typeface; light theme first, dark theme included.
- No login in v1; localhost only.
