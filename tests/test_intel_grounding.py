"""C1 — appdev × intel G0 auto-grounding (council 20260602, orthogonal expansion).

intel collects prior art with provenance (FACT / INFERENCE). Before C1, absorb
flattened claims to text and the build never gated on them — intel was a dead
summary string. C1 promotes intel's *FACT* claims into *unmapped* acceptance
criteria, so the L6 machinery forces the builder to consciously map each
established prior-art fact to the gate that addresses it (or waive it) before
SHIP. INFERENCE claims stay grounding-only — the build is never blocked on what
intel did not establish (RDU-021/023). Two orthogonal axes (intel collection ×
appdev gates) close into one loop through L6.
"""

from __future__ import annotations

from agent_appdev.bus import grade_claims
from agent_appdev.orchestrator import (
    architect,
    default_executors,
    ground_acceptance_from_intel,
    make_spec,
)
from agent_appdev.pipeline import GatePipeline
from agent_appdev.domain import Gate


# ------------------------------------------------------- provenance capture ---

def test_grade_claims_preserves_provenance():
    """absorb must keep the FACT/INFERENCE label, not just the text."""
    graded = grade_claims([
        {"text": "기존 가계부 앱은 영수증 OCR 을 제공한다", "provenance": "FACT"},
        {"text": "사용자는 위젯을 선호할 것이다", "provenance": "INFERENCE"},
        {"text": "", "provenance": "FACT"},  # empty text dropped
    ])
    assert len(graded) == 2
    assert graded[0] == {"text": "기존 가계부 앱은 영수증 OCR 을 제공한다", "provenance": "FACT"}
    assert graded[1]["provenance"] == "INFERENCE"


# ------------------------------------------------- FACT -> unmapped criterion -

def _intel(graded):
    return {"ref": "intel/x", "summary": "s", "claim_texts": [g["text"] for g in graded],
            "graded_claims": graded}


def test_only_fact_claims_become_criteria():
    """Provenance discipline: FACT -> criterion, INFERENCE -> ignored (not gated)."""
    intel = _intel([
        {"text": "경쟁 앱은 SwiftData 를 쓴다", "provenance": "FACT"},
        {"text": "다크모드가 인기일 것이다", "provenance": "INFERENCE"},
        {"text": "라벨 없는 주장", "provenance": ""},
    ])
    crits = ground_acceptance_from_intel(intel)
    assert len(crits) == 1, "only the FACT claim is gated"
    assert crits[0].statement.startswith("[prior-art]")
    assert "SwiftData" in crits[0].statement


def test_intel_facts_are_unmapped():
    """A surfaced prior-art FACT is unmapped (satisfied_by=()) so L6 forces a
    conscious mapping/waiver — agent_appdev does not invent the requirement."""
    crits = ground_acceptance_from_intel(_intel([
        {"text": "기존물 X", "provenance": "FACT"}]))
    assert crits[0].satisfied_by == ()


def test_empty_intel_yields_no_criteria():
    assert ground_acceptance_from_intel({}) == ()
    assert ground_acceptance_from_intel(None) == ()


# ------------------------------------------------------- make_spec wiring -----

def test_make_spec_seeds_intel_grounding():
    """Opt-in: passing intel_grounding appends the FACT criteria to acceptance."""
    spec = make_spec(
        "가계부", intel_ref="intel/x", narrative_ref="narr/y",
        intel_grounding=_intel([{"text": "경쟁앱 OCR", "provenance": "FACT"}]),
    )
    assert any(c.id == "intel-fact-1" for c in spec.acceptance)


def test_make_spec_without_intel_grounding_unchanged():
    """Backward-compat: default None adds nothing."""
    spec = make_spec("가계부", intel_ref="intel/x", narrative_ref="narr/y")
    assert spec.acceptance == ()


# --------------------------------------------- e2e: intel FACT gates SHIP ------

def _run_all(spec):
    adr = architect(spec)
    return GatePipeline(spec).run_pipeline(default_executors(spec, adr))


def test_ship_blocked_while_intel_fact_unaccounted():
    """The closed loop: an intel FACT seeded as an unmapped criterion blocks SHIP
    until the builder consciously accounts for it (or waives it)."""
    spec = make_spec(
        "가계부", intel_ref="intel/x", narrative_ref="narr/y",
        intel_grounding=_intel([{"text": "경쟁앱은 영수증 OCR 제공", "provenance": "FACT"}]),
    )
    ship = _run_all(spec)[-1]
    assert ship.gate is Gate.SHIP
    assert not ship.passed
    assert any("intel-fact-1" in v for v in ship.violations)


def test_ship_passes_when_intel_fact_mapped():
    """Waiver/account path: mapping the same prior-art fact to a passed gate (the
    builder asserts 'my build addresses this') lets SHIP pass — no longer silent."""
    from agent_appdev.domain import AcceptanceCriterion
    spec = make_spec(
        "가계부", intel_ref="intel/x", narrative_ref="narr/y",
        acceptance=[AcceptanceCriterion(
            id="intel-fact-1", statement="[prior-art] 경쟁앱 OCR 을 우리도 BUILD 에서 대응",
            satisfied_by=(Gate.BUILD,))],
    )
    ship = _run_all(spec)[-1]
    assert ship.passed, f"mapped prior-art fact must let SHIP pass: {ship.violations}"
