"""VARRD CLI — trading edge discovery from the terminal.

Usage:
    varrd edges [--depth 0|1|2] [--status firing]
    varrd research "When RSI drops below 25 on SPY, is there a bounce?"
    varrd upload fills.csv [more files ...]
    varrd risk [overview|habits|brief|...]
    varrd data "SELECT * FROM trades LIMIT 5"
    varrd search "momentum strategies" [--limit 10]
    varrd hypothesis <id>
    varrd balance
    varrd buy-credits [--amount 500] [--method card|crypto] [--confirm <payment_intent_id>]
    varrd reset <session_id>
    varrd auth status
    varrd auth clear
"""

from __future__ import annotations

import argparse
import io
import sys
import traceback

# Force UTF-8 output on Windows (hypothesis names contain unicode)
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from varrd.client import VARRD, AuthError, PaymentRequired, RateLimited, VARRDError
from varrd.display import (
    display_balance,
    display_briefing,
    display_edges,
    display_hypothesis,
    display_research,
    display_reset,
    display_search,
    display_upload,
    Screen,
    BOLD,
    DIM,
    GREEN,
    RED,
    RESET,
    YELLOW,
)


def _client(args) -> VARRD:
    """Create a VARRD client from CLI args."""
    api_key = getattr(args, "key", None)
    base_url = getattr(args, "url", None) or "https://app.varrd.com"
    return VARRD(api_key=api_key, base_url=base_url)


def _handle_error(e: Exception):
    """Print a friendly error message and exit."""
    if isinstance(e, PaymentRequired):
        print(f"\n  {RED}{BOLD}Credits depleted!{RESET}")
        print(f"  Purchase more at https://app.varrd.com")
        sys.exit(1)
    elif isinstance(e, AuthError):
        print(f"\n  {RED}Authentication failed.{RESET}")
        print(f"  Set VARRD_API_KEY or run: varrd auth status")
        sys.exit(1)
    elif isinstance(e, RateLimited):
        print(f"\n  {YELLOW}Rate limited. Wait and retry.{RESET}")
        sys.exit(1)
    elif isinstance(e, VARRDError):
        print(f"\n  {RED}Error: {e}{RESET}")
        sys.exit(1)
    else:
        raise e


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_balance(args):
    try:
        v = _client(args)
        result = v.balance()
        display_balance(result)
    except Exception as e:
        _handle_error(e)


def cmd_edges(args):
    """This account's own validated edges, live."""
    try:
        v = _client(args)
        result = v.edges(
            depth=getattr(args, "depth", 0),
            edge_id=getattr(args, "edge_id", None),
            market=getattr(args, "market", None),
            status=getattr(args, "status", None),
            direction=getattr(args, "direction", None),
            timeframe=getattr(args, "timeframe", None),
            asset_class=getattr(args, "asset_class", None),
            section=getattr(args, "section", None),
        )
        display_edges(result)
    except Exception as e:
        _handle_error(e)


def cmd_upload(args):
    """Add trade files to this account's own record, bytes unchanged."""
    try:
        v = _client(args)
        receipts = v.upload(args.files)
        display_upload(receipts)
        if not all(r.matches for r in receipts):
            sys.exit(1)
    except Exception as e:
        _handle_error(e)


def cmd_risk(args):
    """Read this account's own Risk and trading record."""
    try:
        v = _client(args)
        print(v.risk(args.what, job_id=getattr(args, "job_id", None), habit=getattr(args, "habit", None)))
    except Exception as e:
        _handle_error(e)


def cmd_data(args):
    """One read-only SQL query over this account's own trade record."""
    try:
        v = _client(args)
        print(v.trading_data(args.sql))
    except Exception as e:
        _handle_error(e)


def cmd_search(args):
    try:
        v = _client(args)
        result = v.search(
            query=args.query,
            market=getattr(args, "market", None),
            limit=getattr(args, "limit", 10),
        )
        display_search(result)
    except Exception as e:
        _handle_error(e)


