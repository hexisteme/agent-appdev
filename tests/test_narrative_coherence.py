"""C3 — appdev × narrative: SHIP coherence as a *negative* gate (council 20260602).

L6 is the positive gate (the build must substantiate its acceptance criteria).
C3 is its orthogonal twin — the negative gate: the build must NOT contradict the
motto. narrative declares anti-values (what the product must never become — e.g.
motto '왜곡없는 사진' forbids 'AI생성'); if any forbidden token appears in the build's
evidence at SHIP, SHIP is demoted. Deterministic token check, opt-in via
coherence_forbidden (default empty => no change), distinct path from L5/L6/static.
"""

from __future__ import annotations

from agent_appdev.domain import Gate, narrative_coherence_violations
from agent_appdev.orchestrator import (
    architect,
    coherence_forbidden_from_narrative,
    default_executors,
    make_spec,
)
from agent_appdev.pipeline import GatePipeline


def test_coherence_violations_detects_forbidden_token():
    viol = narrative_coherence_violations(
        ("AI생성", "필터"), ["사진은 원본 그대로", "AI생성 보정이 적용됨"])
    assert viol and "AI생성" in viol[0]


def test_coherence_clean_when_no_forbidden_present():
    assert narrative_coherence_violations(("AI생성",), ["원본 사진만 저장"]) == ()


def test_coherence_clean_when_no_forbidden_declared():
    assert narrative_coherence_violations((), ["무엇이든"]) == ()


def test_buildspec_carries_coherence_forbidden():
    spec = make_spec("앱", "i/x", "n/y", coherence_forbidden=["AI생성"])
    assert spec.coherence_forbidden == ("AI생성",)


def test_coherence_forbidden_from_narrative():
    assert coherence_forbidden_from_narrative({"forbidden": ["AI생성", "왜곡"]}) == ("AI생성", "왜곡")
    assert coherence_forbidden_from_narrative({}) == ()
    assert coherence_forbidden_from_narrative(None) == ()


def _run_all(spec):
    return GatePipeline(spec).run_pipeline(default_executors(spec, architect(spec)))


def test_ship_blocked_when_evidence_contradicts_motto():
    """A forbidden token present in the build's evidence demotes SHIP."""
    spec = make_spec("앱", "i/x", "n/y", coherence_forbidden=["first_entry"])  # in SHIP stub bars
    ship = _run_all(spec)[-1]
    assert ship.gate is Gate.SHIP
    assert not ship.passed
    assert any("forbidden 'first_entry'" in v for v in ship.violations)


def test_ship_passes_when_no_contradiction():
    spec = make_spec("앱", "i/x", "n/y", coherence_forbidden=["나타나지않는토큰xyz"])
    assert _run_all(spec)[-1].passed


def test_ship_unaffected_without_coherence_forbidden():
    assert _run_all(make_spec("앱", "i/x", "n/y"))[-1].passed
