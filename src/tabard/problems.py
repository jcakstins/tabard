"""What `lint()` and `save()` report: a problem found in a document or diagram, where it is and why it matters.

Dependency direction: the bottom layer, beside `errors`; it imports nothing from tabard, so every layer may report one.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

__all__ = [
    "BELOW_MINIMUM",
    "CROWDED",
    "CUT_OFF",
    "EDGE",
    "FAINT_GRAPHIC",
    "FALLBACK",
    "FOREIGN_FONT",
    "GAP",
    "INLINE_MATHS",
    "LABEL_ON_LABEL",
    "LABEL_ON_NODE",
    "LINE_ON_TEXT",
    "NO_MASTER_LOGO",
    "OFF_IMAGE",
    "TEXT_ON_EDGE",
    "TEXT_ON_TEXT",
    "TOO_TALL",
    "UNCOVERED",
    "Outline",
    "Problem",
    "Problems",
    "meeting",
    "shared",
    "too_small",
    "within",
]

UNCOVERED = "characters the brand's fonts lack"
"""What a document or a figure says of text holding characters no font of the brand draws: each shows as an empty
box, as no other font stands in."""

OFF_IMAGE = "a marker outside the part of its image that shows"
"""What a document says of an image area (a slide's, a page's) that covers its box and cuts off the place of a marker or
its target."""

CROWDED = "markers too close to keep apart"
"""What a document says of an image whose markers, drawn at the smallest size their label may have (the brand's
`minimum` type size), still overlap: each pair is named."""

GAP = "part of a page left empty"
"""What a report says of a page whose figure or image moved whole to the next page and left more than `[page] empty` of
it empty: one is drawn shorter to stay only while its text keeps the minimum size (`[page] figure-shrink`)."""

TOO_TALL = "float taller than a page"
"""What a report says of a figure placed as a float (`place` other than `here`), or in columns of a figure, image, table
or equation made `wide`, that is taller than a page: it floats to the top or foot of a page and cannot run on to the
next, so it would be cut."""

FAINT_GRAPHIC = "a graphic below 3:1 contrast"
"""What a document says of the brand's kit when a graphic a reader needs to follow a drawing (a series colour, a
diagram's link, icon, highlight or focus ring, a chart ramp's strongest colour, a marker's ring) falls below 3:1 on its
ground (WCAG 2.x success criterion 1.4.11), in the mode drawn: the kit loads, as faint graphics degrade a drawing but
leave its text readable. `Brand.lint` and `tabard brand check` name it too."""

FALLBACK = "a drawing's text set whole in another font"
"""What a Mermaid drawing says of a text holding characters its font lacks and another of the brand's fonts has: in
a PDF and a PNG the whole text is set in that font, as usvg, which draws a drawing there, falls back for a text, not a
character."""

FOREIGN_FONT = "text in a font the brand does not have"
"""What a figure or an SVG image says of text set in a family none of the brand's fonts is: a PDF draws it in a fallback
font, and a browser in the reader's."""

BELOW_MINIMUM = "text set below the minimum size"
"""What a figure says when it cannot fit its place with its text at the brand's minimum size: a deck then gives a
figure that sits beside text the full width."""

CUT_OFF = "content cut off at the figure's edge"
"""What a figure says when part of what it draws (a title wider than its panel, a label) lies outside it: the picture
ends at its edge and shows no more."""

LABEL_ON_NODE = "a link's label covers a node"
"""What a diagram's level says of a link's label drawn over a node: in print as in a browser (`tabard check`)."""

LABEL_ON_LABEL = "two links' labels overlap"
"""What a diagram's level says of two links' labels drawn over each other."""

TEXT_ON_TEXT = "two texts overlap"
"""What a Mermaid drawing says of two of its texts drawn over each other: in print as in a browser (`tabard check`);
and a matplotlib figure of two of its texts, or a text and a legend, drawn over each other."""

TEXT_ON_EDGE = "a text crosses a shape's edge"
"""What a Mermaid drawing says of a text that lies partly over a box, a circle or a polygon it draws: a label over a
node it does not belong to, or text running out of its own shape."""

LINE_ON_TEXT = "a line runs through a text"
"""What `tabard check` says of a line a diagram draws (a link, a branch, a lifeline) that shows through a text's
letters: nothing opaque painted over the line covers it there, as the patch under a link's label does."""

NO_MASTER_LOGO = "the template's master has no logo"
"""What a `.potx` says when its kit has logos and places none: a deck draws a logo where the kit places one
(`[page] logo`, or a layout's logo area), and a template is that master and its layouts."""

INLINE_MATHS = "inline maths is shown as its source in PowerPoint"
"""What a PowerPoint file says of an equation inside a line of text: a picture cannot sit in a run, so the run shows the
equation's Typst math source (a display equation is a picture)."""

