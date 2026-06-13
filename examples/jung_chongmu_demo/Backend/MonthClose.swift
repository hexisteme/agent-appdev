// FILE: Backend/MonthClose.swift
// 산출: agent_appdev BACKEND 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import Foundation

// MARK: - Pure Domain Functions

enum MonthCloseDomain {

    /// compute_split: 순수함수 — 같은 입력 → 같은 결과.
    /// SplitRule 비율 합이 1.0 임을 전제(호출 전 검증 완료).
    static func compute_split(
        totalSpent: Decimal,
        splitRule: SplitRule
    ) -> (selfShare: Decimal, partnerShare: Decimal) {
        let selfShare = (totalSpent * splitRule.selfRatio)
            .rounded(scale: 0, roundingMode: .bankers)
        let partnerShare = totalSpent - selfShare
        return (selfShare, partnerShare)
    }

    /// 해당 year/month 의 entries 를 필터링.
    static func entries(
        for year: Int,
        month: Int,
        from ledger: [LedgerEntry],
        calendar: Calendar = .current
    ) -> [LedgerEntry] {
        ledger.filter { entry in
            let components = calendar.dateComponents([.year, .month], from: entry.date)
            return components.year == year && components.month == month
        }
    }
}

// MARK: - Decimal rounding helper

private extension Decimal {
    func rounded(scale: Int, roundingMode: NSDecimalNumber.RoundingMode) -> Decimal {
        var result = Decimal()
        var source = self
        NSDecimalRound(&result, &source, scale, roundingMode)
        return result
    }
}
