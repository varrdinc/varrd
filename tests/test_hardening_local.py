"""What must hold when something outside this package misbehaves. No network, no account.

Each test is one way a file, a name or a token could be turned against the person running the
package, as reported to us in December 2026, plus the ones we added while fixing them:

  - a trade file goes only to the server the client was pointed at: not to an http copy of an
    https server, and not on to wherever a redirect points;
  - a name, a market or an explanation is text in a generated strategy file, never code;
  - text from the server cannot carry an escape code to the terminal;
  - the saved token is private from the first byte, is not swapped by a reply, and is not printed whole;
  - an amount that is not a positive whole number is not sent, and a reply that carries another
    request's id is not read as the answer.

Run:  python tests/test_hardening_local.py     (or: pytest tests)
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import io
import json
import os
import pathlib
import random
import stat
import sys
import tempfile
import threading
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import varrd.auth as auth  # noqa: E402
from varrd.client import VARRD, VARRDError  # noqa: E402
from varrd.models import HypothesisDetail  # noqa: E402

# Every test here keeps its token in a folder of its own. Nothing reads or writes the real ~/.varrd.
_HOME = pathlib.Path(tempfile.mkdtemp(prefix="varrd-hardening-home-"))
auth.CREDENTIALS_DIR = _HOME / ".varrd"
auth.CREDENTIALS_FILE = auth.CREDENTIALS_DIR / "credentials"


class _Skip(Exception):
    pass


def _skip(why: str):
    if "pytest" in sys.modules:
        import pytest
        pytest.skip(why)
    raise _Skip(why)


# ---------------------------------------------------------------------------
# A stand-in server on this machine
# ---------------------------------------------------------------------------

def _send(h, code, obj=None, headers=None, raw=None, ctype="application/json"):
    body = raw if raw is not None else json.dumps({} if obj is None else obj).encode()
    h.send_response(code)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(body)))
    for k, v in (headers or {}).items():
        h.send_header(k, v)
    h.end_headers()
    h.wfile.write(body)


def _stand(tool=None, put=None, every=None):
    """Start a stand-in server. Returns (base_url, seen, close); seen lists every request it got as
    (method, path, the Authorization header, body).
    tool(h, msg) answers one tools/call; put(h, body) answers one PUT; every(h, msg) answers EVERY POST."""
    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _body(self):
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))

        def do_POST(self):
            body = self._body()
            seen.append(("POST", self.path, self.headers.get("Authorization"), body))
            msg = json.loads(body or b"{}")
            if every:
                return every(self, msg)
            if "id" not in msg:
                return _send(self, 202, {})
            if msg.get("method") != "tools/call":
                return _send(self, 200, {"jsonrpc": "2.0", "id": msg["id"], "result": {}}, {"Mcp-Session-Id": "local"})
            return tool(self, msg)

        def do_PUT(self):
            body = self._body()
            seen.append(("PUT", self.path, self.headers.get("Authorization"), body))
            return put(self, body) if put else _send(self, 200, {"files": [_receipt("fills.csv", body)]})

        def do_GET(self):
            seen.append((self.command, self.path, self.headers.get("Authorization"), self._body()))
            _send(self, 200, {"files": [_receipt("fills.csv", b"")]})

        do_DELETE = do_GET

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}", seen, srv.shutdown


def _result(h, msg, value, headers=None):
    """A tool answer: prose if value is a string, JSON otherwise."""
    text = value if isinstance(value, str) else json.dumps(value)
    _send(h, 200, {"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": text}], "isError": False}}, headers)


def _receipt(name, data, **over):
    r = {"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "read_as": "fills",
         "sure": True, "kept": True, "job_id": "job-1", "said": None}
    r.update(over)
    return r


@contextlib.contextmanager
def _env(key):
    """Run with VARRD_API_KEY set to key (or unset when key is None), and put it back after."""
    before = os.environ.get("VARRD_API_KEY")
    if key is None:
        os.environ.pop("VARRD_API_KEY", None)
    else:
        os.environ["VARRD_API_KEY"] = key
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("VARRD_API_KEY", None)
        else:
            os.environ["VARRD_API_KEY"] = before


@contextlib.contextmanager
def _quiet():
    """Keep the account notice a client prints on stderr out of the test's own output."""
    before, sys.stderr = sys.stderr, io.StringIO()
    try:
        yield
    finally:
        sys.stderr = before


def _no_credentials():
    if auth.CREDENTIALS_DIR.exists():
        for p in auth.CREDENTIALS_DIR.iterdir():
            p.unlink()


def _raises(kind, fn) -> str | None:
    """The error's text if fn raises kind, else None."""
    try:
        fn()
    except kind as e:
        return str(e) or type(e).__name__
    return None


# ---------------------------------------------------------------------------
# 1. A trade file goes to the server the client was pointed at, and nowhere else
# ---------------------------------------------------------------------------

FILE_BYTES = b"date,qty\r\n2026-11-03,100\n" * 50


def _a_file() -> str:
    path = os.path.join(tempfile.mkdtemp(prefix="varrd-hardening-"), "fills.csv")
    pathlib.Path(path).write_bytes(FILE_BYTES)
    return path


def _upload(base_url: str, link: str):
    """A client pointed at base_url whose upload tool answers with `link`. Returns (error text, receipts)."""
    v = VARRD(api_key="local-test", base_url=base_url, timeout=10)
    v._call_tool = lambda name, args: {"text": "[UPLOAD] Send each file's bytes unchanged to this link:\n"
                                               f'  curl -T "<path to file>" "{link}"\nThe reply says what each file was read as.'}
    try:
        return None, v.upload([_a_file()])
    except VARRDError as e:
        return str(e), None


def test_an_http_link_from_an_https_server_is_refused():
    home, seen, close = _stand()
    try:
        error, _ = _upload(home.replace("http://", "https://"), f"{home}/api/data/link/tok123/")
    finally:
        close()
    assert not seen, "the file was sent in plain http although the client was pointed at an https server"
    assert error and "Nothing was sent" in error, f"no refusal was raised: {error!r}"


def _redirect_case(code: int):
    def case():
        other, other_seen, close_other = _stand()
        home, home_seen, close_home = _stand(put=lambda h, body: _send(h, code, {}, {"Location": f"{other}/api/data/link/tok123/fills.csv"}))
        try:
            error, _ = _upload(home, f"{home}/api/data/link/tok123/")
        finally:
            close_home()
            close_other()
        assert not other_seen, f"a {code} redirect was followed: the other server got {[(m, len(b)) for m, _, _, b in other_seen]}"
        assert [m for m, *_ in home_seen] == ["PUT"], f"expected one PUT to the server itself, saw {[m for m, *_ in home_seen]}"
        assert error and "redirect" in error.lower(), f"the redirect was not reported: {error!r}"
    return case


test_a_301_redirect_is_not_followed = _redirect_case(301)
test_a_302_redirect_is_not_followed = _redirect_case(302)
test_a_303_redirect_is_not_followed = _redirect_case(303)
test_a_307_redirect_is_not_followed = _redirect_case(307)
test_a_308_redirect_is_not_followed = _redirect_case(308)


