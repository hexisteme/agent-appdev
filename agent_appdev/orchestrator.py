"""Orchestration glue: spec -> ADR -> gate pipeline (BUILD_PROMPT §1, §4, §7).

`plan` runs G0 BRIEF + G1 ARCHITECT and returns a 1-page spec + ADR. `build`
runs the requested gates through GatePipeline.

SUBAGENT DRIVING — SINGLE CONTRACT (wisdom-council 20260529-092007-ef49fb):
There are exactly two *named* modes, never a runtime-detection hybrid (the
detection branch would itself be the source of non-determinism — Musk/Gates):

  - 대화형 구동 (interactive): agent_appdev runs AS a Claude session (the user's
    session, or the hub spawning it via `claude -p`). Here the gate executors
    are injected by that Claude session and drive the matching subagent
    (subagents.ROLES) via the *Agent tool only*, returning a GateResult whose
    evidence is the subagent's real test output.
  - 배치형 구동 (batch): `agent-appdev run --task-file` is a pure-Python
    subprocess. It does NOT drive LLM subagents — it runs the deterministic gate
    spine with the stub executors below. It MUST NOT spawn `claude -p` for
    subagents (Turing: a failed nested Agent call must not recurse into
    exponential subprocess spawning). If real subagent output is required and no
    Agent tool is present, fail loudly — never silently fall back.

The defaults below stand in for "the subagent delivered clean output", so the
skeleton runs end-to-end while pipeline.py enforces every guardrail identically
in both modes.
"""

from __future__ import annotations

from agent_appdev.domain import (
    ADR, AcceptanceCriterion, BuildSpec, Gate, GateResult, MaturityVerdict,
    architect_maturity_violations, diagnose_failure, requirement_coverage,
    trace_requirements,
)
from agent_appdev.pipeline import GateContext, GatePipeline
from agent_appdev.subagents import (
    ApiContract,
    ApiEndpoint,
    ROLES,
    SubAgent,
    detect_contract_violations,
    detect_signature_drift,
)
from agent_appdev.config import SHIP_QUALITY_BARS


_FACT_PROVENANCES = ("FACT", "fact", "Fact")


def ground_acceptance_from_intel(
    intel: dict,
    fact_provenances: tuple[str, ...] = _FACT_PROVENANCES,
) -> tuple[AcceptanceCriterion, ...]:
    """C1 (appdev × intel) — turn intel's provenance-graded prior-art FACTs into
    *unmapped* acceptance criteria, so the build must consciously map each
    established prior-art fact to the gate that addresses it (or remove it as a
    deliberate waiver) before SHIP — instead of intel being a dead summary string.

    Provenance discipline (RDU-021/023 정신): only FACT-labelled claims become
    criteria. INFERENCE / unlabelled claims are grounding context, never hard gates
    — the build is not blocked on what intel did not establish. Deterministic: one
    unmapped criterion per FACT, no NLP guessing. agent_appdev does not invent the
    requirement — it surfaces the prior-art fact and, via the L6 substantiation
    machinery, refuses to let SHIP pass while it sits unaccounted-for (틀강제자 role).

    `intel` is the per-role dict from bus.absorb_prior_findings()['intel']
    (carrying `graded_claims`). An empty/None intel yields no criteria."""
    graded = intel.get("graded_claims", []) if intel else []
    out: list[AcceptanceCriterion] = []
    for i, claim in enumerate(graded, start=1):
        prov = str(claim.get("provenance", "")).strip()
        text = str(claim.get("text", "")).strip()
        if not text or prov not in fact_provenances:
            continue
        out.append(AcceptanceCriterion(
            id=f"intel-fact-{i}",
            statement=f"[prior-art] {text}",
            satisfied_by=(),  # unmapped -> L6 forces conscious mapping/waiver before SHIP
        ))
    return tuple(out)


_FORBIDDEN_PROVENANCES = ("FORBIDDEN", "ANTI", "ANTIVALUE", "ANTI_VALUE")


