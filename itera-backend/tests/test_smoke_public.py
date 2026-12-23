"""scripts/smoke_public.py against a stand-in for the hosted site and API."""
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "smoke_public.py"
if not SCRIPT.parent.is_dir():
    pytest.skip("repository root not present", allow_module_level=True)


@pytest.fixture(scope="module")
def smoke():
    spec = importlib.util.spec_from_file_location("smoke_public", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Host:
    """One address plays both the site and the API; each fault is switched on by a test."""

    def __init__(self):
        self.faults = set()
        self.ticks = []
        self.tries = {}
        self.accounts = []


def _handler(host):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body=None, content_type="application/json"):
            data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            origin = self.headers.get("Origin")
            if origin and "cors" not in host.faults:
                self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def sent(self):
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

        def do_OPTIONS(self):
            self.reply(200, {})

        def do_GET(self):
            if self.path == "/health":
                return self.reply(200, {"status": "healthy"})
            if self.path == "/api/pathways/p1":
                return self.reply(200, {"status": "ready", "kind": "anchored", "steps": [
                    {"id": "s0", "problem_sets": []}, {"id": "s1", "problem_sets": [{"name": "set"}]}]})
            if self.path == "/api/progress/pathways/p1":
                return self.reply(200, {"steps": {"s1": {"checks": host.ticks}}})
            if self.path == "/" or "deeplink" not in host.faults:
                return self.reply(200, '<div id="root"></div>', "text/html")
            self.reply(404, "no such file", "text/html")

        def do_PUT(self):
            body = self.sent()
            if "ticks" not in host.faults:
                host.ticks = body["done"]
            self.reply(200, body)

        def do_POST(self):
            body = self.sent()
            if self.path == "/api/v1/auth/register":
                host.accounts.append(body)
                return self.reply(201, {"access_token": "t0ken"})
            if self.path == "/api/pathways/":
                return self.reply(201, {"id": "p1", "status": "building"})
            if "edge" in host.faults and self.headers.get("CF-Connecting-IP"):
                return self.reply(403, "refused at the edge", "text/html")
            # A sign-in: a server that believes the made-up address counts each one separately.
            who = self.headers.get("X-Forwarded-For") if "forged" in host.faults else "one visitor"
            host.tries[who] = host.tries.get(who, 0) + 1
            self.reply(429 if host.tries[who] > 10 else 401, {"detail": "no"})

    return Handler


@pytest.fixture
def host():
    state = Host()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(state))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_port}"
    yield state
    server.shutdown()


def test_a_working_copy_passes(smoke, host, capsys):
    smoke.main([host.url + "/", host.url + "/"])
    out = capsys.readouterr().out
    assert "All checks passed." in out and "FAIL" not in out
    account = host.accounts[0]
    assert account["password"] not in out and "t0ken" not in out and not host.tries


@pytest.mark.parametrize("fault, failed", [("cors", "CORS"), ("deeplink", "deep link"), ("ticks", "tick")])
def test_a_broken_copy_fails(smoke, host, capsys, fault, failed):
    host.faults.add(fault)
    with pytest.raises(SystemExit):
        smoke.main([host.url, host.url])
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.startswith("FAIL") and failed in last


@pytest.mark.parametrize("faults", [set(), {"edge"}])
def test_the_sign_in_check_passes_when_forged_headers_change_nothing(smoke, host, faults):
    host.faults |= faults
    smoke.main([host.url, host.url, "--check-sign-in-limit"])
    assert list(host.tries.values()) == [11]


def test_the_sign_in_check_fails_when_a_forged_header_is_believed(smoke, host, capsys):
    host.faults.add("forged")
    with pytest.raises(SystemExit):
        smoke.main([host.url, host.url, "--check-sign-in-limit"])
    assert "FAIL sign-in limit" in capsys.readouterr().out
