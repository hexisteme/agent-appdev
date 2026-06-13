# Round 2 — Q=H1(플릿렌즈) · A=H3(외부 gemini-2.5-pro 응답) · V=H2(클로드 검증)

181 → **183 passed** (가드 2 추가). 집중: 미감사 I5(bus)·I6(orch)·I7(ledger). 모델 로테이션: gemini-2.5-pro(Google 계열, R1 gpt-oss와 다른 패밀리).

## A (H3 gemini-2.5-pro) 응답 3건 → V (H2 클로드, 코드 대조 검증)

| # | H3 주장 | 항목 | V판정(H2) | 처리 |
|---|---|---|---|---|
| F1 | BuildLedger 예외 시 sqlite 연결 누수(try/finally·CM 없음) | I7 | **CONFIRM**(저severity: process-exit가 회수·post-commit 무락이나 핫패스 seam 부재) | **D5 수정** |
| F2 | extract_prior_refs substring 분류 모호(ref에 'intel'·'narrative' 동시/오분류) | I5 | **CONFIRM(실재) → 관찰**: 명명규약상 저빈도 + 휴리스틱 수정이 회귀위험. PROTOCOL v2 role-keyed refs 권고 | 관찰 |
| F3 | intel FACT unmapped → batch SHIP 영구 차단 | I6 | **REFUTE**: `cli.py:_run_task`의 make_spec는 `intel_grounding`을 의도적 미전달(160-164행 주석). H3이 cli.py 가드 미관측 | 미수정 |

H3 dismissals(no-defect) 재검증(H2 동의): resolve_ref 경로탈출(resolve→relative_to 정석), worker_lock TOCTOU(O_EXCL 원자성), AbsorbError 미swallow(cmd_run이 loud fail), run_interactive_build 기본executor(의도적 loud fail), gate_stats div0(`if n else None` 가드), adrs_due ISO 비교(전제 문서화). 모두 **동의 — 결함 아님**.

## D5 수정 내역
`ledger.py`: `BuildLedger.__enter__/__exit__` 추가(예외 시에도 close, idempotent). 호출지점 `with` 전환: `cli.py` cmd_plan/cmd_build/_run_task/cmd_stats(4), `bus.py` health_check(1). 가드 `tests/test_selfreview_round2.py`(+2: 정상/예외 종료 모두 연결 닫힘). CLI 스모크(plan·stats) OK.

## 11축 점수 (변경/신규 채점)
- I5 bus: ⑤신뢰성 5(경로탈출·락·멱등·loud 모두 정석), ④정합성 5; ⑦/⑧ 해당약함. 단 extract_prior_refs ⑨류 휴리스틱 4(관찰). 종합 강건.
- I6 orchestrator: ⑥목적적합성 5(grounding 닫힌루프), ⑤신뢰성 5, ④정합성 5. F3 가드 확인으로 ⑧증거무결성 5.
- I7 ledger: ⑤신뢰성 4→5(D5로 연결누수 seam 제거), ③완성도 4(학습루프 미완은 정직히 TODO 표기 → 감점 아님).

## 다음(R3): Q=H2 · A=H1(플릿 응답) · V=H3(외부 검증) — 미감사 I4(static_checks)·I8(cli)·I9(driving/replay) + I10(C1~C4) 정밀
