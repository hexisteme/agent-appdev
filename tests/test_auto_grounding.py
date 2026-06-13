"""Auto-grounding wiring — the interactive driver injects C1+C3 from absorbed
findings, and surfaces them in the subagent prompt (council 20260602 follow-on).

make_grounded_spec(absorbed) derives intel FACTs -> unmapped acceptance (C1) and
narrative anti-values -> coherence_forbidden (C3) automatically, so the hub /
interactive caller passes bus.absorb_prior_findings output and the grounding is
wired, not remembered. build_subagent_prompt then tells the driven subagent what
prior-art to account for and what anti-values to avoid — closing the loop from
collection (intel/narrative) through enforcement (L6/C3) to action (the subagent).
"""

from __future__ import annotations

from agent_appdev.domain import Gate
from agent_appdev.driving import build_subagent_prompt
from agent_appdev.orchestrator import (
    architect,
    coherence_forbidden_from_narrative,
    default_executors,
    make_grounded_spec,
)
from agent_appdev.pipeline import GatePipeline


def _absorbed():
    return {
        "intel": {"ref": "intel/x", "summary": "기존 가계부 앱 조사",
                  "graded_claims": [
                      {"text": "경쟁앱은 영수증 OCR 제공", "provenance": "FACT"},
                      {"text": "다크모드 인기 추정", "provenance": "INFERENCE"}]},
        "narrative": {"ref": "narr/y", "summary": "왜곡없는 가계 기록",
                      "graded_claims": [
                          {"text": "수기조작", "provenance": "FORBIDDEN"},
                          {"text": "정직한 정산", "provenance": "FACT"}]},
    }


def test_coherence_forbidden_reads_graded_claims_provenance():
    narr = {"graded_claims": [{"text": "수기조작", "provenance": "FORBIDDEN"},
                              {"text": "정상값", "provenance": "FACT"}]}
    assert coherence_forbidden_from_narrative(narr) == ("수기조작",)


def test_coherence_forbidden_merges_both_shapes():
    narr = {"forbidden": ["왜곡"],
            "graded_claims": [{"text": "수기조작", "provenance": "ANTI"}]}
    got = coherence_forbidden_from_narrative(narr)
    assert "왜곡" in got and "수기조작" in got


def test_make_grounded_spec_injects_c1_and_c3():
    spec = make_grounded_spec("가계부", "intel/x", "narr/y", _absorbed())
    # C1: only the intel FACT becomes an (unmapped) acceptance criterion
    intel_crits = [c for c in spec.acceptance if c.id.startswith("intel-fact-")]
    assert len(intel_crits) == 1
    assert "OCR" in intel_crits[0].statement and intel_crits[0].satisfied_by == ()
    # C3: only the FORBIDDEN narrative claim becomes a coherence anti-value
    assert spec.coherence_forbidden == ("수기조작",)


def test_make_grounded_spec_noop_without_findings():
    spec = make_grounded_spec("가계부", "intel/x", "narr/y", None)
    assert spec.acceptance == () and spec.coherence_forbidden == ()


def test_grounded_spec_blocks_ship_on_unaccounted_prior_art():
    """End-to-end: the auto-injected intel FACT gates SHIP until accounted for."""
    spec = make_grounded_spec("가계부", "intel/x", "narr/y", _absorbed())
    ship = GatePipeline(spec).run_pipeline(default_executors(spec, architect(spec)))[-1]
    assert ship.gate is Gate.SHIP and not ship.passed
    assert any("intel-fact-1" in v for v in ship.violations)


def test_prompt_surfaces_prior_art_and_anti_values():
    spec = make_grounded_spec("가계부", "intel/x", "narr/y", _absorbed())
    prompt = build_subagent_prompt(Gate.BUILD, spec, architect(spec))
    assert "선행연구" in prompt and "OCR" in prompt
    assert "anti-value" in prompt and "수기조작" in prompt


def test_prompt_omits_grounding_blocks_when_absent():
    spec = make_grounded_spec("가계부", "intel/x", "narr/y", None)
    prompt = build_subagent_prompt(Gate.BUILD, spec, architect(spec))
    assert "선행연구" not in prompt and "anti-value" not in prompt
