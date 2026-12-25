# OptionsTradingHub

One repo for options trading: every strategy engine in its own folder under `strategies/`, and
the websites that show them.

```
OptionsTradingHub/
├── strategies/
│   ├── CalendarSpreadsTrading/   SPX/XSP/SPY calendar spreads: regime, scanner, exit tree (working)
│   ├── IronFlyCondor/            SPX iron butterfly / iron condor signal engine (working)
│   └── VolatilityArbitrage/      variance-risk-premium harvesting (foundations landed)
├── index.html, assets/, content/, data/, build.py    Trading_Hub static website
├── web/                          React app (Vite, TypeScript): hub shell + Calendar "Today" page
├── pyproject.toml, uv.lock       uv workspace: one lockfile for Calendar + Volatility Arbitrage
├── requirements.txt              for Iron Fly and the static site build
├── tests/                        tests for the shared layer (the secrets hook)
├── CLAUDE.md                     working conventions
├── .claude/                      shared hook that blocks reads/edits of .env and token files
└── docs/superpowers/             design specs and implementation plans
```

Strategy folders are **PascalCase**. That id is also the key the React app routes on, and,
split into words, the name it shows ("Calendar Spreads Trading"). See [CLAUDE.md](CLAUDE.md).

## Strategies

| Strategy | Status | What it does |
|---|---|---|
| `CalendarSpreadsTrading` | working, decision-support only | Vol-regime classification, a hard-gated calendar candidate scanner, sigma calculator, scenario grid, positions with an exit tree, and a journal. Places no orders. Streamlit UI plus a FastAPI (`calscan.api`) for the React app. [README](strategies/CalendarSpreadsTrading/README.md) |
| `IronFlyCondor` | working, signals only | SPX regime signals for short-premium iron flies and condors: entry, sizing, adjustment, roll and exit. Plain Python (`requirements.txt`), run with `python3`. Feeds the static site. [README](strategies/IronFlyCondor/README.md) |
| `VolatilityArbitrage` | foundations landed | Sells delta-hedged premium on SPX/SPY when implied vol exceeds a forecast of realized vol. Being built to trade. [PLAN](strategies/VolatilityArbitrage/PLAN.md) |

They sit at different maturities and with different mandates. Two never send an order; Volatility
Arbitrage is being built to. Do not assume a shared execution path between them.

## Websites

There are two, kept side by side until one replaces the other:

- **Trading_Hub** (repo root): static HTML/CSS/JS with Options Trading, Learn and Blog sections.
  The Iron Fly page is live; Calendar Spreads is marked planned. `build.py` publishes content
  indexes and Iron Fly signals into `data/` and `content/index.json`. Suited to GitHub Pages.
- **React app** (`web/`): the hub shell and landing page, with the Calendar Spreads "Today" page
  reading `calscan.api`. Runs locally.

```bash
# Trading_Hub
pip install -r requirements.txt   # numpy, pandas, scipy, requests
python3 build.py                  # content + Iron Fly signals on synthetic demo data
python3 build.py --feed schwab    # live Iron Fly signals
python3 -m http.server 8000       # open http://localhost:8000 (pages load over HTTP)

# React app (Node 20+); first time: npm --prefix web install
uv run python -m calscan.api.serve          # 127.0.0.1:8601, local only
npm --prefix web run dev                    # http://localhost:5173, proxies /api to each strategy
npm --prefix web run dev:fixtures           # http://localhost:5174, sample data, no Python needed
```

To add a Learn article or Blog post, put a Markdown file with front matter (`title`, `date` for
blog, `order` for learn, `summary`, `tags`, optional `draft: true`) in `content/learn/` or
`content/blog/` and rerun `python3 build.py`. The filename is the URL slug.

## Credentials

Each engine still loads its own. All of these paths are git-ignored, and the `.claude` hook stops
Claude from reading any of them.

| Strategy | Where credentials live | Login |
|---|---|---|
| CalendarSpreadsTrading | `strategies/CalendarSpreadsTrading/.env` (keys) and `data/schwab_token.json` | `uv run python strategies/CalendarSpreadsTrading/scripts/schwab_login.py` |
| IronFlyCondor | `.env` at the repo root (keys and the refresh token); template in `.env.example` | `cd strategies/IronFlyCondor && python3 -m ironfly schwab-login` |
| VolatilityArbitrage | macOS Keychain, or a `0600` file outside the repo | see `strategies/VolatilityArbitrage/volarb/config.py` |

Schwab refresh tokens last 7 days, so each login is repeated weekly. Unifying these is an open
question below.

## Development

```bash
uv sync --group dev          # one Python environment for the workspace strategies
uv run pytest                # Calendar + Volatility Arbitrage + shared-layer tests
uv run ruff check .
uv run mypy strategies/VolatilityArbitrage/volarb
uv run streamlit run strategies/CalendarSpreadsTrading/src/calscan/app/Home.py

cd strategies/IronFlyCondor && python3 tests/test_core.py   # outside the workspace; needs requirements.txt

npm --prefix web test                       # Vitest
npm --prefix web run lint                   # ESLint (incl. strategy boundaries) and tsc
npm --prefix web run e2e                    # Playwright in Chrome
```

`uv run pytest` works after a plain `uv sync` because the workspace root depends on each Python
strategy explicitly.

### Adding a strategy

1. Put it in `strategies/<PascalCaseId>/`. To bring in an existing repo with its history:
   `git subtree add --prefix=strategies/<Id> <repo-url-or-path> main`
2. If it is a uv package: add it to `[tool.uv.workspace] members`, to the root `dependencies` and
   `[tool.uv.sources]` (`{ workspace = true }`), to `[tool.ruff] src` and
   `[tool.ruff.lint.isort] known-first-party`, and to `[tool.pytest.ini_options] testpaths`;
   then `uv sync --group dev`. A `[tool.ruff]` table in its own `pyproject.toml` must start with
   `extend = "../../pyproject.toml"`, or the hub's rules silently vanish.
3. Show it on a website: in the React app, add it to `web/src/platform/services.ts` and its pages
   under `web/src/services/<Id>/`; on Trading_Hub, add it to `MODULES` and `ROUTES` in
   `assets/app.js` and have `build.py` write `data/<module>.json`.

## Security posture

This repository is **public**. Nothing secret belongs in it, ever.

- No `.env`, token, key, database or snapshot file is committed; the root `.gitignore` covers them
  at any depth, with `.env.example` and the site's `data/` as the only exceptions.
- Volatility Arbitrage reads its run mode from `VOLARB_MODE`, which **has no default**, so an
  unset environment fails closed; `live` also requires an explicit confirmation token. Which
  credentials a mode may load and which modes may submit orders are separate gates.
- Its journal is append-only SQLite with redaction at the write boundary, so a raw broker response
  cannot carry an OAuth token into the audit trail.

**Tenancy: single operator.** Exactly one person's brokerage credentials exist in this system. Any
login is a gate on a dashboard, not a multi-tenant account system. If this ever opens to users who
connect their own brokerage accounts, the credential layer must be redesigned before the first
external signup. That change also carries regulatory weight.

## Open questions

- **One website or two.** Trading_Hub is publishable today; the React app has the richer Calendar
  view. Pick one, then port the other's pages into it.
- **One credential scheme.** Three engines, three schemes (see Credentials). Converging on one
  store, ideally the Keychain, would mean one weekly Schwab login instead of two.
- **Where it runs.** A frontend reachable from a phone needs an identity-gated tunnel or a hosted
  deployment, and the scheduled jobs need an always-on machine.