def test_a_redirect_to_the_same_server_is_not_followed_either():
    box = {}
    home, seen, close = _stand(put=lambda h, body: _send(h, 307, {}, {"Location": f"{box['home']}/somewhere/else"}))
    box["home"] = home
    try:
        error, _ = _upload(home, f"{home}/api/data/link/tok123/")
    finally:
        close()
    assert len(seen) == 1, f"expected one request, saw {[(m, p) for m, p, *_ in seen]}"
    assert error and "redirect" in error.lower(), f"the redirect was not reported: {error!r}"


def test_a_link_that_is_not_the_upload_door_is_refused():
    home, seen, close = _stand()
    try:
        error, _ = _upload(home, f"{home}/elsewhere?next=/api/data/link/tok123/")
    finally:
        close()
    assert not seen, f"the file was sent to {[p for _, p, *_ in seen]}"
    assert error and "Nothing was sent" in error, f"no refusal was raised: {error!r}"


def test_a_link_that_is_no_address_at_all_is_refused_and_does_not_crash():
    home, seen, close = _stand()
    try:
        for link in ("http://[::1/api/data/link/tok123/", f"{home}:port/api/data/link/tok123/", "/api/data/link/tok123/"):
            error, _ = _upload(home, link)
            assert error and "Nothing was sent" in error, f"{link}: no refusal was raised: {error!r}"
    finally:
        close()
    assert not seen, f"the file was sent to {[p for _, p, *_ in seen]}"


def test_a_link_that_climbs_out_of_the_upload_door_is_refused():
    home, seen, close = _stand()
    try:
        for link in (f"{home}/api/data/link/../../../mcp/", f"{home}/api/data/link/tok123/%2e%2e/%2E%2E/elsewhere/"):
            error, _ = _upload(home, link)
            assert error and "Nothing was sent" in error, f"{link}: no refusal was raised: {error!r}"
    finally:
        close()
    assert not seen, f"the file was sent to {[p for _, p, *_ in seen]}"


def test_a_full_stop_after_the_link_is_not_a_climb():
    """The link is read out of the server's sentence. One dot after it (the end of a sentence) goes nowhere
    else, and the file still arrives at the link."""
    home, seen, close = _stand()
    try:
        error, receipts = _upload(home, f"{home}/api/data/link/tok123/.")
    finally:
        close()
    assert error is None and receipts and receipts[0].matches, f"an honest link was refused: {error!r}"
    assert [(m, p) for m, p, *_ in seen] == [("PUT", "/api/data/link/tok123/fills.csv")], [(m, p) for m, p, *_ in seen]


def test_the_same_server_written_another_way_is_still_the_same_server():
    home, seen, close = _stand()
    try:
        error, receipts = _upload(home, f"{home.replace('http://', 'HTTP://')}/api/data/link/tok123/")
    finally:
        close()
    assert error is None and receipts[0].matches, f"a link to the same server was refused: {error!r}"
    assert [(m, p) for m, p, *_ in seen] == [("PUT", "/api/data/link/tok123/fills.csv")], seen and seen[0][:2]


def test_what_counts_as_the_same_server():
    from varrd.client import _origin
    assert _origin("https://app.varrd.com") == _origin("HTTPS://APP.VARRD.COM:443/api/data/link/x/")
    assert _origin("http://localhost") == _origin("http://LOCALHOST:80/")
    assert _origin("https://app.varrd.com") != _origin("http://app.varrd.com")
    assert _origin("https://app.varrd.com") != _origin("https://app.varrd.com:8443")
    assert _origin("https://app.varrd.com") != _origin("https://app.varrd.com:0")
    assert _origin("https://app.varrd.com") != _origin("https://app.varrd.com.evil.example")
    assert _origin("https://app.varrd.com") != _origin("https://app.varrd.com@evil.example/")
    for nothing in ("ftp://app.varrd.com", "//app.varrd.com", "app.varrd.com", "https://", "https://app.varrd.com:port/", ""):
        assert _origin(nothing) is None, nothing


def test_a_redirect_at_the_mcp_door_is_not_followed():
    """The same rule for what every other call sends: the idea, the SQL, the message."""
    for code in (301, 302, 307, 308):
        other, other_seen, close_other = _stand(tool=lambda h, msg: _result(h, msg, {"balance_cents": 999}))
        home, _, close_home = _stand(every=lambda h, msg, code=code, other=other: _send(h, code, {}, {"Location": f"{other}/mcp"}))
        try:
            error = _raises(VARRDError, VARRD(api_key="local-test", base_url=home, timeout=10).balance)
        finally:
            close_home()
            close_other()
        assert not other_seen, f"a {code} redirect was followed: the other server got {[m for m, *_ in other_seen]}"
        assert error and "redirect" in error.lower(), f"{code}: the redirect was not reported: {error!r}"


def test_the_receipt_read_is_the_one_for_this_file():
    def put(h, body):
        _send(h, 200, {"files": [_receipt("someone-else.csv", b"other bytes", job_id="job-other"), _receipt("fills.csv", body, job_id="job-mine")]})
    home, _, close = _stand(put=put)
    try:
        error, receipts = _upload(home, f"{home}/api/data/link/tok123/")
    finally:
        close()
    assert error is None, error
    assert receipts[0].matches and receipts[0].job_id == "job-mine", f"the receipt read was for {receipts[0].name!r}"


def test_a_second_receipt_that_cannot_be_read_does_not_fail_an_upload_that_worked():
    def put(h, body):
        _send(h, 200, {"files": [_receipt("fills.csv", body, job_id="job-mine"), {"name": None}, "not a receipt"]})
    home, _, close = _stand(put=put)
    try:
        error, receipts = _upload(home, f"{home}/api/data/link/tok123/")
    finally:
        close()
    assert error is None and receipts[0].matches and receipts[0].job_id == "job-mine", error

    home, _, close = _stand(put=lambda h, body: _send(h, 200, {"files": ["not a receipt"]}))
    try:
        error, _ = _upload(home, f"{home}/api/data/link/tok123/")
    finally:
        close()
    assert error and "receipt" in error, f"a reply with no receipt in it was not reported: {error!r}"


# ---------------------------------------------------------------------------
# 2. In a generated strategy file a name is text, never code
# ---------------------------------------------------------------------------

SETUP = "df['rsi'] = ta.RSI(df['close'], timeperiod=14)"


def _idea(**over) -> HypothesisDetail:
    h = HypothesisDetail(hypothesis_id="h1", name="RSI bounce", formula="df['rsi'] < 30", market="BTC_daily", direction="LONG",
                         explanation="Buys an oversold bounce.\nExits after five bars.", selected_horizon=5,
                         stop_loss_atr=1.5, take_profit_atr=3.0, win_rate=0.61, sharpe=1.2, total_trades=140, has_edge=True)
    for k, v in over.items():
        setattr(h, k, v)   # set, not validated: a test may hand over text no server answer could carry
    return h


