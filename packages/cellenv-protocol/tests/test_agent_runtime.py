"""The three promises in the agent's own docstring, checked without a gateway or a device.

The agent is the part of Cellenv that stands next to a culture: it decides what actually reaches the
hardware, and it holds the only copy of a result until the gateway has it. Its module docstring makes three
promises -- its own safety check is final, a run does not depend on the connection, and it stops by itself
when the lease ends -- and until now the lab stack exercised only the path where all three hold. These
tests drive the agent directly, with a socket that records what was sent and a connection that can be taken
away mid-run.
"""
from __future__ import annotations

import json
import tarfile
import threading
import time

import pytest

from cellenv.envelope import Policy
from cellenv_protocol import agent as agent_mod
from cellenv_protocol.agent import Agent, AgentConfig
from cellenv_protocol.messages import decode

PERMISSIVE = Policy(id="lab", version="test", max_amplitude_ua=3.0, max_charge_per_run_nc=5_000.0).to_dict()


class FakeWS:
    """Stands in for the control socket: keeps what the agent sent, and can break like a real one."""

    def __init__(self, fail: bool = False) -> None:
        self.sent: list[dict] = []
        self.fail = fail

    def send(self, raw: str) -> None:
        if self.fail:
            raise OSError("connection reset")
        self.sent.append(decode(raw, expect_from="agent"))

    def of_type(self, t: str) -> list[dict]:
        return [m for m in self.sent if m["type"] == t]


def make_agent(tmp_path, **policy) -> tuple[Agent, FakeWS]:
    device = Policy(id="device", version="test", **{"max_amplitude_ua": 3.0, **policy})
    cfg = AgentConfig(gateway="http://127.0.0.1:8700", token="tok", backend="sim",
                      device_policy=device, work_dir=tmp_path / "agent-data")
    a = Agent(cfg)
    ws = FakeWS()
    a._ws = ws
    return a, ws


class On:
    """A backend that opens one device class, as the agent expects a backend to look."""
    def __init__(self, device_class, name="sim"):
        self.device_class, self.name = device_class, name

    def open(self, **options):
        return self.device_class(**options)


def assign(**over) -> dict:
    msg = {"type": "assign", "run_id": "run-1", "job_id": "job-1", "template": "stim_response",
           "version": "1", "params": {"channels": [1], "trials": 2, "iti_s": 0.2, "amplitude_ua": 1.5},
           "culture_id": "c1", "health": 1.0, "policy": PERMISSIVE, "lease_until": time.time() + 120}
    msg.update(over)
    return msg


def version_of(template: str) -> str:
    from cellenv.templates import REGISTRY
    return REGISTRY[template].version


# ---------- the agent's own check is final ----------

def test_the_agent_refuses_what_its_own_device_limits_deny_however_permissive_the_gateway_was(tmp_path):
    """The gateway sent a policy that allows 3 uA. This device does not, and the device is where the
    current goes, so its answer is the one that counts."""
    a, ws = make_agent(tmp_path, max_amplitude_ua=0.5)
    a._run(assign(version=version_of("stim_response")))

    assert ws.of_type("ack") == []
    reject = ws.of_type("reject")[0]
    assert reject["code"] == "SAFETY_ENVELOPE"
    assert reject["reason"].startswith("AMPLITUDE") and "0.5" in reject["reason"], \
        "the gateway is told which limit stopped it and where the ceiling was, not just that one bit"
    assert not list(a.outbox.glob("*")), "nothing ran, so there is nothing to deliver"


def test_a_policy_that_cannot_be_enforced_is_refused_before_anything_runs(tmp_path):
    a, ws = make_agent(tmp_path)
    a._run(assign(policy={**PERMISSIVE, "max_width_us": 0}, version=version_of("stim_response")))

    reject = ws.of_type("reject")[0]
    assert reject["code"] == "SPEC_INVALID" and "max_width_us" in reject["reason"]


def test_a_template_the_agent_does_not_have_is_refused_by_name_and_version(tmp_path):
    a, ws = make_agent(tmp_path)
    a._run(assign(template="stim_response", version="99"))
    a._run(assign(template="not_installed", version="1", run_id="run-2"))

    codes = [m["code"] for m in ws.of_type("reject")]
    assert codes == ["TEMPLATE_MISMATCH", "TEMPLATE_MISMATCH"]
    assert "asked for @99" in ws.of_type("reject")[0]["reason"]


def test_a_second_assignment_while_one_is_running_is_refused_rather_than_queued(tmp_path):
    """One agent, one device, one culture: a queued second job would be a second current through it."""
    a, ws = make_agent(tmp_path)
    a._current = {"run_id": "run-1", "cancel": None, "lease_until": time.time() + 60}
    a._handle(assign(run_id="run-2"))

    reject = ws.of_type("reject")[0]
    assert (reject["run_id"], reject["code"]) == ("run-2", "BUSY")


