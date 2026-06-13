// FILE: Backend/LedgerService.swift
// 산출: agent_appdev BACKEND 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import Foundation

// MARK: - Domain Types

struct HouseholdMember: Equatable, Codable {
    let id: UUID
    let name: String
    let role: MemberRole

    enum MemberRole: String, Codable {
        case selfMember
        case partner
    }
}

struct LedgerEntry: Equatable, Codable {
    let id: UUID
    let amount: Decimal
    let category: String
    let owner: HouseholdMember.MemberRole
    let date: Date
    let note: String?
}

struct SplitRule: Equatable, Codable {
    let selfRatio: Decimal
    let partnerRatio: Decimal

    static let equal = SplitRule(selfRatio: 0.5, partnerRatio: 0.5)
}

struct JointBudget: Equatable, Codable {
    let limit: Decimal
    let spent: Decimal
    let category: String
}

struct Settlement: Equatable, Codable {
    let id: UUID
    let month: DateComponents
    let totalSpent: Decimal
    let selfShare: Decimal
    let partnerShare: Decimal
    let splitRule: SplitRule
    let closedAt: Date
    let entries: [LedgerEntry]
}

// MARK: - Request / Response Types

struct LedgerQuery {
    let ownerFilter: HouseholdMember.MemberRole?
    let categoryFilter: String?
    let startDate: Date?
    let endDate: Date?
    let page: Int
    let pageSize: Int

    init(
        ownerFilter: HouseholdMember.MemberRole? = nil,
        categoryFilter: String? = nil,
        startDate: Date? = nil,
        endDate: Date? = nil,
        page: Int = 0,
        pageSize: Int = 50
    ) {
        self.ownerFilter = ownerFilter
        self.categoryFilter = categoryFilter
        self.startDate = startDate
        self.endDate = endDate
        self.page = page
        self.pageSize = pageSize
    }
}

struct LedgerEntryPage {
    let entries: [LedgerEntry]
    let totalCount: Int
    let page: Int
    let pageSize: Int

    var hasNextPage: Bool {
        (page + 1) * pageSize < totalCount
    }
}

struct LedgerEntryDraft {
    let amount: Decimal
    let category: String
    let owner: HouseholdMember.MemberRole
    let date: Date
    let note: String?

    init(
        amount: Decimal,
        category: String,
        owner: HouseholdMember.MemberRole,
        date: Date,
        note: String? = nil
    ) {
        self.amount = amount
        self.category = category
        self.owner = owner
        self.date = date
        self.note = note
    }
}

struct MonthCloseRequest {
    let year: Int
    let month: Int
    let splitRule: SplitRule
}

// MARK: - Error Types

enum LedgerServiceError: Error, Equatable {
    case unauthorized(reason: String)
    case validationError(field: String, reason: String)
    case alreadyClosed(year: Int, month: Int)
    case storageFailure(underlying: String)
}

// MARK: - Protocol (G3 계약: 정확히 3개 엔드포인트)

protocol LedgerService {
    func listLedgerEntries(_ query: LedgerQuery) throws -> LedgerEntryPage
    func createLedgerEntry(_ draft: LedgerEntryDraft) throws -> LedgerEntry
    func runMonthClose(_ request: MonthCloseRequest) throws -> Settlement
}
