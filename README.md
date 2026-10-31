# OptionsTradingHub

All services related to options trading, behind one login and one landing page.

Each service is an independently-testable Python package under `services/`, and
the hub is a [uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/)
with a **single lockfile**. That last part is deliberate: a trading service and
the web backend must agree on the version of every library that touches money,
so there is one resolution for the whole repo rather than per-service drift.

## Layout

Service directories are **PascalCase** — that id is also the registry key and,
split into words, the name the frontend shows. The Python package inside stays
lowercase per PEP 8. See [CLAUDE.md](CLAUDE.md) for the full convention.

```
OptionsTradingHub/
├── pyproject.toml                workspace root — shared ruff/mypy/pytest config, one lockfile
├── uv.lock
├── CLAUDE.md                     working conventions
├── .claude/
│   ├── settings.json             shared: blocks reads/edits of .env and token files
│   ├── hooks/block_env_read.py
│   └── launch.json               dev-server launch configs, paths from the workspace root
├── tests/                        tests for the shared layer (e.g. the secrets hook)
├── docs/superpowers/             design specs and implementation plans
├── web/                          React frontend: Vite, TypeScript, one npm package
│   ├── src/platform/             hub shell, landing page, display names, HTTP client
│   ├── src/services/<Id>/        each service's own pages; may not import another service
│   └── e2e/                      Playwright smoke tests in Chrome, API answered from fixtures
└── services/
    ├── VolatilityArbitrage/      displayed as "Volatility Arbitrage"
    │   ├── PLAN.md               strategy thesis, phase plan, risk limits, kill criteria
    │   ├── volarb/               the Python package
    │   └── tests/
    └── CalendarSpreadsTrading/   displayed as "Calendar Spreads Trading"
        ├── config.yaml           thresholds; events.yaml for the macro calendar
        ├── scripts/              snapshot runner, launchd installer, Schwab login
        ├── src/calscan/          the Python package: api/ (FastAPI for the web app), app/ (Streamlit)
        └── tests/
```

## Services

| Service | Display name | Status | What it does |
|---|---|---|---|
| `CalendarSpreadsTrading` | Calendar Spreads Trading | working, decision-support only | Calendar-spread regime detection and scanner across the vol surface and term structure, with a sigma calculator, scenario grid, position marks and an exit tree. Places no orders. Six-page Streamlit UI; the web app's Today page is the first to move to React. |
| `VolatilityArbitrage` | Volatility Arbitrage | foundations landed | Harvests the variance risk premium on SPX/SPY — sells delta-hedged premium when implied vol exceeds a forecast of realized vol. See [PLAN.md](services/VolatilityArbitrage/PLAN.md). |

Note the two sit at different maturities and with different mandates:
`CalendarSpreadsTrading` is live decision-support that deliberately never sends
an order, while `VolatilityArbitrage` is being built to trade. Do not assume a
shared execution path between them.

The hub shell and landing page live in `web/src/platform/`; shared auth and
session handling are still planned. Each service keeps its own UI and API — the
hub shell provides the landing page (and later the login), and what sits
behind a tile belongs to that service.

## Development

```sh
uv sync --group dev          # one dev environment for the whole workspace
uv run pytest                # every service's tests, plus the shared layer's
uv run ruff check .
uv run mypy services/VolatilityArbitrage/volarb

# Calendar Spreads Trading: Streamlit app, and the API the web app reads
uv run streamlit run services/CalendarSpreadsTrading/src/calscan/app/Home.py
uv run python -m calscan.api.serve          # 127.0.0.1:8601, local only

# Web frontend (Node 20+), first time: npm --prefix web install
npm --prefix web run dev                    # http://localhost:5173, proxies /api to each service
npm --prefix web run dev:fixtures           # http://localhost:5174, sample data, no Python needed
                                            #   add ?empty to the URL for a fresh install
npm --prefix web test                       # Vitest
npm --prefix web run lint                   # ESLint (incl. service boundaries) and tsc
npm --prefix web run build
npm --prefix web run e2e                    # Playwright in Chrome
```

`uv run pytest` works after a plain `uv sync` because the workspace root
depends on each service explicitly. There is no `--all-packages` flag to
remember.

### Adding a service

1. `services/<PascalCaseId>/pyproject.toml` with a `[project]` table and its own
   dependencies. Prefer inheriting ruff/mypy/pytest config from the root; a
   service may override lint specifics in its own `pyproject.toml` when
   existing code requires it, and should say why. A `[tool.ruff]` table there
   must start with `extend = "../../pyproject.toml"` — ruff does not merge
   parent configs on its own, so without it the hub's rules silently vanish.
2. Add the package name to the root `dependencies` and to `[tool.uv.sources]`
   as `{ workspace = true }`.
3. Add the package to `[tool.ruff.lint.isort] known-first-party` and the
   service directory to `[tool.ruff] src`.
4. `uv sync --group dev`.

## Security posture

This repository is **public**. Nothing secret belongs in it, ever.

- Credentials load from the macOS Keychain or a `0600` file **outside** the
  repo tree, never from `.env` and never from environment variables (inherited
  by subprocesses, visible in `ps`, captured by crash reporters). See
  `services/VolatilityArbitrage/volarb/config.py`.
- The run mode is read from `VOLARB_MODE` and **has no default** — an unset
  environment fails closed. `live` additionally requires an explicit
  confirmation token so a stray shell export cannot promote a paper run.
- Which credentials a mode may *load* and which modes may *submit orders* are
  separate gates. Dry-run holds live credentials and must still never send.
- Every event is written to an append-only SQLite journal with redaction
  applied at the write boundary, so a raw broker response cannot carry an OAuth
  token into the permanent audit trail.

## Decisions on record

**Tenancy: single operator.** Exactly one person's brokerage credentials exist
in this system. The login screen is a gate on the dashboard, not a multi-tenant
account system — there is no per-user credential storage and the hub never
holds anyone else's trading authority.

The consequences are load-bearing, so they are written down rather than
rediscovered later:

- Credentials stay in the Keychain / a `0600` file on the trading box.
  `config.py` needs no per-user vault, no per-user OAuth, no encryption at
  rest beyond the OS.
- Auth is a session gate: sessions and ideally TOTP. It protects a dashboard,
  it does not isolate tenants.
- If this ever opens to users who connect their own brokerage accounts, the
  credential layer must be redesigned before the first external signup, not
  retrofitted after. That change also carries regulatory weight.

## Open design questions

**Where it runs.** PLAN.md Phase 7 targets one always-on Mac mini or VPS with
`launchd`/`systemd` supervision. A web frontend reachable from a phone needs
either an identity-gated tunnel or a hosted deployment, and that choice
constrains the frontend stack. Unresolved.
