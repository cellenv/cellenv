# 운영 가이드 (설치형 cellenv-server)

연구실 한 곳에서 장비 옆 머신 한 대에 설치해 쓰는 것을 기준으로 한다. 호스팅(멀티 테넌트) 운영은 이 문서의 범위가 아니다.

## 설치 방식 세 가지

| 방식 | 명령 | 언제 |
| --- | --- | --- |
| 개발 | `make setup && make start` | 코드 수정하며 확인 |
| wheel | `make package` 후 `pip install dist/*.whl`, `cellenv-server` | 장비 PC에 Python만 있을 때 (CL1 포함) |
| 컨테이너 | `make image && make up` | Docker가 있는 연구실 서버 |

`cellenv-server` wheel 안에 빌드된 콘솔이 들어 있어서, 설치 후 프로세스 하나로 API와 화면이 함께 뜬다.

## 설정

모든 설정은 `CELLENV_*` 환경변수나 `.env`로 준다. 목록과 기본값은 `.env.example`.
잘못된 설정이면 시작 단계에서 바로 멈춘다. 예: `CELLENV_HOST=0.0.0.0`인데 `CELLENV_API_TOKEN`이 없으면 시작하지 않는다.

## 데이터와 백업

서버가 쓰는 것은 전부 `CELLENV_DATA_DIR`(컨테이너에서는 `/data` 볼륨) 아래에 있다.

```
cellenv-data/
├─ cellenv.db                작업 목록 (SQLite, WAL). 결과 파일의 색인
├─ culture-charge.jsonl   배양체별 일일 누적 전하. 재시작해도 안전 예산이 이어지는 근거
└─ runs/<template>-<job>/ 결과 패키지: manifest.json, audit.jsonl, stim_ledger.jsonl …
```

- 백업은 이 폴더 통째로 복사. 실행 중 복사하면 `cellenv.db`는 `sqlite3 cellenv.db ".backup backup.db"`로 뜬다.
- `culture-charge.jsonl`을 지우면 그날 쓴 안전 예산이 0으로 돌아간다. 지우지 않는다.
- 결과 패키지는 불변이다. 이후 버전도 읽을 수 있도록 `format: cellenv-result/1`을 유지한다.

## 재시작과 중단

- 종료 신호를 받으면 새 작업을 받지 않고, 실행 중인 작업이 끝나 결과를 쓸 때까지 최대 30초 기다린다 (compose `stop_grace_period: 40s`).
- 재시작 후: 대기 중이던 작업은 다시 대기열에 들어간다. 실행 중이던 작업은 `FAILED (INTERRUPTED)`로 표시하고 자동으로 다시 돌리지 않는다. 자극을 반쯤 준 실험을 조용히 반복하면 안 되기 때문이다.
- 대기 중에 템플릿 버전이 바뀌었으면 `FAILED (TEMPLATE_CHANGED)`로 표시한다.

## 상태 확인

| 경로 | 뜻 | 실패 시 |
| --- | --- | --- |
| `GET /api/v1/health` | 프로세스가 살아 있음 (liveness) | 재시작 |
| `GET /api/v1/ready` | DB, 작업 스레드, 데이터 폴더 쓰기 가능 (readiness) | 503. 트래픽을 보내지 않고 원인 확인 |
| `GET /api/v1/environment` | 이 게이트웨이와 붙어 있는 장비들이 어떤 소프트웨어로 돌고 있는지 | 다이제스트가 바뀌었다면 무엇이 바뀐 건지 확인 |

앞의 두 경로는 토큰 없이 열려 있다. 컨테이너 HEALTHCHECK는 `/ready`를 본다. `/environment`는 토큰이 필요하다.
설치된 구성요소 목록은 liveness 프로브가 알려 줄 성질의 정보가 아니다.

## 어떤 소프트웨어로 돌았는가

실행 기록은 어떤 정책이 적용됐는지를 다이제스트로 남긴다. 몇 달 뒤에 받는 질문은 보통 하나 더 있다.
**그 한계를 집행한 소프트웨어가 무엇이었나.** 환경 다이제스트가 그 답이고, 같은 값이 네 군데에 나온다.

- 결과 패키지의 `manifest.json`의 `environment`, 전체 구성요소 목록은 같은 폴더의 `environment.json`
- 장비 에이전트가 접속할 때 보고하는 값 (`GET /api/v1/devices`, `GET /api/v1/environment`)
- 게이트웨이 자신의 값 (`GET /api/v1/environment`)
- 릴리스와 함께 공개되는 SBOM의 `cellenv:environment-digest` 속성

```bash
cellenv env                                  # 여기에 무엇이 설치돼 있는지
cellenv env --against cellenv-runs/<run>     # 그 실행 때와 무엇이 달라졌는지
cellenv env --save baseline.json             # 기준으로 저장해 두기
```

