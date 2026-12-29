---
license: apache-2.0
pretty_name: cellenv-envelope/1 conformance suite
language: [en]
tags:
  - neuroscience
  - organoid-intelligence
  - safety
  - conformance
  - test-suite
size_categories: [n<1K]
configs:
  - config_name: cases
    data_files: data/cases.jsonl
    default: true
---

# cellenv-envelope/1 conformance suite

54 cases that decide whether an implementation of the
[`cellenv-envelope/1` specification](https://github.com/cellenv/cellenv/blob/main/spec/cellenv-envelope-1/SPEC.md)
conforms, in any language. The envelope decides whether one electrical stimulation of a neural culture may happen
and records what it decided; the suite pins that behaviour with inputs and expected results.

It is a test suite, not training data: do not fit a model to it and put that model in place of the envelope.
The limits in the cases are examples of the format, not validated safety limits.

## Files

- `data/cases.jsonl`: one row per case. `name`, `kind`, `about` (what the case pins), `spec`, `file` (where it comes
  from) and `case`, the complete case as a JSON string. It stays a string because each kind has its own fields.
- `suite/*.json`: the original files, as shipped in the `cellenv-envelope` package.
- `stats.json`: the package version and the number of cases of each kind.

| Kind | Cases | What an implementation must do |
| --- | --- | --- |
| `policy_digest` | 4 | give a policy the stated digest |
| `policy_reject` | 8 | refuse a policy it cannot fully honour |
| `intersect` | 6 | combine layered policies into the strictest one |
| `scaled` | 5 | tighten a policy to a culture's health |
| `check` | 12 | allow or deny one pulse, with the right code |
| `session` | 10 | decide a sequence of pulses and leave a chain that verifies |
| `audit_verify` | 9 | find the entry where an audit chain breaks |

## Use

```python
import json
from datasets import load_dataset

for row in load_dataset("cellenv/envelope-conformance", split="train"):
    case = json.loads(row["case"])   # feed the inputs to your implementation, compare with what it expects
```

The [reference runner](https://github.com/cellenv/cellenv/blob/main/packages/cellenv-envelope/src/cellenv_envelope/conformance.py)
shows how each kind is executed: port the runner, not the cases. When you claim conformance, say which package
version's suite you passed. To run the suite against the reference implementation:

```bash
pip install cellenv-envelope
cellenv-envelope conformance
```

Built by `hf/conformance/generate.py` in the [Cellenv repository](https://github.com/cellenv/cellenv), which stops if
the reference implementation fails a case. Cellenv is a research project validated on its simulator only, and is not
for clinical use: [DISCLAIMER.md](https://github.com/cellenv/cellenv/blob/main/DISCLAIMER.md).

Apache-2.0: [LICENSE](https://huggingface.co/datasets/cellenv/envelope-conformance/blob/main/LICENSE), [NOTICE](https://huggingface.co/datasets/cellenv/envelope-conformance/blob/main/NOTICE).
