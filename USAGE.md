# agent_appdev USAGE

## 일상 사용

```
goal: <만들 앱/기능>
```

내부적으로 G0~G1(plan) 또는 전체 게이트(build)로 라우팅된다.

## CLI

### plan — G0 BRIEF + G1 ARCHITECT (spec + ADR)
```bash
agent-appdev plan "가계부 앱" \
  --intel results/council-intel-9.json \
  --narrative results/council-narrative-9.json \
  --constraint BYOK --constraint 온디바이스 \
  --council-ref 20260529-xxxx     # (선택) wisdom-council session id를 ADR에 영속
  --falsifier "DAU<10 30일 지속" --review-date 2026-09-01 --trigger "SwiftData 마이그레이션 실패"
```
`--intel` 또는 `--narrative` 가 비면 **G0 진입 거부** (모래성 방지의 핵심).
`--falsifier`/`--review-date`(ISO YYYY-MM-DD)/`--trigger` (RDU-034, plan·build·contract-lock 공통):
ADR 가 생성 시점에 *반증조건*을 담아 `agent-appdev outcome` 프롬프트가 review_date 도래 시 ⏰ 표면화.

### build — 게이트 파이프라인
```bash
agent-appdev build "가계부 앱" --intel results/i.json --narrative results/n.json
agent-appdev build "가계부 앱" --intel i --narrative n --gates data,build   # 부분 게이트
```
`--gates` 는 csv subset. BRIEF/ARCHITECT 는 항상 포함(선행조건). 게이트 실패 시 다음 게이트 잠금.

### contract-lock — 2단계 빌드 phase 1 (G3 계약 잠금)
```bash
agent-appdev contract-lock "가계부 앱" --intel i.json --narrative n.json
# CONTRACT 통과 → exit 0 + phase 2 명령 출력. 미통과 → 진단 출력 후 exit 1.
agent-appdev contract-lock "가계부 앱" --intel i --narrative n \
  && agent-appdev build "가계부 앱" --intel i --narrative n --gates build,integrate,ship
```
INTEGRATE(실측 pass 0.58)의 주원인 = 뒤늦은 계약 드리프트. BUILD 를 펼치기 *전* 계약을
사람이 검토하는 체크포인트를 강제 — 4 서브에이전트가 드리프트 위에 빌드하는 낭비를 차단.

### outcome — ledger 루프 닫기 (write-only 탈출, #5)
```bash
agent-appdev outcome                                  # 보고 프롬프트: 미보고 빌드 + 미해결 ADR
agent-appdev outcome --build 15 --score 0.8           # 빌드 사후 효용 기록 (0..1)
agent-appdev outcome --adr 16 --regretted --note "스택 후회"   # ADR 사후 판정
agent-appdev outcome --adr 16 --no-regretted          # ADR 유효 판정
```
허브 없는 솔로 빌더가 *자기 자신을 허브로* — `stats` 가 빈 학습기에서 실제 신호로 채워짐.

### run — 버스 워커 모드 (허브가 호출)
```bash
agent-appdev run --task-file /Volumes/EXT_SSD/bot/.orchestra/tasks/<task_id>.json
```
Task v1 을 읽어 `context.prior_findings_refs` 에서 intel·narrative ref 를 흡수 → 빌드 →
`reply_to` 에 Result v1 을 **원자적**으로 기록. 선행 ref 누락 시 `status:failed` 로 정직 보고.

### register — 버스 등록
```bash
agent-appdev register     # registry/agent_appdev.json upsert
```

### stats — 학습DB 조회
```bash
agent-appdev stats            # builds + gate_stats + adr_regret
agent-appdev stats --gates    # 어느 게이트가 자주 막히나
agent-appdev stats --adr      # 아키텍처 결정 사후 후회율
```

## 서브에이전트 연결 — 단일 계약 (council 20260529-092007-ef49fb)

런타임 감지 하이브리드가 아니라 **이름이 다른 두 모드**다 (감지 분기 = 비결정성 원천이므로 제거):

- **대화형 구동**: agent_appdev 가 *Claude 세션으로* 돈다 (사용자 세션, 또는 허브가
  `claude -p` 로 띄움). 각 게이트 executor 는 그 Claude 세션이 주입하며 매칭 서브에이전트
  (`subagents/<name>.md`) 를 **Agent 도구로만** 구동하고, 서브에이전트의 **실제 테스트 출력을
  evidence 로** 담은 `GateResult` 를 반환한다.
- **배치형 구동**: `agent-appdev run --task-file` 순수 Python subprocess. LLM 서브에이전트를
  구동하지 **않고** 결정론 게이트 척추(stub executor)만 돌린다. 서브에이전트용 `claude -p` 를
  **절대 spawn 하지 않는다** (중첩 Agent 실패 시 프로세스 기하급수 증식 차단). 실제 서브에이전트
  출력이 필요한데 Agent 도구가 없으면 조용히 폴백하지 말고 **Loud Fail**.

registry 의 `headless_claude` 는 *허브가 워커를 띄우는* 방법이지, *워커가 내부 서브에이전트를
구동하는* 방법이 아니다. 파이프라인의 순서·증거·금지패턴 강제는 두 모드에서 동일하게 작동한다.

## 데이터

- `data/build_ledger.sqlite` — builds / gate_stats / adr_outcomes (gitignore).
- 버스: `/Volumes/EXT_SSD/bot/.orchestra/{registry,tasks,results,log}` (PROTOCOL.md v1).
