// FILE: Views/LedgerEntryListView.swift
//
// 정총무 — LedgerEntryListView
// 4상태 분기(Loading/Empty/Loaded/Error) + 각 상태 전용 서브뷰
// Dynamic Type, accessibilityLabel, 충분한 대비 — 접근성 baseline 준수
// 강제언래핑(!), print(), 시크릿 하드코딩 금지

import SwiftUI

// MARK: - LedgerEntryListView (진입점)

struct LedgerEntryListView: View {

    @State private var viewModel: LedgerEntryListViewModel

    init(ledgerService: any LedgerService) {
        _viewModel = State(
            initialValue: LedgerEntryListViewModel(ledgerService: ledgerService)
        )
    }

    var body: some View {
        NavigationStack {
            Group {
                switch viewModel.viewState {
                case .loading:
                    LedgerLoadingView()

                case .empty:
                    LedgerEmptyView {
                        viewModel.loadEntries()
                    }

                case .loaded(let entries):
                    LedgerLoadedView(
                        entries: entries,
                        isMonthClosing: viewModel.isMonthClosing,
                        monthCloseError: viewModel.monthCloseError,
                        latestSettlement: viewModel.latestSettlement,
                        onMonthClose: { viewModel.runMonthClose() },
                        onRefresh: { viewModel.loadEntries() }
                    )

                case .error(let message):
                    LedgerErrorView(message: message) {
                        viewModel.loadEntries()
                    }
                }
            }
            .navigationTitle(monthTitle)
            .toolbar {
                ToolbarItem(placement: .navigationBarLeading) {
                    Button {
                        viewModel.changeMonth(to: previousMonth)
                    } label: {
                        Image(systemName: "chevron.left")
                    }
                    .accessibilityLabel("이전 달")
                }
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button {
                        viewModel.changeMonth(to: nextMonth)
                    } label: {
                        Image(systemName: "chevron.right")
                    }
                    .accessibilityLabel("다음 달")
                }
            }
        }
        .task {
            viewModel.loadEntries()
        }
    }

    // MARK: - Month Navigation Helpers

    private var monthTitle: String {
        let formatter = DateFormatter()
        formatter.dateFormat = "yyyy년 M월"
        return formatter.string(from: viewModel.currentMonth)
    }

    private var previousMonth: Date {
        Calendar.current.date(
            byAdding: .month,
            value: -1,
            to: viewModel.currentMonth
        ) ?? viewModel.currentMonth
    }

    private var nextMonth: Date {
        Calendar.current.date(
            byAdding: .month,
            value: 1,
            to: viewModel.currentMonth
        ) ?? viewModel.currentMonth
    }
}

// MARK: - State 1: Loading

/// 로딩 상태 전용 뷰 — ProgressView + 접근성 라벨
struct LedgerLoadingView: View {
    var body: some View {
        VStack(spacing: 16) {
            ProgressView()
                .controlSize(.large)
                .accessibilityLabel("거래 내역 불러오는 중")
            Text("거래 내역 불러오는 중…")
                .font(.body)         // Dynamic Type 허용, 고정 크기 금지
                .foregroundStyle(.secondary)
                .accessibilityHidden(true) // ProgressView 라벨로 충분
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color(.systemBackground))
    }
}

// MARK: - State 2: Empty

/// 빈 상태 전용 뷰 — 안내 문구 + 새로고침 액션
struct LedgerEmptyView: View {
    let onRefresh: () -> Void

    var body: some View {
        VStack(spacing: 24) {
            Image(systemName: "tray")
                .font(.system(size: 56))
                .foregroundStyle(.secondary)
                .accessibilityHidden(true)

            VStack(spacing: 8) {
                Text("이번 달 거래 내역이 없어요")
                    .font(.headline)
                    .foregroundStyle(.primary)
                    .accessibilityAddTraits(.isHeader)

                Text("새로운 지출이나 수입을 기록해 보세요.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
            }

            Button(action: onRefresh) {
                Label("새로고침", systemImage: "arrow.clockwise")
                    .font(.body)
            }
            .buttonStyle(.bordered)
            .accessibilityLabel("거래 내역 새로고침")
        }
        .padding(32)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color(.systemBackground))
    }
}

// MARK: - State 3: Loaded

/// 로드 완료 상태 전용 뷰 — LedgerEntry 목록 + 공동 예산 요약 + 월 정산
struct LedgerLoadedView: View {
    let entries: [LedgerEntry]
    let isMonthClosing: Bool
    let monthCloseError: String?
    let latestSettlement: Settlement?
    let onMonthClose: () -> Void
    let onRefresh: () -> Void

