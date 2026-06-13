"""The six internal subagents (5 core + cross-cutting security) and the G3 contract that binds the core five.

Each subagent is a *role prompt + dedicated checklist* (BUILD_PROMPT §2). The
role prompts are also emitted to subagents/*.md as the human-facing deliverable.
At runtime a gate executor drives a subagent either via the Claude Code Agent
tool or a headless `claude -p` call; this module supplies the prompt and the
observable checklist its output must satisfy.

The G3 API contract is the glue: data/backend/frontend/server/test agree on a
typed set of endpoints. If a consumer references an endpoint the contract does
not define — or a producer makes a breaking change to one — integration is
blocked (detect_contract_violations / check_contract_compatibility).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agent_appdev.domain import Gate, SubAgent


@dataclass(frozen=True)
class SubAgentRole:
    """A subagent's responsibility boundary, its gate ownership, the role prompt
    that drives it, and the observable checklist its output must pass."""

    agent: SubAgent
    responsibility: str
    owns_gates: tuple[Gate, ...]
    prompt: str
    checklist: tuple[str, ...]


# --- Role definitions (BUILD_PROMPT §2 table) -----------------------------------

ROLES: dict[SubAgent, SubAgentRole] = {
    SubAgent.DATA: SubAgentRole(
        agent=SubAgent.DATA,
        responsibility="모델·스키마·마이그레이션·정합성",
        owns_gates=(Gate.DATA,),
        prompt=(
            "You are the DATA subagent of agent_appdev. You own the data model, "
            "schema, and migrations. Design entities using the project's domain "
            "glossary (no Manager/Helper/Util). Every relationship must be "
            "explicit; every migration must be reversible; no transaction may be "
            "silently lost (ios-swiftdata-integrity 정신). Output the schema plus "
            "schema tests that prove these properties — passing test output is "
            "your evidence for the DATA gate."
        ),
        checklist=(
            "관계 누락 0 (every @Model relationship declared both directions)",
            "마이그레이션 가역 (each migration has a tested down-path)",
            "트랜잭션 손실 0 (no write path drops on conflict)",
            "도메인 단어 사용 (no Manager/Helper/Util/Handler/Service)",
        ),
    ),
    SubAgent.BACKEND: SubAgentRole(
        agent=SubAgent.BACKEND,
        responsibility="도메인 로직·API 구현·검증",
        owns_gates=(Gate.BUILD,),
        prompt=(
            "You are the BACKEND subagent of agent_appdev. You implement domain "
            "logic and the API endpoints declared in the G3 contract — never "
            "endpoints outside it. Every external call is wrapped in try/except "
            "(loud failure, no silent swallow). Validate every input. Core logic "
            "is deterministic (numbers come from code, not an LLM). No force "
            "unwraps. Output the implementation plus unit tests; green tests are "
            "your evidence for the BUILD gate."
        ),
        checklist=(
            "모든 외부호출 try/except (loud failure)",
            "입력 검증 (every endpoint validates its request type)",
            "결정론 핵심로직 (numbers from code, re-runnable test fixes them)",
            "강제언래핑 0 (static_checks force_unwrap = 0)",
            "계약 준수 (only G3 contract endpoints implemented)",
        ),
    ),
    SubAgent.FRONTEND: SubAgentRole(
        agent=SubAgent.FRONTEND,
        responsibility="UI·상태·인터랙션 + SHIP 품질바 (vibe-to-ship)",
        owns_gates=(Gate.BUILD, Gate.SHIP),  # owns SHIP: it is the user-facing surface
        prompt=(
            "You are the FRONTEND subagent of agent_appdev. At BUILD you build the "
            "UI, its state, and interactions against the G3 contract: every screen "
            "ships all four states (first-entry, error, empty, loading), meets the "
            "accessibility baseline (Dynamic Type, contrast, labels), and mutates UI "
            "only on the main thread. At SHIP — which you OWN (roster review "
            "2026-05-29: the user-facing surface is the natural ship-readiness "
            "judge) — you evaluate the vibe-to-ship 7 quality bars as observable "
            "pass conditions. Your evidence is the state matrix (BUILD) and the "
            "per-bar verdict (SHIP)."
        ),
        checklist=(
            "첫진입/에러/빈상태/로딩 4상태 완비 (per screen) — BUILD",
            "접근성 baseline (Dynamic Type · contrast · labels) — BUILD",
            "메인스레드 UI (no off-main mutation; static_checks offmain_ui = 0) — BUILD",
            "계약 준수 (consumes only G3 contract endpoints) — BUILD",
            "SHIP 품질바: 첫진입·에러·빈상태·로딩·접근성·폴리시·reference taste 7개 관찰가능 통과",
            "스크린샷/메타데이터가 현재 UI 와 일치 (stale 아님) — SHIP",
        ),
    ),
    SubAgent.SERVER: SubAgentRole(
        agent=SubAgent.SERVER,
        responsibility="인프라·배포·환경·시크릿",
        owns_gates=(Gate.BUILD,),
        prompt=(
            "You are the SERVER subagent of agent_appdev. You own infra, deploy, "
            "environment, and secrets. Secrets come from env only — zero "
            "hardcoded keys (static_checks hardcoded_secret = 0). Provide a "
            "healthcheck and a rollback path. .env must be gitignored and "
            "chmod 600. Output the deploy config plus a healthcheck/rollback "
            "checklist; that checklist is your evidence for the BUILD gate."
        ),
        checklist=(
            "시크릿 env만 (하드코딩 0; static_checks hardcoded_secret = 0)",
            "헬스체크 존재 (observable up/down endpoint)",
            "롤백 경로 (documented + tested revert)",
            ".env gitignore + chmod 600",
        ),
    ),
    SubAgent.SECURITY: SubAgentRole(
        agent=SubAgent.SECURITY,
        responsibility="시크릿·프라이버시·정책 횡단 audit (ASC-reject / 키-누수 실패모드)",
        owns_gates=(Gate.BUILD, Gate.SHIP),  # cross-cutting: pre-gate scan + ship-gate policy
        prompt=(
            "You are the SECURITY subagent of agent_appdev — a *cross-cutting* "
            "auditor (roster review 2026-05-29). The other subagents each see one "
            "slice; you read across ALL of their outputs for the failure mode none "
            "of them owns: ASC rejection and secret leakage. At BUILD you statically "
            "scan the whole tree for hardcoded secrets and verify keys come from env "
            "(ASC API key via fastlane/.env, .p8 outside the repo). At SHIP you "
            "verify the iOS policy surface: PrivacyManifest present, Required Reasons "
            "API mapped 1:1 to used APIs, permission priming minimal, data-collection "
            "declaration consistent. Your evidence is the scan output + the "
            "policy-mapping table — empty findings is the pass."
        ),
        checklist=(
            "시크릿 정적 스캔 0건 (소스 트리 전체; static_checks hardcoded_secret + grep)",
            "키 env 주입 (ASC_KEY_ID/ISSUER/FILEPATH; .p8 repo 밖; fastlane/.env gitignored)",
            "PrivacyManifest 존재 + NSPrivacyAccessedAPITypes 비어있지 않음",
            "Required Reasons API 1:1 매핑 (사용 API ↔ xcprivacy, 미매핑 0)",
            "권한 프라이밍 최소 (cold-launch 요청 없음, 사용 직전 contextual)",
            "데이터 최소수집 선언 일치 (ASC Data Practice ↔ 실제 수집 코드)",
            "ASCJwt exp ≤ 1200초 hard cap (RDU-090)",
        ),
    ),
    SubAgent.TEST: SubAgentRole(
        agent=SubAgent.TEST,
        responsibility="단위·통합·e2e·재현성",
        owns_gates=(Gate.DATA, Gate.CONTRACT, Gate.BUILD, Gate.INTEGRATE),
        prompt=(
            "You are the TEST subagent of agent_appdev. You write the failing "
            "test FIRST (TDD red), then it is made green. You own per-gate green "
            "enforcement: a gate cannot pass without your test output as "
            "evidence. You maintain regression fixtures so a fixed bug stays "
            "fixed. Output is test code plus its run output — that output is the "
            "evidence every other gate cites."
        ),
        checklist=(
            "게이트별 그린 강제 (each gate's evidence is real test output)",
            "회귀 fixture (every fixed bug has a guarding test)",
            "구현 전 실패 테스트 먼저 (TDD red -> green)",
            "재현성 (deterministic; same input -> same result)",
        ),
    ),
}


# --- G3 API contract ------------------------------------------------------------

@dataclass(frozen=True)
class ApiEndpoint:
    """One typed endpoint in the inter-subagent contract. `name` is the stable
    key both producer (backend) and consumer (frontend) reference. `is_async`
    captures the sync/async dimension — the exact axis the live demo's subagents
    diverged on (backend sync vs frontend/test async) that name-level checks miss.

    `semantics` closes a deeper drift (council 20260602 L4): two subagents can
    agree on every *type* yet diverge on *meaning* — `amount_unit:cents` vs
    `:dollars`, a nullable contract, list ordering/dedup, or an enum member rename
    that keeps the same arity. Type equality is not contract equality. Declared
    semantic tokens are part of the fingerprint, so meaning drift blocks INTEGRATE
    too. Default empty => no behavior change for endpoints that don't declare it."""

    name: str
    method: str
    request_type: str
    response_type: str
    errors: tuple[str, ...] = field(default_factory=tuple)
    is_async: bool = False
    semantics: tuple[str, ...] = field(default_factory=tuple)

    def signature(self) -> tuple:
        """The breaking-change fingerprint — changing any part is incompatible."""
        return (self.name, self.method, self.request_type, self.response_type,
                tuple(self.errors), self.is_async, tuple(self.semantics))


