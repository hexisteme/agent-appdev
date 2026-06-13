// FILE: Models/JungChongmuSchema.swift
// 산출: agent_appdev DATA 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import SwiftData

/// 정총무 SwiftData VersionedSchema + MigrationStage
/// 마이그레이션 가역: 업 패스는 아래 stage 참조, 다운 패스는 아래 주석 참조
enum JungChongmuSchema: VersionedSchema {

    static var versionIdentifier: Schema.Version { .init(1, 0, 0) }

    static var models: [any PersistentModel.Type] {
        [
            Ledger.self,
            LedgerEntry.self,
            HouseholdMember.self,
            SplitRule.self,
            JointBudget.self,
            RecurringRule.self,
            Settlement.self,
        ]
    }
}

/// v1 → v1 초기 마이그레이션 (신규 설치용 no-op stage)
/// 향후 v2 추가 시: JungChongmuSchemaV2 파일 신설 + MigrationStage 추가
enum JungChongmuMigrationPlan: SchemaMigrationPlan {

    static var schemas: [any VersionedSchema.Type] {
        [JungChongmuSchema.self]
    }

    static var stages: [MigrationStage] {
        [migrateV1toV1]
    }

    /// v1 → v1: 초기 스키마 적용 (경량 마이그레이션)
    /// 다운 패스 (롤백): SwiftData 는 자동 다운 마이그레이션 미지원.
    ///   다운 대응 전략 — (1) 이전 앱 바이너리로 복원 또는
    ///   (2) ModelContainer 초기화 시 데이터 초기화. iCloud 백업 + TestFlight 롤백 절차 따를 것.
    static let migrateV1toV1 = MigrationStage.lightweight(
        fromVersion: JungChongmuSchema.self,
        toVersion: JungChongmuSchema.self
    )
}

// MARK: - ModelContainer 팩토리

extension ModelContainer {

    /// 정총무 프로덕션 컨테이너
    /// - Throws: ModelContainer 초기화 실패 시 에러 전파 (호출부 try-catch 필수)
    static func jungChongmuContainer() throws -> ModelContainer {
        let config = ModelConfiguration(
            schema: Schema(JungChongmuSchema.models),
            isStoredInMemoryOnly: false
        )
        return try ModelContainer(
            for: Schema(JungChongmuSchema.models),
            migrationPlan: JungChongmuMigrationPlan.self,
            configurations: [config]
        )
    }

    /// 테스트용 인메모리 컨테이너
    static func jungChongmuInMemoryContainer() throws -> ModelContainer {
        let config = ModelConfiguration(
            schema: Schema(JungChongmuSchema.models),
            isStoredInMemoryOnly: true
        )
        return try ModelContainer(
            for: Schema(JungChongmuSchema.models),
            configurations: [config]
        )
    }
}
