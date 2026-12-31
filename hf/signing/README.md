---
license: apache-2.0
pretty_name: Signed gateway messages, conformance cases
language: [en]
tags:
  - neuroscience
  - lab-automation
  - safety
  - conformance
  - test-suite
size_categories: [n<1K]
configs:
  - config_name: cases
    data_files: data/cases.jsonl
    default: true
---

# Conformance cases for signed gateway messages

44 cases for writing a [Cellenv](https://github.com/cellenv/cellenv) device agent or gateway in another language. A
gateway can sign what it tells a device to do to a neural culture, with HMAC-SHA256 over the message in one canonical
form. Both sides have to compute that form byte for byte, and JSON libraries differ: JavaScript writes `1.0` as `1`
and leaves `é` unescaped, so a plain `JSON.stringify` refuses valid orders.

The rules are rule 5 of
[proto/v1/messages.md](https://github.com/cellenv/cellenv/blob/main/proto/v1/messages.md). It is a test suite, not
training data. **Every key in it is public: never use one.**

## Files

- `data/cases.jsonl`: one row per case. `name`, `kind`, `about`, `spec`, `file` and `case`, the complete case as a JSON
  string, because each kind has its own fields.
- `suite/*.json`: the original file, as shipped in the `cellenv-protocol` package.
- `verify.mjs`: the rules in JavaScript, about a hundred lines with no dependencies.
- `stats.json`: the package version and the number of cases of each kind.

| Kind | Cases | What an implementation must do |
| --- | --- | --- |
| `key_id` | 2 | name a key without revealing it |
| `sign` | 12 | give a message the stated canonical text and signature |
| `verify` | 30 | accept or refuse a frame, given the keys an agent holds and the time |

## Use

```python
import json
from datasets import load_dataset

for row in load_dataset("cellenv/gateway-signing-conformance", split="train"):
    case = json.loads(row["case"])   # feed the inputs to your implementation, compare with case["expect"]
```

`message` and `frame` are JSON text on purpose: how a number was written is part of what is signed. With Node, in a
download of this repository, `node verify.mjs` runs every case. The Python runner is
[`conformance.py`](https://github.com/cellenv/cellenv/blob/main/packages/cellenv-protocol/src/cellenv_protocol/conformance.py).

Passing means that signatures are computed and checked as specified. It says nothing about whether an order is safe
for a culture: that is the [safety envelope](https://huggingface.co/datasets/cellenv/envelope-conformance). Cellenv is a
research project validated on its simulator only, and is not for clinical use:
[DISCLAIMER.md](https://github.com/cellenv/cellenv/blob/main/DISCLAIMER.md).

Apache-2.0: [LICENSE](https://huggingface.co/datasets/cellenv/gateway-signing-conformance/blob/main/LICENSE), [NOTICE](https://huggingface.co/datasets/cellenv/gateway-signing-conformance/blob/main/NOTICE).
