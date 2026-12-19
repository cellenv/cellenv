# 운영 규칙

[English](GOVERNANCE.md) | [한국어](GOVERNANCE.ko.md)

## 역할

| 역할 | 할 수 있는 일 | 되는 방법 |
|---|---|---|
| 기여자 | 이슈와 풀 리퀘스트 열기, 리뷰 | 누구나 |
| 커미터 | 풀 리퀘스트 승인과 병합, 이슈 분류 | 의미 있는 풀 리퀘스트가 5개 이상 병합된 뒤 메인테이너가 추천 |
| 메인테이너 | 릴리스, 로드맵 결정, 보안 신고 처리, 역할 부여 | 메인테이너들의 합의로 커미터 중에서 선정 |

지금은 창립자가 유일한 메인테이너입니다. 아래 결정 규칙은 메인테이너가 3명이 되면 그대로 적용하고, 그 전까지는 창립자가 모든 변경을 리뷰합니다.

## 결정

- 일반 풀 리퀘스트: 커미터 승인 1개.
- **안전 관련 변경** (라벨 `safety`): `cellenv-envelope`, Guard, 정책 겹침, 건강 단계, 예산, 감사 체인. 변경 없이는 실패하는 테스트와
  승인 2개(그중 1개는 메인테이너)가 필요합니다.
- **계약 변경** (라벨 `contract`): `proto/v1`, 결과 형식, 에이전트 프로토콜. 아래 버전 규칙을 따르고 메인테이너 승인이 필요합니다.
- 라이선스, 이 문서, 안전 리뷰 규칙의 변경: 7일 이상 공개 논의 후 모든 메인테이너의 합의.
- 메인테이너끼리 합의하지 못하면 다수결, 동수면 창립자가 결정합니다.

## 버전과 호환성

[유의적 버전(Semantic Versioning)](https://semver.org/)을 따릅니다. 다섯 패키지는 같은 버전 번호로 함께 릴리스합니다.
Python API 외에 아래도 공개 계약에 포함됩니다.

| 계약 | 위치 | 호환되지 않는 변경이란 |
|---|---|---|
| 정책 형식 `cellenv-envelope/1` | `proto/v1/envelope.schema.json` | 새 명세 버전(`cellenv-envelope/2`). `/1` 파일은 계속 읽힘 |
| 결과 패키지 `cellenv-result/1` | `proto/v1/result.schema.json` | 새 명세 버전. `/1`은 계속 읽힘 |
| 에이전트 프로토콜 v1 | `proto/v1/messages.md` | 연결할 때 협상하는 새 프로토콜 버전 |
| 템플릿 id와 버전 | `id@version` | 새 템플릿 버전. 옛 버전도 계속 실행 가능 |
| 거절 사유 코드 | `cellenv_envelope.decision.CODES` | 코드는 이름을 바꾸거나 다른 뜻으로 재사용하지 않음 |

| 변경 | 0.x 동안 | 1.0부터 |
|---|---|---|
| 버그 수정 | Patch | Patch |
| 지켜지지 않던 한도를 이제 지킴 (안전 수정) | Patch, 변경 기록의 "Safety"에 명시 | Patch, "Safety"에 명시 |
| 새 템플릿, 백엔드, 사유 코드 | Minor | Minor |
| 호환되지 않는 Python API 또는 계약 변경 | Minor | Major |

안전 수정으로 예전에 통과하던 작업이 거절될 수 있습니다. 이는 회귀로 보지 않습니다. 의심스러우면 막는 것이 의도된 동작입니다.

## 릴리스

- `vX.Y.Z` 태그를 push하면 `.github/workflows/release.yml`이 `make verify`, 빌드, wheel 설치 검사, PyPI(Trusted Publishing과 attestation),
  GitHub Release, 컨테이너 이미지, Hugging Face 배포를 차례로 실행합니다.
- 릴리스 노트는 [CHANGELOG.md](CHANGELOG.md)에서 가져옵니다. 단계별 안내는 [docs/release/publishing.md](docs/release/publishing.md)에 있습니다.

## 이름과 상표

프로젝트 이름과 로고는 메인테이너가 관리합니다. [TRADEMARKS.md](TRADEMARKS.md)를 보세요.