def coherence_forbidden_from_narrative(narrative: dict | None) -> tuple[str, ...]:
    """C3 (appdev × narrative) — pull the motto's anti-values (what the product must
    never become) from a narrative dict. SHIP demotes if any appears in the build's
    evidence. Two shapes are accepted: a direct `forbidden` list, and an absorbed
    narrative's `graded_claims` whose provenance marks them FORBIDDEN/ANTI (so the
    interactive driver can pass bus.absorb_prior_findings output straight through).
    Empty/None narrative => no forbidden tokens."""
    if not narrative:
        return ()
    out = list(narrative.get("forbidden", []) or ())
    for claim in narrative.get("graded_claims", []) or ():
        prov = str(claim.get("provenance", "")).strip().upper()
        text = str(claim.get("text", "")).strip()
        if text and prov in _FORBIDDEN_PROVENANCES:
            out.append(text)
    return tuple(out)


def make_grounded_spec(
    product: str,
    intel_ref: str,
    narrative_ref: str,
    absorbed: dict | None,
    *,
    success_criteria: str = "",
    constraints: list[str] | None = None,
    acceptance: list[AcceptanceCriterion] | None = None,
) -> BuildSpec:
    """대화형 구동 auto-grounding — build the G0 spec straight from absorbed findings
    (bus.absorb_prior_findings output) so C1 (intel FACTs -> unmapped acceptance)
    and C3 (narrative anti-values -> coherence_forbidden) are injected automatically.
    The interactive caller passes the absorbed dict, not the grounding kwargs — the
    seam is wired, not remembered. Absent intel/narrative => no grounding (no-op)."""
    absorbed = absorbed or {}
    return make_spec(
        product, intel_ref, narrative_ref,
        success_criteria=success_criteria,
        constraints=constraints,
        acceptance=acceptance,
        intel_grounding=absorbed.get("intel"),
        coherence_forbidden=list(coherence_forbidden_from_narrative(absorbed.get("narrative"))),
    )


def make_spec(
    product: str,
    intel_ref: str,
    narrative_ref: str,
    success_criteria: str = "",
    constraints: list[str] | None = None,
    acceptance: list[AcceptanceCriterion] | None = None,
    intel_grounding: dict | None = None,
    coherence_forbidden: list[str] | None = None,
) -> BuildSpec:
    """G0 BRIEF. BuildSpec.__post_init__ refuses empty intel_ref/narrative_ref.

    `acceptance` (AcceptanceCriterion list) maps requirements to the gate(s) that
    prove them — SHIP refuses to pass while any criterion is unmapped or unmet.

    `intel_grounding` (the absorbed intel dict, C1) appends one *unmapped*
    acceptance criterion per prior-art FACT, so a build grounded on intel must
    consciously account for each established fact before SHIP. Opt-in: default None
    keeps existing behavior.

    `coherence_forbidden` (C3) are the motto's anti-values — SHIP demotes if any
    appears in the build's evidence (use coherence_forbidden_from_narrative to pull
    them from an absorbed narrative). Opt-in: default None keeps existing behavior."""
    crits = list(acceptance or ())
    if intel_grounding:
        crits.extend(ground_acceptance_from_intel(intel_grounding))
    return BuildSpec(
        product=product,
        intel_ref=intel_ref,
        narrative_ref=narrative_ref,
        success_criteria=success_criteria or f"{product} ships through all 7 gates",
        constraints=tuple(constraints or ()),
        acceptance=tuple(crits),
        coherence_forbidden=tuple(coherence_forbidden or ()),
    )


def architect(
    spec: BuildSpec,
    council_ref: str | None = None,
    maturity_verdict: "MaturityVerdict | None" = None,
    falsifier: str = "",
    review_date: str = "",
    trigger: str = "",
) -> ADR:
    """G1 ARCHITECT. Deterministic ADR scaffold whose rationale cites the
    curated-modernity 5-gate filter (vibe-to-ship). `council_ref` is the seam for
    a wisdom-council session id when multi-perspective review backed the call.
    `maturity_verdict` (C2) is newtech's verdict on the chosen stack — when given,
    the rationale cites it and G1 refuses to architect on an AVOID-rated stack.
    `falsifier`/`review_date`/`trigger` (B2, RDU-034) capture how the decision would
    be proven wrong so the ledger can surface it for review when it comes due —
    empty by default (backward compatible)."""
    rationale = (
        "vibe-to-ship 5게이트(성숙도/의견/플랫폼/폴리시/궤적)로 curated modernity "
        f"필터. intel={spec.intel_ref} 의 기존물 위에서, narrative={spec.narrative_ref} "
        "의 가치/유니버스를 telos 로 삼아 결정. 구식도 하이프도 아닌 성숙한 모던."
    )
    if maturity_verdict is not None:
        rationale += (
            f" newtech 성숙도 판정: {maturity_verdict.verdict} "
            f"(source={maturity_verdict.source_ref or 'n/a'})."
        )
    return ADR(
        decision=(
            f"{spec.product}: 성숙한 모던 스택으로 게이트 파이프라인 위에서 구축 "
            "(data->contract->build->integrate->ship)."
        ),
        rationale=rationale,
        alternatives=(
            "최신 하이프 스택 즉시 채택 (궤적·폴리시 미검증 — 기각)",
            "검증된 구식 스택 유지 (플랫폼 정합·의견 부족 — 기각)",
        ),
        council_ref=council_ref,
        maturity_verdict=maturity_verdict,
        falsifier=falsifier,
        review_date=review_date,
        trigger=trigger,
    )


