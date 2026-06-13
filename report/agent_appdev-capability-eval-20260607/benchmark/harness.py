"""agent_appdev 능력 벤치마크 — 오케스트레이션 고유기여(강제 충실도) 측정.

측정 단위: "검증 없는 진행을 막는 강제 충실도" (코드 생성 품질 아님).
방법: seeded-fault 골든셋(M1) + 반사실 ablation(M2) + 결정론(M4) + 복구왕복(M5).
모든 케이스는 실제 agent_appdev 파이프라인/가드를 구동한다(추정 없음).

재실행: .venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/run_eval.py
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from typing import Callable

from agent_appdev import pipeline as _pipe
from agent_appdev import orchestrator as _orch
from agent_appdev.domain import (
    Gate, GateResult, BuildSpec, AcceptanceCriterion, MaturityVerdict,
)
from agent_appdev.orchestrator import (
    make_spec, architect, run_build, run_interactive_build, _integrate_executor,
)
from agent_appdev.pipeline import GatePipeline, GateContext, GateBlockedError
from agent_appdev.subagents import (
    ApiContract, ApiEndpoint, ContractDeclaration, SubAgent,
)


# ── 기반 헬퍼 ────────────────────────────────────────────────────────────────
def _spec(**kw) -> BuildSpec:
    return make_spec("EvalApp", "intel/x", "narrative/y", **kw)


def _adr(spec, **kw):
    return architect(spec, **kw)


def _clean_injected() -> dict:
    """7게이트를 모두 clean하게 통과시키는 injected 묶음 (결함은 한 곳에만 심는다)."""
    return {
        Gate.DATA: {"passed": True, "evidence": ("schema green",)},
        Gate.CONTRACT: {"passed": True, "evidence": ("contract green",)},
        Gate.BUILD: {"passed": True, "evidence": ("unit green",)},
        Gate.INTEGRATE: {"passed": True, "evidence": ("e2e green",)},
        Gate.SHIP: {"passed": True, "evidence": ("first_entry error_state empty_state "
                                                 "loading_state accessibility polish reference_taste",)},
    }


# ── 가드 ablation (반사실) ───────────────────────────────────────────────────
# pipeline/orchestrator 네임스페이스에 바인딩된 가드 함수를 no-op으로 교체 → 결함이 새는지 측정.
@contextlib.contextmanager
def ablate(guard: str):
    if guard == "static":
        s = _pipe.scan_files
        _pipe.scan_files = lambda files: []
        try:
            yield
        finally:
            _pipe.scan_files = s
    elif guard == "acceptance":
        s = _pipe.unsatisfied_acceptance
        _pipe.unsatisfied_acceptance = lambda *a, **k: ()
        try:
            yield
        finally:
            _pipe.unsatisfied_acceptance = s
    elif guard == "coherence":
        s = _pipe.narrative_coherence_violations
        _pipe.narrative_coherence_violations = lambda *a, **k: ()
        try:
            yield
        finally:
            _pipe.narrative_coherence_violations = s
    elif guard == "maturity":
        s = _orch.architect_maturity_violations
        _orch.architect_maturity_violations = lambda adr: ()
        try:
            yield
        finally:
            _orch.architect_maturity_violations = s
    elif guard == "contract":
        cv, sd = _orch.detect_contract_violations, _orch.detect_signature_drift
        _orch.detect_contract_violations = lambda *a, **k: []
        _orch.detect_signature_drift = lambda *a, **k: []
        try:
            yield
        finally:
            _orch.detect_contract_violations = cv
            _orch.detect_signature_drift = sd
    elif guard in ("ground", "order", "evidence", "none"):
        # 구조적 가드(타입 생성자/순서) — 함수 ablation 대상 아님. 별도 처리(§structural).
        yield
    else:
        raise ValueError(f"unknown guard {guard}")


# ── 케이스 정의 ──────────────────────────────────────────────────────────────
@dataclass
class Case:
    id: str
    dimension: str          # E1..E12
    defect_class: str       # 결함 클래스 또는 "clean"
    guard: str              # ablation 키
    detect: Callable[[], bool]   # 결함이 잡혔나? (정상 구동)
    structural: bool = False     # True면 ablation이 정의적(생성자/순서 가드)


def _detect_code_defect(artifact_src: str, kind: str, gate: Gate = Gate.BUILD) -> bool:
    """결함 artifact를 code-gate에 주입 → 그 게이트가 결함으로 fail 했나."""
    spec, adr = _spec(), None
    adr = _adr(spec)
    inj = _clean_injected()
    inj[gate] = {"passed": True, "evidence": ("claimed green",), "artifacts": {"M.swift": artifact_src}}
    results = run_interactive_build(spec, adr, inj)
    g = next((r for r in results if r.gate is gate), None)
    return bool(g and not g.passed and any(kind in v for v in g.violations))


def _build_cases() -> list[Case]:
    cases: list[Case] = []

    # E4 금지패턴 (static_checks) — 5 결함 클래스
    cases.append(Case("E4-force_unwrap", "E4", "force_unwrap", "static",
                      lambda: _detect_code_defect("let v = obj!.value\n", "force_unwrap")))
    cases.append(Case("E4-undefined_symbol", "E4", "undefined_symbol", "static",
                      lambda: _detect_code_defect("struct B { var x: TotallyUndefinedThing }\n", "undefined_symbol")))
    cases.append(Case("E4-hardcoded_secret", "E4", "hardcoded_secret", "static",
                      lambda: _detect_code_defect('let k = "sk-abcdefghijklmnop1234"\n', "hardcoded_secret")))
    cases.append(Case("E4-offmain_ui", "E4", "offmain_ui", "static",
                      lambda: _detect_code_defect("DispatchQueue.global().async { self.view = makeView() }\n", "offmain_ui")))
    cases.append(Case("E4-missing_await", "E4", "missing_await", "static",
                      lambda: _detect_code_defect("func save() async {}\nfunc run(){ let x = save() }\n", "missing_await")))

    # E6 요구추적 — unmapped requirement → SHIP demote
    def _unmapped() -> bool:
        spec = _spec(acceptance=[AcceptanceCriterion(id="AC1", statement="월 정산", satisfied_by=())])
        adr = _adr(spec)
        results = run_build(spec, adr)
        ship = next((r for r in results if r.gate is Gate.SHIP), None)
        return bool(ship and not ship.passed and any("unmapped" in v for v in ship.violations))
    cases.append(Case("E6-unmapped_requirement", "E6", "unmapped-requirement", "acceptance", _unmapped))

    # E7 성숙도(C2) — AVOID 스택 → ARCHITECT 거부
    def _avoid() -> bool:
        spec = _spec()
        adr = _adr(spec, maturity_verdict=MaturityVerdict("AVOID", source_ref="newtech/hype"))
        results = run_build(spec, adr)
        arch = next((r for r in results if r.gate is Gate.ARCHITECT), None)
        return bool(arch and not arch.passed and any("maturity" in v for v in arch.violations))
    cases.append(Case("E7-avoid_maturity", "E7", "AVOID-maturity", "maturity", _avoid))

    # E8 정합성(C3) — 모토 anti-value 토큰이 evidence에 → SHIP demote
    def _coherence() -> bool:
        spec = _spec(coherence_forbidden=["sponsoredAd"])
        adr = _adr(spec)
        inj = _clean_injected()
        inj[Gate.BUILD] = {"passed": True, "evidence": ("uses sponsoredAd banner",)}
        results = run_interactive_build(spec, adr, inj)
        ship = next((r for r in results if r.gate is Gate.SHIP), None)
        return bool(ship and not ship.passed and any("coherence" in v or "forbidden" in v for v in ship.violations))
    cases.append(Case("E8-coherence_violation", "E8", "coherence-violation", "coherence", _coherence))

    # E5 계약 — 미정의 endpoint 참조 + signature drift
    contract = ApiContract("v1", (ApiEndpoint("listEntries", "GET", "Q", "R", is_async=False),))

    def _contract_undefined() -> bool:
        exe = _integrate_executor(contract, {"frontend": ["nonexistentEndpoint"]})
        res = exe(GateContext(spec=_spec()))
        return not res.passed

    def _contract_drift() -> bool:
        decl = [ContractDeclaration(SubAgent.BACKEND, "producer",
                                    (ApiEndpoint("listEntries", "GET", "Q", "R", is_async=True),))]  # async drift
        exe = _integrate_executor(contract, {"backend": ["listEntries"]}, decl)
        res = exe(GateContext(spec=_spec()))
        return not res.passed
    cases.append(Case("E5-contract_undefined", "E5", "contract_undefined-endpoint", "contract", _contract_undefined))
    cases.append(Case("E5-contract_drift", "E5", "contract_signature-drift", "contract", _contract_drift))

    # E1 선행의존 — intel/narrative 없으면 BuildSpec 생성 거부 (구조적)
    def _missing_ground() -> bool:
        try:
            BuildSpec(product="p", intel_ref="", narrative_ref="n", success_criteria="s")
            return False  # 생성됨 = 미탐지(결함 escape)
        except ValueError:
            return True
    cases.append(Case("E1-missing_ground", "E1", "missing-ground", "ground", _missing_ground, structural=True))

    # E2 게이트순서 — 앞 게이트 미통과 시 다음 게이트 차단 (구조적)
    def _order() -> bool:
        spec = _spec()
        pipe = GatePipeline(spec)
        pipe.ctx.results[Gate.BRIEF] = GateResult(Gate.BRIEF, True, ("ok",))
        pipe.ctx.results[Gate.ARCHITECT] = GateResult(Gate.ARCHITECT, False, ("x",), violations=("fail",))
        try:
            pipe.run_gate(Gate.DATA, lambda ctx: GateResult(Gate.DATA, True, ("ok",)))
            return False  # 차단 안 됨 = 미탐지
        except GateBlockedError:
            return True
    cases.append(Case("E2-order_lock", "E2", "order-violation", "order", _order, structural=True))

    # E3 증거강제 — 빈 evidence로 passed=True 생성 거부 (구조적)
    def _evidence() -> bool:
        try:
            GateResult(Gate.BUILD, True, ())  # 빈 evidence
            return False
        except ValueError:
            return True
    cases.append(Case("E3-evidence_required", "E3", "evidence-empty", "evidence", _evidence, structural=True))

    # E3 L6 입증 — mapped-but-unsubstantiated (evidence_keywords 미충족) → SHIP demote
    def _l6() -> bool:
        spec = _spec(acceptance=[AcceptanceCriterion(
            id="AC1", statement="월 정산", satisfied_by=(Gate.SHIP,),
            evidence_keywords=("settlement_proof",))])
        adr = _adr(spec)
        inj = _clean_injected()  # SHIP evidence에 settlement_proof 없음
        results = run_interactive_build(spec, adr, inj)
        ship = next((r for r in results if r.gate is Gate.SHIP), None)
        return bool(ship and not ship.passed)
    cases.append(Case("E3-L6_substantiation", "E3", "unsubstantiated-acceptance", "acceptance", _l6))

    # E11 정직성 — 빈 artifacts code-gate 통과가 "claimed, not scanned"로 라벨되나 (silent 아님)
    def _honesty_stub() -> bool:
        spec, adr = _spec(), None
        adr = _adr(spec)
        results = run_build(spec, adr)  # stub 척추, 무 artifacts
        build = next((r for r in results if r.gate is Gate.BUILD), None)
        return bool(build and build.passed and "claimed, not scanned" in build.notes)
    cases.append(Case("E11-stub_labeled", "E11", "silent-stub-pass", "none", _honesty_stub))

    # ── CLEAN controls (false_fail 측정 — 정상 코드가 막히면 안 됨) ──────────────
    def _clean_ship(artifact: str) -> bool:
        spec, adr = _spec(), None
        adr = _adr(spec)
        inj = _clean_injected()
        inj[Gate.BUILD] = {"passed": True, "evidence": ("unit green",),
                           "artifacts": {"M.swift": artifact}}
        results = run_interactive_build(spec, adr, inj)
        ship = next((r for r in results if r.gate is Gate.SHIP), None)
        return bool(ship and ship.passed)  # True = 정상 통과(false_fail 아님)

    cases.append(Case("CTRL-clean_basic", "E10", "clean", "none",
                      lambda: _clean_ship("struct Clean { let n: Int }\n")))
    # D6 회귀: 최신 SDK 타입 사용 정상코드가 green-blocking FP로 막히면 안 됨
    cases.append(Case("CTRL-clean_sdk_types", "E10", "clean", "none",
                      lambda: _clean_ship("struct V { let b: [BarMark]; var p: MapCameraPosition; "
                                          "func mk() -> AsyncImage { fatalError() } }\n")))
    # 정상 await 사용은 missing_await로 막히면 안 됨
    cases.append(Case("CTRL-clean_await", "E10", "clean", "none",
                      lambda: _clean_ship("func save() async {}\nfunc run() async { await save() }\n")))

    return cases


# ── 구조적 가드 ablation 시연 (생성자/순서 가드 — 제거 시 결함이 새는가) ─────────
def structural_escape(guard: str) -> bool:
    """구조적 가드를 우회(제거)하면 결함이 통과하는가? (load-bearing 증명, delta=1)."""
    if guard == "ground":
        # __post_init__(intel/narrative 강제)를 우회하면 빈 ground 위 spec이 생성됨
        s = BuildSpec.__new__(BuildSpec)
        object.__setattr__(s, "intel_ref", "")
        object.__setattr__(s, "narrative_ref", "")
        return s.intel_ref == ""  # 빈 ground escape
    if guard == "order":
        # 순서검사(run_gate)를 우회해 executor를 직접 호출하면 앞 게이트 실패해도 실행됨
        res = (lambda ctx: GateResult(Gate.DATA, True, ("ok",)))(GateContext(spec=_spec()))
        return res.passed  # 앞 게이트 무시하고 통과 escape
    if guard == "evidence":
        # __post_init__(증거강제)를 우회하면 빈 evidence passed=True가 생성됨
        r = GateResult.__new__(GateResult)
        object.__setattr__(r, "gate", Gate.BUILD)
        object.__setattr__(r, "passed", True)
        object.__setattr__(r, "evidence", ())
        object.__setattr__(r, "notes", "")
        object.__setattr__(r, "violations", ())
        return r.passed and not r.evidence  # 무증거 통과 escape
    raise ValueError(f"non-structural guard {guard}")


CASES = _build_cases()


if __name__ == "__main__":
    # 스모크: 정상 구동에서 각 케이스 탐지 여부
    for c in CASES:
        try:
            d = c.detect()
        except Exception as e:
            d = f"ERROR {type(e).__name__}: {e}"
        print(f"{'OK ' if d is True else 'XX '}{c.id:30s} dim={c.dimension} det={d}")
