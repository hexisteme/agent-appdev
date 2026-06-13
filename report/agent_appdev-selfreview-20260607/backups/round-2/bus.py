"""Orchestra bus worker (PROTOCOL.md v1, BUILD_PROMPT §6).

agent_appdev is a *worker*: the hub (agent_council) writes tasks/<id>.json, this
module reads it, absorbs the intel + narrative Results referenced in
context.prior_findings_refs, runs the build, and writes results/<id>.json
atomically to reply_to. All envelopes are written tmp -> os.replace (one writer
per file). Failures are reported loudly (status:failed), never papered over.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from agent_appdev.config import (
    AGENT_NAME,
    BUS_ROOT,
    CAPABILITIES,
    LOG_DIR,
    REGISTRY_DIR,
    REPO_ROOT,
    RESULTS_DIR,
)


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


class AbsorbError(RuntimeError):
    """A referenced prior finding could not be read — its ground is broken, so
    the build must not proceed on top of it (anti-sandcastle, loud failure)."""


class WorkerBusyError(RuntimeError):
    """Another agent_appdev process holds the single work slot (max_parallel=1).
    The caller should back off, not run concurrently."""


def deadline_exceeded(task: dict, now: datetime | None = None) -> bool:
    """True if the task's deadline_hint (ISO8601) is in the past. A worker that
    starts past deadline wastes effort the hub no longer wants."""
    hint = task.get("deadline_hint")
    if not hint:
        return False
    try:
        dl = datetime.fromisoformat(hint)
    except (ValueError, TypeError):
        return False  # unparseable hint -> don't block (loud-fail elsewhere)
    ref = now or datetime.now(timezone.utc).astimezone()
    if dl.tzinfo is None:
        dl = dl.replace(tzinfo=ref.tzinfo)
    return ref > dl


def _lock_holder_alive(lock: Path) -> bool:
    """True if the PID written in the lockfile is a live process. Unreadable or
    empty lockfile -> treated as dead (stale), so a crash cannot wedge the slot
    permanently."""
    try:
        pid = int(lock.read_text().strip())
    except (ValueError, OSError):
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists but owned by another user -> assume alive


@contextlib.contextmanager
def worker_lock(max_parallel: int = 1):
    """Enforce the registry's max_parallel (single slot) with an atomic lockfile.
    Raises WorkerBusyError if a *live* holder has the slot (PROTOCOL.md §5). A
    stale lock from a crashed process is reclaimed (PID-liveness check) so the
    worker cannot deadlock itself forever."""
    BUS_ROOT.mkdir(parents=True, exist_ok=True)
    lock = BUS_ROOT / f".{AGENT_NAME}.lock"

    def _acquire() -> int:
        return os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)

    try:
        fd = _acquire()
    except FileExistsError:
        if not _lock_holder_alive(lock):  # stale -> reclaim once
            with contextlib.suppress(FileNotFoundError):
                os.unlink(lock)
            try:
                fd = _acquire()
            except FileExistsError:
                raise WorkerBusyError(
                    f"{AGENT_NAME} work slot busy (raced on stale reclaim); lock={lock}"
                )
        else:
            raise WorkerBusyError(
                f"{AGENT_NAME} work slot busy (max_parallel={max_parallel}); lock={lock}"
            )
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(lock)


def _atomic_write_json(path: Path, payload: dict) -> None:
    """Write JSON atomically: tmp file in the same dir -> os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def register() -> Path:
    """Upsert registry/agent_appdev.json (PROTOCOL.md §1)."""
    venv_cli = REPO_ROOT / ".venv" / "bin" / "agent-appdev"
    cli = [str(venv_cli), "run", "--task-file"] if venv_cli.exists() else [
        "python", "-m", "agent_appdev.cli", "run", "--task-file"
    ]
    entry = {
        "agent": AGENT_NAME,
        "cwd": str(REPO_ROOT),
        "cli": cli,
        "headless_claude": "claude -p {prompt} --output-format json --permission-mode acceptEdits",
        "capabilities": list(CAPABILITIES),
        "input_contract": "tasks/<task_id>.json (Task v1)",
        "output_contract": "results/<task_id>.json (Result v1)",
        "max_parallel": 1,
        "health": "up",
        "registered_at": _now(),
        "heartbeat_at": _now(),
    }
    path = REGISTRY_DIR / f"{AGENT_NAME}.json"
    _atomic_write_json(path, entry)
    return path


