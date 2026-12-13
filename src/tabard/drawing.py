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

__all__ = [
    "DRAWN",
    "SVG",
    "DataTable",
    "Drawing",
    "Figure",
    "as_csv",
    "by_font",
    "fallbacks",
    "prefixed",
    "renamed",
    "still",
]

FORMULA = ("=", "+", "-", "@", "\t", "\r")
"""How a cell starts that a spreadsheet reads as a formula (OWASP, "CSV Injection")."""

SVG = "http://www.w3.org/2000/svg"
XML = "http://www.w3.org/XML/1998/namespace"
SIZE = re.compile(r"(\d+(?:\.\d+)?)(?:px)?")
"""A font size that is a plain number of user units (CSS Values 4, `px`)."""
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
    and another of the brand's fonts has, which `by_font` cannot cut into runs (Mermaid's, whose texts are nested
    spans styled by its own style sheet): usvg sets the whole text in that one in PDF, PNG and SVG. A character no
    brand font has is a problem of its own (`UNCOVERED`), as is a family the brand lacks: neither is compared here.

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


def by_font(svg: str, brand: Brand) -> str:
    """`svg` with each text that holds a character its font lacks and another of the brand's fonts has (the first of
    heading, body, mono) cut into runs, each in the font that has its characters, so only that character falls back.
    usvg shapes a whole line with each font and replaces all of it by a fallback that has every glyph, so "◆ In place"
    came out wholly in the mono in PDF, PNG and SVG, and a `tspan` that only changes the font does not help. A run is
    therefore a `tspan` placed at its own `x`, measured as Typst shapes it (no kerning across a run's edge) and anchored
    at its start. A character no brand font has stays where it is (`UNCOVERED` names it); a text with elements of its
    own, a shift (`dx`, `dy`, `rotate`), a `textLength` or a size that is not a plain number stays as it is.

    Returns:
        The SVG, as it is where no text needs a run of its own.
    """
    root = ElementTree.fromstring(svg)  # noqa: S314  (drawn on the line by tabard, or by Vega or matplotlib)
    parents = {child: parent for parent in root.iter() for child in parent}

    def inherited(text: ElementTree.Element, name: str, default: str) -> str:
        node: ElementTree.Element | None = text
        while node is not None:
            if (value := node.get(name)) is not None:
                return value
            node = parents.get(node)
        return default

    texts = [
        text
        for text in root.iter(f"{{{SVG}}}text")
        if text.text and not len(text) and not {"dx", "dy", "rotate", "textLength"} & text.attrib.keys()
    ]
    every = "".join(dict.fromkeys("".join(str(text.text) for text in texts)))
    has = {
        font.family: set(every) - set(engine.uncovered([every], font.files)[0])
        for font in (brand.font(role) for role in FONT_ROLES)
    }
    cut: list[tuple[ElementTree.Element, list[tuple[str, str]], float, int]] = []
    for text in texts:
        family = inherited(text, "font-family", "")
        size = SIZE.fullmatch(inherited(text, "font-size", ""))
        weight = inherited(text, "font-weight", "400")
        if family not in has or size is None or not weight.isdigit():
            continue
        runs: list[tuple[str, str]] = []  # each run of characters and the family that draws it
        for char in str(text.text):
            drawer = family
            if char not in has[family] and char.strip():
                drawer = next((other for other in has if char in has[other]), family)
            if runs and runs[-1][1] == drawer:
                runs[-1] = (runs[-1][0] + char, drawer)
            else:
                runs.append((char, drawer))
        if len(runs) > 1:
            cut.append((text, runs, float(size[1]), int(weight)))
    if not cut:
        return svg
    asked = [(run, family, size, weight) for _, runs, size, weight in cut for run, family in runs]
    measured = iter(engine.measure(asked, brand.font_files))
    for text, runs, _, _ in cut:
        widths = [next(measured)[0] for _ in runs]
        share = {"middle": 0.5, "end": 1.0}.get(inherited(text, "text-anchor", "start"), 0.0)
        x = float(text.get("x", "0")) - sum(widths) * share
        text.text = None
        text.set(f"{{{XML}}}space", "preserve")
        for (run, family), width in zip(runs, widths, strict=True):
            attributes = {"x": f"{x:g}", "font-family": family, "text-anchor": "start"}
            ElementTree.SubElement(text, f"{{{SVG}}}tspan", attributes).text = run
            x += width
    return ElementTree.tostring(root, encoding="unicode")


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
