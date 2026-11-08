"""Append-only event journal — the system's audit trail and crash-recovery source.

PLAN.md §1 wants "every quote used, signal, order, fill" recorded, Phase 5 wants
the order state machine journaled "before/after every transition", and Phase 7
wants a crashed process to "re-derive state from journal". Those three
requirements make this file the one place that must be both durable and
tamper-evident.

Three design choices follow from that:

**Append-only is enforced by the database, not by convention.** SQLite triggers
abort any ``UPDATE`` or ``DELETE`` on the events table. A bug that tries to
"fix up" a past event fails loudly instead of quietly rewriting history.

**Redaction happens here, at the boundary — never at the call sites.** Anything
handed to `Journal.record` is walked and scrubbed before it is serialized, so a
new call site that passes a raw broker response cannot leak an OAuth bearer
token into the permanent record. `volarb.config.Secret` values redact
themselves; this adds a key-name denylist and a value-shape check for the
things that arrive as plain strings out of an SDK.

**The kill switch latches here.** PLAN.md Phase 6 requires that any kill-switch
trigger "require human restart". A sentinel file alone cannot carry that
guarantee — anything that can delete the file can resume trading. The latch is
a journal event, so clearing it is itself an auditable act.
"""

from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
import uuid
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from types import TracebackType
from typing import Any, Final, Self

from volarb.config import Mode, Secret

__all__ = [
    "EventKind",
    "Journal",
    "JournalEvent",
    "JournalIntegrityError",
    "KillLatched",
    "redact",
]

REDACTED: Final = "[REDACTED]"

#: Substrings that mark a mapping key as secret-bearing. Matched
#: case-insensitively against the whole key, so ``refresh_token``,
#: ``Authorization`` and ``appSecret`` are all caught.
_SECRET_KEY_PATTERNS: Final = (
    "secret",
    "token",
    "password",
    "passwd",
    "authorization",
    "auth",
    "bearer",
    "credential",
    "api_key",
    "apikey",
    "api-key",
    "private",
    "account_hash",
    "accounthash",
    "account_number",
    "accountnumber",
    "ssn",
)

#: Value shapes that look like credentials regardless of the key they arrived
#: under: ``Bearer <blob>``, JWTs, and Schwab/Alpaca-style long opaque tokens.
_SECRET_VALUE_RE: Final = re.compile(
    r"""(
          Bearer\s+[A-Za-z0-9._~+/=-]{12,}      # HTTP Authorization header
        | eyJ[A-Za-z0-9._-]{20,}                # JWT (base64 '{"')
        | \b[A-Za-z0-9_-]{40,}\b                # long opaque token blob
    )""",
    re.VERBOSE | re.IGNORECASE,
)

#: Keys whose values are long but harmless, exempted from the blob heuristic
#: so that normal payloads are not scrubbed into uselessness.
_BLOB_SAFE_KEYS: Final = frozenset(
    {"symbol", "occ_symbol", "client_order_id", "order_id", "run_id", "reason", "note"}
)

_MAX_DEPTH: Final = 12


class EventKind(StrEnum):
    """Event taxonomy. Extend as phases land; never renumber or reuse."""

    # Lifecycle
    RUN_START = "run_start"
    RUN_STOP = "run_stop"
    # Market data (PLAN.md Phase 1)
    QUOTE_SNAPSHOT = "quote_snapshot"
    CHAIN_SNAPSHOT = "chain_snapshot"
    DATA_STALE = "data_stale"
    # Vol engine and signal (Phases 2-3)
    SURFACE_FIT = "surface_fit"
    RV_FORECAST = "rv_forecast"
    SIGNAL = "signal"
    # Order state machine (Phase 5) — recorded before AND after each transition
    ORDER_INTENT = "order_intent"
    ORDER_TRANSITION = "order_transition"
    FILL = "fill"
    # Risk (Phase 6)
    PRETRADE_REJECT = "pretrade_reject"
    RISK_BREACH = "risk_breach"
    KILL_LATCHED = "kill_latched"
    KILL_CLEARED = "kill_cleared"
    # Ops (Phase 7)
    RECON_RESULT = "recon_result"
    RECON_BREAK = "recon_break"
    ALERT_SENT = "alert_sent"


class JournalIntegrityError(RuntimeError):
    """The journal was mutated, or its schema does not match this code."""


class KillLatched(RuntimeError):
    """The kill switch is latched and no human has cleared it."""


