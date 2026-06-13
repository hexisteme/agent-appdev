"""대화형 구동 — subagent driving layer (single contract; see orchestrator.py).

The Agent tool is a Claude-session primitive: it cannot be called from Python.
So this module does NOT call it. Instead it provides the *seam* a Claude session
uses when agent_appdev runs interactively (or the hub spawned it via `claude -p`):

  1. build_subagent_prompt(gate, spec, adr, contract) — assemble the exact prompt
     to hand the matching subagent (subagents.ROLES) via the Agent tool, telling
     it what evidence it must return.
  2. The Claude session runs the Agent tool, gets the subagent's output, and
     wraps it with injected_executor(gate, passed, evidence, ...) — a GateExecutor
     that simply returns that real GateResult into GatePipeline (which still
     enforces order/evidence/static-checks).
  3. require_agent_tool_executor(gate) — the BATCH-mode guard: if a code path that
     needs a real subagent runs where no Agent tool exists, it fails LOUDLY. It
     never spawns `claude -p` (Turing: no recursive subprocess explosion).
"""

from __future__ import annotations

from agent_appdev.domain import ADR, BuildSpec, Gate, GateResult
from agent_appdev.pipeline import GateContext
from agent_appdev.subagents import ApiContract, ROLES, SubAgent

# Which subagent owns the driving for each gate (the rest are enforcement-only).
_GATE_DRIVER: dict[Gate, SubAgent] = {
    Gate.DATA: SubAgent.DATA,
    Gate.CONTRACT: SubAgent.TEST,
    Gate.BUILD: SubAgent.BACKEND,     # backend/frontend/server fan out under BUILD
    Gate.INTEGRATE: SubAgent.TEST,
}


def build_subagent_prompt(
    gate: Gate,
    spec: BuildSpec,
    adr: ADR,
    contract: ApiContract | None = None,
) -> str:
    """Assemble the prompt to drive the gate's subagent via the Agent tool. The
    prompt embeds the role, the checklist (the observable pass condition), and an
    explicit instruction to return real test output as evidence."""
    agent = _GATE_DRIVER.get(gate)
    if agent is None:
        raise ValueError(f"gate {gate.name} is enforcement-only — no subagent to drive.")
    role = ROLES[agent]
    checklist = "\n".join(f"  - {item}" for item in role.checklist)
    contract_block = ""
    if contract is not None and gate in (Gate.CONTRACT, Gate.BUILD, Gate.INTEGRATE):
        eps = "\n".join(f"  - {e.name} {e.method} {e.request_type}->{e.response_type}"
                        for e in contract.endpoints)
        contract_block = f"\n\nG3 계약 ({contract.version}) — 이 엔드포인트만 사용:\n{eps}"
    # Auto-grounding surface (C1/C3): tell the subagent what prior-art it must
    # account for and what anti-values it must never introduce, so the grounding
    # injected into the spec is acted on — not merely enforced after the fact.
    grounding_block = ""
    prior_art = [c.statement for c in spec.acceptance if c.id.startswith("intel-fact-")]
    if prior_art:
        items = "\n".join(f"  - {s}" for s in prior_art)
        grounding_block += (
            f"\n\n## 선행연구 (intel FACT — 빌드가 이 사실들을 반영했음을 evidence 로 보여라):\n{items}")
    if spec.coherence_forbidden:
        grounding_block += (
            f"\n\n## 모토 anti-value (절대 도입 금지 — evidence 에 등장 시 SHIP 거부): "
            f"{', '.join(spec.coherence_forbidden)}")
    return (
        f"{role.prompt}\n\n"
        f"## 대상\n- product: {spec.product}\n- 결정(ADR): {adr.decision}\n"
        f"- success_criteria: {spec.success_criteria}\n"
        f"- constraints: {', '.join(spec.constraints) or '(none)'}"
        f"{contract_block}{grounding_block}\n\n"
        f"## 통과 조건 (이 체크리스트를 모두 만족해야 GateResult.passed)\n{checklist}\n\n"
        f"## 반환 형식 (필수)\n"
        f"각 항목의 *실제 테스트/검증 출력* 을 evidence 로 제시하라. evidence 없는 통과는 "
        f"파이프라인이 거부한다 (G3 증거 강제). 금지패턴(강제언래핑/디버그print/시크릿 하드코딩/"
        f"메인스레드 외 UI)이 산출물에 있으면 정적검사가 게이트를 강등한다."
    )


def injected_executor(
    gate: Gate,
    passed: bool,
    evidence: tuple[str, ...] | list[str],
    notes: str = "",
    violations: tuple[str, ...] | list[str] = (),
    artifacts: dict[str, str] | None = None,
):
    """Wrap a subagent's real result (gathered by the Claude session via the
    Agent tool) into a GateExecutor for GatePipeline. If the subagent produced
    code, pass it as `artifacts` so the pipeline's static check still runs."""
    def run(ctx: GateContext) -> GateResult:
        if artifacts:
            ctx.artifacts.update(artifacts)
        return GateResult(
            gate=gate,
            passed=passed,
            evidence=tuple(evidence),
            notes=notes or f"대화형 구동: {gate.name} subagent 산출",
            violations=tuple(violations),
        )
    return run


def require_agent_tool_executor(gate: Gate):
    """A GateExecutor that fails LOUDLY if invoked. Use it in batch mode for a
    gate that genuinely needs a real subagent: rather than silently degrade or
    spawn `claude -p` (recursive-explosion risk), it makes the missing capability
    explicit so the hub re-routes to 대화형 구동."""
    def run(ctx: GateContext) -> GateResult:
        raise RuntimeError(
            f"{gate.name} requires 대화형 구동 (Agent tool), unavailable in this "
            "batch context. Refusing to silently fall back to `claude -p` spawning "
            "(no recursive subprocess explosion). Route this build through a Claude "
            "session (hub `claude -p` agent_appdev) instead."
        )
    return run
