# 기여 안내

[English](CONTRIBUTING.md) | [한국어](CONTRIBUTING.ko.md)

도와주셔서 고맙습니다. 버그 제보, 새 템플릿, 장비 어댑터, 문서, 번역 모두 환영합니다.
질문과 아이디어는 [Discussions](https://github.com/SVAbel/cellenv/discussions)나 이슈에 남겨 주세요.

## 준비

[uv](https://docs.astral.sh/uv/), Python 3.11 이상, 콘솔을 위한 Node 24가 필요합니다.

```bash
git clone https://github.com/SVAbel/cellenv && cd cellenv
make setup         # uv sync + npm install
make verify        # 모든 풀 리퀘스트가 통과해야 하는 검사 (docs/vnv.md)
```

| 명령 | 하는 일 |
|---|---|
| `make test` | Python 테스트와 콘솔 타입 검사 |
| `make lint` | ruff |
| `make examples` | `examples/` 전체 실행 |
| `make e2e` | 내장 시뮬레이터에서 `stim_response`를 돌리고 감사 체인 검증 |
| `make e2e-cl` | 같은 템플릿을 CL 어댑터로 Cortical Labs cl-sdk 시뮬레이터에서 실행 (선택 설치) |
| `make dist-smoke` | wheel을 빌드해 새 venv에 설치하고 빠른 시작, 예제, 서버까지 실행 |
| `make server` / `make console` | :8700의 API와 :5173의 콘솔 개발 서버 (터미널 두 개) |
| `make agent TOKEN=...` | 시뮬레이터 장비 에이전트 (`cellenv-server device add <이름>`이 출력한 토큰) |
| `make start` | 콘솔을 빌드하고 설치한 것처럼 :8700에서 API와 콘솔 제공 |
| `make image` / `make up` | 컨테이너 이미지와 compose 실행 |
| `make proto` | 코드에서 `proto/v1` 다시 생성 |
| `make versions` | 모든 패키지 버전이 같은지 확인 |

## 커밋 서명 (DCO)

CLA 대신 [Developer Certificate of Origin 1.1](https://developercertificate.org/)을 씁니다. 모든 커밋에 `Signed-off-by` 줄이
있어야 하고(`git commit -s`), 풀 리퀘스트마다 검사합니다. 서명하면 그 변경을 Apache License 2.0으로 제출할 권리가 있다고
확인하는 것입니다. AI 도구로 작성한 코드도 같으며, 책임은 제출한 사람에게 있습니다.

## 변경에 포함할 것

- 새 동작에 대한 테스트. 요구사항을 구현했다면 `docs/vnv.md` 추적표에 한 줄.
- 안전 관련 변경(`cellenv-envelope`, Guard, 정책 겹침, 감사 체인)은 변경 없이는 실패하는 테스트와 승인 2개 ([GOVERNANCE.ko.md](GOVERNANCE.ko.md)).
- `proto/v1` 변경은 `scripts/gen_proto.py`로 하고 `make proto-check`가 통과해야 합니다.
- 새 의존성은 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)의 정책을 따르고 그 파일을 갱신합니다.
- 장비 회사 코드: 회사 SDK(cl-sdk 포함)의 코드, 문서, 예제를 복사하지 마세요. 공개 API만 보고 작성합니다.
  `make license`가 `cl`을 CL 어댑터에서만 import하는지 검사합니다.
- 사용자가 알아챌 변경이면 [CHANGELOG.md](CHANGELOG.md)의 `[Unreleased]` 아래 한 줄.

새 실험과 장비는 [docs/writing-templates.md](docs/writing-templates.md)와 [docs/writing-backends.md](docs/writing-backends.md)를
보세요. 템플릿과 백엔드는 별도 패키지에서 entry point로 등록할 수 있어서 이 저장소에 병합하지 않아도 됩니다.

## 풀 리퀘스트

- 풀 리퀘스트 하나에 주제 하나. 커밋 제목은 `<영역>: <요약>`, 예를 들어 `envelope: name the layer in RATE`.
- 문서는 한국어나 영어 모두 좋습니다. README는 두 언어를 함께 맞춰 주세요.

참여하는 모든 사람은 [행동 강령](CODE_OF_CONDUCT.ko.md)을 따릅니다.
