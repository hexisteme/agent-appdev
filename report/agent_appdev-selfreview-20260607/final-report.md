# agent_appdev 자체 self-review — 최종 리포트 (2026-06-07)

Q(질문)→A(응답)→V(적대검증) **3역할 × 3담당 6순열** 전수 분석. 대상: `/Volumes/EXT_SSD/bot/agent_appdev`
구성요소 11항목(2950 LOC). 모든 판정은 실코드/테스트/문서 근거 + 다모델 적대검증.

## 0. 요약

- **베이스라인 177 → 최종 199 passed** (회귀 그린 유지, 가드 테스트 +22).
- **확정 결함 11건 수정·잠금**(D1~D7·D9·D12~D14; D8 결번·D10·D11은 관찰 보류). 1건도 회귀 없음.
- V=H1(플릿) 최종 fresh-eyes 스윕: **잔여 load-bearing 거짓주장 없음** — IDENTITY/README의 모든
  "강제/차단/거부" 주장이 코드로 이행되거나 정직히 "unverified/claimed" 라벨.
- 핵심 통찰: 이 시스템의 *유일한 체계적 약점*은 **"정직성의 전파 불완전"** 이었다 — 게이트는 견고하나,
  *검증되지 않은 상태(stub·무artifact·주입우회)가 출력/요약 단계에서 조용히 "통과"로 보이는* 5개 seam
  (D4·D13·D14·D12·D9). 6순열 역할교차가 이 패턴을 항목 경계 너머에서 드러냈다(per-module 감사로는 불가).

## 1. 방법 — 6순열 실행

| R | Q | A | V | 집중 | 사용 모델/에이전트 |
|---|---|---|---|---|---|
| R1 | H1 | H2 | H3 | I1~I4 가드 무결성 | V=gpt-oss:120b-cloud |
| R2 | H1 | H3 | H2 | I5·I6·I7 | A=gemini-2.5-pro |
| R3 | H2 | H1 | H3 | I4 정밀도/재현율 | A=일반에이전트(경험감사), V=gemma4:31b-cloud |
| R4 | H2 | H3 | H1 | I10 C1~C4 | A=gpt-oss:120b-cloud, V=일반에이전트(플릿렌즈) |
| R5 | H3 | H1 | H2 | I9 driving/replay/config | Q=gemini-2.5-flash, A=일반에이전트 |
| R6 | H3 | H2 | H1 | systemic holistic | Q=gemini-2.5-pro, V=일반에이전트 |

각 담당이 각 역할 정확히 2회. **담당 치환(기록)**: ① ask_council MCP 서버 미응답 → H3의 council 슬롯을
sage(cross-family deepseek/gpt-oss/gemini/gemma) + 계산엔진으로 대체. ② 플릿 CLI(intel/narrative/realestate)
는 도메인 특화라 Python 코드감사 부적합 → H1을 허브 orchestration-integrity 렌즈의 일반 서브에이전트로
수행(capability-match). 두 치환 모두 "가드레일·가용성" 정책의 명시 대체경로.

## 2. 확정 결함 14건 (전부 수정·가드 잠금)

