# 오픈소스 공개 준비 (연구 트랙, cellenv)

점검일 2026-12-18. 법무 검토 수준의 세부 판단은 [legal-review.md](legal-review.md). 참고: slopdam (MIT, PyPI Trusted Publishing, Hugging Face 4개 저장소), ma-pmo (AGPL-3.0 + 상용 이중
라이선스, 상표 정책, Hugging Face 공개물 법적 검토 보고서). 이 문서는 사실 확인과 위험 분류이며 법률 자문이 아니다.
"법률 확인"으로 표시한 항목은 변호사나 상대 회사 확인이 필요하다.

## 1. 라이선스 결정: Apache-2.0 유지 (권장)

| 후보 | 장점 | 단점 | 판단 |
| --- | --- | --- | --- |
| **Apache-2.0** (현재) | 특허 허락과 특허 보복 조항(3조). 연구실·장비 회사·기업이 부담 없이 쓴다. NOTICE로 출처가 남는다. 제품(mosa-cloud)이 외부 기여까지 그대로 쓸 수 있다 | 누가 고쳐서 비공개 서비스로 써도 막을 수 없다 | **채택** |
| MIT (slopdam) | 가장 단순 | 특허 조항이 없다. 장비 제어·자극 알고리즘은 특허가 얽히기 쉬운 분야 | 비추천 |
| AGPL-3.0 + 상용 (ma-pmo) | 경쟁 호스팅 서비스를 견제, 상용 라이선스 수익 | 연구기관·장비 회사가 도입을 꺼린다. 이중 라이선스를 하려면 기여자에게 CLA(권리 양도·재허락)를 받아야 한다. DCO만으로는 외부 기여를 상용으로 재허락할 수 없다 | 비추천 |

이유: 이 저장소의 목적은 표준(템플릿, 안전 범위, 에이전트 프로토콜)을 퍼뜨리는 것이다. 수익은 호스팅 제품(mosa-cloud,
비공개)에서 낸다. 그래서 SDK는 넓게 쓰이는 쪽이 낫고, 경쟁 견제는 라이선스가 아니라 상표(이름)와 운영 품질로 한다.
ma-pmo처럼 AGPL로 바꾸려면 첫 외부 기여를 받기 전에 정해야 한다. 그 뒤에는 모든 기여자 동의가 필요하다.

기여 방식: CLA 대신 DCO(`git commit -s`). slopdam과 같다. Apache-2.0 5조에 따라 기여분도 Apache-2.0으로 들어온다.

## 2. 이번에 반영한 것

| 파일 | 내용 |
| --- | --- |
| `LICENSE` (루트와 패키지 5개) | Apache-2.0 전문. wheel의 `dist-info/licenses/`에 들어간다 (확인함) |
| `NOTICE` (루트와 패키지 5개) | 저작권 표시, Cortical Labs 코드 미포함, CL1 EULA 안내, 상표 안내 |
| `THIRD_PARTY_NOTICES.md` | 런타임 의존성 27개 라이선스, 콘솔 번들 npm 7개, cl-sdk(CC-BY-NC-4.0) 선택 설치, 새 의존성 허용 목록 |
| `web/console/dist/THIRD_PARTY_LICENSES.txt` | 압축된 콘솔 번들이 라이선스 주석을 지우므로 MIT 고지 의무를 이 파일로 지킨다. `make build`와 이미지 빌드가 만든다 |
| `TRADEMARKS.md` | 코드와 이름을 분리 (Apache-2.0 6조). 다른 회사 이름은 설명용으로만 |
| `SECURITY.md` | 비공개 신고 경로, 이 프로젝트의 위협 (정책 우회를 보안 문제로 취급) |
| `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` | DCO, 안전 관련 변경은 실패하는 테스트 필수, 벤더 코드 복사 금지 |
| `CITATION.cff` | 논문 인용 형식 (GitHub "Cite this repository") |
| 패키지별 `README.md`, pyproject 메타데이터 | PyPI 페이지 내용, `License-Expression: Apache-2.0`(PEP 639), URL, 분류자, 키워드 |
| `.github/workflows/release.yml` | 태그 `v*` → `make verify` → 빌드 → `twine check --strict` → PyPI Trusted Publishing (토큰 저장 없음) |
| `scripts/license_report.py`, `make license-report` | 런타임 의존성 라이선스를 허용 목록과 대조. `make verify`에 포함 |

