"""Many runs as tables: the columns, what the rows say, and what is left out."""
import csv
import json
from pathlib import Path

import pytest

from cellenv import LocalRunner
from cellenv.backends.sim import SimBackend
from cellenv.lake import CHANNEL_COLUMNS, RUN_COLUMNS, TRIAL_COLUMNS, LakeError, export_lake, find_runs
from cellenv.templates import get

pa = pytest.importorskip("pyarrow.parquet", reason="Parquet needs pyarrow")

PARAMS = {"channels": [27, 28], "trials": 3, "baseline_s": 1, "window_ms": 100, "iti_s": 0.2}


@pytest.fixture
def runs(tmp_path) -> Path:
    """Two finished runs of the same template in one runs folder."""
    runner = LocalRunner(SimBackend(), str(tmp_path / "runs"), device_options={"seed": 3})
    for amplitude in (1.0, 2.0):
        job = runner.submit(get("stim_response"), amplitude_ua=amplitude, **PARAMS)
        assert job.state.value == "QUEUED", job.error
        runner.run_one(job)
        assert job.state.value == "COMPLETED", job.error
    return tmp_path / "runs"


def rows(path: Path) -> list[dict]:
    if path.suffix == ".csv":
        with path.open() as fh:
            return list(csv.DictReader(fh))
    return pa.read_table(path).to_pylist()


def test_two_runs_become_rows_of_runs_trials_and_channels(runs, tmp_path):
    record = export_lake([runs], tmp_path / "lake")
    assert record["runs"] == 2 and record["skipped"] == []
    r = rows(tmp_path / "lake/runs.parquet")
    assert len(r) == 2 and {x["template"] for x in r} == {"stim_response"}
    assert sorted(x["amplitude_ua"] for x in r) == [1.0, 2.0]
    assert all(x["state"] == "COMPLETED" and x["simulated"] and x["channels"] == "27,28" for x in r)
    assert all(x["baseline_pre_hz"] and x["mean_evoked_spikes_per_trial"] is not None for x in r)
    assert all(json.loads(x["params_json"])["trials"] == 3 for x in r)

    trials = rows(tmp_path / "lake/trials.parquet")
    assert len(trials) == 6 and sorted({t["trial"] for t in trials}) == [0, 1, 2]
    assert {t["run_id"] for t in trials} == {x["run_id"] for x in r}

    channels = rows(tmp_path / "lake/channels.parquet")
    assert len(channels) == 128
    stimulated = {c["channel"] for c in channels if c["stimulated"]}
    assert stimulated == {27, 28}


def test_the_same_columns_in_the_same_order_whichever_format(runs, tmp_path):
    export_lake([runs], tmp_path / "pq")
    export_lake([runs], tmp_path / "csv", fmt="csv")
    assert pa.read_table(tmp_path / "pq/runs.parquet").column_names == list(RUN_COLUMNS)
    with (tmp_path / "csv/runs.csv").open() as fh:
        assert next(csv.reader(fh)) == list(RUN_COLUMNS)
    for name, cols in (("trials", TRIAL_COLUMNS), ("channels", CHANNEL_COLUMNS)):
        assert pa.read_table(tmp_path / f"pq/{name}.parquet").column_names == list(cols)
    pq_rows, csv_rows = rows(tmp_path / "pq/trials.parquet"), rows(tmp_path / "csv/trials.csv")
    assert [str(x["spikes"]) for x in pq_rows] == [x["spikes"] for x in csv_rows]


def test_a_run_whose_files_no_longer_match_its_manifest_is_left_out(runs, tmp_path):
    bad = sorted(runs.iterdir())[0]
    (bad / "events.jsonl").write_text('{"kind": "trial", "t_s": 1, "i": 0, "spikes": 9999}\n')
    record = export_lake([runs], tmp_path / "lake")
    assert record["runs"] == 1
    assert record["skipped"] == [{"run": str(bad), "why": "events.jsonl does not match its checksum"}]
    assert all(t["spikes"] != 9999 for t in rows(tmp_path / "lake/trials.parquet"))
    # ...unless the caller says to take it as it is
    assert export_lake([runs], tmp_path / "lake2", verify=False)["runs"] == 2


def test_a_folder_of_runs_and_a_single_run_are_both_found(runs, tmp_path):
    one = sorted(runs.iterdir())[1]
    assert find_runs([runs]) == sorted(runs.iterdir())
    assert find_runs([one]) == [one]
    assert find_runs([one, runs, one]) == [one] + [p for p in sorted(runs.iterdir()) if p != one]
    assert export_lake([one], tmp_path / "lake")["run_ids"] == [one.name.rsplit("-", 1)[-1]]


def test_what_it_refuses(runs, tmp_path):
    with pytest.raises(LakeError, match="parquet or csv"):
        export_lake([runs], tmp_path / "lake", fmt="arrow")
    (tmp_path / "empty").mkdir()
    with pytest.raises(LakeError, match="no result package"):
        export_lake([tmp_path / "empty"], tmp_path / "lake")


def test_the_record_beside_the_tables_says_what_went_in(runs, tmp_path):
    export_lake([runs], tmp_path / "lake")
    record = json.loads((tmp_path / "lake/lake.json").read_text())
    assert record["spec"] == "cellenv-lake/1" and record["format"] == "parquet"
    assert record["tables"]["trials"] == {"file": "trials.parquet", "rows": 6}
    assert len(record["run_ids"]) == 2 and record["studies"] == []
