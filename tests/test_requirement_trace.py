"""RequirementTrace: 요구↔산출 대조 (Tier1 #6 의 워커-단독 코어).

narrative 누수1 "의도 변형 침묵" — 사용자가 ARCHITECT 에 넣은 요구가 게이트를 거치며
전달됐는지 SHIP 에서 대조가 없으면 "내가 요청한 게 이게 맞나" 확신 불가. trace_requirements
는 각 acceptance criterion 이 어느 통과 게이트로 전달됐는지(또는 미전달인지)를 산출 →
render_plan 의 "요구 추적" 섹션 + coverage%. (replay 무관 — 빌드환경 불필요.)
"""

from agent_appdev.domain import (
    AcceptanceCriterion,
    Gate,
    GateResult,
    requirement_coverage,
    trace_requirements,
)
from agent_appdev.orchestrator import architect, default_executors, make_spec, render_plan
from agent_appdev.pipeline import GatePipeline


def _passed(*gates):
    return [GateResult(gate=g, passed=True, evidence=("ok",)) for g in gates]


def test_trace_marks_delivered_when_gates_passed():
    acc = (AcceptanceCriterion(id="AC1", statement="단위테스트", satisfied_by=(Gate.BUILD,)),)
    rows = trace_requirements(acc, _passed(Gate.BUILD))
    assert len(rows) == 1
    assert rows[0].delivered
    assert "BUILD" in rows[0].by_gates


def test_trace_marks_undelivered_when_gate_not_passed():
    acc = (AcceptanceCriterion(id="AC1", statement="통합", satisfied_by=(Gate.INTEGRATE,)),)
    rows = trace_requirements(acc, _passed(Gate.BUILD))  # INTEGRATE 미통과
    assert not rows[0].delivered


def test_trace_unmapped_is_undelivered():
    acc = (AcceptanceCriterion(id="AC1", statement="x", satisfied_by=()),)
    rows = trace_requirements(acc, _passed(Gate.SHIP))
    assert not rows[0].delivered
    assert rows[0].by_gates == ()


def test_coverage_ratio():
    acc = (
        AcceptanceCriterion(id="AC1", statement="a", satisfied_by=(Gate.BUILD,)),
        AcceptanceCriterion(id="AC2", statement="b", satisfied_by=(Gate.INTEGRATE,)),
    )
    cov = requirement_coverage(acc, _passed(Gate.BUILD))  # 1/2 전달
    assert cov == 0.5


def test_empty_acceptance_coverage_is_one():
    # 요구가 없으면 공백 — coverage 1.0 (전달할 게 없음), trace 비어있음.
    assert trace_requirements((), _passed(Gate.SHIP)) == ()
    assert requirement_coverage((), _passed(Gate.SHIP)) == 1.0


def test_render_plan_includes_requirement_trace():
    spec = make_spec(
        "가계부", intel_ref="i", narrative_ref="n",
        acceptance=[AcceptanceCriterion(id="AC1", statement="월 정산 동작", satisfied_by=(Gate.BUILD,))],
    )
    adr = architect(spec)
    results = GatePipeline(spec).run_pipeline(default_executors(spec, adr))
    text = render_plan(spec, adr, results)
    assert "요구 추적" in text
    assert "AC1" in text


def test_render_plan_no_trace_section_without_acceptance():
    spec = make_spec("가계부", intel_ref="i", narrative_ref="n")
    adr = architect(spec)
    results = GatePipeline(spec).run_pipeline(default_executors(spec, adr))
    assert "요구 추적" not in render_plan(spec, adr, results)