def redact(value: Any, *, _depth: int = 0, _key: str | None = None) -> Any:
    """Return `value` with anything credential-shaped replaced by ``[REDACTED]``.

    Walks mappings and sequences. `Secret` instances redact unconditionally.
    String values are checked against `_SECRET_VALUE_RE` unless they arrived
    under a key known to hold long benign identifiers.

    Depth is capped so a cyclic or pathological payload cannot hang the
    journal; anything deeper is summarised rather than traversed.
    """
    if _depth > _MAX_DEPTH:
        return f"[TRUNCATED depth>{_MAX_DEPTH}]"

    if isinstance(value, Secret):
        return REDACTED

    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for raw_key, item in value.items():
            key = str(raw_key)
            if _is_secret_key(key):
                out[key] = REDACTED
            else:
                out[key] = redact(item, _depth=_depth + 1, _key=key)
        return out

    if isinstance(value, (str, bytes)):
        text = value.decode("utf-8", "replace") if isinstance(value, bytes) else value
        if _key is not None and _key.lower() in _BLOB_SAFE_KEYS:
            return text
        return _SECRET_VALUE_RE.sub(REDACTED, text)

    if isinstance(value, Sequence):
        return [redact(item, _depth=_depth + 1, _key=_key) for item in value]

    if isinstance(value, (bool, int, float, type(None))):
        return value

    # Unknown object: never risk its __repr__ carrying a secret.
    return f"<{type(value).__name__}>"


def _is_secret_key(key: str) -> bool:
    lowered = key.lower()
    return any(pattern in lowered for pattern in _SECRET_KEY_PATTERNS)


@dataclass(frozen=True, slots=True)
class JournalEvent:
    """One recorded event, as read back from the journal."""

    rowid: int
    ts_utc: datetime
    run_id: str
    mode: Mode
    kind: EventKind
    payload: dict[str, Any]


_SCHEMA: Final = """
CREATE TABLE IF NOT EXISTS events (
    rowid_  INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc  TEXT    NOT NULL,
    run_id  TEXT    NOT NULL,
    mode    TEXT    NOT NULL,
    kind    TEXT    NOT NULL,
    payload TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS events_kind_ts ON events (kind, ts_utc);
CREATE INDEX IF NOT EXISTS events_run     ON events (run_id, rowid_);

-- Append-only, enforced by the engine. A bug that tries to rewrite history
-- aborts its transaction instead of succeeding quietly.
CREATE TRIGGER IF NOT EXISTS events_no_update
BEFORE UPDATE ON events
BEGIN
    SELECT RAISE(ABORT, 'journal is append-only: UPDATE rejected');
END;

CREATE TRIGGER IF NOT EXISTS events_no_delete
BEFORE DELETE ON events
BEGIN
    SELECT RAISE(ABORT, 'journal is append-only: DELETE rejected');
END;
"""


