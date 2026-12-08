---
name: varrd-upload
description: Add a trader's own trade files (broker exports, statements, any layout) to their VARRD record by sending the file's bytes unchanged, then read what VARRD found in them. Use when a user wants their trading history analyzed for habits and risk.
version: 1.0.0
tools: ["Bash"]
homepage: https://varrd.com
metadata: {"openclaw": {"requires": {"bins": ["varrd"]}, "emoji": "📤"}}
---

# VARRD Upload — Send Trade Files, Bytes Unchanged

## The one rule

**Send the file. Never retype it.** Do not paste, reformat, convert, trim or summarize a trade file on its way in. A model that copies thousands of fills by hand will drop or change some, and every finding built on them is then wrong. The upload sends the exact bytes on disk and proves it.

## How

```bash
varrd upload fills_2026.csv
varrd upload statement_jan.pdf statement_feb.pdf export.xlsx
```

Any layout is fine: CSV, Excel, PDF statements, a broker's own export. Do not clean it up first.

Each file comes back with a receipt:

```
fills_2026.csv  184,220 bytes  matches the file on disk
  sha256 9f2c...
  Read as: fills
  Follow it: varrd risk upload_status --job-id <id>
```

- **matches the file on disk** means the server received exactly the bytes you sent (byte count and sha256 agree). If it says **DOES NOT MATCH**, stop and tell the user; do not go on.
- **Read as** is what VARRD took the file to be. If it says "(not sure)", tell the user what it guessed.

## Then

```bash
varrd risk upload_status --job-id <id>   # is the file processed yet
varrd risk                               # overview: what is held
varrd risk habits                        # the trader's habits, as found in their own record
varrd risk habit --habit "<title>"       # one habit in full: what it means, how it was checked, its trades
varrd risk brief                         # the short read
varrd data "SELECT * FROM trades LIMIT 5"  # one read-only query over their own trades
```

Reading is free. So is uploading.

## Who can use it

The account must be signed up at https://app.varrd.com and on a plan that includes Risk. If it is not, the command prints the server's one-sentence reason (for example, that the key has no account behind it). Pass that sentence to the user as it is; do not work around it.

## Without the CLI (MCP)

Call the `upload_trading_data` tool with no arguments. It returns a link that works for 10 minutes. Send each file's bytes to it:

```bash
curl -T "<path to file>" "<link>"
```

Small text files may instead go inline as `files=[{name, text}]`. Anything large or binary goes by the link.

## What it does not do

- It only adds to the account's own record. It reads nothing from the machine but the files named.
- It does not place trades, connect to a broker, or move money.