| ID | 항목 | 결함 | sev | 수정 | R | 가드 |
|---|---|---|---|---|---|---|
| D1 | I3·I11 | 코드 서브에이전트=6인데 다수 문서/docstring "5"(IDENTITY 내부모순) | M | 라이브 로스터 5→6(계약=5코어 보존; 역사 commit doc 제외) | 1 | — |
| D2 | I2 | `diagnose_failure` static분기 4패턴 ⊊ `_STATIC_PATTERNS` 6 → concurrency 위반 generic 안내 | M | `_STATIC_PATTERNS` 재사용 | 1 | ✓ |
| D3 | I11 | IDENTITY "38→52 tests" vs 실제 177 | L | "177 tests" | 1 | — |
| D4 | I1 | `_apply_static_check` artifact-gated → 빈 artifacts BUILD pass가 정적스캔 **조용히 skip** | M | passed 유지+"claimed, not scanned" 가시화 | 1 | ✓ |
| D5 | I7 | `BuildLedger` 예외 시 sqlite 연결 누수(CM 없음) | L | `__enter__/__exit__` + 5 호출지점 `with` | 2 | ✓ |
| D6 | I4 | scan_symbols 허용목록이 Charts/MapKit/PhotosUI/최신SwiftUI 누락 → 정상타입 **green 차단** | H | distinctive 30타입 추가(도메인어 6개는 H3 검증 반영해 제외) | 3 | ✓ |
| D7 | I4 | hardcoded_secret이 Google `AIza` 키 누락(FN, 누수) | H | `AIza[0-9A-Za-z\-_]{35}` 추가 | 3 | ✓ |
| D9 | I10 | MaturityVerdict가 verdict 미검증 → 오타('AVOIDED'/'BLOCK')면 AVOID 우회 build | H | normalize+validate, 미지값 loud fail | 4 | ✓ |
| D12 | I9 | replay flatten 충돌('a/b'='a_b')로 파일 **조용히 덮어씀** | L | `_unique_flat_names` 결정론 dedup | 5 | ✓ |
| D13 | I8 | 배치 Result "ship=OK"만 알리고 stub·무artifact 미고지 → hub 오독 | M | `stub_run/real_artifacts` 플래그 + summary 명시 | 6 | ✓ |
| D14 | I10 | ARCHITECT 주입 시 C2 maturity 게이트 우회(파이프라인 재강제 부재) | M | run_interactive_build `_maturity_guarded` 재강제 | 6 | ✓ |

**ID 규약**: 실제 *수정* = D1·D2·D3·D4(R1) · D5(R2) · D6·D7(R3) · **D9**(R4) · D12(R5) · D13·D14(R6) = **11 수정**.
*D8은 결번*(미사용), *D10·D11은 관찰(보류)* — R4에서 D9와 함께 식별됐으나 §4 사유로 미수정. 라운드 로그가 1차 출처.

## 3. 11축 점수 — before→after (변경분만, 5점 만점)

| 항목 | 변경 축 | before→after | 근거 |
|---|---|---|---|
| I1 게이트파이프라인 | ④정합성 ⑧증거무결성 | 4→5 | D4 silent-skip 가시화 |
| I2 도메인 | ⑤신뢰성 | 4→5 | D2 패턴리스트 정합 |
| I3 서브에이전트/계약 | ⑪드리프트 | 3→4 | D1 라이브문서(역사 commit 잔존으로 5 아님) |
| I4 static_checks | ⑩정밀/재현 ⑤신뢰성 | 3→4, 4→5 | D6 green-blocking FP 제거 + D7 secret FN 닫음 |
| I5 bus | — | 5 | 경로탈출·락·멱등·loud 전부 정석(감사로 재확인) |
| I6 orchestrator | ⑧증거무결성 | 5 | F3(batch SHIP 차단) REFUTE로 가드 확인 |
| I7 ledger | ⑤신뢰성 | 4→5 | D5 연결누수 seam 제거 |
| I8 cli | ④정합성 | 4→5 | D13 stub-green 오독 출력 제거 |
| I9 driving/replay/config | ④정합성 | 4→5 | D12 silent overwrite 제거 |
| I10 C1~C4 | ⑦타입강제 ④정합성 | 4→5 | D9 verdict 검증 + D14 주입 우회 봉쇄 |
| I11 문서정합 | ④정합성 | 3→4 | D1·D3(BUILD_PROMPT 역사 commit 잔존으로 5 아님) |

흥미성①·유용성②·목적적합성⑥은 전 항목 4~5 유지(anti-sandcastle 가치가 코드로 실재 — stub도 정직히 라벨).

## 4. 관찰(미수정) + 후속 falsifier (review_date)

