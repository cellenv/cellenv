# New hardware: start here

Outside this repository, `cellenv init backend <vendor>` writes the same thing as its own package.

Inside it, copy this folder to `agents/cellenv-agent-<vendor>/`, rename the package, and implement `Device` and
`Backend` (see `packages/cellenv-core/src/cellenv/device.py`). Nothing outside your folder changes:

1. `src/…/__init__.py` — your `Backend.open()` returns a `Device` that maps Cellenv's seven calls
   (`now`, `stim`, `observe`, `start_recording`, `stop_recording`, `info`, `close`) onto the vendor API.
   Times are seconds since the session started; the vendor's frame or timestamp format stays inside.
2. `pyproject.toml` — register it under the `cellenv.backends` entry point and add a `cellenv-agent-<vendor>`
   script that runs `cellenv_protocol.cli.main` with `--backend <name> --device-kind <kind>`.
3. Device limits — add the device's own hard limits to `cellenv_protocol/limits.py` (`DEFAULTS`), or ship a
   policy file and pass `--policy`.
4. Tests — run the standard templates through your backend (see `tests/test_backend.py`).

Vendor SDK imports stay inside your folder: CI's license check fails if they appear anywhere else.
