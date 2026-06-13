# agent_appdev 빌드 커미션 프롬프트 (앱개발 전문, 5 서브에이전트)

> 사용법: 아래 블록을 Claude Code 세션(작업 디렉토리 `/Volumes/EXT_SSD/bot/agent_appdev`)에
> 붙여넣으세요. 일상 사용은 `goal: <만들 앱/기능>`.
> 근거: app-spine + vibe-to-ship(품질바·5게이트) + ios-dev/godot-game-dev 패턴 + backtest-first 정신.
> 허브의 워커. 버스 계약 `/Volumes/EXT_SSD/bot/.orchestra/PROTOCOL.md` 준수.

---

─── 여기부터 복사 ───

# 작업: 앱개발 전문 에이전트 `agent_appdev` 빌드

앱개발을 **무작정 모래성 쌓기**가 아니라, 다른 에이전트의 도움과 함께 *구조적·체계적·틀이
잡힌* 개발이 되게 하는 오케스트레이터를 만든다. 내부에 **백엔드/프론트엔드/서버/데이터/테스트
5개 서브에이전트**를 둔다. `agent_money` 와 동일 철학. 작업 디렉토리: `/Volumes/EXT_SSD/bot/agent_appdev`.

## 0. 시작 전 의무
1. `agent_money`/`agent_realestate` 패턴 미러링 + `/Volumes/EXT_SSD/bot/APP_SPINE.md` 정독.
2. 재사용 자산: `~/.claude/skills/app-spine/`, `~/.claude/skills/vibe-to-ship/`(품질바 7영역 +
   curated modernity 5게이트), `~/.claude/skills/ios-dev/`(Swift6·강제언래핑 금지),
   `~/.claude/rules/` 의 도메인 glossary + naming-convention + workflow.md(파이프라인·금지사항).
3. 버스 계약 정독 → Task/Result v1 출력 타입화.
4. **입력 의존**: intel(선행연구·기존 유사물) + narrative(모토·가치·유니버스)를 받아 *그 틀
   위에서* 설계한다. 둘이 없으면 허브에 요청(모래성 방지의 핵심 — 근거 없이 코딩 시작 금지).

## 1. 모래성 방지 = 단계 게이트 (각 단계 verify 통과해야 다음)
"틀이 잡힌 개발" 의 실체는 **앞 단계 검증 없이 다음 단계 진입 금지**. backtest-first 정신을 코드로:

```
G0 BRIEF     : intel(기존물)+narrative(가치·유니버스) 흡수 → 1페이지 spec (없으면 진입 거부)
G1 ARCHITECT : council 다관점으로 아키텍처 결정(스택·경계·데이터흐름) → ADR 기록
G2 DATA      : 데이터 모델·스키마·마이그레이션 (data 서브에이전트) → 스키마 테스트 통과
G3 CONTRACT  : API 계약(타입·에러)·인터페이스 먼저 (backend↔frontend 합의) → 계약 테스트
G4 BUILD     : backend / frontend / server 병렬 구현 (계약 준수) → 단위테스트 그린
G5 INTEGRATE : 통합 + e2e (test 서브에이전트) → 통합테스트 그린
G6 SHIP-GATE : vibe-to-ship 품질바 7영역(첫진입·에러·빈상태·로딩·접근성·폴리시·reference)
```
각 게이트는 *관찰 가능한 통과 조건*(테스트·체크리스트)을 가지며, 실패 시 다음 게이트 잠금.

## 2. 5 서브에이전트 (내부 역할 + 품질 게이트)
각 서브에이전트는 *역할 프롬프트 + 전용 체크리스트*. 허브의 버스를 미러링한 **내부 버스**
(`.subbus/`) 또는 Claude Code 서브에이전트(Agent 도구)로 구동. 책임 경계:

| 서브에이전트 | 책임 | 게이트 체크리스트 핵심 |
|---|---|---|
| **data** | 모델·스키마·마이그레이션·정합성 | 관계 누락 0, 마이그레이션 가역, 트랜잭션 손실 0 (ios-swiftdata-integrity 정신) |
| **backend** | 도메인 로직·API 구현·검증 | 모든 외부호출 try/except, 입력검증, 결정론 핵심로직, 강제언래핑 0 |
| **frontend** | UI·상태·인터랙션 | 첫진입/에러/빈상태/로딩 4상태 완비, 접근성 baseline, 메인스레드 UI |
| **server** | 인프라·배포·환경·시크릿 | 시크릿 env만(하드코딩 0), 헬스체크, 롤백 경로, .env gitignore+chmod600 |
| **test** | 단위·통합·e2e·재현성 | 게이트별 그린 강제, 회귀 fixture, "구현 전 실패 테스트 먼저"(TDD) |

서브에이전트 간 계약은 G3 의 API/인터페이스 타입 — 한 쪽 변경이 계약 위반이면 통합 차단.

