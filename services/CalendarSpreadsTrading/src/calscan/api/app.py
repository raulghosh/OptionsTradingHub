"""calscan's HTTP API for the web UI. Read-mostly; never places an order."""

from __future__ import annotations

from fastapi import FastAPI

from calscan.api.deps import ApiDeps

PREFIX = "/api/CalendarSpreadsTrading"


def create_app(deps: ApiDeps) -> FastAPI:
    app = FastAPI(title="Calendar Spreads Trading API")

    @app.get(f"{PREFIX}/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    return app
