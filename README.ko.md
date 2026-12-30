<p align="center">
  <img src="docs/assets/logo.png" alt="Cellenv 로고: 보호 링 안의 배양 접시와 전극 격자" width="120">
</p>

<h1 align="center">Cellenv</h1>

<p align="center"><i>배양 신경세포 실험을 한 번 작성해 시뮬레이터와 실기기에서 그대로 돌리고,<br>어떤 펄스도 적용 중인 안전 한도를 넘지 않게 합니다.</i></p>

<p align="center"><a href="README.md">English</a> | <b>한국어</b></p>

<p align="center">
  <a href="https://github.com/cellenv/cellenv/actions/workflows/core-ci.yml"><img src="https://github.com/cellenv/cellenv/actions/workflows/core-ci.yml/badge.svg" alt="CI"></a>
  <a href="https://pypi.org/project/cellenv/"><img src="https://img.shields.io/pypi/v/cellenv.svg" alt="PyPI"></a>
  <a href="https://pypi.org/project/cellenv/"><img src="https://img.shields.io/pypi/pyversions/cellenv.svg" alt="Python versions"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue.svg" alt="License: Apache-2.0"></a>
  <a href="https://doi.org/10.5281/zenodo.25771076"><img src="https://zenodo.org/badge/DOI/10.5281/zenodo.25771076.svg" alt="DOI: 10.5281/zenodo.25771076"></a>
  <a href="https://huggingface.co/spaces/cellenv/envelope-playground"><img src="https://img.shields.io/badge/%F0%9F%A4%97%20Space-envelope%20playground-yellow.svg" alt="Hugging Face Space"></a>
  <a href="https://huggingface.co/datasets/cellenv/sim-runs"><img src="https://img.shields.io/badge/%F0%9F%A4%97%20Dataset-sim--runs-yellow.svg" alt="Hugging Face dataset"></a>
</p>

<p align="center">
  <a href="https://cellenv.github.io/cellenv/">문서 사이트</a> ·
  <a href="docs/getting-started.md">시작하기</a> ·
  <a href="docs/concepts.md">개념</a> ·
  <a href="docs/cli.md">CLI</a> ·
  <a href="docs/safety-envelope.md">안전 범위</a> ·
  <a href="examples/">예제</a> ·
  <a href="ROADMAP.md">로드맵</a>
</p>

Cellenv는 다전극 어레이(MEA) 위에서 자라는 살아 있는 신경 배양체 실험(오가노이드 지능, 바이오컴퓨팅, 체외 전기생리)을 위한
오픈소스 SDK이자 연구실 서버입니다.

- **템플릿.** 실험은 타입이 있는 파라미터 모델을 가진, 버전이 붙은 Python 클래스입니다. 같은 템플릿이 내장 시뮬레이터,
  백엔드만 있으면 어떤 장비에서도 돌아갑니다. 백엔드는 수십 줄이면 됩니다(`cellenv init backend`).
  이 저장소에는 어떤 벤더의 코드도 없고, 의존성에도 없습니다.
- **안전 범위(safety envelope), 공개 규격.** 연구실, 프로젝트, 템플릿 정책이 겹쳐 쌓이고(가장 엄격한 한도가 이깁니다),
  배양체 건강 점수가 떨어지면 범위가 좁아집니다. 모든 펄스는 작업을 제출할 때와 장비를 건드리기 직전에 두 번 검사되고,
  거절에는 사유 코드가 붙습니다. [`cellenv-envelope/1`](spec/cellenv-envelope-1/SPEC.md)은 패키지로만 두지 않고
  규격으로 적었고, [적합성 테스트](packages/cellenv-envelope/src/cellenv_envelope/conformance) 54건이 따라옵니다. 다른 언어로 구현해도
  같은 테스트로 검증할 수 있습니다: `cellenv-envelope conformance`.
