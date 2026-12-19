"""Run a built-in template on the simulator from Python, then read the result package.

    python examples/01_quickstart.py

No hardware and no server: the simulator ships with `pip install cellenv`.
"""
import json
import tempfile
from pathlib import Path

from cellenv import LocalRunner, load_backend
from cellenv.templates import get

out = Path(tempfile.mkdtemp(prefix="cellenv-quickstart-"))
runner = LocalRunner(load_backend("sim"), out_root=str(out), device_options={"seed": 1})

template = get("stim_response")
job = runner.submit(template, channels=[27, 28], trials=10, baseline_s=2)
print("submitted:", job.id, job.state.value)          # QUEUED, or REJECTED with a reason

job = runner.run_all()[0]
print("finished: ", job.state.value)
print("summary:  ", json.dumps(job.summary)[:200], "...")

manifest = json.loads((Path(job.output_dir) / "manifest.json").read_text())
print("simulated:", manifest["simulated"], "| charge:", manifest["total_charge_nc"], "nC")
print("files:    ", [f["name"] for f in manifest["files"]])
assert job.state.value == "COMPLETED"
