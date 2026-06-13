"""Domain models for the structured app-development orchestrator.

Guardrails are enforced *by type* here (BUILD_PROMPT §3), not by convention. The
"anti-sandcastle" rule — no step proceeds without the prior step being verified —
is the type system's job, so it cannot be skipped by a hurried caller:

  G1  선행 의존 강제   : BuildSpec rejects construction with an empty intel_ref or
                         narrative_ref (no coding without ground).
  G2  게이트 순서 강제 : GatePipeline refuses to run a gate until the prior gate's
                         GateResult.passed is True (enforced in pipeline.py).
  G3  증거 강제        : GateResult cannot be passed=True with empty evidence.

Naming follows ~/.claude/rules/naming-convention.md — domain nouns, no
Manager/Helper/Util/Handler/Service.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, Enum


class Gate(IntEnum):
    """The seven build gates, in mandatory order (BUILD_PROMPT §1).

    IntEnum so ordering is total and `gate_a < gate_b` expresses "comes before".
    The value IS the position — do not reorder without updating the pipeline.
    """

    BRIEF = 0      # G0: absorb intel + narrative -> 1-page spec
    ARCHITECT = 1  # G1: stack/boundary/data-flow decision -> ADR
    DATA = 2       # G2: data model / schema / migration -> schema tests
    CONTRACT = 3   # G3: API contract (types/errors) -> contract tests
    BUILD = 4      # G4: backend/frontend/server parallel impl -> unit tests
    INTEGRATE = 5  # G5: integration + e2e -> integration tests
    SHIP = 6       # G6: vibe-to-ship 7 quality bars

    @property
    def predecessor(self) -> "Gate | None":
        """The gate that must pass before this one may run (None for BRIEF)."""
        if self.value == 0:
            return None
        return Gate(self.value - 1)


class SubAgent(Enum):
    """The internal subagents (BUILD_PROMPT §2 + 2026-05-29 roster review). Each
    owns a responsibility boundary and a dedicated checklist (see subagents.py).

    SECURITY (6th, added after a 3-reviewer roster meeting): a cross-cutting audit
    owner. The original 5 each see one slice; none owned the *ASC-reject / secret-
    leak failure mode*, which spans every subagent's output and needs iOS-policy
    specialist knowledge — so it is a distinct owner, not a checklist bolt-on."""

    DATA = "data"
    BACKEND = "backend"
    FRONTEND = "frontend"
    SERVER = "server"
    TEST = "test"
    SECURITY = "security"


@dataclass(frozen=True)
class GateResult:
    """The outcome of running one gate.

    G3 증거 강제: `passed` cannot be True with empty `evidence`. Evidence is the
    observable proof of passing — test output, a checklist tally, an ADR id — so
    a gate can never report success it cannot back up. Enforced in __post_init__
    (constructing an unbacked pass raises, rather than silently lying)."""

    gate: Gate
    passed: bool
    evidence: tuple[str, ...] = field(default_factory=tuple)
    notes: str = ""
    violations: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.passed and not self.evidence:
            raise ValueError(
                f"GateResult({self.gate.name}): passed=True requires non-empty "
                "evidence (G3 증거 강제 — no unverified passes)."
            )
        # Normalise list -> tuple so the frozen instance is hashable/immutable.
        if isinstance(self.evidence, list):
            object.__setattr__(self, "evidence", tuple(self.evidence))
        if isinstance(self.violations, list):
            object.__setattr__(self, "violations", tuple(self.violations))


@dataclass(frozen=True)
class RequirementTrace:
    """One acceptance criterion's delivery status (요구↔산출 대조).

    `delivered` is True iff every gate in the criterion's satisfied_by passed; then
    `by_gates` names them. Surfaces whether what the caller requested actually made
    it through the gates (narrative 누수1: intent变형 침묵)."""

    criterion_id: str
    statement: str
    delivered: bool
    by_gates: tuple[str, ...] = field(default_factory=tuple)


def trace_requirements(
    acceptance: tuple["AcceptanceCriterion", ...],
    results: "list[GateResult]",
) -> tuple["RequirementTrace", ...]:
    """Map each acceptance criterion to the passed gate(s) that delivered it.

    Delivery requires the satisfying gates to have passed AND (L6) — when the
    criterion declares `evidence_keywords` — those gates' evidence to actually
    substantiate the statement, so the displayed coverage agrees with SHIP."""
    passed = frozenset(r.gate for r in results if r.passed)
    evidence_by_gate = {r.gate: r.evidence for r in results if r.passed}
    rows: list[RequirementTrace] = []
    for c in acceptance:
        gates_ok = bool(c.satisfied_by) and all(g in passed for g in c.satisfied_by)
        substantiated = True
        if gates_ok and c.evidence_keywords:
            ev = " ".join(
                e for g in c.satisfied_by for e in evidence_by_gate.get(g, ())
            ).lower()
            substantiated = all(kw.lower() in ev for kw in c.evidence_keywords)
        delivered = gates_ok and substantiated
        rows.append(RequirementTrace(
            criterion_id=c.id,
            statement=c.statement,
            delivered=delivered,
            by_gates=tuple(g.name for g in c.satisfied_by) if delivered else (),
        ))
    return tuple(rows)


def requirement_coverage(
    acceptance: tuple["AcceptanceCriterion", ...],
    results: "list[GateResult]",
) -> float:
    """Fraction of acceptance criteria delivered (1.0 when there are none)."""
    rows = trace_requirements(acceptance, results)
    if not rows:
        return 1.0
    return sum(1 for r in rows if r.delivered) / len(rows)


@dataclass(frozen=True)
class ActionableFailure:
    """A gate failure rephrased so the caller knows *what to do next*.

    LoudFailure tells what blocked; ActionableFailure adds the next input/fix that
    would unblock it (narrative 누수3: a failure that only says status:failed forces
    the caller into a guess-and-retry loop). `next_input` is heuristic, keyed off
    the violation signature."""

    gate: Gate
    what: str
    why: str
    next_input: str
    cause_grade: str = ""  # C4: FACT | INFERENCE | UNIDENTIFIED | SPURIOUS

    def __str__(self) -> str:
        head = f"{self.what} [{self.cause_grade}]" if self.cause_grade else self.what
        return f"{head}\n    원인: {self.why}\n    다음 입력: {self.next_input}"


_STATIC_PATTERNS = ("force_unwrap", "debug_print", "offmain_ui", "hardcoded_secret",
                    "offmain_actor", "missing_await")
_INFERENCE_MARKERS = ("drift", "contract", "unmapped", "not passed", "maturity")
_PROCESS_MARKERS = ("check ran", "replay unverified", "replay:")


def grade_failure_cause(result: GateResult) -> "str | None":
    """Grade the causal certainty of a gate failure (C4, appdev × causal-grader).

    diagnose_failure names a next step, but co-occurrence is not causation
    (RDU-023): a violation present at a failed gate is not proof it CAUSED the
    failure. This returns the grade so loud failure states its confidence — FACT
    (defect observed at a location), INFERENCE (real condition, causal role
    inferred), UNIDENTIFIED (nothing to infer from), SPURIOUS (only process markers,
    no real defect). None if the gate passed. Deterministic — keyed off the
    violation signature, never an LLM causal claim."""
    if result.passed:
        return None
    if not result.violations:
        return "UNIDENTIFIED"
    v = " ".join(result.violations).lower()
    if any(p in v for p in _STATIC_PATTERNS) or "undefined_symbol" in v:
        return "FACT"
    if all(any(m in viol.lower() for m in _PROCESS_MARKERS) for viol in result.violations):
        return "SPURIOUS"
    return "INFERENCE"


def diagnose_failure(result: GateResult) -> "ActionableFailure | None":
    """Turn a failed GateResult into an actionable next step (None if it passed).

    The next_input is chosen from the violation signature — undefined symbol,
    contract drift, unmapped acceptance, forbidden pattern, or bare evidence gap —
    so loud failure points at a fix, not a dead end. `cause_grade` (C4) marks how
    certain that cause is (FACT/INFERENCE/UNIDENTIFIED/SPURIOUS) so the next step
    is not mistaken for a proven root cause."""
    if result.passed:
        return None
    why = "; ".join(result.violations) if result.violations else (
        result.notes or "게이트가 통과 근거 없이 실패로 보고됨")
    v = " ".join(result.violations).lower()
    if "undefined_symbol" in v:
        next_input = ("선언 없는 타입을 정의하거나 참조를 수정 후 게이트 재실행 "
                      "(또는 누락 모듈 import).")
    elif "drift" in v or "contract" in v:
        next_input = ("단일 canonical 계약을 G3 CONTRACT 에 pin 하고, 드리프트한 "
                      "서브에이전트를 그 계약으로 loop-back 재태스크.")
    elif "unmapped" in v or "not passed" in v:
        next_input = ("각 미충족 acceptance criterion 을 통과한 게이트의 evidence 에 "
                      "매핑하거나, 해당 요구를 구현해 그 게이트를 통과시킴.")
    elif any(k in v for k in _STATIC_PATTERNS):
        next_input = "cite 된 파일:라인의 금지패턴을 수정 후 게이트 재실행."
    elif not result.evidence:
        next_input = "통과 주장을 뒷받침할 관찰가능 evidence 를 첨부 후 재실행 (G3 증거 강제)."
    else:
        next_input = f"{result.gate.name} 의 위반사항을 해소 후 재실행."
    return ActionableFailure(
        gate=result.gate, what=f"{result.gate.name} 게이트 실패", why=why, next_input=next_input,
        cause_grade=grade_failure_cause(result) or "")


_ALLOWED_VERDICTS = frozenset({"ADOPT", "TRIAL", "HOLD", "AVOID"})


@dataclass(frozen=True)
class MaturityVerdict:
    """newtech 의 curated-modernity 5게이트 판정 (C2, appdev × newtech).

    Lets the G1 ARCHITECT decision rest on *maturity evidence* instead of a static
    claim: the ADR rationale cites newtech's adoption verdict, and G1 refuses to
    architect on a stack newtech rated AVOID (no sandcastle on hype). HOLD is a
    caution; TRIAL/ADOPT proceed. An absent verdict is a no-op seam (mirrors
    council_ref) — deterministic, no LLM probability."""

    verdict: str  # ADOPT | TRIAL | HOLD | AVOID
    gate_scores: tuple[tuple[str, float], ...] = field(default_factory=tuple)
    source_ref: str = ""

    def __post_init__(self) -> None:
        clean = self.verdict.strip().upper()
        if not clean:
            raise ValueError("MaturityVerdict.verdict must be non-empty (newtech adoption verdict).")
        if clean not in _ALLOWED_VERDICTS:
            # anti-sandcastle: an unrecognised verdict must fail LOUD, not be silently
            # treated as non-blocking. Otherwise a typo'd 'AVOIDED'/'BLOCK'/'reject'
            # would make verdict_blocks_adoption False and let a newtech-rejected stack
            # be architected on (self-review R4 D9). Casing is tolerated (normalised).
            raise ValueError(
                f"MaturityVerdict.verdict {self.verdict!r} is not one of "
                f"{sorted(_ALLOWED_VERDICTS)} (newtech curated-modernity verdict)."
            )
        object.__setattr__(self, "verdict", clean)  # normalise so blocks_adoption/display agree
        if isinstance(self.gate_scores, dict):
            object.__setattr__(self, "gate_scores", tuple(self.gate_scores.items()))
        elif isinstance(self.gate_scores, list):
            object.__setattr__(self, "gate_scores", tuple(self.gate_scores))


def verdict_blocks_adoption(verdict: str) -> bool:
    """True if a newtech verdict should block architecting on that stack (AVOID)."""
    return verdict.strip().upper() == "AVOID"


@dataclass(frozen=True)
class ADR:
    """Architecture Decision Record (BUILD_PROMPT §3/§4). Persists a G1 decision
    so stack/boundary choices are auditable and their regret rate is learnable
    (ledger.adr_outcomes). `council_ref` is the seam for a wisdom-council session
    id when multi-perspective review backed the decision. `maturity_verdict` (C2)
    is the seam for newtech's curated-modernity verdict on the chosen stack."""

    decision: str
    rationale: str
    alternatives: tuple[str, ...] = field(default_factory=tuple)
    council_ref: str | None = None
    maturity_verdict: "MaturityVerdict | None" = None
    # B2 (falsifier-protocol on ADR, RDU-034): how this decision would be proven
    # wrong, the date to re-check it, and the trigger that invalidates it. Optional
    # so existing ADRs are unaffected; the ledger surfaces those that come due.
    falsifier: str = ""
    review_date: str = ""  # ISO YYYY-MM-DD
    trigger: str = ""

    def __post_init__(self) -> None:
        if not self.decision.strip():
            raise ValueError("ADR.decision must be non-empty.")
        if not self.rationale.strip():
            raise ValueError("ADR.rationale must be non-empty (decisions need a why).")
        if isinstance(self.alternatives, list):
            object.__setattr__(self, "alternatives", tuple(self.alternatives))


