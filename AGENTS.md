# AGENTS.md — agent_appdev 빌드 기록

## 2026-05-29 — 초기 빌드 (BUILD_PROMPT.md 커미션)

앱개발 전문 오케스트레이터. 모래성 방지 = 게이트 파이프라인 + 5 서브에이전트 + 버스 워커.

### 구조
```
agent_appdev/
  domain.py        Gate(IntEnum)/SubAgent/GateResult/ADR/BuildSpec — 가드레일 타입 강제
  static_checks.py 강제언래핑·디버그print·offmain UI·하드코딩시크릿 정적검출 (file:line)
  pipeline.py      GatePipeline — 순서 강제 + 증거 위임 + 코드게이트 정적검사 강등
  subagents.py     5 역할(프롬프트+체크리스트) + G3 ApiContract + 위반/호환성 검출
  ledger.py        build_ledger.sqlite (builds/gate_stats/adr_outcomes)
  bus.py           Task/Result v1 원자적 read/write + register + log append
  orchestrator.py  make_spec/architect/run_plan/run_build/render_plan + default executors(seam)
  cli.py           plan/build/run/register/stats
subagents/*.md     역할 프롬프트 deliverable (render_role_markdown 로 생성)
tests/             38 tests (prereq/evidence/gate_order/static_checks/contract/bus e2e)
```

### 가드레일을 타입으로 (BUILD_PROMPT §3)
- **G1 선행 의존**: `BuildSpec.__post_init__` 가 빈 intel_ref/narrative_ref 거부.
- **G2 게이트 순서**: `GatePipeline.run_gate` 가 predecessor.passed 아니면 `GateBlockedError`.
- **G3 증거**: `GateResult.__post_init__` 가 passed=True + 빈 evidence 거부.
- **G4 금지패턴**: `pipeline._apply_static_check` 가 코드게이트(BUILD/INTEGRATE) artifacts 스캔,
  위반 시 passed=True 를 강제로 False 강등 (executor 가 뭐라 주장하든).

### 결정·근거
- **의존성 0 (stdlib only)**: 결정론 핵심로직 원칙 + 재현성. sqlite3/argparse/re/dataclasses.
- **executor = seam**: 스켈레톤은 happy-path stub executor 로 end-to-end 동작, production 은
  각 게이트 executor 를 Agent 도구로 실제 서브에이전트 구동하도록 교체. 파이프라인 강제는 불변.
- **council/sage 미호출(빌드 시점)**: ADR.council_ref 는 seam. 빌드 자체는 결정론 유지 —
  MCP 호출은 런타임 G1 ARCHITECT 에서 주입(`--council-ref`). money 의 `--insight` 패턴 미러.
- **force_unwrap regex**: `!=`·선행 logical-not 제외. Swift 파일에만 적용(.swift). 보수적
  휴리스틱(과검출 선호 — ship 게이트에서 오탐은 한 번 보면 되지만 누락은 크래시).
- **버스 계약**: PROTOCOL.md v1 정확 준수. 원자적 write(tmp→os.replace), reply_to 기록,
  prior_findings_refs 에서 intel/narrative 흡수, 선행 누락 시 loud failure(status:failed).

### 함정 (다음 빌드 주의)
- `uv venv` 는 pip 미포함 → `uv pip install --python .venv/bin/python -e ".[dev]"` 사용.
- `BuildLedger` 기본 인자 default 는 def 시점 바인딩 → 테스트 격리는 `cli.BuildLedger`
  monkeypatch 로 tmp db 주입(config.LEDGER_DB monkeypatch 무효).
- argparse `required=True` 는 *플래그 존재* 만 강제 → `--intel ""` 은 통과하나 BuildSpec 가 거부
  (의도된 이중 방어).

### 2026-05-29 — 서브에이전트 구동 단일 계약 결정 (council 20260529-092007-ef49fb, standard)
- **질문**: 5 서브에이전트를 Agent 도구 vs headless `claude -p` 중 무엇으로 구동?
- **council 수렴(수치 환각 폐기 후)**: 런타임 컨텍스트 감지 하이브리드를 *기각*. 감지 분기
  자체가 비결정성 원천(Musk/Gates). "구동"이 대화형/배치형 두 언어게임을 한 이름으로 가리켜
  폴백 착각 유발(Wittgenstein). 폴백 자동 재귀 spawn = 프로세스 기하급수 증식 파국(Turing).
- **결정**: 단일 계약. (1) 대화형 구동 = Claude 세션, Agent 도구 전용. (2) 배치형 구동 =
  `agent-appdev run`, LLM 미구동·결정론 척추만, subagent용 `claude -p` spawn 금지, Agent 부재 시
  Loud Fail(조용한 폴백 금지). registry `headless_claude` = 허브→워커 spawn 방법(≠ 내부 구동).
- **약한 소스 정직 기록**: model_diversity=1(anthropic-haiku 단일), empty_consensus_warning=true,
  자동검증가능 0.17. 정량 주장(95%/25건/1% hash) 전부 cross-check unsupported → 폐기. 정성 각도만 흡수.
- report_outcome 보고 완료(impact 0.5, was_correct=true — 방향성 유효·수치 환각). 피드백 루프 닫음.
- 코드 영향: 취약한 감지 분기는 *애초에 미구현*(척추 순수 Python + run=stub). 본 결정은 계약 *명시*
  (orchestrator.py docstring + USAGE/README) 로 반영. 동작 변화 없음 → 38 tests 그대로 통과.

### 2026-05-29 — 신생 결함 발굴+수정 (council deep 20260529-113739-afb86f)
사용자 요청: 신생 에이전트 기능결함 + 연동조율 권한갭을 council 과 함께 발굴·수정.
RDU-041 이행: 자체분석(결함 6종) baseline 첨부 → residual_diversity_index 0.968 (8/8 unique_angle).

