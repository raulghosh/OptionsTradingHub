from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from snapshot_fakes import CFG, NOW, make_deps, seeded_session_factory

from calscan.api import app as app_module
from calscan.api import openapi_export, serve
from calscan.api.app import PREFIX, create_app
from calscan.api.deps import build_deps
from calscan.api.models import Credentials
from calscan.settings import Secrets, Settings


def _client(app: FastAPI) -> TestClient:
    """The UI reaches the API as 127.0.0.1 (via the Vite proxy); so do the tests."""
    return TestClient(app, base_url="http://127.0.0.1")


def test_health(tmp_path: Path) -> None:
    client = _client(create_app(make_deps(tmp_path)))
    assert client.get("/api/CalendarSpreadsTrading/health").json() == {"ok": True}


def test_serve_binds_loopback_only(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}
    monkeypatch.setattr(serve.uvicorn, "run", lambda app, **kw: seen.update(kw))
    monkeypatch.setattr(serve.Settings, "load", classmethod(lambda cls: None))  # never read secrets
    monkeypatch.setattr(serve, "build_deps", lambda settings: None)
    monkeypatch.setattr(serve, "create_app", lambda deps: object())
    serve.main()
    assert seen == {"host": "127.0.0.1", "port": 8601}


def test_build_deps_credentials_carry_no_secret_values(tmp_path: Path) -> None:
    secrets = Secrets(
        _env_file=None,  # type: ignore[call-arg]
        schwab_app_key="APPKEY123",
        schwab_app_secret="APPSECRET456",
        alpaca_api_key="ALPACAKEY789",
        alpaca_secret_key="ALPACASECRET0",
        schwab_token_path=str(tmp_path / "absent.json"),
    )
    deps = build_deps(
        Settings(config=CFG, secrets=secrets), session_factory=seeded_session_factory(tmp_path)
    )
    dumped = deps.credentials().model_dump_json()
    assert deps.credentials() == Credentials(
        schwab_token_age_days=None, schwab_token_lifetime_days=7, alpaca_keys_present=True
    )
    for value in ("APPKEY123", "APPSECRET456", "ALPACAKEY789", "ALPACASECRET0"):
        assert value not in dumped


H = {"X-Calscan-Client": "web"}


def test_today_endpoint_shape(tmp_path: Path) -> None:
    body = _client(create_app(make_deps(tmp_path))).get(f"{PREFIX}/today").json()
    assert set(body) == {
        "regime", "curves", "trading_day", "last_run", "freshness", "credentials",
        "positions", "candidates",
    }
    assert body["last_run"]["ts"].endswith(("+00:00", "Z"))


def test_run_snapshot(tmp_path: Path) -> None:
    client = _client(create_app(make_deps(tmp_path, clock=lambda: NOW + timedelta(hours=3))))
    r = client.post(f"{PREFIX}/snapshot-runs", headers=H)
    assert r.status_code == 200 and r.json()["ok"] is True


def test_second_run_while_one_is_running_gets_409(tmp_path: Path) -> None:
    client = _client(create_app(make_deps(tmp_path)))
    assert app_module.RUN_LOCK.acquire(blocking=False)  # stands in for a run in flight
    try:
        r = client.post(f"{PREFIX}/snapshot-runs", headers=H)
    finally:
        app_module.RUN_LOCK.release()
    assert r.status_code == 409 and r.json() == {"detail": "A snapshot is already running."}


def test_post_without_client_header_is_refused(tmp_path: Path) -> None:
    r = _client(create_app(make_deps(tmp_path))).post(f"{PREFIX}/snapshot-runs")
    assert r.status_code == 403


def test_unknown_host_is_refused(tmp_path: Path) -> None:
    client = _client(create_app(make_deps(tmp_path)))
    assert client.get(f"{PREFIX}/health", headers={"Host": "evil.example"}).status_code == 400


def test_committed_openapi_is_current(tmp_path: Path) -> None:
    committed = (
        Path(__file__).resolve().parents[3]
        / "web/src/services/CalendarSpreadsTrading/api/openapi.json"
    )
    out = tmp_path / "openapi.json"
    openapi_export.main([str(out)])
    assert out.read_text() == committed.read_text(), "run `npm run gen:api` in web/"


def test_test_only_host_name_is_refused(tmp_path: Path) -> None:
    # TestClient's default Host; it must not be on the production allowlist.
    client = TestClient(create_app(make_deps(tmp_path)))
    assert client.get(f"{PREFIX}/health").status_code == 400