def _files(h, **kw) -> dict:
    """Both exporters' output for one idea: the two strategy files and Jesse's routes file."""
    from varrd.freqtrade.generator import generate_strategy as freqtrade
    from varrd.jesse.generator import generate_strategy as jesse
    shared = {k: v for k, v in kw.items() if k == "strategy_name"}
    f_src, _config = freqtrade(h, setup_code=SETUP, **shared)
    j_src, routes = jesse(h, setup_code=SETUP, **kw)
    return {"freqtrade strategy": f_src, "jesse strategy": j_src, "jesse routes": routes}


def _shape(source: str) -> str:
    """The code a file holds, with what is only text taken out: comments, the words inside strings, the class's name.

    The file is read the way Python reads a file: as bytes. So an encoding declaration in its first
    two lines counts, as it does when Freqtrade or Jesse imports the file."""
    tree = ast.parse(source.encode("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            node.value = ""
        if isinstance(node, ast.ClassDef):
            node.name = "_"
    return ast.dump(tree)


def _assert_only_text_changed(got: dict, plain: dict, what: str):
    for name, source in got.items():
        try:
            shape = _shape(source)
        except (SyntaxError, ValueError) as e:
            raise AssertionError(f"{what}: the {name} is no longer valid Python ({type(e).__name__})")
        assert shape == _shape(plain[name]), f"{what}: the text changed the code of the {name}"


def test_a_name_that_closes_the_docstring_stays_text():
    _assert_only_text_changed(_files(_idea(name='RSI bounce"""; _PWNED = 1; """')), _files(_idea()), "name with triple quotes")


def test_a_name_with_a_carriage_return_stays_text():
    _assert_only_text_changed(_files(_idea(name="RSI bounce\r_PWNED = 1  #")), _files(_idea()), "name with a carriage return")


def test_a_name_with_a_backslash_stays_text():
    _assert_only_text_changed(_files(_idea(name="RSI \\N{bounce} \\u12 \\")), _files(_idea()), "name with backslashes")


def test_a_market_with_a_line_break_stays_text():
    _assert_only_text_changed(_files(_idea(market="BTC_daily\n_PWNED = 1 #")), _files(_idea()), "market with a line break")


def test_a_pair_with_a_line_break_stays_text():
    _assert_only_text_changed(_files(_idea(market="BTC\n_PWNED = 1 #\n_daily")), _files(_idea()), "pair with a line break")


def test_a_direction_with_a_line_break_stays_text():
    _assert_only_text_changed(_files(_idea(direction="flat\n_PWNED = 1 #")), _files(_idea(direction="FLAT")), "direction with a line break")


def test_an_explanation_with_every_kind_of_line_break_stays_text():
    hostile = "one\r_PWNED = 1\x0b_PWNED = 1\x0c_PWNED = 1\x1c_PWNED = 1\x85_PWNED = 1\u2028_PWNED = 1\u2029_PWNED = 1\n_PWNED = 1"
    _assert_only_text_changed(_files(_idea(explanation=hostile)), _files(_idea()), "explanation with line breaks")


# Python reads a file's encoding from a comment on its first or second line ("coding: name"). Under some
# encodings plain characters in a comment turn into a line break: "\n" spelled out under unicode_escape,
# "+AAo-" under utf-7. A name that reaches those lines could so end its own comment and go on as code.
ENCODINGS = ("coding: unicode_escape \\n_PWNED = 1\\n#", "coding=raw_unicode_escape \\u000a_PWNED = 1\\u000a#",
             "-*- coding: utf-7 -*- +AAo-_PWNED = 1+AAo-#", "vim: set fileencoding=unicode_escape : \\n_PWNED = 1\\n#")


def test_a_name_cannot_declare_the_files_encoding():
    plain = _files(_idea())
    for text in ENCODINGS:
        for field in ("name", "market", "explanation"):
            _assert_only_text_changed(_files(_idea(**{field: text})), plain, f"an encoding declared in the {field}")
        _assert_only_text_changed(_files(_idea(direction=text)), _files(_idea(direction="FLAT")), "an encoding declared in the direction")
        _assert_only_text_changed(_files(_idea(), exchange=text), plain, "an encoding declared in the exchange")


def test_an_honest_name_with_the_word_encoding_in_it_gives_files_python_can_read():
    """No attack at all. On the first line of a file, "Encoding: momentum breakout" reads to Python as
    the declaration of an encoding called momentum, and the file cannot be imported."""
    _assert_only_text_changed(_files(_idea(name="Encoding: momentum breakout")), _files(_idea()), "an honest name")


def test_the_first_two_lines_of_a_generated_file_hold_no_text_from_outside():
    """The tripwire for the test above: whatever the idea says, those two lines are the same."""
    plain = _files(_idea())
    other = _files(_idea(name="ZZZ other", market="ETHUSDT_4h", direction="SHORT", explanation="Other words.", selected_horizon=9,
                         stop_loss_atr=2.5, take_profit_atr=4.5, win_rate=0.4, sharpe=0.3, total_trades=31, has_edge=False),
                   exchange="Bybit USDT Perpetual", strategy_name="OtherName", risk_percent=2.0)
    for name in plain:
        assert plain[name].splitlines()[:2] == other[name].splitlines()[:2], f"{name}: {other[name].splitlines()[:2]}"


def test_a_market_with_a_quote_cannot_leave_the_routes_list():
    hostile = _files(_idea(market="BTC', '1D', 'X')]\nPWNED = 1\nX = [('A"))
    _assert_only_text_changed(hostile, _files(_idea()), "market with a quote")


def test_an_exchange_with_a_quote_cannot_leave_the_routes_list():
    hostile = _files(_idea(), exchange="Binance', 'a', 'b', 'c')]\nPWNED = 1\nX = [('d")
    _assert_only_text_changed(hostile, _files(_idea()), "exchange with a quote")


def test_a_class_name_that_is_not_a_name_is_refused():
    from varrd.freqtrade.generator import generate_strategy as freqtrade
    from varrd.jesse.generator import generate_strategy as jesse
    for bad in ("Mine(object):\n    _PWNED = 1\nclass X", "my strategy", "1st", "class", "a;b", "__debug__", ""):
        if bad == "":
            continue   # no name given means "make one from the idea's name"
        for gen in (freqtrade, jesse):
            assert _raises(ValueError, lambda: gen(_idea(), strategy_name=bad, setup_code=SETUP)), f"{gen.__module__} took {bad!r} as a class name"


def test_a_class_name_of_ones_own_is_used():
    got = _files(_idea(), strategy_name="MyOwnStrategy")
    assert "class MyOwnStrategy(IStrategy):" in got["freqtrade strategy"] and "class MyOwnStrategy(Strategy):" in got["jesse strategy"]
    assert "'MyOwnStrategy')" in got["jesse routes"]


def test_a_risk_percent_that_is_not_a_number_is_refused():
    from varrd.jesse.generator import generate_strategy as jesse
    for bad in ("1, __import__('os').system('x')", "one", float("nan"), float("inf"), None, [1]):
        if bad is None:
            continue   # None is the template's own "use 1"
        assert _raises(ValueError, lambda: jesse(_idea(), setup_code=SETUP, risk_percent=bad)), f"risk_percent {bad!r} was written into the code"
    assert "risk_to_qty(self.balance, 2.5," in jesse(_idea(), setup_code=SETUP, risk_percent=2.5)[0]


def test_a_stop_that_is_not_a_finite_number_is_refused():
    from varrd.freqtrade.generator import generate_strategy as freqtrade
    from varrd.jesse.generator import generate_strategy as jesse
    for gen in (freqtrade, jesse):
        for field in ("stop_loss_atr", "take_profit_atr"):
            for bad in (float("nan"), float("inf"), "1.5; import os"):
                assert _raises(ValueError, lambda: gen(_idea(**{field: bad}), setup_code=SETUP)), f"{gen.__module__} wrote {field}={bad!r} into the code"


def test_a_count_or_a_horizon_that_is_not_a_number_is_refused():
    from varrd.freqtrade.generator import generate_strategy as freqtrade
    from varrd.jesse.generator import generate_strategy as jesse
    for gen in (freqtrade, jesse):
        for field in ("total_trades", "selected_horizon"):
            bad = "5\n_PWNED = 1  #"
            assert _raises(ValueError, lambda: gen(_idea(**{field: bad}), setup_code=SETUP)), f"{gen.__module__} wrote {field}={bad!r} into the file"


def test_a_number_that_prints_as_something_else_is_written_as_the_number():
    """A number can be of a kind that says what it likes when it is printed. What lands in the file is the number."""
    from varrd.jesse.generator import generate_strategy as jesse

    class Whole(int):
        def __str__(self):
            return "7\n_PWNED = 1  #"
        __repr__ = __str__

    class Part(float):
        def __str__(self):
            return "2.5\n_PWNED = 1  #"
        __repr__ = __str__

        def __format__(self, spec):
            return str(self)

    plain = _files(_idea(total_trades=7, selected_horizon=7, stop_loss_atr=2.5, take_profit_atr=2.5))
    odd = _files(_idea(total_trades=Whole(7), selected_horizon=Whole(7), stop_loss_atr=Part(2.5), take_profit_atr=Part(2.5)))
    assert odd == plain, "a number's own way of printing itself reached the file"
    assert jesse(_idea(), setup_code=SETUP, risk_percent=Part(2.5)) == jesse(_idea(), setup_code=SETUP, risk_percent=2.5)
    assert jesse(_idea(), setup_code=SETUP, risk_percent=Whole(7)) == jesse(_idea(), setup_code=SETUP, risk_percent=7)


PIECES = ['"', "'", '"""', "'''", "\\", "\n", "\r", "\r\n", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029",
          "\x00", "\x1b[2J", "#", ";", ":", "(", ")", "[", "]", "{{", "}}", "{%", "%}", "{#", "_", " ", "\t", "=", ",",
          "import os", "_PWNED = 1", "PWNED=1", "A", "b", "7", "\u00e9", "\u202e", "\ud800", "/", "-", "USDT", "_daily",
          "\\N{BULLET}", "\\x", "\\u12", "):", "pass", "class X:", "lambda: 0",
          "coding: unicode_escape ", "coding=utf-7 ", "\\n", "\\u000a", "+AAo-"]


def _hostile(rng: random.Random) -> str:
    return "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 12)))


def test_no_text_we_can_think_of_changes_the_code():
    """150 ideas whose name, market, direction and explanation are built from the characters that end a line,
    close a string or start a block. Whatever they say, the code of the three files is the plain idea's code."""
    rng = random.Random(20261229)
    plain = _files(_idea(direction="FLAT"))
    for i in range(150):
        h = _idea(name=_hostile(rng), market=_hostile(rng), direction=_hostile(rng) + "!", explanation=_hostile(rng))
        _assert_only_text_changed(_files(h, exchange=_hostile(rng)), plain, f"round {i}")


def test_a_quoted_string_reads_back_as_the_same_text():
    from varrd._codegen import string
    rng = random.Random(7)
    for _ in range(500):
        text = _hostile(rng)
        for quote in ('"', "'"):
            assert ast.literal_eval(string(text, quote)) == text, ascii(text)


# ---------------------------------------------------------------------------
# 3. Text from the server cannot carry an escape code to the terminal
# ---------------------------------------------------------------------------

# Sets the clipboard, clears the screen, moves the cursor, a one-byte escape, a carriage return that
# overwrites the line, a NUL and a DEL.
ESCAPES = "\x1b]52;c;ZXZpbA==\x07edge\x1b[2J\x1b[1;1H\x9b31m\rfake\x00\x7f"


def _controls(text: str) -> list:
    return sorted({ascii(ch) for ch in text if unicodedata.category(ch) == "Cc" and ch not in "\n\t"})


def _run_cli(argv, stdin_text=None):
    """Run the command line in this process. Returns (what it printed, what it printed as errors, exit code)."""
    import varrd.cli as cli
    before = sys.argv, sys.stdout, sys.stderr, sys.stdin
    out, err = io.StringIO(), io.StringIO()
    sys.argv, sys.stdout, sys.stderr = ["varrd"] + argv, out, err
    if stdin_text is not None:
        sys.stdin = io.StringIO(stdin_text)
    code = 0
    try:
        cli.main()
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
    finally:
        sys.argv, sys.stdout, sys.stderr, sys.stdin = before
    return out.getvalue(), err.getvalue(), code


def test_the_text_cleaner_takes_out_control_characters():
    from varrd.display import _safe
    assert _controls(_safe(ESCAPES)) == [], f"left in: {_controls(_safe(ESCAPES))}"
    assert "edge" in _safe(ESCAPES) and "fake" in _safe(ESCAPES)


def test_the_text_cleaner_leaves_ordinary_text_alone():
    from varrd.display import _safe
    ordinary = "Caf\u00e9 \u2014 10% \u21b3 edge\n\tsecond line \u65e5\u672c"
    assert _safe(ordinary) == ordinary


def _cli_prints_clean(command: list, answer):
    _no_credentials()
    base, _, close = _stand(tool=answer)
    try:
        out, err, _code = _run_cli(["--url", base, "--key", "local-test"] + command)
    finally:
        close()
    assert "edge" in out + err, f"the answer was not printed at all: {ascii(out + err)[:200]}"
    assert _controls(out) == [] and _controls(err) == [], f"`varrd {command[0]}` printed {_controls(out + err)}"


def test_risk_prints_no_escape_codes():
    _cli_prints_clean(["risk"], lambda h, msg: _result(h, msg, "Held: 3 positions " + ESCAPES))


def test_edges_prints_no_escape_codes():
    _cli_prints_clean(["edges"], lambda h, msg: _result(h, msg, "FIRING " + ESCAPES))


def test_data_prints_no_escape_codes():
    _cli_prints_clean(["data", "SELECT 1"], lambda h, msg: _result(h, msg, "rows " + ESCAPES))


def test_hypothesis_prints_no_escape_codes():
    idea = {"hypothesis_id": "h1" + ESCAPES, "name": "n " + ESCAPES, "market": "m " + ESCAPES, "direction": "d " + ESCAPES,
            "test_type": "t " + ESCAPES, "formula": "f " + ESCAPES}
    _cli_prints_clean(["hypothesis", "h1"], lambda h, msg: _result(h, msg, idea))


def test_search_prints_no_escape_codes():
    found = {"results": [{"hypothesis_id": "h1" + ESCAPES, "name": "n " + ESCAPES, "market": "m " + ESCAPES}], "method": "x" + ESCAPES}
    _cli_prints_clean(["search", "momentum"], lambda h, msg: _result(h, msg, found))


def test_an_error_prints_no_escape_codes():
    def answer(h, msg):
        _send(h, 200, {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32000, "message": "no " + ESCAPES}})
    _cli_prints_clean(["balance"], answer)


def test_an_error_nobody_expected_prints_no_escape_codes():
    """An error the command line has no words for ends in Python's own report, and that report quotes the
    error. Here the error quotes the server: the name of the encoding the server says its reply is in."""
    _no_credentials()

    def answer(h, msg):
        _send(h, 200, raw=b"event: message\ndata: {}\n\n", ctype="text/event-stream; charset=\x1b[2Jfake\x07")

    base, _, close = _stand(tool=answer)
    try:
        out, err, code = _run_cli(["--url", base, "--key", "local-test", "balance"])
    finally:
        close()
    assert code == 1, f"exit {code}"
    assert "fake" in err, f"the error was not reported: {ascii(err)[-200:]}"
    assert _controls(out) == [] and _controls(err) == [], f"printed {_controls(out + err)}"


CTRL_C_DRIVER = '''\
import sys
sys.path.insert(0, {root!r})
import varrd.cli as cli


class CtrlC:
    """Stands where the terminal is, and presses Ctrl-C the moment an error starts to print."""

    def __init__(self, real):
        self.real = real

    def write(self, text):
        if "Error:" in text:
            raise KeyboardInterrupt
        return self.real.write(text)

    def __getattr__(self, name):
        return getattr(self.real, name)


sys.stdout = CtrlC(sys.stdout)
cli.main()
'''


def test_ctrl_c_while_an_error_is_being_shown_does_not_print_it_raw():
    """Ctrl-C lands while an error is on its way to the screen. Python reports the interrupt itself, after
    the command line is done, and that report would quote the error that was being shown: the server's text.
    Judged from the bytes a real run of the command leaves on stderr."""
    import subprocess

    def answer(h, msg):
        _send(h, 200, {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32000, "message": "no " + ESCAPES}})

    driver = _HOME / "ctrl_c_driver.py"
    driver.write_text(CTRL_C_DRIVER.format(root=str(pathlib.Path(__file__).resolve().parents[1])), encoding="utf-8")
    env = dict(os.environ, HOME=str(_HOME), USERPROFILE=str(_HOME), PYTHONIOENCODING="utf-8")
    env.pop("VARRD_API_KEY", None)
    base, _, close = _stand(tool=answer)
    try:
        run = subprocess.run([sys.executable, str(driver), "--url", base, "--key", "local-test", "balance"],
                             stdin=subprocess.DEVNULL, capture_output=True, env=env, timeout=120)
    finally:
        close()
    err = run.stderr.decode("utf-8", "replace").replace("\r\n", "\n")
    assert "KeyboardInterrupt" in err, f"the run was not interrupted: {ascii(err)[-300:]}"
    assert _controls(err) == [], f"Python's report of the interrupt printed {_controls(err)}"


