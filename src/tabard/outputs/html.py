"""What the HTML writers share: blocks as semantic HTML, the brand as CSS, SVG made to sit inside a page, and the
package's own stylesheets and scripts.

Every look comes from the brand: `stylesheet` writes each resolved style's fields as CSS custom properties, per mode,
and the stylesheets in this folder (`*.css`) use only those properties, never a colour, size or space of their own.

Dependency direction: the base of the write layer, below `web` and `slideshow`. It imports `blocks`, `brand`,
`drawing` and `webfonts` (the brand's fonts, cut down to a page's text).
"""

import base64
import functools
import html
import re
import urllib.parse
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from types import MappingProxyType

from .. import engine
from ..blocks import (
    ENTRY_HANG,
    POINTS_PER_MM,
    RUNNING,
    SVG_UNITS,
    Block,
    Caption,
    Card,
    CodeBlock,
    Columns,
    Equation,
    FigureBlock,
    Footnote,
    Heading,
    Image,
    ListBlock,
    Marker,
    Metric,
    Metrics,
    Note,
    PageBreak,
    Paragraph,
    Prose,
    Quote,
    Rule,
    Run,
    Table,
    Text,
    caption_runs,
    cell_look,
    cell_runs,
    math_in,
    points,
)
from ..brand import RASTERS, ROLES, SPACES, STYLES, Brand
from ..drawing import SVG, DataTable, as_csv, prefixed, still
from ..icons import GRID, STROKE, lucide
from ..webfonts import Fonts, drawn_faces, fallbacks, font_faces, generic, quoted

__all__ = [
    "Markup",
    "asset",
    "data_table",
    "data_uri",
    "download",
    "head",
    "icon",
    "inline_svg",
    "named_families",
    "scripts",
    "shared_svg",
    "standalone_svg",
    "stylesheet",
    "svg_text",
]

ASSETS = Path(__file__).parent
"""The folder of the stylesheets and scripts the HTML writers inline."""
POLICY = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline' 'unsafe-eval'; img-src data:"
"""What a page may load (Content Security Policy 3) but fonts: its own stylesheets and scripts, pictures as data URIs,
nothing from elsewhere, so no CSS `url()` in a picture fetches anything. Vega compiles a live chart's expressions with
`Function`, which needs `'unsafe-eval'`."""
FONT_SOURCES: Mapping[Fonts, str] = MappingProxyType(
    {"embedded": "font-src data:", "host": "font-src 'self'; connect-src 'self'"}
)
"""Where a page's fonts may load from, by where they come from (`webfonts.FONTS`): inside it, as data URIs; or the
host's files, from its own origin, which a diagram's download also fetches to carry them inside."""


def head(fonts: Fonts) -> str:
    """What every page's head begins with: its encoding, its width on a phone, and its policy (`POLICY` and
    `FONT_SOURCES`), before anything it governs.

    Returns:
        The markup.
    """
    return (
        '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<meta http-equiv="Content-Security-Policy" content="{POLICY}; {FONT_SOURCES[fonts]}">'
    )


XLINK = "http://www.w3.org/1999/xlink"
MEDIA_TYPES = {".svg": "image/svg+xml", **RASTERS}
"""The media type of each image suffix `blocks.image` takes (IANA's registry)."""
FAMILY = re.compile(r'font-family="([^"]*)"')
"""A `font-family` attribute as ElementTree writes it: in double quotes."""
STYLED = re.compile(r'style="([^"]*)"|<(?:\w+:)?style\b[^>]*>(.*?)</(?:\w+:)?style>', re.DOTALL)
"""A `style` attribute or a style sheet, as ElementTree writes them."""
DECLARED = re.compile(r"font-family\s*:\s*([^;}]*)")
"""A `font-family` declaration in CSS."""
CLOSING = re.compile(r"</(script)", re.IGNORECASE)
"""What would end an inline script early (HTML: a script's text runs to the first `</script`)."""

