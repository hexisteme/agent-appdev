# Round 3 — Q=H2(클로드 질문) · A=H1(플릿렌즈 일반에이전트, 경험 감사) · V=H3(외부 gemma4:31b-cloud)

183 → **188 passed** (가드 5). 집중: I4 static_checks 정밀도/재현율(⑩축). H1 답변자는 일반 서브에이전트에 허브 orchestration-integrity 렌즈 부여(플릿 도메인 CLI는 코드감사 부적합 → capability-match 치환, 기록).

## A (H1) 경험 감사 — 코드 실행으로 FP/FN 시연. V (H3 gemma4) 적대검증 → H2 종합.

| # | 결함 | 항목 | severity | V(H3) | 처리 |
|---|---|---|---|---|---|
| D6 | scan_symbols 허용목록이 Charts/MapKit/PhotosUI/최신SwiftUI 누락 → 정상 타입을 undefined_symbol로 **green 차단**(모듈 자칭 최악 케이스) | I4 | HIGH | "RISKY: Map/Chart/Marker/Annotation/Observable/CodingKeys는 도메인어 충돌→FN" | **D6 정련 수정** |
| D7 | hardcoded_secret이 Google `AIza…` 키 누락(FN, 누수) | I4 | HIGH | "OK, AIza+35 고정밀 FP무시가능" | **D7 수정** |
| — | missing_await 이름충돌 FP(동명 async/sync) | I4 | MOD | (H1 제안 fix는 FN 유발) | 관찰(D8 보류) |
| — | debug_print 인라인 `/* print( */` FP | I4 | LOW | — | 관찰 |

## 다관점 종합(H3 검증 반영 → 맹목적용 아님)
gemma4의 RISKY 지적 수용: `Map/Chart/Marker/Annotation/Observable/CodingKeys`는 (1) call-form 사용이 이미 clean(repro: `Map{Marker()}` 미flag), (2) 도메인어 충돌 위험 → **허용목록에서 제외**. distinctive 타입(BarMark·MapCameraPosition·PhotosPickerItem·AsyncImage·ColorScheme·EnvironmentValues 등 30개)만 추가 → green-blocking FP 제거 + recall 보존(undefined `Marker`는 여전히 탐지, 가드 `test_d6_omitted_ambiguous_name_still_catchable`).

## 수정 내역
`static_checks.py`: `_SWIFT_KNOWN_TYPES` +30 distinctive SDK타입(D6), `_SECRET_TOKEN` +`AIza[0-9A-Za-z\-_]{35}`(D7). 가드 `tests/test_selfreview_round3.py`(+5). 단, 첫 시도 D7 테스트가 *테스트 문자열 버그*(AIza+36자→`\b` 불일치)로 실패 → 실제 키 길이(AIza+35=39)로 교정, 수정코드는 정상.

## 관찰(미수정, 최종리포트 후속 falsifier)
- D8 missing_await 동명 async/sync 충돌 FP: 정확수정은 sync decl 수집+ambiguous drop 필요(scope분석). MOD severity, FN trade. review_date 권고.
- debug_print 인라인 블록주석 FP(LOW): `/* */`·trailing `//` strip 권고.
- secret FN 잔여: AWS 40자 무접두 secret(엔트로피 필요-FP과다로 미채택), JWT/connection-string(block-on-FP 위험으로 미채택). 관찰.

## 11축 점수
- I4 static_checks: ⑩정밀도/재현율 3→4(green-blocking FP 다수 제거 + 핵심 secret FN 닫음; D8/인라인주석 잔존으로 5 아님), ⑤신뢰성 4→5, ⑥목적적합성 5.

## 다음(R4): Q=H2 · A=H3(외부 응답) · V=H1(플릿 검증) — I10(C1~C4) 정밀 + 잔여 횡단
