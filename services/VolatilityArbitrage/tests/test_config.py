"""Tests for run-mode resolution, credential gating, and secret redaction.

The invariant under test is PLAN.md Phase 8's dangerous configuration: Schwab
in dry-run (holding *live* credentials, sending nothing) alongside Alpaca on
paper. Every test here exists because that arrangement is one boolean away from
sending a real order.
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from volarb import config
from volarb.config import (
    ConfigError,
    CredentialError,
    Mode,
    OrderSubmissionBlocked,
    Secret,
    assert_may_submit_orders,
    current_mode,
)


@pytest.fixture(autouse=True)
def _clean_mode_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test inherits a mode from the developer's shell."""
    monkeypatch.delenv(config.MODE_ENV_VAR, raising=False)
    monkeypatch.delenv(config.LIVE_CONFIRM_ENV_VAR, raising=False)


# -- mode resolution ------------------------------------------------------


def test_unset_mode_fails_closed() -> None:
    with pytest.raises(ConfigError, match="is not set"):
        current_mode()


def test_unknown_mode_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.MODE_ENV_VAR, "production")
    with pytest.raises(ConfigError, match="not a valid mode"):
        current_mode()


@pytest.mark.parametrize("value", ["backtest", "PAPER", " dry_run ", "Backtest"])
def test_mode_parsing_is_forgiving_about_case_and_space(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv(config.MODE_ENV_VAR, value)
    assert current_mode() == Mode(value.strip().lower())


def test_live_requires_explicit_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.MODE_ENV_VAR, "live")
    with pytest.raises(ConfigError, match="real money"):
        current_mode()


def test_live_confirmation_must_match_exactly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.MODE_ENV_VAR, "live")
    monkeypatch.setenv(config.LIVE_CONFIRM_ENV_VAR, "yes")
    with pytest.raises(ConfigError, match="real money"):
        current_mode()


def test_live_succeeds_with_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.MODE_ENV_VAR, "live")
    monkeypatch.setenv(config.LIVE_CONFIRM_ENV_VAR, config.LIVE_CONFIRM_VALUE)
    assert current_mode() is Mode.LIVE


# -- the two separate invariants -----------------------------------------


@pytest.mark.parametrize(
    ("mode", "expected_env"),
    [
        (Mode.BACKTEST, None),
        (Mode.PAPER, "paper"),
        (Mode.DRY_RUN, "live"),
        (Mode.LIVE, "live"),
    ],
)
def test_credential_env_mapping(mode: Mode, expected_env: str | None) -> None:
    assert mode.credential_env == expected_env


@pytest.mark.parametrize(
    ("mode", "may_send"),
    [
        (Mode.BACKTEST, False),
        (Mode.PAPER, True),
        (Mode.DRY_RUN, False),
        (Mode.LIVE, True),
    ],
)
def test_order_submission_gate(mode: Mode, may_send: bool) -> None:
    assert mode.allows_order_submission is may_send


def test_dry_run_holds_live_credentials_but_cannot_send() -> None:
    """The asymmetry that motivates two separate properties."""
    assert Mode.DRY_RUN.credential_env == "live"
    assert Mode.DRY_RUN.allows_order_submission is False

    with pytest.raises(OrderSubmissionBlocked, match="must not submit orders"):
        assert_may_submit_orders(Mode.DRY_RUN, what="SPX iron condor 4-leg")


def test_backtest_refuses_to_load_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "_from_keychain", lambda name: "unused")
    with pytest.raises(CredentialError, match="must not load"):
        config.load_schwab_credentials(Mode.BACKTEST)
    with pytest.raises(CredentialError, match="must not load"):
        config.load_alpaca_credentials(Mode.BACKTEST)


def test_submission_allowed_in_paper_and_live() -> None:
    assert_may_submit_orders(Mode.PAPER, what="SPY condor")
    assert_may_submit_orders(Mode.LIVE, what="SPX condor")


# -- Secret ---------------------------------------------------------------


def test_secret_redacts_in_every_string_context() -> None:
    secret = Secret("super-secret-refresh-token", label="schwab-refresh")
    leaked = "super-secret-refresh-token"

    assert leaked not in repr(secret)
    assert leaked not in str(secret)
    assert leaked not in f"{secret}"
    assert leaked not in f"{secret:>40}"
    assert leaked not in "{}".format(secret)  # noqa: UP032 - exercising format()
    assert "REDACTED" in repr(secret)
    assert secret.reveal() == leaked


def test_secret_rejects_empty_value() -> None:
    with pytest.raises(CredentialError, match="is empty"):
        Secret("", label="schwab-app-key")


def test_secret_does_not_leak_through_exception_traceback() -> None:
    """A dataclass holding Secrets must be safe to put in an error message."""
    creds = config.AlpacaCredentials(
        api_key=Secret("AKIAVERYSECRETKEY", label="k"),
        api_secret=Secret("shhh-this-is-the-secret", label="s"),
        env="paper",
    )
    rendered = repr(creds)
    assert "AKIAVERYSECRETKEY" not in rendered
    assert "shhh-this-is-the-secret" not in rendered