LINKS = ("#", "data:", "http:", "https:", "mailto:", "tel:")
"""What a link in an SVG page may lead to: a place in it, a picture, a web page, an email address, a phone (as a
Markdown link may, `parse_markdown`)."""
TEXT_RENDERING = ("text-rendering", "geometricPrecision")
"""On a drawing's root, for its text: the browser sets it at the font's own outlines and advances, unhinted, the
metrics its boxes were measured with (CSS Fonts 4, `text-rendering`)."""

ElementTree.register_namespace("xlink", XLINK)


@functools.cache
def asset(name: str) -> str:
    """The stylesheet or script `name` in this folder, as text.

    Returns:
        Its text.
    """
    return (ASSETS / name).read_text(encoding="utf-8")


def icon(name: str) -> str:
    """Lucide icon `name` as an inline `<svg>` a button holds: stroked in the text's colour (`currentColor`), sized in
    ems by the stylesheet, and out of the accessibility tree (the button carries the name).

    Returns:
        The element, as markup.
    """
    shapes = "".join(
        f"<{tag} " + " ".join(f'{key}="{html.escape(value)}"' for key, value in attributes.items()) + "/>"
        for tag, attributes in lucide()[name]
    )
    return (
        f'<svg viewBox="0 0 {GRID} {GRID}" fill="none" stroke="currentColor" stroke-width="{STROKE}" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{shapes}</svg>'
    )


def data_uri(media_type: str, content: bytes) -> str:
    """`content` as a `data:` URI: a file that travels inside the page, so it loads nothing from the network.

    Returns:
        The URI.
    """
    return f"data:{media_type};base64,{base64.b64encode(content).decode('ascii')}"


def scripts(sources: Iterable[str], *, nonce: str = "") -> str:
    """Each distinct script of `sources` once, in order, as an inline `<script>` element: what the drawings of a page
    ask it to run (`Drawing.scripts`). A `</script` in a script is written `<\\/script` (the same text in a JavaScript
    string or pattern), so no script can close its element early. `nonce`, when given, is each element's.

    Returns:
        The elements, as markup.
    """
    opening = f'<script nonce="{nonce}">' if nonce else "<script>"
    return "".join(f"{opening}{CLOSING.sub(r'<\\/\1', source)}</script>" for source in dict.fromkeys(sources))


# --- the brand as CSS -------------------------------------------------------------------------------------------------


def stylesheet(brand: Brand, page: str, *, modes: Sequence[str], fonts: Fonts) -> str:
    """The brand as CSS for the HTML `page` (its markup, all but this stylesheet): the fonts it sets text in
    (`@font-face`, each file cut down to the characters the page can show, `webfonts`: the heading's and the body's,
    those its element styles name, the mono's when it shows code, and those its drawings name), unless `fonts` is
    `host` (the host's own rules draw them), and every resolved value as a custom property:
    `--<element>-<field>` for each style's fields, `--color-<role>` for each role, `--space-<name>` (points),
    `--heading-<depth>` (points), `--font-<role>`, `--base` (the page's body size in points) and `--rem` (one point as a
    share of the reader's own text size). Numbers carry no unit: the stylesheets give them theirs. A style's text sizes
    are the page's.

    The first of `modes` (the brand's, or the one a page carries) gives the defaults; with both, the dark mode's apply
    when the root says `data-mode="dark"`, or when it names no mode and the reader's system prefers dark. What is
    drawn once per mode sits in a `for-light` and a `for-dark` element; the mode's own shows.

    Returns:
        The CSS.
    """
    first = modes[0]
    hidden = "dark" if first == "light" else "light"
    roles = {"heading", "body"} | ({"mono"} if "<code" in page else set()) | ({"math"} if "<math" in page else set())
    roles |= {
        getattr(brand.style(element, first, "page"), part.name)
        for element in STYLES
        for part in fields(brand.style(element, first, "page"))
        if part.metadata["kind"] == "font"
    }
    families = {brand.font(role).family for role in roles} | named_families(page)
    rules = [
        *(font_faces(brand, page, families) if fonts == "embedded" else ()),
        f":root {{ color-scheme: {first}; {_properties(brand, first)} }}",
        # over a stylesheet's own `display` for an element (a logo is a block), as the dark mode's rules below are
        f":root .for-{hidden} {{ display: none; }}",
    ]
    if tuple(modes[1:]) == ("dark",):
        dark = f"color-scheme: dark; {_properties(brand, 'dark')}"
        shown = "& .for-light { display: none; } & .for-dark { display: block; }"
        rules += [
            f':root[data-mode="dark"] {{ {dark} {shown} }}',
            f'@media (prefers-color-scheme: dark) {{ :root:not([data-mode="light"]) {{ {dark} {shown} }} }}',
        ]
    return "\n".join(rules)


