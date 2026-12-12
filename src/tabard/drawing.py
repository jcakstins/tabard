"""What a document draws: the `Figure` protocol, the `Drawing` a figure makes for one place, and what any SVG it
carries may hold (`still`, `prefixed`).

Dependency direction: the describe layer, below `blocks`, `charts` and `diagram`, which use it, and the writers. It
imports `brand` (the protocol's argument), `problems` (a drawing's) and `engine` (the characters a font has).
"""

import csv
import io
import re
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from . import engine
from .brand import FONT_ROLES, Brand
from .problems import FALLBACK, Problem

__all__ = ["DRAWN", "SVG", "DataTable", "Drawing", "Figure", "as_csv", "fallbacks", "prefixed", "renamed", "still"]

FORMULA = ("=", "+", "-", "@", "\t", "\r")
"""How a cell starts that a spreadsheet reads as a formula (OWASP, "CSV Injection")."""

SVG = "http://www.w3.org/2000/svg"
DRAWN = frozenset(
    f"{{{SVG}}}{name}"
    for name in (
        *("svg", "g", "defs", "symbol", "use", "switch", "a", "view", "title", "desc", "metadata", "style"),
        *("path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "textPath", "image"),
        *("clipPath", "mask", "pattern", "marker", "linearGradient", "radialGradient", "stop", "filter"),
        *("feBlend", "feColorMatrix", "feComponentTransfer", "feComposite", "feConvolveMatrix", "feDiffuseLighting"),
        *("feDisplacementMap", "feDistantLight", "feDropShadow", "feFlood", "feFuncA", "feFuncB", "feFuncG"),
        *("feFuncR", "feGaussianBlur", "feImage", "feMerge", "feMergeNode", "feMorphology", "feOffset"),
        *("fePointLight", "feSpecularLighting", "feSpotLight", "feTile", "feTurbulence"),
    )
)
"""The elements of a still SVG drawing (SVG 2, Filter Effects 1), named exactly: all an inlined drawing keeps. Any
other (a script, a foreign object, an animation, an element of another namespace or of none, a name in other case,
which HTML reads as its lower-case one) goes, with what it holds."""
BLANKS = "".join(map(chr, range(0x21)))
"""What a browser drops around an address: the C0 control characters and the space (WHATWG URL Standard)."""
REFERENCE = re.compile(r"url\(\s*#([^)\s]+)\s*\)")
ADDRESS = re.compile(r"""url\(\s*(?P<quote>['"]?)(?P<address>.*?)(?P=quote)\s*\)""", re.IGNORECASE | re.DOTALL)
"""A `url()` in CSS or an attribute, and the address it holds (CSS Values 4, "url()")."""
IMPORT = re.compile(r"@import\b[^;]*;?", re.IGNORECASE)
"""An `@import` rule of a style sheet (CSS Cascade 4), which fetches another."""
INLINE = ("#", "data:")
"""What a `url()` of a drawing may name: a place in it, or data inside the address."""
PRELUDE = re.compile(r"[^{};]*\{")
"""A rule's selectors in a style sheet: the text before a `{` that crosses no other brace or `;` (declarations end in
one), so a colour such as `#abcdef` in a declaration is never read as an id."""
SELECTED = re.compile(r"#(-?[_a-zA-Z][\w-]*)")
"""An id selector (CSS Selectors 4, an identifier after `#`)."""

ElementTree.register_namespace("", SVG)


@dataclass(frozen=True)
class DataTable:
    """The values a figure shows, as text: what an HTML page offers a reader who cannot use the drawing itself."""

    title: str | None
    """The figure's title, the table's caption."""
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    """Each row's cells, one per column."""


@dataclass(frozen=True)
class Drawing:
    """A figure drawn for one place: an SVG document and anything wrong with it there.

    `scripts` are JavaScript sources an HTML page runs once, after its content, to bring drawings like this one to
    life (a live chart); the SVG itself carries what they need. Every other output shows the SVG as it is. `data` is
    the values it shows, which an HTML page carries as a table for screen readers and the keyboard.
    """

    svg: str  # an SVG document `width_pt` points wide; its height is its `height` attribute, in points
    problems: tuple[Problem, ...] = ()
    scripts: tuple[str, ...] = ()
    data: DataTable | None = None


@runtime_checkable
class Figure(Protocol):
    """Anything a document can draw: a `Diagram`, a chart, or your own object with `draw`."""

    def draw(self, brand: Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None) -> Drawing:
        """The figure drawn `width_pt` points wide and at most `height_pt` tall (None: as tall as it needs; a slide
        gives the room under its title) in `brand`'s `mode` (light, dark) for `medium` (page, slide: the type sizes
        and minimum it uses), its text real text in the brand's fonts. A figure that cannot fit legibly (its text would
        fall below the brand's minimum size) still draws, and says so in `problems`."""
        ...


def fallbacks(drawn: Iterable[tuple[str, str]], brand: Brand, where: str) -> list[Problem]:
    """A `FALLBACK` problem for each text of `drawn` (a text and its font's family) holding characters its font lacks
    and another of the brand's fonts has: usvg sets the whole text in that one in PDF and PNG. A character no brand
    font has is a problem of its own (`UNCOVERED`), as is a family the brand lacks: neither is compared here.

    Returns:
        The problems, in the order of `drawn`, each text once.
    """
    drawn = list(dict.fromkeys(drawn))
    every = "".join(dict.fromkeys("".join(text for text, _ in drawn)))
    [none] = engine.uncovered([every], brand.font_files)
    fonts = [brand.font(role) for role in FONT_ROLES]
    lacks = {font.family: engine.uncovered([every], font.files)[0] for font in fonts}
    problems = []
    for text, family in drawn:
        chars = [char for char in dict.fromkeys(text) if char in lacks.get(family, "") and char not in none]
        if chars:
            why = f"{', '.join(map(repr, chars))} in {text!r}: {family} lacks them; use characters it has"
            problems.append(Problem(FALLBACK, where, why))
    return problems


def as_csv(columns: Sequence[str], rows: Sequence[Sequence[str]], numeric: Sequence[bool] = ()) -> str:
    """A table as CSV (RFC 4180: a line per row, CR LF, a field quoted where it must be), for a reader to download:
    a text cell a spreadsheet would read as a formula (`FORMULA`) starts with a quote mark; a cell of a numeric column
    (`numeric`, by column) stays as it is, so -5 is still a number.

    Returns:
        The CSV text.
    """
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\r\n")

    def safe(cell: str, index: int) -> str:
        number = index < len(numeric) and numeric[index]
        return f"'{cell}" if cell.startswith(FORMULA) and not number else cell

    writer.writerow([safe(name, len(numeric)) for name in columns])
    writer.writerows([safe(cell, index) for index, cell in enumerate(row)] for row in rows)
    return text.getvalue()


def still(root: ElementTree.Element, links: tuple[str, ...]) -> None:
    """Keep only a still drawing under `root`: the elements of `DRAWN`, no event attribute, and a link only to an
    address that starts with one of `links`, whatever the case of the names (HTML reads them in lower case). In an
    attribute or a style sheet, a `url()` to anything but a place in the drawing or data (`INLINE`) is `none` and an
    `@import` goes: a drawing fetches nothing, unlike a link a reader may follow."""

    def kept(found: re.Match[str]) -> str:
        return found[0] if _address(found["address"]).startswith(INLINE) else "none"

    for element in list(root.iter()):
        for child in [child for child in element if child.tag not in DRAWN]:
            element.remove(child)
        for name, value in list(element.attrib.items()):
            local = name.rsplit("}", 1)[-1].lower()
            if local.startswith("on") or (local == "href" and not _address(value).startswith(links)):
                del element.attrib[name]
            elif "url(" in value.lower():
                element.set(name, ADDRESS.sub(kept, value))
        if element.tag == f"{{{SVG}}}style" and element.text:
            element.text = ADDRESS.sub(kept, IMPORT.sub("", element.text))


def prefixed(root: ElementTree.Element, prefix: str) -> None:
    """Begin every id under `root` with `prefix`, and every reference to one with it too (as `renamed`): so two
    drawings in one document never share an id."""
    renamed(root, lambda name: prefix + name)


def renamed(root: ElementTree.Element, rename: Callable[[str], str]) -> None:
    """Rename every id under `root` to `rename(id)`, and every reference: `href="#id"` to one of its ids (a link to
    anything else stays), every `url(#id)` in an attribute or a style sheet, and every `#id` in a style sheet's
    selectors (never in its declarations, where `#abcdef` is a colour); so its references and its rules reach only what
    is under `root`."""
    ids = {element.get("id") for element in root.iter() if element.get("id")}

    def url(found: re.Match[str]) -> str:
        return f"url(#{rename(found[1])})"

    def selector(found: re.Match[str]) -> str:
        return SELECTED.sub(lambda name: f"#{rename(name[1])}", found[0])

    for element in root.iter():
        for name, value in list(element.attrib.items()):
            local = name.rsplit("}", 1)[-1].lower()
            if local == "id":
                element.set(name, rename(value))
            elif local == "href":
                if value.startswith("#") and value[1:] in ids:
                    element.set(name, f"#{rename(value[1:])}")
            elif "url(" in value:
                element.set(name, REFERENCE.sub(url, value))
        if element.tag == f"{{{SVG}}}style" and element.text:
            element.text = PRELUDE.sub(selector, REFERENCE.sub(url, element.text))


def _address(value: str) -> str:
    """`value` as a browser reads an address (WHATWG URL Standard, "basic URL parser"): spaces and control characters
    around it and tabs and newlines in it dropped; in lower case, to compare its scheme.

    Returns:
        The address as read.
    """
    return "".join(char for char in value.strip(BLANKS) if char not in "\t\n\r").lower()