def architect_maturity_violations(adr: "ADR") -> tuple[str, ...]:
    """G1 maturity gate (C2): a stack newtech rated AVOID must not be architected
    on. Empty when there is no verdict (seam unused) or the verdict permits
    adoption — so it is backward compatible and never fabricates a block."""
    mv = adr.maturity_verdict
    if mv is None or not verdict_blocks_adoption(mv.verdict):
        return ()
    return (
        f"maturity: stack rests on newtech-AVOID tech (verdict={mv.verdict}, "
        f"source={mv.source_ref or 'n/a'}) — G1 거부 (하이프 위 모래성 방지).",
    )


def adr_missing_falsifier(adr: "ADR") -> bool:
    """B2/RDU-034 (falsifier-protocol generalized to ADR): a load-bearing decision
    should declare how it would be proven wrong. True when no falsifier is set."""
    return not adr.falsifier.strip()


def adr_due_for_review(adr: "ADR", today: str) -> bool:
    """True if the ADR's review_date (ISO YYYY-MM-DD) has arrived (today >= it).
    No review_date => never due (the decision set no evaluation horizon). ISO date
    strings compare lexicographically, so no clock/parse is needed (deterministic)."""
    rd = adr.review_date.strip()
    return bool(rd) and today >= rd


@dataclass(frozen=True)
class AcceptanceCriterion:
    """A single, checkable requirement the build must satisfy (Goal->Verify).

    `satisfied_by` names the gate(s) whose passing evidence proves this criterion.
    An empty `satisfied_by` is an *unmapped* criterion. SHIP refuses to pass while
    any acceptance criterion is unmapped or its gate(s) did not pass — this closes
    the loop the free-text `success_criteria` left open: a requirement that enters
    the spec must map to observable gate evidence, or SHIP fails.

    `evidence_keywords` closes a deeper leak (council 20260602 L6): a gate *passing*
    is orthogonal to whether its evidence *substantiates this statement*. When the
    caller supplies keywords, the satisfying gate's evidence must actually contain
    them — otherwise the criterion is mapped-but-unsubstantiated and SHIP fails.
    The caller declares the proof tokens; agent_appdev only enforces the link (틀
    강제자 role preserved — it does not invent the proof, it refuses to fake it)."""

    id: str
    statement: str
    satisfied_by: tuple[Gate, ...] = field(default_factory=tuple)
    evidence_keywords: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("AcceptanceCriterion.id must be non-empty.")
        if not self.statement.strip():
            raise ValueError("AcceptanceCriterion.statement must be non-empty.")
        if isinstance(self.satisfied_by, list):
            object.__setattr__(self, "satisfied_by", tuple(self.satisfied_by))
        if isinstance(self.evidence_keywords, list):
            object.__setattr__(self, "evidence_keywords", tuple(self.evidence_keywords))


