"""Regenerate the README screenshots in docs/assets from real command output.

    uv run python scripts/docs/screenshots.py            # terminal shots
    uv run python scripts/docs/screenshots.py --web      # also the live playground Space

Every line in the images is what the commands printed in a fresh folder. Needs Chrome (scripts/docs/shot.mjs).
"""
from __future__ import annotations

import argparse
import html
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "docs" / "assets"
BIN = Path(sys.executable).parent
POLICY = ROOT / "examples" / "policies" / "lab-policy.example.json"

SHOTS = {
    "quickstart": [
        "cellenv run stim_response -P 'channels=[27,28]' -P trials=20 --seed 1",
        "cellenv show {last}",
    ],
    "safety": [
        "cellenv run stim_response -P 'channels=[27]' -P amplitude_ua=9 -P foo=1",
        "cellenv run stim_response -P 'channels=[0,1]' --policy lab-policy.json",
        "cellenv run stim_response -P 'channels=[27,28]' -P amplitude_ua=2 --policy lab-policy.json --health 0.6",
        "cellenv-envelope show lab-policy.json --health 0.6 | head -8",
    ],
    "templates": [
        "cellenv templates",
        "cellenv doctor",
    ],
}

CSS = """body{margin:0;background:#0f172a;font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;color:#e2e8f0}
.win{margin:0;border-radius:10px;overflow:hidden;background:#0b1220}
.bar{background:#1e293b;padding:9px 12px;display:flex;gap:7px}.bar i{width:12px;height:12px;border-radius:50%;display:block}
pre{margin:0;padding:16px 20px;white-space:pre-wrap;word-break:break-all}
.p{color:#22c55e}.c{color:#f8fafc;font-weight:600}.e{color:#fca5a5}.o{color:#cbd5e1}"""


def run(cmd: str, cwd: Path, env: dict) -> tuple[str, str]:
    r = subprocess.run(cmd, shell=True, cwd=cwd, env=env, capture_output=True, text=True)
    return r.stdout, r.stderr


def page(lines: list[tuple[str, str]]) -> str:
    body = "".join(f'<span class="{k}">{html.escape(t)}</span>' for k, t in lines)
    dots = "".join(f'<i style="background:{c}"></i>' for c in ("#ef4444", "#f59e0b", "#22c55e"))
    return f"<html><head><style>{CSS}</style></head><body><div class='win'><div class='bar'>{dots}</div><pre>{body}</pre></div></body></html>"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--web", action="store_true")
    a = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="cellenv-shots-"))
    shutil.copy(POLICY, work / "lab-policy.json")
    env = {**os.environ, "PATH": f"{BIN}{os.pathsep}{os.environ['PATH']}", "CELLENV_CONFIG": str(work / "none.json"),
           "CELLENV_RUNS_DIR": "cellenv-runs", "COLUMNS": "100"}
    env.pop("CELLENV_URL", None)
    for name, cmds in SHOTS.items():
        lines: list[tuple[str, str]] = []
        last = ""
        for cmd in cmds:
            cmd = cmd.format(last=last)
            out, err = run(cmd, work, env)
            m = re.search(r"^COMPLETED\s+(\w+)", out, re.M)
            if m:
                last = m.group(1)[:8]
            out = out.replace(str(work) + "/", "").replace(str(BIN) + "/", "").replace(sys.executable, "python")
            out = re.sub(r"\(/[^)]*\.venv/bin/python\)", "", out)
            lines += [("p", "$ "), ("c", cmd + "\n")]
            if err.strip():
                lines.append(("e", err.replace(str(work) + "/", "")))
            if out.strip():
                lines.append(("o", out))
            lines.append(("o", "\n"))
        f = work / f"{name}.html"
        f.write_text(page(lines[:-1]))
        subprocess.run(["node", str(ROOT / "scripts/docs/shot.mjs"), str(f), str(ASSETS / f"{name}.png"), "860", ".win"], check=True)
        print("wrote", ASSETS / f"{name}.png", "|", "; ".join(shlex.split(c)[0] for c in cmds))
    if a.web:
        subprocess.run(["node", str(ROOT / "scripts/docs/shot.mjs"), "https://cellenv-envelope-playground.static.hf.space/index.html",
                        str(ASSETS / "playground.png"), "1240"], check=True)
        print("wrote", ASSETS / "playground.png")
    shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
