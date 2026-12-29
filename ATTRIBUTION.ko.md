# 출처 표시와 인용

[English](ATTRIBUTION.md) | [한국어](ATTRIBUTION.ko.md)

라이선스가 요구하는 것과 저희가 부탁드리는 것을 나누어 적었습니다. 이 문서는 설명일 뿐 어떤 라이선스에도 조건을
더하지 않으며, 라이선스와 다른 부분이 있으면 라이선스가 우선합니다. 법률 자문이 아닙니다.

## 무엇에 어떤 라이선스가 적용되나

| 구성 요소 | 라이선스 |
|---|---|
| 패키지, 서버, 콘솔, 장치 에이전트, 스크립트, 예제 | [Apache-2.0](LICENSE) |
| `cellenv-envelope/1` 명세와 적합성 테스트 | Apache-2.0 |
| 문서 | Apache-2.0 |
| 데이터셋 [sim-runs](https://huggingface.co/datasets/cellenv/sim-runs), [sim-evoked](https://huggingface.co/datasets/cellenv/sim-evoked) | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| 데이터셋 [envelope-conformance](https://huggingface.co/datasets/cellenv/envelope-conformance), [gateway-signing-conformance](https://huggingface.co/datasets/cellenv/gateway-signing-conformance), 모델 [sim-evoked-baseline](https://huggingface.co/cellenv/sim-evoked-baseline) | Apache-2.0 |
| "Cellenv"라는 이름과 로고 | 코드와 함께 라이선스되지 않음: [TRADEMARKS.md](TRADEMARKS.md) |

Cellenv로 만든 실험 결과는 만든 분의 것입니다. 여기 있는 어떤 라이선스도 결과에는 미치지 않습니다.

## 라이선스가 요구하는 것

| 하시는 일 | 지켜야 할 것 |
|---|---|
| Cellenv를 직접 실행 (수정했거나 네트워크 서비스로 제공하는 경우 포함) | 사본을 남에게 주지 않으면 없음. 다만 콘솔 파일은 다른 사람의 브라우저가 내려받는 순간 사본이 되므로 함께 들어 있는 고지를 지우지 않기 |
| Cellenv나 그 코드로 만든 것을 배포 (패키지, 이미지, 장비, 포크) | [LICENSE](LICENSE)를 함께 넣고, 저작권과 출처 고지를 유지하고, [NOTICE](NOTICE) 내용을 싣고, 고친 파일에는 고쳤다고 표시 (Apache-2.0 제4조) |
| 명세, 문서, 적합성 테스트의 내용을 복사하거나 고쳐서 배포 | 코드와 같음 |
| 명세를 읽고 `cellenv-envelope/1`을 직접 구현 | 없음. 라이선스는 글에 적용되고 아이디어에는 적용되지 않음 |
| CC-BY-4.0 데이터셋이나 그것을 고친 데이터를 공유 | Cellenv를 출처로 밝히고, 원본과 라이선스를 링크하고, 고쳤는지 표시 |

## 부탁드리는 것

아래는 모두 사용 조건이 아닙니다.

- **논문, 학위논문, 프리프린트**에서는 실제로 쓴 버전을 인용해 주세요. 인용 정보는 [CITATION.cff](CITATION.cff)에
  있고, GitHub의 **Cite this repository** 버튼이 APA나 BibTeX로 바꿔 줍니다. 버전은 `cellenv --version`으로 확인합니다.
  거기 적힌 DOI [10.5281/zenodo.25771076](https://doi.org/10.5281/zenodo.25771076)은 모든 버전을 대표하며 최신 버전으로 연결됩니다. 1.0.0부터는 릴리스마다
  따로 DOI가 있고 그 페이지에 나옵니다. 학술지가 정확한 버전을 요구하면 그 DOI를 써 주세요.
- **연구 방법**에는 정책 다이제스트와 envelope 버전도 적어 주세요. 다이제스트는 `cellenv show <run>`이 보여 줍니다.
  예: "자극은 cellenv-envelope/1의 정책 다이제스트 `9f2c…`로 검사했다 (Cellenv 0.4.0)."
- **제품, 서비스, 저장소**에서는 소개 화면이나 문서, README에 한 줄이면 됩니다.

  > Built with [Cellenv](https://github.com/cellenv/cellenv).

- **envelope를 따로 구현**하셨다면 명세와 통과한 적합성 테스트 버전을 적어 주세요.

  > Implements [cellenv-envelope/1](https://github.com/cellenv/cellenv/blob/main/spec/cellenv-envelope-1/SPEC.md).

- **데이터셋**에는 아래 한 줄을 쓰고, 고친 점을 덧붙이고, 원본에 붙어 있던 저작권·면책 고지가 있으면 함께 유지하시면
  CC-BY-4.0의 요구도 충족합니다.

  > Data: [cellenv/sim-runs](https://huggingface.co/datasets/cellenv/sim-runs) by the Cellenv project,
  > [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/).

시뮬레이션으로 만든 데이터입니다. 소개하실 때 이 점을 꼭 밝혀 주세요. 출처 표시가 이 프로젝트의 보증이나 실제 장비에서의
검증을 뜻하는 것처럼 보이지 않게 해 주세요 ([DISCLAIMER.ko.md](DISCLAIMER.ko.md)).
