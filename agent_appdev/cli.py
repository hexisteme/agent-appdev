"""CLI entrypoint (BUILD_PROMPT §7).

    agent-appdev plan  "app 설명" --intel <ref> --narrative <ref>
    agent-appdev build "app 설명" --intel <ref> --narrative <ref> [--gates data,backend,...]
    agent-appdev contract-lock "app 설명" --intel <ref> --narrative <ref>   # phase 1: lock G3
    agent-appdev outcome [--build <id> --score <0..1>] [--adr <id> --regretted]
    agent-appdev run   --task-file <path>     # bus worker mode
    agent-appdev register
    agent-appdev stats [--gates] [--adr]

Loud failure: any exception is surfaced with a non-zero exit, never swallowed.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone

from agent_appdev import bus
from agent_appdev.domain import Gate
from agent_appdev.ledger import BuildLedger
from agent_appdev.orchestrator import (
    architect,
    make_spec,
    render_plan,
    run_build,
    run_plan,
)

# CLI --gates names -> Gate. BRIEF/ARCHITECT always run (they gate everything).
_GATE_BY_CLINAME = {
    "data": Gate.DATA,
    "contract": Gate.CONTRACT,
    "build": Gate.BUILD,
    "integrate": Gate.INTEGRATE,
    "ship": Gate.SHIP,
}


def _parse_gates(spec_arg: str | None) -> list[Gate] | None:
    """Map a --gates csv to the full ordered gate list (BRIEF/ARCHITECT always
    included so prerequisites hold). None -> all 7."""
    if not spec_arg:
        return None
    chosen = {Gate.BRIEF, Gate.ARCHITECT}
    for token in spec_arg.split(","):
        token = token.strip().lower()
        if not token:
            continue
        if token not in _GATE_BY_CLINAME:
            raise ValueError(f"unknown gate '{token}'. choices: {','.join(_GATE_BY_CLINAME)}")
        chosen.add(_GATE_BY_CLINAME[token])
    return sorted(chosen, key=lambda g: g.value)


def _validate_review_date(value: str | None) -> str:
    """B2/RDU-034: review_date must be ISO YYYY-MM-DD (the ledger compares it
    lexicographically). Fail loud on a bad date rather than store an unsortable
    string. Empty/None => '' (no review horizon)."""
    rd = (value or "").strip()
    if not rd:
        return ""
    try:
        datetime.strptime(rd, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"--review-date 는 ISO YYYY-MM-DD 형식이어야 합니다 (받음: {rd}).")
    return rd


def _architect_from_args(spec, args):
    """G1 ADR from CLI args, threading the B2 falsifier seam (RDU-034) so future
    ADRs capture their reversal condition at creation — feeding adrs_due_for_review."""
    return architect(
        spec, council_ref=args.council_ref,
        falsifier=getattr(args, "falsifier", None) or "",
        review_date=_validate_review_date(getattr(args, "review_date", None)),
        trigger=getattr(args, "trigger", None) or "",
    )


def cmd_plan(args) -> str:
    spec = make_spec(args.product, args.intel, args.narrative,
                     args.success or "", args.constraint)
    adr = _architect_from_args(spec, args)
    results = run_plan(spec, adr)
    with BuildLedger() as ledger:
        ledger.record_adr(adr)
    return render_plan(spec, adr, results)


def cmd_build(args) -> str:
    spec = make_spec(args.product, args.intel, args.narrative,
                     args.success or "", args.constraint)
    adr = _architect_from_args(spec, args)
    gates = _parse_gates(args.gates)
    results = run_build(spec, adr, gates=gates)
    with BuildLedger() as ledger:
        ledger.record_adr(adr)
        ledger.record_build(spec.product, stack=["stdlib-orchestrator"], results=results)
        ledger.update_gate_stats(results)
    return render_plan(spec, adr, results)


def cmd_contract_lock(args) -> str:
    """Two-phase build, phase 1: run up to G3 CONTRACT and STOP for human review.

    INTEGRATE is the empirical bottleneck (0.58 pass over 12 builds) — it fails on
    contract drift detected *after* four subagents already built against it. This
    command makes "lock the contract before you fan out BUILD" a first-class,
    scriptable checkpoint: it runs brief,architect,data,contract (BRIEF/ARCHITECT are
    auto-prerequisites), surfaces the contract+gate status, and:
      - CONTRACT passed -> exit 0 + the exact phase-2 command to proceed.
      - CONTRACT failed  -> render to stdout, then raise (exit 1) so the human catches
        drift while it's cheap. Scriptable: `contract-lock && build --gates build,...`."""
    spec = make_spec(args.product, args.intel, args.narrative,
                     args.success or "", args.constraint)
    adr = _architect_from_args(spec, args)
    results = run_build(spec, adr, gates=_parse_gates("data,contract"))
    with BuildLedger() as ledger:
        ledger.record_adr(adr)
        ledger.record_build(spec.product, stack=["stdlib-orchestrator"], results=results)
        ledger.update_gate_stats(results)
    rendered = render_plan(spec, adr, results)
    contract_ok = any(r.gate is Gate.CONTRACT and r.passed for r in results)
    if contract_ok:
        proceed = (f'agent-appdev build "{args.product}" --intel {args.intel} '
                   f'--narrative {args.narrative} --gates build,integrate,ship')
        return (f"{rendered}\n\n## 🔒 CONTRACT LOCKED ✅\n"
                "계약(G3)이 통과했습니다. **위 계약을 사람이 직접 검토**한 뒤에만 BUILD 를 펼치세요\n"
                "(INTEGRATE 실패의 주원인 = 뒤늦은 계약 드리프트 — 이 검토 체크포인트가 그걸 막습니다):\n"
                f"  {proceed}")
    # Loud fail (exit 1): full diagnostic to stdout, reason to stderr via main().
    print(rendered)
    raise RuntimeError(
        "CONTRACT 미통과 — BUILD 를 펼치기 전 계약/스키마를 수정하세요 (위 게이트 상태 참조).")


