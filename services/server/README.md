# cellenv-server

Lab server for the Cellenv: job queue, policy preflight, device registry, audit log and the built-in web console, in
one process backed by SQLite.

```bash
pip install cellenv-server
cellenv-server            # http://127.0.0.1:8700
```

It refuses to listen beyond localhost unless `CELLENV_API_TOKEN` is set. See the
[operations guide](https://github.com/SVAbel/cellenv/blob/main/docs/ops/operations.md).

The wheel includes the built console (React, MIT); see THIRD_PARTY_NOTICES.md in the repository.
Part of the [Cellenv](https://github.com/SVAbel/cellenv). Apache-2.0.
