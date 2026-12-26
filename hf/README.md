# Hugging Face

Seven repositories on the Hub under the `cellenv` organization, all built from this folder:

| Hub repo | Type | Source | License |
| --- | --- | --- | --- |
| [`cellenv/README`](https://huggingface.co/spaces/cellenv/README) | Space (static) | `org-card/README.md`, the card on [huggingface.co/cellenv](https://huggingface.co/cellenv) | |
| [`cellenv/envelope-playground`](https://huggingface.co/spaces/cellenv/envelope-playground) | Space (static) | `space/`, assembled by `build_space.py` with the `cellenv-envelope` wheel | Apache-2.0 |
| [`cellenv/sim-runs`](https://huggingface.co/datasets/cellenv/sim-runs) | Dataset | `dataset/generate.py` writes it, `dataset/README.md` is its card | CC-BY-4.0 |
| [`cellenv/sim-evoked`](https://huggingface.co/datasets/cellenv/sim-evoked) | Dataset | `evoked/generate.py`: single pulses, split by culture | CC-BY-4.0 |
| [`cellenv/sim-evoked-baseline`](https://huggingface.co/cellenv/sim-evoked-baseline) | Model | `model/train.py` fits it to `sim-evoked` and fills in its card; `model/modeling.py` runs it | Apache-2.0 |
| [`cellenv/envelope-conformance`](https://huggingface.co/datasets/cellenv/envelope-conformance) | Dataset | `conformance/generate.py`, from the cases in the `cellenv-envelope` package | Apache-2.0 |
| [`cellenv/gateway-signing-conformance`](https://huggingface.co/datasets/cellenv/gateway-signing-conformance) | Dataset | `signing/generate.py`, from the cases in the `cellenv-protocol` package, with `signing/verify.mjs`, the same rules in JavaScript | Apache-2.0 |

Only simulator output is published. Recordings from living cultures are not published until the hardware EULA, cell-line consent and
ethics approval (IRB) all allow it.

## Build and upload

```bash
make hf                                       # builds all of it into hf/out, then runs hf/check.py
uv run --with huggingface_hub python hf/publish.py --org cellenv
uv run --with safetensors --with huggingface_hub python hf/check.py --live   # the Hub serves what was built
```

`check.py` fails if the data disagrees with itself, the model does not load or does not give the numbers in its card, or a
card states a count that is no longer true.

The release workflow does the same after a PyPI release (`.github/workflows/huggingface.yml`) when the
repository has an `HF_TOKEN` secret with write access to the organization. Run it by hand from the Actions tab
too.

The playground is static because Gradio and Docker Spaces under an organization need a paid plan. It runs the
real `cellenv-envelope` package in the browser with Pyodide, so the page and the library cannot disagree.
The card Space holds only `README.md`: a static Space with an `index.html` shows that page as the card instead.
