"""Test several ideas, one after another.

Each idea is its own research session: VARRD charts it, you say "test it", and the
answer is an edge or no edge. Both are results. Research is charged for what it cost.
"""

from varrd import VARRD

v = VARRD()

ideas = [
    "When SPY closes down three days in a row, what happens over the next five days?",
    "After QQQ gaps up more than 1% at the open, does it keep going or fade by the close?",
    "When BTC makes a 20-day high on above-average volume, what happens over the next ten days?",
]

for idea in ideas:
    r = v.research(idea)
    step = (r.context.step or "").split(" - ")[0]
    if step != "VALIDATION":
        # VARRD needs an answer from you first (for example, the idea matches one already saved)
        print(f"{idea[:60]}... -> needs your reply; continue with session {r.session_id}")
        continue
    r = v.research("test it", session_id=r.session_id)
    print(f"{idea[:60]}... -> {r.context.edge_verdict or 'no verdict yet'}")