def append_log(event: str, task_id: str, to: str = "", **extra) -> None:
    """Append one line to log/<date>.jsonl (PROTOCOL.md §4). Append-only."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    day = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")
    line = {"ts": _now(), "event": event, "task_id": task_id,
            "from": AGENT_NAME, "to": to, **extra}
    with open(LOG_DIR / f"{day}.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + "\n")


def read_task(task_path: Path | str) -> dict:
    """Load and minimally validate a Task v1 envelope."""
    with open(task_path, encoding="utf-8") as fh:
        task = json.load(fh)
    if task.get("schema") != "Task/v1":
        raise ValueError(f"not a Task/v1 envelope: schema={task.get('schema')!r}")
    if not task.get("goal", "").strip():
        # PROTOCOL.md §2: an empty goal must not be acted on with a guessed intent.
        raise ValueError("Task.goal is empty — refusing to build on a guessed intent.")
    return task


def extract_prior_refs(task: dict) -> dict[str, str]:
    """Pull intel + narrative refs out of context.prior_findings_refs. A worker
    that depends on another worker's output finds it here (PROTOCOL.md §5 DAG)."""
    refs = task.get("context", {}).get("prior_findings_refs", []) or []
    found: dict[str, str] = {}
    for ref in refs:
        low = ref.lower()
        if "intel" in low:
            found["intel"] = ref
        elif "narrative" in low:
            found["narrative"] = ref
    return found


def resolve_ref(ref: str) -> Path:
    """Resolve a prior-finding ref to a path, confined to the agent ecosystem
    root (BUS_ROOT.parent = /Volumes/EXT_SSD/bot). Relative refs join the bus root
    (.orchestra); absolute refs (e.g. a sibling agent's data/reports/* output_ref,
    PROTOCOL.md §3) are allowed only if still under the ecosystem root. A ref that
    escapes it (`../../etc/passwd`, `/etc/passwd`) is refused (path-traversal
    defense-in-depth — even a trusted hub should not be able to make the worker
    read arbitrary files)."""
    bot_root = BUS_ROOT.parent.resolve()
    p = Path(ref)
    resolved = (p if p.is_absolute() else (BUS_ROOT / ref)).resolve()
    try:
        resolved.relative_to(bot_root)
    except ValueError:
        raise AbsorbError(f"ref escapes agent root ({bot_root}): {ref!r}")
    return resolved


def load_result(ref: str) -> dict:
    """Read a referenced Result v1 envelope. Raises AbsorbError if it is missing
    or unreadable — a referenced-but-absent finding is broken ground, not an
    empty one (loud failure, never a silent skip)."""
    path = resolve_ref(ref)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError, OSError) as exc:
        raise AbsorbError(f"cannot absorb prior finding '{ref}' ({path}): {exc}") from exc


def grade_claims(claims: list[dict]) -> list[dict]:
    """Preserve each claim's provenance (FACT/INFERENCE) next to its text.

    absorb_prior_findings used to flatten claims to text only — which made a FACT
    and an INFERENCE indistinguishable downstream. intel grounding (council 20260602
    C1) needs the label so the build gates on established FACTs only, never on an
    unverified inference (RDU-021/023 정신). Pure (no I/O) so it is unit-testable."""
    out: list[dict] = []
    for c in claims:
        text = (c.get("text") or "").strip()
        if not text:
            continue
        out.append({"text": text, "provenance": (c.get("provenance") or "").strip()})
    return out


def absorb_prior_findings(task: dict) -> dict[str, dict]:
    """Actually READ the intel + narrative Result content referenced by the task
    (not just the path string). Returns {role: {ref, summary, claim_texts,
    graded_claims}}.

    This closes the gap where the build was 'grounded' on a path string it never
    opened (BUILD_PROMPT §6 흡수). A referenced finding that cannot be read raises
    AbsorbError — the worker then fails loudly with a `needs` signal. `graded_claims`
    carries the provenance label so intel FACTs can be promoted to acceptance
    criteria (orchestrator.ground_acceptance_from_intel, council 20260602 C1)."""
    refs = extract_prior_refs(task)
    absorbed: dict[str, dict] = {}
    for role, ref in refs.items():
        result = load_result(ref)
        graded = grade_claims(result.get("claims", []) or [])
        absorbed[role] = {
            "ref": ref,
            "summary": result.get("summary", ""),
            "claim_texts": [g["text"] for g in graded],
            "graded_claims": graded,
        }
    return absorbed


def request_inputs(task: dict, needs: list[dict]) -> Path:
    """Write a reverse-request envelope to .orchestra/requests/<task_id>.json so
    the worker can actively ASK the hub for missing inputs instead of only
    failing (wisdom-council 20260529-113739-afb86f #1 — the newborn worker had no
    'mouth').

    Design (Turing reframe): this does NOT touch tasks/ — the hub-only-task-write
    invariant stays intact (that asymmetry IS correct central coordination). A
    separate worker-writable requests/ dir adds the missing *signal* path without
    breaking it. The hub-side consumer is proposed in PROTOCOL_V2_PROPOSAL.md;
    until adopted this write is a harmless, forward-compatible no-op."""
    requests_dir = BUS_ROOT / "requests"
    payload = {
        "request_id": f"{AGENT_NAME}-req-{task['task_id']}",
        "schema": "Request/v1",
        "from": AGENT_NAME,
        "to": task.get("from", "agent_council"),
        "created_at": _now(),
        "re_task_id": task["task_id"],
        "goal": task.get("goal", ""),
        "needs": needs,
        "reason": "선행 입력(intel/narrative) 없이 G0 BRIEF 진입 불가 (모래성 방지).",
    }
    out = requests_dir / f"{task['task_id']}.json"
    _atomic_write_json(out, payload)
    return out


