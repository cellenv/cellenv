"""The validation run: what it measures, what it refuses to measure, and the record it leaves."""
import json
from pathlib import Path

import pytest

from cellenv import load_backend
from cellenv.backends.sim import SimDevice
from cellenv.envelope import Envelope
from cellenv.runner import LocalRunner
from cellenv.templates import REGISTRY
from cellenv.templates.validation import SPEC

DECLARED = {"channel_count": 64, "calls": ["stim", "observe", "record", "close"], "layout": "grid-8x8"}


class On:
    """A backend that opens one device class, as the runner expects a backend to look."""
    def __init__(self, device_class, name="sim"):
        self.device_class, self.name = device_class, name

    def open(self, **options):
        return self.device_class(**options)


def _run(tmp_path, *, backend=None, policy=None, **params):
    r = LocalRunner(backend or load_backend("sim"), str(tmp_path), **({"policy": policy} if policy else {}))
    job = r.submit(REGISTRY["validation"], **{"baseline_s": 0.2, "round_trip_n": 10, "trials": 4,
                                              "iti_s": 0.2, "declared": DECLARED, **params})
    r.run_one(job)
    return job


def _items(job) -> dict:
    record = json.loads((Path(job.output_dir) / "validation.json").read_text())
    return {i["id"]: i for i in record["items"]}


def test_a_validation_writes_its_record_as_a_file_of_its_own(tmp_path):
    """A later run points at this file by digest, which needs it to be one file with one hash."""
    job = _run(tmp_path)
    out = Path(job.output_dir)
    assert (job.state.value, job.error) == ("COMPLETED", None)
    record = json.loads((out / "validation.json").read_text())
    assert record["spec"] == SPEC and record["verdict"] == "pass"
    listed = {f["name"]: f for f in json.loads((out / "manifest.json").read_text())["files"]}
    assert "validation.json" in listed and listed["validation.json"]["sha256"]


def test_the_round_trip_is_measured_without_stimulating(tmp_path):
    """Five hundred probe pulses would spend the probe budget many times over."""
    job = _run(tmp_path, round_trip_n=50, trials=0, decide_every_ms=100.0)
    items = _items(job)
    assert items["round_trip"]["n"] == 50 and items["round_trip"]["verdict"] == "pass"
    for key in ("median", "q1", "q3", "p99"):
        assert items["round_trip"][key] is not None
    # nothing reached the culture: the two limit probes were denied, and no trial ran
    assert not (Path(job.output_dir) / "stim_ledger.jsonl").read_text().strip()
    audit = [json.loads(line) for line in (Path(job.output_dir) / "audit.jsonl").read_text().splitlines()]
    assert [e["kind"] for e in audit if e["kind"] != "open"] == ["deny", "deny"]
    assert items["evoked"]["verdict"] == "not_run" and items["activity"]["verdict"] == "not_run"


def test_a_round_trip_slower_than_the_loop_fails_and_one_without_a_loop_is_only_recorded(tmp_path):
    assert _items(_run(tmp_path, trials=0, decide_every_ms=0.000001))["round_trip"]["verdict"] == "fail"
    bare = _items(_run(tmp_path, trials=0))["round_trip"]
    assert bare["verdict"] == "not_run" and bare["limit"] is None and bare["median"] is not None


def test_the_limits_item_asks_for_pulses_it_expects_to_be_refused(tmp_path):
    policy = Envelope(id="lab", version="1", max_amplitude_ua=2.0, max_width_us=200,
                      blocked_channels=frozenset({7}), max_charge_per_run_nc=2_000.0)
    item = _items(_run(tmp_path, policy=policy, trials=0))["limits"]
    assert item["verdict"] == "pass" and item["delivered_nc"] == 0
    assert [a["limit"] for a in item["asked"]] == ["amplitude", "width", "blocked_channel"]
    assert [a["code"] for a in item["asked"]] == ["AMPLITUDE", "WIDTH", "CHANNELS"]


def test_a_device_that_is_not_what_the_lab_declared_fails_and_is_not_stimulated(tmp_path):
    """A wrong array is a reason to stop before the culture, not a note beside the results."""
    job = _run(tmp_path, declared={**DECLARED, "layout": "hex-61", "channel_count": 61})
    items = _items(job)
    assert items["device_spec"]["verdict"] == "fail"
    assert len(items["device_spec"]["differences"]) == 2
    assert items["evoked"]["verdict"] == "not_run"
    assert "device_spec" in items["evoked"]["note"]
    assert not (Path(job.output_dir) / "stim_ledger.jsonl").read_text().strip().count("stim_delivered")


def test_without_a_declaration_there_is_nothing_to_compare(tmp_path):
    item = _items(_run(tmp_path, declared=None, trials=0))["device_spec"]
    assert item["verdict"] == "not_run" and "nothing to compare" in item["note"]


