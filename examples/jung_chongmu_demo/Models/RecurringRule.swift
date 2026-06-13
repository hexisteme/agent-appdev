// FILE: Models/RecurringRule.swift
// 산출: agent_appdev DATA 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import SwiftData
import Foundation

/// 반복 결제 규칙 (구독·공과금·월세)
/// RecurringRule(period, nextDueDate)
@Model
final class RecurringRule {

    /// 반복 주기
    enum Period: String, Codable {
        case daily   = "daily"
        case weekly  = "weekly"
        case monthly = "monthly"
        case yearly  = "yearly"
    }

    var id: UUID
    var title: String
    var amount: Decimal
    var category: String
    var period: Period
    /// 다음 결제 예정일
    var nextDueDate: Date
    var isActive: Bool

    /// 양방향: Ledger.recurringRules
    var ledger: Ledger?

    init(
        id: UUID = UUID(),
        title: String,
        amount: Decimal,
        category: String,
        period: Period,
        nextDueDate: Date,
        isActive: Bool = true
    ) {
        self.id = id
        self.title = title
        self.amount = amount
        self.category = category
        self.period = period
        self.nextDueDate = nextDueDate
        self.isActive = isActive
    }
}
