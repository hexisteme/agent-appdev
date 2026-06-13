"""M6 — 실 toolchain(swiftc) 구동. replay enforcing가 *정적 텍스트 스캔이 못 잡는*
실제 컴파일/타입 오류까지 잡는지(EvidenceReplayGate의 고유기여) 실측한다.

전제: swiftc 존재. SDK 미배선이라 Foundation-only(import 없는) Swift로 한정 — SwiftUI/SwiftData
타입검사는 coverage gap(별도 SDK 배선 필요)으로 공개.
재실행: .venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/real_drive.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

from agent_appdev.replay import ReplayConfig, replay_typecheck  # noqa: E402
from agent_appdev.static_checks import scan_files  # noqa: E402


def main() -> int:
    toolchain = shutil.which("swiftc")
    if not toolchain:
        out = {"toolchain": None, "coverage_gap": "swiftc 부재 — replay advisory skip, M6 미측정"}
        (HERE / "real_drive.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print("swiftc ABSENT — M6 coverage gap recorded")
        return 0

    cfg = ReplayConfig(toolchain=toolchain)
    clean = {"Good.swift": "let x: Int = 5\nfunc add(_ a: Int, _ b: Int) -> Int { a + b }\n"}
    # 정적 스캔으로는 잡히지 않는 실제 타입 오류 (Int = String 불일치)
    type_err = {"Bad.swift": 'let x: Int = "not an int"\n'}

    r_clean = replay_typecheck(clean, cfg)
    r_err = replay_typecheck(type_err, cfg)
    # 정적 스캔은 타입오류를 못 본다 (replay의 고유기여 증명)
    static_on_err = [str(v) for v in scan_files(type_err)]

    out = {
        "toolchain": toolchain,
        "clean_typecheck": {"status": r_clean.status, "ok": r_clean.ok, "reason": r_clean.reason},
        "type_error_typecheck": {"status": r_err.status, "ok": r_err.ok,
                                 "errors": list(r_err.errors)},
        "static_scan_on_type_error": static_on_err,  # 비어있어야 함 → replay만 잡음
        "replay_marginal_value": (r_clean.ok and r_err.status == "failed"
                                  and not static_on_err),
        "coverage_gap": "SwiftUI/SwiftData 타입검사는 SDK 배선 필요 — Foundation-only로 한정 측정",
    }
    (HERE / "real_drive.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"clean={r_clean.status} type_error={r_err.status} "
          f"static_on_error={len(static_on_err)} "
          f"replay_marginal_value={out['replay_marginal_value']}")
    if r_err.errors:
        print("  real swiftc error:", r_err.errors[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
