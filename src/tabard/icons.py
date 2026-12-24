"""The Lucide icon set (vendor/lucide/NOTICE): every icon by name, as the SVG elements it is drawn with.

A diagram draws an icon on a node and on its toolbar; an HTML page draws one on a button. Each takes the shapes from
here and sets the stroke itself. An icon is drawn on a `GRID` by `GRID` square, stroked `STROKE` wide with round caps
and joins (lucide.dev, icon design guide).

Dependency direction: shared, imports nothing from the package.
"""

import functools
import gzip
import json
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

__all__ = ["GRID", "STROKE", "lucide"]

SET = Path(__file__).parent / "vendor" / "lucide" / "icon-nodes.json.gz"
"""Every Lucide icon by name, as its SVG elements."""
GRID = 24
"""Lucide draws every icon on a 24 by 24 grid (lucide.dev, icon design guide)."""
STROKE = 2
"""... with strokes 2 units wide, round caps and joins (the same guide)."""


@functools.cache
def lucide() -> Mapping[str, list[tuple[str, dict[str, str]]]]:
    """The Lucide icons, read once.

    Returns:
        Each icon's name and its shapes: an SVG element's tag and attributes, in drawing order.
    """
    icons: dict[str, list[tuple[str, dict[str, str]]]] = json.loads(gzip.decompress(SET.read_bytes()))
    return MappingProxyType(icons)