def _properties(brand: Brand, mode: str) -> str:
    base = brand.size("body", "page")
    values: dict[str, object] = {"base": base, "rem": f"calc(1rem / {base:g})"}
    values |= {f"color-{role}": brand.color(role, mode) for role in ROLES if role != "series"}
    values |= {f"space-{name}": brand.space(name, "page") * POINTS_PER_MM for name in SPACES}
    values |= {f"heading-{depth}": brand.heading_size(depth, "page") for depth in range(6)}
    values |= {f"font-{role}": _family(brand, brand.font(role).family) for role in ("heading", "body", "mono", "math")}
    values["entry-hang"] = ENTRY_HANG
    for element in STYLES:
        style = brand.style(element, mode, "page")
        for part in fields(style):
            name = f"{element}-{part.name.replace('_', '-')}"
            value = getattr(style, part.name)
            if isinstance(value, tuple) and all(isinstance(item, str) for item in value):  # a colour and its fill
                values[name], values[f"{name}-fill"] = value
            elif part.metadata["kind"] == "font":  # a role's family, quoted as `--font-<role>` is
                values[name] = _family(brand, brand.font(value).family)
            else:
                values[name] = value
    return " ".join(f"--{name}: {_css(value)};" for name, value in values.items())


def _family(brand: Brand, family: str) -> str:
    """The brand's `family` as a CSS font family list: it, then its generic family (`webfonts.generic`)."""
    return f"{quoted(family)}, {generic(brand, family)}"


def _css(value: object) -> str:
    """A resolved value as CSS: a number without a unit, a flag as 1 or 0, a curve as its numbers, text as it is."""
    match value:
        case None:  # a clear ground
            return "transparent"
        case bool():
            return str(int(value))
        case float() | int():
            return f"{value:g}"
        case tuple():
            return ", ".join(_css(item) for item in value)
    return str(value)


# --- SVG inside a page ------------------------------------------------------------------------------------------------


def inline_svg(
    svg: str | bytes,
    prefix: str,
    attributes: Mapping[str, str],
    *,
    shared: dict[str, ElementTree.Element] | None = None,
) -> str:
    """The SVG document `svg` made to sit inside an HTML page: each id begins with `prefix` (so two drawings never share
    one) and every reference to it follows; a picture of an SVG drawing inside it becomes that drawing, inline, so its
    text is set in the page's fonts; it scales with its box (a view box is added when it has none); only the elements
    of a still drawing stay (`DRAWN`), and event attributes and links that leave the page are dropped, whatever the case
    of their names. `attributes` are set on its root.

    With `shared`, the document's own symbols (a Typst page's glyph outlines, each named for its shape) move into it by
    their names, which stay as they are, as do the references to them: one copy, in `shared_svg`, serves every drawing
    of the page. A picture's symbols stay with it.

    Returns:
        The SVG element, as markup.
    """
    root = ElementTree.fromstring(svg)  # noqa: S314  (expat caps entity expansion and fetches nothing)
    if shared is not None:
        for parent in list(root.iter()):
            for symbol in [child for child in parent if child.tag == f"{{{SVG}}}symbol"]:
                parent.remove(symbol)
                shared.setdefault(symbol.get("id") or "", symbol)
    _inline_pictures(root)
    still(root, ("#", "data:"))
    _view_box(root)
    prefixed(root, prefix)
    root.set(*TEXT_RENDERING)
    for name, value in attributes.items():
        root.set(name, value)
    return ElementTree.tostring(root, encoding="unicode")


