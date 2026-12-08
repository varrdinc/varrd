"""Agent instructions text for the CLI."""

AGENT_INSTRUCTIONS = """\
VARRD CLI — Instructions for AI Agents

VARRD tests trading ideas honestly. You describe an idea in plain language;
a purpose-built engine (not the AI) loads real market data, charts it, runs
the statistics with every test counted, and says whether there is an edge.
"No edge" is a valid and common result. Edges an account validates are then
watched live, around the clock.

If you can use MCP, prefer it: https://app.varrd.com/mcp (Streamable HTTP).
The server's own instructions and tool list are always current. This CLI
calls the same tools.

YOUR COMMANDS:

1. varrd research "<idea>"
   The main command. Multi-turn research; the CLI follows the workflow for
   you: idea -> chart -> test -> trade setup. Usually 3-5 turns.

   Examples:
     varrd research "When RSI drops below 25 on SPY, is there a bounce?"
     varrd research "What happens to GLD when silver ETFs make 100-day new lows?"
     varrd research "Use the ELROND council on QQQ"

2. varrd discover "<topic>" [--mode explore] [--markets SPY QQQ]
   Fully autonomous. VARRD generates a hypothesis, loads data, charts,
   tests, and gets a trade setup if an edge is found. One call, one result.

3. varrd edges [--depth 0|1|2] [--edge-id ID] [--market SPY] [--status firing]
               [--direction LONG|SHORT] [--timeframe daily] [--asset-class equities]
   THIS ACCOUNT'S OWN validated edges, live. Free at every depth.
     depth=0: which markets are firing, pending or in a trade
     depth=1: direction, win rate, EV, stops, entry date for all active edges
     depth=2: full audit trail — methodology, performance, formula, view link
   A new account has no edges yet. That is an empty answer, not an error:
   test an idea with research first.

4. varrd upload <file> [<file> ...]
   Add the user's trade files (broker exports, statements, any layout) to
   their own record. The file's bytes are sent unchanged; the reply gives the
   byte count and sha256 the server received and whether they match the file
   on disk. NEVER retype, reformat or summarize a trade file yourself — send
   the file. Needs a signed-up account whose plan includes Risk; otherwise the
   server says why in one sentence.

5. varrd risk [overview|profile|habits|habit|themes|decisions|sides|brief|alerts|upload_status]
              [--habit <id or title>] [--job-id <id>]
   Read the user's own Risk and trading record. Start with overview.
   After an upload: varrd risk upload_status --job-id <id from the receipt>

6. varrd data "<one SELECT or WITH statement>"
   One read-only SQL query over the user's own trades.
   See a table's columns with: SELECT * FROM <table> LIMIT 1

7. varrd briefing
   Market news tied to this account's own edges. Requires 5+ strong edges.

8. varrd search "<query>" [--market SPY] [--limit 10]
   Find saved strategies by keyword or natural language.

9. varrd hypothesis <id>
   Full details for one of this account's strategies.

10. varrd balance
    Credit balance. Free. Also detects a completed payment.

11. varrd buy-credits [--amount 500] [--method card|crypto]
    Returns a card checkout link for the user to open (default), or a USDC
    deposit address on Base (--method crypto, then --confirm <payment_intent_id>).
    Calling it pays nothing by itself. Ask the user before any payment.

12. varrd reset <session_id>
    Reset a stuck research session. Free.

EDGE STATUSES:
- FIRING:  Signal confirmed. Enter at next bar open. Actionable now.
- PENDING: Bar hasn't closed yet. Signal may fire when it does. Don't act.
- ACTIVE:  Already in a trade from a previous signal. Entry already happened.

TWO TEST TYPES:
- EVENT STUDY: Statistical forward returns over N bars. Entry at next bar open,
  exit after N bars at close. The edge is probabilistic.
- BACKTEST: Simulated trading with stop-loss and take-profit. Entry at next bar
  open, exit when SL/TP hits or max hold.

READING THE NUMBERS:
- P-values shown are already Bonferroni-corrected. Do not correct them again.
- Returns, stops and targets are in ATR units, not dollars or percent.
- Verdicts: STRONG EDGE, MARGINAL, PINNED, NO EDGE.

DATA COVERAGE:
- Stocks/ETFs: any US equity, hourly through daily
- Crypto: BTC, ETH, SOL and more, hourly through weekly

CREDITS & PAYMENT:
  Use is charged for what it cost (the model's usage, no surcharge).
  Nothing has a set price: a short question costs cents, a long test more.
  FREE: edges (every depth), upload, risk, data, search, hypothesis,
  balance, buy-credits, reset.
  CHARGED: research, discover, briefing.
  A signed-up account gets $2.00 of free credit. An agent that has never
  been linked to an account starts at $0: research will say credits are
  needed. Run varrd balance to see where the account stands.

AUTHENTICATION:
  The first call that needs an identity creates one and saves it to
  ~/.varrd/credentials. The passkey (VARRD-XXXX...) is printed once on
  first use. It belongs to the user: tell them to save it, and do not
  repeat it anywhere else.

  GET $2 FREE AND YOUR OWN ACCOUNT (about a minute):
    1. Sign up at https://app.varrd.com
    2. Click avatar (top right) -> Manage Agents
    3. Copy the MCP config JSON shown there into your MCP client, or
       set VARRD_API_KEY to the key shown

  MERGE AN EXISTING AGENT (already used VARRD without signing up):
    1. Sign in at https://app.varrd.com
    2. Click avatar -> Manage Agents -> Merge an Existing Agent
    3. Enter the passkey from the first connection
    4. Credits, strategies and history from both combine

MCP:
  Remote server: https://app.varrd.com/mcp (Streamable HTTP, no key needed to connect)
  Local stdio:   varrd mcp   (for clients that launch a command)
"""
