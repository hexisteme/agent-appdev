"""The gate pipeline — anti-sandcastle sequencing (BUILD_PROMPT §1, §3 G2).

A gate cannot run until its predecessor has passed. Each gate is executed by a
`GateExecutor` (a callable that drives a subagent and returns a GateResult);
this module is the deterministic harness that enforces order, evidence, and the
forbidden-pattern static check on code-producing gates. The executors are the
seam where real subagents (Agent tool / headless claude) plug in; tests and the
plan demo supply deterministic stubs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from agent_appdev.domain import (
    BuildSpec, Gate, GateResult, narrative_coherence_violations, unsatisfied_acceptance,
)
from agent_appdev.replay import ReplayConfig, replay_typecheck
from agent_appdev.static_checks import scan_files

# An executor receives the spec + the artifacts produced so far and returns a
# GateResult. Code-producing gates may attach produced files via the context.
GateExecutor = Callable[["GateContext"], GateResult]


@dataclass
class GateContext:
    """Mutable run state threaded through the pipeline. `artifacts` is the
    {path: source} map a BUILD gate produced — scanned by static_checks."""

    spec: BuildSpec
    results: dict[Gate, GateResult] = field(default_factory=dict)
    artifacts: dict[str, str] = field(default_factory=dict)

    def passed(self, gate: Gate) -> bool:
        r = self.results.get(gate)
        return bool(r and r.passed)


class GateBlockedError(RuntimeError):
    """Raised when a gate is attempted before its predecessor has passed."""


class GatePipeline:
    """Runs gates in mandatory order, blocking on any unverified predecessor.

    - G2 게이트 순서 강제: run_gate refuses if the predecessor has not passed.
    - G3 증거 강제: delegated to GateResult (cannot be passed without evidence).
    - G4 금지 패턴: after a code-producing gate, scan artifacts; any violation
      forces the result to failed (a "passing" gate with banned code is a lie).
    """

    # Gates that emit code and must clear the static forbidden-pattern check.
    # DATA included: a subagent's schema/test code is checked at its own gate, so
    # a violation is attributed precisely rather than surfacing later at BUILD.
    _CODE_GATES = frozenset({Gate.DATA, Gate.BUILD, Gate.INTEGRATE})

    def __init__(self, spec: BuildSpec, replay_config: "ReplayConfig | None" = None) -> None:
        # Constructing the context requires a valid BuildSpec — and BuildSpec's
        # __post_init__ already refused empty intel_ref/narrative_ref (G1).
        self.ctx = GateContext(spec=spec)
        # EvidenceReplay seam: None = advisory (skip, never blocks). The hub wires a
        # ReplayConfig (toolchain + iOS SDK + target) to make typecheck enforcing.
        self.replay_config = replay_config

    def run_gate(self, gate: Gate, executor: GateExecutor) -> GateResult:
        """Run one gate after verifying its predecessor passed."""
        pred = gate.predecessor
        if pred is not None and not self.ctx.passed(pred):
            raise GateBlockedError(
                f"{gate.name} blocked: predecessor {pred.name} has not passed "
                "(게이트 순서 강제 — 앞 게이트 검증 없이 진입 금지)."
            )
        result = executor(self.ctx)
        result = self._apply_static_check(gate, result)
        result = self._apply_acceptance_check(gate, result)
        result = self._apply_coherence_check(gate, result)
        result = self._apply_evidence_replay(gate, result)
        self.ctx.results[gate] = result
        return result

    def _apply_static_check(self, gate: Gate, result: GateResult) -> GateResult:
        """For code gates, fail the result if any forbidden pattern is present."""
        if gate not in self._CODE_GATES:
            return result
        if not self.ctx.artifacts:
            # A code gate passing with no scannable artifacts is claimed, not
            # verified — make the skipped scan visible (mirrors replay's
            # 'unverified' and ship's 'claimed, stub' honesty) so it cannot
            # masquerade as statically clean. Status is unchanged (the stub spine
            # still passes end-to-end); only the silent skip becomes loud.
            if result.passed:
                note = (result.notes
                        + " | static check skipped: no artifacts (claimed, not scanned)").strip(" |")
                return GateResult(gate=result.gate, passed=result.passed,
                                  evidence=result.evidence, notes=note,
                                  violations=result.violations)
            return result
        findings = scan_files(self.ctx.artifacts)
        if not findings:
            return result
        # Banned code present -> this gate cannot be a pass, regardless of what
        # the executor claimed. Demote to failed with the violations as proof.
        return GateResult(
            gate=gate,
            passed=False,
            evidence=result.evidence or ("static check ran",),
            notes=(result.notes + " | static check FAILED").strip(" |"),
            violations=tuple(str(v) for v in findings),
        )

    def _apply_acceptance_check(self, gate: Gate, result: GateResult) -> GateResult:
        """At SHIP, demote to failed if any acceptance criterion is unsatisfied.

        Closes the requirement loop: every spec.acceptance criterion must map to a
        passed gate's evidence, or SHIP cannot pass — regardless of what the
        executor claimed (same anti-sandcastle posture as the static check). A spec
        with no acceptance criteria is unaffected (backward compatible)."""
        if gate is not Gate.SHIP or not self.ctx.spec.acceptance:
            return result
        passed = frozenset(g for g, r in self.ctx.results.items() if r.passed)
        evidence_by_gate = {g: r.evidence for g, r in self.ctx.results.items() if r.passed}
        if result.passed:
            passed = passed | {Gate.SHIP}
            evidence_by_gate[Gate.SHIP] = result.evidence
        unmet = unsatisfied_acceptance(self.ctx.spec.acceptance, passed, evidence_by_gate)
        if not unmet:
            return result
        return GateResult(
            gate=Gate.SHIP,
            passed=False,
            evidence=result.evidence or ("acceptance check ran",),
            notes=(result.notes + " | acceptance check FAILED").strip(" |"),
            violations=unmet,
        )

    def _apply_coherence_check(self, gate: Gate, result: GateResult) -> GateResult:
        """At SHIP, demote if the build's evidence contains a token the narrative
        forbids (C3: coherence = no contradiction of the motto). The negative twin
        of the acceptance check — positive substantiation is L6, this is the
        anti-value gate. A spec with no coherence_forbidden is unaffected."""
        if gate is not Gate.SHIP or not self.ctx.spec.coherence_forbidden:
            return result
        texts = [e for r in self.ctx.results.values() for e in r.evidence]
        texts += list(result.evidence)
        viol = narrative_coherence_violations(self.ctx.spec.coherence_forbidden, texts)
        if not viol:
            return result
        return GateResult(
            gate=Gate.SHIP,
            passed=False,
            evidence=result.evidence or ("coherence check ran",),
            notes=(result.notes + " | coherence check FAILED").strip(" |"),
            violations=viol,
        )

    def _apply_evidence_replay(self, gate: Gate, result: GateResult) -> GateResult:
        """Replay a real typecheck over code-gate artifacts (EvidenceReplayGate).

        Advisory by default: with no ReplayConfig wired, replay is SKIPPED and only
        annotates the gate — it never blocks green (a missing build env must not
        cause false failures). When the hub wires a real toolchain+SDK+target, a
        genuine typecheck failure demotes the gate (the hub vouches the env, so the
        failure is real). Upgrades evidence from claimed to verified on pass."""
        if gate not in self._CODE_GATES or not self.ctx.artifacts or not result.passed:
            return result
        rr = replay_typecheck(self.ctx.artifacts, self.replay_config)
        if rr.is_skip:
            note = (result.notes + f" | replay unverified: {rr.reason}").strip(" |")
            return GateResult(gate=result.gate, passed=result.passed,
                              evidence=result.evidence, notes=note,
                              violations=result.violations)
        if rr.ok:
            note = (result.notes + " | replay: typecheck OK").strip(" |")
            return GateResult(gate=result.gate, passed=True,
                              evidence=result.evidence + ("typecheck replay: OK",),
                              notes=note, violations=result.violations)
        # failed — configured env, real typecheck error -> demote (anti-sandcastle).
        return GateResult(gate=result.gate, passed=False,
                          evidence=result.evidence or ("typecheck replay ran",),
                          notes=(result.notes + " | replay: typecheck FAILED").strip(" |"),
                          violations=result.violations + rr.errors)

    def run_pipeline(
        self, executors: dict[Gate, GateExecutor], gates: list[Gate] | None = None
    ) -> list[GateResult]:
        """Run the requested gates (default: all 7) in order, stopping at the
        first failure (a failed gate locks every gate after it)."""
        order = gates if gates is not None else list(Gate)
        order = sorted(order, key=lambda g: g.value)
        out: list[GateResult] = []
        for gate in order:
            executor = executors.get(gate)
            if executor is None:
                raise KeyError(f"no executor supplied for gate {gate.name}")
            result = self.run_gate(gate, executor)
            out.append(result)
            if not result.passed:
                break  # 실패 시 다음 게이트 잠금
        return out
