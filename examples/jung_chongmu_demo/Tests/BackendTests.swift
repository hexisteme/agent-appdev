// FILE: Tests/BackendTests.swift
// 산출: agent_appdev BACKEND 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import XCTest
@testable import Backend

final class BackendTests: XCTestCase {

    private var selfMember: HouseholdMember {
        HouseholdMember(id: UUID(), name: "나", role: .selfMember)
    }

    private func makeStore(entries: [LedgerEntry] = [], closedMonths: Set<String> = []) -> LedgerStore {
        LedgerStore(currentMember: selfMember, initialEntries: entries, closedMonths: closedMonths)
    }

    private func makeDraft(amount: Decimal = 10000, category: String = "식비",
                           owner: HouseholdMember.MemberRole = .selfMember) -> LedgerEntryDraft {
        LedgerEntryDraft(amount: amount, category: category, owner: owner, date: Date())
    }

    // compute_split 결정론
    func test_computeSplit_sameInputSameOutput_determinism() {
        let rule = SplitRule(selfRatio: 0.3, partnerRatio: 0.7)
        let total: Decimal = 123456
        var results: [(Decimal, Decimal)] = []
        for _ in 0..<5 {
            results.append(MonthCloseDomain.compute_split(totalSpent: total, splitRule: rule))
        }
        let first = results[0]
        for result in results.dropFirst() {
            XCTAssertEqual(result.0, first.0, "결정론: selfShare 항상 동일")
            XCTAssertEqual(result.1, first.1, "결정론: partnerShare 항상 동일")
        }
    }

    func test_computeSplit_unequalRule_sumEqualsTotal() {
        let rule = SplitRule(selfRatio: 0.7, partnerRatio: 0.3)
        let total: Decimal = 99999
        let (selfShare, partnerShare) = MonthCloseDomain.compute_split(totalSpent: total, splitRule: rule)
        XCTAssertEqual(selfShare + partnerShare, total, "반올림 오차 없이 합산")
    }

    // ValidationError throw
    func test_createLedgerEntry_negativeAmount_throwsValidationError() {
        let store = makeStore()
        XCTAssertThrowsError(try store.createLedgerEntry(makeDraft(amount: -1))) { error in
            guard case .validationError(let field, _) = error as? LedgerServiceError else {
                return XCTFail("validationError 기대")
            }
            XCTAssertEqual(field, "amount")
        }
    }

    func test_runMonthClose_invalidRatioSum_throwsValidationError() {
        let store = makeStore()
        let badRule = SplitRule(selfRatio: 0.6, partnerRatio: 0.6)  // 합 = 1.2
        XCTAssertThrowsError(try store.runMonthClose(MonthCloseRequest(year: 2026, month: 5, splitRule: badRule))) { error in
            guard case .validationError(let field, _) = error as? LedgerServiceError else {
                return XCTFail("validationError 기대")
            }
            XCTAssertEqual(field, "splitRule")
        }
    }

    // MonthClose 멱등
    func test_runMonthClose_idempotent_secondCallThrowsAlreadyClosed() throws {
        let store = makeStore()
        let request = MonthCloseRequest(year: 2026, month: 5, splitRule: .equal)
        _ = try store.runMonthClose(request)
        XCTAssertThrowsError(try store.runMonthClose(request)) { error in
            guard case .alreadyClosed(let year, let month) = error as? LedgerServiceError else {
                return XCTFail("alreadyClosed 기대")
            }
            XCTAssertEqual(year, 2026)
            XCTAssertEqual(month, 5)
        }
    }

    func test_listLedgerEntries_filterByOwner() throws {
        let store = makeStore()
        _ = try store.createLedgerEntry(makeDraft(amount: 1000, owner: .selfMember))
        _ = try store.createLedgerEntry(makeDraft(amount: 2000, owner: .partner))
        let page = try store.listLedgerEntries(LedgerQuery(ownerFilter: .selfMember))
        XCTAssertEqual(page.totalCount, 1)
        XCTAssertEqual(page.entries.first?.owner, .selfMember)
    }
}