- **council #1 (8인 수렴)**: 가장 위험한 결함 = *역방향 요청 채널 부재*. 워커가 입력 없을 때
  허브에 요청할 '입'이 없어 실패만 가능. → 내 우선순위 #2(needs)를 #1로 승격.
- **Turing reframe (채택)**: 허브-only-tasks-write 비대칭은 *정상*(중앙조율 정의), 깨지 말 것.
  진짜 처방 = 별도 worker-writable `requests/` 채널 추가 (tasks/ 불변). Musk "워커에 tasks write
  부여"는 기각(비대칭 파괴). Laozi 미니멀리즘: 디렉토리 1 + 봉투 1종, 구독 머신 없음.
- **폐기 환각(cross-check)**: "PROTOCOL 에 request 채널 부재 근거 없음" — PROTOCOL.md v1 직접
  읽어 부재 확인했으므로 haiku critic 노이즈. 회피 페르소나(gates/witt/jobs, 입력 파편화 핑계)도 폐기.

**구현된 수정**:
1. [흡수 실체화] `bus.absorb_prior_findings` — 참조 Result JSON 의 summary/claims 를 실제로 읽어
   BuildSpec constraints 로 grounding. 참조 파일 부재 시 `AbsorbError` loud fail (anti-sandcastle).
2. [역방향 요청] `bus.request_inputs` → `requests/<task_id>.json` (Request/v1) + 실패 Result 의
   `needs[]`. tasks/ 불변. 허브 소비자 측은 `PROTOCOL_V2_PROPOSAL.md` 로 제안(허브가 소유).
3. [health/heartbeat] `bus.health_check`(imports/ledger/bus 자가점검) + `refresh_health`
   (registry health+heartbeat_at 갱신) + `agent-appdev health` 명령 + run 완료 시 heartbeat.
4. [멱등성] `bus.result_exists` — 동일 task_id 재처리 시 skip (ledger 중복 차단).
5. [대화형 구동 wiring] `driving.py` — `build_subagent_prompt`(Agent 도구용 프롬프트+체크리스트),
   `injected_executor`(실 GateResult 주입, 정적검사 유지), `require_agent_tool_executor`
   (배치모드 loud fail, claude -p 재귀 spawn 금지 — Turing 프로세스 증식 차단).