def unsatisfied_acceptance(
    acceptance: tuple["AcceptanceCriterion", ...],
    passed_gates: frozenset[Gate],
    evidence_by_gate: "dict[Gate, tuple[str, ...]] | None" = None,
) -> tuple[str, ...]:
    """Acceptance criteria NOT yet satisfied, as human-readable lines.

    A criterion is satisfied iff `satisfied_by` is non-empty AND every gate it
    names is in `passed_gates` AND (L6 substantiation) — when `evidence_keywords`
    are declared and `evidence_by_gate` is supplied — that gate's evidence actually
    contains every keyword. Empty `satisfied_by` => unmapped => unsatisfied. An
    empty return tuple means every criterion is satisfied (SHIP may pass).

    `evidence_by_gate` is optional for backward compatibility: omit it and the
    substantiation check is skipped (gate-passed suffices, as before)."""
    out: list[str] = []
    for c in acceptance:
        if not c.satisfied_by:
            out.append(f"{c.id}: unmapped (no satisfied_by gate) — {c.statement}")
            continue
        missing = [g.name for g in c.satisfied_by if g not in passed_gates]
        if missing:
            out.append(f"{c.id}: gate(s) not passed {missing} — {c.statement}")
            continue
        if c.evidence_keywords and evidence_by_gate is not None:
            ev = " ".join(
                e for g in c.satisfied_by for e in evidence_by_gate.get(g, ())
            ).lower()
            absent = [kw for kw in c.evidence_keywords if kw.lower() not in ev]
            if absent:
                out.append(
                    f"{c.id}: evidence does not substantiate {absent} — {c.statement} "
                    "(게이트는 통과했으나 증거가 요구를 입증하지 못함)"
                )
    return tuple(out)


