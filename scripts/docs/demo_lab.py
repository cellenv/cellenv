"""Fill a data directory with nine days of a simulated culture, for the console screenshots.

    uv run python scripts/docs/demo_lab.py /tmp/demo-lab
    CELLENV_DATA_DIR=/tmp/demo-lab CELLENV_POLICY_FILE=examples/policies/lab-policy.example.json uv run cellenv-server

Every run is a real run of the server on the built-in simulator. Only the clock is moved: each day is a process of its
own with `time.time` set back, and one of them is killed during a run, so the interrupted run is a real one too.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "examples" / "policies" / "lab-policy.example.json"


def sr(amplitude: float, width: int, trials: int, channels: tuple[int, ...] = (27, 28, 35, 36)) -> dict:
    return {"template": "stim_response", "params": {"channels": list(channels), "amplitude_ua": amplitude, "width_us": width,
                                                    "trials": trials, "iti_s": 1.0, "window_ms": 100, "baseline_s": 5}}


CLAMP = {"template": "activity_clamp", "params": {"channels": [27, 28], "sense_channels": [35, 36], "amplitude_ua": 1.5,
                                                  "width_us": 200, "duration_s": 60, "target_spikes": 3, "baseline_s": 5}}
BASELINE = {"template": "baseline", "params": {}}
KILLED = "killed"      # the run after this marker is cut off by ending the process
# days ago -> what ran
WEEK: dict[int, list] = {
    8: [BASELINE, sr(1.0, 200, 200), sr(1.5, 200, 400), sr(2.0, 200, 500)],
    7: [sr(1.5, 300, 500), sr(2.0, 300, 500), CLAMP, sr(2.0, 200, 500)],
    6: [sr(2.0, 400, 500), sr(2.0, 300, 500), sr(2.5, 300, 500), sr(1.5, 400, 500)],
    5: [sr(2.0, 400, 500), KILLED, sr(2.5, 400, 400)],
    3: [BASELINE, sr(1.0, 200, 500)],
    2: [sr(1.0, 400, 500), sr(1.5, 300, 500), CLAMP],
    1: [sr(2.0, 300, 500), sr(2.0, 400, 500), sr(1.5, 400, 500)],
    0: [sr(1.5, 200, 500), sr(2.0, 300, 500)],
}


def one_day(data: Path, days_ago: int) -> None:
    real = time.time
    time.time = lambda: real() - days_ago * 86400          # before cellenv is imported: it keeps references to the clock
    from fastapi.testclient import TestClient

    from cellenv_server.core.config import Settings
    from cellenv_server.main import create_app

    with TestClient(create_app(Settings(data_dir=data, policy_file=POLICY, log_format="text"))) as c:
        kill = False
        for body in WEEK[days_ago]:
            if body is KILLED:
                kill = True
                continue
            job = c.post("/api/v1/jobs", json=body, headers={"Idempotency-Key": uuid.uuid4().hex}).json()
            while job["state"] in ("QUEUED", "ASSIGNED", "RUNNING"):
                if kill and (job.get("progress") or {}).get("done", 0) >= 100:
                    os._exit(0)
                time.sleep(0.002 if kill else 0.05)
                job = c.get(f"/api/v1/jobs/{job['id']}").json()
            print(f"{days_ago} days ago: {job['template']} {job['state']} {job['error'] or ''}")


def main() -> int:
    data = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 3:
        one_day(data, int(sys.argv[2]))
        return 0
    if data.exists():
        sys.exit(f"{data} already exists")
    for days_ago in sorted(WEEK, reverse=True):
        subprocess.run([sys.executable, __file__, str(data), str(days_ago)], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
