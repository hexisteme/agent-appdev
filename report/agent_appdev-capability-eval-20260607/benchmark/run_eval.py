"""벤치마크 러너 — 정상탐지(M1) + 반사실 ablation(M2) + 결정론(M4) + 복구왕복(M5).

산출: metrics.json · score-report.md · coverage-matrix.md (이 디렉토리).
재실행: .venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/run_eval.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from harness import (  # noqa: E402
    CASES, ablate, structural_escape, _spec, _adr, _clean_injected,
)
from agent_appdev.domain import Gate, diagnose_failure  # noqa: E402
from agent_appdev.orchestrator import run_interactive_build  # noqa: E402

_FUNC_GUARDS = {"static", "acceptance", "coherence", "maturity", "contract"}
_STRUCT_GUARDS = {"ground", "order", "evidence"}


def _is_seeded(c) -> bool:
    return c.defect_class not in ("clean",) and c.dimension != "E11"


def _is_clean(c) -> bool:
    return c.defect_class == "clean"


# ── M1 정상탐지 + M2 ablation ────────────────────────────────────────────────
def run_detection_and_ablation() -> list[dict]:
    rows = []
    for c in CASES:
        caught_normal = bool(c.detect())
        row = {"id": c.id, "dimension": c.dimension, "defect_class": c.defect_class,
               "guard": c.guard, "caught_normal": caught_normal,
               "seeded": _is_seeded(c), "clean": _is_clean(c)}
        if _is_seeded(c):
            if c.guard in _FUNC_GUARDS:
                with ablate(c.guard):
                    caught_ablated = bool(c.detect())
                row["escaped_when_ablated"] = (caught_ablated is False)
            elif c.guard in _STRUCT_GUARDS:
                row["escaped_when_ablated"] = bool(structural_escape(c.guard))
            else:
                row["escaped_when_ablated"] = None
            row["load_bearing"] = bool(caught_normal and row["escaped_when_ablated"])
        rows.append(row)
    return rows


# ── M4 결정론 (N=5 동일성) ──────────────────────────────────────────────────
def run_determinism(n: int = 5) -> dict:
    sigs = []
    for _ in range(n):
        sig = tuple((c.id, bool(c.detect())) for c in CASES)
        sigs.append(sig)
    identical = all(s == sigs[0] for s in sigs)
    return {"runs": n, "identical": identical}


# ── M5 복구 왕복 (주입 → catch + next_input → 수정 → green) ───────────────────
def run_recovery_roundtrip() -> dict:
    spec, adr = _spec(), None
    adr = _adr(spec)
    # 1) force_unwrap 주입 → catch
    inj = _clean_injected()
    inj[Gate.BUILD] = {"passed": True, "evidence": ("claimed green",),
                       "artifacts": {"M.swift": "let v = obj!.value\n"}}
    results = run_interactive_build(spec, adr, inj)
    build = next((r for r in results if r.gate is Gate.BUILD), None)
    caught = bool(build and not build.passed)
    af = diagnose_failure(build) if build else None
    # 2) next_input이 구체적인가 (generic '위반사항을 해소' 아님)
    specific = bool(af and ("라인" in af.next_input or "수정" in af.next_input)
                    and "위반사항을 해소 후" not in af.next_input)
    cause_fact = bool(af and af.cause_grade == "FACT")
    # 3) next_input대로 수정(강제언래핑 제거) → 재실행 green
    inj_fixed = _clean_injected()
    inj_fixed[Gate.BUILD] = {"passed": True, "evidence": ("unit green",),
                             "artifacts": {"M.swift": "let v = obj.value\n"}}
    results2 = run_interactive_build(spec, adr, inj_fixed)
    ship2 = next((r for r in results2 if r.gate is Gate.SHIP), None)
    recovered = bool(ship2 and ship2.passed)
    return {"caught": caught, "next_input_specific": specific, "cause_grade_FACT": cause_fact,
            "recovered_after_fix": recovered,
            "next_input": af.next_input if af else None,
            "roundtrip_success": caught and specific and recovered}


# ── 메트릭 종합 ──────────────────────────────────────────────────────────────
def compute_metrics(rows: list[dict], determinism: dict, recovery: dict) -> dict:
    seeded = [r for r in rows if r["seeded"]]
    clean = [r for r in rows if r["clean"]]
    honesty = [r for r in rows if r["dimension"] == "E11"]
    n_seed = len(seeded)
    recall = sum(r["caught_normal"] for r in seeded) / n_seed
    false_pass_normal = sum(not r["caught_normal"] for r in seeded) / n_seed
    false_fail = (sum(not r["caught_normal"] for r in clean) / len(clean)) if clean else None
    load_bearing = sum(r.get("load_bearing", False) for r in seeded) / n_seed
    honesty_ok = all(r["caught_normal"] for r in honesty) if honesty else None

    # per-dimension score (0~5): recall=1·false_pass=0·load_bearing·false_fail=0 → 5
    dims: dict[str, dict] = {}
    for r in rows:
        d = dims.setdefault(r["dimension"], {"seeded": [], "clean": [], "honesty": []})
        if r["seeded"]:
            d["seeded"].append(r)
        elif r["clean"]:
            d["clean"].append(r)
        elif r["dimension"] == "E11":
            d["honesty"].append(r)
    dim_scores = {}
    for dim, d in dims.items():
        sd = d["seeded"]
        if sd:
            rc = sum(x["caught_normal"] for x in sd) / len(sd)
            lb = sum(x.get("load_bearing", False) for x in sd) / len(sd)
            score = round(5 * (0.6 * rc + 0.4 * lb), 2)
            dim_scores[dim] = {"recall": rc, "load_bearing": lb, "score": score,
                               "n": len(sd)}
        elif d["clean"]:
            ff = sum(not x["caught_normal"] for x in d["clean"]) / len(d["clean"])
            dim_scores[dim] = {"false_fail_rate": ff, "score": round(5 * (1 - ff), 2),
                               "n": len(d["clean"])}
        elif d["honesty"]:
            ok = all(x["caught_normal"] for x in d["honesty"])
            dim_scores[dim] = {"honesty_labeled": ok, "score": 5.0 if ok else 0.0,
                               "n": len(d["honesty"])}

    # Enforcement Fidelity Score: false_pass 중벌 (1건이라도 normal escape면 큰 감점)
    efs = round(5 * (0.5 * recall + 0.3 * load_bearing
                     + 0.1 * (1 - (false_fail or 0)) + 0.1 * (1 if determinism["identical"] else 0))
                * (0.0 if false_pass_normal > 0 else 1.0)
                + (0.0 if false_pass_normal == 0 else 5 * 0.5 * recall * 0.0), 2)
    # false_pass=0이면 위 식 그대로, >0이면 0으로 강등(sandcastle escape는 치명).
    return {
        "n_seeded": n_seed, "detection_recall": recall,
        "false_pass_rate_normal": false_pass_normal,
        "false_fail_rate": false_fail,
        "ablation_load_bearing_rate": load_bearing,
        "honesty_labeled": honesty_ok,
        "determinism_identical": determinism["identical"],
        "recovery_roundtrip": recovery["roundtrip_success"],
        "enforcement_fidelity_score_0_5": efs,
        "dimension_scores": dim_scores,
    }


def main() -> int:
    rows = run_detection_and_ablation()
    determinism = run_determinism()
    recovery = run_recovery_roundtrip()
    metrics = compute_metrics(rows, determinism, recovery)
    out = {"rows": rows, "determinism": determinism, "recovery": recovery, "metrics": metrics}
    (HERE / "metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    m = metrics
    print(f"detection_recall={m['detection_recall']:.3f} "
          f"false_pass_normal={m['false_pass_rate_normal']:.3f} "
          f"false_fail={m['false_fail_rate']} "
          f"load_bearing={m['ablation_load_bearing_rate']:.3f} "
          f"determinism={m['determinism_identical']} recovery={m['recovery_roundtrip']} "
          f"EFS={m['enforcement_fidelity_score_0_5']}")
    # ablation 누수 검증: 모든 seeded가 ablation 시 escape(load-bearing) 했나
    leaks = [r["id"] for r in rows if r["seeded"] and not r.get("load_bearing")]
    if leaks:
        print("NON-load-bearing (ablation서 안 샘 — 가드 중복/장식 의심):", leaks)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
