# Hugging Face

Three repositories on the Hub under the `cellenv` organization, all built from this folder:

| Hub repo | Type | Source | License |
| --- | --- | --- | --- |
| [`cellenv/README`](https://huggingface.co/spaces/cellenv/README) | Space (static) | `org-card/README.md`, the card on [huggingface.co/cellenv](https://huggingface.co/cellenv) | |
| [`cellenv/envelope-playground`](https://huggingface.co/spaces/cellenv/envelope-playground) | Space (static) | `space/`, assembled by `build_space.py` with the `cellenv-envelope` wheel | Apache-2.0 |
| [`cellenv/sim-runs`](https://huggingface.co/datasets/cellenv/sim-runs) | Dataset | `dataset/generate.py` writes it, `dataset/README.md` is its card | CC-BY-4.0 |

Only simulator output is published. Recordings from living cultures wait for the conditions in
[docs/release/open-source.md](../docs/release/open-source.md) (EULA, cell-line consent, IRB).

## Build and upload

```bash
uv run python hf/build_space.py               # hf/out/space: page + README + wheel
uv run python hf/dataset/generate.py --check  # hf/out/dataset, deterministic
uv run --with huggingface_hub python hf/publish.py --org cellenv
```

The release workflow does the same after a PyPI release (`.github/workflows/huggingface.yml`) when the
repository has an `HF_TOKEN` secret with write access to the organization. Run it by hand from the Actions tab
too.

The playground is static because Gradio and Docker Spaces under an organization need a paid plan. It runs the
real `cellenv-envelope` package in the browser with Pyodide, so the page and the library cannot disagree.
The card Space holds only `README.md`: a static Space with an `index.html` shows that page as the card instead.
