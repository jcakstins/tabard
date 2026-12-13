"""Page formats: the sizes of paper, cards, envelopes, posters and slides by name, and how a size is written.

A format is one string wherever it is given (`Report(format=)`, `Deck(format=)`, `Document(format=)`, `[page] paper`,
a page layout's `paper`): a name of `FORMATS` or a size, `"85x55 mm"` or `"3.5x2 in"`, optionally followed by
`landscape` or `portrait` to turn it ("a4 landscape"). `size` reads it.

Dependency direction: the shared layer, above `errors`, whose `InvalidError` it raises.
"""

import re
from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType

from .errors import InvalidError, unknown

__all__ = ["FORMATS", "ORIENTATIONS", "in_pixels", "points", "size"]

MM_PER_INCH = 25.4
"""Millimetres in an inch: the international inch (1959), exactly."""
POINTS_PER_INCH = 72
"""PostScript points in an inch, as Typst and Office count them."""


UNITS: Mapping[str, Decimal] = MappingProxyType(
    {"mm": Decimal(1), "in": Decimal(str(MM_PER_INCH)), "px": Decimal(str(MM_PER_INCH)) / POINTS_PER_INCH}
)
"""The units a size is written in, and millimetres in each: a pixel is a point, 1/72 in (CSS and PostScript's `px` and
`pt` differ; here a pixel is the point, so a document's PNG at 72 ppi has one pixel to each)."""


def _millimetres(length: Decimal | float | str, unit: Decimal) -> float:
    """`length` of a unit that is `unit` millimetres, as the float nearest the exact product: 8.6 in is 218.44 mm, not
    the 218.43999999999997 a float product gives.

    Returns:
        The length in millimetres.
    """
    return float(Decimal(str(length)) * unit)


def _inches(width: float, height: float) -> tuple[float, float]:
    return _millimetres(width, UNITS["in"]), _millimetres(height, UNITS["in"])


def _pixels(width: int, height: int) -> tuple[float, float]:
    return _millimetres(width, UNITS["px"]), _millimetres(height, UNITS["px"])


FORMATS: Mapping[str, tuple[float, float]] = MappingProxyType(
    {
        # ISO 216 A and B: A0 one square metre, B0 a metre wide, sides in the ratio of the square root of two, each next
        # size the last folded in half (rounded down to the millimetre)
        "a0": (841, 1189),
        "a1": (594, 841),
        "a2": (420, 594),
        "a3": (297, 420),
        "a4": (210, 297),
        "a5": (148, 210),
        "a6": (105, 148),
        "a7": (74, 105),
        "a8": (52, 74),
        "b0": (1000, 1414),
        "b1": (707, 1000),
        "b2": (500, 707),
        "b3": (353, 500),
        "b4": (250, 353),
        "b5": (176, 250),
        "b6": (125, 176),
        "b7": (88, 125),
        "b8": (62, 88),
        # ISO 269 envelopes: C4, C5 and C6 hold an A4 sheet flat, folded once and twice; DL one folded in three
        "c4": (229, 324),
        "c5": (162, 229),
        "c6": (114, 162),
        "dl": (110, 220),
        # ANSI/ASME Y14.1: letter (ANSI A), legal, tabloid and ledger (ANSI B, upright and turned); the architectural
        # ARCH C, D and E, the US posters of 18 by 24, 24 by 36 and 36 by 48 inches
        "us-letter": _inches(8.5, 11),
        "us-legal": _inches(8.5, 14),
        "tabloid": _inches(11, 17),
        "ledger": _inches(17, 11),
        "arch-c": _inches(18, 24),
        "arch-d": _inches(24, 36),
        "arch-e": _inches(36, 48),
        # cards: the European business card (85 by 55 mm, by custom: no standard sets it), the US one (3.5 by 2 in),
        # ISO/IEC 7810 ID-1 (a bank or ID card, a badge's card)
        "business-card": (85, 55),
        "us-business-card": _inches(3.5, 2),
        "id-1": (85.60, 53.98),
        # postcards: A6 turned (ISO 216), and the US 6 by 4 in
        "postcard": (148, 105),
        "us-postcard": _inches(6, 4),
        # slides, all 7.5 in tall so a slide's type reads alike on each: PowerPoint's Widescreen (16:9, 13.333 by 7.5
        # in) and Standard (4:3, 10 by 7.5 in), and 16:10 at that height
        "16:9": _inches(40 / 3, 7.5),
        "16:10": _inches(12, 7.5),
        "4:3": _inches(10, 7.5),
        # social posts, in pixels as they are made: a square, an upright portrait, a full-screen story, a link card
        "social-square": _pixels(1080, 1080),
        "social-portrait": _pixels(1080, 1350),
        "social-story": _pixels(1080, 1920),
        "social-link": _pixels(1200, 630),
    }
)
"""Each format's (width, height) in millimetres, in its usual orientation: paper and envelopes upright (as their
standards write them), cards, postcards and slides landscape."""
PIXEL_FORMATS = ("social-square", "social-portrait", "social-story", "social-link")
"""The names of `FORMATS` that are sizes in pixels."""
ORIENTATIONS = ("portrait", "landscape")
"""How a format may be turned: upright (its long side its height) or across (its long side its width)."""
SIZE = re.compile(r"(?P<width>\d+(?:\.\d+)?)\s*x\s*(?P<height>\d+(?:\.\d+)?)\s*(?P<unit>[a-z]+)")
"""A size written by hand: a width, an x, a height and a unit."""
WRITTEN = (
    "a name, or a size such as '85x55 mm', '3.5x2 in' or '1080x1080 px', then 'landscape' or 'portrait' to turn it"
)