- **채널 번호가 아니라 필름으로.** 어떤 전극을 쓸지를 채널 번호 대신 마이크로미터 단위의 구멍 판으로 적을 수 있습니다.
  실행할 장비의 배열 위에 판을 놓으면 구멍 아래의 전극이 그 구멍의 채널이 되고, 어긋난 거리가 함께 기록됩니다. 번호가
  다르게 매겨졌거나 간격이 다른 배열에서도 같은 계획이 돌아가고, 사전등록한 연구도 번호 대신 배치를 고정할 수 있습니다.
- **출처 기록.** 실행마다 manifest, 파라미터, 실제로 적용된 정책, 허용·거절된 모든 펄스의 해시 체인 감사 기록,
  그리고 그 실행을 수행한 소프트웨어까지 담긴 결과 패키지를 남깁니다. `cellenv env --against <run>`은 그 뒤로
  어떤 패키지가 어떻게 바뀌었는지를 알려 줍니다.
- **연구실 서버와 콘솔.** `cellenv-server`가 여러 장비와 사람의 작업을 대기열로 관리하고, 역할과 정책 승인을 제공합니다.
  웹 콘솔에서는 배양체가 지금까지 받은 자극 위에 다음 실험을 올려 보며 작성합니다.
  장비 에이전트가 서버로 나가는 연결을 맺기 때문에 장비 쪽에 열린 포트가 필요 없습니다.

> **이 프로젝트는 무엇이고, 무엇이 아닌가.** Cellenv는 독립적으로 개발한 연구·소프트웨어 프로젝트이며,
> 시뮬레이터에서만 검증했습니다. 실제 하드웨어와의 호환성, 정확성, 신뢰성, 생물학적 안전성은 확인되지
> 않았습니다. 임상적 사용이나 질병의 진단·치료·예방을 목적으로 하지 않습니다. `examples/`의 정책 수치는
> 형식 예시이며 검증된 안전 기준이 아니고, envelope은 소속 기관의 윤리 승인이나 장비 회사의 자체 한도,
> 연구자의 판단을 대신하지 않습니다. 하드웨어나 생물학적 시료와 함께 쓰기 전에
> [DISCLAIMER.ko.md](DISCLAIMER.ko.md)를 읽어 주세요.

## 스크린샷

모든 이미지는 실제 출력입니다. 터미널과 플레이그라운드 그림은 `scripts/docs/screenshots.py`로, 아래 콘솔 그림은
`scripts/docs/console_shots.mjs`로 다시 만듭니다.

