"""단독 로드맵 항목: worker_lock(#4) · deadline(#6) · outcome 흡수(#5) · interactive build(#1)."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from agent_appdev import bus, ledger as ledger_mod
from agent_appdev.domain import ADR, BuildSpec, Gate
from agent_appdev.orchestrator import architect, make_spec, run_interactive_build


# --- worker_lock (#4) -----------------------------------------------------------

def test_worker_lock_mutex(tmp_path, monkeypatch):
    monkeypatch.setattr(bus, "BUS_ROOT", tmp_path)
    with bus.worker_lock():
        with pytest.raises(bus.WorkerBusyError):
            with bus.worker_lock():
                pass
    # released after exit -> can re-acquire
    with bus.worker_lock():
        pass


# --- deadline (#6) --------------------------------------------------------------

def test_deadline_not_exceeded_when_absent():
    assert bus.deadline_exceeded({}) is False


def test_deadline_exceeded_past():
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    assert bus.deadline_exceeded({"deadline_hint": past}) is True


def test_deadline_future_ok():
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    assert bus.deadline_exceeded({"deadline_hint": future}) is False


def test_deadline_unparseable_does_not_block():
    assert bus.deadline_exceeded({"deadline_hint": "not-a-date"}) is False


# --- ledger outcome absorption (#5) --------------------------------------------

def test_absorb_outcome_log_updates_build(tmp_path):
    led = ledger_mod.BuildLedger(tmp_path / "l.sqlite")
    from agent_appdev.domain import GateResult
    results = [GateResult(gate=Gate.SHIP, passed=True, evidence=("ok",))]
    led.record_build("앱", ["x"], results, task_id="t-123")
    n = led.absorb_outcome_log([
        {"event": "outcome_reported", "task_id": "t-123", "outcome_score": 0.8},
        {"event": "task_done", "task_id": "t-123"},  # ignored (not outcome_reported)
    ])
    assert n == 1
    assert led.outcome_summary() == {"reported": 1, "mean_outcome_score": 0.8}
    led.close()


def test_ledger_migration_adds_columns(tmp_path):
    """An older builds table (no task_id/outcome_score) is migrated in place."""
    import sqlite3
    db = tmp_path / "old.sqlite"
    cx = sqlite3.connect(db)
    cx.execute("CREATE TABLE builds (id INTEGER PRIMARY KEY, ts TEXT, product TEXT, "
               "stack TEXT, gates_passed TEXT, ship_passed INTEGER, output_ref TEXT)")
    cx.commit(); cx.close()
    led = ledger_mod.BuildLedger(db)  # _migrate runs in __init__
    cols = {r["name"] for r in led._cx.execute("PRAGMA table_info(builds)")}
    assert "task_id" in cols and "outcome_score" in cols
    led.close()


# --- interactive build (#1) -----------------------------------------------------

def _spec_adr():
    spec = make_spec("앱", "results/i.json", "results/n.json", "s")
    return spec, architect(spec)


def test_interactive_build_all_pass_with_injected():
    spec, adr = _spec_adr()
    injected = {
        Gate.DATA: {"passed": True, "evidence": ("schema test green",)},
        Gate.CONTRACT: {"passed": True, "evidence": ("contract test green",)},
        Gate.BUILD: {"passed": True, "evidence": ("unit green",),
                     "artifacts": {"M.swift": "let x = guard_clean()\n"}},
        Gate.INTEGRATE: {"passed": True, "evidence": ("e2e green",)},
        Gate.SHIP: {"passed": True, "evidence": ("7 bars",)},
    }
    results = run_interactive_build(spec, adr, injected)
    assert all(r.passed for r in results)
    assert results[-1].gate is Gate.SHIP


def test_interactive_build_demotes_on_forbidden_artifact():
    spec, adr = _spec_adr()
    injected = {
        Gate.DATA: {"passed": True, "evidence": ("ok",),
                    "artifacts": {"Bad.swift": "let v = obj!.value\n"}},
    }
    results = run_interactive_build(spec, adr, injected, gates=[Gate.BRIEF, Gate.ARCHITECT, Gate.DATA])
    data = [r for r in results if r.gate is Gate.DATA][0]
    assert data.passed is False
    assert any("force_unwrap" in v for v in data.violations)


def test_interactive_build_missing_code_gate_fails_loud():
    """A code gate with no injected result hits require_agent_tool_executor."""
    spec, adr = _spec_adr()
    with pytest.raises(RuntimeError, match="대화형 구동"):
        run_interactive_build(spec, adr, injected={}, gates=[Gate.BRIEF, Gate.ARCHITECT, Gate.DATA])