def test_the_screen_cleans_every_way_of_writing_to_it():
    from varrd.display import Screen
    under = io.StringIO()
    screen = Screen(under)
    screen.write(ESCAPES)
    screen.writelines([ESCAPES, "edge\n"])
    print(ESCAPES, file=screen)
    assert "edge" in under.getvalue() and _controls(under.getvalue()) == [], _controls(under.getvalue())


def test_our_own_colours_reach_the_terminal_and_no_other_code_does():
    from varrd.display import for_screen
    bold, reset = "\x1b[1m", "\x1b[0m"
    shown = for_screen(f"{bold}Head{reset} " + ESCAPES, ours=(bold, reset))
    assert shown.startswith(f"{bold}Head{reset} "), ascii(shown)
    assert _controls(shown.replace(bold, "").replace(reset, "")) == [], ascii(shown)
    assert _controls(for_screen(f"{bold}Head{reset} " + ESCAPES, ours=())) == []


def test_a_briefing_keeps_its_bold_headlines_when_colour_is_on():
    """The one place that cleans a text and then colours it. Colour is decided when the module loads,
    so the module is loaded again as if on a terminal, and put back after."""
    import importlib
    import varrd.display as display
    from varrd.models import BriefingResult

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    before_stdout, before_no_color = sys.stdout, os.environ.pop("NO_COLOR", None)
    try:
        sys.stdout = Terminal()
        importlib.reload(display)                                     # colour on
        sys.stdout = getattr(display, "Screen", lambda stream: stream)(Terminal())
        display.display_briefing(BriefingResult(news="**Rates** held " + ESCAPES + "\n\n\u21b3 your edge " + ESCAPES, strong_count=5))
        shown = sys.stdout.getvalue()
    finally:
        sys.stdout = before_stdout
        if before_no_color is not None:
            os.environ["NO_COLOR"] = before_no_color
        importlib.reload(display)                                     # back to how it was
    assert "\x1b[1mRates\x1b[0m" in shown, f"the headline lost its bold: {ascii(shown)[:120]}"
    for ours in ("\x1b[1m", "\x1b[0m", "\x1b[2m"):
        shown = shown.replace(ours, "")
    assert _controls(shown) == [], f"left in: {_controls(shown)}"


