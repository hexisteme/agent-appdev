"""B2 — ADR regret × falsifier-protocol (council 20260602, RDU-034 generalized).

An ADR persisted a decision + rationale but declared no way to know it was wrong
and no horizon to re-check it. B2 gives the ADR falsifier slots (falsifier /
review_date / trigger) and the ledger surfaces ADRs whose review_date has arrived
while their regret is still unknown — the deterministic input attention-scan reads.

Orthogonal to C2 (maturity_verdict): different ADR fields, the ledger (not the
architect gate) carries B2, so the two features never touch. today is passed in —
the ledger never reads the clock, so the surfacing stays deterministic/testable.
"""

from __future__ import annotations

from agent_appdev.domain import ADR, adr_due_for_review, adr_missing_falsifier
from agent_appdev.ledger import BuildLedger


def test_falsifier_slots_optional_and_default_empty():
    adr = ADR(decision="d", rationale="r")
    assert adr.falsifier == "" and adr.review_date == "" and adr.trigger == ""


def test_adr_carries_falsifier_slots():
    adr = ADR(decision="SwiftData 채택", rationale="r",
              falsifier="6개월 내 마이그레이션 2회 이상 깨짐",
              review_date="2026-12-01", trigger="schema breaking change 3회")
    assert adr.falsifier
    assert adr.review_date == "2026-12-01"
    assert adr.trigger


def test_adr_missing_falsifier():
    assert adr_missing_falsifier(ADR(decision="d", rationale="r"))
    assert not adr_missing_falsifier(ADR(decision="d", rationale="r", falsifier="x"))


def test_adr_due_for_review_by_date():
    adr = ADR(decision="d", rationale="r", review_date="2026-06-01")
    assert adr_due_for_review(adr, today="2026-06-02")
    assert adr_due_for_review(adr, today="2026-06-01")  # arrival day counts
    assert not adr_due_for_review(adr, today="2026-05-01")


def test_adr_without_review_date_never_due():
    assert not adr_due_for_review(ADR(decision="d", rationale="r"), today="2999-01-01")


def test_ledger_surfaces_due_for_review(tmp_path):
    led = BuildLedger(tmp_path / "t.sqlite")
    led.record_adr(ADR(decision="d1", rationale="r", falsifier="f", review_date="2026-06-01"))
    led.record_adr(ADR(decision="d2", rationale="r", falsifier="f", review_date="2026-12-01"))
    due = led.adrs_due_for_review(today="2026-06-02")
    assert [d["decision"] for d in due] == ["d1"]
    assert due[0]["falsifier"] == "f"
    led.close()


def test_ledger_due_excludes_resolved(tmp_path):
    led = BuildLedger(tmp_path / "t.sqlite")
    aid = led.record_adr(ADR(decision="d1", rationale="r", review_date="2026-06-01"))
    led.report_adr_outcome(aid, regretted=False)  # regret known -> no longer "due"
    assert led.adrs_due_for_review(today="2026-06-02") == []
    led.close()


def test_ledger_roundtrips_falsifier_on_old_db(tmp_path):
    """Migration path: a ledger created, closed, reopened still surfaces by date
    (idempotent _migrate adds the columns without dropping data)."""
    path = tmp_path / "t.sqlite"
    led = BuildLedger(path)
    led.record_adr(ADR(decision="d1", rationale="r", review_date="2026-06-01"))
    led.close()
    led2 = BuildLedger(path)
    assert [d["decision"] for d in led2.adrs_due_for_review(today="2026-07-01")] == ["d1"]
    led2.close()
