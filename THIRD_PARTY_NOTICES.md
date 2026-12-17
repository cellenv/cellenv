# Third-Party Notices

Components that the Mosa SDK packages use, and their licenses. Nothing third-party is copied into this repository; the
packages declare dependencies that pip or npm install. Checked on 2026-12-18 against the versions in `uv.lock` and
`package-lock.json`. Re-check with `make license-report` before each release.

## Python runtime dependencies

| Package | Needed by | License (SPDX) |
|---|---|---|
| pydantic, pydantic-core, annotated-types, typing-inspection | mosa-core, mosa-server | `MIT` |
| typing-extensions | pydantic | `PSF-2.0` |
| numpy | mosa-core | `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0` |
| websockets | mosa-protocol | `BSD-3-Clause` |
| fastapi, annotated-doc | mosa-server | `MIT` |
| starlette, uvicorn, click, idna, python-dotenv | mosa-server | `BSD-3-Clause` |
| anyio, h11, httptools, PyYAML, watchfiles | mosa-server (uvicorn[standard]) | `MIT` |
| uvloop | mosa-server (uvicorn[standard]) | `MIT OR Apache-2.0` |
| pydantic-settings | mosa-server | `MIT` |
| opentelemetry-api | fastapi | `Apache-2.0` |

`mosa-envelope` has no dependencies (standard library only).

## Console (web/console), bundled into the mosa-server wheel

| Package | License (SPDX) |
|---|---|
| react, react-dom, scheduler | `MIT` |
| react-router, @remix-run/route-pattern, cookie-es | `MIT` |

The built console (`mosa_server/static`) contains minified copies of these. The minifier drops their license comments,
so `make build` writes their full license texts to `THIRD_PARTY_LICENSES.txt` next to the bundle; it ships in the
mosa-server wheel and the container image and is served at `/THIRD_PARTY_LICENSES.txt`.

## Optional, not installed by default

| Component | How it gets installed | License | Note |
|---|---|---|---|
| cl-sdk (Cortical Labs simulator) | `pip install "mosa-backend-cl[cl-sim]"` | `CC-BY-NC-4.0 AND MIT AND MIT-0 AND BSD-2-Clause AND BSD-3-Clause` (1.0.1) | **Non-commercial.** Only for trying the adapter off-device. Never bundled or redistributed by this project. |
| `cl` API on a CL1 | Pre-installed on the device by Cortical Labs | Cortical Labs CL-1 System EULA | Research and educational use; no reverse engineering. See `agents/mosa-agent-cl/NOTICE`. |

## Development only (not shipped)

pytest, hatchling, ruff, TypeScript, Vite, @vitejs/plugin-react, playwright-core: `MIT` or `Apache-2.0`.

## Policy for new dependencies

| Kind | Allowed (SPDX) |
|---|---|
| Runtime dependency of a published package | `MIT`, `BSD-2-Clause`, `BSD-3-Clause`, `Apache-2.0`, `ISC`, `PSF-2.0`, `0BSD`, `Zlib`, `CC0-1.0` |
| Not accepted as a runtime dependency | `GPL-*`, `AGPL-*`, `LGPL-*`, `SSPL-*`, `CC-BY-NC-*`, `BUSL-*`, or no stated license |

Vendor SDKs with other terms stay optional extras of an adapter package, never of mosa-core, mosa-envelope or
mosa-protocol. `make license` enforces that `cl` is imported only in `agents/mosa-agent-cl`.
