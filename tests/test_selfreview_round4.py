"""Self-review (2026-06-07) Round-4 regression guard (C2 maturity verdict).

D9: MaturityVerdict only checked non-empty, not membership in {ADOPT,TRIAL,HOLD,
AVOID}. A typo'd verdict ('AVOIDED'/'BLOCK'/'reject') made verdict_blocks_adoption
False → a newtech-rejected stack could be architected on (anti-sandcastle hole).
Now an unrecognised verdict fails LOUD; casing is normalised (tolerant).
"""

import pytest

from agent_appdev.domain import (
    MaturityVerdict, architect_maturity_violations, verdict_blocks_adoption,
)
from agent_appdev.orchestrator import architect, make_spec


def test_d9_unknown_verdict_raises_loud():
    for bad in ("AVOIDED", "BLOCK", "reject", "DO_NOT_ADOPT", "  "):
        with pytest.raises(ValueError):
            MaturityVerdict(verdict=bad)


def test_d9_casing_normalised_not_rejected():
    for ok in ("avoid", "Avoid", "AVOID ", " adopt"):
        mv = MaturityVerdict(verdict=ok)
        assert mv.verdict == ok.strip().upper()


def test_d9_lowercase_avoid_still_blocks_g1():
    # the bug class: an 'avoid' (any casing) must still block G1, not slip through
    mv = MaturityVerdict(verdict="avoid")
    assert verdict_blocks_adoption(mv.verdict)
    spec = make_spec("앱", "i/x", "n/y")
    adr = architect(spec, maturity_verdict=mv)
    assert architect_maturity_violations(adr)  # non-empty -> G1 blocked


def test_d9_canonical_verdicts_unaffected():
    for v in ("ADOPT", "TRIAL", "HOLD", "AVOID"):
        assert MaturityVerdict(verdict=v).verdict == v
