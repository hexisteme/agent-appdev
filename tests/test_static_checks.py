"""금지패턴 정적검사 검출 + 게이트 강등 (BUILD_PROMPT §3 G4, §8)."""

from agent_appdev.domain import BuildSpec, Gate, GateResult
from agent_appdev.pipeline import GatePipeline
from agent_appdev.static_checks import scan_files, scan_text


def test_detects_force_unwrap():
    v = scan_text("let name = user.profile!.displayName\n", file="V.swift")
    assert any(x.kind == "force_unwrap" for x in v)


def test_force_unwrap_ignores_not_equal_and_logical_not():
    v = scan_text("if a != b && !flag { return }\n", file="V.swift")
    assert not any(x.kind == "force_unwrap" for x in v)


def test_detects_debug_print():
    v = scan_text('print("debug here")\n', file="x.py")
    assert any(x.kind == "debug_print" for x in v)


def test_comment_not_flagged():
    v = scan_text('// print("old") and value!\n', file="V.swift")
    assert v == []


def test_detects_hardcoded_secret_assignment():
    v = scan_text('let apiKey = "abcd1234secretvalue"\n', file="C.swift")
    assert any(x.kind == "hardcoded_secret" for x in v)


def test_placeholder_secret_not_flagged():
    v = scan_text('api_key = "YOUR_KEY_HERE"\n', file="c.py")
    assert not any(x.kind == "hardcoded_secret" for x in v)


def test_detects_token_format_secret():
    v = scan_text('header = "ghp_0123456789abcdefghijABCDEF"\n', file="c.py")
    assert any(x.kind == "hardcoded_secret" for x in v)


def test_detects_offmain_ui():
    src = "DispatchQueue.global().async { self.label = text }\n"
    v = scan_text(src, file="V.swift")
    assert any(x.kind == "offmain_ui" for x in v)


def test_scan_files_aggregates_with_cites():
    files = {
        "A.swift": "let x = y!\n",
        "b.py": 'print("x")\n',
    }
    findings = scan_files(files)
    cites = {f.file for f in findings}
    assert cites == {"A.swift", "b.py"}


def test_pipeline_demotes_build_with_forbidden_pattern():
    """A BUILD gate that 'passes' but produced banned code is forced to failed."""
    spec = BuildSpec(product="앱", intel_ref="i", narrative_ref="n", success_criteria="s")
    pipe = GatePipeline(spec)
    # advance to BUILD
    for g in (Gate.BRIEF, Gate.ARCHITECT, Gate.DATA, Gate.CONTRACT):
        pipe.run_gate(g, lambda ctx, gg=g: GateResult(gate=gg, passed=True, evidence=("ok",)))
    pipe.ctx.artifacts = {"Bad.swift": "let v = obj!.value\n"}
    result = pipe.run_gate(
        Gate.BUILD,
        lambda ctx: GateResult(gate=Gate.BUILD, passed=True, evidence=("unit green",)),
    )
    assert result.passed is False
    assert any("force_unwrap" in v for v in result.violations)