EDGE = 0.5
"""How far two boxes may share, across or down, in the unit they are measured in (points, CSS pixels), and still only
touch: more than the rounding coordinates go through (two decimals, a pixel's fraction), less than anything that
shows."""

type Box = Sequence[float]
"""A box: left, top, right, bottom."""


def shared(first: Box, second: Box) -> tuple[float, float] | None:
    """How much two boxes share, across and down, where they overlap: more than `EDGE` each way.

    Returns:
        The width and height they share, or None where they only touch or lie apart.
    """
    across = min(first[2], second[2]) - max(first[0], second[0])
    down = min(first[3], second[3]) - max(first[1], second[1])
    return (across, down) if across > EDGE and down > EDGE else None


type Outline = Sequence[tuple[float, float]]
"""A convex outline: its corners in order round it (a turned box's four)."""


def meeting(first: Outline, second: Outline) -> tuple[float, float] | None:
    """How much two convex outlines share, across and down: the box of where they overlap (`shared` of two boxes),
    more than `EDGE` each way.

    Returns:
        The width and height of what they share, or None where they only touch or lie apart.
    """
    part = list(first)
    turn = 1.0 if _area(second) > 0 else -1.0
    for start, end in zip(second, [*second[1:], second[0]], strict=True):
        part = _clipped(part, start, end, turn)
        if not part:
            return None
    xs, ys = [x for x, _ in part], [y for _, y in part]
    across, down = max(xs) - min(xs), max(ys) - min(ys)
    return (across, down) if across > EDGE and down > EDGE else None


def _clipped(
    part: list[tuple[float, float]], start: tuple[float, float], end: tuple[float, float], turn: float
) -> list[tuple[float, float]]:
    """The part of the outline `part` on the inner side (`turn`: the way the clipping outline goes round) of the line
    from `start` to `end`: one step of Sutherland and Hodgman's clipping (1974).

    Returns:
        The outline left.
    """
    (ax, ay), (bx, by) = start, end

    def inside(point: tuple[float, float]) -> bool:
        return turn * ((bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax)) >= 0

    def cross(p: tuple[float, float], q: tuple[float, float]) -> tuple[float, float]:
        # where p-q meets the line (p and q lie either side of it, so the two are not parallel)
        dx, dy, ex, ey = q[0] - p[0], q[1] - p[1], bx - ax, by - ay
        t = ((ax - p[0]) * ey - (ay - p[1]) * ex) / (dx * ey - dy * ex)
        return (p[0] + t * dx, p[1] + t * dy)

    kept: list[tuple[float, float]] = []
    for p, q in zip(part, [*part[1:], part[0]], strict=True):
        if inside(q):
            if not inside(p):
                kept.append(cross(p, q))
            kept.append(q)
        elif inside(p):
            kept.append(cross(p, q))
    return kept


def _area(outline: Outline) -> float:
    """Twice an outline's signed area: its sign is the way round its corners go.

    Returns:
        The area.
    """
    return sum(x * y2 - x2 * y for (x, y), (x2, y2) in zip(outline, [*outline[1:], outline[0]], strict=True))


def within(inner: Outline, outer: Outline) -> bool:
    """Whether the outline `inner` lies inside the convex outline `outer`, but for `EDGE` past each of its sides.

    Returns:
        True where it does.
    """
    turn = 1.0 if _area(outer) > 0 else -1.0
    for (ax, ay), (bx, by) in zip(outer, [*outer[1:], outer[0]], strict=True):
        length = math.hypot(bx - ax, by - ay)
        if length and any(turn * ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / length < -EDGE for x, y in inner):
            return False
    return True


def too_small(size: float, minimum: float) -> str:
    """The numbers behind text set below `minimum` (points): `size` rounded down, so it never reads as the minimum.

    Returns:
        ``7.4 pt, minimum 7.5 pt``.
    """
    return f"{math.floor(size * 10) / 10:.1f} pt, minimum {minimum:g} pt"


@dataclass(frozen=True)
class Problem:
    """One problem: `what` is wrong, `where` (a page, slide or node), and `why` (the numbers behind it).

    `str(problem)` reads as one line: ``slide 3: text overflows (needs 714 pt, has 406 pt)``.
    """

    what: str
    where: str
    why: str

    def __str__(self) -> str:
        """The problem as one line: where, what, and why in brackets."""
        return f"{self.where}: {self.what} ({self.why})"


class Problems(list[Problem]):
    """The problems `lint()` and `save()` return: a list, which prints one problem a line.

    >>> print(Problems([Problem("text overflows", "slide 3", "needs 714 pt, has 406 pt")]))
    slide 3: text overflows (needs 714 pt, has 406 pt)
    >>> print(Problems() or "no problems")
    no problems
    """

    def __str__(self) -> str:
        """Each problem as its own line."""
        return "\n".join(map(str, self))
