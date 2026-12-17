# mosa-server

Lab server for the Mosa SDK: job queue, policy preflight, device registry, audit log and the built-in web console, in
one process backed by SQLite.

```bash
pip install mosa-server
mosa-server            # http://127.0.0.1:8700
```

It refuses to listen beyond localhost unless `MOSA_API_TOKEN` is set. See the
[operations guide](https://github.com/SVAbel/mosa-sdk/blob/main/docs/ops/operations.md).

The wheel includes the built console (React, MIT); see THIRD_PARTY_NOTICES.md in the repository.
Part of the [Mosa SDK](https://github.com/SVAbel/mosa-sdk). Apache-2.0.
