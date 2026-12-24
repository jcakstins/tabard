"""An image with numbered callout markers, drawn: the picture and its markers as one SVG the writers place as they
place a figure.

Dependency direction: the describe layer, beside `diagram`. It imports `blocks` (the `Image` and its `Marker`s),
`brand` (the `[marker]` style, a picture's size), `drawing` (what it returns) and `problems`.
"""

import base64
import re
import xml.etree.ElementTree as ElementTree
from html import escape
from pathlib import Path

from .blocks import Image, Marker, points
from .brand import Brand, pixels
from .drawing import Drawing
from .errors import InvalidError
from .problems import OFF_IMAGE, Problem

__all__ = ["draw", "natural_size"]

MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml"}
"""The media type of each image suffix `blocks.image` takes (IANA's registry)."""
LIVE: dict[str, str | None] = {
    "fill": "var(--marker-fill)",
    "text": "var(--marker-text)",
    "ring": "var(--marker-ring)",
    "leader": "var(--marker-leader)",
}
"""What a drawing for an HTML page paints with: the page's custom properties of `[marker]` (`html.properties`), so one
drawing serves both modes."""
SCRIPT = Path(__file__).parent / "js" / "markers-live.js"
"""The script an HTML page runs to show a marker's note as a tooltip."""
VIEW_BOX = re.compile(r"[\s,]+")


def natural_size(image: Image) -> tuple[float, float]:
    """The width and height of `image`'s picture in its own units (pixels of a raster, user units of an SVG): only
    their ratio matters.

    Returns:
        The size.

    Raises:
        InvalidError: a picture whose size cannot be read.
    """
    data = image.path.read_bytes()
    if image.path.suffix.lower() != ".svg":
        found = pixels(data)
        if found is None:
            raise InvalidError(f"image {image.path}: its width and height cannot be read; save it as PNG or JPEG")
        return float(found[0]), float(found[1])
    try:
        root = ElementTree.fromstring(data)  # noqa: S314  (the caller's own file; expat caps expansion, fetches nothing)
    except ElementTree.ParseError as error:
        raise InvalidError(f"image {image.path}: not valid SVG: {error}") from error
    view = root.get("viewBox")
    if view is not None:
        _, _, width, height = (float(number) for number in VIEW_BOX.split(view.strip()))
    else:
        width, height = points(root.get("width")) or 0.0, points(root.get("height")) or 0.0
    if width <= 0 or height <= 0:
        raise InvalidError(f"image {image.path}: an SVG with markers needs a viewBox, or a width and a height")
    return width, height


def draw(
    image: Image,
    brand: Brand,
    mode: str,
    medium: str,
    width: float,
    height: float | None = None,
    *,
    live: bool = False,
) -> Drawing:
    """`image` and its markers as one SVG, the whole picture `width` points wide (`height`: None) with the markers on
    it as the brand's `[marker]` styles them in `mode` on `medium`. Given a `height`, for an image area that covers a
    box `width` by `height` (cropping the picture, as `fit: "cover"` does, where the place puts it): the picture
    is drawn as large as the cover makes it, and the markers keep their places on it and their sizes in the box; a
    marker or a target the crop cuts off is a problem. With `live`, for an HTML page: colours are the page's own custom
    properties (one drawing for both modes), and each marker carries its note as `data-tooltip`, for `markers-live.js`.

    Returns:
        The drawing, its view box the picture's own size.
    """
    across, down = natural_size(image)
    scale = width / across if height is None else max(width / across, height / down)  # points to a unit of the picture
    style = brand.style("marker", mode, medium)
    paint: dict[str, str | None] = (
        LIVE if live else {"fill": style.fill, "text": style.text, "ring": style.ring, "leader": style.leader}
    )
    unit = style.size / scale
    diameter, line = style.diameter * unit, style.line * unit
    problems: list[Problem] = []
    if height is not None:
        shown = ((across - width / scale) / 2, (down - height / scale) / 2)  # what the cover cuts off, each side
        for item in image.markers:
            for part, (x, y) in (("marker", (item.x, item.y)), ("target", item.target or (item.x, item.y))):
                inside = shown[0] <= x * across <= across - shown[0] and shown[1] <= y * down <= down - shown[1]
                if not inside:
                    why = f"its {part} is in the part of the image the box cuts off ({width:.0f} by {height:.0f} pt)"
                    problems.append(Problem(OFF_IMAGE, f"marker {item.label!r}", why))
    leaders, circles = [], []
    family = brand.font("body").family
    for item in image.markers:
        cx, cy = item.x * across, item.y * down
        if item.target is not None and (style.leader is not None or live):
            tx, ty = item.target[0] * across, item.target[1] * down
            leaders.append(
                f'<line x1="{cx:g}" y1="{cy:g}" x2="{tx:g}" y2="{ty:g}" stroke="{paint["leader"]}" '
                f'stroke-width="{line:g}"/><circle cx="{tx:g}" cy="{ty:g}" r="{line:g}" fill="{paint["leader"]}"/>'
            )
        circles.append(_circle(item, cx, cy, diameter, line, unit, family, style.weight, paint, live=live))
    picture = base64.b64encode(image.path.read_bytes()).decode()
    media = MEDIA[image.path.suffix.lower()]
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{across * scale:g}pt" height="{down * scale:g}pt" '
        f'viewBox="0 0 {across:g} {down:g}"><image x="0" y="0" width="{across:g}" height="{down:g}" '
        f'href="data:{media};base64,{picture}"/>{"".join(leaders)}{"".join(circles)}</svg>'
    )
    return Drawing(svg, tuple(problems), (SCRIPT.read_text(encoding="utf-8"),) if live else ())


def _circle(
    item: Marker,
    cx: float,
    cy: float,
    diameter: float,
    line: float,
    size: float,
    family: str,
    weight: int,
    paint: dict[str, str | None],
    *,
    live: bool,
) -> str:
    """One marker: its circle with its ring, and its label centred in it."""
    ring = f' stroke="{paint["ring"]}" stroke-width="{line:g}"' if paint["ring"] is not None else ""
    words = escape(item.label)
    circle = f'<circle cx="{cx:g}" cy="{cy:g}" r="{diameter / 2:g}" fill="{paint["fill"]}"{ring}/>'
    label = (
        f'<text x="{cx:g}" y="{cy:g}" text-anchor="middle" dominant-baseline="central" font-family="{escape(family)}" '
        f'font-size="{size:g}" font-weight="{weight}" fill="{paint["text"]}">{words}</text>'
    )
    if not live:
        return circle + label
    note = escape(item.note, quote=True)
    return f'<g class="marker" data-tooltip="{note}">{circle}{label}</g>'