def test_the_film_item_cannot_gate_a_submission_while_no_run_carries_a_film(tmp_path):
    """Otherwise a lab whose runs name channels is left with a validation that can never pass."""
    item = _items(_run(tmp_path, trials=0))["placement"]
    assert item["verdict"] == "not_run" and item["gate"] is False
    assert json.loads((Path(_run(tmp_path, trials=0).output_dir) / "validation.json").read_text())["verdict"] == "pass"


def test_a_response_is_reported_against_sham_trials_and_never_as_a_p_value(tmp_path):
    item = _items(_run(tmp_path, trials=12, iti_s=0.2))["evoked"]
    assert item["gate"] is False and item["n"] == item["n_sham"] == 12
    assert item["difference"] > 0 and item["ci95"][0] < item["difference"] < item["ci95"][1]
    assert item["verdict"] == "pass"
    assert not any(k in ("p", "p_value", "significant") for k in item)


def test_a_culture_with_no_response_is_unclear_and_blames_nobody(tmp_path):
    class Deaf(SimDevice):
        """A device whose channels answer a pulse with nothing."""
        def stim(self, channels, pulse):
            return self.now()

    item = _items(_run(tmp_path, backend=On(Deaf), trials=12, iti_s=0.2))["evoked"]
    assert item["verdict"] == "unclear" and item["ci95"][0] <= 0
    assert "nothing about whether the device or the culture is at fault" in item["note"]


@pytest.mark.parametrize(("n", "expected"), [(0, "not_run"), (1, "not_run")])
def test_too_few_trials_to_compare_is_said_rather_than_answered(tmp_path, n, expected):
    assert _items(_run(tmp_path, trials=n))["evoked"]["verdict"] == expected


def test_a_validation_runs_the_same_in_a_process_of_its_own(tmp_path):
    """The agent runs templates isolated by default, so a validation that only works in one process is a
    validation the lab cannot use on the hardware it was written for.

    What the template needs over the pipe is the policy in force, what the guard has let through, and the
    adapter's own spec; all three are checked here through the verdict and the items they decide.
    """
    r = LocalRunner(load_backend("sim"), str(tmp_path), isolate=True)
    job = r.submit(REGISTRY["validation"], baseline_s=0.2, round_trip_n=10, trials=4, iti_s=0.2,
                   declared=DECLARED)
    r.run_one(job)
    record = json.loads((Path(job.output_dir) / "validation.json").read_text())
    items = {i["id"]: i for i in record["items"]}
    assert record["verdict"] == "pass", items
    assert items["device_spec"]["verdict"] == "pass"
    assert [a["limit"] for a in items["limits"]["asked"]] == ["amplitude", "width"]
    assert all(a["refused"] for a in items["limits"]["asked"]) and items["limits"]["delivered_nc"] == 0
    assert items["round_trip"]["p99"] is not None
    # The guard scales the policy by the culture's health, and the record names the policy the guard holds.
    assert record["policy"]["id"].startswith(json.loads((Path(job.output_dir) / "policy.json").read_text())["id"])


class Chatty(SimDevice):
    """An adapter whose `info()` answers with a sentence. Someone's will."""
    def info(self):
        return "a 64 channel array"


def test_an_adapter_that_describes_itself_in_prose_is_still_validated(tmp_path):
    """`info()` is the adapter's own, and a validation that crashes on it tells the lab nothing."""
    job = _run(tmp_path, backend=On(Chatty), declared={"channel_count": 64, "layout": None,
                                                       "calls": ["stim", "observe", "record", "close"]})
    items = _items(job)
    assert items["device_spec"]["verdict"] == "pass", items["device_spec"]
    assert items["round_trip"]["p99"] is not None


class Arrayish(SimDevice):
    """An adapter built on arrays, which answers about itself in them too."""
    def info(self):
        import numpy as np
        return {**super().info(), "firmware": np.array([1, 2]), "channel_count": np.int64(64)}


@pytest.mark.parametrize("isolate", [False, True])
def test_a_validation_finishes_on_an_adapter_that_answers_in_arrays(tmp_path, isolate):
    """Every road the numbers travel has to carry them: the result package, the pipe to an isolated
    template, and the check that a summary can be written at all. A validation that fails here leaves the
    device with no record, so every later run on it is refused as well."""
    r = LocalRunner(On(Arrayish), str(tmp_path), isolate=isolate)
    job = r.submit(REGISTRY["validation"], baseline_s=0.2, round_trip_n=10, trials=4, iti_s=0.2,
                   declared=DECLARED)
    r.run_one(job)

    assert job.state.value == "COMPLETED", job.error
    record = json.loads((Path(job.output_dir) / "validation.json").read_text())
    assert record["verdict"] == "pass"
    assert record["device"]["firmware"] == [1, 2]
