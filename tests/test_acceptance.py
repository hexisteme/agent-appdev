"""AcceptanceCriteriaGate: success_criteria 사문화 해소 — 요구↔게이트 폐루프.

요구사항(AcceptanceCriterion)이 spec 에 들어가면 SHIP 은 *모든* criterion 이
통과한 게이트의 evidence 에 매핑됐는지 검사한다. 미매핑(satisfied_by 비어있음)
또는 매핑된 게이트가 미통과면 SHIP 거부 — executor 가 무엇을 주장하든(anti-sandcastle).
(council 20260529 4주체 토론 Tier0 #1, 단독 ROI 최고.)
"""

import pytest

from agent_appdev.domain import (
    AcceptanceCriterion,
    BuildSpec,
    Gate,
    unsatisfied_acceptance,
)
from agent_appdev.orchestrator import architect, default_executors, make_spec
from agent_appdev.pipeline import GatePipeline


# --- AcceptanceCriterion 생성 검증 -------------------------------------------------

def test_criterion_requires_id_and_statement():
    with pytest.raises(ValueError):
        AcceptanceCriterion(id="", statement="x")
    with pytest.raises(ValueError):
        AcceptanceCriterion(id="AC1", statement="  ")
    c = AcceptanceCriterion(id="AC1", statement="월 정산이 동작", satisfied_by=(Gate.BUILD,))
    assert c.id == "AC1"
    assert c.satisfied_by == (Gate.BUILD,)


def test_criterion_satisfied_by_list_normalised_to_tuple():
    c = AcceptanceCriterion(id="AC1", statement="x", satisfied_by=[Gate.BUILD, Gate.INTEGRATE])
    assert isinstance(c.satisfied_by, tuple)


# --- 순수 판정 함수 unsatisfied_acceptance -----------------------------------------

def test_unmapped_criterion_is_unsatisfied():
    # satisfied_by 비어있음 = 미매핑 = 미충족.
    crit = (AcceptanceCriterion(id="AC1", statement="정산", satisfied_by=()),)
    unmet = unsatisfied_acceptance(crit, passed_gates=frozenset({Gate.BUILD, Gate.SHIP}))
    assert len(unmet) == 1
    assert "AC1" in unmet[0]


def test_criterion_with_unpassed_gate_is_unsatisfied():
    crit = (AcceptanceCriterion(id="AC1", statement="정산", satisfied_by=(Gate.INTEGRATE,)),)
    unmet = unsatisfied_acceptance(crit, passed_gates=frozenset({Gate.BUILD}))
    assert len(unmet) == 1
    assert "AC1" in unmet[0]


def test_all_criteria_satisfied_returns_empty():
    crit = (
        AcceptanceCriterion(id="AC1", statement="정산", satisfied_by=(Gate.BUILD,)),
        AcceptanceCriterion(id="AC2", statement="통합", satisfied_by=(Gate.BUILD, Gate.INTEGRATE)),
    )
    passed = frozenset({Gate.BUILD, Gate.INTEGRATE, Gate.SHIP})
    assert unsatisfied_acceptance(crit, passed) == ()


# --- 하위호환: acceptance 미지정 spec 은 영향 없음 --------------------------------

def test_buildspec_acceptance_defaults_empty():
    spec = make_spec("앱", intel_ref="intel/x", narrative_ref="narr/y")
    assert spec.acceptance == ()


# --- 파이프라인 e2e: SHIP 게이트가 acceptance 를 강제 ------------------------------

def _run_all(spec):
    adr = architect(spec)
    pipeline = GatePipeline(spec)
    return pipeline.run_pipeline(default_executors(spec, adr))


def test_ship_blocked_when_criterion_unmapped():
    spec = make_spec(
        "가계부", intel_ref="intel/x", narrative_ref="narr/y",
        acceptance=[AcceptanceCriterion(id="AC1", statement="월 정산 동작", satisfied_by=())],
    )
    results = _run_all(spec)
    ship = results[-1]
    assert ship.gate is Gate.SHIP
    assert not ship.passed
    assert any("AC1" in v for v in ship.violations)


def test_ship_passes_when_criteria_mapped_to_passed_gates():
    spec = make_spec(
        "가계부", intel_ref="intel/x", narrative_ref="narr/y",
        acceptance=[AcceptanceCriterion(id="AC1", statement="단위테스트 그린", satisfied_by=(Gate.BUILD,))],
    )
    results = _run_all(spec)
    ship = results[-1]
    assert ship.gate is Gate.SHIP
    assert ship.passed, f"SHIP should pass when criteria map to passed gates: {ship.violations}"


def test_ship_unaffected_when_no_acceptance():
    # acceptance 미지정이면 기존 동작 그대로 (SHIP 통과).
    spec = make_spec("가계부", intel_ref="intel/x", narrative_ref="narr/y")
    ship = _run_all(spec)[-1]
    assert ship.passed
