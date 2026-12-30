# cellenv-server

Lab server for Cellenv: job queue, policy preflight, device registry, audit log and the built-in web console, in
one process backed by SQLite.

```bash
pip install cellenv-server
cellenv-server            # http://127.0.0.1:8700
```

The console is laid out as a lab: a floor plan of five rooms, a workbench that writes a run on top of what the
culture has already had, a film that picks electrodes by where its holes sit rather than by channel number, and
every window of a running experiment reported as it happens.

It refuses to listen beyond localhost unless `CELLENV_API_TOKEN` is set. See the
[operations guide](https://github.com/cellenv/cellenv/blob/main/docs/ops/operations.md).

The wheel includes the built console (React, MIT); see THIRD_PARTY_NOTICES.md in the repository.
Part of [Cellenv](https://github.com/cellenv/cellenv). Apache-2.0.