def _today() -> str:
    """ISO date for adr review comparison. The ledger never reads the clock (so it
    stays deterministic/testable); the CLI supplies today."""
    return datetime.now(timezone.utc).date().isoformat()


def cmd_outcome(args) -> str:
    """Close the ledger loop (#5). With no closing flag, prints the post-ship prompt
    (recent builds + open ADRs) so the solo builder — who has no hub — knows exactly
    what to report. With --build/--score or --adr/--regretted, records the outcome."""
    with BuildLedger() as ledger:
        if args.build is not None:
            if args.score is None:
                raise ValueError("--build 는 --score <0..1> 와 함께 사용하세요.")
            if not (0.0 <= args.score <= 1.0):
                raise ValueError(f"--score 는 0..1 범위여야 합니다 (받음: {args.score}).")
            if not ledger.record_build_outcome(args.build, args.score):
                raise ValueError(
                    f"build id {args.build} 없음 — `agent-appdev outcome` 로 id 를 확인하세요.")
            return f"[outcome] build #{args.build} outcome_score={args.score} 기록 (loop closed)."
        if args.adr is not None:
            if args.regretted is None:
                raise ValueError("--adr 는 --regretted 또는 --no-regretted 와 함께 사용하세요.")
            ledger.report_adr_outcome(args.adr, args.regretted, args.note or "")
            verb = "후회(regretted)" if args.regretted else "유효(validated)"
            return f"[outcome] ADR #{args.adr} = {verb} 판정 기록 (loop closed)."

        # No closing flag -> the post-ship prompt.
        lines = ["## post-ship 결과 보고 프롬프트 (ledger write-only 탈출)", ""]
        builds = ledger.recent_builds()
        if builds:
            lines.append("### 최근 빌드 (outcome 미보고 = 학습 손실)")
            for b in builds:
                score = b["outcome_score"]
                tag = f"score={score}" if score is not None else "⚠ 미보고"
                ship = "ship✅" if b["ship_passed"] else "ship❌"
                lines.append(f"- #{b['id']} {b['product']} ({ship}) — {tag}")
            lines += ["", "  보고: agent-appdev outcome --build <id> --score <0..1>"]
        else:
            lines.append("(기록된 빌드 없음)")
        due = ledger.adrs_due_for_review(_today())
        opens = ledger.open_adrs()
        if opens:
            due_ids = {d["adr_id"] for d in due}
            lines += ["", "### 미해결 ADR (review_date 도래 시 ⏰)"]
            for a in opens:
                clock = " ⏰도래" if a["adr_id"] in due_ids else ""
                rd = a["review_date"] or "(review_date 미설정)"
                lines.append(f"- #{a['adr_id']} {a['decision'][:70]} — {rd}{clock}")
            lines += ["", "  판정: agent-appdev outcome --adr <id> --regretted|--no-regretted [--note ...]"]
        return "\n".join(lines)