# --- Default gate executors (the subagent seam) ---------------------------------

def _brief_executor(spec: BuildSpec):
    def run(ctx: GateContext) -> GateResult:
        return GateResult(
            gate=Gate.BRIEF,
            passed=True,
            evidence=(
                f"spec.product={spec.product}",
                f"intel_ref={spec.intel_ref}",
                f"narrative_ref={spec.narrative_ref}",
                f"success_criteria={spec.success_criteria}",
            ),
            notes="G0: intel+narrative 흡수 -> 1페이지 spec",
        )
    return run


def _architect_executor(adr: ADR):
    def run(ctx: GateContext) -> GateResult:
        viol = architect_maturity_violations(adr)
        if viol:
            return GateResult(
                gate=Gate.ARCHITECT,
                passed=False,
                evidence=("maturity check ran",),
                notes="G1: newtech 성숙도 AVOID — architect 거부 (하이프 위 모래성 방지)",
                violations=viol,
            )
        return GateResult(
            gate=Gate.ARCHITECT,
            passed=True,
            evidence=(f"ADR: {adr.decision}", f"rationale: {adr.rationale[:60]}..."),
            notes="G1: council + vibe-to-ship 5게이트 -> ADR 영속",
        )
    return run


def _checklist_executor(gate: Gate, agent: SubAgent, note: str):
    """A stub executor representing a subagent delivering its checklist green.
    Evidence = the subagent's observable checklist (subagents.ROLES)."""
    def run(ctx: GateContext) -> GateResult:
        role = ROLES[agent]
        return GateResult(
            gate=gate,
            passed=True,
            evidence=tuple(f"{agent.value}: {item}" for item in role.checklist),
            notes=note,
        )
    return run


def _integrate_executor(contract: ApiContract, consumer_refs: dict[str, list[str]],
                        declarations: list | None = None):
    """G5 INTEGRATE: block if any subagent references an undefined endpoint
    (name-level) OR declares a drifting signature (signature-level, if
    `declarations` supplied — catches async/sync + type drift name checks miss)."""
    def run(ctx: GateContext) -> GateResult:
        violations = detect_contract_violations(contract, consumer_refs)
        if declarations:
            violations = violations + detect_signature_drift(contract, declarations)
        if violations:
            return GateResult(
                gate=Gate.INTEGRATE,
                passed=False,
                evidence=("contract check ran",),
                notes="G5: 계약 위반으로 통합 차단",
                violations=tuple(violations),
            )
        return GateResult(
            gate=Gate.INTEGRATE,
            passed=True,
            evidence=tuple(f"endpoint ok: {n}" for n in sorted(contract.endpoint_names())),
            notes="G5: 통합 + e2e 그린",
        )
    return run


