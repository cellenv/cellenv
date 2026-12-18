# cellenv-envelope

Safety envelope for stimulating living neural cultures: stack policies from the lab, the project and the run, check
every pulse against them, and keep a hash-chained audit log of what was applied. Standard library only, so it can run
inside a server, an edge node or a device agent.

```bash
pip install cellenv-envelope
cellenv-envelope check --policy lab-policy.json --job job.json
```

Part of the [Cellenv](https://github.com/SVAbel/cellenv). Apache-2.0. Not a medical device and not a substitute for
your institution's ethics approval or the hardware vendor's own limits.