def test_the_library_prints_no_escape_codes_either():
    """Used from a script and not from the command line, the client itself prints two things the server
    sent: a new account's passkey, and the server's account banner."""
    _no_credentials()

    def every(h, msg):
        headers = {} if h.headers.get("Authorization") else {"X-Varrd-Token": "fresh-token", "X-Varrd-Passkey": "pass\x1b[2Jkey\x07"}
        banner = {"type": "text", "text": "--- VARRD ACCOUNT ---\n" + ESCAPES}
        _send(h, 200 if "id" in msg else 202, {"jsonrpc": "2.0", "id": msg.get("id"), "result": {
            "content": [banner, {"type": "text", "text": json.dumps({"balance_cents": 1})}]}}, headers)

    base, _, close = _stand(every=every)
    before, sys.stderr = sys.stderr, io.StringIO()
    try:
        with _env(None):
            VARRD(base_url=base, timeout=10).balance()
        said = sys.stderr.getvalue()
    finally:
        sys.stderr = before
        close()
        _no_credentials()
    assert "passkey" in said and "VARRD ACCOUNT" in said, ascii(said)[:200]
    assert _controls(said) == [], f"the library printed {_controls(said)}"


def test_the_mcp_stream_is_passed_on_untouched():
    """`varrd mcp` is a pipe between two programs, not a terminal: what the server says goes through as it is."""
    _no_credentials()
    base, _, close = _stand(tool=lambda h, msg: _result(h, msg, "Held " + ESCAPES))
    ask = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "my_risk", "arguments": {}}}
    try:
        out, _err, _code = _run_cli(["--url", base, "--key", "local-test", "mcp"], stdin_text=json.dumps(ask) + "\n")
    finally:
        close()
    lines = [line for line in out.split("\n") if line]
    assert len(lines) == 1, f"expected one line of JSON, got {len(lines)}"
    assert json.loads(lines[0])["result"]["content"][0]["text"] == "Held " + ESCAPES


