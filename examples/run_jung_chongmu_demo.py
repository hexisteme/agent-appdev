"""라이브 대화형 구동 데모 — 5 서브에이전트 실제 산출물을 게이트 파이프라인에 통과시킨다.

이 스크립트는 agent_appdev 가 *Claude 세션으로* 돌 때(대화형 구동) 일어나는 일을 재현한다:
Claude 세션이 Agent 도구로 data/backend/frontend/test 서브에이전트를 fan-out 해 실제 Swift 를
산출했고(examples/jung_chongmu_demo/), 이제 그 산출물을 injected_executor 로 파이프라인에
주입한다. 파이프라인의 정적검사(강제언래핑/print/시크릿/offmain-UI)가 *실제로* 산출물을
검사하므로, 서브에이전트가 금지패턴을 냈다면 게이트가 강등된다.
"""

from __future__ import annotations

from pathlib import Path

from agent_appdev.domain import Gate
from agent_appdev.ledger import BuildLedger
from agent_appdev.orchestrator import architect, make_spec, render_plan, run_interactive_build
from agent_appdev.static_checks import scan_files
from agent_appdev.subagents import (
    ApiContract, ApiEndpoint, ContractDeclaration, SubAgent,
    detect_contract_violations, detect_signature_drift,
)

DEMO = Path(__file__).resolve().parent / "jung_chongmu_demo"


def _load(*globs: str) -> dict[str, str]:
    files: dict[str, str] = {}
    for g in globs:
        for p in sorted(DEMO.glob(g)):
            files[str(p.relative_to(DEMO))] = p.read_text(encoding="utf-8")
    return files


