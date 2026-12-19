# 공개·배포 절차 (v0.1.0)

자동화는 끝나 있다. 아래는 계정이 있어야 하는 일만, 하는 순서대로 적었다. 한 번만 하면 되고, 다음 릴리스부터는
"버전 올리기 → 태그" 두 단계다.

## 자동으로 도는 것

| 워크플로 | 언제 | 하는 일 |
| --- | --- | --- |
| `core-ci` | push, PR | lint, 테스트, 예제, e2e, proto, 버전 일치, wheel 설치 검증(Linux 3.11·3.14, macOS, Windows), 콘솔 빌드, 컨테이너 기동 |
| `agents-ci` | agents·packages 변경, 매주 | CL 어댑터를 cl-sdk 시뮬레이터로 |
| `license-check` | push, PR, 매주 | `cl` import 경계, 런타임 의존성 라이선스 허용 목록 |
| `codeql` | push, PR, 매주 | Python, TypeScript, Actions 정적 분석 |
| `dco` | PR | 모든 커밋에 `Signed-off-by` |
| `release` | 태그 `v*` | 버전=태그 확인 → `make verify` → 빌드 → `twine check` → 배포 파일로 설치 검증 → PyPI → GitHub Release(CHANGELOG 본문, 배포 파일 첨부) → GHCR 이미지 → Hugging Face |
| `release` (수동 실행) | Actions 탭 | 같은 빌드를 TestPyPI에만 올림 (리허설) |
| `huggingface` | release 뒤, 수동 | 조직 카드, envelope-playground Space, sim-runs 데이터셋 |
| dependabot | 매달 | Actions, uv, npm 업데이트 PR (묶음) |

`cellenv-cl`은 저장소 변수 `PUBLISH_CL`이 `true`일 때만 PyPI와 이미지에 들어간다 (Cortical Labs 서면 확인 전까지 `false`).

## 1. GitHub (저장소 Settings)

1. GitHub Desktop으로 `main` push.
2. **Settings → Environments**: `pypi`(Required reviewers에 본인 추가, 릴리스마다 승인 버튼이 뜬다), `testpypi` 만들기.
3. **Settings → Secrets and variables → Actions**
   - Variables: `PUBLISH_CL` = `false`, (선택) `HF_ORG` = `cellenv`
   - Secrets: `HF_TOKEN` = Hugging Face의 write 토큰 (4절)
4. **Settings → Code security**: Private vulnerability reporting, Dependabot alerts, CodeQL(워크플로가 있으니 기본 설정은 끄기) 켜기.
5. **Settings → Branches → main 보호**: PR 필수, 리뷰 1명(혼자면 생략 가능), 필수 체크 `python`, `console`, `dist-smoke`, `cl-boundary`, `dependencies`, `dco`.
6. **Settings → Actions → General**: Workflow permissions는 기본(read)으로 두면 된다. 각 워크플로가 필요한 권한만 요청한다.

## 2. PyPI (Trusted Publishing, 토큰 저장 없음)

pypi.org → Account settings → Publishing → **Add a new pending publisher**를 패키지마다:

| 항목 | 값 |
| --- | --- |
| PyPI Project Name | `cellenv-envelope`, `cellenv`, `cellenv-protocol`, `cellenv-server` (확인 후 `cellenv-cl`) |
| Owner | `SVAbel` |
| Repository name | `cellenv` |
| Workflow name | `release.yml` |
| Environment name | `pypi` |

test.pypi.org에서도 같은 값으로, Environment만 `testpypi`. PyPI 계정에 2FA가 켜져 있어야 한다.

## 3. 리허설 (선택, 권장)

Actions → release → **Run workflow**. 끝나면 test.pypi.org에 4개가 올라가 있다. 확인:

```bash
uv venv /tmp/t && uv pip install --python /tmp/t -i https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ cellenv
/tmp/t/bin/cellenv doctor
```

## 4. Hugging Face

1. huggingface.co/organizations/new 에서 조직 `cellenv` 만들기 (지금 비어 있음).
2. Settings → Access Tokens → Fine-grained 토큰: `cellenv` 조직의 repo write 권한. GitHub `HF_TOKEN` secret에 넣는다.
3. 처음 업로드는 이 Mac에서도 된다 (저장된 토큰이 조직에 쓰기 권한이 있을 때):

```bash
make hf
uv run --with huggingface_hub python hf/publish.py --org cellenv
```

## 5. 저장소 공개 → 첫 릴리스

1. 남은 사람 확인: 소속 기관 권리 귀속, 커밋 작성자 이메일 공개 여부 ([open-source.md](open-source.md) 3·5절).
2. Settings → General → Danger Zone → **Change visibility → Public**.
3. 태그: GitHub 웹 Releases → Draft a new release → Choose a tag에 `v0.1.0` 입력 → **Create new tag on publish** → Publish.
   (또는 GitHub Desktop: History에서 커밋 우클릭 → Create Tag `v0.1.0` → Push.)
4. Actions의 release 실행에서 `pypi` 환경 승인.
5. 끝나면 확인: pypi.org/project/cellenv, GitHub Release 첨부 파일, huggingface.co/cellenv.
6. GHCR 이미지는 처음에 비공개로 만들어진다: 프로필 → Packages → `cellenv-server` → Package settings → Change visibility → Public.

## 다음 릴리스

```bash
python3 scripts/check_versions.py --set 0.2.0   # 5개 패키지, __version__, 콘솔
# CHANGELOG.md: [Unreleased] 아래 내용을 ## [0.2.0] 으로 옮기기, 패키지 간 >=0.1,<0.2 핀도 함께 올리기
make verify && git commit -am "Release 0.2.0" && (태그 v0.2.0)
```

`check_versions.py`는 패키지 간 핀이 새 버전을 막으면 실패하므로, 핀을 잊으면 release가 시작 전에 멈춘다.
