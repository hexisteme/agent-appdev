# Round 4 — Q=H2(클로드 질문) · A=H3(외부 gpt-oss:120b-cloud 응답) · V=H1(플릿 검증자)

188 → **192 passed** (가드 4). 집중: I10(C1~C4 확장) 정밀. 모델: gpt-oss:120b-cloud(openai/gpt-5 openrouter 크레딧 부족으로 폴백).

## A (H3) C1~C4 감사 → 확정/관찰 → V (H1 플릿 검증자) 적대확인

| # | 결함 | 항목 | severity | 처리 | V(H1) |
|---|---|---|---|---|---|
| D9 | `MaturityVerdict`가 verdict를 {ADOPT,TRIAL,HOLD,AVOID}로 미검증 → 오타('AVOIDED'/'BLOCK')면 `verdict_blocks_adoption`=False → newtech-거부 스택이 **조용히 build**(anti-sandcastle 구멍) | I10(C2) | HIGH | **수정**: normalize(upper)+validate, 미지값 loud fail | CONFIRM 안전+완전봉쇄 |
| D10 | `narrative_coherence_violations` substring → 1~2자 forbidden 토큰 FP로 SHIP 오강등 | I10(C3) | MED | **관찰**: substring은 L6와 일관된 의도; 실제 anti-value 어휘(협찬/AI생성/유료노출)는 다자 → 무FP | AGREE 보류 |
| D11 | C1 provenance exact-set(case-sensitive) vs C3 `.upper()` 비대칭 | I10(C1) | LOW | **관찰**: intel은 canonical 'FACT' 발행, 최악도 conservative miss | AGREE 보류 |

## D9 수정 내역
`domain.py`: 모듈상수 `_ALLOWED_VERDICTS` + `MaturityVerdict.__post_init__`에서 `clean=verdict.strip().upper()` 검증·정규화(케이싱 관대, 미지값 ValueError). 가드 `tests/test_selfreview_round4.py`(+4: 미지값 raise / 케이싱 정규화 / 소문자 'avoid'도 G1 차단 / canonical 불변). V=H1 독립검증: free-form newtech 구성경로 부재(테스트만 생성·architect에 주입), optional seam(None=no-op) 유지, 대문자 정규화가 verdict_blocks_adoption(`.upper()`)·render_plan·architect rationale 모든 소비자와 일관.

## 11축 점수
- I10 C1~C4: ⑦타입강제 무결성 4→5(C2 verdict 검증 추가로 seam 무결), ⑤신뢰성 5, ⑧증거무결성 5. C3 substring FP는 관찰(설계의도)이라 감점 아님.

## 다음(R5): Q=H3(외부 질문생성) · A=H1(플릿 응답) · V=H2(클로드 검증) — 미감사 I9(driving/replay/config) + 최종 fresh-eyes 스윕
