# Round 5 — Q=H3(외부 gemini-2.5-flash 질문생성) · A=H1(플릿렌즈 일반에이전트 경험응답) · V=H2(클로드 검증)

192 → **195 passed** (가드 3). 집중: 미감사 I9(driving/replay/config). Q=H3가 5개 결함가설 생성 → A=H1 코드실행 응답 → V=H2 adjudication.

## 5 가설 결과

| # | 가설 | 항목 | A(H1) 시연 | V(H2) | 처리 |
|---|---|---|---|---|---|
| H1 | replay timeout/OSError가 'failed'(green 오차단)? | I9 replay | 'skipped' 확인(fake toolchain OSError/timeout) | NO-DEFECT 동의 | — |
| H2 | build_subagent_prompt(SHIP)가 ROLES(frontend owns SHIP)와 불일치 raise? | I9 driving | SHIP은 _ship_executor observation-driven 별도 seam | NO-DEFECT 동의 | — |
| H3 | config BUS_ROOT 비이식적 하드경로? | I9 config | `REPO_ROOT.parent` 완전상대, 레이아웃 불변식(PROTOCOL §0) | NO-DEFECT 동의 | 관찰 |
| **H4** | replay flatten 충돌 silent overwrite | I9 replay | 'a/b.swift'='a_b.swift'→1파일 손실 시연 | **DEFECT(LOW) — anti-silent 위배** | **D12 수정** |
| H5 | injected_executor artifacts.update last-writer-wins | I9 driving | 덮어씀 시연, 단 현 파이프라인 미발동(순차·네임스페이스 분리) | LOW latent | 관찰 |

## D12 수정 (anti-silent)
`replay.py`: `_unique_flat_names()` 결정론 충돌-dedup(sorted, no hash/clock; 충돌만 숫자 prefix, 비충돌은 readable 유지). `replay_typecheck` write 루프가 이를 사용. 가드 `tests/test_selfreview_round5.py`(+3: 충돌 분리/입력순서 무관 결정론/비충돌 readability). agent의 `hash()` 제안은 PYTHONHASHSEED 비결정론이라 **거부** — 이 시스템 결정론 불변식 준수.

## 관찰
- H5 artifacts.update 충돌: 현재 미발동(run_interactive_build는 게이트당 단일 injected). fan-out subagent를 단일 ctx에 병합 배선 시 collision-surfacing 권고.
- H3 BUS_ROOT: 하드경로 아님이나 sibling 레이아웃(`<repo>/../.orchestra`)은 PROTOCOL 계약 — 이식 시 동반 이동 필요(문서화됨).

## 11축 점수
- I9 driving/replay/config: ⑤신뢰성 5(replay advisory contract·loud-fail seam 견고), ④정합성 4→5(D12로 silent overwrite 제거), ⑥목적적합성 5.

## 다음(R6): Q=H3(외부 holistic 질문) · A=H2(클로드 종합응답) · V=H1(플릿 최종검증) — 시스템 전체 약속 이행 + 잔여 거짓주장 최종 스윕