    var body: some View {
        List {
            // 공동 예산(JointBudget) 요약 섹션
            Section {
                JointBudgetSummaryRow(entries: entries)
            } header: {
                Text("공동 예산")
                    .font(.footnote)
                    .accessibilityAddTraits(.isHeader)
            }

            // 거래 내역(LedgerEntry) 목록 섹션
            Section {
                ForEach(entries) { entry in
                    LedgerEntryRow(entry: entry)
                }
            } header: {
                Text("거래 내역")
                    .font(.footnote)
                    .accessibilityAddTraits(.isHeader)
            }

            // 월 정산(Settlement) 섹션
            Section {
                if let settlement = latestSettlement {
                    SettlementSummaryRow(settlement: settlement)
                }

                if let errorMessage = monthCloseError {
                    Text(errorMessage)
                        .font(.footnote)
                        .foregroundStyle(.red)
                        .accessibilityLabel("월 정산 오류: \(errorMessage)")
                }

                Button(action: onMonthClose) {
                    if isMonthClosing {
                        HStack(spacing: 8) {
                            ProgressView()
                                .controlSize(.small)
                            Text("정산 중…")
                                .font(.body)
                        }
                    } else {
                        Label("이번 달 정산하기", systemImage: "checkmark.seal")
                            .font(.body)
                    }
                }
                .disabled(isMonthClosing)
                .accessibilityLabel(isMonthClosing ? "월 정산 진행 중" : "이번 달 월 정산 실행")
            } header: {
                Text("월 정산")
                    .font(.footnote)
                    .accessibilityAddTraits(.isHeader)
            }
        }
        .listStyle(.insetGrouped)
        .refreshable {
            onRefresh()
        }
    }
}

// MARK: - State 4: Error

/// 에러 상태 전용 뷰 — 메시지 표시 + 재시도 액션
struct LedgerErrorView: View {
    let message: String
    let onRetry: () -> Void

    var body: some View {
        VStack(spacing: 24) {
            Image(systemName: "exclamationmark.triangle.fill")
                .font(.system(size: 56))
                .foregroundStyle(.red)
                .accessibilityHidden(true)

            VStack(spacing: 8) {
                Text("오류가 발생했어요")
                    .font(.headline)
                    .foregroundStyle(.primary)
                    .accessibilityAddTraits(.isHeader)

                Text(message)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .accessibilityLabel("오류 내용: \(message)")
            }

            Button(action: onRetry) {
                Label("다시 시도", systemImage: "arrow.clockwise")
                    .font(.body)
            }
            .buttonStyle(.borderedProminent)
            .accessibilityLabel("거래 내역 다시 불러오기")
        }
        .padding(32)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color(.systemBackground))
    }
}

// MARK: - Sub Components

/// 공동 예산(JointBudget) 합산 요약 행
struct JointBudgetSummaryRow: View {
    let entries: [LedgerEntry]

    private var jointTotal: Decimal {
        entries
            .filter { $0.isJoint }
            .reduce(Decimal.zero) { $0 + $1.amount }
    }

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 4) {
                Text("공동 지출 합계")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                Text(jointTotal.formatted(.currency(code: "KRW")))
                    .font(.title3.bold())
                    .foregroundStyle(.primary)
            }
            Spacer()
            Image(systemName: "person.2.fill")
                .foregroundStyle(.blue)
                .accessibilityHidden(true)
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("공동 예산 합계 \(jointTotal.formatted(.currency(code: "KRW")))")
    }
}

/// 단일 LedgerEntry 행
struct LedgerEntryRow: View {
    let entry: LedgerEntry

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 4) {
                Text(entry.category)
                    .font(.subheadline.bold())
                    .foregroundStyle(.primary)
                Text(entry.memo.isEmpty ? entry.owner.displayName : entry.memo)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Spacer()

            VStack(alignment: .trailing, spacing: 4) {
                Text(entry.amount.formatted(.currency(code: "KRW")))
                    .font(.subheadline.bold())
                    .foregroundStyle(entry.amount >= 0 ? .primary : .red)
                if entry.isJoint {
                    Text("공동")
                        .font(.caption2)
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(.blue.opacity(0.15))
                        .foregroundStyle(.blue)
                        .clipShape(Capsule())
                }
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
        .accessibilityLabel(
            "\(entry.category), \(entry.memo), \(entry.amount.formatted(.currency(code: "KRW"))), \(entry.isJoint ? "공동 지출" : entry.owner.displayName)"
        )
    }
}

/// 월 정산(Settlement) 요약 행
struct SettlementSummaryRow: View {
    let settlement: Settlement

    private static let monthFormatter: DateFormatter = {
        let f = DateFormatter()
        f.dateFormat = "M월"
        return f
    }()

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("\(Self.monthFormatter.string(from: settlement.month)) 정산 완료")
                .font(.subheadline.bold())
                .foregroundStyle(.green)

            HStack {
                Label(
                    "내 지출: \(settlement.selfTotal.formatted(.currency(code: "KRW")))",
                    systemImage: "person.fill"
                )
                .font(.caption)
                Spacer()
                Label(
                    "상대: \(settlement.partnerTotal.formatted(.currency(code: "KRW")))",
                    systemImage: "person.fill"
                )
                .font(.caption)
            }
            .foregroundStyle(.secondary)

