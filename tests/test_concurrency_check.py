"""ConcurrencyContractCheck: Swift 6 동시성 위반 정적 검출 (Tier2→워커단독 재분류).

glossary-ios 의 SendableConformance/MainActorCallback 도메인을 게이트가 실제 강제.
#2 와 동일 FP-정밀도 규율: blocking 은 고정밀 위치만, false-positive 가 green 을 막지
않도록 보수적. 텍스트로 신뢰 불가한 패턴(Sendable 캡처)은 의도적으로 제외.

검출 2종:
- offmain_actor: @MainActor-격리 호출을 background-dispatch 컨텍스트에서 (같은 줄).
- missing_await: 같은 corpus 에 `func f(...) async` 선언이 있는데 호출부에 await 누락.
"""

from agent_appdev.domain import BuildSpec, Gate, GateResult
from agent_appdev.pipeline import GatePipeline
from agent_appdev.static_checks import scan_concurrency, scan_files


# --- offmain_actor: @MainActor 호출을 background 에서 ------------------------------

def test_mainactor_call_in_background_flagged():
    files = {"VM.swift": (
        "@MainActor func refreshUI() {}\n"
        "func work() { DispatchQueue.global().async { refreshUI() } }\n"
    )}
    kinds = {v.kind for v in scan_concurrency(files)}
    assert "offmain_actor" in kinds


def test_mainactor_call_on_main_not_flagged():
    files = {"VM.swift": (
        "@MainActor func refreshUI() {}\n"
        "@MainActor func work() { refreshUI() }\n"  # main 컨텍스트 — 정상
    )}
    assert [v for v in scan_concurrency(files) if v.kind == "offmain_actor"] == []


# --- missing_await: async 선언 있는데 호출에 await 없음 ----------------------------

def test_missing_await_on_local_async_flagged():
    files = {"Svc.swift": (
        "func fetchLedger() async -> Int { 0 }\n"
        "func run() async { let n = fetchLedger() }\n"  # await 누락
    )}
    findings = [v for v in scan_concurrency(files) if v.kind == "missing_await"]
    assert findings, findings
    assert any("fetchLedger" in str(v) for v in findings)


def test_awaited_async_not_flagged():
    files = {"Svc.swift": (
        "func fetchLedger() async -> Int { 0 }\n"
        "func run() async { let n = await fetchLedger() }\n"
    )}
    assert [v for v in scan_concurrency(files) if v.kind == "missing_await"] == []


def test_try_await_not_flagged():
    files = {"Svc.swift": (
        "func fetchLedger() async throws -> Int { 0 }\n"
        "func run() async throws { let n = try await fetchLedger() }\n"
    )}
    assert [v for v in scan_concurrency(files) if v.kind == "missing_await"] == []


def test_sync_function_call_not_flagged():
    # async 선언이 없는 함수 호출은 missing_await 대상 아님 (고정밀: corpus 선언 필요).
    files = {"Svc.swift": "func compute() -> Int { 0 }\nfunc run() { let n = compute() }"}
    assert [v for v in scan_concurrency(files) if v.kind == "missing_await"] == []


def test_async_declaration_line_itself_not_flagged():
    # 선언 줄(`func f() async {`)은 호출이 아니므로 flag 금지.
    files = {"Svc.swift": "func fetchLedger() async -> Int { 0 }\n"}
    assert scan_concurrency(files) == []


# --- 통합 + 파이프라인 ------------------------------------------------------------

def test_scan_files_includes_concurrency():
    files = {"Svc.swift": (
        "func fetchLedger() async -> Int { 0 }\n"
        "func run() async { let n = fetchLedger() }\n"
    )}
    assert "missing_await" in {v.kind for v in scan_files(files)}


def test_pipeline_demotes_on_concurrency_violation():
    spec = BuildSpec(product="앱", intel_ref="i", narrative_ref="n", success_criteria="x")
    pipeline = GatePipeline(spec)
    pipeline.ctx.artifacts = {"Svc.swift": (
        "func fetchLedger() async -> Int { 0 }\n"
        "func run() async { let n = fetchLedger() }\n"
    )}
    pipeline.ctx.results[Gate.CONTRACT] = GateResult(
        gate=Gate.CONTRACT, passed=True, evidence=("ok",))

    def claims_pass(ctx):
        return GateResult(gate=Gate.BUILD, passed=True, evidence=("green",))

    r = pipeline.run_gate(Gate.BUILD, claims_pass)
    assert not r.passed
    assert any("await" in v.lower() for v in r.violations)