class Journal:
    """Durable append-only event log over SQLite.

    Example:
        >>> with Journal(Path("runs/live.sqlite"), mode=Mode.PAPER) as j:
        ...     j.record(EventKind.SIGNAL, {"vrp_z": 2.1, "regime": "contango"})

    Opened with ``synchronous=FULL`` under WAL: Phase 5 journals order
    transitions *before* sending, which is only meaningful if the write has
    actually reached disk when the process dies a millisecond later.
    """

    def __init__(
        self,
        path: Path,
        *,
        mode: Mode,
        run_id: str | None = None,
    ) -> None:
        self.path = path
        self.mode = mode
        self.run_id = run_id or uuid.uuid4().hex[:16]

        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, isolation_level=None, timeout=30.0)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=FULL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_SCHEMA)
        self._closed = False

        self.record(
            EventKind.RUN_START,
            {
                "pid": os.getpid(),
                "host": socket.gethostname(),
                "mode": mode.value,
                "allows_order_submission": mode.allows_order_submission,
            },
        )

    # -- writing ----------------------------------------------------------

    def record(self, kind: EventKind, payload: Mapping[str, Any]) -> int:
        """Append one event. Returns its rowid.

        `payload` is redacted before serialization; callers never need to
        pre-scrub, and must not rely on the stored payload being identical to
        what they passed.
        """
        if self._closed:
            raise JournalIntegrityError("journal is closed")

        safe = redact(dict(payload))
        try:
            blob = json.dumps(safe, separators=(",", ":"), default=str)
        except (TypeError, ValueError) as exc:  # pragma: no cover - default=str
            raise JournalIntegrityError(f"payload not serializable: {exc}") from exc

        cursor = self._conn.execute(
            "INSERT INTO events (ts_utc, run_id, mode, kind, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                datetime.now(UTC).isoformat(timespec="microseconds"),
                self.run_id,
                self.mode.value,
                kind.value,
                blob,
            ),
        )
        rowid = cursor.lastrowid
        if rowid is None:  # pragma: no cover - sqlite always sets this
            raise JournalIntegrityError("insert returned no rowid")
        return rowid

    # -- kill switch ------------------------------------------------------

    def latch_kill(self, reason: str, detail: Mapping[str, Any] | None = None) -> None:
        """Latch the kill switch. Only `clear_kill` undoes this.

        PLAN.md Phase 6 lists the triggers: daily loss > 3% NAV, drawdown >
        10% NAV, data staleness > 2 min in RTH, recon break > 1 contract or
        > $500 cash, VIX front future +20% intraday.
        """
        self.record(
            EventKind.KILL_LATCHED,
            {"reason": reason, "detail": dict(detail or {})},
        )

    def clear_kill(self, operator: str, note: str) -> None:
        """Clear the latch. Deliberately requires naming a human and a reason."""
        if not operator.strip() or not note.strip():
            raise ValueError("clearing the kill latch requires an operator and a note")
        self.record(EventKind.KILL_CLEARED, {"operator": operator, "note": note})

    def is_killed(self) -> bool:
        """Whether the most recent latch/clear pair leaves the system killed.

        Spans runs on purpose: a crash-restart must not clear a latch, which is
        what "require human restart" means in PLAN.md Phase 6.
        """
        row = self._conn.execute(
            "SELECT kind FROM events "
            "WHERE kind IN (?, ?) ORDER BY rowid_ DESC LIMIT 1",
            (EventKind.KILL_LATCHED.value, EventKind.KILL_CLEARED.value),
        ).fetchone()
        return bool(row) and row[0] == EventKind.KILL_LATCHED.value

    def assert_not_killed(self) -> None:
        """Raise if the kill latch is set. Call before any trading action."""
        if self.is_killed():
            latch = self.last_event(EventKind.KILL_LATCHED)
            reason = latch.payload.get("reason", "unknown") if latch else "unknown"
            raise KillLatched(
                f"kill switch is latched ({reason}); a human must clear it with "
                "clear_kill(operator, note) before trading resumes"
            )

    # -- reading ----------------------------------------------------------

    def read_events(
        self,
        *,
        kind: EventKind | None = None,
        run_id: str | None = None,
        since_rowid: int = 0,
        limit: int | None = None,
    ) -> Iterator[JournalEvent]:
        """Replay events in insertion order — the Phase 7 recovery path."""
        clauses = ["rowid_ > ?"]
        params: list[Any] = [since_rowid]
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind.value)
        if run_id is not None:
            clauses.append("run_id = ?")
            params.append(run_id)

        sql = (
            "SELECT rowid_, ts_utc, run_id, mode, kind, payload FROM events "
            f"WHERE {' AND '.join(clauses)} ORDER BY rowid_"
        )
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        for row in self._conn.execute(sql, params):
            yield JournalEvent(
                rowid=row[0],
                ts_utc=datetime.fromisoformat(row[1]),
                run_id=row[2],
                mode=Mode(row[3]),
                kind=EventKind(row[4]),
                payload=json.loads(row[5]),
            )

    def last_event(self, kind: EventKind) -> JournalEvent | None:
        """Most recent event of `kind`, across all runs."""
        events = list(
            self._reversed_query(
                "SELECT rowid_, ts_utc, run_id, mode, kind, payload FROM events "
                "WHERE kind = ? ORDER BY rowid_ DESC LIMIT 1",
                (kind.value,),
            )
        )
        return events[0] if events else None

    def _reversed_query(
        self, sql: str, params: tuple[Any, ...]
    ) -> Iterator[JournalEvent]:
        for row in self._conn.execute(sql, params):
            yield JournalEvent(
                rowid=row[0],
                ts_utc=datetime.fromisoformat(row[1]),
                run_id=row[2],
                mode=Mode(row[3]),
                kind=EventKind(row[4]),
                payload=json.loads(row[5]),
            )

    def count(self, kind: EventKind | None = None) -> int:
        if kind is None:
            row = self._conn.execute("SELECT COUNT(*) FROM events").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM events WHERE kind = ?", (kind.value,)
            ).fetchone()
        return int(row[0])

    # -- lifecycle --------------------------------------------------------

    def close(self) -> None:
        if self._closed:
            return
        self.record(EventKind.RUN_STOP, {"pid": os.getpid()})
        self._closed = True
        self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc is not None and not self._closed:
            self.record(
                EventKind.RUN_STOP,
                {"pid": os.getpid(), "error": type(exc).__name__, "message": str(exc)},
            )
            self._closed = True
            self._conn.close()
            return
        self.close()
