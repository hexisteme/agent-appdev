# 00 — ITEM SET 동결 (2026-06-07, 이후 불변)

대상: `/Volumes/EXT_SSD/bot/agent_appdev` 구성요소. 실코드 전수(2950 LOC, 11 모듈) + 문서 6종 +
tests 24파일 정독으로 확정. 베이스라인 `pytest -q` = **177 passed** (green). 디스크 45Gi 여유(APFS 가드 통과).

11개 항목 (≤14 → 사용자 범위 확인 불요):

| ID | 항목 | 실체(파일·핵심 심볼) |
|---|---|---|
| I1 | 게이트 파이프라인 G0~G6 | `pipeline.py`: `GatePipeline.run_gate`(순서강제), `_apply_static_check`/`_apply_acceptance_check`/`_apply_coherence_check`/`_apply_evidence_replay`, `run_pipeline`(실패시 lock) |
| I2 | 타입가드·도메인 모델 | `domain.py`: `Gate(IntEnum)`, `GateResult`(빈evidence 거부), `BuildSpec`(빈 intel/narrative 거부), `ADR`/`MaturityVerdict`/`AcceptanceCriterion`, `trace_requirements`/`requirement_coverage`, `diagnose_failure`/`grade_failure_cause` |
| I3 | 서브에이전트(6) + G3 계약 | `subagents.py`: `ROLES`(6), `ApiContract`/`ApiEndpoint.signature`, `detect_contract_violations`/`detect_signature_drift`/`check_contract_compatibility`, `render_role_markdown`; `subagents/*.md`(6) |
| I4 | 금지패턴 정적검사 | `static_checks.py`: `scan_text`(force_unwrap/debug_print/offmain_ui/hardcoded_secret), `scan_symbols`(undefined_symbol, corpus), `scan_concurrency`(offmain_actor/missing_await), `scan_files` |
| I5 | 버스 워커 | `bus.py`: `worker_lock`(PID-liveness 재획득), `_atomic_write_json`, `absorb_prior_findings`/`grade_claims`, `resolve_ref`(경로탈출 방어), `deadline_exceeded`, `result_exists`(멱등), `health_check`/`refresh_health` |
| I6 | 오케스트레이터 | `orchestrator.py`: `make_spec`/`make_grounded_spec`, `architect`, executors(`_brief`/`_architect`/`_checklist`/`_integrate`/`_ship`), `run_plan`/`run_build`/`run_interactive_build`, `ground_acceptance_from_intel`/`coherence_forbidden_from_narrative`, `render_plan` |
| I7 | 학습 ledger | `ledger.py`: `BuildLedger`(sqlite schema+`_migrate`), `record_build`/`record_adr`, `gate_stats`/`adr_regret`, `adrs_due_for_review`, `absorb_outcome_log`/`outcome_summary` |
| I8 | CLI | `cli.py`: `plan`/`build`/`run`/`register`/`health`/`stats`, `_parse_gates`, loud-fail `main` |
| I9 | driving/replay/config | `driving.py`(`build_subagent_prompt`/`injected_executor`/`require_agent_tool_executor`), `replay.py`(`ReplayConfig`/`replay_typecheck` APFS-safe), `config.py`(상수·경로·`SHIP_QUALITY_BARS`) |
| I10 | 확장 C1~C4 (횡단) | C1 intel FACT→acceptance(`bus.grade_claims`+`orchestrator.ground_acceptance_from_intel`), C2 newtech 성숙도 게이트(`domain.MaturityVerdict`+`architect_maturity_violations`), C3 narrative coherence 음성게이트(`domain.narrative_coherence_violations`+`pipeline._apply_coherence_check`), C4 빌드실패 인과등급(`domain.grade_failure_cause`) |
| I11 | 정체성·문서 정합 | `IDENTITY.md`/`README.md`/`USAGE.md`/`BUILD_PROMPT.md`/`PROTOCOL_V2_PROPOSAL.md` ↔ 실코드 드리프트 |

## 11축 채점 스키마 (각 항목, 0~5)
공통: ①흥미성 ②유용성 ③완성도 ④정합성 ⑤신뢰성 ⑥목적적합성
도메인: ⑦타입강제 무결성 ⑧증거 무결성 ⑨계약 정확성(FP/FN) ⑩정적검사 정밀도/재현율 ⑪문서-코드 드리프트

## 6순열 (3역할 Q/A/V × 3담당 H1 플릿 / H2 클로드 / H3 외부결합)
R1 Q=H1 A=H2 V=H3 · R2 Q=H1 A=H3 V=H2 · R3 Q=H2 A=H1 V=H3 · R4 Q=H2 A=H3 V=H1 · R5 Q=H3 A=H1 V=H2 · R6 Q=H3 A=H2 V=H1

## 가용성 메모
- wisdom-council(ask_council MCP) 서버 미응답(SessionStart 훅 확인) → H3 의 council 슬롯은 **sage(cross-family) + sympy/lean/wolfram + serena**로 대체. 필요시 사용자에 기동 요청.
- sage-ollama(로컬 gemma) 사용 시 `df -h /` 재확인(현재 45Gi OK), 작은 모델 우선, oMLX 금지.

## 라운드 진입 전 후보 결함 (H2 deep-read, V로 검증 예정)
- **D1 (I11/I3, 확정·결정론 교차확인됨)**: 코드 서브에이전트=6 인데 README:30·BUILD_PROMPT:1/41/111·subagents.py:1 독스트링·IDENTITY:4/13/110/131 이 "5"로 주장. IDENTITY 자체 4행("5")↔95행("6개") 내부 모순.
- (그 외 후보는 각 라운드 Q 단계에서 항목별 생성)
