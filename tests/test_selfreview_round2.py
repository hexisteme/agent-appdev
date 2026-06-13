"""Self-review (2026-06-07) Round-2 regression guard.

D5: BuildLedger relied on callers to .close(); a mid-method exception leaked the
connection. It now implements the context-manager protocol so the connection is
closed even when the block raises (call sites in cli.py/bus.py use `with`).
"""

import sqlite3

import pytest

from agent_appdev.ledger import BuildLedger


def test_d5_context_manager_closes_on_normal_exit(tmp_path):
    led = BuildLedger(tmp_path / "l.sqlite")
    with led:
        assert led.build_count() == 0
    # closed after the block -> using the connection now raises
    with pytest.raises(sqlite3.ProgrammingError):
        led.build_count()


def test_d5_context_manager_closes_on_exception(tmp_path):
    led = BuildLedger(tmp_path / "l.sqlite")
    with pytest.raises(ValueError):
        with led:
            raise ValueError("boom")
    # the exception must not leak the connection
    with pytest.raises(sqlite3.ProgrammingError):
        led.build_count()