def size(value: str, *, key: str = "format") -> tuple[float, float]:
    """The width and height in millimetres of the format `value`: a name of `FORMATS` (any case), or a size,
    `"85x55 mm"`, `"3.5x2 in"` or `"1080x1080 px"` (a pixel is a point, 1/72 in); followed by `landscape` (its long
    side across) or `portrait` (upright), turned.

    >>> size("a4 landscape")
    (297, 210)

    Args:
        value: The format.
        key: What the message calls the value when it is not a format.

    Returns:
        The width and height, in millimetres.

    Raises:
        InvalidError: `value` is neither a name nor a size (naming the closest name), a side is not above 0, or it
            turns another way than landscape or portrait.
        TypeError: `value` is not a string.
    """
    if not isinstance(value, str):
        raise TypeError(f"{key} must be a string ({WRITTEN}), not {type(value).__name__}: {value!r}")
    base, _, turn = value.strip().lower().rpartition(" ")
    if turn not in ORIENTATIONS:
        base, turn = value.strip().lower(), ""
    written = SIZE.fullmatch(base.strip())
    if base.strip() in FORMATS:
        width, height = FORMATS[base.strip()]
    elif written is not None and written["unit"] in UNITS:
        unit = UNITS[written["unit"]]
        width, height = _millimetres(written["width"], unit), _millimetres(written["height"], unit)
        if not (width > 0 and height > 0):
            raise InvalidError(f"{key} {value!r}: each side must be above 0")
    else:
        raise InvalidError(f"{unknown(key, value, FORMATS)} ({WRITTEN})")
    if turn and (turn == "landscape") != (width > height):
        width, height = height, width
    return width, height


def in_pixels(value: str) -> bool:
    """Whether the format `value` is a size in pixels: written in `px`, or a name of `PIXEL_FORMATS`. A PNG of one is
    saved at 72 pixels per inch, a pixel to each point, so it has exactly its pixels.

    Returns:
        True where it is.

    Raises:
        InvalidError: `value` is not a format.
        TypeError: `value` is not a string.
    """
    size(value)
    base, _, turn = value.strip().lower().rpartition(" ")
    base = base if turn in ORIENTATIONS else value.strip().lower()
    written = SIZE.fullmatch(base.strip())
    return base.strip() in PIXEL_FORMATS or (written is not None and written["unit"] == "px")


def points(value: str) -> tuple[float, float]:
    """The width and height in points of the format `value` (`size`), to a billionth of a point: a size set in
    inches comes out exact (16:9 is 960 by 540), not a float's last digit off.

    Returns:
        The width and height, in points.

    Raises:
        InvalidError: `value` is not a format.
        TypeError: `value` is not a string.
    """
    width, height = size(value)
    return round(width / MM_PER_INCH * POINTS_PER_INCH, 9), round(height / MM_PER_INCH * POINTS_PER_INCH, 9)
