"""ActionableFailure: 실패에 {무엇이/왜/다음 입력}을 구조화 (Tier0 #3).

narrative 누수3 "실패의 막다른 길" 차단 — loud failure 가 *무엇이 막혔나*만 알리고
*다음에 무엇을 줘야 풀리나*를 안 주면 사용자는 재요청 루프에서 비용을 문다.
diagnose_failure 는 실패 GateResult 를 받아 위반 시그니처별로 actionable 한 next_input 을 만든다.
"""

from agent_appdev.domain import (
    AcceptanceCriterion,
    BuildSpec,
    Gate,
    GateResult,
    diagnose_failure,
)
from agent_appdev.orchestrator import architect, default_executors, make_spec, render_plan
from agent_appdev.pipeline import GatePipeline


def test_passed_result_has_no_diagnosis():
    r = GateResult(gate=Gate.BUILD, passed=True, evidence=("ok",))
    assert diagnose_failure(r) is None


def test_undefined_symbol_next_input_names_the_fix():
    r = GateResult(gate=Gate.BUILD, passed=False, evidence=("scan ran",),
                   violations=("[undefined_symbol] Backend.swift:3  LedgerStore.foo()",))
    af = diagnose_failure(r)
    assert af is not None
    assert af.gate is Gate.BUILD
    assert "선언" in af.next_input or "정의" in af.next_input  # declare/define the type


def test_contract_drift_next_input_pins_canonical():
    r = GateResult(gate=Gate.INTEGRATE, passed=False, evidence=("contract check ran",),
                   violations=("signature drift: createLedgerEntry async mismatch",))
    af = diagnose_failure(r)
    assert "canonical" in af.next_input or "loop-back" in af.next_input


def test_acceptance_unmapped_next_input_maps_criteria():
    r = GateResult(gate=Gate.SHIP, passed=False, evidence=("acceptance check ran",),
                   violations=("AC1: unmapped (no satisfied_by gate) — 월 정산",))
    af = diagnose_failure(r)
    assert "criterion" in af.next_input or "매핑" in af.next_input


def test_forbidden_pattern_next_input_points_to_lines():
    r = GateResult(gate=Gate.BUILD, passed=False, evidence=("static check ran",),
                   violations=("[force_unwrap] A.swift:9  let x = y!",))
    af = diagnose_failure(r)
    assert "라인" in af.next_input or "수정" in af.next_input


def test_empty_evidence_failure_hints_evidence():
    # 위반 없이 그냥 실패 (executor 가 passed=False 반환) → evidence/재실행 힌트.
    r = GateResult(gate=Gate.DATA, passed=False, notes="schema 미완성")
    af = diagnose_failure(r)
    assert af is not None
    assert af.why  # 사유가 비어있지 않음


def test_render_plan_surfaces_next_input_for_failed_gate():
    # 미선언 심볼 산출물로 BUILD 실패 → render 에 "다음 입력" 노출.
    spec = make_spec(
        "가계부", intel_ref="i", narrative_ref="n",
        acceptance=[AcceptanceCriterion(id="AC1", statement="월 정산", satisfied_by=())],
    )
    adr = architect(spec)
    pipeline = GatePipeline(spec)
    results = pipeline.run_pipeline(default_executors(spec, adr))
    text = render_plan(spec, adr, results)
    assert "다음 입력" in text
