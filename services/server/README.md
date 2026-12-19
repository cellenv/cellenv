# cellenv-server

Lab server for Cellenv: job queue, policy preflight, device registry, audit log and the built-in web console, in
one process backed by SQLite.


> Pre-release: `v0.1.0` is not on PyPI yet. Until it is, install from a checkout of
> [the repository](https://github.com/cellenv/cellenv) with `uv sync --all-packages`.

```bash
pip install cellenv-server
cellenv-server            # http://127.0.0.1:8700
```

It refuses to listen beyond localhost unless `CELLENV_API_TOKEN` is set. See the
[operations guide](https://github.com/cellenv/cellenv/blob/main/docs/ops/operations.md).

The wheel includes the built console (React, MIT); see THIRD_PARTY_NOTICES.md in the repository.
Part of [Cellenv](https://github.com/cellenv/cellenv). Apache-2.0.
