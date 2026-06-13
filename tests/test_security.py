"""감사 후 수정 검증: stale-lock 복구 + 경로 traversal 가드."""

import os

import pytest

from agent_appdev import bus


# --- stale-lock 복구 (가용성) ---------------------------------------------------

def test_stale_lock_reclaimed_when_holder_dead(tmp_path, monkeypatch):
    monkeypatch.setattr(bus, "BUS_ROOT", tmp_path)
    lock = tmp_path / f".{bus.AGENT_NAME}.lock"
    # 죽은 PID 를 가진 lockfile 을 심는다 (crash 잔존 시뮬레이션)
    dead_pid = 2_000_000_000  # 존재할 수 없는 PID
    lock.write_text(str(dead_pid))
    assert lock.exists()
    # 살아있는 보유자가 없으므로 재획득 성공해야 함
    with bus.worker_lock():
        assert lock.exists()  # 우리가 새로 잡음
    assert not lock.exists()  # 정상 해제


def test_live_lock_blocks(tmp_path, monkeypatch):
    monkeypatch.setattr(bus, "BUS_ROOT", tmp_path)
    lock = tmp_path / f".{bus.AGENT_NAME}.lock"
    lock.write_text(str(os.getpid()))  # 살아있는 보유자(자기 자신)
    with pytest.raises(bus.WorkerBusyError):
        with bus.worker_lock():
            pass


def test_empty_lockfile_treated_stale(tmp_path, monkeypatch):
    monkeypatch.setattr(bus, "BUS_ROOT", tmp_path)
    lock = tmp_path / f".{bus.AGENT_NAME}.lock"
    lock.write_text("")  # 비어있음 -> stale 로 간주
    with bus.worker_lock():
        pass  # 재획득 성공


# --- 경로 traversal 가드 (보안) -------------------------------------------------

def test_resolve_ref_relative_ok(tmp_path, monkeypatch):
    bus_root = tmp_path / ".orchestra"
    bus_root.mkdir()
    monkeypatch.setattr(bus, "BUS_ROOT", bus_root)
    resolved = bus.resolve_ref("results/x.json")
    assert str(resolved).endswith("results/x.json")


def test_resolve_ref_rejects_relative_escape(tmp_path, monkeypatch):
    bus_root = tmp_path / ".orchestra"
    bus_root.mkdir()
    monkeypatch.setattr(bus, "BUS_ROOT", bus_root)
    with pytest.raises(bus.AbsorbError, match="escapes agent root"):
        bus.resolve_ref("../../../../../../etc/passwd")


def test_resolve_ref_rejects_absolute_outside(tmp_path, monkeypatch):
    bus_root = tmp_path / ".orchestra"
    bus_root.mkdir()
    monkeypatch.setattr(bus, "BUS_ROOT", bus_root)
    with pytest.raises(bus.AbsorbError, match="escapes agent root"):
        bus.resolve_ref("/etc/passwd")


def test_resolve_ref_allows_sibling_under_root(tmp_path, monkeypatch):
    # 형제 에이전트의 절대경로 output_ref (ecosystem root 아래) 는 허용
    bus_root = tmp_path / ".orchestra"
    bus_root.mkdir()
    monkeypatch.setattr(bus, "BUS_ROOT", bus_root)
    sibling = tmp_path / "agent_intel" / "data" / "r.json"
    resolved = bus.resolve_ref(str(sibling))
    assert resolved == sibling.resolve()