| 시뮬레이터에서 실험 실행 | 실행 전에 거절 |
|---|---|
| ![cellenv run stim_response가 요약을 출력하고, cellenv show가 템플릿, 장비, 정책 digest, 전하량, 감사 체인을 보여 줌](docs/assets/quickstart.png) | ![범위를 벗어난 진폭과 모르는 파라미터는 필드 이름과 함께 거절되고, 차단된 채널과 건강 점수로 줄어든 진폭 한도는 사유 코드와 함께 거절됨](docs/assets/safety.png) |
| **템플릿 목록과 설치 점검** | **브라우저에서 안전 범위 체험** |
| ![cellenv templates가 activity_clamp, baseline, reservoir_features, stim_response, validation을 보여 주고 cellenv doctor가 Python, 패키지, 백엔드, 시뮬레이터를 점검](docs/assets/templates.png) | [![Hugging Face의 envelope playground: 정책 세 겹, 자극 계획, 검사마다 한도를 정한 계층, 해시 체인](docs/assets/playground.png)](https://huggingface.co/spaces/cellenv/envelope-playground)<br>[huggingface.co/spaces/cellenv/envelope-playground](https://huggingface.co/spaces/cellenv/envelope-playground): 정책을 쌓고 자극을 계획하고 감사 기록을 변조해 보는 것까지 브라우저 안에서 |

## 빠른 시작 (시뮬레이터, 약 1분)

> **`v0.1.0`부터 네 패키지 모두 PyPI에 있습니다.** `cellenv-envelope`, `cellenv`, `cellenv-protocol`,
> `cellenv-server`입니다. Cellenv 자체를 고칠 때는 체크아웃에서 쓰세요.
> `git clone https://github.com/cellenv/cellenv && cd cellenv && uv sync --all-packages` 후 명령 앞에
> `uv run`을 붙이면 됩니다.

```bash
pip install cellenv          # Python 3.11 이상
cellenv doctor               # Python, 시뮬레이터, 설치된 템플릿 점검
cellenv templates
cellenv run stim_response -P 'channels=[27,28]' -P trials=20 --seed 1
cellenv show <위에 출력된 작업 id>    # 결과, 안전 요약, 감사 체인
```

대괄호가 들어간 값(`'channels=[27,28]'`)은 셸이 그대로 넘기도록 따옴표로 감싸 주세요. `-P key=value`는 `value`를 가능하면
JSON으로 읽고, `-p '{"channels": [27, 28]}'`나 `-p @params.json`은 객체 전체를 받습니다.

이번에는 채널 0을 막는 연구실 정책을 걸고, 아무것도 실행되기 전에 작업이 거절되는 것을 확인해 보세요.

```bash
curl -O https://raw.githubusercontent.com/cellenv/cellenv/main/examples/policies/lab-policy.example.json
cellenv run stim_response -P 'channels=[0,1]' --policy lab-policy.example.json
# rejected before running: SAFETY_ENVELOPE: CHANNELS: ... channels blocked by policy ...: [0]
```

## Python에서

```python
from cellenv import LocalRunner, load_backend
from cellenv.templates import get

runner = LocalRunner(load_backend("sim"), out_root="cellenv-runs", device_options={"seed": 1})
job = runner.submit(get("stim_response"), channels=[27, 28], trials=10)   # QUEUED, 또는 사유와 함께 REJECTED
job = runner.run_all()[0]
print(job.state, job.summary["response_probability"], job.output_dir)
```

직접 만드는 실험은 작은 클래스 하나입니다. `cellenv init template burst-protocol`을 실행하면 바로 설치되고 테스트까지
통과하는 패키지가 만들어집니다. [템플릿 작성](docs/writing-templates.md)과
[examples/02_custom_template.py](examples/02_custom_template.py)도 참고하세요.

```python
from cellenv import Pulse, Template, TemplateConfig

class Config(TemplateConfig):
    channels: list[int]
    pulses: int = 10

class Burst(Template[Config]):
    """자극한 뒤 다음 50 ms 동안의 스파이크를 센다."""
    id = "burst"
    Config = Config

    def run(self, ctx):
        counts = []
        for _ in range(ctx.config.pulses):
            ctx.stim(ctx.config.channels, Pulse(width_us=200, amplitude_ua=1.0))   # 안전 범위가 검사
            counts.append(int(ctx.observe(0.05).counts.sum()))
            ctx.observe(0.5)
        return {"spikes": counts}
```

```bash
cellenv run burst -t burst.py -P 'channels=[5]'
```

## 연구실 서버와 콘솔

```bash
pip install cellenv-server                   # 체크아웃에서는 `uv run cellenv-server`
cellenv-server                               # http://127.0.0.1:8700 에 API와 콘솔, 시뮬레이터 sim-01 포함
cellenv login http://127.0.0.1:8700
cellenv check stim_response -P 'channels=[27,28]' -P amplitude_ua=3    # 모든 검사, 한도를 정한 계층, 고치는 방법
cellenv submit stim_response -P 'channels=[27,28]' --device sim-01 --wait
```

**콘솔은 연구실의 평면도대로 놓여 있습니다.** 첫 화면이 평면도입니다. 연구와 용어를 등록하는 서재, 실행을 작성하는
준비실, 반드시 지나야 하는 안전 통로, 대기열과 실행이 돌아가는 배양기, 그리고 실행이 남는 보관실입니다. 작업대에서도
실행이 같은 다섯 방을 지나므로, 어디까지 왔고 무엇이 남았는지가 두 화면에서 같은 뜻입니다.

![Cellenv 콘솔 평면도: 위쪽 띠에 다섯 방이 놓이고 지금 도는 실행은 없으며, 아래에 템플릿이 놓인 준비실, 현재 한도가 적힌 안전 통로, 배양체와 장비가 있는 배양기, 실행마다 막대가 선 보관실](docs/assets/console-plan.png)

**작업대**에서 실험을 작성합니다. 실험을 받을 배양체의 이력이 먼저 보이고, 그 위에 다음 실험을 올립니다.

- **배양체 자극 이력.** 하루가 기둥 하나이고, 기둥의 높이가 그날의 전하 한도입니다. 안의 블록은 실행, 빗금 블록은 도중에
  끝난 실행, 주황 블록은 작성 중인 실험입니다. 건강 점수가 떨어지면 한도도 함께 낮아집니다.
- **자극 값과 허용 범위.** 펄스 폭과 진폭을 두 축으로 한 그래프입니다. 장비·연구실·프로젝트·템플릿 한도, 건강 점수, 오늘 남은 전하가 모두 허용하는
  범위가 파란 영역입니다. 점을 끌어 값을 고르고, 영역을 벗어나면 어떤 한도를 넘었는지와 가장 가까운 허용 값을 알려 줍니다.
  회색 점은 이전 실행입니다.
- **안전 패널.** 서버가 실제로 검사한 결과입니다. 모든 검사와 한도를 정한 계층, 고치는 방법이 나옵니다.
- **실행 중.** 창이 끝날 때마다 바로 보고됩니다. 채널별 스파이크 수와 왕복에 걸린 시간을 하나의 시계 위에 같이 그리므로,
  닫힌 루프가 밀리고 있으면 실행이 끝나기 전에 보입니다.

![Cellenv 작업대: 아흐레 동안의 배양체 이력이 기둥으로, 그 안에 실행이 블록으로, 오늘 작성 중인 실험이 주황색으로 보이고, 아래에 펄스 폭과 진폭의 허용 영역과 점, 오른쪽에 모든 검사를 나열한 안전 패널](docs/assets/console-workbench.png)

<sub>시뮬레이터 데이터입니다. 내장 시뮬레이터에서 실제로 실행했고, 시계만 하루씩 되돌려 만들었습니다
(`scripts/docs/demo_lab.py`). 살아 있는 배양체는 쓰지 않았습니다.</sub>

**필름**은 채널 번호를 적지 않고 어떤 전극을 쓸지 말하는 방법입니다. 구멍이 뚫린 한 장의 판이고, 구멍마다 무엇을 채우는지,
자극인지 관찰인지, 어디에 있는지를 마이크로미터로 적습니다. 실행할 장비의 배열 위에 그 판을 놓으면 구멍 아래의 전극이 그
구멍의 채널이 되고, 구멍과 전극 사이의 거리가 함께 기록됩니다. 채널 번호가 다르게 매겨졌거나 간격이 다른 배열에서도 같은
필름은 같은 실험입니다. 연구도 채널 번호 대신 필름을 등록할 수 있고, 그 아래의 실행은 필름을 놓을 자리만 정합니다.
필름 전체를 옮기거나 돌리는 것은 이탈이 아니지만, 구멍 하나만 옮기는 것은 이탈입니다.

![필름판: 8x8 배열 위에 구멍 네 개가 놓여 있고 둘은 자극, 둘은 관찰이며, 눈금은 200 µm 간격에 250 µm를 가리키고, 필름을 옮기고 돌리는 버튼과 구멍마다 앉은 전극과 어긋난 거리가 적힌 표](docs/assets/console-film.png)

**실행이 무엇을 했는지**는 그 실행을 적은 말 그대로 읽습니다. 필름으로 실행했다면 구멍마다 어느 전극에 앉았고 얼마나
어긋났는지를, 바로 앞 실행에서 같은 구멍이 앉았던 전극과 나란히 보여 줍니다. 같은 필름이라도 배열이 다르거나 필름을 다른
자리에 놓으면 채널이 달라지고, 둘 다 틀린 것이 아닙니다. 채널 조합을 적고, 옮겨 앉은 구멍의 이름을 짚어 줍니다.

![결과의 필름 기록: 구멍 네 개와 각각이 채우는 값과 용도, 이번 실행의 채널과 이전 실행의 채널, 그 조합, 그리고 다른 전극에 앉은 구멍을 짚는 안내](docs/assets/console-film-result.png)

**공유·내보내기**는 실행 결과를 연구실 밖으로 내보내는 화면입니다. 실행을 문장으로 설명하고, 문장 속 숫자를 누르면 그 숫자를
센 감사 기록이 나옵니다. 내려받기 전에 파일과 숫자가 기록과 맞는지, 라이선스처럼 아직 아무도 적지 않은 것이 무엇인지 점검합니다.
원본 기록과 맞지 않는 결과는 내보내지 않습니다. 연구 데이터 저장소가 읽는
[RO-Crate](https://www.researchobject.org/ro-crate/) 형식으로 받습니다.

![공유 화면: 숫자가 강조된 실행 설명 글, 전하를 눌러 펼친 적힌 값과 기록에서 다시 계산한 값과 근거 감사 기록, 아래에 내보내기 점검 목록](docs/assets/console-share.png)

**장비** 화면은 연구실이 가진 것을 적는 곳입니다. 실제 장비는 실행 전에 명세를 등록합니다. 어떤 배열로 연결했는지,
채널이 몇 개인지, 전극이 어디에 있는지, 어댑터가 어떤 호출을 지원하는지입니다. 장비가 스스로 보고한 값은 입력란 옆에 보여 주기만 하고 절대
채워 넣지 않습니다. 장비에서 가져와 채운 명세는 장비를 장비 자신과 비교하는 것일 뿐이기 때문입니다. 실제 장비에는 현재
유효한 검증 기록도 함께 보여 주고, 없으면 그 장비의 실험은 거부된다고 분명히 적습니다.

![장비 화면: 시뮬레이터에는 합격 판정과 측정 시점과 왕복 시간이 달린 유효한 검증 기록이, mea-60 60채널로 등록된 rig-1에는 유효한 검증이 없어 실행이 거부된다는 안내가 보임](docs/assets/console-devices.png)

**검증**도 다른 실행과 같은 하나의 실행이므로, 무엇을 확인했는지는 그 실행의 결과 화면에서 읽습니다. 판정과, 여섯 항목
각각이 무엇을 측정했고 불합격일 때 실행을 거부하는지가 적힙니다. 장비 점검 자체가 배양체에 대한 실험이므로, 다른 실험과
똑같이 계획되고 한도가 걸리고 기록됩니다.

![검증 기록: 합격 판정과 여섯 항목이 측정한 값 — 등록된 명세, 필름 위치, 기대대로 거부된 한도 3건, 왕복 시간, 유발 반응과 구간, 전후 활동 — 그리고 각 항목이 실행을 거부하는지](docs/assets/console-validation.png)

콘솔은 영어와 한국어를 지원합니다. 오른쪽 위 버튼이나 `?lang=ko`로 바꿀 수 있습니다.

컨테이너, 설정, 백업, 업그레이드, 보안은 [docs/ops/operations.md](docs/ops/operations.md)에 있습니다.

## 패키지

| 패키지 | 내용 | 의존성 |
| --- | --- | --- |
| [`cellenv-envelope`](packages/cellenv-envelope) | 정책, 펄스별 Guard, 누적 예산, 해시 체인 감사 기록 | 표준 라이브러리만 |
| [`cellenv`](packages/cellenv-core) | 템플릿, 시뮬레이터, 러너, 결과 형식, `Client`, `cellenv` CLI | cellenv-envelope, pydantic, numpy |
| [`cellenv-protocol`](packages/cellenv-protocol) | 에이전트 프로토콜 v1과 장비 에이전트 런타임(`cellenv-agent`) | cellenv, websockets |
| [`cellenv-server`](services/server) | 연구실 서버: 대기열, 장비, 배양체, 사용자, 정책, 콘솔 | cellenv, cellenv-protocol, FastAPI |

계약(작업, 정책, 결과 JSON Schema와 에이전트 메시지)은 코드에서 생성되어 [proto/v1](proto/v1)에 있습니다.
구조와 설계는 [docs/architecture.md](docs/architecture.md)를 보세요.

## 개발

```bash
git clone https://github.com/cellenv/cellenv && cd cellenv
make setup        # uv + npm
make verify       # lint, 테스트, 예제, 라이선스 경계, proto, 종단 간 실행
make dist-smoke   # wheel을 빌드해 새 venv에 설치하고 빠른 시작과 예제 실행
make start        # 콘솔을 빌드하고 http://127.0.0.1:8700 에서 API와 콘솔 실행
```

[CONTRIBUTING.ko.md](CONTRIBUTING.ko.md)(DCO 서명, 안전 관련 변경은 먼저 실패하는 테스트가 필요)와
[SECURITY.ko.md](SECURITY.ko.md)(정책을 우회하는 방법은 보안 문제)를 참고하세요. 검증 기준은 [docs/vnv.md](docs/vnv.md)에 있습니다.

## 데이터와 데모

- [cellenv/sim-runs](https://huggingface.co/datasets/cellenv/sim-runs): 내장 템플릿의 시뮬레이터 실행 120개, 시행 2,160개.
  [hf/dataset/generate.py](hf/dataset/generate.py)로 똑같이 다시 만들 수 있습니다 (CC-BY-4.0).
- [cellenv/sim-evoked](https://huggingface.co/datasets/cellenv/sim-evoked): 시뮬레이션 배양 24개에 단일 펄스를 준 시행 7,680개.
  모델 학습용으로 배양 단위로 나눴습니다 (CC-BY-4.0). 비교 기준이 되는 작은 모델은
  [cellenv/sim-evoked-baseline](https://huggingface.co/cellenv/sim-evoked-baseline)입니다.
- [cellenv/envelope-conformance](https://huggingface.co/datasets/cellenv/envelope-conformance): `cellenv-envelope/1` 적합성
  테스트를 한 행에 한 건씩 담았습니다.
- [cellenv/gateway-signing-conformance](https://huggingface.co/datasets/cellenv/gateway-signing-conformance): 게이트웨이가
  장비에 내리는 지시의 서명을 만들고 확인하는 적합성 테스트입니다. JavaScript 구현이 함께 있습니다.
- [cellenv/envelope-playground](https://huggingface.co/spaces/cellenv/envelope-playground): 실제 `cellenv-envelope` wheel을
  Pyodide에서 실행합니다.

## 프로젝트

[운영 규칙](GOVERNANCE.ko.md) · [기여 안내](CONTRIBUTING.ko.md) · [행동 강령](CODE_OF_CONDUCT.ko.md) ·
[보안](SECURITY.ko.md) · [변경 기록](CHANGELOG.md) · [로드맵](ROADMAP.md)

## 라이선스

Apache-2.0입니다. "있는 그대로" 제공되며 어떠한 보증도 하지 않습니다. [LICENSE](LICENSE), [NOTICE](NOTICE),
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), [DISCLAIMER.ko.md](DISCLAIMER.ko.md)를 보세요.
"Cellenv"라는 이름은 코드와 함께 라이선스되지 않습니다. [TRADEMARKS.md](TRADEMARKS.md)를 보세요.
장비 어댑터는 벤더의 약관을 따르는 별도 패키지이며, 이 저장소에서는 어느 것도 재배포하지 않습니다
([docs/writing-backends.md](docs/writing-backends.md)).

### 출처 표시와 인용

Cellenv나 그 코드로 만든 것을 배포할 때는 라이선스에 따라 저작권 고지와 [NOTICE](NOTICE) 내용을 유지해야 합니다.
그 밖의 출처 표시는 조건이 아니라 부탁입니다. 연구에 쓰셨다면 실제로 쓴 버전을 인용해 주시고
([CITATION.cff](CITATION.cff) 또는 GitHub의 **Cite this repository**, DOI [10.5281/zenodo.25771076](https://doi.org/10.5281/zenodo.25771076)), 제품이나 프로젝트에는 "Built with Cellenv" 같은
한 줄을 넣어 주시면 고맙겠습니다. 경우별 문구와 명세, 데이터셋, 모델의 라이선스는
[ATTRIBUTION.ko.md](ATTRIBUTION.ko.md)에 있습니다.
