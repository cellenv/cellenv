import pytest

from cellenv_protocol import ProtocolError, decode, encode, make


def test_round_trip_and_direction():
    m = make("ack", run_id="r1")
    assert decode(encode(m), expect_from="agent") == m
    with pytest.raises(ProtocolError):
        decode(encode(m), expect_from="gateway")


def test_missing_fields_and_unknown_types_are_refused():
    with pytest.raises(ProtocolError):
        make("assign", run_id="r1")
    with pytest.raises(ProtocolError):
        decode('{"type": "launch_missiles"}')
    with pytest.raises(ProtocolError):
        decode("not json")


def test_agents_from_before_the_rename_are_still_accepted():
    from cellenv_protocol import LEGACY_PROTOCOLS, PROTOCOL
    assert PROTOCOL == "cellenv-agent/1"
    assert "mosa-agent/1" in LEGACY_PROTOCOLS


# ---------------- signed gateway messages ----------------
def test_a_signature_covers_everything_in_the_message():
    from cellenv_protocol import gateway_key_id, sign_message, verify_message
    key = b"lab-key"
    m = sign_message(make("assign", run_id="r1", job_id="j1", template="stim_response", version="1",
                          params={"amplitude_ua": 1.5}, culture_id="c1", health=1.0, policy={}, lease_until=1.0), key)
    assert m["key_id"] == gateway_key_id(key) and verify_message(m, [key], now=m["issued_at"]) == m
    for field, value in (("params", {"amplitude_ua": 3.0}), ("culture_id", "c2"), ("lease_until", 9e9),
                         ("issued_at", m["issued_at"] + 1), ("key_id", "0" * 12)):
        with pytest.raises(ProtocolError, match="not a key this agent holds"):
            verify_message({**m, field: value}, [key], now=m["issued_at"])


def test_an_unsigned_message_is_refused_where_signatures_are_expected():
    from cellenv_protocol import verify_message
    with pytest.raises(ProtocolError, match="not signed"):
        verify_message(make("cancel", run_id="r1", reason="stop"), [b"lab-key"])


def test_a_key_can_be_replaced_without_stopping_a_device():
    """The agent holds the old key and the new one, so it accepts whichever the gateway signs with today."""
    from cellenv_protocol import sign_message, verify_message
    old, new = b"old-key", b"new-key"
    for key in (old, new):
        m = sign_message(make("cancel", run_id="r1", reason="stop"), key)
        assert verify_message(m, [old, new], now=m["issued_at"])


def test_a_message_older_than_the_window_is_refused():
    from cellenv_protocol import sign_message, verify_message
    m = sign_message(make("cancel", run_id="r1", reason="stop"), b"lab-key", now=1000.0)
    assert verify_message(m, [b"lab-key"], now=1200.0)
    with pytest.raises(ProtocolError, match="older than"):
        verify_message(m, [b"lab-key"], now=1000.0 + 301)


def test_a_message_dated_in_the_future_is_refused_too():
    """A clock that disagrees by more than the window is noticed, not trusted, in either direction."""
    from cellenv_protocol import sign_message, verify_message
    m = sign_message(make("cancel", run_id="r1", reason="stop"), b"lab-key", now=1000.0)
    assert verify_message(m, [b"lab-key"], now=800.0)              # 200 s apart: within the window
    with pytest.raises(ProtocolError, match="from now"):
        verify_message(m, [b"lab-key"], now=1000.0 - 301)


@pytest.mark.parametrize("field,value,why", [
    ("sig", 12, "not a signature"),
    ("sig", "ünicode", "not a signature"),
    ("sig", ["a"], "not a signature"),
    ("key_id", 7, "not a signature"),
])
def test_a_signature_that_is_not_a_signature_is_refused_and_raises_nothing_else(field, value, why):
    """Anyone able to reach the socket writes these fields, so a wrong type is a refusal, not a TypeError."""
    from cellenv_protocol import sign_message, verify_message
    m = sign_message(make("cancel", run_id="r1", reason="stop"), b"lab-key")
    with pytest.raises(ProtocolError, match=why):
        verify_message({**m, field: value}, [b"lab-key"], now=m["issued_at"])


@pytest.mark.parametrize("issued_at", [float("nan"), "nan", float("inf"), -float("inf"), 10**400, "soon", None, [1]])
def test_a_time_that_is_not_a_time_is_refused_even_when_the_signature_fits(issued_at):
    """A signed NaN used to pass the window, since nothing compares true against it, and infinity used to raise
    OverflowError on the way out. Both are refusals now, and nothing but ProtocolError leaves this function."""
    import hashlib
    import hmac
    import json

    from cellenv_protocol import gateway_key_id, verify_message
    body = {**make("cancel", run_id="r1", reason="stop"), "issued_at": issued_at, "key_id": gateway_key_id(b"lab-key")}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    sig = hmac.new(b"lab-key", raw, hashlib.sha256).hexdigest()
    with pytest.raises(ProtocolError, match=r"not a time|older than|from now"):
        verify_message({**body, "sig": sig}, [b"lab-key"])


def test_every_signing_conformance_case_passes():
    """If this fails, the code drifted from proto/v1/messages.md, which agents in other languages are written from."""
    from cellenv_protocol.conformance import load, run
    results = run()
    assert not [f"{r.name}: {r.detail}" for r in results if not r.ok]
    assert {c["kind"] for c in load()} == {"key_id", "sign", "verify"}
