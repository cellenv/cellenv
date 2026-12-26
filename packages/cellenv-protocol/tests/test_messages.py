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