def cmd_hypothesis(args):
    try:
        v = _client(args)
        result = v.get_hypothesis(args.id)
        display_hypothesis(result)
    except Exception as e:
        _handle_error(e)


def cmd_reset(args):
    try:
        v = _client(args)
        result = v.reset(args.session_id)
        display_reset(result)
    except Exception as e:
        _handle_error(e)


def cmd_buy_credits(args):
    """Ask for a way to add credits: a card checkout link, or a USDC deposit address."""
    try:
        v = _client(args)
        pi_id = getattr(args, "payment_intent_id", None)
        amount = getattr(args, "amount", 500)
        result = v.buy_credits(amount_cents=amount, payment_intent_id=pi_id,
                               payment_method=getattr(args, "method", None))

        if pi_id:
            # Confirmation response
            if result.confirmed:
                print(f"\n  {GREEN}{BOLD}Payment confirmed!{RESET}")
                if result.credits_added:
                    print(f"  Credits added: {GREEN}${result.credits_added / 100:.2f}{RESET}")
                if result.new_balance_cents is not None:
                    print(f"  New balance:   {GREEN}${result.new_balance_cents / 100:.2f}{RESET}")
            else:
                print(f"\n  {YELLOW}Payment not yet confirmed.{RESET}")
                print(f"  Check that USDC was sent, then try again.")
        else:
            print(f"\n  {BOLD}Buy Credits — ${amount / 100:.2f}{RESET}")
            print(f"  Current balance: ${result.current_balance_cents / 100:.2f}")
            if result.checkout_url:
                # Card payment (default) — Stripe Checkout link
                print(f"\n  {BOLD}Pay here:{RESET}")
                print(f"  {GREEN}{result.checkout_url}{RESET}")
                print(f"\n  After payment, run: {DIM}varrd balance{RESET}")
            elif result.deposit:
                # Crypto payment — USDC on Base
                print(f"\n  {BOLD}Send USDC on Base:{RESET}")
                print(f"  Amount:  {GREEN}{result.deposit.amount_usdc} USDC{RESET}")
                print(f"  Address: {BOLD}{result.deposit.address}{RESET}")
                print(f"  Network: {result.deposit.chain}")
                print(f"\n  After sending, confirm with:")
                print(f"  {DIM}varrd buy-credits --confirm {result.payment_intent_id}{RESET}")
            else:
                print(f"\n  {DIM}Buy at: https://app.varrd.com (Usage & Billing){RESET}")

    except Exception as e:
        _handle_error(e)


# What `varrd research` says next on the user's behalf, by the label the server's `context.step` begins with.
# Only steps with ONE obvious next move are here. At any other step (a choice between setups, a duplicate of a
# saved idea, a question back to the user) the loop stops and shows how to answer, because guessing spends credit.
NEXT_SAY = {
    "PATTERN READY": "Continue",
    "VALIDATION": "Test it",
    "TESTING": "Continue",
    "EVENT STUDY COMPLETE": "Show me the trade setup",
    "RESULTS": "Show me the trade setup",
    "BACKTEST COMPLETE": "Optimize the stop loss and take profit",
}


def cmd_research(args):
    """Multi-turn research: idea -> chart -> test -> trade setup, stopping when a person has to choose."""
    try:
        v = _client(args)
        message = args.idea
        session_id = getattr(args, "session", None)
        max_turns = getattr(args, "max_turns", 15)
        asked_setup = False
        why = "turn limit reached"

        for turn in range(1, max_turns + 1):
            print(f"\n  {BOLD}--- Turn {turn} ---{RESET}")
            print(f"  {DIM}> {message[:120]}{'...' if len(message) > 120 else ''}{RESET}")

            result = v.research(message, session_id=session_id)
            session_id = result.session_id
            display_research(result)

            ctx = result.context
            label = (ctx.step or "").split(" - ")[0].strip()
            if any(w.get("type") == "trade_setup" for w in result.widgets):
                why = "trade setup shown"
                break
            say = NEXT_SAY.get(label)
            if say == "Show me the trade setup":
                if ctx.has_edge is not True or asked_setup:
                    why = "tested"
                    break
                asked_setup = True
            if not say:
                why = "tested: no edge" if label == "NO EDGE" else "optimized" if label == "OPTIMIZED" else "your answer is needed"
                break
            message = say

        done = why != "your answer is needed"
        print(f"\n  {GREEN if done else YELLOW}{'Research complete' if done else 'Stopped'} ({turn} turns): {why}{RESET}")
        if session_id:
            print(f"  {DIM}Continue this session: varrd research \"<your reply>\" --session {session_id}{RESET}")

    except Exception as e:
        _handle_error(e)


