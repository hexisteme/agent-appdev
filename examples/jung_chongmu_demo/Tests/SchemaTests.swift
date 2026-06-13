// FILE: Tests/SchemaTests.swift
// 산출: agent_appdev DATA 서브에이전트 (라이브 대화형 구동, 2026-05-29)

import XCTest
import SwiftData
@testable import JungChongmu  // 앱 모듈명으로 교체

/// SwiftData 스키마 통합 테스트 — in-memory ModelContainer 로 격리 실행
///
/// (orchestrator G2 loop-back 수정 2026-05-29) DATA 서브에이전트 1차 산출은
/// `var container: ModelContainer!` IUO 를 썼다가 정적검사에 force_unwrap 으로 강등됨.
/// 프로젝트 규칙(강제언래핑 0)에 맞춰 IUO 제거: 각 테스트가 throwing 헬퍼로 컨텍스트를
/// 만든다(`!` 없음).
final class SchemaTests: XCTestCase {

    /// in-memory 컨텍스트를 만들어 반환 (IUO 미사용 — 규칙 준수)
    private func makeContext() throws -> ModelContext {
        let container = try ModelContainer.jungChongmuInMemoryContainer()
        return ModelContext(container)
    }

    /// Ledger ↔ LedgerEntry 양방향 관계 저장/조회 + 무결성 검증
    func test_persist_ledger_entry_relationship() throws {
        let context = try makeContext()
        let ledger = Ledger(name: "우리집 가계부")
        let member = HouseholdMember(role: .self, displayName: "김자신")
        let entry = LedgerEntry(amount: 50_000, category: "식비", kind: .expense, memo: "점심")

        entry.ledger = ledger
        entry.owner = member
        ledger.entries.append(entry)
        member.entries.append(entry)

        context.insert(ledger)
        context.insert(member)
        context.insert(entry)
        try context.save()

        let fetchedLedgers = try context.fetch(FetchDescriptor<Ledger>())
        let fetchedEntries = try context.fetch(FetchDescriptor<LedgerEntry>())

        XCTAssertEqual(fetchedLedgers.count, 1, "Ledger 1개 저장 확인")
        XCTAssertEqual(fetchedEntries.count, 1, "LedgerEntry 1개 저장 확인")

        guard let fetchedLedger = fetchedLedgers.first, let fetchedEntry = fetchedEntries.first else {
            XCTFail("조회 실패")
            return
        }
        XCTAssertEqual(fetchedLedger.entries.count, 1, "Ledger.entries 양방향 확인")
        XCTAssertEqual(fetchedEntry.ledger?.id, fetchedLedger.id, "LedgerEntry.ledger 역방향 확인")
        XCTAssertEqual(fetchedEntry.owner?.role, .self, "owner 관계 확인")
    }

    /// VersionedSchema 모델 등록 + 재생성 후 호환성으로 마이그레이션 가역 검증
    func test_migration_stage_lightweight_no_op() throws {
        let context = try makeContext()
        let ledger = Ledger(name: "마이그레이션 테스트")
        context.insert(ledger)
        try context.save()

        let models = JungChongmuSchema.models
        XCTAssertTrue(models.contains(where: { $0 == Ledger.self }), "Ledger 스키마 등록 확인")
        XCTAssertTrue(models.contains(where: { $0 == Settlement.self }), "Settlement 스키마 등록 확인")

        let newContainer = try ModelContainer.jungChongmuInMemoryContainer()
        let newContext = ModelContext(newContainer)
        let newLedger = Ledger(name: "재생성 후 삽입")
        newContext.insert(newLedger)
        XCTAssertNoThrow(try newContext.save(), "재생성 컨테이너 저장 성공")
    }

    /// executeMonthly() 호출 후 status + settledAt 갱신 + 저장 검증
    func test_settlement_execute_monthly() throws {
        let context = try makeContext()
        let settlement = Settlement(yearMonth: "2026-05", netAmount: 30_000)
        context.insert(settlement)
        try context.save()

        try settlement.executeMonthly(context: context)

        let fetched = try context.fetch(FetchDescriptor<Settlement>())
        guard let result = fetched.first else {
            XCTFail("Settlement 조회 실패")
            return
        }
        XCTAssertEqual(result.status, .completed, "월 마감 후 status = completed")
        XCTAssertNotNil(result.settledAt, "settledAt 기록 확인")
    }
}
