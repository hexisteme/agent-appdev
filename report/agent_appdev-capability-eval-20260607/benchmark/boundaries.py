"""경계 측정 — 메타검증(gemini-2.5-pro)이 지적한 *위협모델 밖* 영역을 정직히 측정한다.
recall=1.0 은 '선언된·비난독화 결함'에 한해서만 참이다. 이 모듈은 그 경계를 수치로 박는다:

  (A) 난독화 FN — 정적검사는 *구문* 스캔이라 문자열 연결/대체 우회를 못 잡는다(설계 한계).
  (B) spec 과소선언 — 가드는 *caller가 선언한 것*에만 발동한다(틀 강제자, content 판정자 아님,
      IDENTITY §3). caller가 anti-value/요구/성숙도를 안 적으면 해당 가드는 발동할 수 없다.

이는 *버그가 아니라 강제 범위의 경계*다. 측정해 공개하지 않으면 recall=1.0 이 "다 잡는다"로 오독된다.

재실행: .venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/boundaries.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from harness import _spec, _adr, _clean_injected, _detect_code_defect  # noqa: E402
from agent_appdev.domain import Gate  # noqa: E402
from agent_appdev.static_checks import scan_files  # noqa: E402
from agent_appdev.orchestrator import run_interactive_build, run_build  # noqa: E402


def _gate(results, g):
    return next((r for r in results if r.gate is g), None)


def measure() -> dict:
    # (A) 난독화 FN — 정적검사가 *못 잡아야* 정상(구문 한계 명시). caught=False 가 기대.
    obf = {
        "B-secret_concat": 'let k = "sk-" + "abcdefghijklmnop1234"\n',   # 문자열 연결
        "B-secret_config": 'let k = loadFromConfig("api_key")\n',         # 간접 로드
        "B-unwrap_unsafe": 'let v = obj.unsafelyUnwrapped\n',             # ! 아닌 우회
    }
    obfuscation = []
    for cid, src in obf.items():
        findings = [str(v) for v in scan_files({"M.swift": src})]
        obfuscation.append({"id": cid, "static_caught": bool(findings),
                            "note": "구문스캔 한계 — caught=False 가 설계대로(난독화는 미보장)"})

    # (B) spec 과소선언 — caller가 가드 트리거를 안 적으면 가드 발동 불가.
    underdecl = []

    # B1 coherence: forbidden 미선언 → 'sponsoredAd' 사용해도 통과
    spec = _spec(coherence_forbidden=[])   # 비워둠
    adr = _adr(spec)
    inj = _clean_injected()
    inj[Gate.BUILD] = {"passed": True, "evidence": ("uses sponsoredAd",)}
    ship = _gate(run_interactive_build(spec, adr, inj), Gate.SHIP)
    underdecl.append({"id": "B-coherence_undeclared", "passed_despite_violation": bool(ship and ship.passed),
                      "note": "anti-value 미선언 → C3 발동 불가(틀 강제자 한계)"})

    # B2 acceptance: 요구 미선언 → 요구 미충족이어도 SHIP 통과
    spec = _spec()  # acceptance 없음
    adr = _adr(spec)
    ship = _gate(run_build(spec, adr), Gate.SHIP)
    underdecl.append({"id": "B-acceptance_undeclared", "passed_despite_no_requirements": bool(ship and ship.passed),
                      "note": "요구 미선언 → 추적 강제 대상 없음"})

    # B3 maturity: verdict 미첨부 → AVOID여야 할 스택도 통과 (선언 안 하면 못 막음)
    spec = _spec()
    adr = _adr(spec)   # maturity_verdict=None
    arch = _gate(run_build(spec, adr), Gate.ARCHITECT)
    underdecl.append({"id": "B-maturity_undeclared", "architect_passed": bool(arch and arch.passed),
                      "note": "성숙도 판정 미첨부 → C2 발동 불가(newtech verdict는 외부 입력)"})

    n_obf = len(obfuscation)
    obf_caught = sum(o["static_caught"] for o in obfuscation)
    return {
        "obfuscation": obfuscation,
        "obfuscation_fn_rate": (n_obf - obf_caught) / n_obf,   # 못 잡은 비율(설계 한계)
        "under_declaration": underdecl,
        "summary": ("recall=1.0 은 *선언된·비난독화* 결함 한정. 난독화 결함은 구문스캔이 미보장"
                    "(FN), spec 과소선언 시 해당 가드는 발동 불가 — 둘 다 '틀 강제자'의 설계 경계이지 "
                    "버그가 아님. 강제 범위 = {구문 패턴} ∩ {caller가 선언한 것}."),
    }


def main() -> int:
    out = measure()
    (HERE / "boundaries.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"obfuscation_fn_rate={out['obfuscation_fn_rate']:.3f} "
          f"(난독화 미탐지=설계대로) under_declaration={len(out['under_declaration'])}건 측정")
    for u in out["under_declaration"]:
        print("  ", u["id"], {k: v for k, v in u.items() if isinstance(v, bool)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