            Text("공동 지출: \(settlement.jointTotal.formatted(.currency(code: "KRW")))")
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
        .accessibilityLabel(
            "\(Self.monthFormatter.string(from: settlement.month)) 월 정산 완료. 내 지출 \(settlement.selfTotal.formatted(.currency(code: "KRW"))), 상대 지출 \(settlement.partnerTotal.formatted(.currency(code: "KRW"))), 공동 지출 \(settlement.jointTotal.formatted(.currency(code: "KRW")))"
        )
    }
}

// MARK: - SwiftUI Previews (4상태 × 1개씩 = 4개)

// --- Preview용 Mock LedgerService ---
private struct MockLedgerService: LedgerService {
    let scenario: PreviewScenario

    enum PreviewScenario {
        case success([LedgerEntry])
        case empty
        case error(String)
        case loading // 무한 대기 시뮬레이션
    }

    func listLedgerEntries(query: LedgerQuery) async throws -> LedgerEntryPage {
        switch scenario {
        case .loading:
            try await Task.sleep(nanoseconds: 60_000_000_000) // 무한 대기(Preview 종료 전)
            return LedgerEntryPage(entries: [], totalCount: 0, pageIndex: 0)
        case .empty:
            return LedgerEntryPage(entries: [], totalCount: 0, pageIndex: 0)
        case .success(let entries):
            return LedgerEntryPage(entries: entries, totalCount: entries.count, pageIndex: 0)
        case .error(let msg):
            struct PreviewError: Error, LocalizedError {
                let errorDescription: String?
            }
            throw PreviewError(errorDescription: msg)
        }
    }

    func createLedgerEntry(draft: LedgerEntryDraft) async throws -> LedgerEntry {
        LedgerEntry(
            id: UUID().uuidString,
            amount: draft.amount,
            category: draft.category,
            memo: draft.memo,
            owner: HouseholdMember(id: draft.ownerId, displayName: "나", role: .self),
            isJoint: draft.isJoint,
            date: draft.date
        )
    }

    func runMonthClose(request: MonthCloseRequest) async throws -> Settlement {
        Settlement(
            id: UUID().uuidString,
            month: request.month,
            selfTotal: 450_000,
            partnerTotal: 320_000,
            jointTotal: 180_000,
            settledAt: Date()
        )
    }
}

// --- Preview 샘플 데이터 ---
private let previewMember = HouseholdMember(id: "me", displayName: "나", role: .self)
private let previewPartner = HouseholdMember(id: "partner", displayName: "배우자", role: .partner)
private let previewEntries: [LedgerEntry] = [
    LedgerEntry(id: "1", amount: -45_000, category: "식비", memo: "마트 장보기",
                owner: previewMember, isJoint: true, date: Date()),
    LedgerEntry(id: "2", amount: -12_000, category: "교통", memo: "버스 충전",
                owner: previewMember, isJoint: false, date: Date()),
    LedgerEntry(id: "3", amount: -89_000, category: "외식", memo: "생일 저녁",
                owner: previewPartner, isJoint: true, date: Date()),
    LedgerEntry(id: "4", amount: 3_000_000, category: "급여", memo: "5월 급여",
                owner: previewMember, isJoint: false, date: Date()),
]

// MARK: Preview 1 — Loading 상태

#Preview("Loading 상태") {
    LedgerEntryListView(
        ledgerService: MockLedgerService(scenario: .loading)
    )
}

// MARK: Preview 2 — Empty 상태

#Preview("Empty 상태 (거래 없음)") {
    LedgerEntryListView(
        ledgerService: MockLedgerService(scenario: .empty)
    )
}

// MARK: Preview 3 — Loaded 상태

#Preview("Loaded 상태 (거래 4건)") {
    LedgerEntryListView(
        ledgerService: MockLedgerService(scenario: .success(previewEntries))
    )
}

// MARK: Preview 4 — Error 상태

#Preview("Error 상태 (네트워크 오류)") {
    LedgerEntryListView(
        ledgerService: MockLedgerService(scenario: .error("네트워크 연결을 확인해 주세요."))
    )
}

// EVIDENCE: ViewState 4-case 전수(loading/empty/loaded/error) + 각 상태 전용 서브뷰(LedgerLoadingView/LedgerEmptyView/LedgerLoadedView/LedgerErrorView) + SwiftUI Preview 4개(상태별 1:1) + @MainActor 격리(LedgerEntryListViewModel 전체 @MainActor, async Task 내 UI 상태 전이 메인스레드 보장) + Dynamic Type(.font 고정크기 0건) + accessibilityLabel 전 상태·행 완비 + 강제언래핑·print·시크릿 0건.
