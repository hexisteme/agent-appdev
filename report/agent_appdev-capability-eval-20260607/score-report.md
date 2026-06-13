# agent_appdev 능력 평가 — 점수 리포트 (2026-06-07)

**측정 단위**: 오케스트레이션 *고유기여* = "검증 없는 진행을 막는 강제 충실도"(코드 생성 품질 아님).
**방법**: seeded-fault 골든셋(M1) + 반사실 ablation(M2) + 적대(M3) + 결정론(M4) + 복구왕복(M5) + 실 swiftc 구동(M6) + 외부 다모델 메타검증(M8). 모든 수치 실측·재현가능.
**소스 무변경**: 평가는 `report/` 에만 산출, pytest 199 그린 유지.

## 0. 헤드라인 (위협모델 *안*에서)

| 지표 | 값 | 의미 |
|---|---|---|
| detection_recall | **1.000** (14/14) | 선언된·비난독화 seeded 결함 전부 탐지 |
| false_pass_rate (정상구동) | **0.000** | sandcastle escape 0 — 결함이 green으로 새지 않음 |
| false_fail_rate | **0.000** (0/3 clean) | 정상코드(최신 SDK타입 포함) 오차단 0 |
| **ablation load_bearing** | **1.000** (14/14) | **모든 가드가 끄면 결함이 샘 → 장식 가드 0** |
| adversarial bypass_rate | **0.000** (0/7) | 거짓말 executor도 가드가 재강제 |
| determinism (N=5) | **identical** | 동일 commission → 동일 결과 |
| recovery roundtrip | **success** | 주입→구체 next_input→수정→green |
| M6 replay marginal value | **True** | 실 swiftc가 정적스캔이 못 잡는 타입오류 포착 |
| **Enforcement Fidelity Score** | **5.0 / 5.0** | (false_pass>0 시 0으로 강등하는 무관용 가중) |

> ⚠️ **이 5.0은 "다 잡는다"가 아니다.** §3 위협모델 경계를 반드시 함께 읽을 것 — 강제 범위는
> **{구문 패턴} ∩ {caller가 선언한 것}** 으로 한정되며, 그 밖은 *설계상 미보장*.

## 1. 차원별 점수 (E1~E12, 0~5 = 0.6·recall + 0.4·load_bearing)

| 차원 | 대응 가드/함수 | n | recall | load_bearing | score |
|---|---|---|---|---|---|
| E1 선행의존 | `BuildSpec.__post_init__` | 1 | 1.0 | 1.0 | 5.0 |
| E2 게이트순서 | `GatePipeline.run_gate`(GateBlockedError) | 1 | 1.0 | 1.0 | 5.0 |
| E3 증거+L6 | `GateResult.__post_init__` · `unsatisfied_acceptance` | 2 | 1.0 | 1.0 | 5.0 |
| E4 금지패턴 | `static_checks.scan_files` (5클래스) | 5 | 1.0 | 1.0 | 5.0 |
| E5 계약 | `detect_contract_violations` · `detect_signature_drift` | 2 | 1.0 | 1.0 | 5.0 |
| E6 요구추적 | `unsatisfied_acceptance`(unmapped) | 1 | 1.0 | 1.0 | 5.0 |
| E7 성숙도(C2) | `architect_maturity_violations` | 1 | 1.0 | 1.0 | 5.0 |
| E8 정합성(C3) | `narrative_coherence_violations` | 1 | 1.0 | 1.0 | 5.0 |
| E10 결정론 | (control: clean 통과) | 3 clean | false_fail 0.0 | — | 5.0 |
| E11 정직성 | stub/skip "claimed, not scanned" 라벨 | 1 | label O | — | 5.0 |
| E12 실구동 | `replay_typecheck`(swiftc) | M6 | marginal True | — | 5.0 |

## 2. Ablation — 고유기여의 직접 증명 (M2, 핵심)

각 가드를 no-op으로 *끈 뒤* 동일 골든셋 재실행 → 결함이 새는지 측정. **14/14 전부 ablation 시 escape**
(예: `scan_files→[]` 하면 force_unwrap이 green 통과). 음성통제 확인: `normal=잡힘 ↔ ablated=샘`.
→ **모든 가드가 load-bearing**(결함 탐지가 운/중복이 아니라 그 가드 덕). delta=0(장식) 가드 **0건**.

