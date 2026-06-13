// FILE: Models/JointBudget.swift
// 산출: agent_appdev DATA 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import SwiftData
import Foundation

/// 공동 예산 (월 한도, 카테고리별)
/// JointBudget.limit, JointBudget.spent
@Model
final class JointBudget {

    var id: UUID
    /// 예산 카테고리 (예: "식비", "교통")
    var category: String
    /// 월 한도 금액
    var limit: Decimal
    /// 현재까지 지출된 금액 (파생값 — 저장 시 LedgerEntry 합산으로 갱신)
    var spent: Decimal
    /// 적용 연월 (yyyy-MM 형식)
    var yearMonth: String

    /// 양방향: Ledger.budgets
    var ledger: Ledger?

    init(
        id: UUID = UUID(),
        category: String,
        limit: Decimal,
        spent: Decimal = 0,
        yearMonth: String
    ) {
        self.id = id
        self.category = category
        self.limit = limit
        self.spent = spent
        self.yearMonth = yearMonth
    }
}