@dataclass(frozen=True)
class BuildSpec:
    """The 1-page spec produced at G0 BRIEF.

    G1 선행 의존 강제: `intel_ref` (prior art / existing similar product, from
    agent_intel) AND `narrative_ref` (motto / value / universe, from
    agent_narrative) are BOTH required. An empty either-one raises at
    construction — you cannot enter BRIEF without ground. This is the core
    anti-sandcastle gate: no coding starts on top of nothing."""

    product: str
    intel_ref: str
    narrative_ref: str
    success_criteria: str
    constraints: tuple[str, ...] = field(default_factory=tuple)
    acceptance: tuple[AcceptanceCriterion, ...] = field(default_factory=tuple)
    # C3: tokens the narrative/motto forbids — if any appears in the build's
    # evidence at SHIP, the product contradicts its own value and SHIP is demoted.
    coherence_forbidden: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.product.strip():
            raise ValueError("BuildSpec.product must be non-empty.")
        if not self.intel_ref.strip():
            raise ValueError(
                "BuildSpec.intel_ref is empty — G0 진입 거부. Provide prior-art "
                "intel (agent_intel Result ref) before building (모래성 방지)."
            )
        if not self.narrative_ref.strip():
            raise ValueError(
                "BuildSpec.narrative_ref is empty — G0 진입 거부. Provide the "
                "narrative (agent_narrative Result ref: motto/value/universe) "
                "before building (모래성 방지)."
            )
        if not self.success_criteria.strip():
            raise ValueError("BuildSpec.success_criteria must be non-empty (Goal->Verify).")
        if isinstance(self.constraints, list):
            object.__setattr__(self, "constraints", tuple(self.constraints))
        if isinstance(self.acceptance, list):
            object.__setattr__(self, "acceptance", tuple(self.acceptance))
        if isinstance(self.coherence_forbidden, list):
            object.__setattr__(self, "coherence_forbidden", tuple(self.coherence_forbidden))


def narrative_coherence_violations(
    forbidden: tuple[str, ...], evidence_texts: "list[str]"
) -> tuple[str, ...]:
    """Tokens the narrative/motto forbids that appear in the build's evidence — the
    product contradicting its own value (C3, coherence as a negative gate). This is
    the orthogonal twin of L6: L6 demands the build *substantiate* its criteria;
    this demands it *not contradict* the motto. Deterministic substring match (case-
    insensitive); empty `forbidden` => no violations (backward compatible)."""
    blob = " ".join(evidence_texts).lower()
    out: list[str] = []
    for tok in forbidden:
        if tok.strip() and tok.lower() in blob:
            out.append(
                f"coherence: build evidence contradicts motto — contains forbidden '{tok}'")
    return tuple(out)
