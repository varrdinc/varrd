---
name: varrd-edges
description: See this account's own validated trading edges, live — which are firing right now, with stats and trade levels, or the full methodology and performance of any one of them. Free.
version: 1.1.0
tools: ["Bash"]
homepage: https://varrd.com
metadata: {"openclaw": {"requires": {"bins": ["varrd"]}, "emoji": "📈"}}
---

# VARRD Edges — This Account's Validated Edges, Live

## What this does

When an idea tested with `varrd research` or `varrd discover` survives validation, it becomes one of the account's edges and is watched against live market data around the clock. This skill shows which of those edges are firing, their trade levels, and the full methodology behind each.

These are the account's **own** edges. A new account has none yet: an empty answer is not an error. Test an idea first (see the varrd-research skill).

## Three depths, all free

```bash
varrd edges                              # markets and status: firing, pending, in a trade
varrd edges --depth 1                    # direction, win rate, EV, stops, entry date, hold period
varrd edges --depth 2 --edge-id <id>     # full audit trail for one edge
```

Depth 2 gives the formula, the discovery story, per-horizon results, profit factor, Monte Carlo, drawdown, regime analysis, edge decay and a link to an interactive view. Drill into one part with `--section setup_code|horizons|analytics|occurrences|view`.

## Filters

```bash
varrd edges --depth 1 --direction SHORT           # only shorts
varrd edges --depth 1 --asset-class equities      # only stocks/ETFs
varrd edges --depth 1 --timeframe 240min          # only 4-hour edges
varrd edges --depth 1 --market GLD                # one market
varrd edges --depth 1 --status firing             # only actionable now
```

## Edge statuses

- **FIRING** — signal confirmed, enter at next bar open
- **PENDING** — bar hasn't closed, don't act yet
- **ACTIVE** — already in a trade from a previous signal

## Typical flow

1. `varrd edges` — see what is firing
2. `varrd edges --depth 1 --market AAPL` — stats and trade levels for a market the user cares about
3. `varrd edges --depth 2 --edge-id <id>` — the full audit trail
4. Offer the interactive view link (`--section view`) to the user

## Reading the numbers

- P-values are already Bonferroni-corrected. Do not correct them again.
- Returns, stops and targets are in ATR units, not dollars or percent.
- Post-discovery performance is the real test: if it is much weaker than in-sample, say so.
