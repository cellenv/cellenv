# Examples

Each file runs on its own on the built-in simulator. No hardware needed.

| File | What it shows | Needs |
| --- | --- | --- |
| [01_quickstart.py](01_quickstart.py) | Run a built-in template from Python and read the result package | `pip install cellenv` |
| [02_custom_template.py](02_custom_template.py) | Write your own template; run it from Python or with `cellenv run -t` | `pip install cellenv` |
| [03_safety_envelope.py](03_safety_envelope.py) | Stack policies, see why pulses are denied, detect a tampered audit log | `pip install cellenv-envelope` |
| [04_server_client.py](04_server_client.py) | Preflight, submit, wait and download through a lab server | `pip install cellenv cellenv-server`, then `cellenv-server` |
| [notebooks/01_explore_a_result.ipynb](notebooks/01_explore_a_result.ipynb) | Plot a result package: response per trial, the channel grid, before and after, and the audit chain | `pip install cellenv matplotlib` |
| [notebooks/02_closed_loop.ipynb](notebooks/02_closed_loop.ipynb) | A closed loop holding a target, and how the envelope bounds pulses it cannot predict | `pip install cellenv matplotlib` |
| [policies/](policies/) | A lab policy file (`cellenv-envelope/1`) | |

`make examples` runs 01 to 03, `make notebooks` runs both notebooks, and `make dist-smoke` runs all four
scripts against freshly built wheels. All three run in CI, so nothing on this page can quietly stop working.
The notebooks are stored with their figures; `make notebooks INPLACE=1` refreshes them.

The numbers in these files and in `policies/` are format examples, not validated safety limits.
