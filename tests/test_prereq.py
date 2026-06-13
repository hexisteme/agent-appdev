"""선행 의존 강제: intel/narrative ref 없으면 G0 진입 거부 (BUILD_PROMPT §3 G1, §8)."""

import pytest

from agent_appdev.domain import BuildSpec


def _spec(**over):
    base = dict(
        product="가계부 앱",
        intel_ref="results/council-intel-1.json",
        narrative_ref="results/council-narrative-1.json",
        success_criteria="ships all 7 gates",
    )
    base.update(over)
    return BuildSpec(**base)


def test_valid_spec_constructs():
    spec = _spec()
    assert spec.product == "가계부 앱"
    assert spec.constraints == ()  # list normalised to tuple


def test_empty_intel_ref_refused():
    with pytest.raises(ValueError, match="intel_ref"):
        _spec(intel_ref="")


def test_whitespace_intel_ref_refused():
    with pytest.raises(ValueError, match="intel_ref"):
        _spec(intel_ref="   ")


def test_empty_narrative_ref_refused():
    with pytest.raises(ValueError, match="narrative_ref"):
        _spec(narrative_ref="")


def test_empty_success_criteria_refused():
    with pytest.raises(ValueError, match="success_criteria"):
        _spec(success_criteria="")


def test_constraints_list_normalised_to_tuple():
    spec = _spec(constraints=["BYOK", "온디바이스"])
    assert spec.constraints == ("BYOK", "온디바이스")
