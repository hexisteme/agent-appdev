"""Self-review (2026-06-07) Round-1 regression guards.

Locks two confirmed defects found by the Q/A/V self-review so they stay fixed
(TEST subagent doctrine: every fixed bug gets a guarding test):

  D2: diagnose_failure's specific "fix the cited file:line" next_input must cover
      EVERY static pattern grade_failure_cause grades FACT — including the
      concurrency patterns offmain_actor / missing_await (previously dropped to
      the generic next_input despite being FACT-graded).
  D4: a code gate passing with NO scannable artifacts must say so out loud
      ("static check skipped: no artifacts") instead of silently masquerading as
      statically clean (anti-sandcastle honesty, mirrors replay/ship labelling).
"""

from agent_appdev.domain import (
    Gate, GateResult, diagnose_failure, grade_failure_cause, _STATIC_PATTERNS,
)
from agent_appdev.pipeline import GatePipeline
from agent_appdev.orchestrator import make_spec, architect, default_executors


def test_d2_concurrency_violation_gets_specific_next_input():
    for kind in ("offmain_actor", "missing_await"):
        r = GateResult(gate=Gate.BUILD, passed=False, evidence=("scan ran",),
                       violations=(f"[{kind}] V.swift:10  foo()",))
        af = diagnose_failure(r)
        assert grade_failure_cause(r) == "FACT", kind
        # specific guidance, not the generic "위반사항을 해소 후 재실행"
        assert "라인" in af.next_input or "수정" in af.next_input, (kind, af.next_input)
        assert "위반사항을 해소 후" not in af.next_input, kind


def test_d2_branch_covers_all_static_patterns():
    # the diagnose_failure static-pattern branch must not be narrower than the set
    # grade_failure_cause uses to assign FACT.
    for pat in _STATIC_PATTERNS:
        r = GateResult(gate=Gate.BUILD, passed=False, evidence=("scan ran",),
                       violations=(f"[{pat}] F.swift:1  x",))
        af = diagnose_failure(r)
        assert "라인" in af.next_input or "수정" in af.next_input, pat


def test_d4_codegate_pass_without_artifacts_is_loud():
    # The deterministic stub spine passes BUILD with no artifacts; the skip of the
    # static scan must be visible, not silent.
    spec = make_spec("가계부", intel_ref="i", narrative_ref="n")
    adr = architect(spec)
    pipeline = GatePipeline(spec)  # no artifacts injected
    results = pipeline.run_pipeline(default_executors(spec, adr))
    build = next(r for r in results if r.gate is Gate.BUILD)
    assert build.passed  # spine still green (status unchanged)
    assert "claimed, not scanned" in build.notes


def test_d4_does_not_fire_for_non_code_gate():
    spec = make_spec("가계부", intel_ref="i", narrative_ref="n")
    adr = architect(spec)
    pipeline = GatePipeline(spec)
    results = pipeline.run_pipeline(default_executors(spec, adr))
    brief = next(r for r in results if r.gate is Gate.BRIEF)
    assert "static check skipped" not in brief.notes
