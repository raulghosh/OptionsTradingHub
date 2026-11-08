"""Tests for the append-only journal: immutability, redaction, kill latch, replay."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from volarb.config import Mode, Secret
from volarb.journal import (
    EventKind,
    Journal,
    JournalIntegrityError,
    KillLatched,
    redact,
)


@pytest.fixture
def journal_path(tmp_path: Path) -> Path:
    return tmp_path / "runs" / "test.sqlite"


# -- redaction ------------------------------------------------------------


def test_secret_instances_are_redacted() -> None:
    assert redact(Secret("abc123", label="k")) == "[REDACTED]"
    assert redact({"app_key": Secret("abc123")})["app_key"] == "[REDACTED]"


@pytest.mark.parametrize(
    "key",
    [
        "refresh_token",
        "access_token",
        "Authorization",
        "appSecret",
        "app_secret",
        "api_key",
        "apiKey",
        "password",
        "account_hash",
        "accountNumber",
        "Bearer",
    ],
)
def test_secret_bearing_keys_are_redacted_by_name(key: str) -> None:
    assert redact({key: "whatever-the-value-is"})[key] == "[REDACTED]"


def test_bearer_header_value_redacted_under_innocent_key() -> None:
    """An SDK can hand us a header dict under any key name."""
    payload = {"headers": {"x-custom": "Bearer abcdefghijklmnopqrstuvwxyz0123"}}
    assert "[REDACTED]" in redact(payload)["headers"]["x-custom"]
    assert "abcdefghijklmnop" not in str(redact(payload))


def test_jwt_shaped_value_redacted() -> None:
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K"
    assert redact({"blob": jwt})["blob"] == "[REDACTED]"


def test_long_opaque_token_redacted() -> None:
    token = "I0tQ" + "x" * 60
    assert redact({"thing": token})["thing"] == "[REDACTED]"


def test_benign_long_identifiers_survive() -> None:
    """Over-redaction destroys the audit trail, so the denylist has exemptions."""
    order_id = "client-order-" + "9" * 40
    out = redact({"client_order_id": order_id, "symbol": "SPXW  250117C05000000"})
    assert out["client_order_id"] == order_id
    assert out["symbol"] == "SPXW  250117C05000000"


def test_redaction_walks_nested_structures() -> None:
    payload = {
        "orders": [
            {"leg": 1, "auth": {"refresh_token": "secret-value-here"}},
            {"leg": 2, "price": 1.25},
        ]
    }
    out = redact(payload)
    assert out["orders"][0]["auth"] == "[REDACTED]"
    assert out["orders"][1]["price"] == 1.25


def test_redaction_is_depth_capped() -> None:
    deep: dict[str, object] = {"v": 1}
    for _ in range(40):
        deep = {"nested": deep}
    assert "TRUNCATED" in str(redact(deep))


def test_unknown_objects_do_not_leak_their_repr() -> None:
    class Sneaky:
        def __repr__(self) -> str:
            return "token=super-secret-value"

    assert redact({"obj": Sneaky()})["obj"] == "<Sneaky>"


def test_numeric_and_bool_values_pass_through() -> None:
    out = redact({"delta": -0.23, "count": 4, "frozen": True, "none": None})
    assert out == {"delta": -0.23, "count": 4, "frozen": True, "none": None}


# -- writing and replay ---------------------------------------------------


def test_run_start_recorded_on_open(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.PAPER) as journal:
        assert journal.count(EventKind.RUN_START) == 1
        start = journal.last_event(EventKind.RUN_START)
        assert start is not None
        assert start.payload["mode"] == "paper"
        assert start.payload["allows_order_submission"] is True


def test_run_stop_recorded_on_close(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.BACKTEST):
        pass
    with Journal(journal_path, mode=Mode.BACKTEST) as reopened:
        assert reopened.count(EventKind.RUN_STOP) == 1


def test_exception_in_block_is_journaled(journal_path: Path) -> None:
    with (
        pytest.raises(ValueError),
        Journal(journal_path, mode=Mode.PAPER) as journal,
    ):
        journal.record(EventKind.SIGNAL, {"vrp_z": 2.0})
        raise ValueError("boom")

    with Journal(journal_path, mode=Mode.PAPER) as reopened:
        stop = reopened.last_event(EventKind.RUN_STOP)
        assert stop is not None
        assert stop.payload["error"] == "ValueError"
        assert stop.payload["message"] == "boom"


def test_payload_is_redacted_on_the_way_in(journal_path: Path) -> None:
    """The point of boundary redaction: a careless call site cannot leak."""
    with Journal(journal_path, mode=Mode.DRY_RUN) as journal:
        journal.record(
            EventKind.ORDER_INTENT,
            {
                "symbol": "SPXW  250117C05000000",
                "refresh_token": "a-real-looking-refresh-token-value",
                "raw_response": {"Authorization": "Bearer abcdefghijklmnopqrstuv"},
            },
        )
        event = journal.last_event(EventKind.ORDER_INTENT)

    assert event is not None
    serialized = str(event.payload)
    assert "a-real-looking-refresh-token-value" not in serialized
    assert "abcdefghijklmnopqrstuv" not in serialized
    assert event.payload["symbol"] == "SPXW  250117C05000000"


def test_replay_returns_insertion_order(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.BACKTEST) as journal:
        for i in range(5):
            journal.record(EventKind.SIGNAL, {"i": i})
        signals = list(journal.read_events(kind=EventKind.SIGNAL))

    assert [e.payload["i"] for e in signals] == [0, 1, 2, 3, 4]
    assert [e.rowid for e in signals] == sorted(e.rowid for e in signals)


def test_replay_can_resume_from_a_rowid(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.BACKTEST) as journal:
        rowids = [journal.record(EventKind.SIGNAL, {"i": i}) for i in range(5)]
        resumed = list(
            journal.read_events(kind=EventKind.SIGNAL, since_rowid=rowids[2])
        )
    assert [e.payload["i"] for e in resumed] == [3, 4]


def test_events_carry_run_id_and_mode(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.PAPER, run_id="run-aaa") as a:
        a.record(EventKind.SIGNAL, {"from": "a"})
    with Journal(journal_path, mode=Mode.DRY_RUN, run_id="run-bbb") as b:
        b.record(EventKind.SIGNAL, {"from": "b"})
        only_b = list(b.read_events(kind=EventKind.SIGNAL, run_id="run-bbb"))
        both = list(b.read_events(kind=EventKind.SIGNAL))

    assert [e.payload["from"] for e in only_b] == ["b"]
    assert [e.payload["from"] for e in both] == ["a", "b"]
    assert only_b[0].mode is Mode.DRY_RUN


def test_recording_after_close_is_rejected(journal_path: Path) -> None:
    journal = Journal(journal_path, mode=Mode.BACKTEST)
    journal.close()
    with pytest.raises(JournalIntegrityError, match="closed"):
        journal.record(EventKind.SIGNAL, {"x": 1})


# -- append-only enforcement ---------------------------------------------


def test_update_is_rejected_by_the_database(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.BACKTEST) as journal:
        journal.record(EventKind.SIGNAL, {"vrp_z": 2.0})

    conn = sqlite3.connect(journal_path)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE events SET payload = '{}' WHERE kind = 'signal'")
    finally:
        conn.close()


def test_delete_is_rejected_by_the_database(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.BACKTEST) as journal:
        journal.record(EventKind.SIGNAL, {"vrp_z": 2.0})

    conn = sqlite3.connect(journal_path)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM events WHERE kind = 'signal'")
    finally:
        conn.close()


# -- kill latch -----------------------------------------------------------


def test_fresh_journal_is_not_killed(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.PAPER) as journal:
        assert journal.is_killed() is False
        journal.assert_not_killed()


def test_latch_blocks_trading(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.PAPER) as journal:
        journal.latch_kill("daily loss > 3% NAV", {"pnl_pct": -3.4})
        assert journal.is_killed() is True
        with pytest.raises(KillLatched, match="daily loss"):
            journal.assert_not_killed()


def test_latch_survives_process_restart(journal_path: Path) -> None:
    """PLAN.md Phase 6: a kill-switch event must "require human restart"."""
    with Journal(journal_path, mode=Mode.LIVE) as first:
        first.latch_kill("recon break > 1 contract", {"delta_contracts": 2})

    with Journal(journal_path, mode=Mode.LIVE) as restarted:
        assert restarted.is_killed() is True
        with pytest.raises(KillLatched):
            restarted.assert_not_killed()


def test_clear_requires_operator_and_note(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.PAPER) as journal:
        journal.latch_kill("data staleness > 2 min")
        with pytest.raises(ValueError, match="operator and a note"):
            journal.clear_kill("", "")
        with pytest.raises(ValueError, match="operator and a note"):
            journal.clear_kill("rahul", "   ")
        assert journal.is_killed() is True


def test_clear_unlatches_and_is_itself_auditable(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.PAPER) as journal:
        journal.latch_kill("VIX front +20% intraday")
        journal.clear_kill("rahul", "regime check done, flat, resuming")
        assert journal.is_killed() is False
        journal.assert_not_killed()

        cleared = journal.last_event(EventKind.KILL_CLEARED)
        assert cleared is not None
        assert cleared.payload["operator"] == "rahul"


def test_relatch_after_clear_kills_again(journal_path: Path) -> None:
    with Journal(journal_path, mode=Mode.LIVE) as journal:
        journal.latch_kill("first")
        journal.clear_kill("rahul", "investigated")
        journal.latch_kill("second")
        assert journal.is_killed() is True

        latch = journal.last_event(EventKind.KILL_LATCHED)
        assert latch is not None
        assert latch.payload["reason"] == "second"