def standalone_svg(svg: str | bytes, brand: Brand) -> str:
    """The SVG document `svg` (a laid-out page) made to show its text in the brand's fonts on its own: each picture of
    an SVG drawing inside it becomes that drawing, inline, its text still text, and the brand's font files that text
    names travel inside, as `@font-face` rules (only the files of the weights and styles it sets text in, each cut
    down to its characters: `webfonts`). Only a still drawing stays (`DRAWN`), with no event attribute and links
    only as `LINKS` allows.

    Returns:
        The SVG document, as markup.
    """
    root = ElementTree.fromstring(svg)  # noqa: S314  (expat caps entity expansion and fetches nothing)
    _inline_pictures(root)
    still(root, LINKS)
    root.set(*TEXT_RENDERING)
    markup = ElementTree.tostring(root, encoding="unicode")
    faces = "\n".join(font_faces(brand, markup, named_families(markup), drawn_faces(markup)))
    if faces:
        style = ElementTree.Element(f"{{{SVG}}}style")
        style.text = faces
        root.insert(0, style)
    return fallbacks(ElementTree.tostring(root, encoding="unicode"), brand)


def shared_svg(shared: Mapping[str, ElementTree.Element]) -> str:
    """The symbols drawings share (`inline_svg`), in one SVG element that shows nothing, for a page to carry once.

    Returns:
        The SVG element, as markup.
    """
    root = ElementTree.Element(f"{{{SVG}}}svg", {"class": "shared", "aria-hidden": "true", "width": "0", "height": "0"})
    ElementTree.SubElement(root, f"{{{SVG}}}defs").extend(shared.values())
    return ElementTree.tostring(root, encoding="unicode")


def named_families(markup: str) -> set[str]:
    """The font families the SVG `markup` (as `inline_svg` and `standalone_svg` write it) sets text in: by attribute,
    in a `style` attribute, or in a style sheet (as Mermaid does).

    Returns:
        The families' names (a generic family such as `monospace` among them, which no kit's font is).
    """
    values = FAMILY.findall(markup) + [
        value
        for found in STYLED.finditer(markup)
        for value in DECLARED.findall(found[2] if found[1] is None else found[1])
    ]
    return {
        family.strip().strip("'\"")
        for value in values
        for family in html.unescape(value).split(",")
        if family.strip().strip("'\"")
    }


def _view_box(root: ElementTree.Element) -> None:
    """Give `root` a view box from its width and height, in user units, when it has none: so it scales, not crops."""
    width, height = points(root.get("width")), points(root.get("height"))
    if root.get("viewBox") is None and width is not None and height is not None:
        unit = SVG_UNITS["px"]
        root.set("viewBox", f"0 0 {width / unit:g} {height / unit:g}")


def _inline_pictures(root: ElementTree.Element) -> None:
    """Replace each `<image>` holding an SVG document as a data URI with that document, inline, in a group carrying
    the image's place: a drawing inside a picture cannot reach the page's fonts."""
    for parent in list(root.iter()):
        for index, image in enumerate(list(parent)):
            source = image.get(f"{{{XLINK}}}href") or image.get("href") or ""
            if image.tag != f"{{{SVG}}}image" or not source.startswith("data:image/svg+xml;base64,"):
                continue
            inner = ElementTree.fromstring(base64.b64decode(source.split(",", 1)[1]))  # noqa: S314  (as above)
            _view_box(inner)
            for name in ("x", "y", "width", "height", "preserveAspectRatio"):
                if image.get(name) is not None:
                    inner.set(name, image.get(name) or "")
            group = ElementTree.Element(f"{{{SVG}}}g", {"transform": image.get("transform") or ""})
            group.append(inner)
            parent.remove(image)
            parent.insert(index, group)


