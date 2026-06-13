// FILE: Models/Ledger.swift
// 산출: agent_appdev DATA 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import SwiftData
import Foundation

/// 모든 거래·정산 기록의 root entity
/// Ledger 하나가 가계 전체의 LedgerEntry 집합을 소유
@Model
final class Ledger {

    var id: UUID
    /// 가계 이름 (예: "우리집 가계부")
    var name: String
    var createdAt: Date

    /// 소속된 모든 거래 — 양방향: LedgerEntry.ledger
    /// deleteRule: .cascade — Ledger 삭제 시 모든 Entry 함께 삭제
    /// 트랜잭션 손실 0: 삽입 충돌 시 ModelContext.save() 실패 → 호출부에서 try-catch 필수
    @Relationship(deleteRule: .cascade, inverse: \LedgerEntry.ledger)
    var entries: [LedgerEntry] = []

    /// 소속된 모든 RecurringRule — 양방향: RecurringRule.ledger
    @Relationship(deleteRule: .cascade, inverse: \RecurringRule.ledger)
    var recurringRules: [RecurringRule] = []

    /// 소속된 모든 JointBudget — 양방향: JointBudget.ledger
    @Relationship(deleteRule: .cascade, inverse: \JointBudget.ledger)
    var budgets: [JointBudget] = []

    init(id: UUID = UUID(), name: String, createdAt: Date = Date()) {
        self.id = id
        self.name = name
        self.createdAt = createdAt
    }
}
