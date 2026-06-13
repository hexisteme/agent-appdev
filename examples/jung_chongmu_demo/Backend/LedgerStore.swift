// FILE: Backend/LedgerStore.swift
// 산출: agent_appdev BACKEND 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import Foundation

// MARK: - In-process Storage (온디바이스 서버 없음)

final class LedgerStore: LedgerService {

    // MARK: - State (내부, 테스트에서 주입 가능)

    private var entries: [LedgerEntry]
    private var closedMonths: Set<String>   // "YYYY-MM" 키
    private let currentMember: HouseholdMember

    init(
        currentMember: HouseholdMember,
        initialEntries: [LedgerEntry] = [],
        closedMonths: Set<String> = []
    ) {
        self.currentMember = currentMember
        self.entries = initialEntries
        self.closedMonths = closedMonths
    }

    // MARK: - listLedgerEntries

    func listLedgerEntries(_ query: LedgerQuery) throws -> LedgerEntryPage {
        guard isAuthorized() else {
            throw LedgerServiceError.unauthorized(reason: "현재 사용자 정보가 없습니다.")
        }

        let filtered = try applyFilters(query: query, to: entries)
        let total = filtered.count
        let start = query.page * query.pageSize
        guard start <= total else {
            return LedgerEntryPage(entries: [], totalCount: total, page: query.page, pageSize: query.pageSize)
        }
        let end = Swift.min(start + query.pageSize, total)
        let slice = Array(filtered[start..<end])

        return LedgerEntryPage(
            entries: slice,
            totalCount: total,
            page: query.page,
            pageSize: query.pageSize
        )
    }

    // MARK: - createLedgerEntry

    func createLedgerEntry(_ draft: LedgerEntryDraft) throws -> LedgerEntry {
        try validateDraft(draft)

        let entry = LedgerEntry(
            id: UUID(),
            amount: draft.amount,
            category: draft.category,
            owner: draft.owner,
            date: draft.date,
            note: draft.note
        )
        entries.append(entry)
        return entry
    }

    // MARK: - runMonthClose

    func runMonthClose(_ request: MonthCloseRequest) throws -> Settlement {
        try validateMonthCloseRequest(request)

        let monthKey = monthClosedKey(year: request.year, month: request.month)
        guard !closedMonths.contains(monthKey) else {
            throw LedgerServiceError.alreadyClosed(year: request.year, month: request.month)
        }

        let monthEntries = MonthCloseDomain.entries(
            for: request.year,
            month: request.month,
            from: entries
        )

        let totalSpent = monthEntries.reduce(Decimal.zero) { $0 + $1.amount }
        let (selfShare, partnerShare) = MonthCloseDomain.compute_split(
            totalSpent: totalSpent,
            splitRule: request.splitRule
        )

        closedMonths.insert(monthKey)

        return Settlement(
            id: UUID(),
            month: DateComponents(year: request.year, month: request.month),
            totalSpent: totalSpent,
            selfShare: selfShare,
            partnerShare: partnerShare,
            splitRule: request.splitRule,
            closedAt: Date(),
            entries: monthEntries
        )
    }

    // MARK: - Private Helpers

    private func isAuthorized() -> Bool {
        currentMember.id != UUID(uuidString: "00000000-0000-0000-0000-000000000000")
    }

    private func applyFilters(query: LedgerQuery, to source: [LedgerEntry]) throws -> [LedgerEntry] {
        source.filter { entry in
            if let ownerFilter = query.ownerFilter, entry.owner != ownerFilter { return false }
            if let categoryFilter = query.categoryFilter, entry.category != categoryFilter { return false }
            if let startDate = query.startDate, entry.date < startDate { return false }
            if let endDate = query.endDate, entry.date > endDate { return false }
            return true
        }
    }

    private func validateDraft(_ draft: LedgerEntryDraft) throws {
        guard draft.amount > 0 else {
            throw LedgerServiceError.validationError(
                field: "amount",
                reason: "amount 는 0 보다 커야 합니다."
            )
        }
        guard !draft.category.trimmingCharacters(in: .whitespaces).isEmpty else {
            throw LedgerServiceError.validationError(
                field: "category",
                reason: "category 는 비어 있을 수 없습니다."
            )
        }
    }

    private func validateMonthCloseRequest(_ request: MonthCloseRequest) throws {
        let ratioSum = request.splitRule.selfRatio + request.splitRule.partnerRatio
        guard ratioSum == Decimal(1) else {
            throw LedgerServiceError.validationError(
                field: "splitRule",
                reason: "selfRatio + partnerRatio 합은 정확히 1.0 이어야 합니다. 현재 합: \(ratioSum)"
            )
        }
        guard request.splitRule.selfRatio >= 0, request.splitRule.partnerRatio >= 0 else {
            throw LedgerServiceError.validationError(
                field: "splitRule",
                reason: "각 비율은 0 이상이어야 합니다."
            )
        }
        guard (1...12).contains(request.month) else {
            throw LedgerServiceError.validationError(
                field: "month",
                reason: "month 는 1~12 사이여야 합니다."
            )
        }
        guard request.year > 2000 else {
            throw LedgerServiceError.validationError(
                field: "year",
                reason: "year 는 2000 보다 커야 합니다."
            )
        }
    }

    private func monthClosedKey(year: Int, month: Int) -> String {
        String(format: "%04d-%02d", year, month)
    }
}
