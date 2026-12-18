# cellenv 구조

연구 트랙. 설치형으로 연구실 PC나 장비 옆 머신에서 돌아가고, 나중에 오픈소스로 공개한다.
제품 트랙(`mosa-cloud`, 호스팅 서비스)은 이 저장소의 패키지와 `proto/v1`을 가져다 쓰기만 하고, 이 저장소는 제품 쪽을 모른다.
폴더 트리와 이름은 설계 문서의 "파이프라인·폴더 구조" 탭을 따른다. 다른 점은 아래 "설계 문서와 다른 점"에 적는다.

## 폴더 트리

```
cellenv/
├─ proto/v1/                    계약. job / envelope / result / templates/*.schema.json, messages.md (에이전트 프로토콜)
│                               scripts/gen_proto.py가 코드에서 생성하고, CI가 어긋나면 실패시킨다
├─ packages/                    Python 라이브러리. PyPI 배포 단위
│  ├─ cellenv-envelope/            안전 범위: 정책, Guard, 정책 계층(report: 항목별 출처), 누적 예산, 감사 체인 (stdlib만)
│  ├─ cellenv/                템플릿(baseline, stim_response, reservoir_features), Device/Backend, 시뮬레이터, 러너
│  │                            (진행 이벤트, 다음 자극 경계에서 취소), 결과 형식, `cellenv.Client`, `cellenv` CLI
│  └─ cellenv-protocol/            에이전트 프로토콜 v1 메시지, 장비 기본 한도, 장비 에이전트 런타임(`cellenv-agent`)
├─ agents/                      장비 쪽. 벤더 코드는 여기만 (scripts/license_check.py)
│  ├─ cellenv-agent-cl/            CL1 Device(`cellenv.backends: cl`) + `cellenv-agent-cl`
│  ├─ cellenv-agent-sim/           시뮬레이터 에이전트 사용법 (코드는 cellenv-protocol)
│  └─ _template/                새 장비 어댑터 시작점
├─ services/server/             backend: 연구실 서버 `cellenv-server` (FastAPI + SQLite)
│  └─ src/cellenv_server/
│     ├─ main.py                create_app(): 수명주기(스케줄러), 요청 ID 로그, API + 콘솔
│     ├─ db.py                  SQLite WAL, 앞으로만 가는 마이그레이션
│     ├─ api/routes/            HTTP만: health, templates, jobs, audit, policies, inventory, agent
│     ├─ schemas/               요청 모델
│     └─ services/
│        ├─ lab.py              서비스 조립
│        ├─ jobs.py             사전 판정(수정 제안), 제출(Idempotency-Key), 스케줄러, 실행, 취소, 결과 검증, SSE
│        ├─ agents.py           에이전트 허브 (WebSocket /agent/v1/connect, 번들 업로드)
│        ├─ policies.py         연구실·프로젝트 정책 버전, 2인 승인, 계층 보기
│        ├─ inventory.py        장비·배양체·건강 점수
│        ├─ users.py            역할: 연구원, 승인자, 운영자, 관리자
│        └─ audit.py            연구실 감사 체인 (해시 연결 + HMAC)
├─ web/console/                 frontend: 연구실 콘솔 (Vite + React + TypeScript)
│  ├─ src/app/                  라우터, 레이아웃, 포맷
│  ├─ src/pages/                대시보드, 템플릿, 실험 작성, 작업, 작업 상세, 결과, 안전 정책, 감사 로그, 배양체·장비
│  ├─ src/components/safety/    SafetyPanel, DecisionChip, PolicyStackView, BudgetMeter, ChainStatus
│  ├─ src/components/experiment/ ChannelGrid, ParamForm, StatusBadge, SimulatedTag
│  ├─ src/components/charts/    Heatmap, Series, Bars
│  ├─ src/api/                  fetch 클라이언트(SSE 포함), 타입, 데이터 훅
│  ├─ src/i18n/ko.ts            사유 코드별 문장과 고치는 법
│  └─ design/mockups/           화면 시안 (*.dc.html)
├─ deploy/compose/              Dockerfile, compose.yaml
├─ research/                    연구 트랙 코드 (rqN-*/). 패키지는 여기를 import하지 않는다
├─ examples/                    정책 예시 (검증된 안전 기준 아님), cl 예제 앱
├─ scripts/                     license_check.py, gen_proto.py
├─ docs/                        architecture.md, ops/operations.md, adr/, protocol/, templates/
└─ .github/workflows/           core-ci, agents-ci (cl-sdk 시뮬레이터, 주 1회), license-check
```

