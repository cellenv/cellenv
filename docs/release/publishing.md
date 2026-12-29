# 공개·배포 절차

자동화는 끝나 있다. 아래는 계정이 있어야 하는 일만, 하는 순서대로 적었다. 한 번만 하면 되고, 다음 릴리스부터는
"버전 올리기 → 태그" 두 단계다.

## 자동으로 도는 것

| 워크플로 | 언제 | 하는 일 |
| --- | --- | --- |
| `core-ci` | push, PR | lint, 테스트, 예제, e2e, proto, 버전 일치, wheel 설치 검증(Linux 3.11·3.14, macOS, Windows), 콘솔 빌드, 컨테이너 기동 |
| `license-check` | push, PR, 매주 | `cl` import 경계, 런타임 의존성 라이선스 허용 목록 |
| `codeql` | push, PR, 매주 | Python, TypeScript, Actions 정적 분석 |
| `dco` | PR | 모든 커밋에 `Signed-off-by` |
| `docs` | push, PR | MkDocs 빌드와 링크 |
| `release` | 태그 `v*` | 버전=태그 확인 → `make verify` → 빌드 → `twine check` → 배포 파일로 설치 검증 → PyPI → GitHub Release(CHANGELOG 본문, 배포 파일 첨부) → GHCR 이미지 → Hugging Face |
| `release` (수동 실행) | Actions 탭 | 같은 빌드를 TestPyPI에만 올림 (리허설) |
| `huggingface` | release 뒤, 수동 | 조직 카드, envelope-playground Space, 데이터셋 4개(sim-runs, sim-evoked, envelope-conformance, gateway-signing-conformance), 모델 sim-evoked-baseline |
| Zenodo (저장소 밖) | GitHub Release 발행 | 소스를 보관하고 그 버전의 DOI를 발급한다. 되돌릴 수 없고 시험용 릴리스에도 붙을 수 있다. 메타데이터는 CITATION.cff에서 읽는다. 대표 DOI는 `10.5281/zenodo.25771076` |
| dependabot | 매달 | Actions, uv, npm 업데이트 PR (묶음) |

장비 어댑터는 여기서 배포하지 않는다. 각 어댑터는 자기 저장소에서 자기 이름으로 릴리스한다.

## 1. GitHub (저장소 Settings)

1. GitHub Desktop으로 `main` push.
2. **Settings → Environments**: `pypi`(Required reviewers에 본인 추가, 릴리스마다 승인 버튼이 뜬다), `testpypi` 만들기.
3. **Settings → Secrets and variables → Actions**
   - Variables: (선택) `HF_ORG` = `cellenv`
   - Variables: `PUBLISH_DOCS` = `true`로 두면 `main` push마다 문서 사이트가 GitHub Pages에 올라간다.
     먼저 **Settings → Pages**에서 Source를 "GitHub Actions"로 지정할 것. 무료 플랜에서는 저장소가
     비공개여도 Pages 사이트는 공개되므로, 저장소를 public으로 바꿀 준비가 되기 전에는 설정하지 않는다.
     변수가 없으면 `docs` 워크플로는 사이트를 빌드만 하고 배포 단계는 건너뛴다.
   - Secrets: `HF_TOKEN` = Hugging Face의 write 토큰 (4절)
4. **Settings → Code security**: Private vulnerability reporting, Dependabot alerts, CodeQL(워크플로가 있으니 기본 설정은 끄기) 켜기.
   CodeQL 작업은 저장소가 public일 때만 실행된다. 비공개 상태에서는 결과 업로드에 GitHub Advanced Security가
   필요하므로 건너뛴다.
5. **Settings → Branches → main 보호**: PR 필수, 리뷰 1명(혼자면 생략 가능), 필수 체크 `python`, `console`, `dist-smoke`, `cl-boundary`, `dependencies`, `dco`.
6. **Settings → Actions → General**: Workflow permissions는 기본(read)으로 두면 된다. 각 워크플로가 필요한 권한만 요청한다.
7. **저장소 첫 화면 About(톱니바퀴)**: 아래를 붙여 넣는다.
   - Description: `Write a cultured-neuron experiment once, run it on a simulator or real hardware, and never let a pulse exceed the safety limits in force.`
   - Website: `https://huggingface.co/spaces/cellenv/envelope-playground`
   - Topics: `organoid-intelligence` `biocomputing` `neuroscience` `electrophysiology` `multi-electrode-array` `lab-automation` `safety` `audit-log` `python` `fastapi`
8. **Settings → General → Features**: Discussions 켜기 (CONTRIBUTING이 질문을 Discussions로 안내한다).
   **Social preview**: `docs/assets/social-preview.png` 업로드.
9. **Issues → Labels**: `safety`, `contract`, `adapter`, `template` 라벨 만들기 (릴리스 노트 분류와 GOVERNANCE 규칙이 쓴다. `bug`, `enhancement`는 기본으로 있다).

## 2. PyPI (Trusted Publishing, 토큰 저장 없음)

pypi.org → Account settings → Publishing → **Add a new pending publisher**를 패키지마다:

