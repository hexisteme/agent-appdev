"""Self-review (2026-06-07) Round-6 regression guards (system-level honesty).

D13: a batch run uses the deterministic stub spine (no real artifacts), yet the
     Result summary said only "7/7 게이트 통과, ship=OK" — a hub could read it as
     "a real app was verified". The Result now flags stub_run/real_artifacts and the
     summary says so (anti-silent doctrine, same spirit as R1 D4).
D14: the C2 maturity gate lived inside the default _architect_executor, so INJECTING
     an ARCHITECT result bypassed it — a newtech-AVOID stack could be architected on.
     run_interactive_build now re-enforces maturity on the injected ARCHITECT gate.
"""

import json

import pytest

from agent_appdev.domain import Gate, MaturityVerdict
from agent_appdev.orchestrator import architect, make_spec, run_interactive_build


# ---- D14 ----------------------------------------------------------------------

def test_d14_injected_architect_cannot_bypass_maturity_avoid():
    spec = make_spec("앱", "i/x", "n/y")
    adr = architect(spec, maturity_verdict=MaturityVerdict(verdict="AVOID",
                                                           source_ref="newtech/hype"))
    injected = {Gate.ARCHITECT: {"passed": True, "evidence": ("looks fine",)}}
    results = run_interactive_build(spec, adr, injected, gates=[Gate.BRIEF, Gate.ARCHITECT])
    arch = [r for r in results if r.gate is Gate.ARCHITECT][0]
    assert arch.passed is False
    assert any("maturity" in v for v in arch.violations)


def test_d14_injected_architect_passes_when_adopt():
    spec = make_spec("앱", "i/x", "n/y")
    adr = architect(spec, maturity_verdict=MaturityVerdict(verdict="ADOPT"))
    injected = {Gate.ARCHITECT: {"passed": True, "evidence": ("ok",)}}
    results = run_interactive_build(spec, adr, injected, gates=[Gate.BRIEF, Gate.ARCHITECT])
    arch = [r for r in results if r.gate is Gate.ARCHITECT][0]
    assert arch.passed is True


def test_d14_no_verdict_unaffected():
    spec = make_spec("앱", "i/x", "n/y")
    adr = architect(spec)  # no maturity_verdict
    injected = {Gate.ARCHITECT: {"passed": True, "evidence": ("ok",)}}
    results = run_interactive_build(spec, adr, injected, gates=[Gate.BRIEF, Gate.ARCHITECT])
    arch = [r for r in results if r.gate is Gate.ARCHITECT][0]
    assert arch.passed is True


# ---- D13 ----------------------------------------------------------------------

def test_d13_batch_result_flags_stub_run(tmp_path, monkeypatch):
    from agent_appdev import bus, cli, ledger as ledger_mod
    results = tmp_path / "results"
    for d in ("results", "log", "registry", "requests"):
        (tmp_path / d).mkdir()
    monkeypatch.setattr(bus, "BUS_ROOT", tmp_path)
    monkeypatch.setattr(bus, "RESULTS_DIR", results)
    monkeypatch.setattr(bus, "LOG_DIR", tmp_path / "log")
    monkeypatch.setattr(bus, "REGISTRY_DIR", tmp_path / "registry")
    monkeypatch.setattr(cli, "BuildLedger", lambda: ledger_mod.BuildLedger(tmp_path / "l.sqlite"))
    for nm, s in (("c-intel-9.json", "기존물"), ("c-narrative-9.json", "모토")):
        (results / nm).write_text(
            '{"schema":"Result/v1","summary":"%s","claims":[]}' % s, encoding="utf-8")
    task = {
        "task_id": "t-aaaa", "schema": "Task/v1", "from": "agent_council",
        "to": "agent_appdev", "goal": "가계부",
        "context": {"prior_findings_refs":
                    ["results/c-intel-9.json", "results/c-narrative-9.json"]},
        "success_criteria": "7", "reply_to": str(results / "t-aaaa.json"),
    }
    tp = tmp_path / "task.json"
    tp.write_text(json.dumps(task), encoding="utf-8")

    class Args:
        task_file = str(tp)

    cli.cmd_run(Args())
    res = json.loads((results / "t-aaaa.json").read_text())
    assert res["utility_hooks"]["stub_run"] is True
    assert res["utility_hooks"]["real_artifacts"] is False
    assert "stub" in res["summary"]
