---
license: apache-2.0
language: [en]
library_name: numpy
pipeline_tag: tabular-regression
datasets:
  - cellenv/sim-evoked
tags:
  - neuroscience
  - organoid-intelligence
  - multi-electrode-array
  - simulated
  - baseline
---

# Cellenv evoked-response baseline

Predicts how many spikes each electrode of an 8x8 grid fires in the 100 ms after a pulse, from the culture's
spontaneous rates and the stimulus. It has {{PARAMETERS}} parameters: a {{SIDE}}x{{SIDE}} spatial kernel (spikes per
nC at each offset from a stimulated electrode) and a scale and offset for the spontaneous rate. It is the simple model a
better one should beat on [`cellenv/sim-evoked`](https://huggingface.co/datasets/cellenv/sim-evoked).

**It was trained on a simulator, not on living cells.** It says nothing about real cultures, and its weights are not a
starting point for one. **It must not decide whether a stimulation is safe**: that is the job of the
[safety envelope](https://github.com/cellenv/cellenv/blob/main/docs/safety-envelope.md), which uses no model.

## Use

```python
# pip install huggingface_hub safetensors numpy
import sys
from huggingface_hub import snapshot_download

path = snapshot_download("cellenv/sim-evoked-baseline")
sys.path.insert(0, path)
from modeling import EvokedModel

model = EvokedModel.from_pretrained(path)
baseline_hz = [2.0] * 64                       # each electrode's spontaneous rate, measured before stimulating
model.predict(baseline_hz, channels=[27, 28], amplitude_ua=1.5, width_us=200)   # expected spikes, 64 values
```

`modeling.py` is short and needs only NumPy and safetensors. Read it before you import it, as with any code from the Hub.

## Results

On the 4 test cultures, which took no part in the fit or in choosing the kernel's size:

| Test trials | Trials | Share of ceiling | RMSE | RMSE, ignoring the pulse |
| --- | --- | --- | --- | --- |
{{METRICS}}

*Share of ceiling* places the model's Poisson log-likelihood between ignoring the pulse (0) and knowing the simulator's
own rates (1). Only simulated data has such a ceiling. *RMSE* is against the simulator's expected spikes per electrode
and trial, so it leaves out the spike noise that nothing can predict.

The learned kernel, in spikes per nC, with the stimulated electrode in the middle:

{{KERNEL}}

The simulator's own values are 6.11 in the middle and 2.14 around it. The model comes out lower because it **adds**
the responses of neighbouring electrodes, while the simulator takes the largest one. So it overestimates where
responses overlap, makes up for that by underestimating elsewhere, and leaves room for a better model.

## Limits

- One simulator, one grid size, one window of 100 ms, 1 to 4 channels, 0.5 to 3 µA and 100 to 400 µs.
- Responses are linear in charge and do not change over time, in the simulator and so in the model. Real cultures
  saturate, adapt and burst.
- The baseline recording must come from the same culture.

## How it was made

`hf/model/train.py` in the [Cellenv repository](https://github.com/cellenv/cellenv) with Cellenv {{VERSION}}: Poisson
maximum likelihood with non-negative weights, the kernel's size chosen on the validation cultures. `metrics.json` holds
the numbers above and the SHA-256 of the data files it was trained on.

Apache-2.0: [LICENSE](https://huggingface.co/cellenv/sim-evoked-baseline/blob/main/LICENSE), [NOTICE](https://huggingface.co/cellenv/sim-evoked-baseline/blob/main/NOTICE).