def test_alpaca_base_url_follows_env() -> None:
    def make(env: str) -> config.AlpacaCredentials:
        return config.AlpacaCredentials(
            api_key=Secret("k"), api_secret=Secret("s"), env=env  # type: ignore[arg-type]
        )

    assert make("paper").base_url == "https://paper-api.alpaca.markets"
    assert make("live").base_url == "https://api.alpaca.markets"


# -- credential sources ---------------------------------------------------


def test_credentials_load_from_keychain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        config, "_from_keychain", lambda name: f"value-for-{name}"
    )
    creds = config.load_alpaca_credentials(Mode.PAPER)
    assert creds.env == "paper"
    assert creds.api_key.reveal() == "value-for-alpaca-api-key-paper"


def test_missing_secret_explains_how_to_add_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "_from_keychain", lambda name: None)
    monkeypatch.setattr(config, "_from_file", lambda name: None)
    with pytest.raises(CredentialError, match="add-generic-password"):
        config.load_alpaca_credentials(Mode.PAPER)


def test_world_readable_credential_file_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps({"alpaca-api-key-paper": "abc"}))
    path.chmod(0o644)

    monkeypatch.setattr(config, "CREDENTIAL_FILE", path)
    monkeypatch.setattr(config, "_from_keychain", lambda name: None)

    with pytest.raises(CredentialError, match="chmod 600"):
        config.load_alpaca_credentials(Mode.PAPER)


def test_private_credential_file_is_accepted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "credentials.json"
    path.write_text(
        json.dumps(
            {
                "alpaca-api-key-paper": "key-abc",
                "alpaca-api-secret-paper": "secret-xyz",
            }
        )
    )
    path.chmod(0o600)

    monkeypatch.setattr(config, "CREDENTIAL_FILE", path)
    monkeypatch.setattr(config, "_from_keychain", lambda name: None)

    creds = config.load_alpaca_credentials(Mode.PAPER)
    assert creds.api_key.reveal() == "key-abc"
    assert creds.api_secret.reveal() == "secret-xyz"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_schwab_credentials_select_env_specific_token_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(config, "_from_keychain", lambda name: f"v-{name}")
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))

    paper = config.load_schwab_credentials(Mode.PAPER)
    live = config.load_schwab_credentials(Mode.DRY_RUN)

    assert paper.env == "paper"
    assert paper.token_path.name == "schwab_token_paper.json"
    assert live.env == "live"
    assert live.token_path.name == "schwab_token_live.json"
    assert live.app_key.reveal() == "v-schwab-app-key-live"
    assert live.callback_url == "https://127.0.0.1:8182"


def test_world_readable_schwab_token_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The refresh token is the crown jewel; loose permissions must hard-fail."""
    token_dir = tmp_path / ".volarb"
    token_dir.mkdir()
    token = token_dir / "schwab_token_live.json"
    token.write_text("{}")
    token.chmod(0o644)

    monkeypatch.setattr(config, "_from_keychain", lambda name: f"v-{name}")
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))

    with pytest.raises(CredentialError, match="chmod 600"):
        config.load_schwab_credentials(Mode.LIVE)


def test_keychain_lookup_uses_the_namespaced_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    class Result:
        returncode = 0
        stdout = "secret-from-keychain\n"

    def fake_run(cmd: list[str], **_: object) -> Result:
        calls.append(cmd)
        return Result()

    monkeypatch.setattr(config.subprocess, "run", fake_run)
    assert config._from_keychain("alpaca-api-key-paper") == "secret-from-keychain"
    assert calls[0][:3] == ["security", "find-generic-password", "-s"]
    assert calls[0][3] == "volarb-alpaca-api-key-paper"


def test_keychain_miss_returns_none_rather_than_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Missing:
        returncode = 44
        stdout = ""

    monkeypatch.setattr(config.subprocess, "run", lambda *a, **k: Missing())
    assert config._from_keychain("nope") is None


def test_keychain_failure_falls_through_to_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing `security` binary must not take the process down."""

    def boom(*_: object, **__: object) -> None:
        raise OSError("security not found")

    monkeypatch.setattr(config.subprocess, "run", boom)
    assert config._from_keychain("anything") is None


def test_environment_variables_are_not_a_credential_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Env vars leak via subprocesses, ps, and crash reporters."""
    monkeypatch.setenv("alpaca-api-key-paper", "leaked-via-env")
    monkeypatch.setenv("ALPACA_API_KEY", "leaked-via-env")
    monkeypatch.setattr(config, "_from_keychain", lambda name: None)
    monkeypatch.setattr(config, "_from_file", lambda name: None)

    with pytest.raises(CredentialError):
        config.load_alpaca_credentials(Mode.PAPER)
    assert os.environ["ALPACA_API_KEY"] == "leaked-via-env"
