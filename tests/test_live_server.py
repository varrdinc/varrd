"""The package against the LIVE server. Fails when the two drift apart.

Why this exists: `varrd scan` shipped for months calling a tool the server had
removed, and nothing noticed. These checks use discovery only (initialize and
tools/list), which needs no account, creates none, and costs nothing.

Run:  python tests/test_live_server.py     (or: pytest tests)
Point it elsewhere with VARRD_URL=https://staging.example.com
"""

from __future__ import annotations

import ast
import json
import os
import pathlib
import subprocess
import sys
import tempfile

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = (os.environ.get("VARRD_URL") or "https://app.varrd.com").rstrip("/")
HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}


def _reply(r: requests.Response) -> dict:
    if "text/event-stream" in r.headers.get("content-type", ""):
        found = {}
        for line in r.text.splitlines():
            if line.startswith("data: "):
                found = json.loads(line[6:])
        return found
    return r.json()


def live_tools() -> dict[str, dict]:
    """Tool name -> its input schema, as the live server lists them to a client with no key."""
    h = dict(HEADERS)
    r = requests.post(f"{BASE}/mcp", headers=h, timeout=60, json={
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "varrd-package-check", "version": "0"}}})
    assert r.status_code == 200, f"initialize answered HTTP {r.status_code}"
    if r.headers.get("Mcp-Session-Id"):
        h["Mcp-Session-Id"] = r.headers["Mcp-Session-Id"]
    requests.post(f"{BASE}/mcp", headers=h, timeout=60, json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    listed = _reply(requests.post(f"{BASE}/mcp", headers=h, timeout=60, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))
    tools = (listed.get("result") or {}).get("tools") or []
    assert tools, "the live server listed no tools"
    return {t["name"]: (t.get("inputSchema") or {}) for t in tools}


def client_calls() -> dict[str, set[str]]:
    """Tool name -> the argument names the client can send it, read from the client's own source.

    Every tool call in varrd/client.py is `self._call_tool("<name>", <args>)`. The name is taken
    from that call. The argument names are the keys of the dict passed there, of a dict assigned
    to `args`, and of every `args["..."] = ...` in the same method.
    """
    tree = ast.parse((ROOT / "varrd" / "client.py").read_text(encoding="utf-8"))
    found: dict[str, set[str]] = {}
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        names = [n.args[0].value for n in ast.walk(fn)
                 if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "_call_tool"
                 and n.args and isinstance(n.args[0], ast.Constant)]
        if not names:
            continue
        keys: set[str] = set()
        sent = [n.args[1] for n in ast.walk(fn)
                if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "_call_tool" and len(n.args) > 1]
        for n in ast.walk(fn):
            targets = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AnnAssign) else []
            if any(getattr(t, "id", "") == "args" for t in targets) and n.value is not None:
                sent.append(n.value)
        for n in ast.walk(fn):
            if isinstance(n, ast.Dict) and any(n is d for d in sent):
                keys |= {k.value for k in n.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str) \
                    and getattr(n.value, "id", "") == "args":
                keys.add(n.slice.value)
        for name in names:
            found.setdefault(name, set()).update(keys)
    return found


def test_the_client_calls_tools_in_the_first_place():
    assert len(client_calls()) >= 10, "the source reader found too few tool calls; it has gone blind"


def test_every_tool_the_client_calls_is_on_the_live_server():
    live = live_tools()
    gone = sorted(set(client_calls()) - set(live))
    assert not gone, f"the package calls tools the live server does not have: {gone}. Live tools: {sorted(live)}"


def test_every_argument_the_client_sends_is_one_the_live_tool_takes():
    live = live_tools()
    wrong = {name: sorted(keys - set((live[name].get("properties") or {})))
             for name, keys in client_calls().items() if name in live}
    wrong = {k: v for k, v in wrong.items() if v}
    assert not wrong, f"the package sends arguments the live tools do not take: {wrong}"


def _run(args: list[str], stdin: str = "") -> subprocess.CompletedProcess:
    """Run the CLI from this checkout with an empty home folder, so no saved key is ever read or written."""
    home = tempfile.mkdtemp(prefix="varrd-check-home-")
    env = {**os.environ, "HOME": home, "USERPROFILE": home, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1"}
    env.pop("VARRD_API_KEY", None)
    return subprocess.run([sys.executable, "-m", "varrd.cli", "--url", BASE, *args], input=stdin, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env, timeout=180)


COMMANDS = ["balance", "edges", "upload", "risk", "data", "search", "research", "hypothesis",
            "buy-credits", "reset", "auth", "briefing", "agent-instructions", "mcp"]


def test_every_command_exists_and_explains_itself():
    for cmd in COMMANDS:
        done = _run([cmd, "--help"])
        assert done.returncode == 0, f"`varrd {cmd} --help` failed: {done.stderr[-300:]}"


def test_the_removed_commands_are_really_gone():
    assert _run(["scan"]).returncode != 0
    assert _run(["discover", "anything"]).returncode != 0   # the server stopped offering it on 8 December 2026


def test_the_stdio_server_speaks_mcp_properly():
    """`varrd mcp` is what an MCP client launches. One reply per request, none for a notification, and the tools listed."""
    said = "\n".join(json.dumps(m) for m in [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "varrd-package-check", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]) + "\n"
    done = _run(["mcp"], stdin=said)
    assert done.returncode == 0, done.stderr[-300:]
    lines = [json.loads(x) for x in done.stdout.splitlines() if x.strip()]
    assert [m.get("id") for m in lines] == [1, 2], f"expected replies to ids 1 and 2 only, got {[m.get('id') for m in lines]}"
    assert lines[0]["result"]["serverInfo"]["name"]
    assert len(lines[1]["result"]["tools"]) >= len(client_calls())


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
    print(f"{failed} failed" if failed else "all passed", f"(against {BASE})")
    sys.exit(1 if failed else 0)