def svg_text(svg: str) -> list[str]:
    """The text of each `<text>` element in the SVG document `svg`, in order: what a drawing says, for a reader who
    cannot see it.

    Returns:
        The texts, each with its white space made single spaces.
    """
    root = ElementTree.fromstring(svg)  # noqa: S314  (expat caps entity expansion and fetches nothing)
    texts = (" ".join("".join(element.itertext()).split()) for element in root.iter(f"{{{SVG}}}text"))
    return [text for text in texts if text]


# --- blocks as HTML ---------------------------------------------------------------------------------------------------


INK = "#000000"
"""The colour an equation picture is drawn in, then made the text's own (`currentColor`): any one that is a colour."""


@dataclass(frozen=True)
class Maths:
    """The equations of a page as MathML (the HTML target of Typst's own maths, so what the PDF sets, a browser sets),
    and the style sheet Typst gives MathML. Built by `mathml`."""

    style: str = ""
    markup: Mapping[tuple[str, bool], str] = MappingProxyType({})
    """Each (source, display) as its `<math>` element."""


def mathml(brand: Brand, blocks: Sequence[Block]) -> Maths:
    """The equations of `blocks` as MathML, drawn once together; an equation Typst cannot export as MathML (an overline,
    a cancelled term) as the picture the PDF holds, an inline SVG in the text's colour whose accessible name is its
    source.

    Returns:
        The MathML of each, and its style sheet; empty when `blocks` hold no maths.
    """
    wanted = tuple(dict.fromkeys(found for block in blocks for found in math_in(block)))
    if not wanted:
        return Maths()
    drawn = engine.mathml(wanted, brand.font_files)
    markup = dict(zip(wanted, drawn.equations, strict=True))
    pictures = [item for item in wanted if markup[item] is None]
    svgs = engine.equations(pictures, brand.font("math").family, brand.size("body", "page"), INK, brand.font_files)
    for number, (item, svg) in enumerate(zip(pictures, svgs, strict=True)):
        root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
        width = float(re.sub(r"[^0-9.]", "", root.get("width", "0")))
        look = f"width: calc({width:g} * var(--rem)); height: auto; vertical-align: middle; max-width: 100%"
        picture = inline_svg(svg, f"m{number}-", {"style": look, "role": "img", "aria-label": item[0]})
        markup[item] = picture.replace(f'fill="{INK}"', 'fill="currentColor"')
    return Maths(drawn.style, MappingProxyType({item: text or "" for item, text in markup.items()}))


