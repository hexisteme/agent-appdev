> 🌐 **한국어** · [English](README.md)

# agent_appdev

구조적·체계적 앱개발 오케스트레이터. 앱개발을 *무작정 모래성 쌓기*가 아니라 **앞 단계 검증
없이는 다음 단계 진입이 타입으로 차단되는** 게이트 파이프라인 위에서 진행한다. `agent_money` /
`agent_realestate` 와 동일 철학, `/Volumes/EXT_SSD/bot/.orchestra` 버스의 워커.

## 핵심 아이디어 — 모래성 방지 = 게이트

backtest-first 정신의 일반화. 7 게이트, 각 게이트는 *관찰 가능한 통과 조건*(증거)을 가지며
실패 시 다음 게이트가 잠긴다.

```
G0 BRIEF     intel(기존물)+narrative(가치·유니버스) 흡수 → 1페이지 spec  (둘 다 없으면 진입 거부)
G1 ARCHITECT council + vibe-to-ship 5게이트로 스택 결정 → ADR 영속
G2 DATA      모델·스키마·마이그레이션 → 스키마 테스트
G3 CONTRACT  API 계약(타입·에러) → 계약 테스트
G4 BUILD     backend/frontend/server 병렬 구현 → 단위테스트 그린 + 금지패턴 정적검사
G5 INTEGRATE 통합 + e2e → 계약 위반 시 통합 차단
G6 SHIP-GATE vibe-to-ship 7 품질바(첫진입·에러·빈상태·로딩·접근성·폴리시·reference)
```

## 가드레일은 타입으로 강제 (`domain.py`)

- **선행 의존**: `BuildSpec` 는 빈 `intel_ref`/`narrative_ref` 로 생성 불가 → 근거 없는 코딩 차단.
- **게이트 순서**: `GatePipeline` 는 앞 게이트 `passed` 아니면 다음 게이트 실행 거부.
- **증거**: `GateResult.passed=True` 는 빈 `evidence` 로 생성 불가 → 검증 없는 통과 차단.
- **금지패턴**: 강제언래핑 `!`, 메인스레드 외 UI, 디버그 `print`, 시크릿 하드코딩을
  `static_checks` 가 정적 검출 → 코드 게이트를 자동 강등.

## 6 서브에이전트 (5 코어 책임 분리 + G3 계약 + 횡단 security)

| 서브에이전트 | 책임 | 게이트 체크리스트 핵심 |
|---|---|---|
| **data** | 모델·스키마·마이그레이션 | 관계 누락 0, 마이그레이션 가역, 트랜잭션 손실 0 |
| **backend** | 도메인 로직·API 구현 | 외부호출 try/except, 입력검증, 결정론, 강제언래핑 0 |
| **frontend** | UI·상태·인터랙션 | 4상태(첫진입/에러/빈/로딩), 접근성, 메인스레드 UI |
| **server** | 인프라·배포·시크릿 | 시크릿 env만, 헬스체크, 롤백, .env chmod600 |
| **test** | 단위·통합·e2e | 게이트별 그린 강제, 회귀 fixture, TDD red-first |
| **security** (횡단) | 시크릿·프라이버시·정책 audit | 시크릿 정적스캔 0, Required Reasons 1:1, PrivacyManifest, ASCJwt exp≤1200s |

서브에이전트 간 계약 = G3 API 타입. 한 쪽 변경이 계약 위반이면 **통합 차단**
(`detect_contract_violations` / `check_contract_compatibility`). 역할 프롬프트는 `subagents/`.

## 빠른 시작

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/pytest -q
.venv/bin/agent-appdev plan "가계부 앱" --intel results/i.json --narrative results/n.json
```

자세한 사용법은 [USAGE.md](USAGE.md). 의존성 0 (stdlib 전용 — 결정론 핵심로직).
