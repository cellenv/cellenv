# cellenv-envelope

Safety envelope for stimulating living neural cultures: stack policies from the lab, the project and the run, check
every pulse against them, and keep a hash-chained audit log of what was applied. Standard library only, so it can run
inside a server, an edge node or a device agent.

```python
from cellenv_envelope import Guard, Policy, Pulse

guard = Guard(Policy(max_amplitude_ua=2.0, blocked_channels=frozenset({0})), culture_id="C-001")
d = guard.check(0.0, [0], Pulse(width_us=200, amplitude_ua=1.0))
print(d.allowed, d.code, d.reason)    # False CHANNELS channels blocked by policy ...
```


> Pre-release: `v0.1.0` is not on PyPI yet. Until it is, install from a checkout of
> [the repository](https://github.com/cellenv/cellenv) with `uv sync --all-packages`.

```bash
pip install cellenv-envelope
cellenv-envelope show lab-policy.json --health 0.6        # limits in force at health 0.6
cellenv-envelope combine lab.json project.json            # strictest of both
cellenv-envelope verify cellenv-runs/<run>/audit.jsonl    # audit hash chain intact?
```

Part of [Cellenv](https://github.com/cellenv/cellenv). Apache-2.0. Not a medical device and not a substitute for
your institution's ethics approval or the hardware vendor's own limits.