## 실행 경로

```
콘솔 / cellenv CLI / cellenv.Client
   │  /api/v1  (jobs:validate → POST jobs + Idempotency-Key → events SSE → results)
   ▼
cellenv-server ── 사전 판정(장비 ∩ 연구실 ∩ 프로젝트 ∩ 템플릿, 건강 보정) → 대기열 → 배정(리스) → 감사 체인
   │
   ├─ 내장 시뮬레이터 sim-01: 서버 안 스레드에서 LocalRunner
   └─ 장비 에이전트: WebSocket assign ─▶ 에이전트 자체 판정(최종) ─▶ 펄스별 Guard ─▶ 번들 PUT + complete
                                       결과는 outbox에 두고 received를 받아야 지운다
```

- 안전 검사는 세 번: 서버 사전 판정, 에이전트의 실행 전 판정(장비 한도와 교집합), 실행 중 펄스마다.
- 서버는 결과를 받으면 manifest의 sha256과 펄스 감사 체인을 다시 검증하고, 틀리면 RESULT_CORRUPT / AUDIT_BROKEN으로 실패 처리한다.
- 시작한 실행이 실패하면 같은 배양체에서 자동으로 다시 돌리지 않는다.

## 의존 방향

```
web/console ─HTTP─▶ services/server ─▶ cellenv-protocol ─▶ cellenv ─▶ cellenv-envelope
                                          ▲
                        agents/cellenv-agent-cl (entry point로 꽂힘)
```

- 아래 계층은 위 계층을 모른다. `research/`는 아무도 import하지 않는다.
- `import cl`은 agents/cellenv-agent-cl에서만 (license-check가 막는다).

## 실행 형태

| 상황 | 명령 | 포트 |
| --- | --- | --- |
| 개발 (백엔드) | `make server` | 8700 |
| 개발 (프론트, /api 프록시) | `make console` | 5173 |
| 설치형처럼 한 프로세스 | `make start` | 8700 |
| 장비 에이전트 (시뮬레이터) | `make agent TOKEN=…` | 나가는 연결만 |

## 설계 문서와 다른 점

- 저장소를 둘로 나눴다 (`cellenv` 연구·오픈소스, `mosa-cloud` 제품). 설계 문서는 한 저장소였다.
- 설계 문서의 `services/{gateway,scheduler,edge-node,results,analysis-worker}`는 설치형에서는 `services/server` 한 프로세스 안의 서비스 모듈이다. 호스팅에서 나눌 경계는 그대로 두었다 (jobs, agents, policies, inventory, audit).
- `deploy/k8s`, `deploy/edge`는 만들지 않았다. 호스팅은 mosa-cloud에서 Cloudflare로 간다.
- 예약(reservations)과 사용량(usage)은 제품 기능이라 mosa-cloud에 둔다.
- CL 어댑터의 배포 이름은 아직 `cellenv-cl` (entry point 호환), 폴더는 `agents/cellenv-agent-cl`.

## 다음에 정할 것

- 콘솔 타입 자동 생성 (`/openapi.json` → openapi-typescript).
- 메트릭: Prometheus `/metrics`.
- 장비 여러 대에서 배양체를 옮겨 다니는 경우의 예산 공유.
- 기존 프로토타입 코드의 ruff 린트 정리.
