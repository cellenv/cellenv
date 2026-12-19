# cellenv (연구 트랙, 오픈소스 예정)

[English](README.md) · [로드맵](ROADMAP.md) · [예제](examples/)

설치형 Cellenv SDK와 설치형 콘솔 시안. 지금은 private이고, 아래 체크리스트를 마친 뒤 public으로 전환한다.
호스팅 서비스(제품 트랙)는 별도 저장소 `mosa-cloud`에 있고, 이 저장소는 `mosa-cloud`를 참조하지 않는다.

```
proto/v1/          계약: 작업·정책·결과 JSON 스키마, 에이전트 프로토콜(messages.md). 코드에서 생성 (make proto)
packages/          cellenv-envelope (안전 범위), cellenv (템플릿·러너·Client·CLI), cellenv-protocol (에이전트 프로토콜·런타임)
agents/            cellenv-agent-cl (CL1, `import cl`은 여기만), cellenv-agent-sim, _template (새 장비용)
services/server    backend: 연구실 서버 cellenv-server (FastAPI + SQLite)
web/console        frontend: 연구실 콘솔 (Vite + React + TS). app/ pages/ components/{safety,experiment,charts} api/ i18n/
deploy/compose     Dockerfile, compose.yaml
research/          연구 트랙 코드 (패키지는 여기를 import하지 않음)
docs/              architecture.md, ops/operations.md
scripts/           license_check.py, gen_proto.py
```

흐름: 콘솔·CLI·`cellenv.Client` → `cellenv-server` (사전 판정, 대기열, 감사 체인) → 장비 에이전트 (자체 판정, 펄스별 Guard, 결과 업로드).
내장 시뮬레이터 sim-01은 서버 안에서 돌고, 실기기는 `cellenv-agent-cl`이 서버로 나가는 연결 하나로 붙는다.

## 빠른 시작 (uv + Python 3.12, Node 24)

```bash
make setup     # uv sync + npm install
make test      # Python 테스트 + 콘솔 타입 체크
make verify    # lint, 테스트, 예제, 라이선스 경계, proto, 종단 간 실행
make dist-smoke  # wheel을 새 venv에 설치해 빠른 시작·예제·서버까지 실행
make license proto-check   # cl import 경계, proto/v1 최신 여부
make e2e       # 자체 시뮬레이터로 stim_response 실행 + 감사 기록 검증
make e2e-cl    # cl-sdk 시뮬레이터로 같은 템플릿 실행
make start     # 콘솔 빌드 후 http://127.0.0.1:8700 에서 API + 콘솔 실행
# 개발할 때는 터미널 두 개: make server (8700) / make console (5173)
# 시뮬레이터 장비 에이전트 붙이기: uv run cellenv-server device add CL1-A → make agent TOKEN=<출력된 토큰>
make package   # 배포용 wheel (cellenv-server에 콘솔 포함) → dist/
make image     # 컨테이너 이미지 cellenv-server:local, make up 으로 실행
```

운영(설정, 데이터·백업, 재시작, 로그, 보안, 업그레이드)은 [docs/ops/operations.md](docs/ops/operations.md), 검증은 [docs/vnv.md](docs/vnv.md) (`make verify`), 구조는 [docs/architecture.md](docs/architecture.md).

## 공개(public) 준비

자세한 점검과 남은 결정은 [docs/release/open-source.md](docs/release/open-source.md).

- [x] 루트와 각 패키지에 LICENSE(Apache-2.0), NOTICE, 제3자 고지(THIRD_PARTY_NOTICES.md)
- [x] SECURITY, CONTRIBUTING(DCO), CODE_OF_CONDUCT, TRADEMARKS, CITATION.cff
- [x] PyPI 메타데이터와 Trusted Publishing 릴리스 워크플로, `twine check --strict` 통과
- [x] git 기록 비밀값 스캔
- [x] PyPI 이름 5개 비어 있음 확인 (2026-12-18)
- [x] 저작자 `myeongjin.ji`, 상표 검색 (KIPRIS·USPTO), 이름을 Mosa에서 Cellenv로 변경 (2026-12-19)
- [x] GitHub 저장소 이름 `SVAbel/cellenv`
- [x] CI/CD (PyPI·GitHub Release·GHCR·Hugging Face 자동 배포), Hugging Face 카드·Space·데이터셋 (`hf/`)
- [ ] Hugging Face 조직 `cellenv`, PyPI pending publisher, public 전환, `v0.1.0` 태그 ([docs/release/publishing.md](docs/release/publishing.md))
- [ ] 소속 기관 권리 귀속, 특허 출원 여부, Cortical Labs 서면 확인