def cmd_run(args) -> str:
    """Bus worker mode: read a Task v1, build, write Result v1 (PROTOCOL.md).

    Guards before work: idempotency (no double-process), deadline_hint (#6 — don't
    start work the hub no longer wants), and the single-slot worker_lock (#4 —
    enforce registry max_parallel=1)."""
    task = bus.read_task(args.task_file)
    if bus.result_exists(task):
        bus.append_log("task_dedup_skip", task["task_id"], to=task.get("from", ""))
        return f"[skip] result already exists for {task['task_id']}"
    if bus.deadline_exceeded(task):
        bus.write_result(
            task, status="failed",
            summary=f"deadline 초과 ({task.get('deadline_hint')}) — 허브가 더 이상 원치 않는 작업.",
            output_ref=None,
            claims=[{"text": "deadline_hint exceeded", "provenance": "FACT", "evidence_ids": []}],
        )
        bus.append_log("task_failed", task["task_id"], to=task.get("from", ""),
                       reason="deadline_exceeded")
        return "[failed] deadline 초과 — 작업 미수행."
    try:
        with bus.worker_lock():
            return _run_task(task)
    except bus.WorkerBusyError as exc:
        bus.append_log("worker_busy", task["task_id"], to=task.get("from", ""))
        return f"[busy] {exc}"


