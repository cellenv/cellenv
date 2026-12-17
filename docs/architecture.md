# mosa-sdk 구조

연구 트랙. 설치형으로 연구실 PC나 장비 옆 머신에서 돌아가고, 나중에 오픈소스로 공개한다.
제품 트랙(`mosa-cloud`, 호스팅 서비스)은 이 저장소의 패키지를 가져다 쓰기만 하고, 이 저장소는 제품 쪽을 모른다.

## 폴더 트리

```
mosa-sdk/
├─ packages/                    Python 라이브러리. PyPI 배포 단위, 각자 독립 버전
│  ├─ mosa-envelope/            안전 범위: 정책, Guard, 누적 예산, 감사 체인 (stdlib만)
│  ├─ mosa-core/                템플릿, Device/Backend 인터페이스, 시뮬레이터, 러너, 결과 형식, `mosa` CLI
│  └─ mosa-backend-cl/          CL1 어댑터 (entry point `mosa.backends: cl`)
├─ apps/
│  ├─ server/                   backend: 설치형 로컬 서버 (FastAPI), `mosa-server`
│  │  └─ src/mosa_server/
│  │     ├─ main.py             create_app(): API + (빌드된) 콘솔을 한 프로세스로
│  │     ├─ core/config.py      MOSA_* 환경변수 설정
│  │     ├─ api/routes/         HTTP만: health, templates, jobs, audit, policy, devices
│  │     ├─ schemas/            요청·응답 모델 (콘솔 types.ts와 짝)
│  │     └─ services/           mosa-core와 이야기하는 유일한 곳
│  └─ console/                  frontend: 설치형 콘솔 (Vite + React + TypeScript)
│     ├─ src/app/               라우터, 레이아웃
│     ├─ src/pages/             화면 하나당 파일 하나 (design/mockups와 1:1)
│     ├─ src/components/        공용 UI
│     ├─ src/api/               fetch 클라이언트, 타입, 데이터 훅
│     └─ design/mockups/        화면 시안 (*.dc.html)
├─ examples/policies/           연구실 정책 예시 (검증된 안전 기준 아님)
├─ docs/
└─ .github/workflows/ci.yml
```

## 의존 방향

```
console ──HTTP /api/v1──▶ server ──▶ mosa-core ──▶ mosa-envelope
                                       ▲
                          mosa-backend-cl (entry point로 꽂힘)
```

- 아래 계층은 위 계층을 모른다. mosa-core는 서버를, mosa-envelope은 mosa-core를 import하지 않는다.
- 장비 벤더 코드는 어댑터 패키지에만 둔다 (mosa-core 테스트가 `import cl`을 막는다).
- 콘솔은 서버의 공개 API(`/api/v1`, `/openapi.json`)만 쓴다. 제품 트랙의 호스팅 콘솔도 같은 API 모양을 따르면 화면을 공유할 수 있다.

## 실행 형태

| 상황 | 명령 | 포트 |
| --- | --- | --- |
| 개발 (백엔드) | `make server` | 8700 |
| 개발 (프론트, /api 프록시) | `make console` | 5173 |
| 설치형처럼 한 프로세스 | `make start` | 8700 |

## 운영 설계 요약

자세한 내용은 [operations.md](operations.md).

- 상태는 전부 `MOSA_DATA_DIR` 한 곳: 작업 DB(SQLite), 배양체 예산 원장, 결과 패키지. 프로세스와 컨테이너는 언제든 버릴 수 있다.
- 재시작 복구: 대기 작업은 다시 대기열로, 실행 중이던 작업은 INTERRUPTED로 표시하고 자동 재실행하지 않는다.
- 설정은 `MOSA_*` 환경변수 하나로, 잘못되면 시작 단계에서 멈춘다.
- 관측: JSON 로그 + 요청 ID, liveness(`/health`)와 readiness(`/ready`) 분리.
- 배포 단위: 라이브러리 wheel 3개 + 콘솔을 품은 `mosa-server` wheel, 또는 그걸 담은 컨테이너 이미지.
- 호환 약속: `/api/v1`, `mosa-result/1`, `mosa-envelope/1`. DB 스키마는 앞으로만 가는 마이그레이션.

## 다음에 정할 것

- 동시 실행: 지금은 작업 스레드 하나, 장비 하나. 장비 여러 대면 장비별 큐로 나눈다.
- 콘솔 타입 생성: `types.ts`를 `/openapi.json`에서 자동 생성 (openapi-typescript).
- 메트릭: Prometheus `/metrics` (작업 수, 거부 사유별 건수, 실행 시간).
- 사용자 구분: 설치형은 토큰 하나로 시작. 사용자별 권한은 제품 트랙 요구를 보고 결정.
- 기존 프로토타입 코드의 ruff 린트 정리.
