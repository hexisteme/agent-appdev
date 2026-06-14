> 🌐 **English** · [한국어](README.ko.md)

# agent_appdev — deterministic gate-pipeline orchestrator for app development

**Build apps on a pipeline, not a sandcastle.** `agent_appdev` is a deterministic
orchestrator that drives app development through **seven gates where each step is
*type-blocked* from advancing until the previous one is verified with evidence.**
No grounding → no code. No evidence → no pass. No contract → no integration.

It generalizes the *backtest-first* principle to all of app development: every gate
has an *observable pass condition*, and a failure locks the next gate.

## Why gates? (anti-sandcastle)

Most AI codegen stacks let you pour code on top of unverified assumptions — a
sandcastle. `agent_appdev` makes that structurally impossible: the guardrails are
enforced by the type system, not by convention.

```
G0 BRIEF      absorb intel (prior art) + narrative (value/world) → 1-page spec   (refused if either is empty)
G1 ARCHITECT  council + 5-gate curated-modernity filter → persisted ADR
G2 DATA       models · schema · migrations → schema tests
G3 CONTRACT   API contract (types · errors) → contract tests
G4 BUILD      backend / frontend / server in parallel → unit tests green + forbidden-pattern static checks
G5 INTEGRATE  integration + e2e → integration blocked on any contract violation
G6 SHIP-GATE  7 quality bars (first-entry · error · empty · loading · a11y · polish · reference)
```

## Guardrails enforced by types (`domain.py`)

- **Prerequisite dependency** — `BuildSpec` cannot be constructed with an empty
  `intel_ref` / `narrative_ref` → groundless coding is blocked.
- **Gate ordering** — `GatePipeline` refuses to run a gate unless the prior gate
  `passed`.
- **Evidence required** — a `GateResult.passed=True` cannot be constructed with empty
  `evidence` → a pass without verification is impossible.
- **Forbidden patterns** — force-unwrap `!`, off-main-thread UI, debug `print`, and
  hardcoded secrets are detected statically by `static_checks` and auto-demote the
  code gate.

## Six subagents (5 core responsibilities + cross-cutting security)

| Subagent | Responsibility | Gate checklist core |
|---|---|---|
| **data** | models · schema · migrations | 0 missing relations, reversible migrations, 0 transaction loss |
| **backend** | domain logic · API impl | external calls in try/except, input validation, determinism, 0 force-unwrap |
| **frontend** | UI · state · interaction | 4 states (first/error/empty/loading), accessibility, main-thread UI |
| **server** | infra · deploy · secrets | secrets in env only, healthcheck, rollback, .env chmod 600 |
| **test** | unit · integration · e2e | per-gate green enforced, regression fixtures, TDD red-first |
| **security** (cross-cutting) | secret · privacy · policy audit | 0 secret static-scan hits, Required Reasons 1:1, PrivacyManifest |

Subagent boundaries *are* the G3 API contract. A change on one side that violates the
contract **blocks integration** (`detect_contract_violations` /
`check_contract_compatibility`).

## Quick start

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/pytest -q

# G0~G1: spec + ADR
.venv/bin/agent-appdev plan "expense app" --intel results/i.json --narrative results/n.json

# two-phase build: lock the G3 contract, then fan out
.venv/bin/agent-appdev contract-lock "expense app" --intel i.json --narrative n.json \
  && .venv/bin/agent-appdev build "expense app" --intel i.json --narrative n.json --gates build,integrate,ship

# close the learning loop after a build
.venv/bin/agent-appdev outcome --build <id> --score <0..1>
```

Full reference: [USAGE.md](USAGE.md). **Zero dependencies** (stdlib only — the
deterministic core logic carries no third-party surface).

## License

See repository for license details.
