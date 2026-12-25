"""TOML a user wrote, read with one limit on how deep it nests.

`loads` is `tomllib.loads` for the files tabard reads from a user (a kit's `tabard.toml`, a layout file). It adds the
one rule `tomllib` leaves to the platform: tables, inline tables and arrays nest at most `MAX_DEPTH` levels, a dotted
key counting one level per part. Whether `tomllib` itself stops a deep key or table depends on the Python's patch
release and its stack (a key of 1200 parts is a `RecursionError` on 3.12.15 and parsed on 3.12.3; inline tables 500
deep fail on 3.13 and parse on 3.12.0), so a file is refused here by its depth, and a `RecursionError` from the parser
is the same refusal.

Dependency direction: the shared layer, above `errors`, whose `InvalidError` it raises.
"""

import tomllib
from typing import Any

from .errors import InvalidError

__all__ = ["MAX_DEPTH", "loads"]

MAX_DEPTH = 32
"""Levels of tables and arrays a file may nest. The built-in kits and layouts reach 4; the same limit as the 32 links
`refs` follows in a bibliography."""

TOO_DEEP = f"tables and keys nest at most {MAX_DEPTH} levels"


def _depth(data: dict[str, Any]) -> int:
    """How deep tables and arrays nest in `data`, found without recursion: a parser may return a file nested a hundred
    thousand levels deep, which must not overflow the stack here.

    Returns:
        The number of table and array levels below the top (0 for a file of scalars).
    """
    deepest = 0
    pending: list[tuple[Any, int]] = [(data, 0)]
    while pending:
        value, level = pending.pop()
        if isinstance(value, dict):
            children = list(value.values())
        elif isinstance(value, list):
            children = value
        else:
            continue
        deepest = max(deepest, level)
        pending.extend((child, level + 1) for child in children)
    return deepest


def loads(text: str) -> dict[str, Any]:
    """Parse `text` as TOML.

    Returns:
        What `tomllib.loads` returns.

    Raises:
        InvalidError: "not valid TOML: ..." for a syntax error, or for nesting past `MAX_DEPTH` (one message however
            the parser would have failed on this platform).
    """
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise InvalidError(f"not valid TOML: {error}") from error
    except RecursionError as error:
        raise InvalidError(f"not valid TOML: {TOO_DEEP}") from error
    if _depth(data) > MAX_DEPTH:
        raise InvalidError(f"not valid TOML: {TOO_DEEP}")
    return data