`--against`는 다이제스트가 다르다고만 말하지 않는다. 어떤 패키지가 어느 버전에서 어느 버전으로 움직였는지,
무엇이 새로 생기고 무엇이 사라졌는지까지 말한다. 재현이 안 되는 실행을 들여다볼 때 필요한 건 해시가 아니라
그 목록이다.

다이제스트는 설치된 패키지 이름·버전과 파이썬 버전만으로 만든다. 호스트 이름이나 시각은 들어가지 않는다.
같은 소프트웨어를 깐 두 기계는 같은 값을 답한다. "환경이 바뀌었다"가 장소가 아니라 소프트웨어에 대한
이야기가 되도록 하기 위해서다.

## 로그

- 표준 에러로 한 줄에 JSON 하나 (`CELLENV_LOG_FORMAT=json`). journald, Docker, Loki 등이 그대로 수집한다.
- 모든 API 요청에 `request_id`가 붙고 응답 헤더 `X-Request-ID`로 돌려준다. 문제 신고 시 이 값을 받는다.
- 작업 이벤트: `job submitted`, `job started`, `job finished`, `job interrupted by restart`.

## 보안

- 기본은 `127.0.0.1`에만 열린다. 연구실 네트워크에 열 때는 `CELLENV_API_TOKEN`을 길고 무작위로 정한다. 콘솔은 처음 한 번 토큰을 묻고 브라우저에 보관한다.
- `CELLENV_AUDIT_KEY`를 정하면 감사 기록에 HMAC 서명이 붙는다. 한 번 서명을 시작하면 키 없이는 서버가 시작되지 않는다.
- 서명 키 교체: 새 키를 `CELLENV_AUDIT_KEY`에, 이전 키를 `CELLENV_AUDIT_VERIFY_KEYS=["이전 키"]`에 넣고 다시 시작한다. 이전 기록은 이전 키로 계속 검증되고, 교체 사실이 감사 기록에 남는다. 이전 키를 빠뜨려도 기록은 그대로이고, 다시 넣으면 검증된다.
- 장비 에이전트가 자기 키(`CELLENV_AGENT_AUDIT_KEY`)로 서명하면 그 키도 `CELLENV_AUDIT_VERIFY_KEYS`에 넣는다. 없으면 자극하기 전에 연결을 거절한다.
- `CELLENV_GATEWAY_KEY`를 정하면 게이트웨이가 장비에 내리는 지시(배정, 취소, 업로드 주소)에 HMAC 서명이 붙는다. 같은 키를 에이전트에 `--gateway-key-file`(한 줄에 하나) 또는 `CELLENV_AGENT_GATEWAY_KEYS`로 준다.
  - 키를 받은 에이전트는 서명이 없거나 맞지 않는 지시를 실행하지 않고 `SIGNATURE_INVALID`로 거절한다. 배양체는 자극되지 않는다.
  - 서버가 서명하지 못하는데 에이전트가 서명을 요구하면 연결 단계에서 거절한다. 실행을 받아 놓고 거절하는 것보다 낫기 때문이다.
  - 키 교체: 에이전트에 새 키와 이전 키를 함께 주고, 서버의 `CELLENV_GATEWAY_KEY`를 새 키로 바꾼 뒤, 에이전트에서 이전 키를 뺀다.
  - 서명은 자기 시계와 300초 넘게 차이 나면 받지 않는다. 과거든 미래든 마찬가지라서, 양쪽 시계가 그보다 많이 어긋나면 지시가 거절된다.
  - 현재 키 이름은 `/api/v1/environment`의 `gateway_key_id`로 확인한다. 키 자체는 드러나지 않는다.
- `CELLENV_AUDIT_WITNESS`에 데이터 폴더 밖의 파일을 정하면 감사 기록이 어디까지 있는지 그 파일에도 남긴다. 기록 끝부분이 지워지거나 데이터 폴더가 이전 상태로 바뀌면 드러난다. 같은 디스크에 두면 의미가 없으니 다른 컴퓨터의 공유 폴더를 쓰거나, `chattr +a`로 추가만 되게 한다.
- 점검: `cellenv-server audit verify` (문제가 있으면 종료 코드 1). 서버가 실행 중이어도 된다. 정기 작업으로 돌려 둔다.
- 백업으로 복원하면 그 뒤의 기록이 없으므로 점검이 실패하는 것이 맞다. 이전 파일은 증거로 보관하고, 새 파일 이름을 정해 다시 시작한다.
- 토큰과 키는 `.env`에만 두고 git에 넣지 않는다 (`.gitignore`에 포함).
- 인터넷에 직접 노출하지 않는다. 원격 접속이 필요하면 VPN이나 제품 트랙의 게이트웨이를 쓴다.

