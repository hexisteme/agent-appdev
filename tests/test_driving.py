"""대화형 구동 — subagent driving seam (single contract)."""

import pytest

from agent_appdev.domain import ADR, BuildSpec, Gate
from agent_appdev.driving import (
    build_subagent_prompt,
    injected_executor,
    require_agent_tool_executor,
)
from agent_appdev.pipeline import GatePipeline


def _spec():
    return BuildSpec(product="가계부 앱", intel_ref="i", narrative_ref="n",
                     success_criteria="s", constraints=("BYOK",))


def _adr():
    return ADR(decision="SwiftData 채택", rationale="iOS17+ native, mature")


def test_build_prompt_embeds_role_and_checklist():
    p = build_subagent_prompt(Gate.DATA, _spec(), _adr())
    assert "DATA subagent" in p
    assert "관계 누락 0" in p          # checklist present
    assert "evidence" in p             # evidence instruction present
    assert "가계부 앱" in p            # target embedded


def test_build_prompt_rejects_enforcement_only_gate():
    with pytest.raises(ValueError, match="enforcement-only"):
        build_subagent_prompt(Gate.SHIP, _spec(), _adr())


def test_injected_executor_feeds_real_result_into_pipeline():
    spec = _spec()
    pipe = GatePipeline(spec)
    pipe.run_gate(Gate.BRIEF, injected_executor(Gate.BRIEF, True, ("spec ok",)))
    pipe.run_gate(Gate.ARCHITECT, injected_executor(Gate.ARCHITECT, True, ("adr ok",)))
    r = pipe.run_gate(Gate.DATA, injected_executor(
        Gate.DATA, True, ("schema test: 12/12 green",), notes="data subagent"))
    assert r.passed
    assert "schema test: 12/12 green" in r.evidence


def test_injected_executor_artifacts_still_static_checked():
    """A subagent that returns 'passed' but ships forbidden code is demoted."""
    spec = _spec()
    pipe = GatePipeline(spec)
    for g in (Gate.BRIEF, Gate.ARCHITECT, Gate.DATA, Gate.CONTRACT):
        pipe.run_gate(g, injected_executor(g, True, (f"{g.name} ok",)))
    r = pipe.run_gate(Gate.BUILD, injected_executor(
        Gate.BUILD, True, ("unit green",), artifacts={"X.swift": "let v = o!.x\n"}))
    assert r.passed is False
    assert any("force_unwrap" in v for v in r.violations)


def test_require_agent_tool_executor_fails_loud_no_spawn():
    spec = _spec()
    pipe = GatePipeline(spec)
    pipe.run_gate(Gate.BRIEF, injected_executor(Gate.BRIEF, True, ("ok",)))
    with pytest.raises(RuntimeError, match="대화형 구동"):
        pipe.run_gate(Gate.ARCHITECT, require_agent_tool_executor(Gate.ARCHITECT))