- 보류: max_parallel 파일락(#5), 실제 앱 artifact(#6) — Laozi 미니멀리즘 + 신생단계 우선순위 밖.
- report_outcome 완료(impact 0.6). 단일모델(haiku) 한계 정직 기록.

### 2026-05-29 — 라이브 대화형 구동 데모 + 단독 로드맵 전부 실행
사용자 요청: "할 수 없는 것 제외 나머지 모두 실행 + 할 수 없는 것은 상위 bot/ 과제md 저장."

- **라이브 5 서브에이전트 fan-out** (Agent 도구, sonnet): data/backend/frontend/test 가 정총무
  가계부 실제 Swift 산출 → `examples/jung_chongmu_demo/`(16 파일). server 는 온디바이스라 trivial.
- **데모가 진짜 결함 포착**: DATA 의 `SchemaTests` IUO(`ModelContainer!`)를 정적검사가 force_unwrap
  으로 잡아 게이트 강등 → 수정 → 0건 → 7게이트 통과. 탐지→수정→통과 완전 루프 실증. 서브에이전트
  자가보고("강제언래핑 0")를 *믿지 않고* 게이트가 실측 — anti-sandcastle 의 핵심 작동.
- **계약 드리프트 정직 노출**: TEST/FRONTEND 는 async LedgerService, BACKEND 는 sync — name-level
  계약 통과하나 시그니처 불일치. INTEGRATE 가 caveat 으로 보고(현 name-level 검사의 한계 명시).
- **단독 로드맵 전부 구현**: run_interactive_build(#1)·worker_lock(#4)·deadline_exceeded(#6)·
  ledger outcome 흡수 워커측(#5, builds.task_id/outcome_score + _migrate)·health/heartbeat.
  pipeline `_CODE_GATES` 에 DATA 추가(귀속 정확도).
- **할 수 없는 것 → `/Volumes/EXT_SSD/bot/HUB_TASKS_agent_appdev.md`**: PROTOCOL v2 requests/
  소비자, 효용 회신 송출, heartbeat 폴링 정책 — 모두 허브(agent_council) 권한.
- stats 가 BUILD pass_rate=0.75 표시 — 학습 ledger 가 실제 IUO 실패 포착 입증.

### 2026-05-29 — 적대적 자가 감사 (취약점·누수 점검)
- **[수정] 가용성 버그 — worker_lock stale 데드락**: crash 시 lockfile 잔존 → 영구 WorkerBusyError.
  PID 생존(`os.kill(pid,0)`) 기반 stale 복구 추가(`_lock_holder_alive`). 비어있/판독불가 = stale.
- **[수정] 보안 — resolve_ref 경로 traversal**: `../` 상대 ref·`/etc/passwd` 절대 ref 가 BUS_ROOT
  탈출 가능. ecosystem root(BUS_ROOT.parent=/Volumes/EXT_SSD/bot) 밖 ref 는 AbsorbError 거부.
  형제 에이전트 절대 output_ref(PROTOCOL §3) 는 root 아래라 허용. 신규 test_security.py 7개.
- **[정적검사 검증]** try!/as!/subscript-force 정탐, guard-let 오탐 없음 확인.
- **[수용 위험 — 단일머신 신생단계]**: ledger close() try/finally 미적용(CLI 단명 프로세스),
  append_log 동시 interleaving(line-append 저위험), idempotency TOCTOU(worker_lock 으로 직렬화됨),
  secret 스캐너 엔트로피/멀티라인 미탐(휴리스틱 한계, 문서화됨).
- **[미해결 future-work] 계약검사 name-level 한정**: 데모가 노출한 backend(sync)↔test/frontend(async)
  시그니처 드리프트는 name-level 검사 통과. 강화하려면 서브에이전트가 계약 사용을 *구조화 선언* →
  check_contract_compatibility 교차검증 필요(Swift 파싱 회피). HUB_TASKS 아님(워커측 가능). 로드맵 등재.

### 2026-05-29 — 계약 signature-level 검사 구현 (감사 future-work 해소)
- `ApiEndpoint.is_async` 차원 추가 + `signature()` 에 포함 → sync/async 드리프트 포착.
- `ContractDeclaration`(서브에이전트의 구조화 계약 선언) + `detect_signature_drift(canonical, decls)`
  → 이름 일치하나 시그니처(async·req·resp·errors) 드리프트하는 엔드포인트 itemized 검출.
- `_integrate_executor(..., declarations=)` 에 배선 → G5 가 name-level + signature-level 동시 검사.
- 데모: canonical 을 async+simple(frontend/test 합의)로 pin → backend sync+rich 3개 드리프트를
  **강제 차단**(이전 hand-written caveat → enforced block). 3 서브에이전트가 3 타입우주를 만든
  실제 통합 결함을 정직하게 노출. 일치 시 통과는 test_signature_drift_none... 로 증명(양방향).
- 정직성: 데모는 SHIP 미통과로 끝남(차단=정상). 가짜 green 위해 3 타입셋 재작성 안 함 —
  해소는 G3 단일 canonical pin + 서브에이전트 loop-back(실제 통합 작업).

### 2026-05-29 — 서브에이전트 로스터 검토 + security 신설 (5→6)
사용자 요청: "다른 에이전트들과 회의 후 추가 서브에이전트 필요성 검토."
- **wisdom-council MCP 장애**: 모든 ask_council 호출이 -32602(앞선 connection pool exhausted 이후
  degraded). 추정 회의 지어내지 않고(loud fail), **Agent 도구로 3인 회의 소집**(완결성/최소주의/보안운영).
- **회의 수렴/발산**: SHIP 무주 = 만장일치 갭. security = 1.5:1.5 분열(보안전문가 YES, 최소주의 NO).
  migration/telemetry/i18n/a11y/docs/reviewer = 신설 아닌 체크리스트 확장(완결성+최소주의 합의).
- **종합 결정(최소집합)**: ① `security` 1개 신설(횡단 audit, BUILD·SHIP, S-01~07 체크리스트 —
  ASC-reject/키-누수 실패모드 무주 + 횡단 + iOS 정책 전문). ② SHIP 무주 → frontend 귀속(+7품질바),
  `ship`/`release` 신설은 server·ios-ship 중복이라 기각. ③ BUILD AND-집계 규칙 명문화
  (backend·frontend·server·security 전원 passed 시만 통과 — 최소주의 BUILD 3-owner 경고 반영).
- domain.SubAgent += SECURITY, ROLES += security, frontend.owns_gates += SHIP, subagents/*.md 재생성.

### 검증
- `pytest -q` → 75 passed (73 + 2 신규: ship-owner/security 횡단). compile OK.
- `examples/run_jung_chongmu_demo.py` → 정적검사 0건, signature 검사가 backend 드리프트 차단(정상).
- `agent-appdev plan "가계부 앱"` 데모 1회 정상.
- `agent-appdev register` → registry/agent_appdev.json upsert 확인.
- `agent-appdev build` 전체 7 게이트 그린, 빈 intel 시 exit=1 거부, stats 정상.

### 2026-05-29 — security 로스터 결정 council 교차검증 (session 20260529-215220-7fb939, standard)
이전 security 신설(5→6) 결정은 council MCP -32602 장애로 Agent 도구 3인 임시회의(1.5:1.5 분열)로 내렸음.
MCP 복구 확인(`council_response_stats` success:true) 후 실제 council 채널로 사후 교차검증. 24h 재호출 아님
(prior 는 Agent 도구, council 채널 첫 송출 — `repeat_warning:null` 확인).

- **검증 브리지 적용**: `auto_verifiable_claim_ratio=0.0`(<0.20 empty_consensus 조건) + `model_diversity_real=1`
  (haiku 단일) + `reasoning_divergence=collapsed` → 자연어 합의 불신, 주장별 분리 채점.
- **판정: 결정 뒤집지 않음**. 누구도 security 제거 주장 안 함. 정성 수렴점만 흡수:
  - Turing(conf 0.97) **falsifier 제시** — backend 에 S-01~07 흡수한 변형 vs 전용 security 의
    false-negative 탐지율을 N건 실빌드에서 비교, 델타 < 임계면 backend 흡수로 충분. → 1.5:1.5 분열을
    *데이터 게이트 + 명시 falsifier* 로 전환(최소주의자 NO 가 기각 아니라 측정 가능 조건으로 파킹).
  - Gates 정성 — 보안실패 blast-radius 비선형(BUILD 보안실패→backend/frontend 재작업 파급) vs 조율비용
    선형, 별도 추상화 경계 방향성 논거.
- **폐기(hallucination/근거없음)**: Gates 의 "75 tests passed=옳다"(테스트통과≠배포보안성공, haiku critic
  모순지적 정확). 정량값 3배/20%/5%(임의 baseline, 검증할 닫힌명제 부재 → sympy/wolfram 적용=theater,
  미적용이 정직). 회피 없음.
- **deferred future-work (falsifier)**: security 전용 vs backend 흡수 탐지율 비교 측정엔진은 *선구현 보류* —
  신생단계 실빌드 표본 부족(outcome N≈0), 데이터 없는 측정엔진은 Laozi 미니멀리즘 위반. 실빌드 outcome 이
  쌓이면(허브 효용 회신 후) Turing 테스트 실행 → 델타 < 임계 시 security 를 backend 체크리스트로 흡수 검토.
  코드 영향 없음(결정 유지, 기준만 영속화).
- `report_outcome` 완료(impact 0.4, was_correct=true — 정성 방향성 유효, 정량 전부 미검증 폐기). 응답에
  `connection pool exhausted` 동반하나 track_record write 성공(379→383). **pool 고갈 재발 = -32602 근본원인,
  허브측 추적 필요**(워커 경계 밖, HUB_TASKS).

### 2026-05-29 — council 임계 breach 처방 협의 + DB 진단 (session 20260529-220506-9e8872, standard)
사용자: "권고방향을 council 과 협의해 설명 → 권고순서대로 진행." 자동회고가 threshold_breach 2건
(empty_consensus_rate=0.376>0.30, council_repeat_rate=0.414>0.10)으로 글로벌 CLAUDE.md 수정을 high-severity 제안.
- **협의 수렴**: Turing(0.94)·Gates(0.8) 모두 "임계 상향 보류" 지지 — 정성질문은 auto_verifiable=0 이 정당,
  게이트 조이면 0-1 함정. 자동추출 headline("§9.2 즉시 수정")은 페르소나 본문과 모순 → 검증브리지로 폐기.
  report_outcome 완료(impact 0.6). residual_diversity 0.986.
- **DB 실측 진단(read-only, wisdom_council Postgres)**: empty_consensus breach 는 **stale 데이터 아티팩트**.
  `is_empty_consensus` 의 NON_VERIFIABLE_PROBLEM_TYPES 제외로직이 *오늘* 추가됐는데 과거 행 boolean 미백필.
  `get_response_stats_summary` 가 stored 컬럼 SUM(read-time 재계산 안 함). 7d(n=151): stored 0.371 →
  재계산 0.126(<0.30, breach 없음). 남는 19행 중 진짜 검증회피 후보는 data_analysis(6) 정도.
- **권고순서 실행**: ① 두 회고초안 거절(REJECTED.md 작성, CLAUDE.md 무수정). ② 진단 완료. ③ (b) 비우세 →
  게이트 강화 아님; 실처방 = 데이터 백필(57행 True→False, 되돌림 덤프 `data/empty_consensus_backfill_20260529.jsonl`,
  0.371→0.126). ④ repeat_rate=0.414 는 stale/아티팩트 아님(전체질문 동일 60세션, left120 과대계상 0) =
  진짜 신호 → 레버는 caller §1.3(이미 존재), 서버 변경 불필요.
- **경계 준수**: DB 데이터 백필은 실행(사용자 자산+자체 정의+되돌림 덤프). 서버 *코드* hardening
  (recompute-on-read)은 직접 수정 안 하고 제안서로 산출: `wisdom_council/docs/PROPOSAL_empty_consensus_hardening_20260529.md`.
- **메타 결함 노출**: 자동회고가 'breach 처리 중 세션'을 신규 breach 로 또 카운트 → empty_consensus 가
  정성/정량 0 미구분하던 것과 동류. repeat_rate breach 는 룰부재 아니라 준수율 — 회고 처방 정정 제안에 포함.

### 2026-05-29 — 4주체 경쟁토론 + AcceptanceCriteriaGate 구현 (Tier0 #1)
사용자: "council 허브+Claude+intel+narrative+appdev 가 경쟁토론 → agent_appdev 3축(개발능력/요구구현/산출물극대화)
강화작업 목록화." reflex-gate 준수: ask_council MCP 반사호출 아닌 council 허브 front-door + 워커 분담.
- **Phase1 병렬**: agent-intel(외부 best-practice, 19도메인 수렴·전부 INFERENCE) · agent-narrative(ValueClaim+falsifier)
  · agent-appdev(자체 코드 갭분석, 실측). 셋 다 "evidence=문자열→실행"을 #1 수렴.
- **Phase2 council 허브 적대적 종합**: 검증브리지로 intel 수치 할인(DeepSWE 59%=16rollout+verifier 결합이지
  verifier 단독 아님, LDB "95%"=실측 +9%p cherry-pick). 중복 5개로 병합. Laozi 로 best-of-N/self-repair/formal/
  학습루프구현/동시성검사 보류(표본부족). Tier0(워커단독)/Tier1(허브협조)/Tier2(보류) 로드맵.
- **단일 ROI 최고 = AcceptanceCriteriaGate** (3워커 교집합, 결정론 폐색, 학습데이터·rollout·APFS 위험 0).
- **구현(Goal→Verify red→green, surgical)**:
  - `domain.AcceptanceCriterion`(id/statement/satisfied_by) 1급 객체 + `BuildSpec.acceptance`(기본 () 하위호환)
    + 순수 판정 `unsatisfied_acceptance(acceptance, passed_gates)`.
  - `pipeline._apply_acceptance_check` — SHIP 에서만, 미매핑/미통과 criterion 있으면 passed=True 강제 강등
    (`_apply_static_check` 와 동일 anti-sandcastle 패턴, executor 주장 불신).
  - `make_spec(acceptance=)` 파라미터.
  - **해소한 사문화**: `success_criteria` 는 자유텍스트로 어느 게이트도 미소비였음 → AcceptanceCriterion 이
    요구↔게이트 폐루프. success_criteria 는 제거 안 함(구조화 보완, 비대체 — surgical).
  - 검증: 신규 tests/test_acceptance.py 9개 + 전체 **84 passed**(이전 75, 회귀 0). 데모 동작 불변(SHIP 미통과는
    INTEGRATE drift 차단 — acceptance 없는 spec 이라 no-op).
- **인사이더 보정 2건(미구현, 로드맵)**: ① Tier0 #4 '학습루프 선언 삭제'는 silent-delete 대신 명시 TODO 강등 권고.
  ② Tier1 EvidenceReplay 를 5a TypecheckFloor(`swiftc -typecheck`, APFS 위험 없음 — 사고는 oMLX 메모리지 typecheck
  아님, 허브/appdev 가 과대평가)와 5b full-smoke 로 분리.

### 2026-05-30 — Tier 0 로드맵 #2·#3 구현 (#1 후속)
사용자: "남은 로드맵 순서대로 진행." Goal→Verify(red→green) + Surgical-Diff.
- **#2 SymbolResolutionCheck** (`static_checks.scan_symbols`, corpus-level): 줄 단위 검사가 못 잡는
  "선언 어디에도 없는 커스텀 타입 참조"(예 `LedgerStore.fetchPending()` 미정의) 차단. 선언 인덱스
  (class/struct/enum/protocol/actor/typealias + generic param) + iOS SDK allowlist(`_SWIFT_KNOWN_TYPES`).
  `scan_files` 가 합류시켜 pipeline `_apply_static_check` 가 code-gate 에서 자동 강등(pipeline.py 무변경).
  - **데모가 FP 가드 역할**: 초기 16 FP(SDK 타입 누락 + PascalCase *함수*/매크로/속성 과매칭) 노출 →
    **bare-init `Type(` 패턴 제거**(함수호출 conflate 원인) + `@`/`#` 제외 + allowlist 보강(Relationship/
    VersionedSchema/SchemaMigrationPlan/MigrationStage/XCTestCase/MainActor/NSDecimalNumber 등) → **FP 16→0**.
    blocking 유지(고정밀: static-access/annotation/return/generic 위치만). init-of-undefined 검출은 포기(정밀도>recall).
  - 7 tests + FP 가드(SDK 타입 0건 보장).
- **#3 ActionableFailureFormat** (`domain.ActionableFailure` + `diagnose_failure`): 실패 GateResult →
  {무엇이/왜/다음 입력}. 위반 시그니처별 next_input(undefined_symbol→타입 정의, drift→canonical pin+loop-back,
  acceptance→criterion 매핑, 금지패턴→라인 수정, 빈 evidence→증거 첨부). `render_plan` 에 "다음 입력" 노출.
  narrative 누수3(실패의 막다른 길) 차단. 7 tests.
- 검증: 전체 **99 passed**(75→+24), 데모 undefined_symbol FP 0, 데모 동작 불변.
- **#4 완료**: ledger.py docstring 의 "strengthens the next build's checklist" 과대선언을 명시 TODO 로
  강등(silent-delete 아님 — Loud Failure/정직상태). 코드 없는 학습루프는 Tier2 deferred 로 명시.

### 2026-05-30 — Tier 1 #5a EvidenceReplayGate (seam + advisory) 구현
사용자 선택지 1: seam + advisory. 신규 `replay.py`(subprocess 관심사 분리).
- **`ReplayConfig`(seam) 기본 `toolchain=None` = advisory**: typecheck 미실행, `replay unverified — no
  build env` 노트만, **green 절대 안 막음**(미비 환경의 거짓실패 방지 — #2 교훈 일관). 허브가
  toolchain+sdk+target 배선 시에만 enforcing(`swiftc -typecheck`); 허브가 환경 보증 → 진짜 실패는 차단.
- `replay_typecheck(artifacts, config)` → skipped|ok|failed. APFS-safe: temp 는 EXT_SSD(`.replay_tmp`),
  /tmp(내장) 금지. finally 정리.
- `pipeline._apply_evidence_replay`(code-gate, passed 결과에만) + `GatePipeline(replay_config=)` 파라미터.
  evidence 문자열 → 통과 시 "typecheck replay: OK" 로 격상.
- 검증: 7 tests(실제 swiftc 6.2 enforcing 경로 포함 — valid→OK, 타입에러→차단; advisory→green 유지).
  전체 **105 passed**. 데모 동작 불변(기본 advisory), `.replay_tmp` 잔류 0.
- **남음(허브 의존)**: #5b EvidenceReplay full-smoke/run(빌드리소스+APFS 프리플라이트 정책=허브),
  #6 IntentDiffEvidence(#5 의존). Tier2(best-of-N/self-repair/formal/학습루프 구현/동시성)=보류(표본 30+).

### 2026-05-30 — Tier 1 #6 RequirementTrace (워커-단독 코어) + replay orphan 정리
- **#6 재스코핑**: council 이 #6 를 Tier1(허브·#5 의존)으로 묶었으나, 요구↔산출 *대조* 코어는
  spec.acceptance + results 만으로 산출 가능(빌드환경 무관) → 워커 단독 실행. (#5 의존은 *replay 증거*
  까지 볼 때만; 전달 여부 추적은 #1 위에서 충분.)
- `domain.RequirementTrace` + `trace_requirements(acceptance, results)` + `requirement_coverage` —
  각 criterion 이 어느 통과 게이트로 전달됐나(또는 미전달). `render_plan` 에 "## 요구 추적 (의도↔산출)
  — coverage N%" 섹션(acceptance 있을 때만). narrative 누수1(의도 변형 침묵) 차단. 7 tests.
- **replay orphan 수정**: `.replay_tmp` 빈 부모 dir 잔류 → finally 에서 `_TMP_ROOT.rmdir()`(race-safe,
  non-empty 면 무해 실패) 추가. Orphan-Only-Cleanup(내가 만든 것만).
- 검증: 전체 **112 passed**, 데모 동작 불변(acceptance 없어 추적 섹션 omit).

### 2026-06-01 — Tier 2 재평가 + ConcurrencyContractCheck 구현
사용자: "Tier 2 재평가." 재토론 아닌 *falsifier 트리거 확인 + 항목별 보류근거 재검*.
- **falsifier 미트리거 확정**: ledger 실측 `hub outcomes reported=0`, `adr_outcomes resolved=0` →
  "outcome 표본 30+ 전 착수금지" 조건 그대로. builds=15 이나 demo 반복·outcome 없음.
- **항목 등급화**: 학습루프구현/best-of-N/LDB-self-repair/formal = **보류 유지**(증거 없음/인프라 의존).
  LDB 는 #5b full-run(허브 미배선) 의존이라 표본 아닌 인프라 차단.
- **1건 재분류**: ConcurrencyContractCheck 는 Tier2 오분류 — council 보류근거("위험 표본 0")가
  *관찰 실패수*와 *검사 구축가능성*을 혼동. #2 와 같은 **예방적 정적검사**라 outcome 표본 불필요.
- **구현** (`static_checks.scan_concurrency`, corpus-level, #2 FP-정밀도 규율):
  - offmain_actor: @MainActor-격리 호출을 background-dispatch 줄에서 (MainActorCallback 위반).
  - missing_await: corpus 가 `func NAME(...) async` 선언한 함수 호출에 await 누락. 고정밀 — 선언 존재 필수.
  - **의도적 제외**: Sendable 캡처 위반(텍스트로 value/ref 캡처 구분 불가 → FP 위험, #5a replay 영역).
  - 함정 수정: `func run() async { fetchLedger() }` 한 줄에 선언+호출 공존 → name-특정 선언가드로 정밀화
    (`func NAME(` 일치 시만 skip, 다른 func 선언 줄의 호출은 검출).
  - `scan_files` 합류 → pipeline 자동 강등. 9 tests + 데모 concurrency FP **0**.
- 검증: 전체 **121 passed**(112→+9), 데모 FP 0, glossary-ios Swift6 도메인을 게이트가 실검사.
- **남은 Tier2(보류 유지)**: 학습루프구현·best-of-N·LDB·formal — 재평가 트리거: hub outcome ≥20~30건
  또는 #5b 배선(LDB 한정). attention-scan 으로 표면화 가능.

### 워커-단독 로드맵 소진 (2026-05-30)
Tier0 #1~#4 + Tier1 #5a(seam+advisory)·#6(코어) 전부 완료. **남은 것은 모두 허브/표본 의존**:
- **#5b EvidenceReplay full-smoke/run** — 실 시뮬레이터/런타임 기동 = 빌드리소스+APFS 프리플라이트+
  iOS SDK/target 정책(허브 권한). **seam 은 이미 깔림**(`ReplayConfig` — 허브가 toolchain/sdk/target
  배선만 하면 #5a 가 enforcing 전환, full-run 은 그 위 확장).
- **Tier2**(best-of-N·self-repair·formal·학습루프 구현·동시성) — 4주체 토론이 outcome 30건+ 전 착수금지로
  보류(데이터 없는 학습루프=빈 그릇). 신생단계 over-engineering.
시작점 75 tests → **112 tests**(+37), 데모 FP 0, 회귀 0.

### 2026-06-02 — evidence-substantiation 누수 3종 수정 (council A→세션 B 체이닝)
사용자 요청: sk_council/sage/sage-ollama 다관점 + 수학·논리·물리 검증엔진 결합으로 논리결함 발굴·수정 +
정체성 강화·직교 확장. **Phase A**: `agent-council dispatch`(front-door) → ask_council deep
`20260602-085800-14cc55`(8 persona) + **sage gemini-2.5-pro**(cross-family, Anthropic 밖)로 5+1 결함
교차검증, report_outcome+hub outcome 77 로 루프 닫음. **Phase B**(본 세션): Red→Green 으로 코드 마감.
- **핵심 통찰(council)**: 게이트 *순서* soundness(SHIP passed ⇒ 0..5 passed)는 참이지만 evidence/
  grounding *품질*과 **직교**한다. 6개 결함이 전부 이 직교 평면에 산다. lean unavailable(이 런타임 Lean
  미구성) → 유한체인 수동증명 대체(이 명제는 비논쟁). council 정량주장(model_diversity=1 haiku)은
  검증브리지대로 전량 INFERENCE 강등, 각도만 흡수(residual_diversity 0.986).
- **수정 3종 (각 falsifier + 재현테스트, `tests/test_substantiation.py` 8 tests)**:
  - **L6 거짓통과 본진** (sage 발견): `unsatisfied_acceptance`/`trace_requirements` 가 게이트 *통과*만
    검사, statement↔evidence 입증 무검사 → `AcceptanceCriterion("생체인증", satisfied_by=(SHIP,))` 이
    SHIP 통과 순간 충족(생체인증 코드 부재여도). 수정: `evidence_keywords` 슬롯 — 충족 게이트 evidence 에
    선언 토큰 전부 포함 시만 satisfied. *틀강제자 보존*: 입증토큰은 caller 선언, appdev 는 link 강제만.
    pipeline `_apply_acceptance_check` 에 evidence_by_gate 배선. backward-compat(키워드 없으면 종전).
  - **L5 claimed≠observed**: `_ship_executor` 가 정적 `SHIP_QUALITY_BARS` 문자열을 evidence 로 위장.
    수정: `observations` 주입 시 관찰 없는 바는 게이트 실패; stub(None)은 `"(claimed, stub)"` 로
    정직 라벨(observed 위장 금지). 대화형 구동이 FRONTEND/SECURITY 관찰 주입.
  - **L4 의미 드리프트**: `detect_signature_drift` 가 타입튜플만 비교 → cents↔dollars·enum rename(동일
    arity) 사각. 수정: `ApiEndpoint.semantics` 토큰을 `signature()` fingerprint 에 포함. default ()
    = 무변경.
- **남은 결함 정직 disposition** (HUB_TASKS 발행):
  - **L1 constraints 장식적**: 재진단 결과 constraints 는 *grounding-by-design*(absorb→architect/
    subagent 프롬프트 컨텍스트)이지 가드레일 주장 아님 — 코드/docstring 어디도 enforce 주장 안 함.
    council 의 "enforce 주장하나 장식" 프레이밍은 snapshot 오독. 강제경로는 `acceptance`(L6 로 입증강화).
    enforce 날조 안 함(over-engineering). → 설계의도 명문화 + acceptance 로 유도.
  - **L2 역방향채널 no-op**: 워커측 `request_inputs` 완비, 소비자=허브. 워커단독분(타임아웃 loud-fail +
    cascade guard)도 허브 폴링정책과 짝이라야 의미 → HUB_TASKS. L3 evidence 구조화(EvidenceItem)는
    #5b replay enforcing 과 결합되는 follow-on(허브 toolchain 배선 의존).
- **직교 확장(C 트랙) 설계만, 미구현**(근거 1줄씩, 신생단계 over-eng 회피): appdev×intel(G0 자동
  grounding)·×newtech(G1 성숙도 결선)·×narrative(SHIP 바 coherence)·×causal-grader(빌드실패 인과등급).
  착수 트리거: hub outcome 누적 또는 사용자 지시.
- 검증: 신규 8 + 전체 **129 passed**(121→+8), 회귀 0. anti-sandcastle 를 본인에 dogfood(Red 먼저).

#### 이어서 — C1 직교 확장 구현 (appdev × intel G0 grounding)
사용자 "이어서 진행" → C 트랙 헤드라인(정보수집 에이전트 활용 신기능) 구현. 기존 흡수 seam 위에 build
(병렬 신설 금지). **닫힌 루프**: intel 수집(provenance) × appdev 게이트가 L6 를 경유해 하나로.
- **`bus.grade_claims`**: intel claim 의 FACT/INFERENCE 라벨 보존(종전 absorb 는 text 로 flatten →
  FACT/INFERENCE 구분 소실). `absorb_prior_findings` 가 `graded_claims` 키 추가(하위호환).
- **`orchestrator.ground_acceptance_from_intel`**: FACT claim → *unmapped* AcceptanceCriterion
  (`satisfied_by=()`). L6 의 "unmapped ⇒ unsatisfied" 기계가 SHIP 전에 의식적 매핑/waive 강제.
  INFERENCE 는 게이트 안 함(provenance discipline — intel 이 *확립 안 한* 것에 gate 금지, RDU-021/023).
  결정론(FACT 당 1 criterion, NLP 추측 없음). 틀강제자 보존: 요구를 *발명* 안 하고 *미충족 표면화*만.
- **`make_spec(intel_grounding=...)`** opt-in(default None=무변경) — 대화형 구동이 흡수 intel 주입 시
  FACT 가 acceptance 로 자동 seed.
- **배치 cmd_run 비배선 (의도적, 자가교정)**: 처음엔 cmd_run 에 자동 배선했으나 `test_cmd_run_full_
  absorb_and_done` 가 done→partial 로 깨짐 → *재판단*: 배치 stub 은 실코드 부재라 어떤 intel FACT 도
  충족 불가 → 자동 gate 는 항상 false-fail(노이즈). 되돌리고 대화형 opt-in 으로 한정(올바른 배치).
  배치에선 intel 이 grounding-constraint 로만(종전대로). cli.py 에 사유 주석.
- **검증**: `tests/test_intel_grounding.py` 8 tests(grade_claims·FACT-only·unmapped·make_spec 배선·
  e2e SHIP 차단↔매핑 통과) + 전체 **137 passed**(129→+8), 회귀 0.
- **남은 C2~C4**(×newtech 성숙도·×narrative coherence·×causal-grader 인과등급) 설계만 — 트리거 대기.

#### 이어서 — C2 + B2 (상호간섭 없는 직교 구현)
사용자 "두 후보 모두 상호간섭없는 방법으로 진행". 두 기능의 유일 간섭점 = ADR 타입. → ADR 에 *직교 슬롯*
으로 분리 + 독립 함수/독립 테스트파일 + 사이에 풀스위트 green(순차 additive — 같은 파일 병렬편집은 충돌=간섭).
- **C2 (appdev × newtech, G1 성숙도)**: `domain.MaturityVerdict`(verdict ADOPT|TRIAL|HOLD|AVOID +
  gate_scores + source_ref) + `ADR.maturity_verdict` + `architect(maturity_verdict=)` 가 rationale 에
  verdict 인용(정적텍스트 탈피) + `_architect_executor` 가 verdict=AVOID 시 G1 demote
  (`architect_maturity_violations`, 하이프 위 모래성 방지). 없으면 no-op seam(council_ref 미러). 8 tests.
- **B2 (ADR 반증 × 후회, RDU-034 일반화)**: `ADR.falsifier/review_date/trigger` 슬롯 +
  `adr_missing_falsifier`/`adr_due_for_review(today)` + ledger `adr_outcomes` 에 falsifier/review_date
  컬럼(_migrate idempotent) + `adrs_due_for_review(today)`(review 도래 ∧ regret 미해결 표면화 →
  attention-scan 입력). today 는 주입(ledger 가 시계 안 읽음 → 결정론). 8 tests.
- **직교 검증**: 한 ADR 이 maturity_verdict(ADOPT) + falsifier + review_date 동시 보유, 두 함수 독립
  동작, render_plan 동시 표출 확인. C2=architect gate / B2=ledger — 서로 다른 경로라 불간섭.
- **검증**: C2 8 + B2 8 + 전체 **153 passed**(137→+16), 회귀 0. render_plan 에 두 슬롯 표출 추가.
- 세션 누계(A→B→C1→C2+B2): **121 → 153 tests(+32)**, 회귀 0, 모든 변경 surgical·backward-compatible.

#### 이어서 — C4 + C3 (남은 직교 확장, 상호 무간섭)
사용자 "남은 작업 진행". C-track 마저 완성. 둘 다 worker-solo·결정론·독립 테스트파일·additive.
- **C4 (appdev × causal-grader, 빌드실패 인과등급)**: `domain.grade_failure_cause` — 실패 원인을
  FACT(정적패턴/undefined = 위치 직접관측)|INFERENCE(drift/contract/unmapped/maturity = 구조조건,
  인과역할 추론)|UNIDENTIFIED(violation 0)|SPURIOUS(violation 이 process 마커 'check ran'/'replay
  unverified' 뿐, 실결함 없음) 로 등급화. `ActionableFailure.cause_grade` 필드 + `__str__` 표기.
  diagnose_failure 가 next_input 을 *원인 단정* 으로 오인 못 하게(RDU-023 동시발생≠인과). 9 tests.
- **C3 (appdev × narrative, SHIP coherence)**: L6(positive 입증)의 직교 짝 = *negative* 게이트.
  `BuildSpec.coherence_forbidden`(모토 anti-value) 토큰이 빌드 evidence 에 나타나면 SHIP demote
  (`narrative_coherence_violations` + pipeline `_apply_coherence_check`, run_gate 체인에 합류).
  `make_spec(coherence_forbidden=)` + `coherence_forbidden_from_narrative` opt-in. default ()=무변경. 8 tests.
- **무간섭**: C4=diagnose_failure 주석레이어 / C3=pipeline SHIP 체크(L5/L6/static 과 별 `_apply_*` 링크).
  서로 다른 함수·경로. 한 빌드가 acceptance(L6)+coherence(C3)+causal-grade(C4) 동시 적용 가능.
- **검증**: C4 9 + C3 8 + 전체 **170 passed**(153→+17), 회귀 0, stray print 0.
- **세션 총계(A→B→C1→C2+B2→C4+C3)**: **121 → 170 tests(+49)**, 회귀 0, 전 변경 surgical·backward-compatible,
  anti-sandcastle 본인 dogfood(전부 Red→Green). 결함수정 3(L4/L5/L6) + 직교확장 5(C1~C4,B2).
- **남은 것 = seam 실배선만**(허브/대화형/skill 영역): newtech verdict→C2, falsifier-protocol→B2 3슬롯,
  attention-scan→`adrs_due_for_review` 폴링, intel/narrative 흡수→C1/C3 주입. 워커 타입은 전부 준비됨.

#### 이어서 — C1/C3 auto-grounding 배선 (대화형 구동 closed loop)
사용자 "자동주입 배선 이어서 진행". intel/narrative 흡수→C1/C3 주입을 *워커가 미리 깔아두는* 부분(=
worker-solo 가능분)을 배선. 허브/skill 영역(newtech·falsifier·attention-scan)은 여전히 외부.
- **`orchestrator.make_grounded_spec(product, intel_ref, narrative_ref, absorbed)`**: 흡수 findings
  (`bus.absorb_prior_findings` 출력)에서 C1(intel graded_claims 의 FACT→unmapped acceptance) +
  C3(narrative 의 FORBIDDEN/ANTI→coherence_forbidden) 자동 주입. 대화형 caller 는 absorbed dict 만 전달
  (intel_grounding/coherence_forbidden kwargs 기억 불요). 없으면 no-op.
- **`coherence_forbidden_from_narrative` 확장**: 기존 `{forbidden:[...]}` 직접 shape + 흡수 narrative 의
  `graded_claims`(provenance FORBIDDEN/ANTI/ANTIVALUE) 둘 다 수용 → 흡수 결과 그대로 통과.
- **`driving.build_subagent_prompt` 표면화**: 선행연구 FACT(intel-fact-* acceptance) + 모토 anti-value
  (coherence_forbidden)를 프롬프트 블록으로 노출 → 구동 subagent 가 *반영(prior-art)·회피(anti-value)*.
  주입(spec 강제)만이 아니라 행동(subagent)까지 닫음. 없으면 블록 생략(무변경).
- **검증**: `tests/test_auto_grounding.py` 7 tests(graded_claims 추출·두 shape 병합·C1+C3 주입·no-op·
  e2e SHIP 차단·프롬프트 표면화·부재시 생략) + 전체 **177 passed**(170→+7), 회귀 0.
- **세션 총계(A→B→C1→C2+B2→C4+C3→auto-grounding)**: **121 → 177 tests(+56)**, 회귀 0, 전 변경
  surgical·backward-compatible. 닫힌 루프: 수집(intel/narrative)→주입(make_grounded_spec)→강제(L6/C3)→
  행동(prompt). 남은 외부 seam: newtech·falsifier-protocol·attention-scan(허브/skill, 워커 밖).

#### 이어서 — B2 외부 seam 실배선 (attention-scan consumer)
사용자 "어느쪽이 더 효과적? 이어서". 판단: **HUB_TASKS 발행(a) = 방금 죽인 open-loop 패턴 재생산**(외부가
행동할 때까지 no-op) → 사용자 의도("헛돌지 않는 완성도")와 정반대. **직접 배선(b) = 루프 즉시 닫힘.**
단 "남의 코드 침범"이 아니라 *consumer 가 워커 ledger 를 read*(attention-scan charter 그대로)하는 형태.
- **배선 대상 선별**: 3 외부 seam 중 attention-scan 만 코드배선 적합 — *읽기전용 집계*가 그 스킬의 charter,
  이미 agent_newtech/realestate ledger 를 동일 방식(RO sqlite)으로 읽음. newtech verdict / falsifier-
  protocol 는 *런타임 입력*(architect 시점 대화형 세션이 호출) → 코드결합으로 박으면 cross-agent 누수.
  seam(`architect(maturity_verdict=)`/ADR falsifier 필드)은 준비됨, 호출은 세션 몫(미배선 정당).
- **구현** (`~/.claude/skills/attention-scan/scan.py`): `scan_appdev(as_of, imminent_days)` 어댑터 —
  `build_ledger.sqlite` adr_outcomes 를 RO 로 읽어 review_date 도래(FIRED)/임박(IMMINENT) ∧ regret 미해결
  ADR 표면화. scan_newtech(TIME falsifier) 패턴 그대로. N-DET(결정론)·N-LOUD(미마운트 absent)·읽기전용 준수.
  `APPDEV_DB` 상수 + SCANNERS 등록 + 소스 docstring. 스킬 test_scan.py +3 checks(FIRED/IMMINENT/제외).
- **검증**: 스킬 test 12 ok PASS. 실 ledger live read OK(reason=None, B2 컬럼 존재 확인, 0 items=아직
  review_date 설정된 ADR 없음). **B2 루프 end-to-end 닫힘**: ADR review_date 기록 → attention-scan cron 표면화.
- agent_appdev 코드 무변경(이번 라운드는 consumer 측만) → 워커 suite 177 그대로.
