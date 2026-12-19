import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest

from cellenv import CellenvError, Client


class Fake(BaseHTTPRequestHandler):
    seen: ClassVar[list] = []

    def log_message(self, *a):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n))
        Fake.seen.append((self.path, dict(self.headers), body))
        if self.path == "/api/v1/jobs":
            self._send(202, {"id": "job_1", "state": "QUEUED"})
        else:
            self._send(422, {"detail": {"message": "bad spec"}})

    def do_GET(self):
        Fake.seen.append((self.path, dict(self.headers), None))
        self._send(401, {"detail": "missing API token"})


@pytest.fixture
def server():
    srv = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_submit_sends_token_and_idempotency_key(server, tmp_path, monkeypatch):
    monkeypatch.setenv("CELLENV_CONFIG", str(tmp_path / "c.json"))
    c = Client(server, token="t0k")
    assert c.submit("baseline", {"duration_s": 2})["id"] == "job_1"
    _path, headers, body = Fake.seen[-1]
    assert headers["Authorization"] == "Bearer t0k" and headers["Idempotency-Key"]
    assert body["template"] == "baseline" and body["params"] == {"duration_s": 2}


def test_errors_carry_status_and_message(server):
    c = Client(server)
    with pytest.raises(CellenvError) as e:
        c.jobs()
    assert e.value.status == 401 and "token" in e.value.message
    with pytest.raises(CellenvError) as e:
        c.validate("x")
    assert e.value.message == "bad spec"
