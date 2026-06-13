"""Evidence-substantiation leaks (council 20260602-085800-14cc55, sage cross-checked).

The gate spine proves order soundness (SHIP passed => 0..5 passed) but that is
*orthogonal* to whether the evidence a gate emitted actually substantiates the
requirement it claims. These three falsifiers reproduce the orthogonal leaks:

  L6  acceptance maps to a *passed gate*, never to evidence that proves the
      statement -> a criterion is "satisfied" by an unrelated gate passing.
  L5  SHIP emits the static quality-bar *names* as evidence -> a bar is claimed,
      never observed.
  L4  contract drift compares signature *types* only -> same types, different
      meaning (cents vs dollars, enum rename) passes as compatible.

Red-first (anti-sandcastle dogfooded on agent_appdev itself): each test fails
before the fix and passes after.
"""

from __future__ import annotations

import pytest

from agent_appdev.domain import (
    AcceptanceCriterion,
    Gate,
    unsatisfied_acceptance,
    trace_requirements,
    GateResult,
)
from agent_appdev.orchestrator import _ship_executor, make_spec, architect
from agent_appdev.pipeline import GateContext, GatePipeline
from agent_appdev.subagents import (
    ApiEndpoint,
    ApiContract,
    ContractDeclaration,
    detect_signature_drift,
    SubAgent,
)


# ---------------------------------------------------------------- L6 ----------

def test_unmapped_statement_satisfied_by_unrelated_gate():
    """L6 falsifier: SHIP passing must NOT satisfy a biometric criterion whose
    evidence never mentions biometrics. Gate-passed != requirement-proven."""
    crit = AcceptanceCriterion(
        id="AC-bio",
        statement="생체인증 로그인 지원",
        satisfied_by=(Gate.SHIP,),
        evidence_keywords=("biometric",),
    )
    evidence_by_gate = {Gate.SHIP: ("quality bar: first_entry", "quality bar: polish")}
    unmet = unsatisfied_acceptance((crit,), frozenset({Gate.SHIP}), evidence_by_gate)
    assert unmet, "SHIP evidence does not substantiate '생체인증' — criterion must be unsatisfied"
    assert "AC-bio" in unmet[0]


def test_substantiated_statement_is_satisfied():
    """L6 positive: when the satisfying gate's evidence DOES contain the keyword,
    the criterion is satisfied (the fix must not block real substantiation)."""
    crit = AcceptanceCriterion(
        id="AC-bio",
        statement="생체인증 로그인 지원",
        satisfied_by=(Gate.SHIP,),
        evidence_keywords=("biometric",),
    )
    evidence_by_gate = {Gate.SHIP: ("FaceID biometric login verified by UI test",)}
    unmet = unsatisfied_acceptance((crit,), frozenset({Gate.SHIP}), evidence_by_gate)
    assert unmet == (), "evidence substantiates the statement — must be satisfied"


def test_trace_requirements_respects_substantiation():
    """L6: render_plan's coverage trace must also reflect substantiation, not just
    gate-passed, so the displayed coverage agrees with the SHIP verdict."""
    crit = AcceptanceCriterion(
        id="AC-bio", statement="생체인증", satisfied_by=(Gate.SHIP,),
        evidence_keywords=("biometric",),
    )
    results = [GateResult(gate=Gate.SHIP, passed=True, evidence=("polish ok",))]
    rows = trace_requirements((crit,), results)
    assert rows[0].delivered is False, "unsubstantiated criterion must not be 'delivered'"


# ---------------------------------------------------------------- L5 ----------

def _ship_ctx():
    spec = make_spec("demo", intel_ref="i.json", narrative_ref="n.json")
    return GateContext(spec=spec)


def test_ship_fails_without_observation():
    """L5 falsifier: SHIP must fail when a quality bar has no observation — a
    static bar name is a claim, not observed evidence."""
    executor = _ship_executor(observations={"first_entry": "screenshot diff 0"})
    result = executor(_ship_ctx())
    assert not result.passed, "6 of 7 bars unobserved — SHIP must not pass"
    assert any("accessibility" in v for v in result.violations)


def test_ship_passes_with_full_observation():
    """L5 positive: SHIP passes when every bar carries a real observation."""
    from agent_appdev.config import SHIP_QUALITY_BARS
    obs = {bar: f"observed: {bar} scan ok" for bar in SHIP_QUALITY_BARS}
    executor = _ship_executor(observations=obs)
    result = executor(_ship_ctx())
    assert result.passed
    assert all("observed" in e for e in result.evidence)


def test_ship_stub_evidence_is_labelled_claimed():
    """L5: the stub (observations=None) may still pass for the demo spine, but its
    evidence must be HONESTLY labelled 'claimed/stub' — never masquerade as observed."""
    result = _ship_executor()(_ship_ctx())
    assert result.passed
    assert all("observed" not in e for e in result.evidence)
    assert any("claimed" in e or "stub" in e for e in result.evidence)


# ---------------------------------------------------------------- L4 ----------

def test_drift_catches_semantic_change():
    """L4 falsifier: same name/method/types but different MEANING (cents vs
    dollars) must be flagged as drift — type equality is not contract equality."""
    canonical = ApiContract(version="v1", endpoints=(
        ApiEndpoint("getBalance", "GET", "BalanceQuery", "Money",
                    semantics=("amount_unit:cents",)),
    ))
    decl = ContractDeclaration(
        subagent=SubAgent.BACKEND, role="producer",
        endpoints=(ApiEndpoint("getBalance", "GET", "BalanceQuery", "Money",
                               semantics=("amount_unit:dollars",)),),
    )
    drift = detect_signature_drift(canonical, [decl])
    assert drift, "cents->dollars is a breaking semantic drift the signature must catch"
    assert "getBalance" in drift[0]


def test_drift_silent_when_semantics_match():
    """L4 positive: identical semantics => no false drift (default empty stays compatible)."""
    canonical = ApiContract(version="v1", endpoints=(
        ApiEndpoint("getBalance", "GET", "BalanceQuery", "Money",
                    semantics=("amount_unit:cents",)),
    ))
    decl = ContractDeclaration(
        subagent=SubAgent.BACKEND, role="producer",
        endpoints=(ApiEndpoint("getBalance", "GET", "BalanceQuery", "Money",
                               semantics=("amount_unit:cents",)),),
    )
    assert detect_signature_drift(canonical, [decl]) == []
