"""`varrd research` follows the workflow by the server's step label and stops when a person has to choose.

On 8 December 2026 the loop sent the server's advice line ("Describe a specific pattern/setup to test") back as the
user's message for eight turns, spending credit, because the server needed a choice the loop could not make.
No network: the client is replaced by a script of answers.

Run:  python tests/test_research_loop_local.py     (or: pytest tests)
"""

from __future__ import annotations

import argparse
import contextlib
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from varrd import cli  # noqa: E402
from varrd.models import ResearchResult  # noqa: E402


def _run(script: list[dict], max_turns: int = 8) -> tuple[list[str], str]:
    """Run cmd_research against scripted answers. Returns what the loop said each turn, and what it printed."""
    said: list[str] = []

    class Scripted:
        def research(self, message, session_id=None):
            said.append(message)
            step = script[min(len(said), len(script)) - 1]
            return ResearchResult.model_validate({"session_id": "s1", "text": "", "widgets": step.get("widgets", []),
                                                  "context": {k: v for k, v in step.items() if k != "widgets"}})

    real, out = cli._client, io.StringIO()
    cli._client = lambda args: Scripted()
    try:
        with contextlib.redirect_stdout(out):
            cli.cmd_research(argparse.Namespace(idea="an idea", max_turns=max_turns, session=None))
    finally:
        cli._client = real
    return said, out.getvalue()


ASK = {"step": "RESEARCH - Describe your trading idea or load market data", "next_actions": ["Describe a specific pattern/setup to test"]}
CHART = {"step": "VALIDATION - Pattern charted. Review signal placement before testing", "next_actions": ["Say 'test it' to run the statistical test"]}
EDGE = {"step": "EVENT STUDY COMPLETE - Pattern shows statistically significant forward returns", "has_edge": True, "edge_verdict": "MARGINAL"}
SETUP = {**EDGE, "widgets": [{"type": "trade_setup", "data": {}}]}
NONE = {"step": "NO EDGE - The data does not support this pattern.", "has_edge": False, "edge_verdict": "NO EDGE"}


def test_it_stops_and_never_parrots_advice_when_the_server_needs_an_answer():
    said, printed = _run([ASK])
    assert said == ["an idea"], f"the loop went on talking: {said}"
    assert "your answer is needed" in printed and "--session s1" in printed


def test_it_walks_chart_then_test_then_trade_setup():
    said, printed = _run([CHART, EDGE, SETUP])
    assert said == ["an idea", "Test it", "Show me the trade setup"]
    assert "trade setup shown" in printed


def test_no_edge_is_a_finished_result():
    said, printed = _run([CHART, NONE])
    assert said == ["an idea", "Test it"] and "no edge" in printed


def test_it_asks_for_the_trade_setup_once_only():
    said, _printed = _run([CHART, EDGE, EDGE, EDGE])
    assert said.count("Show me the trade setup") == 1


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
    print(f"{failed} failed" if failed else "all passed", "(scripted answers, no network)")
    sys.exit(1 if failed else 0)