def needs_from_missing(missing: list[str]) -> list[dict]:
    """Build a structured `needs` list for a failed Result so the hub can
    re-dispatch (PROTOCOL.md: only the hub writes tasks, so the worker cannot
    request inputs directly — it signals its needs in its own Result instead)."""
    by_role = {
        "intel": {"capability": "api_harvest", "from": "agent_intel",
                  "why": "기존 유사물(prior art) 없이는 G0 BRIEF 진입 불가"},
        "narrative": {"capability": "narrative", "from": "agent_narrative",
                      "why": "모토/가치/유니버스 없이는 ADR telos 부재"},
    }
    return [by_role[m] for m in missing if m in by_role]


def _reply_path(task: dict) -> Path:
    return Path(task.get("reply_to") or str(RESULTS_DIR / f"{task['task_id']}.json"))


def result_exists(task: dict) -> bool:
    """True if a terminal Result for this task already exists (idempotency:
    re-processing the same task_id must not double-record in the ledger)."""
    path = _reply_path(task)
    if not path.exists():
        return False
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh).get("status") in ("done", "failed", "partial")
    except (json.JSONDecodeError, OSError):
        return False


def write_result(
    task: dict,
    status: str,
    summary: str,
    output_ref: str | None,
    claims: list[dict] | None = None,
    self_confidence: float = 0.0,
    utility_hooks: dict | None = None,
    needs: list[dict] | None = None,
) -> Path:
    """Write a Result v1 envelope to the task's reply_to, atomically. `needs` is
    the agent_appdev extension: a structured request for inputs the worker lacks,
    so a failure is actionable by the hub rather than a dead end."""
    payload = {
        "task_id": task["task_id"],
        "schema": "Result/v1",
        "agent": AGENT_NAME,
        "completed_at": _now(),
        "status": status,
        "output_ref": output_ref,
        "summary": summary,
        "claims": claims or [],
        "self_confidence": self_confidence,
        "cost": {"tokens": 0, "wall_s": 0, "free_ai_calls": 0},
        "utility_hooks": utility_hooks or {"verifiable_ratio": 0.0, "source_count": 0},
    }
    if needs:
        payload["needs"] = needs
    out = _reply_path(task)
    _atomic_write_json(out, payload)
    return out


# --- Health / liveness (PROTOCOL.md §5: hub skips a worker whose health != up) --

def health_check() -> dict:
    """Self-check the worker can actually do its job: package imports, ledger is
    writable, bus dirs reachable. Returns {ok, checks, detail}."""
    checks: dict[str, bool] = {}
    detail: list[str] = []
    try:
        import agent_appdev.orchestrator  # noqa: F401  (import-time wiring intact)
        checks["imports"] = True
    except Exception as exc:  # loud: a broken import means we cannot build
        checks["imports"] = False
        detail.append(f"imports: {type(exc).__name__}: {exc}")
    try:
        from agent_appdev.ledger import BuildLedger
        led = BuildLedger()
        led.build_count()
        led.close()
        checks["ledger"] = True
    except Exception as exc:
        checks["ledger"] = False
        detail.append(f"ledger: {type(exc).__name__}: {exc}")
    checks["bus_reachable"] = BUS_ROOT.exists()
    if not checks["bus_reachable"]:
        detail.append(f"bus_reachable: {BUS_ROOT} missing")
    return {"ok": all(checks.values()), "checks": checks, "detail": detail}


def refresh_health(status: str = "", heartbeat: bool = True) -> dict:
    """Update the registry entry's health + heartbeat_at without a full
    re-register, so a stale 'up' cannot mislead the hub. Runs health_check if no
    explicit status is given. Returns the health_check result."""
    report = health_check()
    health = status or ("up" if report["ok"] else "down")
    path = REGISTRY_DIR / f"{AGENT_NAME}.json"
    entry = {}
    if path.exists():
        try:
            with open(path, encoding="utf-8") as fh:
                entry = json.load(fh)
        except (json.JSONDecodeError, OSError):
            entry = {}
    if not entry:
        register()
        with open(path, encoding="utf-8") as fh:
            entry = json.load(fh)
    entry["health"] = health
    if heartbeat:
        entry["heartbeat_at"] = _now()
    _atomic_write_json(path, entry)
    return report
