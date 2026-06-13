"""C4 — appdev × causal-grader: failure cause gets a *grade*, not an assertion.

diagnose_failure named a single next_input from the violation signature — implicitly
asserting that signature IS the cause. C4 grades the causal certainty instead
(RDU-023: co-occurrence != causation), so loud failure says how sure it is:

  FACT        — a defect directly observed at a location (static pattern, undefined
                symbol). The banned code IS there; the cause is observed, not inferred.
  INFERENCE   — a real structural condition (contract drift, unmapped acceptance,
                AVOID maturity) whose *causal role* is inferred, not proven.
  UNIDENTIFIED— failed with neither violations nor diagnostic evidence — cannot even
                infer a cause.
  SPURIOUS    — the only 'violations' are process markers ('… check ran', 'replay
                unverified'), pointing at no actual defect — likely a process artifact.

Orthogonal to every other feature: only annotates diagnose_failure's output.
"""

from __future__ import annotations

from agent_appdev.domain import (
    Gate,
    GateResult,
    diagnose_failure,
    grade_failure_cause,
)


def _failed(violations=(), evidence=("x",), notes=""):
    return GateResult(gate=Gate.BUILD, passed=False, evidence=evidence,
                      notes=notes, violations=tuple(violations))


def test_passed_result_has_no_grade():
    ok = GateResult(gate=Gate.BUILD, passed=True, evidence=("green",))
    assert grade_failure_cause(ok) is None
    assert diagnose_failure(ok) is None


def test_static_pattern_is_fact():
    r = _failed(violations=("force_unwrap at Foo.swift:42",))
    assert grade_failure_cause(r) == "FACT"
    assert diagnose_failure(r).cause_grade == "FACT"


def test_undefined_symbol_is_fact():
    assert grade_failure_cause(_failed(violations=("undefined_symbol: LedgerEntry",))) == "FACT"


def test_contract_drift_is_inference():
    assert grade_failure_cause(_failed(violations=("backend 'getBalance' signature drift: ...",))) == "INFERENCE"


def test_unmapped_acceptance_is_inference():
    assert grade_failure_cause(_failed(violations=("AC1: unmapped (no satisfied_by gate)",))) == "INFERENCE"


def test_avoid_maturity_is_inference():
    assert grade_failure_cause(_failed(violations=("maturity: stack rests on newtech-AVOID tech",))) == "INFERENCE"


def test_no_violations_no_evidence_is_unidentified():
    r = GateResult(gate=Gate.BUILD, passed=False, evidence=(), notes="")
    assert grade_failure_cause(r) == "UNIDENTIFIED"


def test_process_marker_only_is_spurious():
    assert grade_failure_cause(_failed(violations=("static check ran",))) == "SPURIOUS"
    assert grade_failure_cause(_failed(violations=("replay unverified: no toolchain",))) == "SPURIOUS"


def test_actionable_failure_str_surfaces_grade():
    af = diagnose_failure(_failed(violations=("force_unwrap at Foo.swift:42",)))
    assert "FACT" in str(af)
