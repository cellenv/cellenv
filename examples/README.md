# Examples

Each file runs on its own on the built-in simulator. No hardware needed.

| File | What it shows | Needs |
| --- | --- | --- |
| [01_quickstart.py](01_quickstart.py) | Run a built-in template from Python and read the result package | `pip install cellenv` |
| [02_custom_template.py](02_custom_template.py) | Write your own template; run it from Python or with `cellenv run -t` | `pip install cellenv` |
| [03_safety_envelope.py](03_safety_envelope.py) | Stack policies, see why pulses are denied, detect a tampered audit log | `pip install cellenv-envelope` |
| [04_server_client.py](04_server_client.py) | Preflight, submit, wait and download through a lab server | `pip install cellenv cellenv-server`, then `cellenv-server` |
| [policies/](policies/) | A lab policy file (`cellenv-envelope/1`) | |

`make examples` runs 01 to 03, and `make dist-smoke` runs all four against freshly built wheels. Both run in CI.

The numbers in these files and in `policies/` are format examples, not validated safety limits.
