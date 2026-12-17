import pytest
from mosa_protocol import ProtocolError, decode, encode, make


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