## 업그레이드

1. 데이터 폴더 백업
2. 새 wheel 설치 또는 새 이미지로 교체
3. 시작하면 `cellenv.db` 스키마가 자동으로 올라간다 (`db.py`의 `MIGRATIONS`, `PRAGMA user_version`)
4. 마이그레이션은 앞으로만 간다. 되돌릴 때는 백업으로 복원한다
5. 장비 에이전트도 같은 버전으로 올린다. 자극 직전의 마지막 안전 검사는 에이전트가 하므로, 서버만 올리면 안전 수정이 장비에는 적용되지 않는다

이름 변경(Mosa → Cellenv) 전에 설치한 경우:
- 데이터 폴더에 `mosa.db`만 있으면 첫 시작 때 `cellenv.db`로 이름을 바꿔 그대로 쓴다 (로그에 `adopted legacy database`).
- 환경 변수 접두어가 `MOSA_`에서 `CELLENV_`로 바뀌었다. 설정 파일을 고쳐야 한다.
- 저장된 정책의 `mosa-envelope/1`과 이미 설치된 에이전트의 `mosa-agent/1`은 계속 받아들인다. 새로 쓰는 값은 `cellenv-…`다.
- 콘솔 로그인 토큰 저장 키가 바뀌어 한 번 다시 로그인해야 한다.

## 버전과 릴리스

- 패키지마다 SemVer로 따로 올린다: `cellenv-envelope`, `cellenv`, `cellenv-protocol`, `cellenv-server`.
- 호환 약속: API는 `/api/v1` 안에서 깨지는 변경을 하지 않는다. 결과 형식은 `cellenv-result/1`, 정책 형식은 `cellenv-envelope/1`.
- 0.x 동안은 마이너 버전에서 깨질 수 있다. 바뀐 점은 `CHANGELOG.md`에 적는다.
- 공개 전 체크리스트는 루트 `README.md`.

## 사용자와 장비 등록

```bash
uv run cellenv-server user add 김연구 --role researcher     # 토큰은 한 번만 출력, 서버에는 해시만 저장
uv run cellenv-server user add 박PI --role approver          # 정책 변경 승인 (제안자 본인은 승인 불가)
uv run cellenv-server device add MEA-A --kind mea             # 장비 에이전트 토큰 (kind는 랩이 정하는 이름)
uv run cellenv-server culture add MEA-A-01 --device MEA-A     # 배양체가 없는 장비에는 작업을 보낼 수 없다
uv run cellenv-server culture describe MEA-A-01 --species human --cell-line "KOLF2.1J (CVCL_B5P3)" --cell-type "glutamatergic neuron"
```

- 역할: 연구원(제출), 승인자(정책 승인), 운영자(배양체·장비 관리, 남의 작업 취소), 관리자(전부).
- 배양체의 종, 세포주, 세포 종류는 결과의 `culture`에 남는다. `culture describe`는 세 값을 통째로 바꾸며, 이미 배정된 실행의
  기록은 바뀌지 않는다. 기록용이고 안전 한도에는 쓰지 않는다. 콘솔의 배양체 화면에서도 고칠 수 있다.
- `CELLENV_API_TOKEN`은 첫 관리자용 부트스트랩 토큰이다. 사용자를 만든 뒤에는 각자 토큰을 쓴다.
- 장비 쪽: `CELLENV_AGENT_TOKEN=… cellenv-agent-cl --gateway http://<서버>:8700`. 주소는 `http`로 준다.
  에이전트가 제어 소켓용으로 알아서 `ws`로 바꾼다. `ws://`로 주면 시작할 때 거절한다. 예전에는 접속까지는
  되고 결과를 올릴 때 실패했는데, 그때는 이미 배양체를 자극한 뒤다. 에이전트는 나가는 연결만 쓴다.
  끊겨도 실행은 끝까지 가고, 결과는 `CELLENV_AGENT_WORK_DIR/outbox`에 남아 다시 연결되면 보낸다.
- 실행 중에 에이전트가 죽으면 다시 켤 때 남은 기록으로 그 실행을 `FAILED (INTERRUPTED)`로 마무리해 보낸다. 배양체를
  다시 자극하지 않는다. 결과의 `safety.unconfirmed`가 0이 아니면 그 수만큼의 펄스는 전달 여부를 알 수 없으니 장비에서
  확인한다. `CELLENV_AGENT_WORK_DIR`을 두 에이전트가 함께 쓰면 안 된다.
