"""버스 워커 e2e (BUILD_PROMPT §8, PROTOCOL.md v1).

Verifies: register upserts a valid registry entry; a Task v1 with intel+narrative
refs produces a Result v1; a Task missing prior refs is refused loudly (failed).
All bus + ledger writes are redirected to tmp so the real .orchestra is untouched.
"""

import json

import pytest

from agent_appdev import bus, cli, ledger as ledger_mod


@pytest.fixture
def isolated_bus(tmp_path, monkeypatch):
    results = tmp_path / "results"
    logs = tmp_path / "log"
    registry = tmp_path / "registry"
    requests = tmp_path / "requests"
    db = tmp_path / "build_ledger.sqlite"
    results.mkdir(); logs.mkdir(); registry.mkdir(); requests.mkdir()
    monkeypatch.setattr(bus, "BUS_ROOT", tmp_path)  # resolve_ref/request_inputs base
    monkeypatch.setattr(bus, "RESULTS_DIR", results)
    monkeypatch.setattr(bus, "LOG_DIR", logs)
    monkeypatch.setattr(bus, "REGISTRY_DIR", registry)
    # cmd_* build a BuildLedger() with the default path; redirect to tmp.
    monkeypatch.setattr(cli, "BuildLedger", lambda: ledger_mod.BuildLedger(db))
    return {"results": results, "logs": logs, "registry": registry, "db": db}


def _write_ref(tmp_path, name, summary):
    (tmp_path / "results" / name).write_text(
        f'{{"schema":"Result/v1","summary":"{summary}","claims":[]}}', encoding="utf-8")
    return f"results/{name}"


def _task(tmp_path, with_refs=True):
    refs = ([_write_ref(tmp_path, "council-intel-9.json", "기존물"),
             _write_ref(tmp_path, "council-narrative-9.json", "모토")]
            if with_refs else [])
    task = {
        "task_id": "council-appdev-1748-aaaa",
        "schema": "Task/v1",
        "from": "agent_council",
        "to": "agent_appdev",
        "goal": "가계부 앱 가설 장부 기능",
        "context": {"parent_goal": "정총무", "prior_findings_refs": refs},
        "constraints": ["BYOK", "온디바이스"],
        "success_criteria": "7 게이트 통과",
        "reply_to": str(tmp_path / "results" / "council-appdev-1748-aaaa.json"),
    }
    path = tmp_path / "task.json"
    path.write_text(json.dumps(task), encoding="utf-8")
    return path, task


def test_register_writes_valid_entry(isolated_bus):
    path = bus.register()
    entry = json.loads(path.read_text())
    assert entry["agent"] == "agent_appdev"
    assert "architect" in entry["capabilities"]
    assert entry["input_contract"].startswith("tasks/")
    assert entry["health"] == "up"


def test_read_task_rejects_empty_goal(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"schema": "Task/v1", "goal": "  ", "task_id": "x"}))
    with pytest.raises(ValueError, match="goal is empty"):
        bus.read_task(bad)


def test_extract_prior_refs():
    task = {"context": {"prior_findings_refs": [
        "results/x-intel-1.json", "results/y-narrative-2.json"]}}
    refs = bus.extract_prior_refs(task)
    assert refs["intel"].endswith("intel-1.json")
    assert refs["narrative"].endswith("narrative-2.json")


def test_full_worker_run_writes_result(isolated_bus, tmp_path):
    task_path, task = _task(tmp_path, with_refs=True)

    class Args:
        task_file = str(task_path)

    msg = cli.cmd_run(Args())
    assert "[done]" in msg
    result = json.loads((tmp_path / "results" / "council-appdev-1748-aaaa.json").read_text())
    assert result["schema"] == "Result/v1"
    assert result["agent"] == "agent_appdev"
    assert result["status"] == "done"
    assert result["utility_hooks"]["ship_passed"] is True
    assert len(result["claims"]) == 7


def test_worker_refuses_task_without_prior_refs(isolated_bus, tmp_path):
    task_path, task = _task(tmp_path, with_refs=False)

    class Args:
        task_file = str(task_path)

    msg = cli.cmd_run(Args())
    assert "[failed]" in msg
    result = json.loads((tmp_path / "results" / "council-appdev-1748-aaaa.json").read_text())
    assert result["status"] == "failed"
    assert "거부" in result["summary"]