class Markup:
    """Blocks as semantic HTML. A document's top Markdown heading is `<h{first}>` and lower ones step down from it; a
    writer says how a figure and an image appear (inline SVG, or what they show in words), given the `<figcaption>`
    the block's caption makes."""

    def __init__(
        self,
        *,
        top: int,
        first: int,
        figure: Callable[[FigureBlock, str], str],
        image: Callable[[Image, str], str],
        downloads: bool = False,
        maths: Maths | None = None,
        spanning: bool = False,
        narrowing: bool = False,
    ) -> None:
        """Markup for a document whose top Markdown heading is level `top`, set as `<h{first}>`; with `downloads`, each
        table followed by a link that downloads it as CSV (`download`); with `maths` (`mathml`), equations as MathML,
        without it as their source in Typst math syntax (a text copy of a page that is drawn another way); with
        `spanning`, a figure, image, table or equation made `wide` in a box of its own (`data-wide`), which a page in
        columns spans across them; with `narrowing`, the running text of the blocks given to `blocks` (not that inside a
        note, card or column) is marked `data-prose`, which the page's style sheet sets no wider than the measure."""
        self._maths = maths or Maths()
        self._shift = first - top
        self._figure = figure
        self._image = image
        self._downloads = downloads
        self._spanning = spanning
        self._narrowing = narrowing
        self._notes: list[Footnote] = []

    def notes(self) -> str:
        """The notes of the footnotes written so far, in their order, as one list: each with a link back to its mark.

        Returns:
            The markup, empty when there are none.
        """
        if not self._notes:
            return ""
        entries = ""
        for note in sorted({note.number: note for note in self._notes}.values(), key=lambda note: note.number or 0):
            paragraphs = [_runs(paragraph.runs, self._maths, []) for paragraph in note.body]
            paragraphs[-1] += f' <a href="#fnref-{note.number}" role="doc-backlink" aria-label="Back to the text">^</a>'
            entries += f'<li id="fn-{note.number}">' + "".join(f"<p>{words}</p>" for words in paragraphs) + "</li>"
        return f'<section class="footnotes" role="doc-endnotes"><ol>{entries}</ol></section>'

    def blocks(self, blocks: Sequence[Block]) -> str:
        """`blocks` as HTML, in order; a page break only before another block, as Typst's weak one: two make one,
        and one at the end leaves no empty printed page.

        Returns:
            The markup.
        """
        return "".join(
            self._across(block)
            for block, after in zip(blocks, (*blocks[1:], None), strict=False)  # the last has no block after it
            if not isinstance(block, PageBreak) or (after is not None and not isinstance(after, PageBreak))
        )

    def _across(self, block: Block) -> str:
        """`block` as HTML, in a box of its own that spans the page's columns when it is wide."""
        spans = self._spanning and isinstance(block, Equation | FigureBlock | Image | Table) and block.wide
        if self._narrowing and isinstance(block, Text):
            return "".join(self._prose(item, narrowed=True) for item in block.content)
        return f"<div data-wide>{self.block(block)}</div>" if spans else self.block(block)

    @functools.singledispatchmethod
    def block(self, block: Block) -> str:
        """`block` as HTML; a `TypeError` for a block no writer knows."""
        raise TypeError(f"tabard cannot write {type(block).__name__} as HTML")

    @block.register
    def _(self, block: Text) -> str:
        return "".join(self._prose(item) for item in block.content)

    @block.register
    def _(self, block: Note) -> str:
        kind = f'<p class="note-kind">{block.kind.capitalize()}</p>' if block.kind == "danger" else ""
        title = "" if block.title is None else f'<p class="note-title">{_escape(block.title)}</p>'
        return f'<aside class="note" data-kind="{block.kind}">{kind}{title}{self.block(block.body)}</aside>'

    @block.register
    def _(self, block: Metric) -> str:
        return self.block(Metrics((block,)))

    @block.register
    def _(self, block: Metrics) -> str:
        tiles = "".join(
            f'<div class="metric"><p class="metric-value">{_escape(item.value)}</p>'
            f'<p class="metric-label">{_escape(item.label)}</p>'
            + ("" if item.change is None else f'<p class="metric-change">{_escape(item.change)}</p>')
            + "</div>"
            for item in block.items
        )
        return f'<div class="row metrics" style="--count: {len(block.items)}">{tiles}</div>'

    @block.register
    def _(self, block: Card) -> str:
        return f'<div class="card"><p class="card-title">{_escape(block.title)}</p>{self.block(block.body)}</div>'

    @block.register
    def _(self, block: Columns) -> str:
        items = "".join(f'<div class="column">{self.block(item)}</div>' for item in block.items)
        return f'<div class="row" style="--count: {len(block.items)}">{items}</div>'

    @block.register
    def _(self, block: Table) -> str:
        link = download(block) if self._downloads else ""
        return f'<div class="table">{_table(block, self._maths, self._notes)}{link}</div>'

    @block.register
    def _(self, block: FigureBlock) -> str:
        return self._figure(block, self._caption(block.caption))

    @block.register
    def _(self, block: Image) -> str:
        return self._image(block, self._caption(block.caption, block.markers))

    def _caption(self, caption: str | None, markers: Sequence[Marker] = ()) -> str:
        """`caption` as a `<figcaption>`, its inline maths as the page draws maths (MathML, or its source), and under
        it the legend of an image's `markers`.

        Returns:
            The element, or nothing for no caption and no markers.
        """
        if caption is None and not markers:
            return ""
        words = "" if caption is None else _runs(caption_runs(caption), self._maths, self._notes)
        entries = "".join(
            f'<li><span class="badge">{_escape(item.label)}</span><span>{_escape(item.note)}</span></li>'
            for item in markers
        )
        legend = f'<ul class="legend">{entries}</ul>' if markers else ""
        return f"<figcaption>{words}{legend}</figcaption>"

    @block.register
    def _(self, block: Equation) -> str:
        number = "" if block.tag is None else f'<span class="equation-number">{block.tag}</span>'
        # focusable: a wide equation scrolls inside its box, which a keyboard reaches only if the box takes focus
        name = "Equation" if block.tag is None else f"Equation {block.tag}"
        return (
            f'<div class="equation" role="group" tabindex="0" aria-label="{name}">'
            f"{_math(block.source, self._maths, display=True)}{number}</div>"
        )

    @block.register
    def _(self, block: PageBreak) -> str:
        # paged media only: a screen shows nothing; the stylesheet is not touched, so a page without one is as before
        return '<div class="page-break" style="break-after: page" aria-hidden="true"></div>'

    def _prose(self, item: Prose, *, narrowed: bool = False) -> str:
        """`item` as HTML; running text (`blocks.RUNNING`) of a `narrowed` item marked `data-prose`."""
        mark = " data-prose" if narrowed and isinstance(item, RUNNING) else ""
        match item:
            case Paragraph(runs, entry, column):
                words = _runs(runs, self._maths, self._notes)
                if entry is None:
                    return f"<p{mark}>{words}</p>"
                number = _runs(entry, self._maths, self._notes)
                label = f'<span class="entry-number">{number}</span>' if entry else ""
                # `[references]`: web.css sets its size and colours; a numbered entry's column sets its hang
                hang = f' style="--hang: {column:g}em"' if column else ""
                return f'<p class="entry"{hang}{mark}>{label}{words}</p>'
            case Heading(level, runs, id):
                tag = f"h{min(6, level + self._shift)}"
                inner = _runs(runs, self._maths, self._notes)
                return f"<{tag}{'' if id is None else f' id="{_escape(id)}"'}{mark}>{inner}</{tag}>"
            case ListBlock(ordered, items, start):
                tag = "ol" if ordered else "ul"
                counting = f' start="{start}"' if ordered and start != 1 else ""
                entries = "".join("<li>" + "".join(self._prose(part) for part in entry) + "</li>" for entry in items)
                return f"<{tag}{counting}{mark}>{entries}</{tag}>"
            case Quote(content):
                return f"<blockquote{mark}>" + "".join(self._prose(part) for part in content) + "</blockquote>"
            case CodeBlock(code):
                return f"<pre><code>{_escape(code)}</code></pre>"
            case Rule():
                return "<hr>"