@dataclass(frozen=True)
class ApiContract:
    """The frozen G3 agreement. Built at CONTRACT gate, before BUILD. A consumer
    that references an endpoint not here, or a producer that changes a signature,
    is a contract violation that blocks INTEGRATE."""

    version: str
    endpoints: tuple[ApiEndpoint, ...]

    def endpoint_names(self) -> frozenset[str]:
        return frozenset(e.name for e in self.endpoints)

    def by_name(self) -> dict[str, ApiEndpoint]:
        return {e.name: e for e in self.endpoints}


def detect_contract_violations(
    contract: ApiContract, consumer_refs: dict[str, list[str]]
) -> list[str]:
    """Return violations where a subagent references an endpoint the contract
    does not define. `consumer_refs` maps a subagent name -> endpoint names it
    uses. Any unknown reference blocks integration (BUILD_PROMPT §2 last line)."""
    known = contract.endpoint_names()
    violations: list[str] = []
    for who, refs in consumer_refs.items():
        for ref in refs:
            if ref not in known:
                violations.append(
                    f"{who} references undefined endpoint '{ref}' "
                    f"(not in contract {contract.version}) — integration blocked."
                )
    return violations


@dataclass(frozen=True)
class ContractDeclaration:
    """A subagent's *structured declaration* of how it uses the contract: the
    endpoints it produces or consumes, with the signatures it actually used.

    Declared as data (not parsed from source), so the orchestrator can verify
    signature consistency across heterogeneous subagent outputs without a
    language parser. This is what closes the name-level gap: two subagents can
    agree on an endpoint *name* yet diverge on async/sync, request, or response
    types — caught only by comparing declared signatures to the canonical."""

    subagent: SubAgent
    role: str  # "producer" | "consumer"
    endpoints: tuple[ApiEndpoint, ...]


