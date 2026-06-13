"""agent_appdev — structured app-development orchestrator.

Philosophy (mirrors agent_money / agent_realestate): app development is NOT
sandcastle-stacking. It is gated, evidence-driven, contract-bound construction.

Guardrails (non-negotiable, enforced *by type* in domain.py — never by convention):
  - G0 cannot start without intel_ref AND narrative_ref (no coding without ground).
  - A later gate cannot run until the prior gate's GateResult.passed is True.
  - GateResult.passed cannot be True with empty evidence (no unverified passes).
  - Forbidden patterns (force-unwrap `!`, off-main-thread UI, debug `print`,
    hardcoded secrets) are caught by static_checks, not by reviewer goodwill.
  - The 5 subagents are bound by the G3 API contract — a contract violation
    blocks integration (one side's change cannot silently break the whole).
"""

__version__ = "0.1.0"
