"""#5 close the write-only ledger loop + #1 contract-lock phase.

Covers the solo-builder outcome verbs (record_build_outcome / recent_builds /
open_adrs) and the contract-lock CLI command (phase-1 of two-phase build)."""

import pytest

from agent_appdev import cli
from agent_appdev.domain import ADR, Gate, GateResult
from agent_appdev.ledger import BuildLedger
from agent_appdev.orchestrator import architect, make_spec, run_build


# --- #5 ledger loop close -------------------------------------------------------

def _record_a_build(led):
    spec = make_spec("샘플앱", "intel-ref", "narrative-ref")
    adr = architect(spec)
    results = run_build(spec, adr)
    led.record_adr(adr)
    return led.record_build(spec.product, ["stdlib-orchestrator"], results)


def test_record_build_outcome_sets_score(tmp_path):
    led = BuildLedger(tmp_path / "l.sqlite")
    bid = _record_a_build(led)
    assert led.outcome_summary()["reported"] == 0  # write-only until reported
    assert led.record_build_outcome(bid, 0.8) is True
    summary = led.outcome_summary()
    assert summary["reported"] == 1
    assert summary["mean_outcome_score"] == 0.8


def test_record_build_outcome_missing_id_returns_false(tmp_path):
    led = BuildLedger(tmp_path / "l.sqlite")
    assert led.record_build_outcome(9999, 0.5) is False


def test_recent_builds_lists_id_and_unreported_score(tmp_path):
    led = BuildLedger(tmp_path / "l.sqlite")
    bid = _record_a_build(led)
    recent = led.recent_builds()
    assert recent[0]["id"] == bid
    assert recent[0]["outcome_score"] is None  # surfaced as unreported


def test_open_adrs_excludes_resolved(tmp_path):
    led = BuildLedger(tmp_path / "l.sqlite")
    aid = led.record_adr(ADR(decision="d1", rationale="r", alternatives=()))
    assert [a["adr_id"] for a in led.open_adrs()] == [aid]
    led.report_adr_outcome(aid, regretted=False)
    assert led.open_adrs() == []


# --- #5 CLI verb ----------------------------------------------------------------

def _patch_ledger(monkeypatch, tmp_path):
    """Point cli.BuildLedger() (default-arg path) at a temp db."""
    db = tmp_path / "cli.sqlite"
    monkeypatch.setattr(cli, "BuildLedger", lambda *a, **k: BuildLedger(db))
    return db


def test_cmd_outcome_records_build(monkeypatch, tmp_path):
    _patch_ledger(monkeypatch, tmp_path)
    with cli.BuildLedger() as led:
        bid = _record_a_build(led)
    args = type("A", (), {"build": bid, "score": 0.9, "adr": None,
                          "regretted": None, "note": None})()
    out = cli.cmd_outcome(args)
    assert f"build #{bid}" in out
    with cli.BuildLedger() as led:
        assert led.outcome_summary()["mean_outcome_score"] == 0.9


def test_cmd_outcome_rejects_out_of_range_score(monkeypatch, tmp_path):
    _patch_ledger(monkeypatch, tmp_path)
    args = type("A", (), {"build": 1, "score": 1.5, "adr": None,
                          "regretted": None, "note": None})()
    with pytest.raises(ValueError):
        cli.cmd_outcome(args)


def test_cmd_outcome_prompt_lists_open_work(monkeypatch, tmp_path):
    _patch_ledger(monkeypatch, tmp_path)
    with cli.BuildLedger() as led:
        _record_a_build(led)
    args = type("A", (), {"build": None, "score": None, "adr": None,
                          "regretted": None, "note": None})()
    out = cli.cmd_outcome(args)
    assert "미보고" in out  # the unreported build is surfaced


# --- #1 contract-lock -----------------------------------------------------------

def test_contract_lock_fails_loud_when_contract_not_passed(monkeypatch, tmp_path, capsys):
    """CONTRACT 미통과 → exit 1 경로: render 를 stdout 에 출력하고 RuntimeError 를 올려
    `contract-lock && build` 가 phase 2 로 넘어가지 못하게 막는다."""
    _patch_ledger(monkeypatch, tmp_path)
    failed = [
        GateResult(gate=Gate.BRIEF, passed=True, evidence=("ok",), notes="G0"),
        GateResult(gate=Gate.ARCHITECT, passed=True, evidence=("ok",), notes="G1"),
        GateResult(gate=Gate.DATA, passed=True, evidence=("ok",), notes="G2"),
        GateResult(gate=Gate.CONTRACT, passed=False, evidence=("contract check ran",),
                   notes="G3 실패", violations=("signature drift",)),
    ]
    monkeypatch.setattr(cli, "run_build", lambda *a, **k: failed)
    args = type("A", (), {"product": "앱", "intel": "i", "narrative": "n",
                          "success": None, "constraint": [], "council_ref": None,
                          "falsifier": None, "review_date": None, "trigger": None})()
    with pytest.raises(RuntimeError):
        cli.cmd_contract_lock(args)
    assert "CONTRACT" in capsys.readouterr().out  # 진단(게이트 상태) 이 stdout 에 나감


def test_contract_lock_passes_and_emits_phase2(monkeypatch, tmp_path):
    _patch_ledger(monkeypatch, tmp_path)
    args = type("A", (), {"product": "가계부", "intel": "i", "narrative": "n",
                          "success": None, "constraint": [], "council_ref": None})()
    out = cli.cmd_contract_lock(args)
    assert "CONTRACT LOCKED" in out
    assert "--gates build,integrate,ship" in out


def test_contract_lock_only_runs_through_contract(monkeypatch, tmp_path):
    """Phase 1 must not fan out BUILD/INTEGRATE/SHIP."""
    _patch_ledger(monkeypatch, tmp_path)
    spec = make_spec("가계부", "i", "n")
    adr = architect(spec)
    results = run_build(spec, adr, gates=cli._parse_gates("data,contract"))
    ran = {r.gate for r in results}
    assert Gate.CONTRACT in ran
    assert Gate.BUILD not in ran and Gate.INTEGRATE not in ran and Gate.SHIP not in ran


# --- B2 falsifier seam through CLI (RDU-034) ------------------------------------

def _spec_args(**over):
    base = {"product": "앱", "intel": "i", "narrative": "n", "success": None,
            "constraint": [], "council_ref": None, "falsifier": None,
            "review_date": None, "trigger": None}
    base.update(over)
    return type("A", (), base)()


def test_architect_threads_falsifier_into_adr():
    spec = make_spec("앱", "i", "n")
    adr = architect(spec, falsifier="DAU<10 for 30d", review_date="2026-09-01",
                    trigger="SwiftData migration breaks")
    assert adr.falsifier == "DAU<10 for 30d"
    assert adr.review_date == "2026-09-01"
    assert adr.trigger == "SwiftData migration breaks"


def test_cmd_plan_persists_falsifier_to_ledger(monkeypatch, tmp_path):
    _patch_ledger(monkeypatch, tmp_path)
    args = _spec_args(falsifier="채택근거 붕괴", review_date="2026-12-31")
    out = cli.cmd_plan(args)
    assert "채택근거 붕괴" in out  # surfaced in render
    with cli.BuildLedger() as led:
        due = led.adrs_due_for_review(today="2027-01-01")
    assert any(d["falsifier"] == "채택근거 붕괴" for d in due)


def test_review_date_rejects_non_iso(monkeypatch, tmp_path):
    _patch_ledger(monkeypatch, tmp_path)
    with pytest.raises(ValueError):
        cli.cmd_plan(_spec_args(review_date="next week"))
