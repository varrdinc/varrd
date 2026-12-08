# VARRD
<!-- mcp-name: io.github.varrdinc/varrd -->
<p align="center">
  <img src="assets/varrd-logo-gold.jpg" alt="VARRD" width="320" />
</p>

<p align="center">
  <strong>The governed live edge layer.</strong><br/>
  Statistically validated market behaviors, monitored in real time.
</p>

<p align="center">
  <a href="https://pypi.org/project/varrd/"><img src="https://img.shields.io/pypi/v/varrd" alt="PyPI" /></a>
  <a href="https://app.varrd.com/mcp"><img src="https://img.shields.io/badge/MCP-remote_server-blue" alt="MCP" /></a>
  <a href="https://app.varrd.com/mcp"><img src="https://img.shields.io/badge/transport-Streamable_HTTP-green" alt="Transport" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-lightgrey" alt="License" /></a>
</p>

<p align="center">
  <a href="https://app.varrd.com">Web App</a> · <a href="https://app.varrd.com/mcp">MCP Endpoint</a> · <a href="https://pypi.org/project/varrd/">PyPI</a> · <a href="https://www.varrd.com">varrd.com</a>
</p>

---

<p align="center">
  <img src="assets/edge-chart.png" alt="VARRD Edge — Crude Oil with entry, stop, and signal" width="100%" />
</p>

<p align="center">
  <em>Every edge shows exact entry, stop, target, and the full statistical methodology behind it.</em>
</p>

<p align="center">
  <img src="assets/edge-library.png" alt="VARRD edges with equity curves, Monte Carlo, and edge quality metrics" width="100%" />
</p>

<p align="center">
  <em>Equity curves, Monte Carlo simulations, regime analysis, edge decay, and full audit trail.</em>
</p>

---

## Two ways to use VARRD

**1. Tell your AI.** Add the MCP config below, then ask: *"What happens to GLD when silver ETFs are making 100-day new lows?"* Your AI has the idea charted and tested on real data and tells you whether there is an edge. Edges you validate are then watched live, so you can ask: *"Which of my VARRD edges are firing right now?"*

