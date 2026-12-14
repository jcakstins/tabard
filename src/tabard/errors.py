"""The exceptions tabard raises: catch `TabardError` for every failure it reports on purpose.

Library code raises a subclass of it, never a bare builtin, for anything a caller or an input file can get wrong; the
message says what was wrong and what is valid. A subclass also inherits the builtin it replaces (`ValueError`, ...), so
code that already catches that builtin keeps working. `unknown` writes the message for a value outside a fixed set,
with a "did you mean"; every check of a choice uses it.

Dependency direction: the bottom layer. It imports nothing from tabard, so every layer may raise them.
"""

import difflib
from collections.abc import Iterable

__all__ = [
    "BrandError",
    "CitationError",
    "ExtraError",
    "FontError",
    "InternalError",
    "InvalidError",
    "MarkdownError",
    "MathError",
    "TabardError",
    "TypesetError",
    "missing",
    "unknown",
]

CLOSE_MATCH = 0.6
"""How alike a misspelt value and an allowed one must be (0 to 1, `difflib.SequenceMatcher.ratio`) to be offered as
"did you mean"."""
LISTED = 50
"""The most allowed values a message lists; beyond it (the 2177 icon names) it gives their count and the closest."""


class TabardError(Exception):
    """The base of every exception tabard raises on purpose."""


class InvalidError(TabardError, ValueError):
    """A value breaks a rule: the message names the argument and what is valid."""


class BrandError(TabardError, ValueError):
    """A brand kit fails a check when it loads: the message names the kit, the file and the value."""


class TypesetError(TabardError, ValueError):
    """A document did not typeset: the message holds Typst's diagnostics, each with its place."""


class FontError(TabardError, ValueError):
    """A font file cannot be read or holds no font: the message names the file."""


class MarkdownError(TabardError, ValueError):
    """Markdown text holds what is not text (an image): the message names it."""


class MathError(TabardError, ValueError):
    """An equation is not Typst math syntax, holds what is not maths (code, a name Typst math does not define) or is too
    large: the message names it."""


class CitationError(TabardError, ValueError):
    """A bibliography or citation style is not valid or too large, or a citation names a key, a style or a label that is
    not there: the message names it."""


class InternalError(TabardError, RuntimeError):
    """A dependency of tabard failed on an input it did not expect: the message names the stage; the input is worth
    reporting."""


class ExtraError(TabardError, ModuleNotFoundError):
    """A feature needs an extra that is not installed: the message names the extra and how to install it."""


def missing(what: str, extra: str) -> str:
    """The message for `what` that needs the extra `extra`, which is not installed.

    >>> missing("a diagram needs V8", "diagrams")
    'a diagram needs V8: pip install "tabard[diagrams]"'

    Returns:
        The message: `what` and the command that installs the extra.
    """
    return f'{what}: pip install "tabard[{extra}]"'


def unknown(argument: str, value: object, allowed: Iterable[str]) -> str:
    """The message for `value` of `argument` that is not one of `allowed`.

    >>> unknown("kind", "warn", ["info", "warning"])
    "kind 'warn' is not one of 'info', 'warning'; did you mean 'warning'?"

    Returns:
        The message: it names all three (more than `LISTED` allowed values by their count) and the closest allowed
        value, if one is close; or it says no value is allowed.
    """
    choices = sorted(allowed)
    if not choices:
        return f"{argument} {value!r} matches nothing: there is no {argument} to choose from"
    listed = ", ".join(map(repr, choices)) if len(choices) <= LISTED else f"the {len(choices)} allowed"
    message = f"{argument} {value!r} is not one of {listed}"
    closest = difflib.get_close_matches(str(value), choices, n=1, cutoff=CLOSE_MATCH)
    return f"{message}; did you mean {closest[0]!r}?" if closest else message
