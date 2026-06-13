// FILE: Models/HouseholdMember.swift
// 산출: agent_appdev DATA 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import SwiftData
import Foundation

/// 가계 구성원 (현재: self, partner)
/// HouseholdMember.role 로 소유자 구분
@Model
final class HouseholdMember {

    /// 구성원 역할 — self 또는 partner
    enum Role: String, Codable {
        case `self` = "self"
        case partner = "partner"
    }

    var id: UUID
    var role: Role
    var displayName: String

    /// 이 구성원이 소유한 LedgerEntry 목록 (양방향)
    @Relationship(deleteRule: .nullify, inverse: \LedgerEntry.owner)
    var entries: [LedgerEntry] = []

    init(id: UUID = UUID(), role: Role, displayName: String) {
        self.id = id
        self.role = role
        self.displayName = displayName
    }
}
