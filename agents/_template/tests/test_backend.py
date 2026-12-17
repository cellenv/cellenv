import pytest

pytest.skip("template: implement the device first", allow_module_level=True)

from mosa import LocalRunner, JobState, load_backend  # noqa: E402
from mosa.templates import REGISTRY  # noqa: E402


def test_standard_templates_run(tmp_path):
    r = LocalRunner(load_backend("example"), out_root=str(tmp_path))
    for tpl, params in ((REGISTRY["baseline"], {"duration_s": 2}),
                        (REGISTRY["stim_response"], {"channels": [27], "trials": 3})):
        job = r.submit(tpl, **params)
        r.run_one(job)
        assert job.state == JobState.COMPLETED, job.error
