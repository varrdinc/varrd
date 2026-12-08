"""The client keeps the server's cookies between calls. No network, no account.

Why it matters: the server holds a research conversation in one of its tasks, and its load balancer
names that task in a cookie. On 8 December 2026 production ran two tasks, the client dropped the
cookie, and the second turn of `varrd research` answered "Session ... not found" about half the time.

Run:  python tests/test_session_local.py     (or: pytest tests)
"""

from __future__ import annotations

import json
import pathlib
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from varrd.client import VARRD  # noqa: E402


class TwoTasks(BaseHTTPRequestHandler):
    """A stand-in for a load balancer in front of two tasks: the first reply names a task in a cookie,
    and a later call that does not bring the cookie back is sent to the other task, which has no session."""
    cookies_seen: list[str | None] = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        cookie = self.headers.get("Cookie")
        TwoTasks.cookies_seen.append(cookie)
        if msg.get("method") == "tools/call":
            on_the_right_task = cookie is not None and "AWSALB=task-a" in cookie
            text = json.dumps({"session_id": "s1", "text": "ok"}) if on_the_right_task else "Session s1 not found. Omit session_id to start new."
            result = {"content": [{"type": "text", "text": text}], "isError": not on_the_right_task}
        else:
            result = {}
        body = json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), "result": result}).encode()
        self.send_response(200 if "id" in msg else 202)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Set-Cookie", "AWSALB=task-a; Path=/")
        self.end_headers()
        self.wfile.write(body)


def test_every_turn_after_the_first_brings_the_load_balancers_cookie_back():
    TwoTasks.cookies_seen = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), TwoTasks)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        v = VARRD(api_key="local-test", base_url=f"http://127.0.0.1:{srv.server_address[1]}", timeout=20)
        first = v.research("an idea")
        second = v.research("test it", session_id=first.session_id)       # raises VARRDError if it reached the other task
        assert second.session_id == "s1"
    finally:
        srv.shutdown()
    assert TwoTasks.cookies_seen[0] is None and all(c and "AWSALB=task-a" in c for c in TwoTasks.cookies_seen[1:]), TwoTasks.cookies_seen


if __name__ == "__main__":
    try:
        test_every_turn_after_the_first_brings_the_load_balancers_cookie_back()
        print("PASS test_every_turn_after_the_first_brings_the_load_balancers_cookie_back\nall passed (local stand-in server)")
    except Exception as e:  # the client's own error counts as a failure here
        print("FAIL", type(e).__name__, e)
        sys.exit(1)
