"""The replay adapter: a recording handed back as a device."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from cellenv import calibration, cli
from cellenv.backends import load_backend
from cellenv.backends.replay import CannotStimulate, NotARecording, RecordingExhausted, ReplayDevice
from cellenv.backends.sim import SimDevice
from cellenv.envelope import Pulse

PULSE = Pulse(width_us=200, amplitude_ua=1.0)


def _recording(tmp_path, *, layout="grid-8x8", seed=2, stims=2, windows=6) -> tuple[str, SimDevice, list]:
    """A short recording from the simulator, and the spikes it holds, for comparing a replay against."""
    dev = SimDevice(seed=seed, layout=layout)
    dev.start_recording(str(tmp_path / "spikes"))
    seen = []
    for i in range(windows):
        if i < stims:
            dev.stim([0], PULSE)
        seen.append(dev.observe(0.1))
    path = dev.stop_recording()
    return path, dev, seen


def test_a_replay_hands_back_the_spikes_that_were_recorded(tmp_path):
    path, _, seen = _recording(tmp_path)
    rep = ReplayDevice(path)
    assert rep.start_s == 0.0                                 # the recording's own clock, as the device had it
    counts = np.zeros(rep.channel_count)
    for _ in range(6):
        counts += rep.observe(0.1).counts
    assert list(counts) == list(sum(w.counts for w in seen))   # the same spikes, on the same channels
    assert rep.now() >= rep.end_s


def test_a_window_holds_the_events_of_that_window_and_the_clock_moves_with_it(tmp_path):
    path, _, _ = _recording(tmp_path)
    rep = ReplayDevice(path)
    w = rep.observe(0.25)
    assert w.start_s == pytest.approx(rep.start_s) and w.end_s == pytest.approx(rep.start_s + 0.25)
    assert all(w.start_s <= t < w.end_s for t, _ in w.events)
    assert int(w.counts.sum()) == len(w.events)
    assert rep.now() == pytest.approx(w.end_s)


def test_asking_for_more_than_was_recorded_fails_rather_than_answering_with_silence(tmp_path):
    """Quiet windows would come back through the analysis looking exactly like a real low firing rate."""
    path, _, _ = _recording(tmp_path)
    rep = ReplayDevice(path)
    with pytest.raises(RecordingExhausted, match=r"read to 10\.000 s"):
        rep.observe(10.0)
    assert rep.exhausted and rep.info()["exhausted"] is True


def test_the_quiet_windows_past_the_end_can_be_asked_for_on_purpose(tmp_path):
    path, _, _ = _recording(tmp_path)
    rep = ReplayDevice(path, allow_short=True)
    rep.observe(10.0)
    assert int(rep.observe(1.0).counts.sum()) == 0          # past the end, and asked for


def test_a_recording_covers_the_silence_at_its_end_too(tmp_path):
    """The last spike is not the end of a recording: a quiet stretch was recorded, not missing."""
    dev = SimDevice(seed=3)
    dev.start_recording(str(tmp_path / "spikes"))
    dev.observe(1.0)
    last = float(max(t for t, _ in dev._rec_events))
    dev.base = dev.base * 0.0                                # nothing fires for the rest of the recording
    dev.observe(1.0)
    path = dev.stop_recording()

    rep = ReplayDevice(path)
    assert rep.spans_recorded and rep.info()["recorded_span_known"] is True
    assert rep.end_s == pytest.approx(2.0, abs=1e-6) and last < 1.5
    rep.observe(1.9)                                         # inside the recording, silence included
    assert not rep.exhausted


def test_a_run_longer_than_the_recording_fails_with_both_lengths(tmp_path, capsys):
    path, _, _ = _recording(tmp_path)                        # 0.6 s
    code = cli.main(["run", "baseline", "-p", '{"duration_s": 20.0}', "--backend", "replay",
                     "-O", f"path={path}", "--out", str(tmp_path / "runs")])
    out = capsys.readouterr().out
    assert code != 0 and "FAILED" in out
    assert "holds 0.600 s" in out and "silence that was never recorded" in out


def test_a_replay_of_a_real_recording_is_not_reported_as_simulated(tmp_path):
    """Nothing is delivered either way; whether the data came from a culture is a different question."""
    path, _, _ = _recording(tmp_path)
    with np.load(path, allow_pickle=False) as z:
        payload = {k: z[k] for k in z.files}
    spec = json.loads(str(payload["device_spec"]))
    spec["is_simulated"], spec["model"] = False, "real-rig/1"
    payload["device_spec"] = np.array(json.dumps(spec))
    np.savez_compressed(path, **payload)

    rep = ReplayDevice(path)
    assert rep.is_simulated is False and rep.info()["simulated"] is False
    assert rep.spec().is_simulated is False
    assert "stim" not in rep.spec().calls                    # what a replay cannot do is said here
    report = calibration.check("replay", options={"path": path}, with_settle=False)
    assert report["delivered"]["pulses"] == 0                # and so it still needs no --channel or --yes


def test_a_recording_with_no_spec_is_not_claimed_to_be_simulated_either(tmp_path):
    path = tmp_path / "bare.npz"
    np.savez_compressed(path, spike_t=np.array([0.1]), spike_ch=np.array([0]))
    rep = ReplayDevice(path)
    assert rep.is_simulated is False
    assert any("not recorded" in n for n in rep.spec().notes)


@pytest.mark.parametrize(("payload", "message"), [
    ({"spike_t": np.array([0.1, 0.2]), "spike_ch": np.array([0])}, "every spike needs both"),
    ({"spike_t": np.array([0.1, np.nan]), "spike_ch": np.array([0, 1])}, "not numbers"),
    ({"spike_t": np.array([0.1]), "spike_ch": np.array([-2])}, "whole numbers from 0"),
    ({"spike_t": np.array([0.1]), "spike_ch": np.array([0.5])}, "whole numbers from 0"),
    ({"spike_t": np.array([0.1]), "spike_ch": np.array([0]),
      "recorded_span": np.array([2.0, 1.0])}, "not a \\[from, to\\] pair"),
])
def test_a_recording_that_cannot_be_read_is_refused_when_it_is_opened(tmp_path, payload, message):
    """Found at the door, not halfway through a run that is already going."""
    path = tmp_path / "bad.npz"
    np.savez_compressed(path, **payload)
    with pytest.raises(NotARecording, match=message):
        ReplayDevice(path)


def test_a_truncated_recording_is_a_message_and_not_a_traceback(tmp_path, capsys):
    path, _, _ = _recording(tmp_path)
    data = Path(path).read_bytes()
    Path(path).write_bytes(data[:len(data) // 2])
    with pytest.raises(NotARecording, match="could not be read as a recording"):
        ReplayDevice(path)
    assert cli.main(["backend", "spec", "replay", "-O", f"path={path}"]) == 2
    assert "could not be read as a recording" in capsys.readouterr().err


def test_a_replay_refuses_to_stimulate_and_says_what_it_has_instead(tmp_path):
    path, _, _ = _recording(tmp_path, stims=1)
    rep = ReplayDevice(path)
    with pytest.raises(CannotStimulate, match="cannot stimulate"):
        rep.stim([0], PULSE)
    with pytest.raises(CannotStimulate, match="1 pulse went out"):
        rep.stim([0], PULSE)
    assert rep.pulses() == [(0.0, 0)]


def test_a_replay_says_which_device_the_recording_came_from(tmp_path):
    path, dev, _ = _recording(tmp_path, layout="hex-61")
    spec = ReplayDevice(path).spec()
    assert spec.backend == "replay"
    assert spec.model == "cellenv-replay/1 of cellenv-poisson-hex-61/1"
    assert spec.channel_count == 61
    assert spec.electrodes == dev.spec().electrodes           # the array it was recorded on
    assert spec.calls == ["observe", "record", "close"]       # and no stim, because it cannot
    assert spec.is_simulated and not spec.measured
    assert any("cannot" in n for n in spec.notes)
    assert any("not something a replay can show" in n for n in spec.notes)


def test_a_recording_without_a_spec_counts_the_channels_it_saw_and_calls_that_a_floor(tmp_path):
    path = tmp_path / "bare.npz"
    np.savez_compressed(path, spike_t=np.array([0.1, 0.2, 0.3]), spike_ch=np.array([0, 3, 3]))
    rep = ReplayDevice(path, allow_short=True)   # its end is its last spike, so read a little past it
    assert rep.channel_count == 4                             # 0 to 3; a site that never fired is not there
    spec = rep.spec()
    assert spec.electrodes == [] and spec.settle_ms is None
    assert any("layout is unknown" in n and "floor" in n for n in spec.notes)
    assert int(rep.observe(0.4).counts.sum()) == 3


def test_a_channel_count_can_be_given_when_the_recording_does_not_know_it(tmp_path):
    path = tmp_path / "bare.npz"
    np.savez_compressed(path, spike_t=np.array([0.1]), spike_ch=np.array([2]))
    assert ReplayDevice(path, channel_count=64).channel_count == 64


def test_a_copy_of_a_recording_is_a_copy_spec_and_all(tmp_path):
    path, _, _ = _recording(tmp_path, layout="mea-60")
    rep = ReplayDevice(path)
    rep.start_recording(str(tmp_path / "copy"))
    rep.observe(0.3)
    copied = rep.stop_recording()
    again = ReplayDevice(copied)
    assert again.spec().model == rep.spec().model
    assert again.channel_count == 60
    assert np.array_equal(again.spike_t, rep.spike_t)


@pytest.mark.parametrize(("make", "message"), [
    (lambda p: p / "nope.npz", "no recording at"),
    (lambda p: p, "holds no .npz recording"),
])
def test_what_is_not_a_recording_is_said_to_be_not_a_recording(tmp_path, make, message):
    with pytest.raises(NotARecording, match=message):
        ReplayDevice(make(tmp_path))


def test_an_npz_without_spikes_is_not_a_cellenv_recording(tmp_path):
    path = tmp_path / "other.npz"
    np.savez_compressed(path, something_else=np.arange(3))
    with pytest.raises(NotARecording, match="no spike_t"):
        ReplayDevice(path)


def test_a_run_folder_with_a_recording_in_it_can_be_opened_by_folder(tmp_path):
    _recording(tmp_path)
    rep = ReplayDevice(tmp_path)
    assert rep.path.name == "spikes.npz"
    assert rep.spike_t.size > 0


def test_the_backend_asks_for_the_recording_it_needs():
    with pytest.raises(NotARecording, match="-O path="):
        load_backend("replay").open()


# ---------- what a replay is for ----------

def test_the_same_analysis_over_the_same_recording_gives_the_same_answer(tmp_path, capsys):
    """A result that can be had again from the recording is a result someone else can check."""
    dev = SimDevice(seed=9)
    dev.start_recording(str(tmp_path / "spikes"))
    for _ in range(10):
        dev.observe(0.1)
    path = dev.stop_recording()

    summaries = []
    for i in range(2):
        assert cli.main(["run", "baseline", "-p", '{"duration_s": 1.0}', "--backend", "replay",
                         "-O", f"path={path}", "--out", str(tmp_path / f"runs{i}"), "--json"]) == 0
        done = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        result = json.loads((Path(done["output"]) / "cellenv_result.json").read_text())
        summaries.append(result["summary"])
    first, second = summaries
    assert first["per_channel_hz"] == second["per_channel_hz"]
    assert first["mean_rate_hz"] == second["mean_rate_hz"]
    assert first["active_channels"] > 0


def test_a_template_that_stimulates_fails_on_a_replay_with_the_reason(tmp_path, capsys):
    path, _, _ = _recording(tmp_path, windows=120)           # long enough that the baseline is not the fault
    cli.main(["run", "stim_response", "-p", '{"channels":[0],"trials":2}', "--backend", "replay",
              "-O", f"path={path}", "--out", str(tmp_path / "runs")])
    out = capsys.readouterr().out
    assert "FAILED" in out and "cannot stimulate" in out


def test_a_check_of_a_replay_reports_what_it_is_and_measures_nothing(tmp_path, capsys):
    path, _, _ = _recording(tmp_path)
    code = cli.main(["backend", "check", "replay", "-O", f"path={path}", "--no-settle"])
    out = capsys.readouterr().out
    assert code == 2                                    # nothing could be measured, so this is not a pass
    assert "observe, record, close" in out
    assert "round trip not measured" in out
    assert "does not list stim" in out                   # and so nothing was delivered to find out


def test_a_replay_delivers_nothing_so_a_check_needs_no_confirmation(tmp_path):
    path, _, _ = _recording(tmp_path)
    report = calibration.check("replay", options={"path": path}, with_settle=False)
    assert report["delivered"]["pulses"] == 0
    assert report["spec"]["is_simulated"] is True
    assert report["measured"]["round_trip_ms"] is None


def test_reading_past_the_end_on_purpose_is_written_down_in_the_result(tmp_path, capsys):
    """Otherwise a tenth of the firing rate sits in a package with nothing to say why."""
    path, _, _ = _recording(tmp_path)                        # 0.6 s
    assert cli.main(["run", "baseline", "-p", '{"duration_s": 6.0}', "--backend", "replay",
                     "-O", f"path={path}", "-O", "allow_short=true",
                     "--out", str(tmp_path / "runs"), "--json"]) == 0
    done = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    manifest = json.loads((Path(done["output"]) / "manifest.json").read_text())
    device = manifest["device"]
    assert device["allow_short"] is True                     # asked for, and kept
    assert device["exhausted"] is True                       # as the device stood at the end of the run
    assert device["played_s"] > 0.6


def test_a_channel_count_below_the_recording_is_refused_rather_than_dropping_spikes(tmp_path):
    path, _, _ = _recording(tmp_path)
    with pytest.raises(NotARecording, match="would drop the rest"):
        ReplayDevice(path, channel_count=8)


def test_an_older_recording_without_a_span_says_how_to_read_its_last_moment(tmp_path):
    """Its end is its last spike, so the honest answer names the way round it."""
    path = tmp_path / "old.npz"
    np.savez_compressed(path, spike_t=np.array([0.1, 1.989]), spike_ch=np.array([0, 1]))
    rep = ReplayDevice(path)
    with pytest.raises(RecordingExhausted, match="allow_short=true"):
        rep.observe(2.0)
    assert "its end is its last spike" in str(rep.spec().notes)


@pytest.mark.parametrize(("option", "message"), [
    ({"start_s": "abc"}, "a time in seconds"),
    ({"channel_count": "x"}, "a whole number of channels"),
])
def test_an_option_of_the_wrong_kind_is_answered_when_the_recording_is_opened(tmp_path, option, message):
    path, _, _ = _recording(tmp_path)
    with pytest.raises(NotARecording, match=message):
        ReplayDevice(path, **option)


def test_a_device_option_that_is_a_secret_is_not_printed_or_written_down(tmp_path, capsys, monkeypatch):
    """An adapter's options carry tokens and passwords, and a failed open is printed, packaged and sent on."""
    secret = "TEST-SECRET-123"

    class _Offline:
        def __init__(self, host, token):
            raise RuntimeError("rig is offline")

    class _Backend:
        name = "rig"
        device_class = _Offline

        def open(self, **options):
            return _Offline(**options)

    monkeypatch.setattr("cellenv.backends.load_backend", lambda name: _Backend())
    code = cli.main(["run", "baseline", "--backend", "rig", "-O", "host=rig.local",
                     "-O", f"token={secret}", "--out", str(tmp_path / "runs"), "--json"])
    seen = capsys.readouterr()
    assert code != 0
    assert "could not be opened with host, token" in seen.out + seen.err   # the names
    assert "rig is offline" in seen.out + seen.err                         # and what happened
    assert secret not in seen.out + seen.err                               # but never the value
    for f in (tmp_path / "runs").rglob("*"):
        if f.is_file():
            assert secret not in f.read_text(errors="replace"), f


def test_a_result_says_which_recording_it_came_from_and_not_where_it_sat(tmp_path):
    """A result package is made to be shared, and a path carries whoever's home directory it was in."""
    path, _, _ = _recording(tmp_path)
    rep = ReplayDevice(path)
    info = rep.info()
    assert info["source"] == "spikes.npz" and str(tmp_path) not in json.dumps(info)
    assert info["source_sha256"] == hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert str(tmp_path) not in json.dumps(rep.spec().as_dict())   # nor in the notes
