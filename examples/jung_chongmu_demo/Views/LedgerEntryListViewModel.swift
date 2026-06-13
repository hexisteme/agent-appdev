// FILE: Views/LedgerEntryListViewModel.swift
//
// 정총무 — LedgerEntryListViewModel
// G3 계약 소비: listLedgerEntries, createLedgerEntry, runMonthClose
// G3 엔드포인트 추가 금지. LedgerService protocol 주입.
// @MainActor: 모든 UI 상태 전이는 메인스레드에서만.

import Foundation

// MARK: - G3 Contract Types

/// G3: LedgerQuery — listLedgerEntries 파라미터
struct LedgerQuery {
    var householdMemberId: String?
    var month: Date?
    var pageIndex: Int = 0
    var pageSize: Int = 50
}

/// G3: LedgerEntryPage — listLedgerEntries 응답
struct LedgerEntryPage {
    let entries: [LedgerEntry]
    let totalCount: Int
    let pageIndex: Int
}

/// G3: LedgerEntry — 단일 거래 (수입/지출/이체)
struct LedgerEntry: Identifiable {
    let id: String
    let amount: Decimal
    let category: String
    let memo: String
    let owner: HouseholdMember
    let isJoint: Bool
    let date: Date
}

/// G3: LedgerEntryDraft — createLedgerEntry 파라미터
struct LedgerEntryDraft {
    var amount: Decimal
    var category: String
    var memo: String
    var ownerId: String
    var isJoint: Bool
    var date: Date
}

/// G3: Settlement — runMonthClose 응답 (월 정산)
struct Settlement: Identifiable {
    let id: String
    let month: Date
    let selfTotal: Decimal
    let partnerTotal: Decimal
    let jointTotal: Decimal
    let settledAt: Date
}

/// G3: MonthCloseRequest — runMonthClose 파라미터
struct MonthCloseRequest {
    let month: Date
}

/// 가계 구성원 (HouseholdMember.role: self | partner)
struct HouseholdMember: Identifiable {
    let id: String
    let displayName: String
    let role: Role

    enum Role: String {
        case `self` = "self"
        case partner = "partner"
    }
}

// MARK: - LedgerService Protocol (G3 계약, backend 제공)

/// backend 가 이 protocol 을 구현해 DI 한다.
/// 엔드포인트 추가 금지 — G3 에 정의된 3개만.
protocol LedgerService: Sendable {
    func listLedgerEntries(query: LedgerQuery) async throws -> LedgerEntryPage
    func createLedgerEntry(draft: LedgerEntryDraft) async throws -> LedgerEntry
    func runMonthClose(request: MonthCloseRequest) async throws -> Settlement
}

// MARK: - ViewState

/// 4상태 명시적 분기 — Loading/Empty/Loaded/Error 모두 필수 (체크리스트 §1)
enum ViewState {
    case loading
    case empty
    case loaded([LedgerEntry])
    case error(String)
}

// MARK: - LedgerEntryListViewModel

/// @MainActor: 모든 프로퍼티 변경은 메인스레드에서 안전하게 수행.
/// @Observable: SwiftUI 자동 재렌더링.
@MainActor
@Observable
final class LedgerEntryListViewModel {

    // MARK: Observed State

    var viewState: ViewState = .loading
    var currentMonth: Date = Calendar.current.startOfMonth(for: Date())

    // 월 정산(Settlement) 결과 — runMonthClose 후 업데이트
    var latestSettlement: Settlement?
    var isMonthClosing: Bool = false
    var monthCloseError: String?

    // MARK: Private

    private let ledgerService: any LedgerService
    private var loadTask: Task<Void, Never>?

    // MARK: Init (LedgerService 주입)

    init(ledgerService: any LedgerService) {
        self.ledgerService = ledgerService
    }

    // MARK: - Load (async, @MainActor 격리)

    /// LedgerEntry 목록 로드. 데이터 로드는 async, UI 갱신은 @MainActor 에서.
    func loadEntries() {
        loadTask?.cancel()
        viewState = .loading

        loadTask = Task {
            do {
                let query = LedgerQuery(month: currentMonth)
                let page = try await ledgerService.listLedgerEntries(query: query)

                // @MainActor 컨텍스트이므로 직접 변경 가능
                guard !Task.isCancelled else { return }

                if page.entries.isEmpty {
                    viewState = .empty
                } else {
                    viewState = .loaded(page.entries)
                }
            } catch is CancellationError {
                // Task 취소 — viewState 변경 금지
                return
            } catch {
                viewState = .error(error.localizedDescription)
            }
        }
    }

    /// 월 변경 후 재로드
    func changeMonth(to date: Date) {
        currentMonth = Calendar.current.startOfMonth(for: date)
        loadEntries()
    }

    // MARK: - MonthClose (월 정산)

    /// runMonthClose 호출 — Settlement 반환.
    /// isMonthClosing 플래그로 중복 실행 방지.
    func runMonthClose() {
        guard !isMonthClosing else { return }
        isMonthClosing = true
        monthCloseError = nil

        Task {
            defer { isMonthClosing = false }
            do {
                let request = MonthCloseRequest(month: currentMonth)
                let settlement = try await ledgerService.runMonthClose(request: request)
                latestSettlement = settlement
            } catch {
                monthCloseError = error.localizedDescription
            }
        }
    }

    // MARK: - CreateLedgerEntry

    /// createLedgerEntry 호출 후 목록 재로드.
    func createEntry(draft: LedgerEntryDraft) {
        Task {
            do {
                _ = try await ledgerService.createLedgerEntry(draft: draft)
                loadEntries()
            } catch {
                viewState = .error(error.localizedDescription)
            }
        }
    }
}

// MARK: - Calendar Extension

private extension Calendar {
    /// 해당 월의 1일 00:00 반환
    func startOfMonth(for date: Date) -> Date {
        let components = dateComponents([.year, .month], from: date)
        return self.date(from: components) ?? date
    }
}