# ---------- the lease ends the run, not the gateway ----------

def test_a_lease_that_has_already_ended_stops_the_run_without_the_gateway_saying_so(tmp_path):
    a, ws = make_agent(tmp_path)
    a._run(assign(lease_until=time.time() - 1, version=version_of("stim_response")))

    assert ws.of_type("ack"), "the job was accepted: it is the lease that ends it, not the check"
    record = json.loads(next(a.outbox.glob("*.json")).read_text())
    assert "LEASE_EXPIRED" in (record["error"] or "")


def test_a_lease_that_ends_during_a_run_stops_it_before_the_next_pulse(tmp_path):
    a, _ = make_agent(tmp_path)
    job = assign(version=version_of("stim_response"),
                 params={"channels": [1], "trials": 50, "iti_s": 0.2, "amplitude_ua": 1.5, "baseline_s": 0})
    send = a.send

    def the_lease_ends_at_the_first_progress(msg):
        if msg["type"] == "progress":
            job["lease_until"] = time.time() - 1
        return send(msg)

    a.send = the_lease_ends_at_the_first_progress
    a._run(job)

    record = json.loads((a.outbox / "run-1.json").read_text())
    assert record["state"] == "FAILED" and record["error"].startswith("LEASE_EXPIRED")
    with tarfile.open(a.outbox / "run-1.tar.gz") as tar:
        pulses = tar.extractfile("stim_ledger.jsonl").read().splitlines()
    assert 1 <= len(pulses) < 50, "what was delivered before the lease ended is on record, and nothing came after"
    assert record["manifest"]["safety"]["unconfirmed"] == 0


# ---------- a run does not depend on the connection ----------

def test_a_result_outlives_the_connection_and_is_offered_again_after_reconnecting(tmp_path):
    """The gateway goes away mid-run. The run finishes anyway, the package waits on disk, and the agent
    offers it again on the next connection -- the gateway drops the duplicate by run_id."""
    a, ws = make_agent(tmp_path)
    a._ws = None                                   # the socket is gone before the run even starts
    a._run(assign(version=version_of("stim_response")))

    bundle = a.outbox / "run-1.tar.gz"
    record = json.loads((a.outbox / "run-1.json").read_text())
    assert bundle.is_file() and record["uploaded"] is False
    with tarfile.open(bundle) as tar:
        assert "manifest.json" in tar.getnames(), "the package is whole, not a stub to rebuild later"

    a._ws = ws                                     # reconnected
    a._flush_outbox()
    offer = ws.of_type("artifact_ready")[0]
    assert offer["run_id"] == "run-1" and offer["sha256"] == record["sha256"]


def test_a_result_the_gateway_has_not_acknowledged_is_kept_for_the_next_try(tmp_path, monkeypatch):
    a, ws = make_agent(tmp_path)
    a._ws = None
    a._run(assign(version=version_of("stim_response")))
    a._ws = ws

    def refuse(*_args, **_kwargs):
        raise OSError("gateway is down")

    monkeypatch.setattr(agent_mod.urllib.request, "urlopen", refuse)
    a._upload({"type": "upload", "run_id": "run-1", "url": "/api/v1/runs/run-1/artifact"})

    assert json.loads((a.outbox / "run-1.json").read_text())["uploaded"] is False
    assert ws.of_type("complete") == [], "nothing is reported complete that was never delivered"


def test_only_the_gateway_saying_it_has_the_package_clears_it_from_disk(tmp_path):
    a, ws = make_agent(tmp_path)
    a._ws = None
    a._run(assign(version=version_of("stim_response")))
    a._ws = ws
    assert list(a.outbox.glob("run-1.*"))

    a._handle({"type": "received", "run_id": "run-1"})
    assert not list(a.outbox.glob("run-1.*"))


def test_sending_on_a_broken_socket_fails_quietly_so_a_run_is_never_interrupted_by_it(tmp_path):
    a, _ = make_agent(tmp_path)
    a._ws = FakeWS(fail=True)
    assert a.send({"type": "heartbeat", "run_id": None, "state": "idle"}) is False


# ---------- what the gateway learns about this agent ----------

def test_hello_carries_the_device_limits_the_templates_and_the_environment_it_runs_in(tmp_path):
    a, _ = make_agent(tmp_path, max_amplitude_ua=0.5)
    hello = a.hello()

    assert hello["limits"]["max_amplitude_ua"] == 0.5, "the gateway is told the real ceiling, not a default"
    assert "stim_response" in hello["templates"]
    assert len(hello["environment"]["digest"]) == 64, "which software ran it, as a digest"
    assert hello["running"] is None


