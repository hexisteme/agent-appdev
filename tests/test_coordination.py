"""연동 조율 권한 + 흡수 + health + 멱등성 (council 20260529-113739-afb86f).

Covers the newborn-agent fixes: actually absorbing prior-finding content (not
the path string), the reverse request channel, structured needs, idempotency,
and the health self-check.
"""

import json

import pytest

from agent_appdev import bus, cli, ledger as ledger_mod


@pytest.fixture
def isolated_bus(tmp_path, monkeypatch):
    bus_root = tmp_path / ".orchestra"
    for sub in ("results", "log", "registry", "tasks", "requests"):
        (bus_root / sub).mkdir(parents=True)
    monkeypatch.setattr(bus, "BUS_ROOT", bus_root)
    monkeypatch.setattr(bus, "RESULTS_DIR", bus_root / "results")
    monkeypatch.setattr(bus, "LOG_DIR", bus_root / "log")
    monkeypatch.setattr(bus, "REGISTRY_DIR", bus_root / "registry")
    monkeypatch.setattr(cli, "BuildLedger", lambda: ledger_mod.BuildLedger(tmp_path / "l.sqlite"))
    return bus_root


def _write_result_file(bus_root, name, summary, claims):
    p = bus_root / "results" / name
    p.write_text(json.dumps({
        "schema": "Result/v1", "summary": summary,
        "claims": [{"text": t, "provenance": "FACT", "evidence_ids": []} for t in claims],
    }), encoding="utf-8")
    return f"results/{name}"


def _task(bus_root, refs, task_id="council-appdev-2-bbbb"):
    task = {
        "task_id": task_id, "schema": "Task/v1", "from": "agent_council",
        "to": "agent_appdev", "goal": "가계부 앱 가설 장부",
        "context": {"prior_findings_refs": refs},
        "reply_to": str(bus_root / "results" / f"{task_id}.json"),
    }
    p = bus_root / "tasks" / "t.json"
    p.write_text(json.dumps(task), encoding="utf-8")
    return p, task


# --- absorption (defect #1) -----------------------------------------------------

def test_absorb_reads_actual_content(isolated_bus):
    iref = _write_result_file(isolated_bus, "council-intel-1.json",
                              "알파노트가 매매일지 점유", ["alphanote.io 출시"])
    nref = _write_result_file(isolated_bus, "council-narrative-1.json",
                              "규율 게이트 모토", ["일지 아닌 규율"])
    task = {"context": {"prior_findings_refs": [iref, nref]}}
    absorbed = bus.absorb_prior_findings(task)
    assert absorbed["intel"]["summary"] == "알파노트가 매매일지 점유"
    assert "alphanote.io 출시" in absorbed["intel"]["claim_texts"]
    assert absorbed["narrative"]["summary"] == "규율 게이트 모토"


def test_absorb_missing_ref_raises_loudly(isolated_bus):
    task = {"context": {"prior_findings_refs": ["results/council-intel-ghost.json"]}}
    with pytest.raises(bus.AbsorbError, match="cannot absorb"):
        bus.absorb_prior_findings(task)


# --- reverse request channel (council #1) --------------------------------------

def test_needs_from_missing_structure():
    needs = bus.needs_from_missing(["intel", "narrative"])
    froms = {n["from"] for n in needs}
    assert froms == {"agent_intel", "agent_narrative"}


def test_request_inputs_writes_envelope(isolated_bus):
    _, task = _task(isolated_bus, refs=[])
    needs = bus.needs_from_missing(["intel", "narrative"])
    out = bus.request_inputs(task, needs)
    env = json.loads(out.read_text())
    assert env["schema"] == "Request/v1"
    assert env["from"] == "agent_appdev"
    assert env["re_task_id"] == task["task_id"]
    assert len(env["needs"]) == 2


def test_cmd_run_missing_refs_signals_needs_and_request(isolated_bus):
    task_path, task = _task(isolated_bus, refs=[])

    class Args:
        task_file = str(task_path)

    msg = cli.cmd_run(Args())
    assert "[failed]" in msg
    result = json.loads((isolated_bus / "results" / f"{task['task_id']}.json").read_text())
    assert result["status"] == "failed"
    assert "needs" in result and len(result["needs"]) == 2
    # the reverse request envelope was written too
    assert (isolated_bus / "requests" / f"{task['task_id']}.json").exists()


def test_cmd_run_full_absorb_and_done(isolated_bus):
    iref = _write_result_file(isolated_bus, "council-intel-1.json", "기존물 요약", ["c1"])
    nref = _write_result_file(isolated_bus, "council-narrative-1.json", "모토 요약", ["c2"])
    task_path, task = _task(isolated_bus, refs=[iref, nref])

    class Args:
        task_file = str(task_path)

    msg = cli.cmd_run(Args())
    assert "[done]" in msg
    result = json.loads((isolated_bus / "results" / f"{task['task_id']}.json").read_text())
    assert result["status"] == "done"


# --- idempotency (defect #4) ----------------------------------------------------

def test_result_exists_skips_reprocess(isolated_bus):
    iref = _write_result_file(isolated_bus, "council-intel-1.json", "x", ["c"])
    nref = _write_result_file(isolated_bus, "council-narrative-1.json", "y", ["c"])
    task_path, task = _task(isolated_bus, refs=[iref, nref])

    class Args:
        task_file = str(task_path)

    assert "[done]" in cli.cmd_run(Args())
    # second delivery of same task_id must skip, not double-process
    assert "[skip]" in cli.cmd_run(Args())


# --- health (defect #3) ---------------------------------------------------------

def test_health_check_reports_structure(isolated_bus):
    report = bus.health_check()
    assert set(report["checks"]) == {"imports", "ledger", "bus_reachable"}
    assert isinstance(report["ok"], bool)


def test_refresh_health_updates_registry_heartbeat(isolated_bus):
    bus.register()
    report = bus.refresh_health()
    entry = json.loads((isolated_bus / "registry" / "agent_appdev.json").read_text())
    assert "heartbeat_at" in entry
    assert entry["health"] in ("up", "down")
    assert isinstance(report["ok"], bool)
