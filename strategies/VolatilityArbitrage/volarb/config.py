"""Run mode, credential loading, and the gate that stands in front of order flow.

Two distinct invariants live here, and conflating them is how live orders get
sent by accident:

1.  **Which credentials a mode may load.** A backtest loads none. Paper loads
    paper keys. Schwab dry-run (PLAN.md Phase 8: "log intended SPX orders,
    don't send") needs *live* market-data credentials, because the whole point
    is to exercise the real feed.

2.  **Which modes may submit orders.** Dry-run loads live credentials and still
    must never send. So submission is gated separately, at the transport, by
    `Mode.allows_order_submission` — not by which keys happen to be in memory.

Mode is read once from ``VOLARB_MODE`` and has no default: an unset
environment fails closed rather than silently picking one. ``live`` additionally
requires ``VOLARB_LIVE_CONFIRM=i-understand-this-is-real-money`` so that a
stray shell export cannot promote a paper run to a live one.

Secrets are wrapped in `Secret`, whose ``repr``/``str`` redact. That is what
keeps bearer tokens out of the journal and out of tracebacks (PLAN.md §1
journals "every quote used, signal, order, fill"; a raw broker response
object in that log would carry an OAuth token into the permanent audit trail).
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final, Literal

__all__ = [
    "AlpacaCredentials",
    "ConfigError",
    "CredentialEnv",
    "CredentialError",
    "Mode",
    "OrderSubmissionBlocked",
    "SchwabCredentials",
    "Secret",
    "assert_may_submit_orders",
    "current_mode",
    "load_alpaca_credentials",
    "load_schwab_credentials",
]

MODE_ENV_VAR: Final = "VOLARB_MODE"
LIVE_CONFIRM_ENV_VAR: Final = "VOLARB_LIVE_CONFIRM"
LIVE_CONFIRM_VALUE: Final = "i-understand-this-is-real-money"

#: Credential file fallback, deliberately outside the repo tree so that no
#: ``.gitignore`` mistake can expose it. Must be 0600.
CREDENTIAL_FILE: Final = Path.home() / ".volarb" / "credentials.json"

#: Keychain service prefix for ``security find-generic-password -s <service>``.
KEYCHAIN_PREFIX: Final = "volarb"


class ConfigError(RuntimeError):
    """Configuration is missing, ambiguous, or unsafe."""


class CredentialError(ConfigError):
    """A credential could not be loaded, or was loaded from an unsafe source."""


class OrderSubmissionBlocked(ConfigError):
    """An order reached the transport in a mode that must never send.

    This is a bug-catcher, not a flow-control exception. It firing means some
    call path bypassed the mode check, and the correct response is to crash.
    """


CredentialEnv = Literal["paper", "live"]


class Mode(StrEnum):
    """How this process is allowed to interact with the outside world."""

    #: Historical chains off disk. No network, no credentials.
    BACKTEST = "backtest"
    #: Paper endpoints at both brokers. Orders are sent, to fake venues.
    PAPER = "paper"
    #: Real market data, real greeks, orders logged and discarded. PLAN.md
    #: Phase 8 step 1 runs Schwab this way while Alpaca runs PAPER.
    DRY_RUN = "dry_run"
    #: Real money.
    LIVE = "live"

    @property
    def credential_env(self) -> CredentialEnv | None:
        """Which credential set this mode is permitted to load.

        ``None`` means the mode must not load broker credentials at all.
        """
        match self:
            case Mode.BACKTEST:
                return None
            case Mode.PAPER:
                return "paper"
            case Mode.DRY_RUN | Mode.LIVE:
                return "live"

    @property
    def allows_order_submission(self) -> bool:
        """Whether the transport may put an order on the wire.

        Note `DRY_RUN` is False *despite* holding live credentials — that
        asymmetry is the entire reason this is a separate property.
        """
        return self in (Mode.PAPER, Mode.LIVE)

    @property
    def is_real_money(self) -> bool:
        return self is Mode.LIVE


def current_mode() -> Mode:
    """Resolve the run mode from the environment. Fails closed.

    Raises:
        ConfigError: if ``VOLARB_MODE`` is unset or unrecognised, or if
            ``live`` was requested without the explicit confirmation token.
    """
    raw = os.environ.get(MODE_ENV_VAR)
    if not raw:
        raise ConfigError(
            f"{MODE_ENV_VAR} is not set. There is no default: set it to one of "
            f"{', '.join(m.value for m in Mode)}."
        )

    try:
        mode = Mode(raw.strip().lower())
    except ValueError:
        raise ConfigError(
            f"{MODE_ENV_VAR}={raw!r} is not a valid mode. Expected one of "
            f"{', '.join(m.value for m in Mode)}."
        ) from None

    if mode.is_real_money:
        confirm = os.environ.get(LIVE_CONFIRM_ENV_VAR, "")
        if confirm != LIVE_CONFIRM_VALUE:
            raise ConfigError(
                f"{MODE_ENV_VAR}=live also requires "
                f"{LIVE_CONFIRM_ENV_VAR}={LIVE_CONFIRM_VALUE!r}. "
                "Refusing to trade real money on one environment variable."
            )

    return mode


class Secret:
    """A string that does not appear in logs, reprs, or tracebacks.

    ``reveal()`` is the only way out, which makes credential use greppable:
    any line that can leak a secret contains the word ``reveal``.
    """

    __slots__ = ("_label", "_value")

    def __init__(self, value: str, label: str = "secret") -> None:
        if not value:
            raise CredentialError(f"{label} is empty")
        self._value = value
        self._label = label

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return f"<Secret {self._label} len={len(self._value)} REDACTED>"

    __str__ = __repr__

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Secret):
            return NotImplemented
        # Not constant-time; these are compared in tests, never in auth paths.
        return self._value == other._value

    def __hash__(self) -> int:
        return hash(self._value)

    def __format__(self, _spec: str) -> str:
        # Blocks f"{secret}" and f"{secret:>20}" alike.
        return repr(self)


@dataclass(frozen=True, slots=True)
class SchwabCredentials:
    """Schwab Trader API credentials.

    `token_path` points at the OAuth refresh-token store. That file is the
    highest-value secret in the system: it is long-lived by design (7-day
    rotation, automated per PLAN.md §5 risk 3) and carries full trading
    authority with no interactive 2FA behind it.
    """

    app_key: Secret
    app_secret: Secret
    account_hash: Secret
    token_path: Path
    env: CredentialEnv
    callback_url: str = "https://127.0.0.1:8182"


@dataclass(frozen=True, slots=True)
class AlpacaCredentials:
    """Alpaca credentials. `env` selects paper vs live base URL downstream."""

    api_key: Secret
    api_secret: Secret
    env: CredentialEnv

    @property
    def base_url(self) -> str:
        return (
            "https://paper-api.alpaca.markets"
            if self.env == "paper"
            else "https://api.alpaca.markets"
        )


def _from_keychain(name: str) -> str | None:
    """Read one secret from the macOS Keychain, or None if absent."""
    service = f"{KEYCHAIN_PREFIX}-{name}"
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-w"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _check_file_permissions(path: Path) -> None:
    """Refuse to read a credential file that others can see."""
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise CredentialError(
            f"{path} has mode {mode:04o}; credentials must not be group- or "
            f"world-accessible. Fix with: chmod 600 {path}"
        )


def _from_file(name: str) -> str | None:
    """Read one secret from the 0600 credential file, or None if absent."""
    if not CREDENTIAL_FILE.exists():
        return None
    _check_file_permissions(CREDENTIAL_FILE)
    try:
        blob = json.loads(CREDENTIAL_FILE.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise CredentialError(f"{CREDENTIAL_FILE} is unreadable: {exc}") from exc
    if not isinstance(blob, dict):
        raise CredentialError(f"{CREDENTIAL_FILE} must contain a JSON object")
    value = blob.get(name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise CredentialError(f"{CREDENTIAL_FILE} key {name!r} must be a string")
    return value or None


def _require_secret(name: str) -> Secret:
    """Load ``name`` from the Keychain, then the 0600 file. Never the environment.

    Environment variables are excluded on purpose: they are inherited by every
    subprocess, appear in ``ps`` output on some platforms, and get captured by
    crash reporters.
    """
    value = _from_keychain(name) or _from_file(name)
    if value is None:
        raise CredentialError(
            f"secret {name!r} not found. Add it with:\n"
            f"  security add-generic-password -a $USER "
            f"-s {KEYCHAIN_PREFIX}-{name} -w\n"
            f"or add key {name!r} to {CREDENTIAL_FILE} (chmod 600)."
        )
    return Secret(value, label=name)


def _resolve_env(mode: Mode, broker: str) -> CredentialEnv:
    env = mode.credential_env
    if env is None:
        raise CredentialError(
            f"mode={mode.value} must not load {broker} credentials. A backtest "
            "reads historical chains off disk; it has no broker to talk to."
        )
    return env


def load_schwab_credentials(mode: Mode | None = None) -> SchwabCredentials:
    """Load Schwab credentials for `mode`, refusing mismatched environments."""
    mode = mode if mode is not None else current_mode()
    env = _resolve_env(mode, "Schwab")

    token_path = Path.home() / ".volarb" / f"schwab_token_{env}.json"
    if token_path.exists():
        _check_file_permissions(token_path)

    return SchwabCredentials(
        app_key=_require_secret(f"schwab-app-key-{env}"),
        app_secret=_require_secret(f"schwab-app-secret-{env}"),
        account_hash=_require_secret(f"schwab-account-hash-{env}"),
        token_path=token_path,
        env=env,
    )


def load_alpaca_credentials(mode: Mode | None = None) -> AlpacaCredentials:
    """Load Alpaca credentials for `mode`, refusing mismatched environments."""
    mode = mode if mode is not None else current_mode()
    env = _resolve_env(mode, "Alpaca")
    return AlpacaCredentials(
        api_key=_require_secret(f"alpaca-api-key-{env}"),
        api_secret=_require_secret(f"alpaca-api-secret-{env}"),
        env=env,
    )


def assert_may_submit_orders(mode: Mode, *, what: str) -> None:
    """Gate every outbound order. Call this at the transport, not the caller.

    `exec.py` must route all submissions through a client that calls this
    immediately before the HTTP request, so that a new call site cannot forget.

    Args:
        mode: the resolved run mode.
        what: short description of the order, for the exception message.

    Raises:
        OrderSubmissionBlocked: if `mode` must not send orders.
    """
    if not mode.allows_order_submission:
        raise OrderSubmissionBlocked(
            f"mode={mode.value} must not submit orders, but {what} reached the "
            "transport. This is a bug in the call path, not a configuration "
            "problem — dry-run holds live credentials and must still never send."
        )
