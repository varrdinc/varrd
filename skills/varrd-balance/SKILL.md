---
name: varrd-balance
description: Check VARRD credit balance and available credit packs. Use when the user asks about credits, billing, or how much research budget remains.
version: 1.0.0
tools: ["Bash"]
homepage: https://varrd.com
metadata: {"openclaw": {"requires": {"bins": ["varrd"]}, "emoji": "💰"}}
---

# VARRD Balance — Check Credits

Use this skill to check how many credits the user has before running paid operations.

## Command

```bash
varrd balance
```

## How It Works

Returns the current credit balance in cents, whether billing enforcement is enabled, and available credit packs for purchase.

## When to Check

- Before running `varrd research` or `varrd discover` (these cost credits)
- After getting a "credits depleted" error
- `varrd edges`, `varrd upload`, `varrd risk`, `varrd search`, `varrd hypothesis`, and `varrd reset` are free — no need to check first

## Cost Reference

Use is charged for what it cost (the model's usage, no surcharge). Nothing has a set price.

| Operation | Cost |
|-----------|------|
| edges, upload, risk, data, search, hypothesis, balance, reset | Free |
| research, discover, briefing | What the run cost: cents for a short question, more for a long test |

## If Credits Are Low

Direct the user to purchase more at [app.varrd.com](https://app.varrd.com). Credit packs: $5 / $20 / $50.

Signing up at [app.varrd.com](https://app.varrd.com) grants $2.00 in free credits (~10-20 research queries) — link your agent to that account to use them. Agent accounts created directly via MCP/CLI start at $0.

## Cost

Free. No credits consumed.

## Python SDK Equivalent

```python
from varrd import VARRD
v = VARRD()
b = v.balance()
print(f"Balance: ${b.balance_cents / 100:.2f}")
```
