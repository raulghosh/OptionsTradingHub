"""calscan's HTTP API for the web UI. Read-mostly; never places an order."""

from __future__ import annotations

import threading
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from calscan.api.deps import ApiDeps
from calscan.api.models import LastRun, TodayResponse
from calscan.api.today import build_today, last_run_section
from calscan.jobs.snapshot import run_snapshot

PREFIX = "/api/CalendarSpreadsTrading"
CLIENT_HEADER = "X-Calscan-Client"
# One snapshot at a time: a double click, or a click while the scheduled job runs, must not
# start a second run against the same SQLite file.
RUN_LOCK = threading.Lock()


def create_app(deps: ApiDeps) -> FastAPI:
    app = FastAPI(title="Calendar Spreads Trading API")
    # DNS rebinding: a hostile page whose name resolves to 127.0.0.1 still sends its own Host.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )

    @app.middleware("http")
    async def require_client_header(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # A custom header forces a CORS preflight, which this API never grants, so another
        # site open in the same browser cannot trigger a write.
        if request.method not in ("GET", "HEAD", "OPTIONS") and (
            request.headers.get(CLIENT_HEADER) != "web"
        ):
            return JSONResponse({"detail": f"Missing {CLIENT_HEADER} header."}, status_code=403)
        return await call_next(request)

    @app.get(f"{PREFIX}/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    @app.get(f"{PREFIX}/today")
    def today() -> TodayResponse:
        with deps.session_factory() as session:
            return build_today(session, deps, deps.clock())

    @app.post(f"{PREFIX}/snapshot-runs")
    def run_snapshot_now() -> LastRun:
        if not RUN_LOCK.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="A snapshot is already running.")
        try:
            now = deps.clock()
            with deps.session_factory() as session:
                run_snapshot(
                    session, deps.cfg, deps.sources(), deps.events, deps.notify, now=now
                )
                run = last_run_section(session, deps.cfg, deps.events, now)
        finally:
            RUN_LOCK.release()
        assert run is not None  # run_snapshot always records the run
        return run

    return app
