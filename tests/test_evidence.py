"""증거 강제: 증거 없는 GateResult.passed=True 차단 (BUILD_PROMPT §3 G3, §8)."""

import pytest

from agent_appdev.domain import ADR, Gate, GateResult


def test_passed_without_evidence_raises():
    with pytest.raises(ValueError, match="evidence"):
        GateResult(gate=Gate.BUILD, passed=True, evidence=())


def test_passed_with_evidence_ok():
    r = GateResult(gate=Gate.BUILD, passed=True, evidence=("unit tests green: 42/42",))
    assert r.passed
    assert r.evidence == ("unit tests green: 42/42",)


def test_failed_without_evidence_ok():
    # A failure needs no evidence — only a *pass* must be backed.
    r = GateResult(gate=Gate.BUILD, passed=False)
    assert not r.passed


def test_evidence_list_normalised_to_tuple():
    r = GateResult(gate=Gate.DATA, passed=True, evidence=["schema test ok"])
    assert isinstance(r.evidence, tuple)


def test_adr_requires_decision_and_rationale():
    with pytest.raises(ValueError):
        ADR(decision="", rationale="why")
    with pytest.raises(ValueError):
        ADR(decision="x", rationale="")
    adr = ADR(decision="use SwiftData", rationale="iOS17+ native, mature")
    assert adr.council_ref is None