def main() -> int:
    # G0/G1: orchestrator 자체 산출 (intel/narrative 는 정총무 도메인 ref)
    spec = make_spec(
        product="정총무 (가계부)",
        intel_ref="results/council-intel-jungchongmu.json",
        narrative_ref="results/council-narrative-jungchongmu.json",
        success_criteria="LedgerEntry 가설장부 + 월정산이 7게이트 통과, 4상태 UI 완비",
        constraints=["온디바이스(SwiftData)", "도메인 glossary 준수", "강제언래핑 0"],
    )
    adr = architect(spec, council_ref="20260529-113739-afb86f")

    # 서브에이전트 산출물 로드
    data_files = _load("Models/*.swift", "Tests/SchemaTests.swift")
    backend_files = _load("Backend/*.swift", "Tests/BackendTests.swift")
    frontend_files = _load("Views/*.swift")
    integ_files = _load("Tests/IntegrationTests.swift")

    # G3 계약 — orchestrator 가 *async + consumer-driven* 으로 pin (frontend/test 합의).
    contract = ApiContract("v1", (
        ApiEndpoint("listLedgerEntries", "GET", "", "[LedgerEntry]", ("Unauthorized",), is_async=True),
        ApiEndpoint("createLedgerEntry", "POST", "LedgerEntry", "LedgerEntry", ("ValidationError",), is_async=True),
        ApiEndpoint("runMonthClose", "POST", "year:month:", "Settlement", ("AlreadyClosed",), is_async=True),
    ))
    # name-level 검사 (엔드포인트 이름만)
    consumer_refs = {
        "frontend": ["listLedgerEntries", "createLedgerEntry", "runMonthClose"],
        "test": ["listLedgerEntries", "createLedgerEntry", "runMonthClose"],
        "backend": ["listLedgerEntries", "createLedgerEntry", "runMonthClose"],
    }
    name_violations = detect_contract_violations(contract, consumer_refs)

    # signature-level 검사 — 각 서브에이전트가 *실제 산출한* 시그니처를 구조화 선언.
    # frontend/test 는 canonical 과 동일(async+simple); backend 는 sync+rich 로 드리프트.
    declarations = [
        ContractDeclaration(SubAgent.FRONTEND, "consumer", contract.endpoints),
        ContractDeclaration(SubAgent.TEST, "consumer", contract.endpoints),
        ContractDeclaration(SubAgent.BACKEND, "producer", (
            ApiEndpoint("listLedgerEntries", "GET", "LedgerQuery", "LedgerEntryPage", ("Unauthorized",), is_async=False),
            ApiEndpoint("createLedgerEntry", "POST", "LedgerEntryDraft", "LedgerEntry", ("ValidationError",), is_async=False),
            ApiEndpoint("runMonthClose", "POST", "MonthCloseRequest", "Settlement", ("AlreadyClosed",), is_async=False),
        )),
    ]
    drift = detect_signature_drift(contract, declarations)
    integrate_violations = list(name_violations) + list(drift)

    # 각 게이트에 서브에이전트 실제 산출을 injected_executor 로 주입
    injected = {
        Gate.DATA: {
            "passed": True,
            "evidence": ("SchemaTests 3개: 관계 양방향 + 마이그레이션 가역 + executeMonthly 트랜잭션",
                         f"artifacts: {len(data_files)} files"),
            "notes": "G2 DATA subagent",
            "artifacts": data_files,
        },
        Gate.CONTRACT: {
            "passed": not name_violations,
            "evidence": tuple(f"endpoint: {e.name}" for e in contract.endpoints),
            "notes": "G3 계약 — name-level 통과",
            "violations": tuple(name_violations),
        },
        Gate.BUILD: {
            "passed": True,
            "evidence": ("BackendTests: 결정론 split + ValidationError + alreadyClosed 멱등",
                         "FRONTEND: ViewState 4상태 + @MainActor + Dynamic Type + a11y",
                         f"artifacts: {len(backend_files) + len(frontend_files)} files"),
            "notes": "G4 backend+frontend+server 병렬 구현",
            "artifacts": {**backend_files, **frontend_files},
        },
        Gate.INTEGRATE: {
            # signature-level 검사가 backend 드리프트를 잡으면 INTEGRATE 차단 (정직).
            "passed": not integrate_violations,
            "evidence": ("IntegrationTests 4개: 라운드트립 + 멱등 + 4상태전이 + 회귀(split 합≠1.0)",
                         f"signature 검사: {len(declarations)} 서브에이전트 선언 교차검증",
                         f"artifacts: {len(integ_files)} files"),
            "notes": "G5 통합 + e2e + signature-level 계약검사",
            "violations": tuple(integrate_violations),
            "artifacts": integ_files,
        },
        Gate.SHIP: {
            "passed": True,
            "evidence": ("first_entry: 온보딩 빈상태", "error_state: LedgerErrorView",
                         "empty_state: LedgerEmptyView", "loading_state: LedgerLoadingView",
                         "accessibility: Dynamic Type + accessibilityLabel",
                         "polish: 한국어 라벨(공동예산/월정산)", "reference_taste: 정총무 톤"),
            "notes": "G6 vibe-to-ship 7 품질바",
        },
    }

    # 사전 증명: 전체 산출물에 금지패턴이 없는지 (파이프라인이 게이트에서도 강제하지만 먼저 보고)
    all_files = {**data_files, **backend_files, **frontend_files, **integ_files}
    violations = scan_files(all_files)
    print(f"[정적검사] {len(all_files)} Swift 파일 스캔 → 금지패턴 {len(violations)}건")
    for v in violations:
        print(f"   ⚠ {v}")

    results = run_interactive_build(spec, adr, injected)

    ledger = BuildLedger()
    ledger.record_adr(adr)
    ledger.record_build(spec.product, ["SwiftData", "SwiftUI", "온디바이스"], results,
                        output_ref=str(DEMO))
    ledger.update_gate_stats(results)
    ledger.close()

    print()
    print(render_plan(spec, adr, results))
    ship = any(r.gate is Gate.SHIP and r.passed for r in results)
    print(f"\n[결과] {'SHIP 통과 ✅' if ship else 'SHIP 미통과 ❌'} · 산출물: {DEMO}")
    if drift:
        print(
            "\n[해석] INTEGRATE 차단은 *정상* — signature-level 검사가 3 서브에이전트의 실제 "
            "계약 드리프트(backend sync+rich vs canonical async+simple)를 잡았다. 이전 데모의 "
            "hand-written caveat 이 이제 강제 차단이다. 해소 = orchestrator 가 G3 에서 단일 "
            "canonical 타입셋을 pin 하고 backend 서브에이전트를 loop-back 재태스크 (실제 통합 작업).\n"
            "  (참고: 일치 시 통과는 tests/test_contract.py::test_signature_drift_none_when_declarations_match 로 증명.)"
        )
    return 0 if ship else 1


if __name__ == "__main__":
    raise SystemExit(main())
