// FILE: Models/SplitRule.swift
// 산출: agent_appdev DATA 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import SwiftData
import Foundation

/// 거래 분할 비율 (5:5, 7:3 등)
/// SplitRule(self: 0.5, partner: 0.5)
@Model
final class SplitRule {

    var id: UUID
    /// 자신 부담 비율 (0.0 ~ 1.0)
    var selfRatio: Double
    /// 파트너 부담 비율 (0.0 ~ 1.0)
    var partnerRatio: Double

    /// 양방향: LedgerEntry.splitRule
    var entry: LedgerEntry?

    init(id: UUID = UUID(), selfRatio: Double, partnerRatio: Double) {
        precondition(
            (selfRatio + partnerRatio).isApproximatelyEqual(to: 1.0),
            "SplitRule 비율 합계는 반드시 1.0"
        )
        self.id = id
        self.selfRatio = selfRatio
        self.partnerRatio = partnerRatio
    }
}

private extension Double {
    func isApproximatelyEqual(to other: Double, tolerance: Double = 1e-9) -> Bool {
        abs(self - other) < tolerance
    }
}