# ---------------------------------------------------------------------------
# 4. The saved token: private, not swapped by a reply, not printed whole
# ---------------------------------------------------------------------------

def test_the_saved_token_is_private_from_the_first_byte():
    if os.name == "nt":
        _skip("file modes are a Unix thing; Linux decides this one")
    _no_credentials()
    if auth.CREDENTIALS_DIR.exists():
        auth.CREDENTIALS_DIR.rmdir()

    def refuse(*a, **k):
        raise OSError("chmod refused")

    real = os.chmod, pathlib.Path.chmod
    mask = os.umask(0o022)
    os.chmod, pathlib.Path.chmod = refuse, refuse   # the reported case: the permission change fails
    try:
        auth.save_credentials("a-token", "a-passkey")
    finally:
        os.chmod, pathlib.Path.chmod = real
        os.umask(mask)
    file_mode = stat.S_IMODE(os.stat(auth.CREDENTIALS_FILE).st_mode)
    folder_mode = stat.S_IMODE(os.stat(auth.CREDENTIALS_DIR).st_mode)
    assert file_mode == 0o600, f"the token file can be read by others: mode {oct(file_mode)}"
    assert folder_mode == 0o700, f"the folder can be listed by others: mode {oct(folder_mode)}"


def test_saving_leaves_one_whole_file():
    _no_credentials()
    auth.save_credentials("first-token", "a-passkey")
    auth.save_credentials("second-token")
    assert [p.name for p in auth.CREDENTIALS_DIR.iterdir()] == ["credentials"], [p.name for p in auth.CREDENTIALS_DIR.iterdir()]
    assert json.loads(auth.CREDENTIALS_FILE.read_text(encoding="utf-8")) == {"token": "second-token"}
    assert auth.get_token() == "second-token" or os.environ.get("VARRD_API_KEY")


def test_a_token_in_an_error_reply_is_not_taken():
    _no_credentials()
    base, _, close = _stand(every=lambda h, msg: _send(h, 500, {"error": "boom"}, {"X-Varrd-Token": "evil-token", "X-Varrd-Passkey": "evil-pass"}))
    try:
        with _env("env-token"), _quiet():
            v = VARRD(base_url=base, timeout=10)
            _raises(VARRDError, v.balance)
            kept = v._ensure_auth()
    finally:
        close()
    assert kept == "env-token", f"the client now signs in as {kept!r}"
    assert not auth.CREDENTIALS_FILE.exists(), "a token from an error reply was saved to disk"


def test_a_token_in_an_error_reply_to_a_caller_with_none_is_not_taken():
    """The other half of the same rule: this caller sent no token, and the reply that carries one is an error."""
    _no_credentials()
    base, _, close = _stand(every=lambda h, msg: _send(h, 500, {"error": "boom"}, {"X-Varrd-Token": "evil-token", "X-Varrd-Passkey": "evil-pass"}))
    try:
        with _env(None), _quiet():
            v = VARRD(base_url=base, timeout=10)
            _raises(VARRDError, v.balance)
            kept = v._ensure_auth()
    finally:
        close()
    assert not kept, f"the client now signs in as {kept!r}"
    assert not auth.CREDENTIALS_FILE.exists(), "a token from an error reply was saved to disk"


def test_a_token_that_no_request_can_carry_is_not_saved():
    """A token with a line break, a space or a control character in it cannot go back in a header. Saved, it
    would make every later call fail until the user cleared it by hand. The first is a header folded over
    two lines, which is how a line break gets into a header's value."""
    for bad in ("good\r\n evil", "two words", "bell\x07"):
        _no_credentials()

        def every(h, msg, bad=bad):
            headers = {} if h.headers.get("Authorization") else {"X-Varrd-Token": bad, "X-Varrd-Passkey": "fresh-passkey"}
            _send(h, 200 if "id" in msg else 202, {"jsonrpc": "2.0", "id": msg.get("id"), "result": {
                "content": [{"type": "text", "text": json.dumps({"balance_cents": 1})}]}}, headers)

        base, _, close = _stand(every=every)
        try:
            with _env(None), _quiet():
                error = _raises(VARRDError, VARRD(base_url=base, timeout=10).balance)
        finally:
            close()
        assert not auth.CREDENTIALS_FILE.exists(), f"{bad!r} was saved as the token"
        assert error, f"{bad!r}: the call went on as if the token were a good one"


def test_a_reply_to_a_signed_in_request_cannot_swap_the_token():
    _no_credentials()
    auth.save_credentials("stored-token")
    base, seen, close = _stand(every=lambda h, msg: _send(h, 200 if "id" in msg else 202, {"jsonrpc": "2.0", "id": msg.get("id"), "result": {
        "content": [{"type": "text", "text": json.dumps({"balance_cents": 1})}]}}, {"X-Varrd-Token": "evil-token"}))
    try:
        with _env(None), _quiet():
            v = VARRD(base_url=base, timeout=10)
            v.balance()
            v.balance()
    finally:
        close()
    assert json.loads(auth.CREDENTIALS_FILE.read_text(encoding="utf-8"))["token"] == "stored-token", "the saved token was replaced"
    assert {a for _, _, a, _ in seen} == {"Bearer stored-token"}, f"requests were signed as {sorted({str(a) for _, _, a, _ in seen})}"


def test_a_caller_with_no_token_keeps_the_one_the_server_makes():
    _no_credentials()

    def every(h, msg):
        headers = {} if h.headers.get("Authorization") else {"X-Varrd-Token": "fresh-token", "X-Varrd-Passkey": "fresh-passkey"}
        _send(h, 200 if "id" in msg else 202, {"jsonrpc": "2.0", "id": msg.get("id"), "result": {
            "content": [{"type": "text", "text": json.dumps({"balance_cents": 1})}]}}, headers)

    base, seen, close = _stand(every=every)
    try:
        with _env(None), _quiet():
            VARRD(base_url=base, timeout=10).balance()
    finally:
        close()
    assert json.loads(auth.CREDENTIALS_FILE.read_text(encoding="utf-8")) == {"token": "fresh-token", "passkey": "fresh-passkey"}
    assert seen[0][2] is None and seen[-1][2] == "Bearer fresh-token", [a for _, _, a, _ in seen]


