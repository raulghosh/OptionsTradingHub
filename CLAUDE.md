# OptionsTradingHub — working conventions

Conventions for this repo. They exist because each was a real decision; the
reasoning is kept so it can be revisited deliberately rather than by accident.

## Vocabulary: service, not module

The deployable units under `strategies/` are **services**. Each one owns its
dependencies, its data store, its scheduler, its broker connections and its own
UI. `CalendarSpreadsTrading` and `VolatilityArbitrage` are services.

**module** is reserved for its Python meaning — an importable `.py` file.
`calscan.domain.scanner` is a module. The thing that contains it is a service.

Keeping these separate matters because the two words would otherwise collide
constantly in a Python monorepo ("the scanner module in the scanner module").
Use *service* in docs, directory names, the registry, and the UI; use *module*
only when talking about Python imports.

## Service naming and display names

A service's canonical id is **PascalCase**: `CalendarSpreadsTrading`,
`VolatilityArbitrage`. This is the directory name under `strategies/`, the key in
the service registry, and the identifier in URLs and config.

**The frontend always displays the id with the camel case split into words.**
`FirstnameLastname` renders as `Firstname Lastname`. Never show a raw
PascalCase id to a user, and never hand-maintain a parallel table of pretty
names — derive the display name from the id so the two cannot drift.

| Service id | Display name |
|---|---|
| `CalendarSpreadsTrading` | Calendar Spreads Trading |
| `VolatilityArbitrage` | Volatility Arbitrage |
| `SPXTermStructure` | SPX Term Structure |

Reference implementation — splits before a capital that follows a lowercase or
digit, and before the last capital of an acronym run that starts a new word, so
`SPXTermStructure` does not become `S P X Term Structure`:

```python
import re

_SPLIT = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")

def display_name(service_id: str) -> str:
    """PascalCase service id -> spaced display name."""
    return _SPLIT.sub(" ", service_id)
```

Verified: `SPXTermStructure` → `SPX Term Structure`, `HARForecaster` → `HAR
Forecaster`, `SPYDeltaHedge` → `SPY Delta Hedge`.

Two cases are genuinely ambiguous and the rule does not try to guess:
back-to-back acronyms (`IVRVSpread` → `IVRV Spread`, since nothing marks where
one ends) and digits (`Phase2Scanner` → `Phase2 Scanner`). **Avoid both in
service ids** rather than complicating the splitter — prefer
`IVvsRVSpread`-style ids or spell it out.

This belongs in the shared platform layer once it exists (the landing page and
every service header need it). Until then, keep it in one place per consumer
and do not duplicate the regex.

Python package names inside a service stay lowercase per PEP 8 — the service is
`strategies/CalendarSpreadsTrading/`, the package inside it is `calscan`. The
PascalCase/lowercase boundary is at the service directory.

## Modularity: share only what is actually shared

Default to **separate**. A service gets its own backend and its own frontend
unless the thing in question is genuinely used by more than one service today.

- Do not build a shared abstraction for a single caller. Two services with
  similar-looking code are not duplication until they have demonstrably the
  same requirements; premature sharing couples their release cycles and makes
  every change a cross-service change.
- Something graduates to shared when a **second** service actually needs it,
  not when a second service might plausibly need it later.
- When it does graduate, move it deliberately: extract to the shared layer,
  update both callers, delete both copies in the same change.

Genuinely shared today (or will be the moment there are two services): auth and
session handling, the service registry and landing page, the display-name rule
above, and deployment/supervision config. Everything else — vol surfaces,
scanners, broker adapters, schedulers, journals, dashboards — stays inside its
service even where two services look similar.

Each service owns its UI as a folder under `web/src/services/<Id>/` and its
own API (for `CalendarSpreadsTrading`, the `calscan.api` package, served on its
own port). The hub shell in `web/src/platform/` provides the landing page and
display names, and will provide login. ESLint blocks one service's folder from
importing another's, and blocks `platform/` from importing any service; `App.tsx` is the
one place that wires services into routes. `CalendarSpreadsTrading`'s Streamlit
app remains until each of its pages reaches parity in the web app.

## Tooling

One lockfile for the workspace, so services cannot drift on a library that
touches money. Shared ruff/mypy/pytest defaults live in the root
`pyproject.toml`; a service may override lint specifics in its own
`pyproject.toml` when its existing code needs it, and should say why.

```sh
uv sync --group dev     # one dev environment for the whole workspace
uv run pytest           # every service
```

## Secrets

This repository is **public**. See the security posture section in
[README.md](README.md). The short version: credentials never live in the repo,
never in `.env` that could be committed, and never in environment variables.
Mode flags fail closed. Treat any token file as the crown jewel — a brokerage
refresh token is full trading authority with no 2FA behind it.
