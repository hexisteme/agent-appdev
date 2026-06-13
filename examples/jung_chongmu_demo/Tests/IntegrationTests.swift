// FILE: Tests/IntegrationTests.swift
// 산출: agent_appdev TEST 서브에이전트 (라이브 대화형 구동, 2026-05-29)
//
// ⚠️ 통합 노트 (orchestrator G5 발견): 이 파일의 LedgerService 는 *async* 시그니처로,
// Backend/LedgerService.swift 의 *sync* 시그니처와 드리프트가 있다. 엔드포인트 *이름*
// (listLedgerEntries/createLedgerEntry/runMonthClose) 은 G3 계약과 일치하나 시그니처가
// 다르다 — name-level 계약검사는 통과하나 signature-level 은 불일치. INTEGRATE 게이트가
// 이를 caveat 으로 노출한다(현 계약검사의 알려진 한계 = 이종 서브에이전트 간 시그니처 통일 부재).

import XCTest

enum ViewState<T> {
    case loading
    case loaded(T)
    case empty
    case error(Error)
}

enum LedgerServiceError: Error, Equatable {
    case alreadyClosed
    case validationError(String)
    case networkError
}

// G3 계약 (이름 3개) — 단, async 변형
protocol LedgerService: Sendable {
    func listLedgerEntries() async throws -> [LedgerEntry]
    func createLedgerEntry(_ entry: LedgerEntry) async throws -> LedgerEntry
    func runMonthClose(year: Int, month: Int) async throws -> Settlement
}

final class MockLedgerService: LedgerService, @unchecked Sendable {
    var entries: [LedgerEntry] = []
    var closedMonths: Set<String> = []
    var listCallCount = 0
    var createCallCount = 0
    var monthCloseCallCount = 0
    var shouldFailOnNext: LedgerServiceError?

    func listLedgerEntries() async throws -> [LedgerEntry] {
        listCallCount += 1
        if let error = shouldFailOnNext {
            shouldFailOnNext = nil
            throw error
        }
        return entries
    }

    func createLedgerEntry(_ entry: LedgerEntry) async throws -> LedgerEntry {
        createCallCount += 1
        if case .invalid = entry.splitRule.validate() {
            throw LedgerServiceError.validationError("SplitRule 합계가 1.0이 아닙니다.")
        }
        entries.append(entry)
        return entry
    }

    func runMonthClose(year: Int, month: Int) async throws -> Settlement {
        monthCloseCallCount += 1
        let key = "\(year)-\(month)"
        if closedMonths.contains(key) {
            throw LedgerServiceError.alreadyClosed
        }
        closedMonths.insert(key)
        return Settlement(year: year, month: month,
                          totalAmount: entries.reduce(0) { $0 + $1.amount }, memberCount: 2)
    }
}

extension SplitRule {
    enum ValidationResult { case valid, invalid(String) }
    func validate() -> ValidationResult {
        let total = selfRatio + partnerRatio
        guard abs(total - 1.0) < 0.0001 else {
            return .invalid("합 \(total) ≠ 1.0")
        }
        return .valid
    }
}

@MainActor
final class LedgerEntryListViewModel: ObservableObject {
    @Published private(set) var state: ViewState<[LedgerEntry]> = .loading
    private let service: any LedgerService
    init(service: any LedgerService) { self.service = service }

    func load() async {
        state = .loading
        do {
            let result = try await service.listLedgerEntries()
            state = result.isEmpty ? .empty : .loaded(result)
        } catch {
            state = .error(error)
        }
    }

    func create(entry: LedgerEntry) async throws {
        _ = try await service.createLedgerEntry(entry)
        let all = try await service.listLedgerEntries()
        state = all.isEmpty ? .empty : .loaded(all)
    }

    func closeMonth(year: Int, month: Int) async throws -> Settlement {
        try await service.runMonthClose(year: year, month: month)
    }
}

final class IntegrationTests: XCTestCase {

    // (a) createLedgerEntry → listLedgerEntries 라운드트립 (G3: endpoint 1,2 만)
    func test_roundtrip_createThenList() async throws {
        let mock = MockLedgerService()
        let vm = await LedgerEntryListViewModel(service: mock)
        let entry = LedgerEntry(id: UUID(), amount: 50000, category: "식비",
                                owner: HouseholdMember(role: .self_),
                                splitRule: SplitRule(selfRatio: 0.5, partnerRatio: 0.5), date: Date())
        try await vm.create(entry: entry)
        XCTAssertEqual(mock.createCallCount, 1)
        XCTAssertEqual(mock.listCallCount, 1, "라운드트립 list 1회")
        XCTAssertEqual(mock.monthCloseCallCount, 0, "G3: runMonthClose 미호출")
    }

    // (b) runMonthClose 멱등
    func test_monthClose_idempotent_alreadyClosed() async throws {
        let mock = MockLedgerService()
        let vm = await LedgerEntryListViewModel(service: mock)
        _ = try await vm.closeMonth(year: 2026, month: 5)
        do {
            _ = try await vm.closeMonth(year: 2026, month: 5)
            XCTFail("두 번째는 alreadyClosed")
        } catch LedgerServiceError.alreadyClosed {
            XCTAssertEqual(mock.monthCloseCallCount, 2)
        }
    }

    // (c) ViewModel 4상태 전이
    func test_viewModel_states() async throws {
        let mockEmpty = MockLedgerService()
        let vmEmpty = await LedgerEntryListViewModel(service: mockEmpty)
        await vmEmpty.load()
        await MainActor.run {
            if case .empty = vmEmpty.state {} else { XCTFail(".empty 기대") }
        }
        let mockError = MockLedgerService()
        mockError.shouldFailOnNext = .networkError
        let vmError = await LedgerEntryListViewModel(service: mockError)
        await vmError.load()
        await MainActor.run {
            if case .error = vmError.state {} else { XCTFail(".error 기대") }
        }
    }

    // (d) 회귀: SplitRule 합≠1.0 거부
    func test_regression_splitRule_sumNot1_rejected() async throws {
        let mock = MockLedgerService()
        let vm = await LedgerEntryListViewModel(service: mock)
        let bad = LedgerEntry(id: UUID(), amount: 20000, category: "식비",
                              owner: HouseholdMember(role: .self_),
                              splitRule: SplitRule(selfRatio: 0.4, partnerRatio: 0.4), date: Date())
        do {
            try await vm.create(entry: bad)
            XCTFail("합≠1.0 은 ValidationError")
        } catch LedgerServiceError.validationError {
            XCTAssertEqual(mock.entries.count, 0, "거부 시 미저장")
        }
    }
}