def _run_task(task: dict) -> str:
    """The actual build (runs inside the worker_lock)."""
    bus.append_log("task_received", task["task_id"], to=task.get("from", ""))
    refs = bus.extract_prior_refs(task)
    intel_ref = refs.get("intel", "")
    narrative_ref = refs.get("narrative", "")

    # Determine what's missing BEFORE building so we can signal needs to the hub.
    missing = [r for r in ("intel", "narrative") if r not in refs]
    if missing:
        needs = bus.needs_from_missing(missing)
        bus.write_result(
            task, status="failed",
            summary=f"G0 진입 거부: 선행 입력 누락 {missing} (모래성 방지).",
            output_ref=None,
            claims=[{"text": f"missing prior finding: {missing}",
                     "provenance": "FACT", "evidence_ids": []}],
            needs=needs,
        )
        req = bus.request_inputs(task, needs)  # 역방향 요청 채널 (council #1)
        bus.append_log("inputs_requested", task["task_id"], to=task.get("from", ""),
                       request_ref=str(req), needs=[n["from"] for n in needs])
        bus.append_log("task_failed", task["task_id"], to=task.get("from", ""),
                       reason="prereq_missing", needs=[n["from"] for n in needs])
        return f"[failed] 선행 입력 누락 {missing} — needs+request 로 허브에 회신 ({req})."

    # Actually ABSORB the referenced intel/narrative content (not just the path).
    try:
        absorbed = bus.absorb_prior_findings(task)
    except bus.AbsorbError as exc:
        bus.write_result(
            task, status="failed",
            summary=f"흡수 실패: {exc}",
            output_ref=None,
            claims=[{"text": str(exc), "provenance": "FACT", "evidence_ids": []}],
            needs=bus.needs_from_missing(missing or ["intel", "narrative"]),
        )
        bus.append_log("task_failed", task["task_id"], to=task.get("from", ""),
                       reason="absorb_failed")
        return f"[failed] {exc}"

    # Ground the spec on absorbed content: fold each finding's summary into the
    # constraints so the build is informed by real prior-art / narrative, not a
    # bare path string.
    grounding = [f"[{role} 흡수] {a['summary']}"
                 for role, a in absorbed.items() if a.get("summary")]
    try:
        spec = make_spec(
            task["goal"], intel_ref, narrative_ref,
            success_criteria=task.get("success_criteria", ""),
            constraints=list(task.get("constraints", [])) + grounding,
            # C1 (intel FACTs -> unmapped acceptance) is intentionally NOT applied in
            # batch mode: the stub spine produces no real code, so it could never
            # account for a prior-art fact — gating here would be a false-fail. Intel
            # stays grounding-constraint in batch; the FACT-as-acceptance gate is opt-in
            # via make_spec(intel_grounding=...) in interactive driving, where real
            # subagent output can map each fact to the gate that addresses it.
        )
    except ValueError as exc:
        bus.write_result(
            task, status="failed", summary=f"G0 진입 거부: {exc}",
            output_ref=None,
            claims=[{"text": str(exc), "provenance": "FACT", "evidence_ids": []}],
            needs=bus.needs_from_missing(missing or ["intel", "narrative"]),
        )
        bus.append_log("task_failed", task["task_id"], to=task.get("from", ""),
                       reason="prereq_missing")
        return f"[failed] {exc}"

    adr = architect(spec)
    results = run_build(spec, adr)
    with BuildLedger() as ledger:
        ledger.record_adr(adr)
        build_id = ledger.record_build(spec.product, ["stdlib-orchestrator"], results,
                                        task_id=task["task_id"])
        ledger.update_gate_stats(results)

    ship_passed = any(r.gate is Gate.SHIP and r.passed for r in results)
    gates_passed = [r.gate.name for r in results if r.passed]
    out = bus.write_result(
        task,
        status="done" if ship_passed else "partial",
        summary=(f"{spec.product}: {len(gates_passed)}/7 게이트 통과(결정론 stub 척추 — "
                 f"실제 앱 artifact 미생성·정적검사 skip; 실코드 검증은 대화형 구동), "
                 f"ship={'OK(stub)' if ship_passed else 'NO'}. ADR 영속 (build #{build_id})."),
        output_ref=str(bus.RESULTS_DIR / f"{task['task_id']}.json"),
        claims=[
            {"text": f"gate {r.gate.name} passed={r.passed}",
             "provenance": "FACT", "evidence_ids": list(r.evidence)}
            for r in results
        ],
        self_confidence=0.6,
        # stub_run/real_artifacts make the batch Result unambiguous (self-review R6
        # D13): a hub must not read "ship=OK" as "a real app was verified" — batch
        # always runs the deterministic stub spine with no scannable artifacts.
        utility_hooks={"gates_passed": gates_passed, "ship_passed": ship_passed,
                       "stub_run": True, "real_artifacts": False},
    )
    bus.append_log("task_done", task["task_id"], to=task.get("from", ""),
                   ship_passed=ship_passed)
    bus.refresh_health()  # heartbeat: prove liveness after completing work
    return f"[done] result -> {out}"


def cmd_register(args) -> str:
    path = bus.register()
    return f"[registered] {path}"


def cmd_health(args) -> str:
    """Self-check + refresh registry health/heartbeat so a stale 'up' cannot
    mislead the hub (PROTOCOL.md §5)."""
    report = bus.refresh_health()
    state = "up" if report["ok"] else "down"
    lines = [f"[health] {state}"]
    for name, ok in report["checks"].items():
        lines.append(f"  - {name}: {'OK' if ok else 'FAIL'}")
    for d in report["detail"]:
        lines.append(f"  ! {d}")
    return "\n".join(lines)


def _absorb_outcome_logs(ledger) -> int:
    """Read the bus log dir for hub-reported outcomes and fold them in (#5)."""
    import json
    absorbed = 0
    if bus.LOG_DIR.exists():
        for log_file in sorted(bus.LOG_DIR.glob("*.jsonl")):
            lines = []
            try:
                with open(log_file, encoding="utf-8") as fh:
                    lines = [json.loads(ln) for ln in fh if ln.strip()]
            except (json.JSONDecodeError, OSError):
                continue
            absorbed += ledger.absorb_outcome_log(lines)
    return absorbed


