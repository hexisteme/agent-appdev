"""C2 — appdev × newtech: G1 ARCHITECT rests on a maturity verdict (council 20260602).

The ADR's rationale was a static string — it *claimed* curated-modernity but cited
no evidence the chosen stack is actually mature. C2 lets newtech's 5-gate adoption
verdict back the decision: an ADR can carry a MaturityVerdict, the rationale cites
it, and G1 REFUSES to architect on a stack newtech rated AVOID (no sandcastle on
hype). HOLD/TRIAL/ADOPT pass; absent verdict is a no-op seam (backward compatible),
mirroring council_ref. Orthogonal to B2 (falsifier/regret) — different ADR slots.
"""

from __future__ import annotations

from agent_appdev.domain import (
    ADR,
    Gate,
    MaturityVerdict,
    architect_maturity_violations,
    verdict_blocks_adoption,
)
from agent_appdev.orchestrator import architect, default_executors, make_spec
from agent_appdev.pipeline import GatePipeline


def test_verdict_blocks_adoption_only_on_avoid():
    assert verdict_blocks_adoption("AVOID")
    assert verdict_blocks_adoption("avoid")
    assert not verdict_blocks_adoption("ADOPT")
    assert not verdict_blocks_adoption("TRIAL")
    assert not verdict_blocks_adoption("HOLD")


def test_maturity_verdict_normalises_scores():
    mv = MaturityVerdict(verdict="TRIAL", gate_scores={"maturity": 0.6, "trajectory": 0.7})
    assert isinstance(mv.gate_scores, tuple)


def test_adr_carries_maturity_verdict():
    mv = MaturityVerdict(verdict="ADOPT", source_ref="newtech/swiftdata")
    adr = ADR(decision="d", rationale="r", maturity_verdict=mv)
    assert adr.maturity_verdict.verdict == "ADOPT"


def test_architect_weaves_verdict_into_rationale():
    spec = make_spec("앱", "intel/x", "narr/y")
    mv = MaturityVerdict(verdict="ADOPT", source_ref="newtech/swiftdata")
    adr = architect(spec, maturity_verdict=mv)
    assert "ADOPT" in adr.rationale
    assert adr.maturity_verdict is mv


def test_architect_violations_empty_without_verdict():
    """Backward-compat seam: no verdict => no maturity violation (G1 passes)."""
    assert architect_maturity_violations(ADR(decision="d", rationale="r")) == ()


def test_architect_violations_flag_avoid():
    mv = MaturityVerdict(verdict="AVOID", source_ref="newtech/hype")
    viol = architect_maturity_violations(ADR(decision="d", rationale="r", maturity_verdict=mv))
    assert viol and "AVOID" in viol[0]


def _run_g0_g1(spec, adr):
    return GatePipeline(spec).run_pipeline(
        default_executors(spec, adr), gates=[Gate.BRIEF, Gate.ARCHITECT])


def test_g1_demoted_when_stack_is_avoid():
    """The gate, not just the helper: G1 fails when the stack rests on AVOID tech."""
    spec = make_spec("앱", "intel/x", "narr/y")
    adr = architect(spec, maturity_verdict=MaturityVerdict(verdict="AVOID", source_ref="newtech/hype"))
    arch = _run_g0_g1(spec, adr)[-1]
    assert arch.gate is Gate.ARCHITECT
    assert not arch.passed
    assert any("AVOID" in v for v in arch.violations)


def test_g1_passes_on_adopt_and_without_verdict():
    spec = make_spec("앱", "intel/x", "narr/y")
    adr_adopt = architect(spec, maturity_verdict=MaturityVerdict(verdict="ADOPT", source_ref="newtech/ok"))
    assert _run_g0_g1(spec, adr_adopt)[-1].passed
    adr_bare = architect(spec)
    assert _run_g0_g1(spec, adr_bare)[-1].passed
