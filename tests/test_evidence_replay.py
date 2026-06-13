"""EvidenceReplayGate (seam + advisory) — Tier1 #5a TypecheckFloor.

evidence 가 문자열 주장일 뿐인 마지막 구멍을 닫는 *옵트인* 검증. 기본(미설정)은
ADVISORY: typecheck 안 돌리고 'unverified — no build env' 노트만, green 을 절대
막지 않는다. 허브가 ReplayConfig(toolchain/sdk/target)를 배선하면 그때만 실제
swiftc -typecheck 를 돌려 *진짜* 실패를 차단(허브가 환경 정합을 보증 → FP 아님).
"""

import shutil

import pytest

from agent_appdev.domain import BuildSpec, Gate, GateResult
from agent_appdev.pipeline import GatePipeline
from agent_appdev.replay import ReplayConfig, replay_typecheck

HAS_SWIFTC = shutil.which("swiftc") is not None
SWIFTC = shutil.which("swiftc") or "/usr/bin/swiftc"


# --- 기본 advisory: 설정 없으면 skip (절대 fail 아님) ------------------------------

def test_replay_skipped_when_no_config():
    rr = replay_typecheck({"A.swift": "struct X {}"}, None)
    assert rr.is_skip and not rr.ok


def test_replay_skipped_when_toolchain_missing():
    cfg = ReplayConfig(toolchain="/nonexistent/swiftc")
    rr = replay_typecheck({"A.swift": "struct X {}"}, cfg)
    assert rr.is_skip  # 없는 툴체인은 skip 이지 fail 이 아님 (FP 로 green 안 막음)


def test_replay_skipped_when_no_swift_artifacts():
    rr = replay_typecheck({"README.md": "# hi"}, ReplayConfig(toolchain=SWIFTC))
    assert rr.is_skip


# --- 파이프라인: 미설정 시 advisory, green 유지 -----------------------------------

def test_pipeline_advisory_does_not_block_without_build_env():
    spec = BuildSpec(product="앱", intel_ref="i", narrative_ref="n", success_criteria="x")
    pipeline = GatePipeline(spec)  # replay_config 미설정 = advisory
    pipeline.ctx.artifacts = {"Backend.swift": "struct Ledger { let n: Int }"}
    pipeline.ctx.results[Gate.CONTRACT] = GateResult(
        gate=Gate.CONTRACT, passed=True, evidence=("ok",))

    def claims_pass(ctx):
        return GateResult(gate=Gate.BUILD, passed=True, evidence=("backend tests green",))

    r = pipeline.run_gate(Gate.BUILD, claims_pass)
    assert r.passed  # advisory 는 green 을 막지 않음
    assert "unverified" in r.notes


# --- 허브 배선(enforcing): 실제 swiftc 필요 ---------------------------------------

@pytest.mark.skipif(not HAS_SWIFTC, reason="swiftc 미설치")
def test_replay_ok_on_valid_swift():
    cfg = ReplayConfig(toolchain=SWIFTC)  # 순수 Swift (SDK 불필요)
    files = {"Money.swift": "struct Money { let cents: Int\n  func dollars() -> Double { Double(cents) / 100.0 } }"}
    rr = replay_typecheck(files, cfg)
    assert rr.ok, rr


@pytest.mark.skipif(not HAS_SWIFTC, reason="swiftc 미설치")
def test_replay_failed_on_real_type_error():
    cfg = ReplayConfig(toolchain=SWIFTC)
    # 진짜 타입 에러: Int 를 String 반환 자리에.
    files = {"Bad.swift": "struct Money { let cents: Int\n  func label() -> String { return cents } }"}
    rr = replay_typecheck(files, cfg)
    assert rr.status == "failed"
    assert any("error" in e.lower() for e in rr.errors)


@pytest.mark.skipif(not HAS_SWIFTC, reason="swiftc 미설치")
def test_pipeline_blocks_when_configured_and_typecheck_fails():
    spec = BuildSpec(product="앱", intel_ref="i", narrative_ref="n", success_criteria="x")
    pipeline = GatePipeline(spec, replay_config=ReplayConfig(toolchain=SWIFTC))
    pipeline.ctx.artifacts = {"Bad.swift": "struct Money { let c: Int\n  func s() -> String { return c } }"}
    pipeline.ctx.results[Gate.CONTRACT] = GateResult(
        gate=Gate.CONTRACT, passed=True, evidence=("ok",))

    def claims_pass(ctx):
        return GateResult(gate=Gate.BUILD, passed=True, evidence=("backend tests green",))

    r = pipeline.run_gate(Gate.BUILD, claims_pass)
    assert not r.passed  # 허브가 환경 보증 → 진짜 typecheck 실패는 차단
    assert any("error" in v.lower() for v in r.violations)