**2. Use the web app.** Go to [app.varrd.com](https://app.varrd.com), sign up, and do the same thing — ask questions like *"Is there a seasonal pattern in retail stocks before the holidays?"*, watch the full research pipeline run visually, and see your validated edges live.

```json
{
  "mcpServers": {
    "varrd": { "url": "https://app.varrd.com/mcp" }
  }
}
```

Works with Claude, Cursor, OpenBB, or any MCP client. Connecting and listing the tools needs no API key.

---

## For AI agents

- **Remote MCP server:** `https://app.varrd.com/mcp` (Streamable HTTP). The server's own instructions and `tools/list` are the source of truth and are always current.
- **Start with** `varrd_ai`: describe a trading idea in plain language. Each reply carries `context.next_actions` (what to say next) and `context.has_edge`; stop when `has_edge` is true or false. "No edge" is a valid result.
- **No MCP?** `pip install varrd`, then `varrd agent-instructions` prints the full guide. `varrd mcp` is a local stdio server for clients that launch a command.
- **Skills:** [`skills/`](skills/) holds one `SKILL.md` per job: [research](skills/varrd-research/SKILL.md), [discover](skills/varrd-discover/SKILL.md), [edges](skills/varrd-edges/SKILL.md), [upload](skills/varrd-upload/SKILL.md), [search](skills/varrd-search/SKILL.md), [hypothesis](skills/varrd-hypothesis/SKILL.md), [balance](skills/varrd-balance/SKILL.md), [reset](skills/varrd-reset/SKILL.md).
- **Money:** research is charged for what it cost (the model's usage, no surcharge). An agent never linked to an account starts at $0; a signed-up account gets $2 of free credit. Never pay on a user's behalf without asking them.
- **A user's trade files:** send the file's bytes unchanged with `varrd upload` (or the link `upload_trading_data` returns). Never retype or summarize a file on its way in.

---

## What VARRD does

VARRD turns trading ideas into quantitative formulas using a domain-specific language we built from the ground up — purpose-built to express market behaviors in a way that's both machine-testable and human-readable. Those formulas are then tested with the right guardrails so the results actually mean something.

The AI generates hypotheses. **A purpose-built backtesting engine does the math.** The AI never calculates statistics, never fabricates results, and never touches the numbers. Every stat comes from a deterministic computation running in a sandboxed kernel. This matters because most people's first question is: *"How do I know the AI isn't just making this up?"* It can't. The engine is separate from the model.

Ideas that survive the full testing gauntlet become your validated edges, and they are watched 24/7 against live market data across US stocks, ETFs, and crypto. When an edge fires, you get exact entry, stop, target, hold period, and the complete audit trail of how it was discovered, tested, and validated.

---

## Full transparency

Every validated edge shows you everything. Not summaries — the actual work.

**How it was found:** The discovery story — what pattern was hypothesized, why it might work, what market structure theory it's based on. You can read the exact thinking that led to the formula.

**The formula itself:** Written in our domain-specific language built to quantify market behaviors and make them replicable. You can read every condition, understand the logic, and verify there's no data leak or circular reasoning. The setup code and the boolean formula are both visible.

**How it was tested:** Per-horizon results showing win rate, expected value, p-value, and signal count at every hold period tested. K-tracking shows how many tests were run on this hypothesis — and every test is fingerprinted so you can't re-run the same thing hoping for a better number. Vectorized embeddings with cosine similarity detect when a new hypothesis overlaps with one already tested — if you're just tweaking the same idea, the system catches it and penalizes accordingly. Lookahead verification confirms signals reproduce on truncated data.

**How it's performing now:** Post-discovery performance tracked separately from in-sample. Edge decay by quarter. Rolling stability. Regime analysis (how it performs in low vol, high vol, uptrends, downtrends). Monte Carlo simulation. Drawdown analysis. The full picture — not just a win rate.

**The interactive view:** Every edge has a browser link that shows the chart with every signal marked, the equity curve, the full performance dashboard, and the discovery story. Share it with anyone — no account needed.

If an edge is decaying, you see it. If the post-discovery performance doesn't match in-sample, you see it. If it only works in bull markets, you see it. Nothing is hidden.

---

## What the guardrails prevent

| Problem | How it happens | VARRD's guard |
|---------|---------------|---------------|
| **Overfitting** | Tweak until it looks good on history | OOS is sacred — one shot, permanently locked |
| **Cherry-picking** | Test 50 variants, show the winner | K-tracking counts every test, adjusts significance |
| **p-hacking** | Massage until "significant" | Bonferroni correction, fingerprinted tests |
| **Duplicate testing** | Reword the same idea to dodge K | Cosine similarity on vectorized embeddings detects overlapping hypotheses |
| **Lookahead bias** | Future data leaks into formula | Sandbox kernel + automated truncated-data verification |
| **OOS contamination** | Peek at holdout, then "validate" | Once used, permanently locked. No re-runs. |
| **Fabricated stats** | AI invents numbers | Engine computes, AI interprets. Separate systems. |
| **Slippage ignored** | Backtest assumes perfect fills | ATR-normalized returns account for volatility regime |
| **Commission ignored** | Gross returns look great, net don't | Explicit in backtest engine, factored into P&L |

---

## Your edges, live

When an idea you test survives validation it becomes one of your edges, and it is watched against live market data around the clock. Reading your own edges is free at every depth. A new account has none yet — test an idea first.

### Depth 0 — which markets are firing

Markets and status only: firing right now, pending bar close, or in an active trade.

```
3 firing, 12 pending bar close, 35 in active trades

FIRING (actionable now):
  AAPL daily — 798c0e5f-4c71-453c-a168-fc3b0771e506
  NVDA daily — <edge id>
  BTC daily — <edge id>
```

### Depth 1 — every active edge with stats and trade levels

Direction, win rate, EV, stops, entry date, and hold period for every firing, pending, and active edge.

```
  QQQ daily LONG | FIRING — enter 2026-05-04 OPEN
    64% win | 0.51 EV | 1419 signals | stop $452.10 target $489.75 | hold 10
    "QQQ 13-day ROC positive 5 days then declining, weekly RSI > 55"
```

### Depth 2 — full audit trail

The complete methodology for one edge, or all of them. TRADE details, PERFORMANCE with post-discovery tracking, INTEGRITY (K-tracking, lookahead verification, beats-market), DISCOVERY story, FORMULA in our domain-specific language, and drill-down sections:

- **horizons** — Win rate, EV, p-value, signal count at every hold period
- **analytics** — SQN, profit factor, Kelly %, Monte Carlo, drawdown, regime analysis, edge decay
- **occurrences** — Every historical signal with date and ATR return
- **setup_code** — Full source code in our DSL (auditable)
- **view** — Interactive chart + discovery story link for your user

```
EDGE QUALITY
  SQN: 6.46 (Excellent)
  Profit Factor: 1.66
  Kelly %: 25.4%
  Best Streak: 25W · Worst Streak: 16L

MONTE CARLO
  500 simulations · 98% profitable
  Median: +44.49 ATR · Worst 5%: +8.56 ATR

REGIME ANALYSIS
  Low Vol (VIX < 15)    59% WR · +0.38 ATR
  Normal (VIX 15-25)    66% WR · +0.54 ATR
  High Vol (VIX > 25)   75% WR · +1.07 ATR
```

---

## Python SDK

```bash
pip install varrd
```

```python
from varrd import VARRD

v = VARRD()

# Research your own ideas
r = v.research("When RSI drops below 25 on SPY, is there a bounce?")
r = v.research("test it", session_id=r.session_id)
print(r.context.edge_verdict)  # "STRONG EDGE" / "NO EDGE"

# Autonomous discovery
result = v.discover("mean reversion on tech stocks")

# Your own validated edges, live (free)
edges = v.edges()                              # which markets are firing
edges = v.edges(depth=1)                       # stats + trade levels
edges = v.edges(depth=1, direction="SHORT")    # filter by direction
edges = v.edges(depth=2, edge_id="abc123")     # full audit trail

# Your own trading record (free; the plan must include Risk)
receipts = v.upload(["fills_2026.csv"])        # bytes sent unchanged, sha256 checked
print(v.risk("habits"))
```

## CLI

```bash
varrd research "Does buying SPY after 3 down days work?"
varrd discover "momentum on semiconductors"
varrd edges                                    # your edges: which markets are firing
varrd edges --depth 2 --edge-id abc123         # full audit trail
varrd upload fills_2026.csv                    # add your trade files, bytes unchanged
varrd risk habits                              # what your own record shows
varrd agent-instructions                       # the full guide, for an AI using this CLI
```

---

## Questions VARRD can answer

These are real things you can ask. VARRD loads the data, builds the formula, tests it statistically, and tells you if there's an edge.

> *"Is there an edge to going long Starbucks on their Red Cup Day?"*

> *"What happens to GLD when the yen ETF (FXY) and long bonds (TLT) make 20-day new highs on the same day?"*

> *"Take a look at USO on a 60-minute timeframe right now — diagnose how it's acting and let's find every time it's happened in the past and if there's an edge."*

> *"Does it test out to short fast food companies during Lent?"*

> *"What happens to Bitcoin after a halving event?"*

> *"When the corn and soybean ETFs (CORN, SOYB) diverge by more than 2 standard deviations, is there a mean reversion trade?"*

Every question becomes a hypothesis, gets charted with real data, statistically tested with proper guardrails (Bonferroni correction, K-tracking, lookahead verification), and produces a clear verdict: edge or no edge. Both answers are valuable.

---

## Data coverage

| Asset Class | Markets | Timeframes |
|-------------|---------|------------|
| **Equities** | Any US stock or ETF | Hourly through daily |
| **Crypto** | BTC, ETH, SOL and more | Hourly through weekly |

---

## MCP tools

| Tool | What it does |
|------|-------------|
| `varrd_ai` | Multi-turn research — test any trading idea |
| `autonomous_varrd_ai` | Autonomous discovery — VARRD finds edges for you |
| `varrd_edges` | Your own validated edges, live, with filters |
| `upload_trading_data` | Add your trade files to your own record, bytes unchanged |
| `my_risk` | Your own Risk and trading record: habits, brief, alerts |
| `my_trading_data` | One read-only SQL query over your own trades |
| `search` | Search your saved strategies |
| `get_hypothesis` | Full detail on your own strategy |
| `get_briefed` | Market news tied to your own edges |
| `check_balance` | Credit balance + detects completed payments |
| `buy_credits` | Card (Stripe Checkout) or USDC on Base |
| `reset_session` | Reset a stuck research session |

The server's `tools/list` is the source of truth and may list more than this table.

---

## Pricing

Use is charged for what it cost — the model's usage, with no surcharge. Nothing has a set price: a short question costs cents, a long test costs more.

| What | Cost |
|------|------|
| Your edges (every depth), your trading record, search, balance | Free |
| Research and autonomous discovery | What the run cost |
| Starter plan | $50/month, adds $20 of credit each month |
| Pro plan | $300/month, adds $100 of credit each month |

Sign up at [app.varrd.com](https://app.varrd.com) for $2 of free credit. A free account can buy credits and stays free.

---

## Why this exists

Finding edges is not hard. Finding **non-data-mined edges** with proper precautions at every step is much harder.

An LLM by itself will happily write you a backtest, show you a beautiful equity curve, and tell you it has a 70% win rate. The problem: none of it is real. The LLM doesn't have market data, doesn't have a testing environment, and has no guardrails preventing it from overfitting, cherry-picking, or fabricating numbers.

**An LLM is a brain without a lab.** It can reason about trading ideas, but it can't test them in a controlled environment. VARRD is the lab — purpose-built infrastructure where every test is tracked, every result is verified, and the dozen ways to accidentally cheat are blocked at the system level, not the prompt level.

And if you still aren't convinced — we show you everything. The formula, the code, the test results at every horizon, the post-discovery performance, the regime sensitivity, the Monte Carlo simulation, and every single historical occurrence. Full transparency. Audit it yourself.

---

<p align="center">
  <em>"No edge found" is a result, not a failure. Knowing what doesn't work is as valuable as knowing what does.</em>
</p>

<p align="center">
  Built by a team from one of the most successful derivatives firms in Chicago history,<br/>alongside Princeton graduates and AI engineers. NVIDIA Inception member.
</p>