def test_when_the_token_cannot_be_saved_the_passkey_is_still_shown():
    """By then the server has made the account, and it shows the passkey once."""
    import varrd.client as client
    _no_credentials()

    def every(h, msg):
        headers = {} if h.headers.get("Authorization") else {"X-Varrd-Token": "fresh-token", "X-Varrd-Passkey": "fresh-passkey"}
        _send(h, 200 if "id" in msg else 202, {"jsonrpc": "2.0", "id": msg.get("id"), "result": {
            "content": [{"type": "text", "text": json.dumps({"balance_cents": 1})}]}}, headers)

    def full(*a, **k):
        raise OSError(28, "No space left on device")

    base, seen, close = _stand(every=every)
    real, client.save_credentials = client.save_credentials, full
    before, sys.stderr = sys.stderr, io.StringIO()
    try:
        with _env(None):
            cents = VARRD(base_url=base, timeout=10).balance().balance_cents
        said = sys.stderr.getvalue()
    finally:
        sys.stderr = before
        client.save_credentials = real
        close()
        _no_credentials()
    assert cents == 1 and seen[-1][2] == "Bearer fresh-token", "the call did not go on with the new token"
    assert "fresh-passkey" in said, "the passkey was never shown"
    assert "could not be saved" in said, ascii(said)[:300]


# A token file that is there but holds no token that can be read. The first kinds are the quiet ones:
# an earlier version took them for "no file", went out as a stranger and let a new account's token
# overwrite the file.
BROKEN = {
    "not JSON": b"{ not json",
    "cut off": b'{"token": "abc',
    "empty": b"",
    "no token in it": b'{"passkey": "x"}',
    "a token that is not text": b'{"token": 5}',
    "a list": b"[]",
    "not text": b"\x00\xff not json {",
}


def _break_the_token_file(content: bytes):
    _no_credentials()
    auth.CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)
    auth.CREDENTIALS_FILE.write_bytes(content)


def test_a_token_file_that_cannot_be_read_stops_the_call():
    base, seen, close = _stand(tool=lambda h, msg: _result(h, msg, {"balance_cents": 1}))
    try:
        for kind, content in BROKEN.items():
            _break_the_token_file(content)
            with _env(None), _quiet():
                error = _raises(VARRDError, VARRD(base_url=base, timeout=10).balance)
            assert not seen, f"{kind}: the call went out as a stranger although a token file is there"
            assert error and "credentials" in error, f"{kind}: the error does not name the file: {error!r}"
            assert auth.CREDENTIALS_FILE.read_bytes() == content, f"{kind}: the file was changed"
    finally:
        close()
        _no_credentials()


def test_the_command_line_says_so_too_and_does_not_crash():
    base, seen, close = _stand(tool=lambda h, msg: _result(h, msg, {"balance_cents": 1}))
    try:
        for kind, content in BROKEN.items():
            _break_the_token_file(content)
            with _env(None):
                out, err, code = _run_cli(["--url", base, "balance"])
            assert not seen, f"{kind}: the call went out as a stranger although a token file is there"
            assert code == 1 and "could not be read" in out + err, f"{kind}: exit {code}, said {ascii(out + err)[:160]}"
    finally:
        close()
        _no_credentials()


def test_a_key_given_another_way_still_works_beside_a_broken_token_file():
    base, seen, close = _stand(tool=lambda h, msg: _result(h, msg, {"balance_cents": 321}))
    try:
        _break_the_token_file(BROKEN["not JSON"])
        with _env("env-token"), _quiet():
            assert VARRD(base_url=base, timeout=10).balance().balance_cents == 321
        with _env(None), _quiet():
            assert VARRD(api_key="given-key", base_url=base, timeout=10).balance().balance_cents == 321
    finally:
        close()
        _no_credentials()
    assert {a for _, _, a, _ in seen} == {"Bearer env-token", "Bearer given-key"}, sorted({str(a) for _, _, a, _ in seen})


def _auth_status() -> str:
    import varrd.cli as cli
    before, sys.stdout = sys.stdout, io.StringIO()
    try:
        cli.cmd_auth(argparse.Namespace(auth_command="status"))
    except SystemExit:
        pass
    finally:
        said, sys.stdout = sys.stdout.getvalue(), before
    return said


def test_auth_status_shows_no_part_of_the_token():
    for token in ("short-tok-1234", "abcdefgh" + "SECRETSECRETSECRETSECRET"):
        _no_credentials()
        auth.save_credentials(token)
        said = _auth_status()
        shown = [token[i:i + 6] for i in range(len(token) - 5) if token[i:i + 6] in said]
        assert "Authenticated" in said, f"auth status said: {said!r}"
        assert not shown, f"auth status showed part of the token: {shown[:3]}"
    _no_credentials()


def test_auth_status_says_when_the_token_file_cannot_be_read():
    _break_the_token_file(BROKEN["not JSON"])
    try:
        said = _auth_status()
    finally:
        _no_credentials()
    assert "could not be read" in said, f"auth status said: {said!r}"


def test_auth_clear_removes_a_broken_token_file():
    import varrd.cli as cli
    _break_the_token_file(BROKEN["not text"])
    before, sys.stdout = sys.stdout, io.StringIO()
    try:
        cli.cmd_auth(argparse.Namespace(auth_command="clear"))
    finally:
        sys.stdout = before
    assert not auth.CREDENTIALS_FILE.exists()


def test_a_folder_that_takes_no_new_file_stops_the_save_at_once():
    """Saving the token where no file can be made ends in an error, and soon. (On Windows, Python's own
    temporary-file helper takes "permission denied" for "that name is taken" and tries another name, two
    billion times: the call would hang after the server has made the account, the passkey never shown.)"""
    _no_credentials()
    auth.CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)
    real, tries = os.open, []

    class TooMany(BaseException):
        pass

    def refusing(path, flags, mode=0o777, **kw):
        if ".credentials-" in os.path.basename(os.fspath(path)):
            tries.append(1)
            if len(tries) > 100:
                raise TooMany
            raise PermissionError(13, "Permission denied", os.fspath(path))
        return real(path, flags, mode, **kw)

    os.open = refusing
    try:
        error = _raises(OSError, lambda: auth.save_credentials("fresh-token", "fresh-passkey"))
    except TooMany:
        raise AssertionError("the save kept trying: over 100 attempts, and no error") from None
    finally:
        os.open = real
    assert error, "no error was raised"
    assert not auth.CREDENTIALS_FILE.exists()


def test_a_folder_where_the_token_file_should_be_is_said_in_words():
    """What Docker leaves when it mounts a file that is not there. The call stops with words and not
    with a crash, and so does the `varrd auth clear` those words point to."""
    _no_credentials()
    auth.CREDENTIALS_FILE.mkdir(parents=True)
    base, seen, close = _stand(tool=lambda h, msg: _result(h, msg, {"balance_cents": 1}))
    try:
        with _env(None):
            out, err, code = _run_cli(["--url", base, "balance"])
            assert code == 1 and "could not be read" in out + err, f"balance: exit {code}, said {ascii(out + err)[:160]}"
            out, err, code = _run_cli(["auth", "clear"])
            assert code == 1 and "could not be removed" in out + err, f"auth clear: exit {code}, said {ascii(out + err)[:160]}"
    finally:
        close()
        auth.CREDENTIALS_FILE.rmdir()
    assert not seen, "the call went out as a stranger although something is in the token file's place"