def cmd_stats(args) -> str:
    with BuildLedger() as ledger:
        _absorb_outcome_logs(ledger)  # close the loop: pull hub utility feedback in
        lines = [f"builds recorded: {ledger.build_count()}"]
        summary = ledger.outcome_summary()
        lines.append(f"hub outcomes: reported={summary['reported']} "
                     f"mean_score={summary['mean_outcome_score']}")
        if args.gates or not (args.gates or args.adr):
            lines.append("\n## gate_stats (어느 게이트가 자주 막히나)")
            for s in ledger.gate_stats():
                lines.append(f"- {s['gate']}: n={s['n']} pass_rate={s['pass_rate']} "
                             f"mean_retries={s['mean_retries']}")
        if args.adr or not (args.gates or args.adr):
            r = ledger.adr_regret()
            lines.append("\n## adr_outcomes (아키텍처 결정 사후 후회율)")
            lines.append(f"- resolved={r['resolved']} regretted={r['regretted']} "
                         f"regret_rate={r['regret_rate']}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agent_appdev")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_spec_args(p):
        p.add_argument("product", help="app/feature 설명")
        p.add_argument("--intel", required=True, help="intel Result ref (기존 유사물)")
        p.add_argument("--narrative", required=True, help="narrative Result ref (모토/가치/유니버스)")
        p.add_argument("--success", default=None, help="success_criteria (Goal->Verify)")
        p.add_argument("--constraint", action="append", default=[], help="제약 (반복 가능)")
        p.add_argument("--council-ref", default=None, dest="council_ref",
                       help="wisdom-council session id (ADR seam)")
        p.add_argument("--falsifier", default=None,
                       help="ADR 반증조건 — 이 결정이 틀렸음을 어떻게 아는가 (RDU-034)")
        p.add_argument("--review-date", default=None, dest="review_date",
                       help="ADR 재검토일 ISO YYYY-MM-DD (attention-scan 이 표면화)")
        p.add_argument("--trigger", default=None,
                       help="ADR 무효화 트리거 — 무엇이 발생하면 재검토 (RDU-034)")

    p_plan = sub.add_parser("plan", help="G0~G1 spec + ADR")
    add_spec_args(p_plan)

    p_build = sub.add_parser("build", help="게이트 파이프라인 실행")
    add_spec_args(p_build)
    p_build.add_argument("--gates", default=None,
                         help="csv subset: data,contract,build,integrate,ship")

    # Two-phase build phase 1: lock G3 contract before fanning out BUILD.
    p_lock = sub.add_parser("contract-lock",
                            help="phase 1: G3 계약까지만 실행 후 검토 정지 (INTEGRATE 드리프트 방지)")
    add_spec_args(p_lock)

    p_outcome = sub.add_parser("outcome",
                               help="빌드/ADR 결과를 ledger 에 닫음 (인자 없으면 보고 프롬프트)")
    p_outcome.add_argument("--build", type=int, default=None, help="outcome 기록할 build id")
    p_outcome.add_argument("--score", type=float, default=None, help="유틸리티 점수 0..1")
    p_outcome.add_argument("--adr", type=int, default=None, help="판정할 ADR id")
    reg = p_outcome.add_mutually_exclusive_group()
    reg.add_argument("--regretted", dest="regretted", action="store_true", default=None,
                     help="ADR 사후 후회")
    reg.add_argument("--no-regretted", dest="regretted", action="store_false",
                     help="ADR 사후 유효")
    p_outcome.add_argument("--note", default=None, help="ADR 판정 메모")

    p_run = sub.add_parser("run", help="버스 워커 모드")
    p_run.add_argument("--task-file", required=True, dest="task_file")

    sub.add_parser("register", help="registry 에 upsert")
    sub.add_parser("health", help="자가점검 + registry health/heartbeat 갱신")

    p_stats = sub.add_parser("stats", help="학습DB 조회")
    p_stats.add_argument("--gates", action="store_true")
    p_stats.add_argument("--adr", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    dispatch = {
        "plan": cmd_plan, "build": cmd_build, "run": cmd_run,
        "register": cmd_register, "health": cmd_health, "stats": cmd_stats,
        "contract-lock": cmd_contract_lock, "outcome": cmd_outcome,
    }
    try:
        print(dispatch[args.command](args))
    except Exception as exc:  # Loud Failure: surface, don't swallow
        print(f"[error] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