def test_hello_carries_what_the_device_says_it_is(tmp_path):
    """The gateway holds every validation record against the device's own answer, so it has to hear that
    answer at each handshake: an array rewired between two sessions is what the record is there to catch."""
    a, _ = make_agent(tmp_path)

    said = a.hello()["device"]

    assert said["channel_count"] == 64 and said["model"]
    assert set(said) == {"layout", "firmware", "adapter_version", "model", "channel_count",
                         "electrodes", "pitch_um", "calls", "round_trip_ms", "settle_ms", "measured"}


def test_hello_says_where_the_electrodes_are(tmp_path):
    """A console draws the array from these and from nothing else: a lab's own rig has no name to draw by."""
    a, _ = make_agent(tmp_path)

    said = a.hello()["device"]

    assert len(said["electrodes"]) == 64
    assert said["electrodes"][0] == {"channel": 0, "x_um": 0.0, "y_um": 0.0}
    assert said["pitch_um"] == 200.0, "the simulator's default array is 200 um apart"
    assert "stim" in said["calls"]
    assert all(isinstance(e[k], float) for e in said["electrodes"] for k in ("x_um", "y_um")), \
        "numbers on the wire, so that an adapter built on arrays does not break json.dumps"


def test_hello_leaves_the_device_out_while_a_run_is_on(tmp_path):
    """Reading the description opens the device; a reconnection in the middle of a run must not."""
    a, _ = make_agent(tmp_path)
    a._current = {"run_id": "run-1"}

    assert a.hello()["device"] is None


def test_a_device_whose_answers_are_numpy_numbers_still_connects(tmp_path):
    """`json.dumps` refuses an int64 outright, so a device whose firmware was one never connected at all:
    the handshake failed and the gateway left it as never connected."""
    import numpy as np

    from cellenv.backends.sim import SimDevice

    class Arrayish(SimDevice):
        def info(self):
            return {**super().info(), "layout": np.str_("hex-61"),
                    "adapter_version": np.float64(0.3), "firmware": (np.int64(1), 2)}

    a, _ = make_agent(tmp_path)
    a.backend = On(Arrayish)

    said = a.hello()["device"]

    assert said["layout"] == "hex-61" and said["adapter_version"] == 0.3
    assert said["firmware"] == [1, 2], "a sequence keeps its parts, so the gateway can compare them"
    assert json.dumps(said), "the whole answer has to fit on the wire"


def test_a_device_that_takes_too_long_to_describe_itself_does_not_hold_the_handshake(tmp_path):
    """An adapter that never finishes opening would otherwise leave the device offline for as long as it
    hangs, which is worse than connecting without knowing what it is."""
    from cellenv.backends.sim import SimDevice

    class Slow(SimDevice):
        def info(self):
            time.sleep(5)
            return super().info()

    a, _ = make_agent(tmp_path)
    a.backend = On(Slow)

    t0 = time.perf_counter()
    said = a.describe_device(timeout_s=0.2)

    assert said is None and time.perf_counter() - t0 < 2


def test_a_run_waits_for_the_handshake_to_let_go_of_the_device(tmp_path):
    """The read keeps the device open after the agent has stopped waiting for it, so a run assigned in that
    window opened the same device a second time: an adapter that allows one session refused it outright."""
    from cellenv.backends.sim import SimDevice

    opened, closed = [], []

    class OneAtATime(SimDevice):
        def __init__(self, **options):
            if opened and len(opened) != len(closed):
                raise RuntimeError("device is already open")
            opened.append(1)
            super().__init__(**options)
            time.sleep(0.4)

        def close(self):
            closed.append(1)
            super().close()

    a, _ = make_agent(tmp_path)
    a.backend = On(OneAtATime)

    assert a.describe_device(timeout_s=0.05) is None, "the agent connects without waiting it out"
    a.await_device()                                  # what a run does before it opens the device

    assert len(opened) == len(closed) == 1, "the read has let go by the time a run opens the device"
    OneAtATime()                                      # so the next open does not raise


def test_a_reconnection_does_not_open_the_device_a_second_time(tmp_path):
    """Dropping the connection while the read is still going used to start another read beside it, and a
    run then waited only for the last one: a device that allows one session refused the second open."""
    from cellenv.backends.sim import SimDevice

    opened, closed = [], []

    class OneAtATime(SimDevice):
        def __init__(self, **options):
            if len(opened) != len(closed):
                raise RuntimeError("device is already open")
            opened.append(1)
            super().__init__(**options)
            time.sleep(0.5)

        def close(self):
            closed.append(1)
            super().close()

    a, _ = make_agent(tmp_path)
    a.backend = On(OneAtATime)

    assert a.describe_device(timeout_s=0.05) is None
    assert a.describe_device(timeout_s=0.05) is None, "a reconnection waits on the read already going"
    a.await_device()

    assert len(opened) == 1 and len(closed) == 1, "the device was opened once, by one read"
    assert a.describe_device(timeout_s=5)["layout"], "and the next handshake reads it again"