def _table(block: Table, maths: Maths, notes: list[Footnote]) -> str:
    """`block` as a `<table>`, its caption inside it."""
    numeric = block.numeric
    caption = "" if block.caption is None else f"<caption>{_runs(caption_runs(block.caption), maths, notes)}</caption>"
    head = "".join(
        f'<th scope="col"{_number(numeric[index])}>{_escape(name)}</th>' for index, name in enumerate(block.columns)
    )
    body = "".join(
        "<tr>" + "".join(_td(cell, numeric[index], maths, notes) for index, cell in enumerate(row)) + "</tr>"
        for row in block.rows
    )
    return f"<table>{caption}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _td(cell: str, numeric: bool, maths: Maths, notes: list[Footnote]) -> str:  # noqa: FBT001  (private: a column's flag, passed as it is read)
    """A data cell: its runs, in its tone's colour (the page's property for it) and strong, when `cell` has them."""
    tone, strong = cell_look(cell)
    text = _runs(cell_runs(cell), maths, notes)
    style = "" if tone is None else f' style="color: var(--table-{tone})"'
    return f"<td{_number(numeric)}{style}>{f'<strong>{text}</strong>' if strong else text}</td>"


def data_table(data: DataTable, *, downloads: bool = False) -> str:
    """A figure's values as a table a screen reader reads and the keyboard reaches (Tab), out of sight until it has
    the focus: the way to a live chart's values without a pointer; with `downloads`, a link under it that downloads
    them as CSV (`download`).

    Returns:
        The table, as markup.
    """
    name = "Data" if data.title is None else f"Data: {data.title}"
    block = Table(
        data.columns, data.rows, None if data.title is None else Caption(data.title, (Run(data.title),))
    )  # as given
    table = _table(block, Maths(), []) + (download(block) if downloads else "")
    return f'<div class="chart-data" tabindex="0" role="region" aria-label="{_escape(name)}">{table}</div>'


