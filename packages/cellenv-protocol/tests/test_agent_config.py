"""The agent's address is used twice, and both uses have to work before a culture is touched."""
import pytest

from cellenv_protocol.agent import AgentConfig


def cfg(gateway: str) -> AgentConfig:
    return AgentConfig(gateway=gateway, token="mosd_test")


def test_the_http_address_becomes_a_websocket_for_the_control_socket():
    assert cfg("http://127.0.0.1:8700").ws_url == "ws://127.0.0.1:8700/agent/v1/connect"
    assert cfg("https://lab.example/gw/").ws_url == "wss://lab.example/gw/agent/v1/connect"


@pytest.mark.parametrize("bad", ["ws://gateway:8700", "wss://lab.example", "gateway:8700", "file:///tmp"])
def test_an_address_that_cannot_upload_a_result_is_refused_at_startup(bad):
    """A ws:// address connects and then cannot upload, so the agent would stimulate a culture and only
    then discover it cannot deliver what it recorded. Wrong order to find a typo in."""
    with pytest.raises(ValueError, match="http"):
        cfg(bad)
