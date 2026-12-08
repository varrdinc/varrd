"""VARRD client — thin HTTP wrapper around the VARRD MCP server.

Usage:
    from varrd import VARRD

    v = VARRD()                          # auto-auth (anonymous agent)
    v = VARRD(api_key="your-key")        # explicit key

    # Free
    v.balance()
    v.edges()                            # this account's own edges: what is firing
    v.edges(depth=1)                     # direction, stats and trade levels
    v.edges(depth=2, edge_id="abc123")   # full methodology
    v.buy_credits()                      # Stripe Checkout link (card)
    v.buy_credits(payment_method="crypto")  # USDC on Base
    v.search("momentum on tech stocks")
    v.get_hypothesis("hyp_abc123")

    # Research (charged for what the run cost)
    r = v.research("When RSI drops below 25 on SPY, is there a bounce?")
    r = v.research("test it", session_id=r.session_id)

    # Autonomous discovery (charged for what the run cost)
    d = v.discover("mean reversion on large-cap stocks")

    # This account's own trading record (free; the plan must include Risk)
    v.upload(["fills_2026.csv"])         # bytes sent unchanged, sha256 checked
    v.risk()                             # what is held, then "habits", "brief", ...
    v.trading_data("SELECT * FROM trades LIMIT 5")
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import requests

from varrd.auth import get_token, save_credentials
from varrd.models import (
    BalanceResult,
    BuyCreditsResult,
    DiscoverResult,
    EdgesResult,
    HypothesisDetail,
    ResetResult,
    ResearchResult,
    SearchResult,
    UploadReceipt,
)

DEFAULT_BASE_URL = "https://app.varrd.com"
DEFAULT_TIMEOUT = 300  # 5 minutes — research calls can be slow


class VARRDError(Exception):
    """Base exception for VARRD client errors."""


class PaymentRequired(VARRDError):
    """Raised when credits are depleted (HTTP 402)."""

    def __init__(self, detail: dict | str | None = None):
        self.detail = detail
        super().__init__("Credits depleted. Purchase more at https://app.varrd.com")


class AuthError(VARRDError):
    """Raised on authentication failure (HTTP 401)."""


class RateLimited(VARRDError):
    """Raised on rate limit (HTTP 429)."""


class VARRD:
    """VARRD trading edge discovery client.

    Connects to the VARRD MCP server over HTTP. Handles authentication,
    session management, and response parsing automatically.

    Args:
        api_key: API key or JWT. If not provided, checks VARRD_API_KEY env
                 var, then ~/.varrd/credentials, then auto-creates an
                 anonymous agent on first call.
        base_url: VARRD server URL. Defaults to https://app.varrd.com.
        timeout: Request timeout in seconds. Defaults to 300.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._mcp_session_id: str | None = None
        self._req_id = 0
        self._initialized = False
        # One HTTP session for the life of the client, so cookies are kept. The server holds a research
        # conversation in ONE of its tasks and its load balancer says which by a cookie; a client that
        # drops the cookie has its next turn sent to any task, and the others answer "Session not found".
        self._http = requests.Session()

    # ------------------------------------------------------------------
    # Public API — free tools
    # ------------------------------------------------------------------

    def balance(self) -> BalanceResult:
        """Check credit balance. Free, no credits consumed.

        Also auto-detects completed payments — call after your user pays
        via a checkout link to confirm credits were added.
        """
        data = self._call_tool("check_balance", {})
        return BalanceResult.model_validate(data)

    def edges(
        self,
        depth: int = 0,
        edge_id: str | None = None,
        market: str | None = None,
        status: str | None = None,
        direction: str | None = None,
        timeframe: str | None = None,
        asset_class: str | None = None,
        section: str | None = None,
    ) -> EdgesResult:
        """This account's own validated edges, live. Free at every depth.

        These are the edges this account has found and validated (test an
        idea with research() to get one). A new account has none yet; that
        is an empty answer, not an error.

            depth=0: Markets and status only — see what is firing.
            depth=1: Direction, stats and trade levels for all active edges.
            depth=2: Full audit trail — methodology, formula, performance.
                Use section= to drill into setup_code, horizons, analytics,
                occurrences, or view.

        Args:
            depth: 0, 1 or 2. All free.
            edge_id: Specific edge ID for detail. Omit for all edges.
            market: Filter by market symbol (e.g. 'SPY', 'BTC').
            status: Filter: 'firing', 'pending', 'active'.
            direction: Filter: 'LONG' or 'SHORT'.
            timeframe: Filter: '60min', '120min', '240min', '480min', 'daily', 'weekly'.
            asset_class: Filter: 'equities', 'crypto'.
            section: Drill-down at depth=2:
                setup_code, horizons, analytics, occurrences, view.

        Returns:
            EdgesResult with text (depth 0/1) or structured data (depth 2).
        """
        args: dict[str, Any] = {"depth": depth}
        if edge_id:
            args["edge_id"] = edge_id
        if market:
            args["market"] = market
        if status:
            args["status"] = status
        if direction:
            args["direction"] = direction
        if timeframe:
            args["timeframe"] = timeframe
        if asset_class:
            args["asset_class"] = asset_class
        if section:
            args["section"] = section
        data = self._call_tool("varrd_edges", args)
        text = data.get("text", "") if isinstance(data, dict) else str(data)
        return EdgesResult(text=text, depth=depth)

    def search(
        self,
        query: str,
        market: str | None = None,
        limit: int = 10,
    ) -> SearchResult:
        """Search saved strategies by keyword or natural language.

        Args:
            query: Search query (e.g. 'momentum strategies', 'RSI oversold').
            market: Optional market filter.
            limit: Max results to return.

        Returns:
            SearchResult ranked by relevance.
        """
        args: dict[str, Any] = {"query": query, "limit": limit}
        if market:
            args["market"] = market
        data = self._call_tool("search", args)
        return SearchResult.model_validate(data)

    def get_hypothesis(self, hypothesis_id: str) -> HypothesisDetail:
        """Get full details for a specific strategy.

        Note: Trade levels from get_hypothesis may be stale (from when last
        tested). Use edges() for fresh levels on firing strategies, or
        research() to load and get fresh trade setup.

        Args:
            hypothesis_id: The hypothesis ID from edges or search results.

        Returns:
            HypothesisDetail with formula, metrics, and version history.
        """
        data = self._call_tool("get_hypothesis", {"hypothesis_id": hypothesis_id})
        return HypothesisDetail.model_validate(data)

    def buy_credits(
        self,
        amount_cents: int = 500,
        payment_intent_id: str | None = None,
        payment_method: str | None = None,
    ) -> BuyCreditsResult:
        """Ask for a way to add credits. Calling this pays nothing by itself.

        By card (the default): returns a Stripe Checkout link for a person
        to open and pay. Call balance() afterwards to see the credit.

        By USDC on Base (payment_method="crypto"):
            1. Call without payment_intent_id to get a deposit address.
            2. Send USDC to that address on Base network.
            3. Call again with the payment_intent_id to confirm.

        Or buy at https://app.varrd.com (Usage & Billing section).

        Args:
            amount_cents: Amount in cents (default 500 = $5.00). Minimum $5.
            payment_intent_id: From step 1. Pass this after sending USDC.
            payment_method: 'card' or 'crypto'. Omit for the server's default.

        Returns:
            BuyCreditsResult with a checkout link, a deposit address, or a confirmation.
        """
        args: dict[str, Any] = {"amount_cents": amount_cents}
        if payment_method:
            args["payment_method"] = payment_method
        if payment_intent_id:
            args["payment_intent_id"] = payment_intent_id
        data = self._call_tool("buy_credits", args)
        return BuyCreditsResult.model_validate(data)

    def reset(self, session_id: str) -> ResetResult:
        """Reset a broken research session. Free, no credits consumed.

        Args:
            session_id: The session ID to reset.

        Returns:
            ResetResult confirming the reset.
        """
        data = self._call_tool("reset_session", {"session_id": session_id})
        return ResetResult.model_validate(data)

    # ------------------------------------------------------------------
    # Public API — research tools (cost credits)
    # ------------------------------------------------------------------

    def research(
        self,
        message: str,
        session_id: str | None = None,
    ) -> ResearchResult:
        """Talk to VARRD AI — multi-turn research conversation.

        First call (no session_id) starts a new session. Pass the returned
        session_id to continue the conversation.

        Typical flow:
            r = v.research("When RSI < 25 on SPY, is there a bounce?")
            r = v.research("test it", session_id=r.session_id)
            r = v.research("show me the trade setup", session_id=r.session_id)

        Check r.context.has_edge (True/False) and r.context.next_actions
        to know when to stop and what to say next.

        Args:
            message: Your trading idea, question, or instruction.
            session_id: Session ID from a previous call. Omit to start new.

        Returns:
            ResearchResult with text, widgets, and context.
        """
        args: dict[str, Any] = {"message": message}
        if session_id:
            args["session_id"] = session_id
        data = self._call_tool("varrd_ai", args)
        return ResearchResult.model_validate(data)

    def discover(
        self,
        topic: str,
        markets: list[str] | None = None,
        test_type: str = "event_study",
        search_mode: str = "focused",
        asset_classes: list[str] | None = None,
    ) -> DiscoverResult:
        """Launch autonomous research — VARRD discovers and tests an edge.

        Give it a topic and it handles everything: generates a hypothesis,
        loads data, charts, runs statistical tests, and gets trade setup
        if an edge is found. Each call tests ONE hypothesis.

        Args:
            topic: Research topic (e.g. 'momentum on semiconductors').
            markets: Focus markets (e.g. ['SPY', 'QQQ']). Omit for auto.
            test_type: 'event_study', 'backtest', or 'both'.
            search_mode: 'focused' (stay close) or 'explore' (creative).
            asset_classes: Limit to 'crypto', 'equities'.

        Returns:
            DiscoverResult with edge verdict and trade setup.
        """
        args: dict[str, Any] = {"topic": topic}
        if markets:
            args["markets"] = markets
        if test_type != "event_study":
            args["test_type"] = test_type
        if search_mode != "focused":
            args["search_mode"] = search_mode
        if asset_classes:
            args["asset_classes"] = asset_classes
        data = self._call_tool("autonomous_varrd_ai", args)
        return DiscoverResult.model_validate(data)

    def briefing(self) -> "BriefingResult":
        """Get a personalized market news briefing based on your own edges.

        Profiles your validated strategies, searches today's news for the
        instruments you trade, and writes a digest connecting each headline
        to your specific book. Requires 5+ strong edges. Costs credits.

        Returns:
            BriefingResult with profile, news text, and metadata.
        """
        from varrd.models import BriefingResult
        data = self._call_tool("get_briefed", {})
        return BriefingResult.model_validate(data)

    # ------------------------------------------------------------------
    # Public API — this account's own trading record (free)
    # ------------------------------------------------------------------

    def upload(self, paths: list[str]) -> list[UploadReceipt]:
        """Add trade files (broker exports, statements, any layout) to this account's own record.

        Each file's bytes are sent unchanged to a 10-minute upload link the
        server hands out. Nothing is retyped, parsed or summarized on the way.
        The server answers with the byte count and sha256 it received, and
        each receipt says whether they match the file on disk.

        The account must be a signed-up account whose plan includes Risk;
        otherwise the server's own sentence saying why is raised as VARRDError.

        Args:
            paths: Files to send.

        Returns:
            One UploadReceipt per file. Follow a job with risk("upload_status", job_id=...).
        """
        files = [Path(p) for p in paths]
        missing = [str(p) for p in files if not p.is_file()]
        if missing:
            raise VARRDError(f"Not a file: {', '.join(missing)}")
        said = self._as_text(self._call_tool("upload_trading_data", {}))
        link = next((t for t in said.replace('"', " ").split() if "/api/data/link/" in t), "")
        if not link:
            raise VARRDError(said)  # the server's own sentence: no account behind the key, or no Risk on the plan
        if urlsplit(link).netloc != urlsplit(self._base_url).netloc:
            # A person's trade file goes to the server they pointed this client at, and nowhere else.
            raise VARRDError(f"The upload link points at {urlsplit(link).netloc}, not {urlsplit(self._base_url).netloc}. Nothing was sent.")
        out = []
        for p in files:
            digest, size = hashlib.sha256(), 0
            with p.open("rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    digest.update(chunk)
                    size += len(chunk)
            with p.open("rb") as f:
                r = self._http.put(
                    link.rstrip("/") + "/" + quote(p.name),
                    data=f,
                    headers={"Content-Type": "application/octet-stream", "Content-Length": str(size)},
                    timeout=self._timeout,
                )
            try:
                body = r.json()
            except (ValueError, requests.JSONDecodeError):
                body = {}
            if r.status_code != 200 or not body.get("files"):
                raise VARRDError(f"{p.name}: {body.get('detail') or f'HTTP {r.status_code}'}")
            receipt = UploadReceipt.model_validate(body["files"][0])
            receipt.matches = receipt.sha256 == digest.hexdigest() and receipt.bytes == size
            out.append(receipt)
        return out

    def risk(self, what: str = "overview", job_id: str | None = None, habit: str | None = None) -> str:
        """Read this account's own Risk and trading record. Free.

        Args:
            what: 'overview' (start here), 'profile', 'habits', 'habit',
                'themes', 'decisions', 'sides', 'brief', 'alerts' or 'upload_status'.
            job_id: Only for what='upload_status': the job_id an upload returned.
            habit: Only for what='habit': the habit's id or exact title, from what='habits'.

        Returns:
            The server's answer as text.
        """
        args: dict[str, Any] = {"what": what}
        if job_id:
            args["job_id"] = job_id
        if habit:
            args["habit"] = habit
        return self._as_text(self._call_tool("my_risk", args))

    def trading_data(self, sql: str) -> str:
        """Run one read-only SQL query (SELECT or WITH) over this account's own trade record. Free.

        See a table's columns with: SELECT * FROM <table> LIMIT 1.

        Returns:
            The server's answer as text.
        """
        return self._as_text(self._call_tool("my_trading_data", {"sql": sql}))

    @staticmethod
    def _as_text(data: Any) -> str:
        """A tool answer that is prose comes back as {"text": ...}; one that is JSON comes back parsed."""
        if isinstance(data, dict) and set(data) == {"text"}:
            return str(data["text"])
        return json.dumps(data, indent=1, ensure_ascii=False)

    # ------------------------------------------------------------------
    # Internal — MCP transport
    # ------------------------------------------------------------------

    def _ensure_auth(self) -> str:
        """Resolve authentication token.

        Priority: explicit api_key > env var > stored credentials > auto-create.
        """
        if self._api_key:
            return self._api_key

        token = get_token()
        if token:
            return token

        # Auto-create: make a request with no auth, server creates anonymous agent
        # and returns JWT in the response. We'll handle this in _initialize().
        return ""

    def _next_id(self) -> int:
        self._req_id += 1
        return self._req_id

    def _post(self, body: dict) -> tuple[requests.Response, dict | None]:
        """Send a JSON-RPC request to the MCP endpoint. Retries on 429.

        Handles both JSON and SSE responses. The server uses SSE for tools/call
        to prevent CloudFront timeout on long-running operations (research,
        autonomous mode). SSE sends keepalives every 15s while the tool runs.
        """
        max_retries = 3
        for attempt in range(max_retries + 1):
            token = self._ensure_auth()
            headers: dict[str, str] = {
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            }
            if token:
                headers["Authorization"] = f"Bearer {token}"
            if self._mcp_session_id:
                headers["Mcp-Session-Id"] = self._mcp_session_id

            r = self._http.post(
                f"{self._base_url}/mcp",
                json=body,
                headers=headers,
                timeout=self._timeout,
                stream=True,
            )

            if r.status_code == 429 and attempt < max_retries:
                r.close()
                wait = 2 ** attempt  # 1s, 2s, 4s
                time.sleep(wait)
                continue

            break

        # The server names the MCP session on initialize; every later message carries it.
        self._mcp_session_id = r.headers.get("Mcp-Session-Id") or self._mcp_session_id

        # Check for auto-created token in response headers
        new_token = r.headers.get("X-Varrd-Token")
        if new_token and not self._api_key:
            self._api_key = new_token
            passkey = r.headers.get("X-Varrd-Passkey")
            save_credentials(new_token, passkey)
            if passkey:
                import sys
                print(
                    f"\n  VARRD account created.\n"
                    f"  Your passkey: {passkey}\n"
                    f"  Saved to: ~/.varrd/credentials\n"
                    f"\n"
                    f"  Keep this passkey safe. To see your strategies in the\n"
                    f"  browser, go to app.varrd.com and link your agent using\n"
                    f"  this passkey with an email and password.\n",
                    file=sys.stderr,
                )

        # Parse response based on content type
        content_type = r.headers.get("content-type", "")

        if "text/event-stream" in content_type:
            # SSE response — parse events, extract JSON-RPC result
            data = self._parse_sse(r)
        else:
            # Standard JSON response
            try:
                data = r.json()
            except (ValueError, requests.JSONDecodeError):
                data = None

        r.close()
        return r, data

    @staticmethod
    def _parse_sse(response: requests.Response) -> dict | None:
        """Parse SSE stream, extracting JSON-RPC result from message events.

        Ignores keepalive comments (lines starting with ':').
        Tracks event types: 'progress' events are logged, 'message' events
        contain the final JSON-RPC result.
        """
        data = None
        current_event = None
        for line in response.iter_lines(decode_unicode=True):
            if line.startswith("event: "):
                current_event = line[7:]
            elif line.startswith("data: "):
                try:
                    parsed = json.loads(line[6:])
                    if current_event == "message" or current_event is None:
                        data = parsed
                    # progress events are informational — skip for now
                except json.JSONDecodeError:
                    pass
                current_event = None
            elif line == "":
                current_event = None
        return data

    def _initialize(self):
        """MCP handshake — initialize + notifications/initialized."""
        if self._initialized:
            return

        r, data = self._post({
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "varrd-python", "version": __import__('varrd._version', fromlist=['__version__']).__version__},
            },
        })

        if r.status_code == 401:
            raise AuthError("Authentication failed. Check your API key.")

        # Send initialized notification
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self._initialized = True

    def forward(self, message: dict) -> dict | None:
        """Send one raw MCP JSON-RPC message and return the server's reply.

        This is what `varrd mcp` (the stdio server) runs on: the same sign-in,
        saved key and session as every other call. A notification (a message
        with no id) has no reply, so None comes back for it.
        """
        r, data = self._post(message)
        if "id" not in message:
            return None
        if data is None:
            return {"jsonrpc": "2.0", "id": message.get("id"),
                    "error": {"code": -32603, "message": f"HTTP {r.status_code} from {self._base_url}/mcp with no JSON-RPC reply"}}
        return data

    def _call_tool(self, name: str, arguments: dict) -> dict:
        """Call an MCP tool and return the parsed result.

        Raises:
            PaymentRequired: Credits depleted (402).
            AuthError: Authentication failed (401).
            RateLimited: Rate limited (429).
            VARRDError: Other server errors.
        """
        self._initialize()

        r, data = self._post({
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        })

        if r.status_code == 401:
            raise AuthError("Authentication failed. Check your API key.")
        if r.status_code == 429:
            raise RateLimited("Rate limited. Wait and retry.")

        if not data:
            raise VARRDError(f"HTTP {r.status_code}: No response data")

        # Check for JSON-RPC error
        if "error" in data:
            err = data["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise VARRDError(f"Server error: {msg}")

        result = data.get("result", {})
        content = result.get("content", [])
        is_error = result.get("isError", False)

        if not content:
            if is_error:
                raise VARRDError("Tool returned an error with no content")
            return result

        # Content may have multiple blocks (e.g. welcome banner + tool data).
        # Find the first JSON-parseable block; collect plain text separately.
        parsed = None
        plain_texts = []
        for block in content:
            text = block.get("text", "")
            try:
                candidate = json.loads(text)
                if parsed is None:
                    parsed = candidate
            except (json.JSONDecodeError, TypeError):
                if text.strip():
                    plain_texts.append(text)

        if parsed is None:
            # No JSON content — treat as plain text
            all_text = "\n".join(plain_texts) or content[0].get("text", "")
            if is_error:
                raise VARRDError(f"Tool error: {all_text}")
            return {"text": all_text}

        # Print any plain text blocks (e.g. welcome banner) to stderr
        for pt in plain_texts:
            if pt.startswith("--- VARRD ACCOUNT"):
                import sys
                print(pt, file=sys.stderr)

        # Check for 402 inside MCP result
        if isinstance(parsed, dict) and (
            parsed.get("error") == "payment_required"
            or parsed.get("x402Version")
        ):
            raise PaymentRequired(parsed)

        if is_error:
            msg = parsed.get("error", parsed) if isinstance(parsed, dict) else parsed
            raise VARRDError(f"Tool error: {msg}")

        return parsed

    def close(self):
        """Clean up the MCP session."""
        if self._mcp_session_id:
            try:
                token = self._ensure_auth()
                headers = {"Authorization": f"Bearer {token}"}
                if self._mcp_session_id:
                    headers["Mcp-Session-Id"] = self._mcp_session_id
                self._http.delete(
                    f"{self._base_url}/mcp",
                    headers=headers,
                    timeout=10,
                )
            except Exception:
                pass
            self._mcp_session_id = None
            self._initialized = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def __repr__(self):
        return f"VARRD(base_url={self._base_url!r})"
