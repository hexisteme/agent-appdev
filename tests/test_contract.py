"""5 서브에이전트 계약 위반 통합 차단 (BUILD_PROMPT §2 last line, §8)."""

from agent_appdev.domain import BuildSpec, Gate
from agent_appdev.orchestrator import _integrate_executor
from agent_appdev.pipeline import GateContext
from agent_appdev.subagents import (
    ApiContract,
    ApiEndpoint,
    ContractDeclaration,
    ROLES,
    SubAgent,
    check_contract_compatibility,
    detect_contract_violations,
    detect_signature_drift,
    render_role_markdown,
)


def _contract():
    return ApiContract(
        version="v1",
        endpoints=(
            ApiEndpoint("getEntry", "GET", "EntryQuery", "LedgerEntry", ("NotFound",)),
            ApiEndpoint("createEntry", "POST", "EntryDraft", "LedgerEntry", ("ValidationError",)),
        ),
    )


def test_every_subagent_has_a_role():
    """Every SubAgent enum member has a role (prompt + checklist). Count is not
    hardcoded — roster grew 5->6 (security) after the 2026-05-29 review."""
    assert set(ROLES.keys()) == set(SubAgent)
    for role in ROLES.values():
        assert role.prompt and role.checklist


def test_ship_gate_has_an_owner():
    """SHIP was an orchestrator stub; roster review assigned it to FRONTEND."""
    owners = [a for a, r in ROLES.items() if Gate.SHIP in r.owns_gates]
    assert SubAgent.FRONTEND in owners


def test_security_is_cross_cutting():
    sec = ROLES[SubAgent.SECURITY]
    assert Gate.BUILD in sec.owns_gates and Gate.SHIP in sec.owns_gates


def test_no_violation_when_refs_known():
    c = _contract()
    refs = {"frontend": ["getEntry", "createEntry"], "backend": ["createEntry"]}
    assert detect_contract_violations(c, refs) == []


def test_violation_when_consumer_refs_unknown_endpoint():
    c = _contract()
    refs = {"frontend": ["getEntry", "deleteEntry"]}  # deleteEntry not in contract
    violations = detect_contract_violations(c, refs)
    assert len(violations) == 1
    assert "deleteEntry" in violations[0]


def test_removed_endpoint_is_breaking():
    old = _contract()
    new = ApiContract(version="v2", endpoints=(old.endpoints[0],))  # dropped createEntry
    breaks = check_contract_compatibility(old, new)
    assert any("createEntry" in b and "removed" in b for b in breaks)


def test_signature_change_is_breaking():
    old = _contract()
    changed = ApiEndpoint("getEntry", "GET", "EntryQuery", "EntryDTO", ("NotFound",))
    new = ApiContract(version="v2", endpoints=(changed, old.endpoints[1]))
    breaks = check_contract_compatibility(old, new)
    assert any("getEntry" in b and "signature" in b for b in breaks)


def test_integrate_gate_blocked_on_violation():
    spec = BuildSpec(product="앱", intel_ref="i", narrative_ref="n", success_criteria="s")
    ctx = GateContext(spec=spec)
    c = _contract()
    bad_refs = {"frontend": ["getEntry", "ghostEndpoint"]}
    result = _integrate_executor(c, bad_refs)(ctx)
    assert result.passed is False
    assert result.violations


def _async_contract():
    """Canonical: async endpoints (the G3 decision the orchestrator pins)."""
    return ApiContract("v1", (
        ApiEndpoint("listLedgerEntries", "GET", "LedgerQuery", "LedgerEntryPage",
                    ("Unauthorized",), is_async=True),
        ApiEndpoint("createLedgerEntry", "POST", "LedgerEntryDraft", "LedgerEntry",
                    ("ValidationError",), is_async=True),
    ))


def test_signature_drift_none_when_declarations_match():
    c = _async_contract()
    decls = [ContractDeclaration(SubAgent.FRONTEND, "consumer", c.endpoints)]
    assert detect_signature_drift(c, decls) == []


def test_signature_drift_catches_async_mismatch():
    """Name matches, but a subagent declared the endpoint sync — name-level
    passes, signature-level catches it."""
    c = _async_contract()
    # backend declared the SAME names but SYNC (is_async=False) — the live drift.
    sync_eps = tuple(
        ApiEndpoint(e.name, e.method, e.request_type, e.response_type, e.errors, is_async=False)
        for e in c.endpoints
    )
    decls = [ContractDeclaration(SubAgent.BACKEND, "producer", sync_eps)]
    # name-level sees no problem
    assert detect_contract_violations(c, {"backend": [e.name for e in sync_eps]}) == []
    # signature-level catches the sync/async drift
    drift = detect_signature_drift(c, decls)
    assert len(drift) == 2
    assert all("signature drift" in d for d in drift)


def test_signature_drift_catches_type_mismatch():
    c = _async_contract()
    # consumer used a different response type ([LedgerEntry] vs LedgerEntryPage)
    drifted = (ApiEndpoint("listLedgerEntries", "GET", "LedgerQuery", "[LedgerEntry]",
                           ("Unauthorized",), is_async=True),)
    decls = [ContractDeclaration(SubAgent.TEST, "consumer", drifted)]
    drift = detect_signature_drift(c, decls)
    assert len(drift) == 1
    assert "resp=" in drift[0]


def test_signature_drift_unknown_endpoint():
    c = _async_contract()
    decls = [ContractDeclaration(SubAgent.FRONTEND, "consumer",
                                 (ApiEndpoint("deleteLedger", "DELETE", "X", "Y", (), True),))]
    drift = detect_signature_drift(c, decls)
    assert len(drift) == 1
    assert "unknown endpoint" in drift[0]


def test_render_role_markdown():
    md = render_role_markdown(ROLES[SubAgent.DATA])
    assert "# Subagent: data" in md
    assert "관계 누락 0" in md