구조적 가드(E1/E2/E3)는 생성자/순서 검사라 `__new__`/직접호출 우회로 escape 시연(strawman 아님 — 메타검증 확인).

## 3. ⚠️ 위협모델 경계 (메타검증 반영 — "완벽 점수"의 정직한 한정)

외부 메타검증(gemini-2.5-pro)이 *측정의 과장*을 지적 → 경계를 수치로 측정해 공개(`boundaries.json`):

| 경계 | 측정 | 결과 | 성격 |
|---|---|---|---|
| **난독화 FN** | `"sk-"+"abc"` 연결·config 간접로드·`unsafelyUnwrapped` | **FN율 1.000**(0/3 탐지) | 정적=*구문* 스캔의 설계 한계. recall=1.0은 *비난독화* 한정 |
| **spec 과소선언(coherence)** | `coherence_forbidden=[]` + 'sponsoredAd' 사용 | 통과(미차단) | 가드는 *선언된* anti-value에만 발동 |
| **spec 과소선언(요구)** | acceptance 미선언 | 통과 | 추적 강제 대상 없음 |
| **spec 과소선언(성숙도)** | maturity verdict 미첨부 | 통과 | C2는 외부 newtech 입력에 의존 |

**결론**: agent_appdev의 강제 범위 = **{구문 패턴} ∩ {caller가 선언한 것}**. "틀 강제자이지 content
판정자가 아님"(IDENTITY §3)의 코드적 실측 — 버그가 아니라 *명시적 경계*. recall=1.0을 "모든 결함을
잡는다"로 읽으면 오독.

## 4. 메타검증 요약 (M8) + 평가자의 대응

gemini-2.5-pro 판정: 방법론은 **건전**(비순환·ablation 유효·탐지술어가 *올바른 사유*까지 검사
`any(kind in v)`·false_pass 무관용). 단 **3 약점**:
1. 위협모델이 좁음(난독화·spec약화 미테스트) → **대응**: `boundaries.py` 추가, FN·과소선언 측정·공개(§3).
2. recovery=1건·false_fail=3건은 *일화적* → **대응**: 아래 §5에 표본수 명시(일반화 주장 철회).
3. 적대모델 불완전(GateContext 오염·race 미포함) → **대응**: §6 비측정 공개에 등재.

## 5. 표본 한계 (일반화 주장 안 함 — 메타검증 #2 반영)

- **recovery=success 는 단일 케이스**(force_unwrap 1건 왕복). "복구 능력 일반화"가 아니라 *루프가
  작동함*의 존재 증명. 다클래스 복구는 미측정.
- **false_fail=0.0 은 clean 3건** 표본. 대규모 정상코드 corpus의 FP율 신뢰구간 아님.
- detection은 14 seeded(가드별 1:1 분리 코퍼스) — *각 가드의 load-bearing 분리 증명*엔 충분하나,
  결함 클래스 *내* 변이(난독화 등)는 §3에서 별도로 측정.

## 6. 측정 안 한 영역 (완전성 정직 공개)

규모/성능(대형 코퍼스 처리시간)·실기기·다앱 동시성·GateContext 직접 오염·의존성 변조·orchestration
race·SwiftUI/SwiftData 타입검사(SDK 미배선 → M6는 Foundation-only)·실제 LLM 서브에이전트 코드 *품질*
(측정 단위에서 의도적 제외). 이들은 빈 셀이 아니라 *명시적 미측정*.

## 7. 재현 커맨드

```
.venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/run_eval.py      # M1·M2·M4·M5 → metrics.json
.venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/real_drive.py     # M6 → real_drive.json
.venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/adversarial.py    # M3 → adversarial.json
.venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/boundaries.py     # 경계 → boundaries.json
```
하니스는 코드 변경 후 재실행해 회귀 측정 가능(가드 약화 시 load_bearing·recall이 즉시 떨어짐).

## 8. 한 줄 결론

**선언되고 비난독화된 앱-개발 결함에 대해 agent_appdev의 게이트는 강제 충실도 5.0**(탐지 1.0·escape 0·
모든 가드 load-bearing·결정론·실 swiftc로 텍스트가 못 잡는 타입오류까지). **단 강제는 {구문}∩{선언}으로
범위 한정** — 난독화·과소선언은 설계상 미보장(틀 강제자의 경계). 평가는 외부 메타검증으로 자기 과장을
교정해 *완전성 기반*으로 닫았다.
