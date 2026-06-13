// FILE: Models/Settlement.swift
// 산출: agent_appdev DATA 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import SwiftData
import Foundation

/// 부부 간 정산 행위 (월 마감 단위)
/// Settlement.executeMonthly()
@Model
final class Settlement {

    /// 정산 상태
    enum Status: String, Codable {
        case pending   = "pending"
        case completed = "completed"
    }

    var id: UUID
    /// 정산 대상 연월 (yyyy-MM)
    var yearMonth: String
    /// self → partner 방향 정산 금액 (음수 = partner → self)
    var netAmount: Decimal
    var status: Status
    var settledAt: Date?

    init(
        id: UUID = UUID(),
        yearMonth: String,
        netAmount: Decimal,
        status: Status = .pending
    ) {
        self.id = id
        self.yearMonth = yearMonth
        self.netAmount = netAmount
        self.status = status
    }

    /// 월 마감 트리거 — MonthClose 진입점
    /// - Parameter context: SwiftData ModelContext (호출부에서 @MainActor 보장 필요)
    /// 트랜잭션 손실 0: context.save() 실패 시 throws — 호출부에서 try-catch 처리
    func executeMonthly(context: ModelContext) throws {
        status = .completed
        settledAt = Date()
        try context.save()
    }
}