def _ship_executor(observations: "dict[str, str] | None" = None):
    """G6 SHIP. In production the FRONTEND/SECURITY subagents supply a per-bar
    OBSERVATION (screenshot diff, a11y scan count, reference compare) keyed by bar
    name. A bar with no observation is *claimed, not observed* and fails the gate
    (council 20260602 L5: echoing the static bar name is not evidence of passing).

    With observations=None this is the demo/stub stand-in for the deterministic
    spine: it still passes end-to-end, but its evidence is labelled 'claimed (stub)'
    so it can never masquerade as observed — the dishonesty is visible, not hidden."""
    def run(ctx: GateContext) -> GateResult:
        if observations is None:
            return GateResult(
                gate=Gate.SHIP,
                passed=True,
                evidence=tuple(f"quality bar (claimed, stub): {bar}" for bar in SHIP_QUALITY_BARS),
                notes="G6: vibe-to-ship 7 품질바 (stub — 관찰 아님, 대화형 구동에서 observations 주입)",
            )
        missing = [bar for bar in SHIP_QUALITY_BARS if not observations.get(bar, "").strip()]
        if missing:
            return GateResult(
                gate=Gate.SHIP,
                passed=False,
                evidence=("ship observation check ran",),
                notes="G6: 관찰되지 않은 품질바 (claimed != observed)",
                violations=tuple(f"quality bar '{bar}' has no observation" for bar in missing),
            )
        return GateResult(
            gate=Gate.SHIP,
            passed=True,
            evidence=tuple(f"quality bar observed: {bar} — {observations[bar]}"
                           for bar in SHIP_QUALITY_BARS),
            notes="G6: vibe-to-ship 7 품질바 관찰 통과",
        )
    return run


def _demo_contract() -> tuple[ApiContract, dict[str, list[str]]]:
    """A small, internally-consistent contract for the happy-path demo."""
    contract = ApiContract(
        version="v1",
        endpoints=(
            ApiEndpoint("listLedgerEntries", "GET", "LedgerQuery", "LedgerEntryPage",
                        ("Unauthorized", "RateLimited")),
            ApiEndpoint("createLedgerEntry", "POST", "LedgerEntryDraft", "LedgerEntry",
                        ("ValidationError",)),
            ApiEndpoint("runMonthClose", "POST", "MonthCloseRequest", "Settlement",
                        ("AlreadyClosed",)),
        ),
    )
    consumer_refs = {
        "frontend": ["listLedgerEntries", "createLedgerEntry", "runMonthClose"],
        "backend": ["listLedgerEntries", "createLedgerEntry", "runMonthClose"],
    }
    return contract, consumer_refs


def default_executors(spec: BuildSpec, adr: ADR):
    """The full happy-path executor set (subagent seam). Replace any entry with
    a real Agent-tool-driven executor in production."""
    contract, consumer_refs = _demo_contract()
    return {
        Gate.BRIEF: _brief_executor(spec),
        Gate.ARCHITECT: _architect_executor(adr),
        Gate.DATA: _checklist_executor(Gate.DATA, SubAgent.DATA, "G2: 스키마 테스트 통과"),
        Gate.CONTRACT: _checklist_executor(Gate.CONTRACT, SubAgent.TEST, "G3: 계약 테스트 통과"),
        Gate.BUILD: _checklist_executor(Gate.BUILD, SubAgent.BACKEND, "G4: 단위테스트 그린"),
        Gate.INTEGRATE: _integrate_executor(contract, consumer_refs),
        Gate.SHIP: _ship_executor(),
    }


def run_plan(spec: BuildSpec, adr: ADR) -> list[GateResult]:
    """Run G0 + G1 only."""
    pipeline = GatePipeline(spec)
    execs = default_executors(spec, adr)
    return pipeline.run_pipeline(execs, gates=[Gate.BRIEF, Gate.ARCHITECT])


def run_build(spec: BuildSpec, adr: ADR, gates: list[Gate] | None = None):
    """Run the requested gates (default all 7) through the enforcing pipeline."""
    pipeline = GatePipeline(spec)
    execs = default_executors(spec, adr)
    return pipeline.run_pipeline(execs, gates=gates)


