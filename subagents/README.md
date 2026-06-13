# 서브에이전트 역할 프롬프트

6 서브에이전트(5 코어 + 횡단 security)의 역할 프롬프트 + 게이트 체크리스트. `agent_appdev.subagents.ROLES` 가
source of truth — 이 파일들은 `render_role_markdown` 으로 생성되는 deliverable이다 (수동 편집
대신 `subagents.py` 의 ROLES 를 고쳐 재생성).

| 파일 | 책임 | 소유 게이트 |
|---|---|---|
| [data.md](data.md) | 모델·스키마·마이그레이션·정합성 | DATA |
| [backend.md](backend.md) | 도메인 로직·API 구현·검증 | BUILD |
| [frontend.md](frontend.md) | UI·상태·인터랙션 + SHIP 품질바 | BUILD·**SHIP** |
| [server.md](server.md) | 인프라·배포·환경·시크릿 | BUILD |
| [test.md](test.md) | 단위·통합·e2e·재현성 | DATA·CONTRACT·BUILD·INTEGRATE |
| [security.md](security.md) | 시크릿·프라이버시·정책 횡단 audit | BUILD·SHIP (횡단) |

### 로스터 결정 (2026-05-29, 3인 회의)
5→6. **security** 신설(ASC-reject/키-누수 실패모드를 아무도 소유 안 함 + 횡단 + iOS 정책 전문).
**SHIP** 무주 stub → **frontend** 귀속(사용자 접점이 ship-readiness 의 자연스러운 판정자;
별도 `ship`/`release` 신설은 server·외부 ios-ship 스킬과 중복이라 기각). migration/telemetry/
i18n/a11y/docs/reviewer 는 *기존 체크리스트 확장*(신설 아님 — 완결성·최소주의 리뷰어 합의).

### BUILD 게이트 다중 소유 — AND 집계 규칙
BUILD 에 backend·frontend·server·security 가 동시 진입한다. 모호성 차단:
**orchestrator 는 네 소유자가 *모두* passed 일 때만 BUILD 통과를 선언**(AND 집계). 한 소유자라도
실패하면 BUILD 잠금 → INTEGRATE 진입 불가. (최소주의 리뷰어 지적 반영.)

## 계약 (G3)

서브에이전트 간 결합은 G3 `ApiContract` (타입+에러). backend 가 *제공*, frontend 가 *소비*.
계약에 없는 엔드포인트 참조 또는 시그니처 breaking change 는 G5 INTEGRATE 에서 차단된다
(`detect_contract_violations` / `check_contract_compatibility`).

## production 구동 (단일 계약, council 20260529-092007-ef49fb)

**대화형 구동**(agent_appdev 가 Claude 세션)에서만 각 역할을 **Agent 도구로** 구동하고,
산출물의 **실제 테스트 출력을 evidence 로** 담은 `GateResult` 를 파이프라인에 반환한다.
**배치형 구동**(`agent-appdev run` 순수 subprocess)은 서브에이전트용 `claude -p` 를 spawn 하지
않고 결정론 척추만 돈다 (런타임 감지 분기 없음, Agent 부재 시 Loud Fail). 상세: `../USAGE.md`.