**의료기기가 아니다.** 기관 윤리 승인, 장비 회사의 한도, 연구자의 판단을 대체하지 않는다. `examples/policies`의 수치는
형식 예시이며 검증된 안전 기준이 아니다.

## 패키지 개요 (프로토타입 v3)

| 패키지 | 내용 | 의존성 | 라이선스 |
| --- | --- | --- | --- |
| `cellenv-envelope/` | **안전 범위 핵심 축.** 정책 명세(`cellenv-envelope/1`), Guard(허용/거부와 사유 코드), 정책 교집합, 건강 점수 연동 축소, 배양체별 일일 누적 전하, 해시 체인·HMAC 감사 기록, CLI | 표준 라이브러리만 | Apache-2.0 |
| `cellenv/` | 템플릿, Device/Backend 인터페이스, 자체 시뮬레이터(`sim`), 로컬 큐, 결과 형식(`cellenv-result/1`), CLI. 안전 검사는 cellenv-envelope로 제출 시(preflight)와 자극 시(admit) 두 번 | cellenv-envelope, pydantic, numpy | Apache-2.0 |
| `cellenv-protocol/` | 에이전트 프로토콜 v1 메시지와 장비 에이전트 런타임 (나가는 WebSocket, 자체 판정, 결과 outbox 재전송, 리스 만료 시 자체 정지) | cellenv, websockets | Apache-2.0 |
| `agents/cellenv-agent-cl/` | 기기의 `cl` API로 Device 구현과 `cellenv-agent-cl`. cl-sdk는 선택 설치(`[cl-sim]`)만 | cellenv, cellenv-protocol | 자체 코드 Apache-2.0, NOTICE 참고 |

## 확인한 것 (2026-12-17)

- cellenv-envelope: 테스트 8개 통과 (사유 코드, 정책 교집합·직렬화·digest, 속도·실행 예산, 재시작 후에도 유지되는 배양체 일일 예산, 건강 점수 축소·중단, 부작용 없는 preflight, 감사 기록 변조·삭제·잘못된 키 탐지).
- cellenv: 테스트 8개 통과. 연구실 정책으로 제출 단계 거절, 같은 배양체의 두 번째 작업이 일일 예산으로 거절, 결과 폴더의 `audit.jsonl` 체인 검증과 `manifest.json`의 `safety` 항목 확인.
- cellenv-cl: cl-sdk 1.0.1 시뮬레이터에서 테스트 2개 통과.
- 실기기(CL1)에서는 실행하지 않았다. `examples/policies/lab-policy.example.json`의 수치는 형식 예시이며 검증된 안전 기준이 아니다.

## 실행

```bash
# 서버에 붙어서 (콘솔과 같은 API)
cellenv login http://127.0.0.1:8700
cellenv check stim_response -p '{"channels":[7,27],"amplitude_ua":3}'    # 제출 전 판정과 수정 제안
cellenv submit stim_response -p '{"channels":[27,28]}' --device sim-01 --wait
cellenv jobs

# 서버 없이 로컬에서
pip install -e packages/cellenv-envelope -e packages/cellenv-core
cellenv-envelope show examples/policies/lab-policy.example.json --health 0.6   # 건강 0.6일 때 실제 적용 범위
cellenv doctor                                                                # 설치 점검
cellenv run stim_response -P 'channels=[27,28]' -P trials=20 --seed 1
cellenv run stim_response -P 'channels=[0,1]' --policy examples/policies/lab-policy.example.json   # 제출 단계 거절
cellenv runs                                                                  # 로컬 실행 목록
cellenv show <job id>                                                         # 결과, 안전 요약, 감사 체인
cellenv run my_protocol -t my_protocol.py                                     # 내 템플릿 (cellenv.templates entry point도 가능)

# CL 어댑터: CL1에서는 기기 내장 cl 사용, PC에서는 시뮬레이터 선택 설치
pip install -e "agents/cellenv-agent-cl[cl-sim]"
CL_SDK_ACCELERATED_TIME=1 CL_SDK_VISUALISATION=0 cellenv run stim_response -p '{"channels":[27,28],"trials":10}' --backend cl
```

Apache-2.0. 라이선스 판단은 법률 자문이 아니다. 남은 확인 항목은 docs/release/open-source.md.
