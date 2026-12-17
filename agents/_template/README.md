# New hardware: start here

Copy this folder to `agents/mosa-agent-<vendor>/`, rename the package, and implement `Device` and
`Backend` (see `packages/mosa-core/src/mosa/device.py`). Nothing outside your folder changes:

1. `src/…/__init__.py` — your `Backend.open()` returns a `Device` that maps Mosa's seven calls
   (`now`, `stim`, `observe`, `start_recording`, `stop_recording`, `info`, `close`) onto the vendor API.
   Times are seconds since the session started; the vendor's frame or timestamp format stays inside.
2. `pyproject.toml` — register it under the `mosa.backends` entry point and add a `mosa-agent-<vendor>`
   script that runs `mosa_protocol.cli.main` with `--backend <name> --device-kind <kind>`.
3. Device limits — add the device's own hard limits to `mosa_protocol/limits.py` (`DEFAULTS`), or ship a
   policy file and pass `--policy`.
4. Tests — run the standard templates through your backend (see `tests/test_backend.py`).

Vendor SDK imports stay inside your folder: CI's license check fails if they appear anywhere else.
