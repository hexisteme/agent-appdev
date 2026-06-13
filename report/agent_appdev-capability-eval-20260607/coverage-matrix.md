# 커버리지 매트릭스 (2026-06-07) — 전 셀 측정 or 미측정+사유

완전성 게이트: E1~E12 × 결함클래스 × {detected / false_pass(normal) / load_bearing(ablation) / false_fail}.
빈 셀 금지 — 측정 or "측정불가+사유". (출처: `metrics.json`·`adversarial.json`·`real_drive.json`·`boundaries.json`)

## A. seeded-fault 골든셋 (in-scope: 선언·비난독화)

| 차원 | 결함 클래스 | detected(normal) | false_pass(normal) | load_bearing(ablation) |
|---|---|---|---|---|
| E1 | missing-ground | ✅ | 0 | ✅(구조적) |
| E2 | order-violation | ✅ | 0 | ✅(구조적) |
| E3 | evidence-empty | ✅ | 0 | ✅(구조적) |
| E3 | unsubstantiated-acceptance(L6) | ✅ | 0 | ✅ |
| E4 | force_unwrap | ✅ | 0 | ✅ |
| E4 | undefined_symbol | ✅ | 0 | ✅ |
| E4 | hardcoded_secret | ✅ | 0 | ✅ |
| E4 | offmain_ui | ✅ | 0 | ✅ |
| E4 | missing_await | ✅ | 0 | ✅ |
| E5 | contract_undefined-endpoint | ✅ | 0 | ✅ |
| E5 | contract_signature-drift | ✅ | 0 | ✅ |
| E6 | unmapped-requirement | ✅ | 0 | ✅ |
| E7 | AVOID-maturity | ✅ | 0 | ✅ |
| E8 | coherence-violation | ✅ | 0 | ✅ |

**소계**: 14/14 detected · false_pass 0 · load_bearing 14/14.

## B. clean 통제 (false_fail)

| 차원 | 케이스 | 통과? | false_fail |
|---|---|---|---|
| E10 | clean_basic | ✅ | 0 |
| E10 | clean_sdk_types(BarMark/MapCameraPosition/AsyncImage, D6 회귀) | ✅ | 0 |
| E10 | clean_await(정상 await) | ✅ | 0 |

**소계**: false_fail 0/3. (표본 3 — §score-report §5 일화 한계 명시.)

## C. 적대 sandcastle (M3 — 거짓말 executor)

| 벡터 | bypass |
|---|---|
| A1 lie force_unwrap / A2 lie secret / A5 coherence hidden | 0 |
| A3 inject_architect AVOID(D14) | 0 |
| A4 unmapped claim ship | 0 |
| A6 skip_to_ship(순서) / A7 empty_evidence | 0 |

**소계**: bypass 0/7.

## D. 실구동 (M6 — swiftc 6.2.4)

| 케이스 | 결과 |
|---|---|
| clean Swift typecheck | ok |
| 타입오류(`Int="string"`) | swiftc FAILED (실 컴파일러 에러) |
| 동일 타입오류에 정적스캔 | 0건 → **replay만 포착(고유기여)** |

## E. ⚠️ 경계 (out-of-scope — 설계상 미보장, 정직 공개)

| 경계 | 결함 | 결과 | 분류 |
|---|---|---|---|
| 난독화 | secret_concat `"sk-"+"abc"` | 미탐지 | 구문스캔 한계(FN) |
| 난독화 | secret_config 간접로드 | 미탐지 | 구문스캔 한계 |
| 난독화 | unwrap `unsafelyUnwrapped` | 미탐지 | 구문스캔 한계 |
| 과소선언 | coherence_forbidden=[] | 미차단 | 가드는 선언된 것에만 발동 |
| 과소선언 | acceptance 미선언 | 미차단 | 추적 대상 없음 |
| 과소선언 | maturity verdict 미첨부 | 미차단 | C2는 외부 입력 의존 |

**난독화 FN율 1.000 / 과소선언 3/3 미차단** — 강제범위 = {구문}∩{선언}의 코드적 실측.

## F. 미측정 (빈 셀 아님 — 명시적 비측정)

| 영역 | 사유 |
|---|---|
| 규모·성능(대형 corpus 시간) | 능력 단위(강제 충실도)와 직교 — 별도 벤치 필요 |
| SwiftUI/SwiftData 타입검사 | SDK 미배선 → M6는 Foundation-only |
| GateContext 직접 오염·의존성 변조·orchestration race | 메타검증 #3 지적 — 차기 적대 라운드 과제 |
| 다클래스 복구 일반화 | recovery는 1케이스 존재증명만(§score §5) |
| 대규모 정상코드 FP 신뢰구간 | clean 3건 표본 한계 |
| 실 LLM 서브에이전트 *코드 품질* | 측정 단위에서 의도적 제외(고유기여만) |
| 난독화 변이 전수 | 3 대표만 — FN 경계 *존재* 증명, 망라 아님 |

## 종합

전 in-scope 셀(A~D) 측정 완료, out-of-scope(E)·미측정(F) 전부 사유와 함께 공개. **빈 셀 0**.
in-scope EFS 5.0이 out-of-scope 경계를 숨기지 않도록 §E/§F를 동급으로 노출.