| 항목 | 값 |
| --- | --- |
| PyPI Project Name | `cellenv-envelope`, `cellenv`, `cellenv-protocol`, `cellenv-server` |
| Owner | `cellenv` |
| Repository name | `cellenv` |
| Workflow name | `release.yml` |
| Environment name | `pypi` |

test.pypi.org에서도 같은 값으로, Environment만 `testpypi`. PyPI 계정에 2FA가 켜져 있어야 한다.

### 올릴 이름은 워크플로가 들고 있다

릴리스 워크플로는 **PyPI에 올릴 이름을 명시적으로 들고 있다**. `release.yml`의 `pypi` 잡 matrix가
그 목록이고, **이름 하나당 잡 하나**가 돈다. 목록에 없는 패키지는 빌드되어 GitHub Release에만 붙는다.

한 번에 다 올리지 않는 건 **Trusted Publishing 토큰이 프로젝트 단위로 범위가 잡히기 때문**이다. 두 프로젝트의
파일을 한 번에 올리면 토큰 하나로 검사되고, 범위 밖 프로젝트의 파일은 이렇게 거절된다.

```
Invalid API Token: OIDC scoped token is not valid for project 'cellenv'
HTTPError: 403 Forbidden from https://upload.pypi.org/legacy/
```

v0.1.0 두 번째 시도가 이것 때문에 실패했다. 이름마다 따로 올리면 **에러도 이름마다 따로 난다.** 어떤
publisher가 안 맞는지 그 이름으로 바로 보이고, 한 이름 때문에 다른 이름이 같이 죽지 않는다
(`fail-fast: false`).

| PyPI 이름 | matrix의 `project` |
| --- | --- |
| `cellenv-envelope` | `cellenv_envelope` |
| `cellenv` | `cellenv` |
| `cellenv-protocol` | `cellenv_protocol` |
| `cellenv-server` | `cellenv_server` |

이름을 추가할 때는 matrix의 `project`에 **배포 파일 접두어**로 적는다 (`-`가 아니라 `_`). 이름에 해당하는 휠이나 sdist가 없으면 그
단계에서 먼저 실패하니, 오타는 업로드 전에 걸린다.

`dist/`에는 배포물만 있는 게 아니다. SBOM도 같이 들어가고 그 이름이 프로젝트 이름으로 시작한다
(`cellenv-0.1.0-sbom.cdx.json`). PyPI는 휠과 sdist가 아닌 파일을 거절하므로 이 단계는 `.whl`과 `.tar.gz`만
고르고, 고른 것들을 `twine check --strict`로 한 번 더 확인한 뒤 업로드한다. v0.1.0 첫 시도가 이것 때문에
실패했다. 업로드는 한 건도 일어나지 않았다.

저장소 소유자가 바뀌면 pending publisher는 따라오지 않는다. Owner가 예전 소유자로 등록된 항목은 지우고 같은 값으로 다시 만든다. 이미 릴리스된 프로젝트라면 pending publisher가 아니라 프로젝트의 Settings → Publishing에서 기존 publisher를 바꾼다.

### pending publisher는 한 번에 하나만 건다

**아직 PyPI에 없는 이름이 여러 개면, 그 이름들을 한 릴리스에 같이 올리지 않는다.** pending publisher 네 개를
Owner, Repository, Workflow, Environment를 전부 같은 값으로 걸어 두면 PyPI가 어느 이름을 위한 토큰인지
가려내지 못한다. v0.1.0에서 실제로 그랬다. 네 잡이 같은 조건으로 돌았는데 `cellenv-envelope`와
`cellenv-protocol`만 올라가고 `cellenv`와 `cellenv-server`는 `OIDC scoped token is not valid for project`로
거절됐다.

그래서 **새 이름은 하나씩 만든다.**

1. 만들려는 이름 하나만 pending publisher로 남기고, 아직 없는 다른 이름의 pending publisher는 지운다
2. 릴리스를 돌린다 (실패한 잡만 다시 돌려도 된다). 그 이름의 프로젝트가 생긴다
3. 다음 이름을 pending publisher로 걸고 2를 되풀이한다

한 번 만들어진 프로젝트는 pending이 아니라 **그 프로젝트의 publisher**가 되므로 이 문제에서 빠진다. 그래서
이 절차는 이름을 처음 만들 때만 필요하고, 그다음부터는 네 패키지가 한 릴리스에 같이 올라간다.

패키지마다 GitHub Environment를 따로 두는 방법도 있다 (`pypi-cellenv` 식). 조건이 달라지니 PyPI가 구별할 수
있다. 다만 이미 만들어진 프로젝트의 publisher까지 전부 새 Environment로 고쳐야 하고, 승인자를 걸어 둔
Environment도 새로 만들어야 한다. 이 저장소는 이름을 더 늘릴 계획이 없으므로 (장비 어댑터는 각자의 저장소에서
릴리스한다) 하나씩 만드는 쪽을 쓴다.

### 403이 났을 때

