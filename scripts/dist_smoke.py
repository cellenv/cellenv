"""Install the built wheels into a fresh virtualenv and walk the README quickstart and the examples.

    uv run python scripts/dist_smoke.py                 # builds wheels first
    uv run python scripts/dist_smoke.py --dist dist     # use wheels already in dist/

Catches what workspace tests cannot: a module left out of a wheel, a missing dependency, an entry point
that does not resolve, a README command that no longer works. Runs from a temp folder, outside the repo,
so nothing is imported from the source tree.
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ["packages/cellenv-envelope", "packages/cellenv-core", "packages/cellenv-protocol", "services/server"]
DISTS = ["cellenv-envelope", "cellenv", "cellenv-protocol", "cellenv-server"]


def sh(*cmd, cwd=None, env=None, check=True) -> subprocess.CompletedProcess:
    print("$", " ".join(str(c) for c in cmd), flush=True)
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, text=True, capture_output=True)
    out = (r.stdout + r.stderr).strip()
    if out:
        print("  " + out.replace("\n", "\n  ")[-3000:])
    if check and r.returncode != 0:
        sys.exit(f"dist-smoke: FAILED ({r.returncode}): {' '.join(str(c) for c in cmd)}")
    return r


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", help="folder with built wheels (default: build into a temp folder)")
    ap.add_argument("--python", default=sys.executable, help="interpreter for the fresh venv")
    a = ap.parse_args()

    work = Path(tempfile.mkdtemp(prefix="cellenv-smoke-"))
    dist = Path(a.dist).resolve() if a.dist else work / "dist"
    if not a.dist:
        for p in PACKAGES:
            sh("uv", "build", "--wheel", "--out-dir", dist, ROOT / p)
    wheels = sorted(dist.glob("*.whl"))
    if not wheels:
        sys.exit(f"dist-smoke: no wheels in {dist}")

    venv = work / "venv"
    sh("uv", "venv", "--python", a.python, venv)
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    bin_ = py.parent

    def exe(name: str) -> Path:
        return bin_ / (f"{name}.exe" if os.name == "nt" else name)

    # Only our packages come from dist/; their dependencies come from the index, as for a user.
    sh("uv", "pip", "install", "--python", py, "--find-links", dist, *DISTS)

    env = {**os.environ, "CELLENV_RUNS_DIR": str(work / "runs"), "CELLENV_CONFIG": str(work / "config.json")}
    env.pop("CELLENV_URL", None)
    env.pop("VIRTUAL_ENV", None)
    run_dir = work / "cwd"
    run_dir.mkdir()
    cellenv = exe("cellenv")

    # README quickstart, verbatim in spirit
    sh(cellenv, "--version", cwd=run_dir, env=env)
    sh(cellenv, "doctor", cwd=run_dir, env=env)
    sh(cellenv, "templates", cwd=run_dir, env=env)
    sh(cellenv, "terms", cwd=run_dir, env=env)
    sh(cellenv, "run", "stim_response", "-P", "channels=[27,28]", "-P", "trials=5", "-P", "baseline_s=1", "--seed", "1",
       cwd=run_dir, env=env)
    sh(cellenv, "runs", cwd=run_dir, env=env)
    sh(cellenv, "export", next((work / "runs").glob("stim_response-*")), "-o", "run.zip", cwd=run_dir, env=env)
    r = sh(cellenv, "run", "stim_response", "-P", "channels=[27]", "-P", "amplitude_ua=9", cwd=run_dir, env=env, check=False)
    if r.returncode != 2 or "Traceback" in r.stderr:
        sys.exit("dist-smoke: invalid parameters should exit 2 with a readable message")
    sh(exe("cellenv-envelope"), "show", ROOT / "examples/policies/lab-policy.example.json", "--health", "0.6",
       cwd=run_dir, env=env)

    # examples, run as files outside the repo with an isolated interpreter
    ex = run_dir / "examples"
    shutil.copytree(ROOT / "examples", ex, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("01_quickstart.py", "02_custom_template.py", "03_safety_envelope.py"):
        sh(py, "-I", ex / name, cwd=run_dir, env=env)
    for mode in ((), ("--isolate",)):
        sh(cellenv, "run", "paired_pulse", "-t", ex / "02_custom_template.py", "-P", "channels=[10]", "-P", "pairs=2",
           *mode, cwd=run_dir, env=env)

    # server + client
    port = free_port()
    senv = {**env, "CELLENV_PORT": str(port), "CELLENV_DATA_DIR": str(work / "data"), "CELLENV_LOG_LEVEL": "WARNING"}
    server = subprocess.Popen([str(exe("cellenv-server"))], cwd=run_dir, env=senv,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        url = f"http://127.0.0.1:{port}"
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/api/v1/health", timeout=1)
                break
            except OSError:
                if server.poll() is not None:
                    sys.exit("dist-smoke: server exited:\n" + (server.stdout.read() if server.stdout else ""))
                time.sleep(0.5)
        else:
            server.terminate()
            sys.exit("dist-smoke: server did not become healthy:\n" + (server.communicate(timeout=10)[0] or ""))
        sh(py, "-I", ex / "04_server_client.py", cwd=run_dir, env={**env, "CELLENV_URL": url})
    finally:
        server.terminate()
        try:
            server.wait(10)
        except subprocess.TimeoutExpired:
            server.kill()

    shutil.rmtree(work, ignore_errors=True)
    print("dist-smoke: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