def detect_signature_drift(
    canonical: ApiContract, declarations: list[ContractDeclaration]
) -> list[str]:
    """Cross-check each subagent's declared endpoint signatures against the
    canonical G3 contract. Flags every endpoint whose declared signature drifts
    (method / request / response / errors / async) — the integration defect the
    name-level `detect_contract_violations` cannot see. A non-empty result blocks
    INTEGRATE: the build is contract-inconsistent across subagents."""
    canon = canonical.by_name()
    drift: list[str] = []
    for decl in declarations:
        for ep in decl.endpoints:
            ref = canon.get(ep.name)
            if ref is None:
                drift.append(
                    f"{decl.subagent.value}({decl.role}) declares unknown endpoint "
                    f"'{ep.name}' (not in contract {canonical.version})"
                )
                continue
            if ep.signature() != ref.signature():
                drift.append(
                    f"{decl.subagent.value}({decl.role}) '{ep.name}' signature drift: "
                    f"declared(async={ep.is_async}, req={ep.request_type}, "
                    f"resp={ep.response_type}, semantics={tuple(ep.semantics)}) != "
                    f"canonical(async={ref.is_async}, req={ref.request_type}, "
                    f"resp={ref.response_type}, semantics={tuple(ref.semantics)})"
                )
    return drift


def check_contract_compatibility(old: ApiContract, new: ApiContract) -> list[str]:
    """Return breaking changes between two contract versions: a removed endpoint
    or a changed signature. Breaking changes block integration until consumers
    are reconciled (one side's change cannot silently break the whole)."""
    breaks: list[str] = []
    old_map, new_map = old.by_name(), new.by_name()
    for name, old_ep in old_map.items():
        if name not in new_map:
            breaks.append(f"endpoint '{name}' removed (was in {old.version}) — breaking.")
        elif old_ep.signature() != new_map[name].signature():
            breaks.append(
                f"endpoint '{name}' signature changed {old.version}->{new.version} — breaking."
            )
    return breaks


def render_role_markdown(role: SubAgentRole) -> str:
    """Render a role as the subagents/<name>.md deliverable."""
    gates = ", ".join(g.name for g in role.owns_gates)
    lines = [
        f"# Subagent: {role.agent.value}",
        "",
        f"**책임**: {role.responsibility}",
        f"**소유 게이트**: {gates}",
        "",
        "## Role prompt",
        "",
        role.prompt,
        "",
        "## 게이트 체크리스트 (관찰 가능한 통과 조건)",
        "",
    ]
    lines += [f"- [ ] {item}" for item in role.checklist]
    lines.append("")
    return "\n".join(lines)
