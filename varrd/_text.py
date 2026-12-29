"""Text that came from somewhere else, made safe for the two places this package puts it: a terminal,
and a generated Python file. In both, the danger is a character that does something instead of showing."""

from __future__ import annotations

import unicodedata

# Control characters (ESC, carriage return, NUL, the one-byte escapes of the C1 block) and lone surrogates.
_CONTROL = ("Cc", "Cs")
# Plus what ends a line anywhere (line and paragraph separators) and what hides or reorders the text
# around it (format characters such as the right-to-left override).
_HIDDEN = _CONTROL + ("Cf", "Zl", "Zp")


def for_terminal(text) -> str:
    """Text to print: every control character but newline and tab is dropped, so a name or an answer
    cannot retitle the window, move the cursor, clear the screen or reach the clipboard."""
    return "".join(ch for ch in str(text) if ch in "\n\t" or unicodedata.category(ch) not in _CONTROL)


def one_line(text) -> str:
    """Text for one line of a file: anything that would end the line, or hide what follows it, becomes a space."""
    return "".join(" " if ch != "\t" and unicodedata.category(ch) in _HIDDEN else ch for ch in str(text))
