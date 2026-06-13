// FILE: Models/LedgerEntry.swift
// 산출: agent_appdev DATA 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import SwiftData
import Foundation

/// 단일 거래 (수입 / 지출 / 이체)
/// LedgerEntry.amount, .category, .owner
@Model
final class LedgerEntry {

    /// 거래 종류
    enum EntryKind: String, Codable {
        case income   = "income"   // 수입
        case expense  = "expense"  // 지출
        case transfer = "transfer" // 이체
    }

    var id: UUID
    var amount: Decimal
    var category: String
    var kind: EntryKind
    var memo: String
    var date: Date

    /// 양방향: Ledger.entries
    var ledger: Ledger?

    /// 지출/수입 소유 구성원 — 양방향: HouseholdMember.entries
    var owner: HouseholdMember?

    /// SplitRule 이 적용된 경우 분할 비율 포함
    @Relationship(deleteRule: .cascade, inverse: \SplitRule.entry)
    var splitRule: SplitRule?

    init(
        id: UUID = UUID(),
        amount: Decimal,
        category: String,
        kind: EntryKind,
        memo: String = "",
        date: Date = Date()
    ) {
        self.id = id
        self.amount = amount
        self.category = category
        self.kind = kind
        self.memo = memo
        self.date = date
    }
}
