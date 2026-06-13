"""SymbolResolutionCheck: 선언 어디에도 없는 커스텀 타입 참조 차단 (Tier0 #2).

현 정적검사는 줄 단위라 "backend 가 LedgerStore.fetchPending() 호출하나 어느 파일도
LedgerStore 를 선언 안 함" 같은 *컴파일 직전 깨짐*을 0% 잡는다. corpus-level 로 선언
인덱스를 만들고, SDK allowlist 에도 선언셋에도 없는 PascalCase 타입 참조를 flag.

false-positive 가 green 을 막으므로(게이트 강등) 기존 검사보다 보수적: SDK 표준타입은
절대 flag 안 함(아래 FP 가드), 미선언 커스텀 타입만.
"""

from agent_appdev.domain import Gate, GateResult
from agent_appdev.pipeline import GatePipeline
from agent_appdev.static_checks import scan_files, scan_symbols


def test_undefined_custom_type_flagged():
    files = {
        "Backend.swift": "func load() { let s = LedgerStore.fetchPending() }",
        # LedgerStore 는 어느 파일에도 선언 없음.
    }
    findings = scan_symbols(files)
    assert any(v.kind == "undefined_symbol" and "LedgerStore" in v.snippet or
               "LedgerStore" in str(v) for v in findings), findings
    assert any("LedgerStore" in str(v) for v in findings)


def test_declared_type_not_flagged():
    files = {
        "Store.swift": "struct LedgerStore { static func fetchPending() -> [Int] { [] } }",
        "Backend.swift": "func load() { let s = LedgerStore.fetchPending() }",
    }
    assert scan_symbols(files) == []


def test_sdk_types_not_flagged():
    # FP 가드: 흔한 Swift/Foundation/SwiftUI/SwiftData 타입은 절대 flag 금지.
    files = {
        "View.swift": (
            "import SwiftUI\n"
            "struct HomeView: View {\n"
            "  @State var name: String = \"\"\n"
            "  @Environment(\\.modelContext) var ctx: ModelContext\n"
            "  var body: some View {\n"
            "    VStack { Text(name); Image(systemName: \"x\"); Button(\"go\") {} }\n"
            "  }\n"
            "}\n"
            "let d: Date = Date(); let u = URL(string: \"x\"); let arr: [Int] = []\n"
            "let dec = JSONDecoder(); let c = Color.red; let r: Result<Int, Error>? = nil\n"
        ),
    }
    findings = [v for v in scan_symbols(files) if v.kind == "undefined_symbol"]
    assert findings == [], f"SDK types must not be flagged: {findings}"


def test_generic_param_not_flagged():
    files = {"G.swift": "func wrap<T>(_ x: T) -> Box<T> { Box(x) }\nstruct Box<T> { init(_ v: T) {} }"}
    findings = [v for v in scan_symbols(files) if v.kind == "undefined_symbol"]
    assert findings == [], findings


def test_enum_case_member_not_flagged():
    # .SomeCase / obj.Member 는 타입 참조 아님 (leading dot/word).
    files = {"E.swift": "enum Phase { case start }\nlet p = Phase.start\nlet q: Phase = .start"}
    assert [v for v in scan_symbols(files) if v.kind == "undefined_symbol"] == []


def test_scan_files_includes_symbol_findings():
    # static access to an undefined type (init `Foo()` is intentionally NOT flagged —
    # it conflates with PascalCase function/macro calls; see _REF_PATTERNS).
    files = {"Backend.swift": "let s = LedgerStore.shared"}
    kinds = {v.kind for v in scan_files(files)}
    assert "undefined_symbol" in kinds


def test_pipeline_demotes_build_on_undefined_symbol():
    # 게이트가 미선언 심볼 참조 산출물을 통과시키지 못함 (anti-sandcastle).
    from agent_appdev.domain import BuildSpec

    spec = BuildSpec(product="앱", intel_ref="i", narrative_ref="n", success_criteria="x")
    pipeline = GatePipeline(spec)
    pipeline.ctx.artifacts = {"Backend.swift": "let s = LedgerStore.fetchPending()"}
    # G2 게이트순서: BUILD 의 predecessor(CONTRACT) 가 통과해야 진입 가능 — seed.
    pipeline.ctx.results[Gate.CONTRACT] = GateResult(
        gate=Gate.CONTRACT, passed=True, evidence=("contract ok",))

    def claims_pass(ctx):
        return GateResult(gate=Gate.BUILD, passed=True, evidence=("backend tests green",))

    result = pipeline.run_gate(Gate.BUILD, claims_pass)
    assert not result.passed
    assert any("LedgerStore" in v for v in result.violations)