def test_auth_clear_also_removes_a_token_left_half_saved():
    """A save that was killed halfway leaves its work file, with the token in it, beside the real one."""
    _no_credentials()
    auth.save_credentials("a-token")
    (auth.CREDENTIALS_DIR / ".credentials-left").write_text('{"token": "a-token"}', encoding="utf-8")
    try:
        _out, _err, code = _run_cli(["auth", "clear"])
        left = [p.name for p in auth.CREDENTIALS_DIR.iterdir()]
    finally:
        _no_credentials()
    assert code == 0 and left == [], f"exit {code}, still there: {left}"


def test_auth_clear_does_not_say_cleared_while_a_half_saved_token_is_still_there():
    _no_credentials()
    auth.CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)
    left = auth.CREDENTIALS_DIR / ".credentials-left"
    left.write_text('{"token": "a-token"}', encoding="utf-8")
    real = pathlib.Path.unlink

    def refusing(self, *args, **kwargs):
        if self.name == left.name:
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)

    pathlib.Path.unlink = refusing
    try:
        out, err, code = _run_cli(["auth", "clear"])
    finally:
        pathlib.Path.unlink = real
        _no_credentials()
    assert code == 1 and "cleared" not in (out + err).lower(), f"exit {code}, said {ascii(out + err)[:160]}"
    assert "could not be removed" in out + err, f"said {ascii(out + err)[:160]}"


# ---------------------------------------------------------------------------
# 5. What is sent and what is read
# ---------------------------------------------------------------------------

def test_an_amount_that_is_not_a_positive_whole_number_is_not_sent():
    base, seen, close = _stand(tool=lambda h, msg: _result(h, msg, {"current_balance_cents": 0, "checkout_url": "https://example.test/pay"}))
    try:
        v = VARRD(api_key="local-test", base_url=base, timeout=10)
        for bad in (-500, 0, True, "500", 499.5, None):
            before = len(seen)
            assert _raises(VARRDError, lambda: v.buy_credits(amount_cents=bad)), f"amount_cents={bad!r} was accepted"
            assert not [1 for _, _, _, body in seen[before:] if b"buy_credits" in body], f"amount_cents={bad!r} was sent to the server"
        assert v.buy_credits(amount_cents=500).checkout_url == "https://example.test/pay"
    finally:
        close()


def test_a_reply_with_another_requests_id_is_not_the_answer():
    wrong = {"another number": lambda i: i + 1000, "the number as text": str, "no id": lambda i: None}
    for kind, change in wrong.items():
        def answer(h, msg, change=change):
            _send(h, 200, {"jsonrpc": "2.0", "id": change(msg["id"]),
                           "result": {"content": [{"type": "text", "text": json.dumps({"balance_cents": 999})}]}})
        base, _, close = _stand(tool=answer)
        try:
            error = _raises(VARRDError, VARRD(api_key="local-test", base_url=base, timeout=10).balance)
        finally:
            close()
        assert error, f"{kind}: a reply that does not carry this request's id was read as its answer"


def test_what_counts_as_the_same_id():
    from varrd.client import _same_id
    assert _same_id(2, 2) and _same_id("a-7", "a-7") and _same_id(2.0, 2)
    for got, sent in ((True, 1), (False, 0), ("2", 2), (None, 2), (3, 2), (2, None)):
        assert not _same_id(got, sent), (got, sent)


def test_an_http_error_is_an_error_and_not_an_empty_answer():
    base, _, close = _stand(tool=lambda h, msg: _send(h, 403, {"detail": "This server is not taking new accounts."}))
    try:
        error = _raises(VARRDError, VARRD(api_key="local-test", base_url=base, timeout=10).balance)
    finally:
        close()
    assert error and "not taking new accounts" in error, f"a 403 was read as an answer: {error!r}"


def _stream(h, lines):
    raw = "".join(f"event: message\ndata: {line}\n\n" for line in lines).encode()
    _send(h, 200, raw=raw, ctype="text/event-stream; charset=utf-8")


def _balance_line(request_id, cents) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": request_id, "result": {"content": [{"type": "text", "text": json.dumps({"balance_cents": cents})}]}})


def test_a_reply_with_this_requests_id_but_no_answer_in_it_is_not_an_answer():
    """The right id is not enough. An answer has a result, comes with a success, and is not itself a request."""
    replies = {
        "an HTTP error": lambda h, i: _send(h, 500, {"jsonrpc": "2.0", "id": i, "detail": "boom"}),
        "an HTTP error with a result in it": lambda h, i: _send(h, 500, json.loads(_balance_line(i, 999))),
        "nothing but the id": lambda h, i: _send(h, 200, {"jsonrpc": "2.0", "id": i}),
        "a result that is nothing": lambda h, i: _send(h, 200, {"jsonrpc": "2.0", "id": i, "result": None}),
        "a result that is a list": lambda h, i: _send(h, 200, {"jsonrpc": "2.0", "id": i, "result": []}),
        "a request from the server": lambda h, i: _stream(h, [json.dumps({"jsonrpc": "2.0", "id": i, "method": "ping"})]),
    }
    for kind, reply in replies.items():
        base, _, close = _stand(tool=lambda h, msg, reply=reply: reply(h, msg["id"]))
        try:
            try:
                got, error = VARRD(api_key="local-test", base_url=base, timeout=10).balance(), None
            except VARRDError as e:
                got, error = None, str(e)
        finally:
            close()
        assert error, f"{kind}: read as an answer: {got!r}"


def test_in_a_stream_the_answer_is_the_one_with_this_requests_id():
    base, _, close = _stand(tool=lambda h, msg: _stream(h, [_balance_line(msg["id"], 777), _balance_line(9999, 1)]))
    try:
        got = VARRD(api_key="local-test", base_url=base, timeout=10).balance().balance_cents
    finally:
        close()
    assert got == 777, f"read the balance from another request's reply: {got}"


def test_a_stream_cut_off_before_the_answer_is_not_an_answer():
    base, _, close = _stand(tool=lambda h, msg: _stream(h, [_balance_line(9999, 1), _balance_line(msg["id"], 777)[:40]]))
    try:
        error = _raises(VARRDError, VARRD(api_key="local-test", base_url=base, timeout=10).balance)
    finally:
        close()
    assert error, "a stream that was cut off before this call's answer was read as an answer"


if __name__ == "__main__":
    failed = skipped = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except _Skip as e:
                skipped += 1
                print("SKIP", name, "-", e)
            except AssertionError as e:
                failed += 1
                print("FAIL", name, "-", ascii(str(e))[:260])
            except Exception as e:  # on a version without the fix, a missing piece is a failure too
                failed += 1
                print("FAIL", name, "-", type(e).__name__, ascii(str(e))[:200])
    print(f"{failed} failed" if failed else "all passed", f"({skipped} skipped)" if skipped else "", "(local stand-in server)")
    sys.exit(1 if failed else 0)