- 에이전트는 템플릿을 별도 프로세스에서 실행한다. 템플릿이 멈춰 있어도 취소와 임대 만료가 바로 적용되고, 비정상 종료하면
  `FAILED (TEMPLATE_CRASHED)`로 기록된다. `--no-isolate`나 `CELLENV_AGENT_ISOLATE=0`으로 끌 수 있고, 어느 쪽이었는지는
  결과의 `safety.isolated`에 남는다. 같은 운영체제 사용자로 돌기 때문에 완전한 격리는 아니다. 에이전트에 전용 사용자를 준다.
  - 그 프로세스는 자기 임시 폴더에서 돌고(끝나면 지워진다), 메모리 4 GiB, 열린 파일 256개, 파일 크기 8 GiB, 코어 덤프 없음의
    상한 아래에서 돈다. 프로세스가 템플릿을 불러오기 전에 스스로 걸고 다시 올릴 수 없으며, 에이전트에 걸린 상한보다 느슨해지지
    않는다. 상한을 넘은 템플릿은 그 실행만 실패한다.
  - 모든 운영체제가 모든 상한을 걸어 주지는 않는다. Windows에는 이 상한이 없다. macOS는 주소 공간 상한을 거부해서 힙 상한으로
    대신 시도하는데, 확인한 macOS 26에서는 그것도 거부되어 메모리 상한이 걸리지 않는다. 열린 파일, 파일 크기, 코어 덤프
    상한은 확인한 POSIX 시스템에서 모두 걸린다. 걸지 못한 상한은 실행 시작 때 로그에 남고, 그만큼은 cellenv가 아니라 기계가
    받아 낸다. 실행 없이 확인하려면
    `python -c "from cellenv.isolation import unsupported_limits; print(unsupported_limits())"`.
  - 템플릿이 stderr에 찍은 내용은 연구실 로그로 가지 않고 그 프로세스와 함께 남으며, 비정상 종료하면 끝부분이 실행 기록에 인용된다.
- 장비가 60초 넘게 조용하면 새 작업을 받지 않고, 시작 전이던 작업은 대기열로 돌아간다. 30분이 지나면 실행 중이던 작업은 `FAILED (AGENT_LOST)`.
- 정지(취소, 리스 종료, 서버 종료)는 `CELLENV_MAX_STOP_S`(기본 2초) 안에 반영된다. 긴 기록은 그 길이로 끊어서 하고 사이사이 정지 여부를
  확인하며, 기록 내용은 한 번에 받은 것과 같다. 자극 중간에는 멈추지 않는다.
  - 실행이 끝난 뒤 남은 상태를 재는 기록은 정지가 오면 중간에 멈추고 그때까지 잰 것을 남긴다. 실험은 이미 끝났으므로 실행은 완료로 남는다.
  - 값을 줄이면 장비 호출이 잦아지고, 늘리면 정지가 늦어진다.
- 대기 중인 실행은 도착 순서가 아니라 배양체 점수가 높은 쪽부터 배정된다. 점수 = 건강 점수 × (1 − 오늘 쓴 전하 / 오늘 한도).
  점수가 같으면 먼저 제출한 쪽부터다. 오늘 많이 쓴 배양체가 장비를 계속 잡고 있어 쉬던 배양체의 실험이 밀리는 일을 막는다.
  - 건강 점수가 아직 없는 배양체와 하루 한도가 없는 배양체는 점수 1로 본다. 모르는 것을 불리하게 적용하지 않는다.
  - 어떤 점수로 배정했는지는 감사 기록의 `assign` 항목에 `culture_score`로 남는다. 콘솔에서는 작업대와 대기 중인 실행에 보인다.
- 자극하는 템플릿을 실행한 뒤 배양체 활동이 실행 전보다 30% 넘게 줄면(`CELLENV_ACTIVITY_DROP_HOLD`, 기본 0.3) 그 배양체에서
  그 템플릿이 보류된다. 대기 중이던 같은 실행도 기다린다. 다른 템플릿과 자극 없는 기록은 계속 실행되므로 `baseline`으로 상태를
  확인하고, 콘솔의 배양체·장비 화면에서 확인한 내용을 적어 해제한다. 해제 기록은 감사 기록에 남는다.
  - 실행 전후 기록이 모두 있어야 판단한다. `baseline_s`가 0이거나 중단되거나 실패한 실행은 판단하지 않는다.
  - 스파이크 수가 적어 우연히 생길 수 있는 차이는 보류하지 않는다. 다만 실제 배양체는 몰아서 발화하므로 10초 기록끼리는 자극과
    상관없이 크게 다를 수 있다. 보류가 너무 잦으면 `baseline_s`를 먼저 늘리고, 그래도 잦으면 기준을 조정한다. 1이면 보류하지 않는다.
- 실기기 실행 뒤 배양체는 `CELLENV_REST_S_HARDWARE`(기본 5분) 동안 쉰다. 대기 시간 예상에 포함된다.
