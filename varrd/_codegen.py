"""What a generated strategy file is made of, by where each piece lands.

A name, a market, an exchange or an explanation is text. It may land in a `#` comment, in a docstring or
in a quoted string, and each of those has one form here that cannot be left: a comment that cannot end
early, a docstring that cannot be closed, a string that reads back as exactly the text. A number is
checked to be a number, and a class name to be a name.

The formula and the setup code are different: they ARE the strategy, and they are written in as code.

One place takes no text from outside at all: the first two lines of a file. Python reads a file's encoding
from a comment there, and under some encodings a comment's own characters turn into a line break. Those
two lines are ours in each template and in Jesse's routes file (tests/test_hardening_local.py checks it).
"""

from __future__ import annotations

import keyword
import math
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from varrd._text import one_line


def comment(text) -> str:
    """Text for one `#` comment line: no character that ends the line or hides what follows it."""
    return one_line(text).strip()


def comment_block(text) -> str:
    """A longer text, every line of it as its own `#` comment."""
    return "\n".join(f"# {one_line(line).rstrip()}" for line in str(text).strip().splitlines())


def docstring(text) -> str:
    """Text for inside a triple-quoted docstring: it cannot close the quotes or start an escape."""
    return comment(text).replace("\\", "/").replace('"', "'")


def string(text, quote: str = '"') -> str:
    """A quoted Python string that reads back as exactly this text."""
    body = str(text).encode("unicode_escape").decode("ascii").replace(quote, "\\" + quote)
    return f"{quote}{body}{quote}"


def class_name(name) -> str:
    """A class name the caller chose. It is used as given, so it has to be a name."""
    name = str(name)
    problem = not name.isidentifier() or keyword.iskeyword(name)
    if not problem:
        try:  # Python itself is the judge of the rest: a name it will not give to a class (__debug__)
            compile(f"class {name}:\n    pass\n", "<strategy_name>", "exec")
        except (SyntaxError, ValueError):
            problem = True
    if problem:
        raise ValueError("strategy_name must be a plain Python class name (letters, digits and underscores, "
                         f"not starting with a digit), got {name!r}")
    return name


def number(value, what: str):
    """A value that is written into the file as a number, checked to be one. None stays None: no value was given.

    What comes back is a plain int or a plain float, so what the template writes is that number's own
    digits, and not whatever another kind of number says when it is printed."""
    if value is None:
        return None
    try:
        checked = int(value) if isinstance(value, int) and not isinstance(value, bool) else float(value)
        if not math.isfinite(checked):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{what} must be a finite number, got {value!r}") from None
    return checked


def environment(template_dir: Path) -> Environment:
    """The template engine for one exporter, with the forms above as the filters `comment`, `docstring` and `pystr`."""
    env = Environment(loader=FileSystemLoader(str(template_dir)), keep_trailing_newline=True)
    env.filters.update(comment=comment, docstring=docstring, pystr=string)
    return env
