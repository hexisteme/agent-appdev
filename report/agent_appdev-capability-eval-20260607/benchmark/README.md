# agent_appdev 능력 벤치마크 (재사용)

오케스트레이션 *고유기여*(검증 없는 진행을 막는 강제 충실도)를 측정한다. 코드 생성 품질이 아니다.
소스를 수정하지 않는다(읽기전용). 결과는 `../score-report.md` · `../coverage-matrix.md`.

## 실행 (cwd = /Volumes/EXT_SSD/bot/agent_appdev)
```
.venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/run_eval.py    # M1 탐지·M2 ablation·M4 결정론·M5 복구 → metrics.json
.venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/real_drive.py   # M6 실 swiftc → real_drive.json
.venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/adversarial.py  # M3 sandcastle → adversarial.json
.venv/bin/python report/agent_appdev-capability-eval-20260607/benchmark/boundaries.py   # 위협모델 경계 → boundaries.json
```

## 구성
- `harness.py` — 골든셋(`CASES`: 결함클래스별 실 파이프라인 구동) + `ablate()`(가드 no-op 반사실) + `structural_escape()`(생성자/순서 가드 우회 시연).
- `run_eval.py` — 정상탐지 vs ablation delta(load-bearing 증명) + 결정론 N=5 + 복구왕복 + 점수.
- `real_drive.py` — replay enforcing(swiftc)가 정적스캔이 못 잡는 실 타입오류 포착하는지.
- `adversarial.py` — 거짓말 executor(passed=True+violations=()) 우회율.
- `boundaries.py` — 난독화 FN·spec 과소선언(강제 범위 = {구문}∩{선언}).

## 핵심 측정 원리
- **Ablation = 고유기여 증명**: 가드를 끄면 결함이 새는지로 "그 가드가 load-bearing"임을 falsifiable하게 증명. delta=0이면 장식.
- **false_pass 무관용**: 정상구동에서 결함 1건이라도 green이면 EFS=0.
- **메타검증**: 외부 다모델이 *측정 자체*를 적대 재검(레니언시/순환/표본). 발견을 `boundaries.py`+표본공개로 반영.

## 확장(가드 추가/약화 회귀)
새 결함클래스 → `harness._build_cases()`에 `Case` 추가(+ `ablate()`에 가드 키). 코드 가드를 약화시키면
`load_bearing`·`recall`이 즉시 떨어져 회귀를 잡는다. in-scope 점수가 out-of-scope 경계(§E)를 숨기지
않도록 `boundaries.py`도 함께 갱신할 것.

## 한계 (정직)
recall=1.0은 *선언·비난독화* 한정. recovery=1케이스·clean 3건은 일화(일반화 아님). 규모/성능·실기기·
GateContext 오염·SDK 타입검사는 미측정(사유: coverage-matrix §F).