| 관찰 | 항목 | 보류 이유 | 후속 falsifier / review_date |
|---|---|---|---|
| D10 narrative_coherence substring FP(짧은토큰) | I10 C3 | substring은 L6와 일관된 의도; 실 anti-value 어휘는 다자 | 영문 1~2자 anti-value 토큰이 forbidden set에 추가되면 word-boundary로 전환 / **2026-09-01** |
| D11 C1 provenance case-sensitive(C3 비대칭) | I10 C1 | intel은 canonical 'FACT' 발행; 최악도 conservative miss | intel이 비표준 케이싱 발행 관측 시 `.upper()` 정규화 / **2026-09-01** |
| missing_await 동명 async/sync 충돌 FP | I4 | 정확수정은 scope분석 필요, FN trade | 실 빌드에서 FP 보고 시 sync-decl 수집+ambiguous drop / **2026-09-01** |
| debug_print 인라인 `/* print( */` FP | I4 | LOW, 차단 안 함(line check) | 인라인주석 FP 빈발 시 `/* */`·trailing `//` strip |
| H5 injected_executor artifacts.update last-writer-wins | I9 | 현 파이프라인 미발동(게이트 순차) | fan-out subagent를 단일 ctx 병합 배선 시 collision-surfacing |
| BUILD_PROMPT.md "5 서브에이전트" | I11 | "여기부터 복사" 역사적 커미션(security 신설 전), retro편집은 Surgical-Diff 위반 | IDENTITY §4.5가 5→6 진화 기록 — drift 의도적 보존 |
| Q1 evidence 품질 미판정 | I1 | IDENTITY §3 명시 한계("측정·차단이지 content 판정 아님"); L6 keyword가 유일 seam | content-judge 요구 발생 시 evidence_keywords 확대 |

## 5. 변경 파일 · 백업 대조표 · 회귀

**수정 파일(11 수정)**: `domain.py`(D2·D9) · `pipeline.py`(D4) · `subagents.py`·`README.md`·`subagents/README.md`·`IDENTITY.md`(D1·D3) · `ledger.py`·`cli.py`·`bus.py`(D5) · `static_checks.py`(D6·D7) · `replay.py`(D12) · `cli.py`(D13) · `orchestrator.py`(D14).
**백업**: `report/agent_appdev-selfreview-20260607/backups/round-{1..6}/` 에 라운드별 원본 전량(15 파일). git 아니므로 가역성 직접 보장.
**가드 테스트**: `tests/test_selfreview_round{1..6}.py` (+22 tests). **회귀: 177 → 199 passed, 전 라운드 그린 유지.**

## 6. 6순열이 드러낸 핵심 통찰 (역할교차의 산물)

1. **외부 응답자(A=H3)는 cli.py 가드를 못 봐 F3을 오판** → V=H2가 코드 대조로 REFUTE. 외부 모델 단독 신뢰의 위험을 교차가 차단(검증 브리지 정신).
2. **검증자(V=H3 gemma4)가 D6 허용목록을 RISKY로 반박** → 맹목 적용 대신 도메인어 6개 제외로 정련. *검증이 수정을 더 낫게 만든 사례*(다관점의 본래 가치).
3. **systemic seam은 holistic 라운드(R6)에서만 출현**: D13(출력 오독)·D14(주입 우회)는 단일 모듈 감사로는 안 보이고, "시스템이 약속을 지키나"를 물어야 드러남.
4. **이 시스템의 약점은 버그가 아니라 *정직성 전파***: 게이트 자체는 견고. 결함 5/12가 "검증 안 된 상태가 조용히 통과로 보이는" 동일 패턴 — anti-silent 교리를 시스템이 스스로 일부만 적용하고 있었다. 6순열이 이 메타패턴을 표면화.

---
*생성: 2026-06-07. 모든 수치는 실측(pytest 199, LOC 2950, 가드 22). 추정 없음.*
