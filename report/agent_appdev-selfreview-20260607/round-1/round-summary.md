# Round 1 — Q=H1(플릿렌즈) · A=H2(클로드) · V=H3(외부 gpt-oss:120b-cloud)

baseline 177 → **181 passed** (가드 4 추가). 디스크 45Gi(APFS OK). ask_council 서버 미응답 → H3=sage(gpt-oss:120b-cloud) 대체.

## Q (H1 플릿렌즈: 허브=조율무결성 / intel=provenance·증거 / narrative=정합 / realestate=결정rigor)
각 항목에 "주장한 강제가 코드경로에 실재하나? 증거 없이 통과 가능한가? 문서주장↔코드 일치?"를 11축으로 질의.

## A (H2) → V (H3 gpt-oss:120b-cloud, refute-first) 결과 — 확정결함 4

| ID | 결함 | 항목 | V판정 | 수정 | 회귀 |
|---|---|---|---|---|---|
| D1 | 서브에이전트 코드=6인데 docstring/README/IDENTITY:13·subagents/README:3 "5" 주장(내부모순) | I3·I11 | CONFIRM | 라이브 로스터 클레임 5→6 (계약=5코어는 보존) | green |
| D2 | `diagnose_failure` static분기 4패턴 ⊊ `_STATIC_PATTERNS` 6 → offmain_actor/missing_await FACT인데 generic next_input | I2 | CONFIRM | `_STATIC_PATTERNS` 재사용(ordering-safe) | green |
| D3 | IDENTITY "38→52 tests" vs 실제 177 | I11 | CONFIRM | "177 tests" | green |
| D4 | `_apply_static_check` artifact-gated → 빈 artifacts BUILD pass가 정적스캔 **조용히** 스킵(anti-sandcastle 구멍, H3 rank1) | I1 | CONFIRM | passed 상태 유지하되 "static check skipped: no artifacts (claimed, not scanned)" 가시화(replay/ship 정직패턴 미러) | green |

수정 파일: `agent_appdev/domain.py`(D2), `agent_appdev/pipeline.py`(D4), `IDENTITY.md`(D2·D3), `agent_appdev/subagents.py`·`subagents/README.md`·`README.md`(D1). 가드테스트 `tests/test_selfreview_round1.py`(+4).

## 관찰(수정 안 함 — refute 또는 범위 밖)
- H3 (a) `GateResult.__new__` 우회 / (b) mutable ctx.results 변조: *hurried-caller* 위협모델 밖(악의적 저수준). frozen dataclass가 정상생성은 차단 → **REFUTE**, 미수정.
- `BUILD_PROMPT.md`("여기부터 복사" 역사적 커미션 프롬프트, security 신설 전 §2/§3 enum=5): retro-편집은 Surgical-Diff 위반 + 역사 왜곡. IDENTITY §4.5가 진화(5→6)를 이미 기록 → **미수정**.
- IDENTITY:4/58/131 "5 서브에이전트를 계약으로" + BUILD_PROMPT:124 `data/backend/frontend/server/test`: G3 계약 당사자=5 코어로 **정확** → 보존.
- I1 (c) 변형: 빈 artifacts 코드게이트를 강제 fail 시키면 결정론 stub 척추 전체가 깨짐(177 테스트). 그래서 fail 아닌 가시화로 처리(정직성↑, 하위호환).

## 11축 점수 (변경 항목 before→after, 5점만점)
- I1 게이트파이프라인: ⑧증거무결성 4, ④정합성 4→5(D4로 silent-skip 제거), 그 외 5. 
- I2 도메인: ⑤신뢰성 4→5(D2), ⑥목적적합성 5. 
- I3 서브에이전트: ⑪드리프트 3→4(D1 라이브문서), ⑨계약정확성 5.
- I11 문서정합: ④정합성 3→4(D1·D3, BUILD_PROMPT 역사잔존으로 5 아님).
- 미감사 항목(I5~I10)은 R2~R6에서 채점.

## 다음(R2): Q=H1 · A=H3(외부가 응답) · V=H2(클로드 검증) — 미감사 I5(bus)·I6(orch)·I7(ledger) 집중