## 3. 가드레일을 타입으로 강제 (`domain.py`)
```python
Gate = Enum(BRIEF, ARCHITECT, DATA, CONTRACT, BUILD, INTEGRATE, SHIP)
SubAgent = Enum(DATA, BACKEND, FRONTEND, SERVER, TEST)
@dataclass(frozen=True)
class GateResult:
    gate: Gate; passed: bool; evidence: list[str]   # 통과 근거(테스트 출력·체크) — 비면 passed 불가
@dataclass(frozen=True)
class ADR:                                # Architecture Decision Record
    decision: str; rationale: str; alternatives: list[str]; council_ref: str|None
@dataclass(frozen=True)
class BuildSpec:
    intel_ref: str; narrative_ref: str    # 둘 다 필수 — 비면 G0 진입 거부 (모래성 차단)
    success_criteria: str; constraints: list[str]
```
- G1 — **선행 의존 강제**: `intel_ref`·`narrative_ref` 없으면 BRIEF 진입 거부.
- G2 — **게이트 순서 강제**: 앞 GateResult.passed 가 아니면 다음 게이트 실행 차단.
- G3 — **증거 강제**: GateResult.passed 는 evidence(테스트 출력 등) 없으면 True 불가.
- G4 — **금지 패턴 검사**(workflow.md): 강제언래핑 `!`, 메인스레드 외 UI, `print()` 디버그
  잔존, 시크릿 하드코딩 → 정적 검사로 차단.

## 4. 다관점 결합
- G1 ARCHITECT: 스택·경계 결정은 council(신규면 deep, 통상 standard) + vibe-to-ship 5게이트
  (성숙도/의견/플랫폼/폴리시/궤적)으로 *curated modernity* 필터. 결정은 ADR 로 영속.
- 기술 후보 선정은 sage + pick-tech 게이트. 자연어 합의가 아니라 게이트 통과로 판정.

## 5. 학습DB — 개발 효용 추적
`data/build_ledger.sqlite`:
```
table builds(id, ts, product, stack[json], gates_passed[json], ship_passed bool, output_ref)
table gate_stats(gate, n, pass_rate, mean_retries)        -- 어느 게이트가 자주 막히나
table adr_outcomes(adr_id, decision, regretted bool, note) -- 아키텍처 결정 사후 후회율
```
허브가 사후 효용 회신 → 자주 막히는 게이트·후회한 결정을 학습 → 다음 빌드 체크리스트 강화.

## 6. 버스 워커 계약
- `registry/agent_appdev.json` upsert (capabilities: architect, data_model, backend, frontend,
  server_infra, testing, ship_gate).
- Task `context.prior_findings_refs` 로 intel·narrative Result 흡수.
- Result v1 에 게이트별 GateResult + 최종 ship 통과 여부 보고.

## 7. CLI
```
agent_appdev plan  "app 설명" --intel <ref> --narrative <ref>   # G0~G1 spec+ADR
agent_appdev build "app 설명" [--gates data,backend,...]         # 게이트 파이프라인
agent_appdev run --task-file <path>                              # 버스 워커 모드
agent_appdev register
agent_appdev stats [--gates] [--adr]
```
일상 사용: `goal: <만들 앱/기능>`.

## 8. 테스트
- 게이트 순서 강제(앞 게이트 fail 시 다음 차단).
- 선행 의존 강제(intel/narrative ref 없으면 G0 거부).
- 증거 없는 GateResult.passed=True 차단.
- 금지패턴 정적검사(강제언래핑·시크릿·print) 검출 테스트.
- 5 서브에이전트 계약 위반 통합 차단 테스트.
- 버스 워커 e2e.

## 9. 산출
`README.md`/`USAGE.md`/`AGENTS.md` + `data/build_ledger.sqlite` + 서브에이전트 역할 프롬프트
(`subagents/`) + register 완료.
끝나면: 더미 intel+narrative Result 로 `agent_appdev plan "가계부 앱"` 데모 1회 + register 확인.

─── 여기까지 복사 ───

## [부록] 설계 근거
- **모래성 방지 = 게이트**: 검증 없는 진행을 타입으로 막는다(backtest-first 의 일반화). 각
  게이트는 증거 기반 통과.
- **5 서브에이전트 = 책임 분리 + 계약**: data/backend/frontend/server/test 가 G3 API 계약으로
  결합 → 한 쪽 변경이 전체를 깨지 않게 통합 차단.
- **에이전트 협업**: intel(기존물)·narrative(가치·유니버스)를 *입력 전제*로 강제 → 근거 위에서
  설계. council 로 아키텍처 사각지대 탐색. 허브 DAG: intel→narrative→appdev.
- **curated modernity**: 스택 선정에 vibe-to-ship 5게이트 → 구식도 하이프도 아닌 성숙한 모던.