def run_interactive_build(
    spec: BuildSpec,
    adr: ADR,
    injected: dict[Gate, dict],
    gates: list[Gate] | None = None,
):
    """대화형 구동 — run the pipeline with REAL subagent output injected per gate.

    This is the production entrypoint a Claude session uses after fanning out to
    the 5 subagents via the Agent tool: it passes each subagent's actual result
    (passed/evidence/artifacts/violations) into the enforcing pipeline. Code-gates
    with no injected result fall to require_agent_tool_executor (loud fail — no
    silent stub, no `claude -p` respawn). BRIEF/ARCHITECT keep their deterministic
    executors unless overridden. `injected[gate]` = {passed, evidence, notes?,
    violations?, artifacts?}."""
    from agent_appdev.driving import injected_executor, require_agent_tool_executor

    defaults = {Gate.BRIEF: _brief_executor(spec), Gate.ARCHITECT: _architect_executor(adr)}
    execs: dict = {}
    for gate in Gate:
        if gate in injected:
            d = injected[gate]
            execs[gate] = injected_executor(
                gate,
                bool(d.get("passed", True)),
                tuple(d.get("evidence", ())),
                d.get("notes", ""),
                tuple(d.get("violations", ())),
                d.get("artifacts"),
            )
        elif gate in defaults:
            execs[gate] = defaults[gate]
        else:
            execs[gate] = require_agent_tool_executor(gate)
    # C2 re-enforcement (self-review R6 D14): the maturity gate lives inside the
    # default _architect_executor, so INJECTING an ARCHITECT result would BYPASS it —
    # a stack newtech rated AVOID could be architected on. Mirror how the pipeline
    # re-checks code/ship gates regardless of executor claims: wrap the (injected)
    # ARCHITECT executor so maturity violations still demote it. The pipeline has no
    # ADR to do this itself, so the orchestrator (which has it) re-enforces here.
    if Gate.ARCHITECT in injected:
        _inner = execs[Gate.ARCHITECT]

        def _maturity_guarded(ctx, _inner=_inner, _adr=adr):
            result = _inner(ctx)
            viol = architect_maturity_violations(_adr)
            if viol and result.passed:
                return GateResult(
                    gate=Gate.ARCHITECT, passed=False,
                    evidence=result.evidence or ("maturity check ran",),
                    notes=(result.notes + " | maturity check FAILED").strip(" |"),
                    violations=result.violations + tuple(viol))
            return result

        execs[Gate.ARCHITECT] = _maturity_guarded
    return GatePipeline(spec).run_pipeline(execs, gates=gates)


def render_plan(spec: BuildSpec, adr: ADR, results: list[GateResult]) -> str:
    """Render the 1-page spec + ADR + gate status as the plan deliverable."""
    lines = [
        f"# agent_appdev 빌드 계획 — {spec.product}",
        "",
        "## G0 BRIEF — 1페이지 spec",
        f"- product: {spec.product}",
        f"- intel_ref: {spec.intel_ref}",
        f"- narrative_ref: {spec.narrative_ref}",
        f"- success_criteria: {spec.success_criteria}",
        f"- constraints: {', '.join(spec.constraints) or '(none)'}",
        "",
        "## G1 ARCHITECT — ADR",
        f"- decision: {adr.decision}",
        f"- rationale: {adr.rationale}",
        "- alternatives:",
    ]
    lines += [f"  - {a}" for a in adr.alternatives]
    lines += [f"- council_ref: {adr.council_ref or '(seam: 미연결)'}"]
    if adr.maturity_verdict is not None:  # C2
        mv = adr.maturity_verdict
        lines.append(f"- maturity_verdict: {mv.verdict} (newtech, source={mv.source_ref or 'n/a'})")
    if adr.falsifier or adr.review_date or adr.trigger:  # B2
        lines.append(
            f"- falsifier: {adr.falsifier or '(미설정 — RDU-034)'}"
            f" · review_date: {adr.review_date or '(미설정)'}"
            f" · trigger: {adr.trigger or '(미설정)'}")
    lines += ["", "## 게이트 상태"]
    for r in results:
        mark = "✅" if r.passed else "❌"
        lines.append(f"- {mark} {r.gate.name}: {r.notes}")
        if r.violations:
            lines += [f"    ⚠ {v}" for v in r.violations]
        af = diagnose_failure(r)
        if af is not None:
            lines.append(f"    → 다음 입력: {af.next_input}")
    if spec.acceptance:
        cov = requirement_coverage(spec.acceptance, results)
        lines += ["", f"## 요구 추적 (의도↔산출) — coverage {cov:.0%}"]
        for t in trace_requirements(spec.acceptance, results):
            mark = "✅" if t.delivered else "❌"
            by = f" ← {', '.join(t.by_gates)}" if t.by_gates else ""
            lines.append(f"- {mark} {t.criterion_id}: {t.statement}{by}")
    lines += ["", "## 다음 단계", "- G2~G6: `agent-appdev build \"<app>\" --intel <ref> --narrative <ref>`"]
    return "\n".join(lines)
