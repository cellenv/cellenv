# 운영 가이드 (설치형 mosa-server)

연구실 한 곳에서 장비 옆 머신 한 대에 설치해 쓰는 것을 기준으로 한다. 호스팅(멀티 테넌트) 운영은 제품 트랙 `mosa-cloud`의 몫이다.

## 설치 방식 세 가지

| 방식 | 명령 | 언제 |
| --- | --- | --- |
| 개발 | `make setup && make start` | 코드 수정하며 확인 |
| wheel | `make package` 후 `pip install dist/*.whl`, `mosa-server` | 장비 PC에 Python만 있을 때 (CL1 포함) |
| 컨테이너 | `make image && make up` | Docker가 있는 연구실 서버 |

`mosa-server` wheel 안에 빌드된 콘솔이 들어 있어서, 설치 후 프로세스 하나로 API와 화면이 함께 뜬다.

## 설정

모든 설정은 `MOSA_*` 환경변수나 `.env`로 준다. 목록과 기본값은 `.env.example`.
잘못된 설정이면 시작 단계에서 바로 멈춘다. 예: `MOSA_HOST=0.0.0.0`인데 `MOSA_API_TOKEN`이 없으면 시작하지 않는다.

## 데이터와 백업

서버가 쓰는 것은 전부 `MOSA_DATA_DIR`(컨테이너에서는 `/data` 볼륨) 아래에 있다.

```
mosa-data/
├─ mosa.db                작업 목록 (SQLite, WAL). 결과 파일의 색인
├─ culture-charge.jsonl   배양체별 일일 누적 전하. 재시작해도 안전 예산이 이어지는 근거
└─ runs/<template>-<job>/ 결과 패키지: manifest.json, audit.jsonl, stim_ledger.jsonl …
```

- 백업은 이 폴더 통째로 복사. 실행 중 복사하면 `mosa.db`는 `sqlite3 mosa.db ".backup backup.db"`로 뜬다.
- `culture-charge.jsonl`을 지우면 그날 쓴 안전 예산이 0으로 돌아간다. 지우지 않는다.
- 결과 패키지는 불변이다. 이후 버전도 읽을 수 있도록 `format: mosa-result/1`을 유지한다.

## 재시작과 중단

- 종료 신호를 받으면 새 작업을 받지 않고, 실행 중인 작업이 끝나 결과를 쓸 때까지 최대 30초 기다린다 (compose `stop_grace_period: 40s`).
- 재시작 후: 대기 중이던 작업은 다시 대기열에 들어간다. 실행 중이던 작업은 `FAILED (INTERRUPTED)`로 표시하고 자동으로 다시 돌리지 않는다. 자극을 반쯤 준 실험을 조용히 반복하면 안 되기 때문이다.
- 대기 중에 템플릿 버전이 바뀌었으면 `FAILED (TEMPLATE_CHANGED)`로 표시한다.

## 상태 확인

| 경로 | 뜻 | 실패 시 |
| --- | --- | --- |
| `GET /api/v1/health` | 프로세스가 살아 있음 (liveness) | 재시작 |
| `GET /api/v1/ready` | DB, 작업 스레드, 데이터 폴더 쓰기 가능 (readiness) | 503. 트래픽을 보내지 않고 원인 확인 |

두 경로는 토큰 없이 열려 있다. 컨테이너 HEALTHCHECK는 `/ready`를 본다.

## 로그

- 표준 에러로 한 줄에 JSON 하나 (`MOSA_LOG_FORMAT=json`). journald, Docker, Loki 등이 그대로 수집한다.
- 모든 API 요청에 `request_id`가 붙고 응답 헤더 `X-Request-ID`로 돌려준다. 문제 신고 시 이 값을 받는다.
- 작업 이벤트: `job submitted`, `job started`, `job finished`, `job interrupted by restart`.

## 보안

- 기본은 `127.0.0.1`에만 열린다. 연구실 네트워크에 열 때는 `MOSA_API_TOKEN`을 길고 무작위로 정한다. 콘솔은 처음 한 번 토큰을 묻고 브라우저에 보관한다.
- `MOSA_AUDIT_KEY`를 정하면 감사 기록에 HMAC 서명이 붙는다. 키를 바꾸면 이전 기록은 새 키로 검증되지 않으니 바꾸기 전 키를 보관한다.
- 토큰과 키는 `.env`에만 두고 git에 넣지 않는다 (`.gitignore`에 포함).
- 인터넷에 직접 노출하지 않는다. 원격 접속이 필요하면 VPN이나 제품 트랙의 게이트웨이를 쓴다.

## 업그레이드

1. 데이터 폴더 백업
2. 새 wheel 설치 또는 새 이미지로 교체
3. 시작하면 `mosa.db` 스키마가 자동으로 올라간다 (`services/store.py`의 `MIGRATIONS`, `PRAGMA user_version`). `/ready`의 `schema_version`으로 확인
4. 마이그레이션은 앞으로만 간다. 되돌릴 때는 백업으로 복원한다

## 버전과 릴리스

- 패키지마다 SemVer로 따로 올린다: `mosa-envelope`, `mosa-core`, `mosa-backend-cl`, `mosa-server`.
- 호환 약속: API는 `/api/v1` 안에서 깨지는 변경을 하지 않는다. 결과 형식은 `mosa-result/1`, 정책 형식은 `mosa-envelope/1`.
- 0.x 동안은 마이너 버전에서 깨질 수 있다. 바뀐 점은 `CHANGELOG.md`에 적는다.
- 공개 전 체크리스트는 루트 `README.md`.

## 사용자와 장비 등록

```bash
uv run mosa-server user add 김연구 --role researcher     # 토큰은 한 번만 출력, 서버에는 해시만 저장
uv run mosa-server user add 박PI --role approver          # 정책 변경 승인 (제안자 본인은 승인 불가)
uv run mosa-server device add CL1-A --kind cl1             # 장비 에이전트 토큰
```

- 역할: 연구원(제출), 승인자(정책 승인), 운영자(배양체·장비 관리, 남의 작업 취소), 관리자(전부).
- `MOSA_API_TOKEN`은 첫 관리자용 부트스트랩 토큰이다. 사용자를 만든 뒤에는 각자 토큰을 쓴다.
- 장비 쪽: `MOSA_AGENT_TOKEN=… mosa-agent-cl --gateway http://<서버>:8700`. 에이전트는 나가는 연결만 쓴다.
  끊겨도 실행은 끝까지 가고, 결과는 `MOSA_AGENT_WORK_DIR/outbox`에 남아 다시 연결되면 보낸다.
- 장비가 60초 넘게 조용하면 새 작업을 받지 않고, 시작 전이던 작업은 대기열로 돌아간다. 30분이 지나면 실행 중이던 작업은 `FAILED (AGENT_LOST)`.
- 실기기 실행 뒤 배양체는 `MOSA_REST_S_HARDWARE`(기본 5분) 동안 쉰다. 대기 시간 예상에 포함된다.