def cmd_briefing(args):
    try:
        v = _client(args)
        result = v.briefing()
        display_briefing(result)
    except Exception as e:
        _handle_error(e)


def cmd_auth(args):
    from varrd.auth import CredentialsError, get_credentials, clear_credentials, CREDENTIALS_DIR, CREDENTIALS_FILE

    subcmd = getattr(args, "auth_command", None)
    if subcmd == "clear":
        try:
            clear_credentials()
        except OSError as e:
            # Something is there that this user cannot remove as a file: a folder in the file's place,
            # a file of another user, a token left half saved. The error names which.
            print(f"  {RED}The saved credentials in {CREDENTIALS_DIR} could not be removed ({e}). "
                  f"Remove {CREDENTIALS_DIR} by hand, or move it away.{RESET}")
            sys.exit(1)
        print(f"  {GREEN}Credentials cleared.{RESET}")
    else:
        # status
        try:
            creds = get_credentials()
        except CredentialsError as e:
            print(f"  {RED}{e}{RESET}")
            sys.exit(1)
        if creds:
            # No part of the token is shown: a terminal is recorded, shared and pasted from.
            print(f"  {GREEN}Authenticated{RESET}")
            print(f"  Token: saved, {len(creds['token'])} characters (not shown)")
            print(f"  File:  {CREDENTIALS_FILE}")
        else:
            print(f"  {YELLOW}No stored credentials.{RESET}")
            print(f"  VARRD will auto-create an anonymous agent on first use.")
            print(f"  Or set VARRD_API_KEY environment variable.")


def cmd_agent_instructions(args):
    from varrd.instructions import AGENT_INSTRUCTIONS
    print(AGENT_INSTRUCTIONS)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _print_welcome():
    """Print a rich welcome guide when running `varrd` with no args."""
    print(f"""
  {BOLD}VARRD{RESET} — Trading edge discovery

  {BOLD}Quick start:{RESET}
    varrd research "RSI < 25 on SPY"    Test your own trading idea
    varrd edges                         Your validated edges: what is firing (free)
    varrd edges --depth 1               Direction, stats + trade levels (free)
    varrd upload fills.csv              Add your trade files to your own record

  {BOLD}Commands:{RESET}
    research <idea>        Multi-turn research (auto-follows workflow)
    edges                  Your own validated edges, live
    upload <file> ...      Add trade files to your own record (bytes unchanged)
    risk [what]            Your own Risk and trading record
    data "<sql>"           One read-only query over your own trades
    briefing               Personalized market news (uses your edges)
    search <query>         Find saved strategies
    hypothesis <id>        Get strategy details
    balance                Check credits
    buy-credits            Add credits ($5 min, card or crypto)
    reset <session_id>     Reset a stuck research session
    auth status|clear      Manage authentication

  {DIM}First time? Just run a research command — VARRD auto-creates
  an account and saves credentials to ~/.varrd/credentials.{RESET}

  {BOLD}AI agent?{RESET} Run: varrd agent-instructions

  MCP (recommended for AI): https://app.varrd.com/mcp
  Docs: https://github.com/varrdinc/varrd
""")


