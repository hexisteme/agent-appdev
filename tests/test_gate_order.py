"""게이트 순서 강제: 앞 게이트 fail 시 다음 차단 (BUILD_PROMPT §3 G2, §8)."""

import pytest

from agent_appdev.domain import BuildSpec, Gate, GateResult
from agent_appdev.pipeline import GateBlockedError, GateContext, GatePipeline


def _spec():
    return BuildSpec(
        product="앱", intel_ref="i", narrative_ref="n",
        success_criteria="s",
    )


def _passing(gate):
    return lambda ctx: GateResult(gate=gate, passed=True, evidence=(f"{gate.name} ok",))


def _failing(gate):
    return lambda ctx: GateResult(gate=gate, passed=False, evidence=("ran",))


def test_predecessor_property():
    assert Gate.BRIEF.predecessor is None
    assert Gate.ARCHITECT.predecessor is Gate.BRIEF
    assert Gate.DATA.predecessor is Gate.ARCHITECT
    assert Gate.CONTRACT.predecessor is Gate.DATA
    assert Gate.SHIP.predecessor is Gate.INTEGRATE


def test_gate_blocked_when_predecessor_not_run():
    pipe = GatePipeline(_spec())
    with pytest.raises(GateBlockedError, match="ARCHITECT blocked"):
        pipe.run_gate(Gate.ARCHITECT, _passing(Gate.ARCHITECT))


def test_gate_blocked_when_predecessor_failed():
    pipe = GatePipeline(_spec())
    pipe.run_gate(Gate.BRIEF, _passing(Gate.BRIEF))
    pipe.run_gate(Gate.ARCHITECT, _failing(Gate.ARCHITECT))
    with pytest.raises(GateBlockedError, match="DATA blocked"):
        pipe.run_gate(Gate.DATA, _passing(Gate.DATA))


def test_pipeline_stops_at_first_failure():
    pipe = GatePipeline(_spec())
    execs = {g: _passing(g) for g in Gate}
    execs[Gate.DATA] = _failing(Gate.DATA)  # fails at DATA
    results = pipe.run_pipeline(execs)
    names = [r.gate.name for r in results]
    # ran BRIEF, ARCHITECT, DATA(fail) then stopped — CONTRACT onward locked.
    assert names == ["BRIEF", "ARCHITECT", "DATA"]
    assert results[-1].passed is False


def test_full_pipeline_all_pass():
    pipe = GatePipeline(_spec())
    execs = {g: _passing(g) for g in Gate}
    results = pipe.run_pipeline(execs)
    assert [r.gate for r in results] == list(Gate)
    assert all(r.passed for r in results)
