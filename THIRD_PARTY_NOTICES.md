# Third-Party Notices

Components that the Cellenv packages use, and their licenses. Nothing third-party is copied into this repository; the
packages declare dependencies that pip or npm install. Checked on 2026-12-18 against the versions in `uv.lock` and
`package-lock.json`. Re-check with `make license-report` before each release.

## Python runtime dependencies

| Package | Needed by | License (SPDX) |
|---|---|---|
| pydantic, pydantic-core, annotated-types, typing-inspection | cellenv, cellenv-server | `MIT` |
| typing-extensions | pydantic | `PSF-2.0` |
| numpy | cellenv | `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0` |
| websockets | cellenv-protocol | `BSD-3-Clause` |
| fastapi, annotated-doc | cellenv-server | `MIT` |
| starlette, uvicorn, click, idna, python-dotenv | cellenv-server | `BSD-3-Clause` |
| anyio, h11, httptools, PyYAML, watchfiles | cellenv-server (uvicorn[standard]) | `MIT` |
| uvloop | cellenv-server (uvicorn[standard]) | `MIT OR Apache-2.0` |
| pydantic-settings | cellenv-server | `MIT` |
| opentelemetry-api | fastapi | `Apache-2.0` |

`cellenv-envelope` has no dependencies (standard library only).

## Console (web/console), bundled into the cellenv-server wheel

| Package | License (SPDX) |
|---|---|
| react, react-dom, scheduler | `MIT` |
| react-router, @remix-run/route-pattern, cookie-es | `MIT` |

The built console (`cellenv_server/static`) contains minified copies of these. The minifier drops their license comments,
so `make build` writes their full license texts to `THIRD_PARTY_LICENSES.txt` next to the bundle; it ships in the
cellenv-server wheel and the container image and is served at `/THIRD_PARTY_LICENSES.txt`.

## Optional, not installed by default

| Component | How it gets installed | License | Note |
|---|---|---|---|
| cl-sdk (Cortical Labs simulator) | `pip install "cellenv-cl[cl-sim]"` | `CC-BY-NC-4.0 AND MIT AND MIT-0 AND BSD-2-Clause AND BSD-3-Clause` (1.0.1) | **Non-commercial.** Only for trying the adapter off-device. Never bundled or redistributed by this project. |
| `cl` API on a CL1 | Pre-installed on the device by Cortical Labs | Cortical Labs CL-1 System EULA | Research and educational use; no reverse engineering. See `agents/cellenv-agent-cl/NOTICE`. |

## Development only (not shipped)

pytest, hatchling, ruff, TypeScript, Vite, @vitejs/plugin-react, playwright-core: `MIT` or `Apache-2.0`.

## Policy for new dependencies

| Kind | Allowed (SPDX) |
|---|---|
| Runtime dependency of a published package | `MIT`, `BSD-2-Clause`, `BSD-3-Clause`, `Apache-2.0`, `ISC`, `PSF-2.0`, `0BSD`, `Zlib`, `CC0-1.0` |
| Not accepted as a runtime dependency | `GPL-*`, `AGPL-*`, `LGPL-*`, `SSPL-*`, `CC-BY-NC-*`, `BUSL-*`, or no stated license |

Vendor SDKs with other terms stay optional extras of an adapter package, never of cellenv, cellenv-envelope or
cellenv-protocol. `make license` enforces that `cl` is imported only in `agents/cellenv-agent-cl`.