로컬 확인: 10개 배포 파일(wheel 5, sdist 5) `twine check --strict` 통과, `make license-report` 통과.

## 3. 법적 검토

| 항목 | 확인 결과 | 위험 | 조치 |
| --- | --- | --- | --- |
| 자체 코드 | 전부 직접 작성. 외부 코드 복사 없음 | 낮음 | 없음 |
| 런타임 의존성 | MIT·BSD·Apache·PSF뿐. 카피레프트 없음 | 낮음 | 릴리스마다 `make license-report` |
| 콘솔 번들 (React 등) | MIT. 고지 파일 동봉 | 낮음 | 반영함 |
| **CL1 EULA** | 연구·교육 목적 한정, 역공학 금지 ([EULA 초안 페이지](https://odoo.corticallabs.com/end-user-licence-agreement), 최신 여부 미확인). 어댑터는 기기의 공개 `cl` API만 호출하고 Cortical Labs 코드를 담지 않는다 | 중간 | **법률 확인 1**: 공개 API 어댑터를 오픈소스로 배포해도 되는지 Cortical Labs에 서면 확인. 회신 전에는 `cellenv-cl`만 PyPI 공개를 미룰 수 있다 |
| **cl-sdk (CC-BY-NC-4.0 포함)** | 선택 설치(`[cl-sim]`)로만, 재배포하지 않음. CI에서 쓰는 것은 비상업 연구 목적 | 낮음 (연구) / 높음 (상업) | 제품(mosa-cloud) 서버·에이전트에 절대 넣지 않는다. 문서에 표시함 |
| 이름 "Cellenv" | 2026-12-18에 "Mosa"에서 바꿈 (한국 9·42류 등록상표 "mosa"와 충돌 가능성). 중간 후보 "Neurogate"는 같은 이름의 오픈소스·회사가 있어 버림. "cellenv"는 KIPRIS·USPTO 0건, PyPI·npm·GitHub·Hugging Face·주요 도메인 모두 비어 있음. 자세히는 [legal-review.md](legal-review.md) 1절 | 낮음 | 변리사 확인 후 9·42류 출원, 계정·도메인 선점 |
| 안전·의료 | Apache-2.0 7·8조로 보증·책임 없음. "의료기기 아님, 기관 윤리 승인·장비사 한도를 대체하지 않음"을 README에 명시 | 중간 | 반영함 |
| 저작권자 표기 | `myeongjin.ji` (ma-pmo와 같은 방식)로 정함. 소속 기관 규정상 권리 귀속 확인 필요 | 중간 | [legal-review.md](legal-review.md) 2절 |
| git 기록 | 비밀값·토큰·로컬 경로 0건 (스캔). 커밋 작성자 이메일 1개가 공개된다 | 낮음 | 공개해도 되는 이메일인지 확인 |
| 수출 통제 | 소프트웨어는 공개 소스라 일반적으로 대상 아님 (확인 안 함) | 낮음 | 필요 시 확인 |

## 4. 배포 채널

### PyPI

| 패키지 | 이름 상태 (2026-12-18) | 공개 순서 |
| --- | --- | --- |
| cellenv-envelope | 비어 있음 | 1 |
| cellenv | 비어 있음 | 2 |
| cellenv-protocol | 비어 있음 | 3 |
| cellenv-server | 비어 있음 | 4 |
| cellenv-cl | 비어 있음 | 5 (Cortical Labs 확인 후) |

절차: pypi.org에서 5개 이름에 pending publisher 등록 (owner SVAbel, repo cellenv, workflow release.yml, environment pypi)
→ GitHub에 `pypi` environment 만들고 승인자 지정 → `v0.1.0` 태그. 이름 선점이 걱정되면 저장소 공개 전에 pending
publisher부터 등록한다 (등록 자체로 이름이 예약되지는 않으므로 첫 업로드까지가 실제 확보).

### Hugging Face

지금 올릴 모델·데이터는 없다. 조직은 `cellenv`(비어 있음)를 쓰는 안. 이전 이름으로 만든 `mosa-sdk` 조직은 정리 대상.

| 저장소 (안) | 종류 | 내용 | 라이선스 | 시점 |
| --- | --- | --- | --- | --- |
| `cellenv/README` | Space (static) | 조직 카드 | Apache-2.0 | 공개와 함께 |
| `cellenv/sim-runs` | Dataset | 내장 시뮬레이터로 만든 템플릿 실행 결과(결정적 생성, 실물 데이터 아님) | CC-BY-4.0 | v0.2 |
| `cellenv/envelope-playground` | Space (static) | 정책 JSON을 넣으면 허용/거부와 사유를 보여 주는 페이지 | Apache-2.0 | v0.2 |
| `cellenv/cl1-recordings` | Dataset | 실제 CL1 기록 | 아래 조건 | 조건 충족 후 |

실제 배양체 기록 공개 조건 (법률 확인 3):
- Cortical Labs EULA·클라우드 약관이 측정 데이터 공개를 허용하는지.
- 세포주 공급 계약(iPSC 기증자 동의 범위)이 데이터 공개·상업 이용을 허용하는지.
- 국내에서 실험한 경우 생명윤리법상 인체유래물연구로 기관생명윤리위원회(IRB) 승인 범위에 데이터 공개가 들어 있는지.
- 카드에 배양체 ID(가명), DIV, 자극 이력, 소프트웨어 버전(이미 provenance로 기록), 윤리 승인 번호를 적는다.

### GitHub

- 저장소 공개 전: Settings에서 Private vulnerability reporting 켜기, `main` 보호(리뷰 1명, `make verify` 필수), DCO 앱 설치.
- 공개 위치: 지금 개인 계정 `SVAbel`. GitHub 조직 `cellenv`(비어 있음)로 옮길지 결정 필요. 옮기면 PyPI publisher의 owner도 바꾼다.

## 5. 공개 순서

계정이 필요한 단계별 클릭 순서는 [publishing.md](publishing.md). 상태 (2026-12-19):

| 단계 | 상태 |
| --- | --- |
| 이름 cellenv, 저작자 `myeongjin.ji`, GitHub 저장소 이름 `SVAbel/cellenv` | 끝 |
| 라이선스 파일, 제3자 고지(Hugging Face·Pyodide 포함), `make license-report` | 끝, CI 매주 재확인 |
| CI/CD: 테스트·설치 검증·CodeQL·DCO·dependabot, 릴리스(PyPI Trusted Publishing, GitHub Release, GHCR 이미지, Hugging Face) | 끝 (actionlint 통과, 로컬에서 verify·dist-smoke·컨테이너 확인) |
| Hugging Face 조직 카드, envelope-playground Space, sim-runs 데이터셋 | 만들어 둠 (`hf/`), 조직 `cellenv` 생성 후 업로드 |
| `cellenv-cl` 공개 | 보류: 저장소 변수 `PUBLISH_CL=true`로 켬 (Cortical Labs 서면 확인 후) |
| (사람) 소속 기관 권리 귀속, 특허 출원 여부, 커밋 이메일 공개 여부 | 남음 |
| (사람) GitHub environments·secret, PyPI pending publisher, HF 조직·토큰, public 전환, `v0.1.0` 태그 | 남음, publishing.md 1~5절 |