def download(block: Table) -> str:
    """A quiet link that downloads `block` as CSV (`drawing.as_csv`), named for its caption: the file travels in the
    link (a `data:` address), so it needs no script and leaves the page's policy as it is; print hides it.

    Returns:
        The link, as markup.
    """
    text = as_csv(block.columns, block.rows, block.numeric)
    name = re.sub(r"\W+", "-", block.caption or "").strip("-") or "table"
    source = f"data:text/csv;charset=utf-8,{urllib.parse.quote(text)}"
    return f'<a class="download" download="{_escape(name)}.csv" href="{source}">Download CSV</a>'


def _number(numeric: bool) -> str:  # noqa: FBT001  (private: a column's flag, passed as it is read)
    return ' class="number"' if numeric else ""


def _runs(runs: Iterable[Run], maths: Maths, notes: list[Footnote]) -> str:
    return "".join(_run(run, maths, notes) for run in runs)


def _math(source: str, maths: Maths, *, display: bool) -> str:
    """`source` as MathML, or as its source text in a `<span class="math-source">` where the page draws none."""
    return maths.markup.get((source, display)) or f'<span class="math-source">{_escape(source)}</span>'


def _run(run: Run, maths: Maths, notes: list[Footnote]) -> str:
    """`run` as markup; a footnote's mark is a link to its note, which it adds to `notes`."""
    if run.footnote is not None:
        notes.append(run.footnote)
        number = run.footnote.number
        link = f'<a id="fnref-{number}" href="#fn-{number}" role="doc-noteref">{number}</a>'
        return f'<sup class="footnote-ref">{link}</sup>'
    if run.text == "\n":
        return "<br>"
    text = _math(run.text, maths, display=False) if run.math else _escape(run.text)
    if run.code:
        text = f"<code>{text}</code>"
    if run.emphasis:
        text = f"<em>{text}</em>"
    if run.strong:
        text = f"<strong>{text}</strong>"
    if run.small_caps:
        text = f'<span style="font-variant: small-caps">{text}</span>'
    if run.script:
        tag = "sup" if run.script == "super" else "sub"
        text = f"<{tag}>{text}</{tag}>"
    if run.link is not None:
        text = f'<a href="{_escape(run.link)}">{text}</a>'
    return text


def _escape(text: str) -> str:
    return html.escape(text, quote=True)