def cmd_mcp(args):
    """MCP stdio server — proxies JSON-RPC over stdin/stdout to app.varrd.com/mcp.

    Used by Claude Desktop, LobeHub, Cursor, and any MCP client that launches
    a local process. Each newline-delimited JSON-RPC message on stdin is
    forwarded to the remote HTTP endpoint; the response is written to stdout.
    """
    import json

    # The same client every other command uses: same saved key (and the key the
    # server issues on first use is saved, so the identity is kept), same MCP session.
    v = _client(args)

    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(msg, dict):
            continue

        try:
            reply = v.forward(msg)
        except Exception as e:
            reply = None if "id" not in msg else {
                "jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32603, "message": str(e)}}
        if reply is not None:  # a notification has no reply
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


def main():
    parser = argparse.ArgumentParser(
        prog="varrd",
        description="VARRD — trading edge discovery from the terminal",
    )
    parser.add_argument("--url", help="API base URL (default: https://app.varrd.com)")
    parser.add_argument("--key", help="API key (default: $VARRD_API_KEY or auto)")

    sub = parser.add_subparsers(dest="command", help="Command")

    # balance
    sub.add_parser("balance", help="Check credit balance")

    # edges
    p_edges = sub.add_parser("edges", help="Your own validated edges, live (free at every depth)")
    p_edges.add_argument("--depth", type=int, default=0, choices=[0, 1, 2],
                         help="0=markets + status, 1=direction, stats, trade levels, 2=full methodology")
    p_edges.add_argument("--edge-id", help="Specific edge ID for detail")
    p_edges.add_argument("--market", help="Filter by market symbol")
    p_edges.add_argument("--status", choices=["firing", "pending", "active"], help="Filter by status")
    p_edges.add_argument("--direction", choices=["LONG", "SHORT"], help="Filter by direction")
    p_edges.add_argument("--timeframe", help="Filter by timeframe (60min, 240min, daily, weekly, ...)")
    p_edges.add_argument("--asset-class", dest="asset_class",
                         help="Filter by asset class: equities or crypto")
    p_edges.add_argument("--section", choices=["setup_code", "horizons", "analytics", "occurrences", "view"],
                         help="Drill into one section at depth 2")

    # upload
    p_up = sub.add_parser("upload", help="Add trade files to your own record (bytes sent unchanged)")
    p_up.add_argument("files", nargs="+", help="Broker exports or statements, any layout")

    # risk
    p_risk = sub.add_parser("risk", help="Read your own Risk and trading record")
    p_risk.add_argument("what", nargs="?", default="overview",
                        choices=["overview", "profile", "habits", "habit", "themes", "decisions",
                                 "sides", "brief", "alerts", "upload_status"])
    p_risk.add_argument("--habit", help="For 'habit': the habit's id or exact title")
    p_risk.add_argument("--job-id", dest="job_id", help="For 'upload_status': the job id an upload returned")

    # data
    p_data = sub.add_parser("data", help="One read-only SQL query over your own trades")
    p_data.add_argument("sql", help="One SELECT or WITH statement")

    # search
    p_search = sub.add_parser("search", help="Search saved strategies")
    p_search.add_argument("query", help="Search query")
    p_search.add_argument("--market", help="Filter by market")
    p_search.add_argument("--limit", type=int, default=10, help="Max results")

    # research
    p_res = sub.add_parser("research", help="Multi-turn research session")
    p_res.add_argument("idea", help="Trading idea or research question")
    p_res.add_argument("--max-turns", type=int, default=15, help="Max conversation turns")
    p_res.add_argument("--session", help="Continue an earlier session: the id a previous run printed")

    # hypothesis
    p_hyp = sub.add_parser("hypothesis", help="Get full details for a strategy")
    p_hyp.add_argument("id", help="Hypothesis ID")

    # buy-credits
    p_buy = sub.add_parser("buy-credits", help="Add credits: card checkout link or USDC on Base ($5 min)")
    p_buy.add_argument("--amount", type=int, default=500, help="Amount in cents (default 500 = $5)")
    p_buy.add_argument("--method", choices=["card", "crypto"], help="card (default) or crypto (USDC on Base)")
    p_buy.add_argument("--confirm", dest="payment_intent_id", help="Payment intent ID to confirm")

    # reset
    p_reset = sub.add_parser("reset", help="Reset a broken research session")
    p_reset.add_argument("session_id", help="Session ID to reset")

    # auth
    p_auth = sub.add_parser("auth", help="Manage authentication")
    auth_sub = p_auth.add_subparsers(dest="auth_command")
    auth_sub.add_parser("status", help="Show current auth status")
    auth_sub.add_parser("clear", help="Clear stored credentials")

    # briefing
    sub.add_parser("briefing", help="Get personalized market news briefing")

    # agent-instructions
    sub.add_parser("agent-instructions", help="Print instructions for AI agents using this CLI")

    # mcp — stdio proxy for Claude Desktop, LobeHub, Cursor, etc.
    sub.add_parser("mcp", help="Start as MCP stdio server (proxies to app.varrd.com/mcp)")

    args = parser.parse_args()

    if not args.command:
        # If stdin is a pipe (not a terminal), act as MCP stdio server.
        # This lets LobeHub/Claude Desktop use `command: "varrd"` directly.
        if not sys.stdin.isatty():
            cmd_mcp(args)
            return
        _print_welcome()
        sys.exit(0)

    # First-run welcome (no credentials yet). On stderr: stdout is the command's answer, and for
    # `varrd mcp` it is the MCP stream itself, where one stray line breaks the client.
    from varrd.auth import CredentialsError, get_credentials
    try:
        first_run = not get_credentials()
    except CredentialsError:
        first_run = False  # a token file is there; the command says what is wrong with it when it needs it
    if first_run and args.command not in ("auth", "agent-instructions", "mcp"):
        print(f"\n  {BOLD}Welcome to VARRD!{RESET}", file=sys.stderr)
        print(f"  An account will be auto-created on your first API call.", file=sys.stderr)
        print(f"  Save your passkey when it appears — you'll need it to", file=sys.stderr)
        print(f"  access your research at app.varrd.com", file=sys.stderr)
        print(f"  {DIM}Tip: Run 'varrd agent-instructions' for full AI agent guide{RESET}\n", file=sys.stderr)

    cmd_map = {
        "balance": cmd_balance,
        "briefing": cmd_briefing,
        "buy-credits": cmd_buy_credits,
        "edges": cmd_edges,
        "upload": cmd_upload,
        "risk": cmd_risk,
        "data": cmd_data,
        "search": cmd_search,
        "research": cmd_research,
        "hypothesis": cmd_hypothesis,
        "reset": cmd_reset,
        "auth": cmd_auth,
        "agent-instructions": cmd_agent_instructions,
        "mcp": cmd_mcp,
    }

    # What a command prints passes one place on its way to the terminal, where control characters are
    # taken out (display.Screen). `varrd mcp` is not a terminal but a pipe between two programs: left as it is.
    cleaned = args.command != "mcp"
    before = sys.stdout, sys.stderr
    if cleaned:
        sys.stdout, sys.stderr = Screen(sys.stdout), Screen(sys.stderr)
    try:
        try:
            cmd_map[args.command](args)
        except Exception:
            if not cleaned:
                raise
            # An error no command has words for. Python would report it after the real streams are back,
            # and its report quotes the error, which can quote the server. So it is reported here, through
            # the same place as everything else, with the exit code Python gives such an error.
            traceback.print_exc()
            sys.exit(1)
    except KeyboardInterrupt as stop:
        # Ctrl-C can land while an error is on its way to the screen. Python reports the interrupt after
        # the real streams are back, and would report the error it cut short along with it, uncleaned.
        # So the interrupt is reported alone: its own report holds no text from outside.
        if cleaned:
            stop.__cause__, stop.__suppress_context__ = None, True
        raise
    finally:
        sys.stdout, sys.stderr = before


if __name__ == "__main__":
    main()
