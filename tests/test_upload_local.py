"""`VARRD.upload` against a stand-in server on this machine. No network, no account.

What it must hold to: the bytes that arrive are the bytes on disk, a receipt that does not
match is reported as not matching, a refusal is passed on in the server's own words, and a
file is never sent to a host other than the one the client was pointed at.

Run:  python tests/test_upload_local.py     (or: pytest tests)
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from varrd.client import VARRD, VARRDError  # noqa: E402

# Bytes a careless path would damage: CRLF and bare LF, a BOM, a NUL, bytes that are not UTF-8.
NASTY = b"\xef\xbb\xbfdate,qty\r\n2026-11-03,100\n\x00\xff\xfe\x80 caf\xe9\r\n" + bytes(range(256)) * 40


class Stand(BaseHTTPRequestHandler):
    """A stand-in for the two things upload touches: the MCP tool and the upload link."""
    mode = "ok"            # ok | refuse | wrong_receipt | other_host
    received: dict[str, bytes] = {}

    def log_message(self, *a):  # quiet
        pass

    def _json(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Mcp-Session-Id", "local")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if "id" not in msg:
            return self._json(202, {})
        if msg.get("method") != "tools/call":
            return self._json(200, {"jsonrpc": "2.0", "id": msg["id"], "result": {}})
        host = "127.0.0.1:1" if Stand.mode == "other_host" else self.headers["Host"]
        text = ("[UPLOAD] This key has no VARRD account behind it. Sign in at app.varrd.com and connect this agent to your account."
                if Stand.mode == "refuse" else
                f'[UPLOAD] Send each file\'s bytes unchanged to this link:\n  curl -T "<path to file>" "http://{host}/api/data/link/tok123/"\nThe reply says what each file was read as.')
        self._json(200, {"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": text}], "isError": False}})

    def do_PUT(self):
        data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        name = self.path.rsplit("/", 1)[-1]
        Stand.received[name] = data
        sha = "0" * 64 if Stand.mode == "wrong_receipt" else hashlib.sha256(data).hexdigest()
        self._json(200, {"files": [{"name": name, "bytes": len(data), "sha256": sha, "read_as": "fills", "sure": True,
                                    "kept": True, "job_id": "job-1", "said": None}]})


def _with_stand(mode: str, fn):
    Stand.mode, Stand.received = mode, {}
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    folder = tempfile.mkdtemp(prefix="varrd-upload-test-")
    path = os.path.join(folder, "fills 2026 (final).csv")
    pathlib.Path(path).write_bytes(NASTY)
    try:
        return fn(VARRD(api_key="local-test", base_url=f"http://127.0.0.1:{srv.server_address[1]}", timeout=20), path)
    finally:
        srv.shutdown()


def test_the_bytes_that_arrive_are_the_bytes_on_disk():
    receipts = _with_stand("ok", lambda v, path: v.upload([path]))
    assert list(Stand.received.values()) == [NASTY], "the server received different bytes from the file on disk"
    assert "fills%202026%20%28final%29.csv" in Stand.received, f"the name did not arrive whole: {list(Stand.received)}"
    r = receipts[0]
    assert r.matches and r.bytes == len(NASTY) and r.sha256 == hashlib.sha256(NASTY).hexdigest() and r.job_id == "job-1"


def test_a_receipt_that_does_not_match_is_said_to_not_match():
    receipts = _with_stand("wrong_receipt", lambda v, path: v.upload([path]))
    assert receipts[0].matches is False


def test_a_refusal_is_passed_on_in_the_servers_words_and_nothing_is_sent():
    try:
        _with_stand("refuse", lambda v, path: v.upload([path]))
    except VARRDError as e:
        assert "no VARRD account behind it" in str(e)
        assert not Stand.received
        return
    raise AssertionError("a refusal did not raise")


def test_a_file_is_never_sent_to_another_host():
    try:
        _with_stand("other_host", lambda v, path: v.upload([path]))
    except VARRDError as e:
        assert "Nothing was sent" in str(e) and not Stand.received
        return
    raise AssertionError("a link on another host was followed")


def test_a_path_that_is_not_a_file_stops_before_any_call():
    try:
        _with_stand("ok", lambda v, path: v.upload([path, path + ".missing"]))
    except VARRDError as e:
        assert "Not a file" in str(e) and not Stand.received
        return
    raise AssertionError("a missing file did not raise")


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                failed += 1
                print("FAIL", name, "-", e)
    print(f"{failed} failed" if failed else "all passed", "(local stand-in server)")
    sys.exit(1 if failed else 0)
