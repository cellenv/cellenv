import importlib.util
import json
import os
import pathlib

import pytest

os.environ.setdefault("CL_SDK_ACCELERATED_TIME", "1")
os.environ.setdefault("CL_SDK_VISUALISATION", "0")
os.environ.setdefault("CL_SDK_WEBSOCKET", "0")
from cellenv import JobState, LocalRunner, load_backend
from cellenv.templates import StimResponse

# Cortical Labs' simulator is an optional extra (`cellenv-cl[cl-sim]`): without it there is nothing for the
# templates to run on. agents-ci installs it, so the run below is still checked on every push.
needs_cl_sdk = pytest.mark.skipif(importlib.util.find_spec("cl") is None,
                                  reason="cl-sdk is not installed (pip install cellenv-cl[cl-sim])")


def test_backend_discovered_by_entry_point():
    assert load_backend("cl").name == "cl"


@needs_cl_sdk
def test_same_template_runs_on_cl_sdk(tmp_path):
    r = LocalRunner(load_backend("cl"), str(tmp_path))
    r.submit(StimResponse, channels=[27, 28], trials=10, iti_s=0.5, baseline_s=2, record=True)
    job = r.run_all()[0]
    assert job.state is JobState.COMPLETED, job.error
    man = json.loads((pathlib.Path(job.output_dir) / "manifest.json").read_text())
    assert man["device"]["backend"] == "cl" and man["simulated"] is True
    assert any(f["name"].endswith(".h5") for f in man["files"])
    assert job.summary["trials"] == 10