def test_a_run_stops_waiting_for_the_device_when_it_is_cancelled(tmp_path):
    """A cancel during a slow read used to be answered only when the adapter finally opened."""
    from cellenv.backends.sim import SimDevice

    class Slow(SimDevice):
        def __init__(self, **options):
            super().__init__(**options)
            time.sleep(3)

    a, _ = make_agent(tmp_path)
    a.backend = On(Slow)
    a.describe_device(timeout_s=0.05)
    stop = threading.Event()

    t0 = time.perf_counter()
    waited = a.await_device(stop.is_set, poll_s=0.05)
    assert waited is False or time.perf_counter() - t0 > 2       # nothing to stop it yet, so it waits

    a.describe_device(timeout_s=0.05)
    stop.set()
    t0 = time.perf_counter()

    assert a.await_device(stop.is_set, poll_s=0.05) is False
    assert time.perf_counter() - t0 < 1, "the cancel is answered while the adapter is still opening"


def test_a_device_that_will_not_open_at_handshake_still_connects(tmp_path):
    """What the agent cannot read is reported as nothing, and never as a device that is offline."""
    a, _ = make_agent(tmp_path)
    a.backend = None                        # as an adapter that raises on open looks from here

    hello = a.hello()

    assert hello["device"] is None and hello["agent_version"]


@pytest.mark.parametrize("state,current", [("idle", None), ("running", {"run_id": "run-1"})])
def test_a_heartbeat_says_what_the_agent_is_doing_and_how_much_is_waiting_to_be_sent(tmp_path, state, current):
    a, ws = make_agent(tmp_path)
    a._current = current
    (a.outbox / "waiting.json").write_text("{}")
    a.send(agent_mod.make("heartbeat", run_id=current["run_id"] if current else None, state=state,
                          outbox=len(list(a.outbox.glob("*.json")))))

    beat = ws.of_type("heartbeat")[0]
    assert (beat["state"], beat["outbox"]) == (state, 1)


# ---------- an assignment is only run if the gateway signed it ----------

def signing_agent(tmp_path, keys=(b"lab-key",)):
    a, ws = make_agent(tmp_path)
    a.cfg.gateway_keys = list(keys)
    return a, ws


def test_an_unsigned_assignment_is_refused_and_nothing_is_run(tmp_path):
    from cellenv_protocol import sign_message
    a, ws = signing_agent(tmp_path)
    a._handle(assign(version=version_of("stim_response")))
    assert [m["code"] for m in ws.of_type("reject")] == ["SIGNATURE_INVALID"]
    assert a._current is None and not ws.of_type("ack")
    signed = sign_message(assign(version=version_of("stim_response")), b"lab-key")
    a._handle(signed)
    assert a._current is not None            # the same assignment, signed, is taken


def test_an_assignment_signed_with_another_key_is_refused(tmp_path):
    from cellenv_protocol import sign_message
    a, ws = signing_agent(tmp_path)
    a._handle(sign_message(assign(version=version_of("stim_response")), b"someone-elses-key"))
    rejects = ws.of_type("reject")
    assert [m["code"] for m in rejects] == ["SIGNATURE_INVALID"] and a._current is None
    assert "not a key this agent holds" in rejects[0]["reason"]


def test_an_unsigned_cancel_does_not_stop_a_run(tmp_path):
    """Otherwise anything able to reach the socket could end someone's experiment."""
    from cellenv_protocol import sign_message
    a, _ws = signing_agent(tmp_path)
    a._handle(sign_message(assign(version=version_of("stim_response")), b"lab-key"))
    cur = a._current
    a._handle({"type": "cancel", "run_id": "run-1", "reason": "stop"})
    assert not cur["cancel"].is_set()
    a._handle(sign_message({"type": "cancel", "run_id": "run-1", "reason": "stop"}, b"lab-key"))
    assert cur["cancel"].is_set()


def test_an_agent_with_no_gateway_key_works_as_before(tmp_path):
    a, ws = make_agent(tmp_path)
    a._handle(assign(version=version_of("stim_response")))
    assert a._current is not None and not ws.of_type("reject")


def test_hello_says_whether_this_agent_runs_signed_assignments_only(tmp_path):
    from cellenv_protocol import gateway_key_id
    a, _ = make_agent(tmp_path)
    assert a.hello()["requires_signed"] is False and a.hello()["gateway_key_ids"] == []
    a.cfg.gateway_keys = [b"lab-key"]
    assert a.hello()["requires_signed"] is True
    assert a.hello()["gateway_key_ids"] == [gateway_key_id(b"lab-key")]