| 메시지 | 뜻 | 할 일 |
| --- | --- | --- |
| `OIDC scoped token is not valid for project 'X'` | 그 이름에 맞는 publisher를 PyPI가 못 찾았다 | X의 Publishing 설정에서 Owner, Repository, Workflow (`release.yml`, 경로 아님), Environment (`pypi`)가 워크플로와 같은지 확인한다 |
| 같은 메시지인데 다른 이름은 성공했다 | 둘 다 아직 PyPI에 없는 이름이고, 등록 조건이 같아서 구별이 안 된다 | 위의 "pending publisher는 한 번에 하나만 건다"를 따른다 |
| 프로젝트가 이미 PyPI에 있다 | pending publisher는 **프로젝트를 만들 때 한 번만** 쓰인다 | 그 프로젝트의 Settings → Publishing에서 publisher를 등록한다 |

## 2-1. 컨테이너 이미지 (GHCR)

`image` 잡이 `ghcr.io/cellenv/cellenv-server`를 올린다. 토큰은 따로 없고 워크플로의 `GITHUB_TOKEN`을 쓴다
(`permissions: packages: write`).

**레이어는 올라갔는데 끝에서 `error from registry: denied`가 나면** 권한이 아니라 **패키지 쪽 연결** 문제다.
GHCR 패키지는 저장소에 연결되어 있고, 다른 저장소에서 만들어진 패키지는 이 저장소의 토큰을 받아 주지 않는다.

1. 조직 → **Packages**에 `cellenv-server`가 이미 있는지 본다
2. 있으면 그 패키지 → **Package settings** → **Manage Actions access** → `cellenv/cellenv`를 **Write**로 추가
3. 없으면 조직 → Settings → **Packages**에서 Actions가 패키지를 만들 수 있는지, 저장소 → Settings → Actions →
   General에서 Workflow permissions가 **Read and write**인지 본다

고친 뒤에는 **그 잡만 다시 돌리면 된다.** 이미지는 잡 안에서 다시 빌드하고, PyPI 업로드는 건드리지 않는다.

## 3. 리허설 (선택, 권장)

Actions → release → **Run workflow**. 끝나면 test.pypi.org에 `PYPI_PROJECTS`에 적힌 것들이 올라가 있다. 확인:

```bash
uv venv /tmp/t && uv pip install --python /tmp/t -i https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ cellenv
/tmp/t/bin/cellenv doctor
```

## 4. Hugging Face

조직 `cellenv`와 첫 업로드는 끝났다 (2026-12-19): [조직 카드](https://huggingface.co/cellenv),
[envelope-playground](https://huggingface.co/spaces/cellenv/envelope-playground), [sim-runs](https://huggingface.co/datasets/cellenv/sim-runs).

1. Settings → Access Tokens → Fine-grained 토큰: `cellenv` 조직의 repo write 권한. GitHub `HF_TOKEN` secret에 넣으면 릴리스마다 자동으로 갱신된다.
2. 손으로 다시 올릴 때 (이 Mac의 `hf auth login` 토큰이 `cellenv`에 쓰기 권한이 있어야 한다):

```bash
make hf
uv run --with huggingface_hub python hf/publish.py --org cellenv
uv run --with safetensors --with huggingface_hub python hf/check.py --live   # Hub의 파일이 방금 만든 것과 같은지
```

`make hf`는 데이터, 모델, 카드에 적힌 숫자까지 확인하고 하나라도 틀리면 멈춘다. CI도 PR마다 같은 검사를 한다.

## 5. 저장소 공개 → 첫 릴리스

1. 남은 사람 확인: 소속 기관 권리 귀속, 커밋 작성자 이메일 공개 여부.
2. Settings → General → Danger Zone → **Change visibility → Public**.
3. 태그: GitHub 웹 Releases → Draft a new release → Choose a tag에 `v0.1.0` 입력 → **Create new tag on publish** → Publish.
   (또는 GitHub Desktop: History에서 커밋 우클릭 → Create Tag `v0.1.0` → Push.)
4. Actions의 release 실행에서 `pypi` 환경 승인.
5. 끝나면 확인: pypi.org/project/cellenv, GitHub Release 첨부 파일, huggingface.co/cellenv.
6. GHCR 이미지는 처음에 비공개로 만들어진다: 프로필 → Packages → `cellenv-server` → Package settings → Change visibility → Public.

## 다음 릴리스

```bash
python3 scripts/check_versions.py --set 0.5.0   # 4개 패키지, __version__, 콘솔, CITATION.cff, codemeta.json (날짜는 오늘)
# 패키지 간 >=0.4,<0.5 핀도 함께 올리고 uv lock
# CHANGELOG.md: [Unreleased] 아래 내용을 ## [0.5.0] - 날짜 로 옮기고, 올리는 사람이 알아야 할 것을 먼저 적기
make verify && git commit -am "Release 0.5.0" && (태그 v0.5.0)
```

`check_versions.py`는 패키지 간 핀이 새 버전을 막으면 실패하므로, 핀을 잊으면 release가 시작 전에 멈춘다. CITATION.cff와 codemeta.json의
날짜가 CHANGELOG의 그 버전 날짜와 다를 때도 실패한다.
