"""Lay a document out as fixed pages in the brand, with the problems found where things landed.

The layout is Typst's, from fixed templates in this folder (`report.typ`, `deck.typ`, `blocks.typ`). The document and
the brand's resolved styles go in as data (`document.json`), never as Typst code, so no text a user writes is ever run.
Each figure is drawn for the width of the place it lands in and goes in as an SVG file.

Dependency direction: the paginate layer. It imports `blocks`, `brand`, `layouts`, `engine`, `errors` and
`problems`.
"""

import dataclasses
import functools
import itertools
import json
import posixpath
import re
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Protocol, cast

from .. import engine, markers
from ..blocks import (
    ENTRY_HANG,
    MARKERS,
    POINTS_PER_MM,
    RUNNING,
    Block,
    Card,
    CodeBlock,
    Columns,
    Equation,
    FigureBlock,
    Front,
    Heading,
    Image,
    ListBlock,
    Metric,
    Metrics,
    Note,
    PageBreak,
    Paragraph,
    Prose,
    Quote,
    Rule,
    Run,
    Slide,
    Table,
    Text,
    caption_runs,
    cell_look,
    cell_runs,
    kept,
    markdown,
    points,
    prose,
    shown,
    top_level,
    with_notes,
)
from ..brand import (
    LEVELS,
    MIN_TEXT_CONTRAST,
    SPACES,
    STYLES,
    Brand,
    ColorRole,
    as_svg,
    contrast,
    foreign_families,
    mix,
    variant,
    view_box,
)
from ..drawing import Drawing, by_font
from ..errors import InvalidError, unknown
from ..layouts import BODY, FLOW, REGULAR, TITLE, WORDED, Area, Art, Layout
from ..problems import BELOW_MINIMUM, EDGE, FOREIGN_FONT, GAP, TOO_TALL, UNCOVERED, Problem, shared, too_small

__all__ = [
    "ASCENT",
    "OVERFLOW",
    "Box",
    "Laid",
    "Layer",
    "Pages",
    "Piece",
    "Placed",
    "Region",
    "Shape",
    "Sheet",
    "Spot",
    "Voice",
    "join",
    "kit_problems",
    "lay_out",
    "lay_out_deck",
]

TEMPLATES = Path(__file__).parent
"""The folder of the Typst templates: `report.typ` (a report's pages), `deck.typ` (a deck's slides) and `blocks.typ`
(what each block looks like)."""
TEMPLATE_FILES = ("report.typ", "deck.typ", "blocks.typ")
HEADING_LABEL = "heading:"
"""What a heading's `{#id}` becomes as a label: prefixed, so it never meets the template's own (`<tabard-mark>`)."""
type _Shaped = tuple[str, str, float, int]
"""Text to measure, as `engine.measure` takes it: (text, family, size in points, weight)."""
SVG = "http://www.w3.org/2000/svg"
DISPLAY = ("display", "title", "heading", *LEVELS)
"""The type elements and heading levels set as display text in a slide's area: their lines as close as a heading's."""
FRAME_HEIGHT = re.compile(r'\bheight="[^"]*"')
FRAME_VIEW = re.compile(r'\bviewBox="[^"]*"')
"""An SVG document's height and view box, the first of each its root's (`_framed`)."""
BREAKS = re.compile(r"(?<=[/-])(?=[^\W\d_])")
"""Where Typst may break a line inside a word, such as a link: after a solidus or hyphen before a letter (UAX #14:
LB 31 allows it; LB 13 binds a solidus or hyphen to what precedes, LB 25 a digit to what precedes)."""
OVERFLOW = "content overflows its area"
"""What a problem says of content taller than its area."""
FIT_SLACK = 0.5
"""Points content may run past its area before it is a problem: more than the rounding a measured height goes through
(a figure drawn for its room comes back to within a hundredth), far less than anything that shows (half a point, beside
a 14 pt minimum slide text)."""
SPLIT_PASSES = 3
"""How many times a report is laid out again to move where its tables split: one moves a table's start to the next
page, one its last break up, and one more for a table whose two moves meet."""
ASCENT = 0.3
"""How far Typst raises a page's header into the top margin and lowers its footer into the bottom one, as a share of
the margin: `page.header-ascent` and `page.footer-descent`, Typst's defaults, which `report.typ` sets from this. The
running line in a margin has the rest of it."""
EDGE_SLACK = 0.01
"""Points within which a box's side is on the paper's edge, for a bleed: more than the rounding a box's millimetres go
through, far below a printer's dot (2400 to the inch is 0.03 pt)."""
SMALL_IMAGE_TEXT = "text below the brand's minimum size"
"""What an image's problem is called when its SVG's text, drawn at the image's size, is below the brand's minimum."""
ROOM_SLACK = 0.01
"""Points a figure that fills a room is drawn short of it: more than the rounding its height goes through on the way
(a diagram writes two decimals; Typst reads an SVG's size in single precision), far less than anything that shows (a
pixel of the finest PNG, 1200 ppi, is 0.06 pt)."""


@dataclass(frozen=True)
class Box:
    """Where something landed: its page (counted from 0) and its rectangle, in points from the page's top-left
    corner."""

    page: int
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class Placed:
    """A block as laid out, for a writer that makes it again (PowerPoint, Word): where it landed and what laying it out
    decided."""

    block: Block
    box: Box | None = None
    """Where it landed on a slide (a table's grid, a figure's or an image's picture, its caption apart; any other
    block whole); None on a report's page, which an app lays out again."""
    caption: Box | None = None
    """Where its caption landed on a slide."""
    legend: Box | None = None
    """Where an image's legend of its markers landed on a slide."""
    parts: tuple["Placed", ...] = ()
    """A row's items as laid out (the items of columns, the metrics of a `Metrics`), in order."""
    drawing: str | None = None
    """A figure: its SVG, as drawn for its place."""
    columns: tuple[float, ...] = ()
    """A table's or columns' widths of each column, in points."""
    rows: tuple[float, ...] = ()
    """A table on a slide: each row's height in points, the header's first."""
    kept: tuple[bool, ...] = ()
    """A text on a report's page: which of its items stay on the page of what follows them (`blocks.kept`)."""


@dataclass(frozen=True)
class Voice:
    """How an area of a slide sets its words."""

    role: str
    """The font role (heading, body, mono)."""
    size: float
    """The size in points."""
    color: str
    """The colour, `#RRGGBB`."""
    weight: int
    leading: float
    """The space between two lines, as a share of the size."""
    label: str
    """The colour of a metrics area's labels."""
    label_size: float
    """The size of a metrics area's labels."""


@dataclass(frozen=True)
class Shape:
    """A shape a slide draws for an area: its box, its colour (`#RRGGBB`) and its opacity."""

    box: Box
    color: str
    opacity: float = 1.0


@dataclass(frozen=True)
class Region:
    """An area of a slide as laid out."""

    name: str
    room: Box
    """The room its grid cells give its content (inside its fill's `band` space): where a placeholder for it goes."""
    placed: tuple[Placed, ...]
    """What fills it, in order: its words (the title, a text or the deck's facts) as one `Text`, each number of a
    metrics area, an image area's picture (cropped, out to the slide's edge where it bleeds), a body's items."""
    align: tuple[str, str] = ("left", "top")
    """Where its content sits across (left, center, right) and down (top, middle, bottom)."""
    fill: Shape | None = None
    """Its fill, out to the slide's edge where it bleeds."""
    rule: Shape | None = None
    """Its hairline, over its content."""
    veil: Shape | None = None
    """An image area's overlay, over its picture."""
    crop: str = "rect"
    """An image area's crop: rect, rounded or circle."""
    voice: Voice | None = None
    """How it sets its words (an area that takes the title, text, metrics or the deck's facts)."""


@dataclass(frozen=True)
class Piece:
    """A piece of art behind a slide's or a page's content, as laid out: an SVG of the kit (in the variant its ground
    needs) or a shape in a colour, at its opacity."""

    box: Box
    asset: Path | None
    shape: str | None
    color: str | None
    opacity: float


@dataclass(frozen=True)
class Layer:
    """A piece of a page layout's own art as the layout names it, for a writer that draws each mode itself (a colour
    role, an SVG by variant), placed on the paper."""

    art: Art
    box: tuple[float, float, float, float]
    """Left, top, width and height from the paper's top-left corner, in points."""


@dataclass(frozen=True)
class Laid:
    """A deck's slide as laid out: its areas, in the order drawn (one set over an image area after it), its number and
    its logo, its background and its art (the kit's and its layout's, in order)."""

    regions: tuple[Region, ...]
    number: Box | None
    logo: Box | None
    background: str
    """`#RRGGBB`."""
    art: tuple[Piece, ...]
    footer: tuple[str, Box] | None = None
    """The deck's footer line: its text and where it landed, on every slide."""


@dataclass(frozen=True)
class Spot:
    """An area of a page layout with what it shows on a report's pages: at its box (in points, its page 0), its
    content where `align` sets it (across: left, center, right; down: top, middle, bottom) in its voice. An area at an
    `edge` is in the running line in that margin, at its start (left), middle (center) or end (right); its box is the
    margin's strip beside the flow."""

    name: str
    takes: str
    """text, image, logo or report (`layouts.PAGE_KINDS` but the flow)."""
    box: Box
    align: tuple[str, str]
    voice: Voice
    color: str
    """Its text's colour as the layout names it: a role, or `#RRGGBB` (`voice` has it resolved, in one mode)."""
    ground: str
    """The colour under it, `#RRGGBB`: a filled area drawn before it, else the band of art under it, else the page's
    ground. A logo is drawn in the variant this needs."""
    text: Text | None = None
    """A text area's Markdown: what the report placed, else the layout's own."""
    lines: tuple[str | None, ...] = ()
    """A report area's facts, a line each; None: the page's number."""
    image: Image | None = None
    """An image area's image."""
    logo: str | None = None
    """A logo area's logo, by its name in the kit's `[logos]`: the one it names, else the kit's first. Each writer
    draws the file in the variant its ground needs (`Brand.logo`)."""
    edge: str | None = None
    """top or bottom: the area sits in the running line in that margin, not at a box of its own."""
    fill: str | None = None
    """The colour behind a document page's area, `#RRGGBB`; None: the page's."""
    inset: float = 0.0
    """How far in from its box a filled area's content sits, in points: `[space] band`, scaled with its layout."""
    band: int | None = None
    """The index, among the layout's own art (`Sheet.layers`), of the band it sits on (`Layout.band`); None: none."""


@dataclass(frozen=True)
class Sheet:
    """A page layout as a document's pages take it: where the flow runs (its box, in points; on a document's page,
    which has no flow, the whole paper, where nothing runs), its areas that show something, its art (the kit's own
    first, where the layout takes it: its cover art on a cover, else its page art), how its first page opens the flow
    with the title block, the page's ground and the kit's logo's corner."""

    name: str
    flow: Box
    spots: tuple[Spot, ...]
    art: tuple[Piece, ...]
    title: str | None
    """plain, band or cover: the title block the first page opens its flow with (`layouts.TITLES`); None: none."""
    ground: str
    """The page's colour, `#RRGGBB`: the paper's, `[cover]`'s on a cover, or the layout's own `background`."""
    corner: str
    """Where the kit's first logo sits on these pages (`[page] logo`): a layout in the kit's margins (a flow without a
    box) with no logo area of its own takes the kit's corner; none on any other."""
    kit_art: bool = True
    """Whether the layout takes the kit's own art (`Sheet.art` has it first), else `kit-art = false`."""
    layers: tuple[Layer, ...] = ()
    """The layout's own `[[art]]` (not the kit's), as it names it: `art` has it in the sheet's one mode."""
    measured: bool = False
    """Whether the flow runs in the kit's margins (a flow without a `box`), where running text is narrowed to the
    kit's measure (`running_inset`); a flow with a box of its own is the layout author's choice, as wide as its box."""


@dataclass(frozen=True)
class Pages:
    """A document laid out as fixed pages: the compiled document to export, and the problems found."""

    document: engine.Typeset
    problems: tuple[Problem, ...]
    paper: tuple[float, float]
    """Each page's width and height, in points."""
    slides: tuple[tuple[int, ...], ...] = ()
    """A deck's slides, each as its pages counted from 0: laid out whole, the pages it takes (one when it fits); laid
    out in layers, its ground and then one page per piece."""
    scripts: tuple[str, ...] = ()
    """The scripts the figures drawn on the pages ask an HTML page to run (`Drawing.scripts`), each once."""
    placed: tuple[Placed, ...] = ()
    """A report's blocks as laid out, in order."""
    laid: tuple[Laid, ...] = ()
    """A deck's slides as laid out whole, in order, with where everything on them landed."""
    summary: int = 0
    """How many of a report's first blocks are its summary, which ends its page after a cover."""
    sheets: tuple[Sheet, ...] = ()
    """A document's page layouts: a report's first page's and its later pages' (the same one when it names no other),
    a document's one per page."""
    title: float = 0.0
    """How tall a report's title block sets its title, cap height to its last baseline, in points (0 without one)."""
    columns: int = 1
    """How many columns a report's content runs in, under its title block and summary."""
    gutter: float = 0.0
    """The space between those columns, in points."""


def kit_problems(brand: Brand, mode: str | None, files: Sequence[Path]) -> list[Problem]:
    """The problems of the kit itself (`Brand.lint`) that a save of `files` in `mode` shows: those of its colours in
    that mode, else of the light mode, and of every mode the kit has where `mode` is not given and an HTML file, which
    carries them all, is among `files`. A document says them once, however many pages it has.

    Returns:
        The problems, an empty list when the kit has none.
    """
    every = mode is None and any(file.suffix.lower() == ".html" for file in files)
    return list(brand.lint(mode=None if every else mode or "light"))


def lay_out(
    front: Front,
    blocks: Sequence[Block],
    brand: Brand,
    mode: str,
    *,
    summary: int = 0,
    sheets: Sequence[tuple[Layout, Mapping[str, Text | Image]]],
    paper: tuple[float, float],
    safe: float,
    inset: bool = False,
    bleed: float = 0.0,
    guide: bool = False,
    columns: int = 1,
) -> Pages:
    """Lay out a document in `brand`'s `mode` on `paper` (its width and height in millimetres), each page in one of
    its `sheets`, a page layout and what fills its areas by name (the areas also show the document's facts and the
    kit's logo). A report's sheets are its first page's and its later pages' layouts, each with a flow: `blocks` run in
    order in it, after the title block showing `front` where the first layout opens with one; the first `summary` of
    them are its summary, the rest starting on the next page after a cover, under it otherwise. A document's sheets,
    without a flow, are its pages, one each, and it has no blocks. With a `bleed` (millimetres), each page is that
    much larger on every side, and its ground, its art and its image areas that reach the paper's edge run out to the
    bleed's. A report in `columns` columns (a gutter of `[page] gutter` between them) runs its blocks in them, each
    `wide` block across all; its title block and summary span the page.

    `safe` is how far in from the paper's edge (millimetres) text and logos stay: one nearer is a problem. With `inset`,
    the title band, which runs across the paper, stops at that edge instead; with `guide`, a line is drawn at it on
    every page.

    Returns:
        The pages and the problems found: a summary that runs over its page, Typst's warnings, each figure's own
        problems, a table wider than its place, text in an SVG image scaled below the brand's minimum, an area's
        content taller than the area, text or a logo nearer the paper's edge than `safe`, each naming its page.

    Raises:
        InvalidError: a link to `#id` names no heading, or two headings share an id.
    """
    build = _Build(brand, mode, "page", _headings(blocks))
    margin = bleed * POINTS_PER_MM
    trim = (paper[0] * POINTS_PER_MM, paper[1] * POINTS_PER_MM)
    size = (trim[0] + 2 * margin, trim[1] + 2 * margin)
    drawn = [_sheet(layout, build, front, filled, paper) for layout, filled in sheets]
    laid = tuple(sheet for sheet, _ in drawn)
    content, foot = laid[0].flow.width, laid[0].flow.y + laid[0].flow.height + margin
    gutter = brand.page.gutter * POINTS_PER_MM
    column = (content - (columns - 1) * gutter) / columns
    # what spans the columns: the summary, and each block made `wide`
    wide = [
        index < summary or (isinstance(block, Equation | FigureBlock | Image | Table) and block.wide)
        for index, block in enumerate(blocks)
    ]
    laid_blocks = [_block(block, build, content if span else column) for block, span in zip(blocks, wide, strict=True)]
    for entry, span, block in zip(laid_blocks, wide, blocks, strict=True):
        entry["wide"] = span
        if isinstance(block, Text) and measure_applies(laid[0], columns):
            _narrow(entry, block, running_inset(brand, content))
    for index, block in enumerate(blocks):  # each paragraph leading into what follows, not across the summary's end
        if isinstance(block, Text):
            after = blocks[index + 1] if index + 1 < len(blocks) and index + 1 != summary else None
            laid_blocks[index]["keep"] = kept(block, after)
    data = {
        "brand": _brand(build, size),
        "front": {**asdict(front), "byline": front.byline},
        "sheets": [_bled(_sheet_data(sheet, art, build), trim, margin) for sheet, art in drawn],
        "blocks": laid_blocks,
        "summary": summary,
        "ascent": ASCENT,
        "columns": columns,
        "gutter": gutter,
        # a document's pages, one per sheet; a report's run on as its flow needs
        "pages": 0 if sheets[0][0].flows else len(sheets),
        # where an edge-to-edge band stops, and the safe edge's line: in points, the bleed's page
        "inset": margin + safe * POINTS_PER_MM if inset else 0.0,
        "guide": _guide(brand, mode, trim, margin, safe * POINTS_PER_MM) if guide else None,
    }
    document = _typeset(build, "report.typ", data)
    split_rows = brand.style("table", mode, build.medium).split_rows
    gap = brand.space("gap", build.medium) * POINTS_PER_MM
    foot -= gap
    whole = laid[-1].flow.height - gap  # the most a later page's flow holds: a figure taller is drawn to fit it
    for _ in range(SPLIT_PASSES):
        laid_out = cast(list[dict[str, Any]], data["blocks"])
        split = _split_tables(document, laid_out, split_rows)
        flowed = _flow_tables(document, laid_out, foot, _empty(document, brand.page.empty, whole, gap))
        if not (_shrink_figures(document, build, foot, whole) or split or flowed):
            break
        build.files["document.json"] = json.dumps(data, ensure_ascii=False).encode()
        document = engine.typeset("report.typ", build.files, brand.font_files)
    marks = cast(list[tuple[int, int]], document.query("query(<tabard-mark>).map(m => (m.value, m.location().page()))"))
    pages = dict(marks)
    problems = [
        Problem(problem.what, f"page {pages[mark]}, {problem.where}", problem.why) for mark, problem in build.problems
    ]
    texts = [("title block", text) for text in (front.title, front.subtitle, front.author, front.date) if text]
    texts += [(f"block {n}", text) for n, block in enumerate(blocks, start=1) for text in shown(block)]
    texts += [
        (f"area {spot.name!r}", text)
        for sheet in laid
        for spot in sheet.spots
        if spot.text is not None
        for text in shown(spot.text)
    ]
    # a block on the page's own flow (not in a `columns` block) that spans the columns, or is alone in one, has the text
    across = {entry["mark"] for entry in laid_blocks if entry["kind"] == "equation" and (entry["wide"] or columns == 1)}
    problems += [
        Problem(
            f"equation wider than {'the text' if found['mark'] in across else 'its column'}",
            f"page {pages[found['mark']]}, {build.names[found['mark']]}",
            f"needs {found['need']:.0f} pt with its number, has {found['have']:.0f} pt: break it at a `\\`",
        )
        for found in cast(list[dict[str, Any]], document.query("query(<tabard-wide-maths>).map(m => m.value)"))
        if found["need"] > found["have"] + FIT_SLACK
    ]
    kinds = ("figure", "image", "table", "equation")  # the blocks that can span the columns, and so float
    spans = {entry["mark"] for entry in laid_blocks if entry["kind"] in kinds and columns > 1 and entry["wide"]}
    problems += [
        Problem(
            TOO_TALL,
            f"page {pages[found['mark']]}, {build.names[found['mark']]}",
            f"{found['height']:.0f} pt, a page holds {whole:.0f} pt: "
            + (
                "leave out `wide=True` to run it in the columns"
                if found["mark"] in spans
                else "make it shorter, or leave out `place` to set it in the text"
            ),
        )
        for found in cast(list[dict[str, Any]], document.query("query(<tabard-span>).map(m => m.value)"))
        if found["height"] > whole + FIT_SLACK
    ]
    problems += _uncovered(texts, brand)
    problems += _gaps(document, build, foot, whole, _empty(document, brand.page.empty, whole, gap))
    problems += _unsafe(laid, trim, safe * POINTS_PER_MM, flows=sheets[0][0].flows)
    problems += _unprintable(laid, brand, flows=sheets[0][0].flows)
    over = cast(list[dict[str, Any]], document.query("query(<tabard-area>).map(m => m.value)"))
    problems += [
        Problem(
            OVERFLOW,
            f"page {mark['page']}, area {mark['area']!r}",
            f"needs {mark['need']:.0f} pt, has {mark['have']:.0f} pt",
        )
        for mark in over
        if mark["need"] > mark["have"] + FIT_SLACK
    ]
    # the summary's first and last page: the marks before its first block and after its last
    ends = cast(list[int], document.query("query(<tabard-summary>).map(m => m.location().page())"))
    if ends and ends[0] != ends[-1]:
        problems.append(
            Problem("the summary runs over its page", "summary", f"pages {ends[0]} to {ends[-1]}; it is one page")
        )
    placed = tuple(_placed(block, _Found(build)) for block in cast(list[dict[str, Any]], data["blocks"]))
    titles = cast(list[float], document.query("query(<tabard-title>).map(m => m.value)"))
    return Pages(
        document,
        (*problems, *_warnings(document)),
        size,
        scripts=tuple(build.scripts),
        placed=placed,
        summary=summary,
        sheets=laid,
        title=titles[0] if titles else 0.0,
        columns=columns,
        gutter=gutter,
    )


def _guide(brand: Brand, mode: str, trim: tuple[float, float], bleed: float, safe: float) -> dict[str, object]:
    """The line drawn at the safe edge (`safe` points in from the trim, `bleed` points inside the page's edge).

    Returns:
        The line as the template reads it: its box on the bleed's page, in points, and its colour.
    """
    return {
        "box": [bleed + safe, bleed + safe, trim[0] - 2 * safe, trim[1] - 2 * safe],
        "color": brand.color(cast(ColorRole, brand.print.guide), mode),
    }


def _unsafe(laid: Sequence[Sheet], trim: tuple[float, float], safe: float, *, flows: bool) -> list[Problem]:
    """The text and logos nearer the paper's edge than `safe` (points): each area of a page at a box of its own, and,
    on a report's layouts (`flows`), the margins its flow runs in, where its running lines and corner logo sit. A
    picture or a ground may run to the edge on purpose.

    Returns:
        A problem for each, naming its page (a document's) or layout (a report's) and area.
    """
    found = []
    for number, sheet in enumerate({one.name: one for one in laid}.values() if flows else laid, start=1):
        page = f"layout {sheet.name!r}" if flows else f"page {number}"
        flow = sheet.flow
        near = min(flow.x, flow.y, trim[0] - flow.x - flow.width, trim[1] - flow.y - flow.height)
        if flows and near < safe - EDGE_SLACK:
            found.append(_nearer(f"{page}, its margins", near, safe))
        for spot in sheet.spots:
            if spot.edge is not None or not (spot.text or spot.lines or spot.logo):
                continue
            box = spot.box  # a filled area's text sits its inset in
            near = min(
                box.x + spot.inset,
                box.y + spot.inset,
                trim[0] - box.x - box.width + spot.inset,
                trim[1] - box.y - box.height + spot.inset,
            )
            if near < safe - EDGE_SLACK:
                found.append(_nearer(f"{page}, area {spot.name!r}", near, safe))
    return found


def _unprintable(laid: Sequence[Sheet], brand: Brand, *, flows: bool) -> list[Problem]:
    """What a page layout sets against the kit's print rules (`[print]`): an area's text smaller than `minimum`, and
    pure white or black, where the kit avoids it, as the paper, an area's text or fill, or a shape of art.

    Returns:
        A problem for each, naming its page (a document's) or layout (a report's) and what.
    """
    rules = brand.print
    avoided = {"#FFFFFF": "white"} if rules.avoid_white else {}
    avoided |= {"#000000": "black"} if rules.avoid_black else {}
    found = []
    for number, sheet in enumerate({one.name: one for one in laid}.values() if flows else laid, start=1):
        page = f"layout {sheet.name!r}" if flows else f"page {number}"
        texts = [spot for spot in sheet.spots if spot.text or spot.lines]
        found += [
            Problem(
                "text is smaller than the print minimum",
                f"{page}, area {spot.name!r}",
                f"{spot.voice.size:.1f} pt; [print] minimum is {rules.minimum:g} pt: give the area a larger size",
            )
            for spot in texts
            if spot.voice.size < rules.minimum - FIT_SLACK
        ]
        colors = [
            ("its paper", sheet.ground),
            *((f"area {spot.name!r}'s text", spot.voice.color) for spot in texts),
            *((f"area {spot.name!r}'s fill", spot.fill) for spot in sheet.spots if spot.fill is not None),
            *((f"art {index}", piece.color) for index, piece in enumerate(sheet.art) if piece.color is not None),
        ]
        found += [
            Problem(
                f"pure {avoided[color.upper()]} on a page to print",
                f"{page}, {what}",
                f"{color.upper()}; [print] avoid-{avoided[color.upper()]} is set: use a colour role that is not it",
            )
            for what, color in colors
            if color.upper() in avoided
        ]
    return found


def _nearer(where: str, near: float, safe: float) -> Problem:
    return Problem(
        "text is inside the safe edge",
        where,
        f"{near / POINTS_PER_MM:.1f} mm from the paper's edge; keep {safe / POINTS_PER_MM:g} mm clear of it",
    )


def _holds(outer: Box, inner: Box) -> bool:
    """Whether `outer` holds all of `inner`."""
    return (
        outer.x <= inner.x
        and outer.y <= inner.y
        and inner.x + inner.width <= outer.x + outer.width
        and inner.y + inner.height <= outer.y + outer.height
    )


def measure_applies(sheet: Sheet, columns: int) -> bool:
    """Whether the kit's measure narrows the running text of a report in `columns` columns whose first page is `sheet`:
    in one column, in the kit's margins (a flow without a `box`, `Sheet.measured`). A flow with a box of its own is the
    layout author's choice; in several columns the column is the measure, and the summary above them, a journal's
    abstract, has the page's whole width.

    Returns:
        Whether it does.
    """
    return sheet.measured and columns == 1


def running_inset(brand: Brand, width: float) -> float:
    """How far in from each side of a text `width` points wide running text is set where the measure applies
    (`measure_applies`), so that its lines are no wider than the brand's measure (`Brand.measure_width`): half of what
    the text's width has over it, none where it has less. Running text is `blocks.RUNNING`; every other block keeps
    `width`.

    Returns:
        The distance in points.
    """
    return max(0.0, (width - brand.measure_width() * POINTS_PER_MM) / 2)


def _narrow(entry: dict[str, Any], text: Text, side: float) -> None:
    """Set `entry`, the data of the report's `text`, so that its running text is `side` points in from each side."""
    for item, data in zip(text.content, cast(list[dict[str, Any]], entry["content"]), strict=True):
        data["inset"] = side if isinstance(item, RUNNING) else 0.0


def _sheet(
    layout: Layout, build: "_Build", front: Front, filled: Mapping[str, Text | Image], paper: tuple[float, float]
) -> tuple[Sheet, list[dict[str, object]]]:
    """`layout` on `paper` (in millimetres): its flow's box, each area that shows something with what it shows (what
    `filled` gives it, else its own text; the document's facts; the kit's logo, where it has one), its art (the kit's
    first, where it takes it: its cover art on a cover, else its page art), its ground and the kit's logo's corner. A
    layout drawn for another paper is scaled to this one, its boxes and its text (`Layout.scale`; text never below the
    brand's minimum).

    Returns:
        The sheet, and its art as the template draws it.
    """
    brand, mode = build.brand, build.mode
    text = brand.style("text", mode, build.medium)
    cover = layout.title == "cover"
    ground = brand.style("cover", mode).background if cover else _color(layout.background, brand, mode)
    facts = {"title": front.title, "subtitle": front.subtitle, "author": front.author, "date": front.date}
    margin, scale = brand.space("margin", build.medium), layout.scale(paper)
    flowing = next((one for one in layout.areas.values() if one.takes == FLOW), None)
    whole = (0.0, 0.0, *paper)  # a document's page: no flow runs anywhere on it
    flow = Box(0, *(side * POINTS_PER_MM for side in (whole if flowing is None else flowing.on(paper, margin))))
    foot = flow.y + flow.height
    strips = {  # the margins' strips beside the flow, where an area at an edge sits (a page with a flow has edges)
        "top": Box(0, flow.x, 0, flow.width, flow.y),
        "bottom": Box(0, flow.x, foot, flow.width, paper[1] * POINTS_PER_MM - foot),
    }
    spots: list[Spot] = []
    for area in layout.areas.values():
        if area.takes == FLOW:
            continue
        on = area.on(paper, margin, scale)
        box = strips[area.edge] if area.edge else Box(0, *(side * POINTS_PER_MM for side in on))
        # text grows and shrinks with its paper, never below the brand's smallest
        base = brand.size(area.size, build.medium) if area.points is None else area.points
        size = max(base * scale, brand.size("minimum", build.medium))
        leading = text.heading_line_spacing if area.font == "heading" else text.line_spacing  # a headline's lines close
        voice = Voice(
            area.font, size, _color(area.color, brand, mode), area.weight, leading,
            _color(area.color, brand, mode), size,
        )  # fmt: skip
        align = (
            next((side for side in ("left", "right") if side in area.align), "center"),
            next((side for side in ("top", "bottom") if side in area.align), "middle"),
        )
        fill = None if area.fill is None else _color(area.fill, brand, mode)
        inset = 0.0 if fill is None else brand.space("band", build.medium) * POINTS_PER_MM * scale
        under = ground  # what the area sits on: the page, a band of art over it, a filled area drawn before it
        band = layout.band(area, paper, margin)
        if band is not None:
            under = mix(under, _color(cast(str, band[1].color), brand, mode), band[1].opacity)
        under = next((one.fill for one in reversed(spots) if one.fill is not None and _holds(one.box, box)), under)
        spot = Spot(
            area.name, area.takes, box, align, voice, area.color, under,
            edge=area.edge, fill=fill, inset=inset, band=None if band is None else band[0],
        )  # fmt: skip
        given = filled.get(area.name)
        if area.takes == "text" and (given is not None or area.text is not None):
            shown_text = cast(Text, given) if given is not None else markdown(cast(str, area.text))
            spots.append(replace(spot, text=shown_text if area.lines is None else _lines(shown_text, area.lines)))
        elif area.takes == "image" and given is not None:
            spots.append(replace(spot, image=cast(Image, given)))
        elif area.takes == "logo" and brand.logos:
            spots.append(replace(spot, logo=brand.logos[0] if area.logo is None else area.logo))
        elif area.takes == "report":
            # the page's number, and each fact the report gives (a report without an author shows none)
            named = [fact for fact in area.show if fact == "page" or facts[fact]]
            lines = tuple(None if fact == "page" else facts[fact] for fact in named)
            if lines:
                spots.append(replace(spot, lines=lines))
    pieces = (*((brand.art["cover" if cover else "page"]) if layout.kit_art else ()), *layout.art)
    art = [_art(piece, build, ground, _points(piece, paper, scale)) for piece in pieces]
    # the kit's corner logo on its own pages: a layout in its margins with no logo area to place one
    own = flowing is not None and flowing.box is None and not any(one.takes == "logo" for one in layout.areas.values())
    corner = brand.page.logo if own else "none"
    return (
        Sheet(
            layout.name,
            flow,
            tuple(spots),
            tuple(_piece(data, 0, brand) for data in art),
            title=layout.title,
            ground=ground,
            corner=corner,
            kit_art=layout.kit_art,
            layers=tuple(Layer(piece, _points(piece, paper, scale)) for piece in layout.art),
            measured=flowing is not None and flowing.box is None,
        ),
        art,
    )


def _points(piece: Art, paper: tuple[float, float], scale: float) -> tuple[float, float, float, float]:
    """`piece`'s box on `paper` (millimetres), in points: left, top, width and height."""
    left, top, width, height = piece.on(paper, scale)
    return left * POINTS_PER_MM, top * POINTS_PER_MM, width * POINTS_PER_MM, height * POINTS_PER_MM


def _bled(sheet: dict[str, Any], paper: tuple[float, float], bleed: float) -> dict[str, Any]:
    """`sheet` as the template draws it (`_sheet_data`) on a page `bleed` points larger on every side than `paper`
    (points): every box moved in by the bleed; its art and its image areas that reach an edge of the paper run out to
    the bleed's edge there, so a trim a little off shows no paper.

    Returns:
        The sheet's data on the larger page; `sheet` itself without a bleed.
    """
    if not bleed:
        return sheet

    def moved(box: list[float], *, out: bool = False) -> list[float]:
        left, top, right, bottom = box[0], box[1], box[0] + box[2], box[1] + box[3]
        if out:
            left, top = (min(side, -bleed) if side <= EDGE_SLACK else side for side in (left, top))
            right, bottom = (
                max(side, edge + bleed) if side >= edge - EDGE_SLACK else side
                for side, edge in ((right, paper[0]), (bottom, paper[1]))
            )
        return [left + bleed, top + bleed, right - left, bottom - top]

    return sheet | {
        "flow": moved(sheet["flow"]),
        "areas": [
            area | {"box": moved(area["box"], out=area["takes"] == "image" or area["fill"] is not None)}
            for area in sheet["areas"]
        ],
        "edges": [area | {"box": moved(area["box"])} for area in sheet["edges"]],
        "art": [piece | {"box": moved(piece["box"], out=True)} for piece in sheet["art"]],
    }


def _lines(text: Text, count: int) -> Text:
    """The first `count` lines of `text`'s paragraphs: each paragraph a line, each break in one another.

    Returns:
        The lines, a paragraph each.
    """
    found: list[list[Run]] = []
    for item in text.content:
        if isinstance(item, Paragraph):
            found.append([])
            for run in item.runs:
                if run.text == "\n":
                    found.append([])
                else:
                    found[-1].append(run)
    return Text(tuple(Paragraph(tuple(line)) for line in found[:count]))


def _sheet_data(sheet: Sheet, art: list[dict[str, object]], build: "_Build") -> dict[str, object]:
    """`sheet` as the template draws it: its flow's box, its areas at boxes and those at an edge (their boxes in
    points, their voice, what they show), its `art`, the title block it opens with, its ground, and the kit's logo in
    its corner (the file in the variant the ground needs).

    Returns:
        The sheet's data.
    """
    spots = []
    for spot in sheet.spots:
        voice = spot.voice
        data: dict[str, object] = {
            "name": spot.name,
            "takes": spot.takes,
            "edge": spot.edge,
            "box": [spot.box.x, spot.box.y, spot.box.width, spot.box.height],
            # at an edge: the margin's strip less the share Typst keeps between its line and the paper's edge
            "have": spot.box.height * (1 - ASCENT),
            "h": spot.align[0],
            "v": spot.align[1],
            "font": build.brand.font(voice.role).family,
            "size": voice.size,
            "color": voice.color,
            "weight": voice.weight,
            "leading": voice.leading,
            "fill": spot.fill,
            "inset": spot.inset,
        }
        if spot.text is not None:
            data["content"] = _block(spot.text, build, spot.box.width)
        if spot.image is not None:
            mark, _ = build.mark("image", None)
            placed = _place_image(spot.image, build, spot.box.width, mark, f"area {spot.name!r}", spot.box.height)
            data |= {"file": placed["file"], "mark": mark}
        if spot.logo is not None:
            data["file"] = _logo(build, build.brand.logo(spot.logo, variant(spot.ground)))
        if spot.takes == "report":
            data["lines"] = list(spot.lines)
        spots.append(data)
    flow = sheet.flow
    brand = build.brand
    return {
        "flow": [flow.x, flow.y, flow.width, flow.height],
        "areas": [spot for spot in spots if spot["edge"] is None],
        "edges": [spot for spot in spots if spot["edge"] is not None],
        "art": art,
        "title": sheet.title,
        "ground": sheet.ground,
        "corner": sheet.corner,
        "logo": None if sheet.corner == "none" else _logo(build, brand.logo(brand.logos[0], variant(sheet.ground))),
    }


def lay_out_deck(
    front: Front, slides: Sequence[Slide], brand: Brand, mode: str, paper: tuple[float, float], *, layered: bool = False
) -> Pages:
    """Lay out a deck: one page of `paper` (its width and height in points) per slide, each in its layout, in
    `brand`'s `mode`, set on the slide medium.

    Laid out `layered`, each slide is its ground (the background, its art, its number, the logo) and then one page per
    piece (each area in its layout's order, a body an item at a time), every other piece hidden in its place: the same
    slide, in parts an HTML slideshow can bring in one by one. Whether content fits is checked only when the deck is
    laid out whole.

    Returns:
        The pages, where each slide landed, and the problems found: content that overflows its area or its slide, text
        over a shape it does not read on, Typst's warnings, each figure's own problems, a table wider than its place,
        text in an SVG image scaled below the brand's minimum, each naming its slide.

    Raises:
        InvalidError: a link to `#id` names no heading, or two headings share an id.
    """
    headings = _headings([block for entry in slides for block in entry.blocks])
    build = _Build(brand, mode, "slide", headings, labels=not layered, boxes=not layered, frames=layered)
    names = [f"slide {number} {entry.title!r}" for number, entry in enumerate(slides, start=1)]
    footer = front.footer or brand.style("running", mode, "slide").footer or None
    rooms = _rooms(build, front, slides, paper, footer)
    stacked = _stacked(slides, build, paper, rooms)
    if stacked != slides:
        slides, rooms = stacked, _rooms(build, front, stacked, paper, footer)
    build.pictures = _pictures(build, front, slides, paper, rooms, footer)
    entries = []
    for number, (entry, name) in enumerate(zip(slides, names, strict=True), start=1):
        build.place = name
        entries.append(_slide(entry, number, build, paper, rooms.get(number), footer=footer))
    data = {
        "brand": _brand(build, paper),
        "front": asdict(front),
        "slides": entries,
        "layered": layered,
        "rooms": False,
    }
    document = _typeset(build, "deck.typ", data)
    problems = [
        Problem(problem.what, f"{build.places[mark]}, {problem.where}", problem.why) for mark, problem in build.problems
    ]
    starts = cast(
        list[tuple[int, int, int]],
        document.query("query(<tabard-slide>).map(m => (m.value.slide, m.value.layer, m.location().page()))"),
    )
    if layered:
        layers: dict[int, list[int]] = {}
        for number, _, page in sorted(starts):
            layers.setdefault(number, []).append(page - 1)
        pieces = tuple(tuple(layers[n]) for n in sorted(layers))
        return Pages(document, (*problems, *_warnings(document)), paper, pieces, tuple(build.scripts))
    ends = dict(
        cast(list[tuple[int, int]], document.query("query(<tabard-end>).map(m => (m.value, m.location().page()))"))
    )
    first = {number: page for number, _, page in starts}
    areas = cast(list[dict[str, Any]], document.query("query(<tabard-area>).map(m => m.value)"))
    problems += [
        Problem(
            OVERFLOW,
            f"{names[found['slide'] - 1]}, area {found['area']}",
            f"needs {found['need']:.0f} pt, has {found['have']:.0f} pt",
        )
        for found in areas
        if found["fills"] and found["need"] > found["have"] + FIT_SLACK
    ]
    problems += [
        Problem(
            "a number is wider than its column",
            f"{names[found['slide'] - 1]}, area {found['area']}",
            f"{found['value']!r} needs {found['need']:.0f} pt, has {found['have']:.0f} pt",
        )
        for found in cast(list[dict[str, Any]], document.query("query(<tabard-wide>).map(m => m.value)"))
        if found["need"] > found["have"] + FIT_SLACK
    ]
    problems += _over_shapes(areas, slides, names, brand, mode, paper)
    found = _Found(build, document)
    marked = {(area["slide"], area["area"]): area for area in areas}
    laid = tuple(_laid(entry, marked, found) for entry in entries)
    problems += _under_kit_art(laid, slides, names, brand, paper)
    problems += _footer_clashes(laid, names, paper)
    problems += _uncovered(
        [
            (name, text)
            for entry, name in zip(slides, names, strict=True)
            for text in (entry.title, *(text for block in entry.blocks for text in shown(block)))
        ],
        brand,
    )
    for number in sorted(first):
        if ends[number] > first[number]:
            problems.append(Problem("content overflows the slide", names[number - 1], "runs onto another page"))
    spans = tuple(tuple(range(first[n] - 1, ends[n])) for n in sorted(first))
    return Pages(document, (*problems, *_warnings(document)), paper, spans, tuple(build.scripts), laid=laid)


# --- where everything landed ------------------------------------------------------------------------------------------


class _Found:
    """What a document laid out with boxes says about where its blocks landed (the templates' `tabard-box`,
    `tabard-row` and `tabard-chrome` marks); nothing for a document laid out without (`_Build.boxes`)."""

    def __init__(self, build: "_Build", document: engine.Typeset | None = None) -> None:
        """Read the marks of `document`, laid out from `build`."""
        self.build = build
        self.boxes: dict[tuple[int, str], Box] = {}
        self.rows: dict[int, dict[int, tuple[int, float]]] = {}
        """Where each row of each table starts: the page (counted from 0) and the top of its first cell's text."""
        self.chrome: dict[tuple[int, str], Box] = {}
        if document is None or not build.boxes:
            return
        for mark in cast(list[dict[str, Any]], document.query("query(<tabard-box>).map(m => m.value)")):
            self.boxes[mark["box"], mark["part"]] = _box(mark)
        # content that runs onto more pages draws the slide's number on each, a table's header on each: the first counts
        for mark in cast(list[dict[str, Any]], document.query("query(<tabard-chrome>).map(m => m.value)")):
            self.chrome.setdefault((mark["slide"], mark["part"]), _box(mark))
        rows = cast(
            list[tuple[dict[str, int], int, float]],
            document.query(
                "query(<tabard-row>).map(m => (m.value, m.location().page(), m.location().position().y.pt()))"
            ),
        )
        for mark, page, y in rows:
            self.rows.setdefault(mark["box"], {}).setdefault(mark["row"], (page - 1, y))


def _box(mark: Mapping[str, Any]) -> Box:
    """The box a template's mark gives (its page counted from 1)."""
    return Box(mark["page"] - 1, mark["x"], mark["y"], mark["width"], mark["height"])


def _placed(data: Mapping[str, Any], found: _Found) -> Placed:
    """The block laid out as `data` (its `box` number names it), where it landed and what laying it out decided.

    Returns:
        The block as placed.
    """
    number = data["box"]
    block = found.build.blocks[number]
    grid = found.boxes.get((number, "block"))
    rows: tuple[float, ...] = ()
    if isinstance(block, Table) and grid is not None:
        # each row starts at its first cell's text, a cell's inset below its top; the last ends with the grid. A row
        # whose next starts on another page (a table run past its slide) has no height Typst gives: 0, as tall as its
        # cells
        inset = found.build.brand.space("cell", found.build.medium) * POINTS_PER_MM
        starts = found.rows[number]
        tops = [(page, y - inset) for page, y in (starts[row] for row in range(len(starts)))]
        tops.append((grid.page, grid.y + grid.height))
        rows = tuple(
            below - above if page == next_page else 0.0
            for (page, above), (next_page, below) in itertools.pairwise(tops)
        )
    return Placed(
        block,
        grid,
        found.boxes.get((number, "caption")),
        found.boxes.get((number, "legend")),
        parts=tuple(_placed(item, found) for item in data["items"]) if data.get("kind") in ROWS else (),
        drawing=found.build.svgs.get(number),
        columns=tuple(data.get("widths", ())),
        rows=rows,
        kept=tuple(data.get("keep", ())),
    )


ROWS = ("columns", "metrics")
"""The kinds of block that set items side by side, each placed on its own."""


def _laid(entry: Mapping[str, Any], marked: Mapping[tuple[int, str], Mapping[str, Any]], found: _Found) -> Laid:
    """The slide laid out as `entry`: each area where it landed (`marked`: the template's `tabard-area` marks by slide
    and area), its number and its logo.

    Returns:
        The slide as laid out.
    """
    brand, number = found.build.brand, entry["number"]
    pad, rule = (brand.space(name, "slide") * POINTS_PER_MM for name in ("band", "rule"))
    regions = []
    for data in _drawn(entry["areas"]):
        align = (data["h"], data["v"])
        if data["takes"] == "image":
            picture = found.boxes[data["box"], "block"]
            image = Placed(found.build.blocks[data["box"]], picture)
            veil = None if data["overlay"] is None else Shape(picture, data["overlay"], data["opacity"])
            regions.append(Region(data["name"], picture, (image,), align, veil=veil, crop=data["crop"]))
            continue
        mark = marked[number, data["name"]]
        page, x, y, top, width = mark["page"] - 1, mark["x"], mark["y"], mark["top"], mark["width"]
        height = mark["have"] if mark["fills"] else mark["need"]
        fill = None
        if data["fill"] is not None:
            left, above, right, below = data["bleed"]
            box = Box(
                page,
                x - pad - left,
                top - pad - above,
                width + 2 * pad + left + right,
                height + 2 * pad + above + below,
            )
            fill = Shape(box, data["fill"])
        line = None
        if data["rule"] is not None:
            length = data["rule_length"] * width
            line = Shape(Box(page, x + (width - length) * SIDES[data["h"]], y - rule / 2, length, rule), data["rule"])
        if data["takes"] == BODY:
            placed = tuple(_placed(item["block"], found) for item in data["items"])
        elif data["takes"] == "metrics":
            placed = tuple(_placed(item, found) for item in data["content"]["items"])
        else:
            placed = (Placed(found.build.blocks[data["box"]], found.boxes[data["box"], "block"]),)
        voice = None
        if data["takes"] in WORDED or data["takes"] == BODY:
            keys = ("role", "size", "color", "weight", "leading", "label", "label_size")
            voice = Voice(*(data[key] for key in keys))
        regions.append(Region(data["name"], Box(page, x, top, width, height), placed, align, fill, line, voice=voice))
    first = min(region.room.page for region in regions)
    where = found.chrome.get((number, "footer"))
    return Laid(
        tuple(regions),
        found.chrome.get((number, "number")),
        found.chrome.get((number, "logo")),
        entry["layout"]["background"],
        tuple(_piece(art, first, brand) for art in entry["layout"]["art"]),
        footer=None if where is None else (entry["footer"], where),
    )


def _piece(data: Mapping[str, Any], page: int, brand: Brand) -> Piece:
    """The piece of art the template drew from `data` (`_art`) on `page`."""
    asset = None if data["asset"] is None else brand.folder / data["asset"]
    return Piece(Box(page, *data["box"]), asset, data["shape"], data["color"], data["opacity"])


SIDES = MappingProxyType({"left": 0.0, "center": 0.5, "right": 1.0})
"""Where content aligned to each side sits in the room across its area: its share of what the content leaves."""


def _drawn(areas: Iterable[Mapping[str, Any]]) -> Iterator[Mapping[str, Any]]:
    """Each area's data in the order drawn: those set over an image area after it."""
    for data in areas:
        yield data
        yield from data["over"]


@functools.cache
def _template(name: str) -> bytes:
    return (TEMPLATES / name).read_bytes()


class _Resizable(Protocol):
    """A block of a report's flow that can be drawn at another height: a figure drawn again, an image scaled."""

    @property
    def kind(self) -> str:
        """What a problem calls it."""
        ...

    def resize(self, height: float, current: float, *, cut: bool) -> bool:
        """Draw it in `height` points, where it takes `current` now (without its caption), unless its text would fall
        below the brand's minimum there and it is not `cut` (taller than a page: drawn to fit, the text a problem).

        Returns:
            Whether it was drawn again.
        """
        ...


@dataclass
class _Build:
    """What laying out one document gathers: the files the templates read and the problems found before the layout,
    each with the mark of the block it is about (its page is known once the document is laid out)."""

    brand: Brand
    mode: str
    medium: str
    """The medium the document is set on (page, slide): the brand's type sizes and spaces for it."""
    headings: "_Headings"
    files: dict[str, bytes] = field(default_factory=lambda: {name: _template(name) for name in TEMPLATE_FILES})
    problems: list[tuple[int, Problem]] = field(default_factory=list)
    tables: list[tuple[int, str, Table, float, dict[str, object]]] = field(default_factory=list)
    """Each table's mark, name, block, width and data, its column widths still to set (`_fit_tables`)."""
    figures: dict[int, tuple[str, FigureBlock, dict[str, object]]] = field(default_factory=dict)
    """Each figure's name, block and data, by its mark: what drawing it again needs (`_shrink_figures`)."""
    images: dict[int, tuple[str, dict[str, object], float | None]] = field(default_factory=dict)
    """Each image's name, data and smallest text at full size (points), by its mark: what scaling it needs."""
    resizable: dict[int, _Resizable] = field(default_factory=dict)
    """Each figure and image of a report's flow that can be drawn at another height, by its mark (`_shrink_figures`)."""
    names: dict[int, str] = field(default_factory=dict)
    """Each block's name in a problem (its caption, else its ordinal), by its mark."""
    marks: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    labels: bool = True
    """Whether headings carry their `{#id}` and links reach them: not when a slide is drawn once per layer, where a
    label would occur once per layer."""
    place: str | None = None
    """Where the blocks being laid out stand when that is known before the layout: a deck's slide."""
    places: dict[int, str | None] = field(default_factory=dict)
    """The place of each mark."""
    scripts: dict[str, None] = field(default_factory=dict)
    """The scripts the figures drawn so far ask an HTML page to run, each once, in the order first asked."""
    drawings: dict[tuple[int, float, float | None], Drawing] = field(default_factory=dict)
    """Each figure drawn so far, by its source's id and the width and height it was drawn for: drawn once."""
    captions: dict[tuple[float, str | None], float] = field(default_factory=dict)
    """The height a figure that fills a room gives its caption (and the space above it), by the figure's width and
    caption: measured before the figures are drawn (`_rooms`)."""
    boxes: bool = False
    """Whether the templates mark where each block lands (a deck laid out whole), for `Pages.laid`."""
    frames: bool = False
    """Whether a figure gets the place a live page whose places are fixed gives it (`_framed`): a slideshow's."""
    blocks: list[Block] = field(default_factory=list)
    """Each block laid out, by its `box` number in the data."""
    svgs: dict[int, str] = field(default_factory=dict)
    """Each figure's SVG as drawn, by its block's `box` number."""
    pictures: dict[tuple[int, str], tuple[float, float]] = field(default_factory=dict)
    """The width and height in points of the box each slide's image area with markers draws its picture in, by slide
    number and area name: measured by laying the slides out once (`_pictures`)."""

    def draw(self, figure: FigureBlock, width: float, height: float | None) -> Drawing:
        """`figure` drawn `width` points wide and at most `height` tall in the brand's mode, on the medium."""
        key = (id(figure.source), width, height)
        if key not in self.drawings:
            self.drawings[key] = figure.source.draw(self.brand, self.mode, self.medium, width, height)
        return self.drawings[key]

    def mark(self, kind: str, caption: str | None) -> tuple[int, str]:
        """A new mark for a block of `kind`, and the block's name in a problem: its caption, else its ordinal."""
        self.marks += 1
        self.counts[kind] = self.counts.get(kind, 0) + 1
        self.places[self.marks] = self.place
        name = f"{kind} {caption!r}" if caption else f"{kind} {self.counts[kind]}"
        self.names[self.marks] = name
        return self.marks, name

    def locate(self, block: Block) -> int:
        """A number for `block` (its `box` in the data), under which the layout says where it landed."""
        self.blocks.append(block)
        return len(self.blocks) - 1


def _typeset(build: _Build, entry: str, data: Mapping[str, object]) -> engine.Typeset:
    """Compile the template `entry` reading `data`, once each table's columns have their widths."""
    build.problems += _fit_tables(build)
    build.files["document.json"] = json.dumps({**data, "boxes": build.boxes}, ensure_ascii=False).encode()
    return engine.typeset(entry, build.files, build.brand.font_files)


def _rooms(
    build: _Build, front: Front, slides: Sequence[Slide], paper: tuple[float, float], footer: str | None
) -> dict[int, float]:
    """The room of the figures in the body of each slide where one item holds figures (a figure, or columns holding
    one): what the body's other items and the slide's `footer` line leave, measured by laying out those slides with
    that item empty, before any figure is drawn; the height each of those figures gives its caption goes into
    `build.captions`.

    Returns:
        The height of each such room in points, by slide number.
    """
    filled = {}
    for number, entry in enumerate(slides, start=1):
        area = entry.layout.areas.get(BODY)
        items = cast(tuple[Block, ...], entry.areas.get(BODY, ()))
        if area is not None and _fills(area, entry.layout):
            width = _width(area, entry.layout, build.brand, paper)
            holding = [slots for item in items if (slots := _slots(item, build, width))]
            if len(holding) == 1:
                filled[number] = holding[0]
    if not filled:
        return {}
    scratch = _Build(build.brand, build.mode, build.medium, build.headings, labels=False)
    entries = [
        _slide(slides[number - 1], number, scratch, paper, None, measuring=True, footer=footer)
        | {"slots": [{"width": width, "caption": _caption(caption, scratch)} for width, caption in slots]}
        for number, slots in filled.items()
    ]
    data = {"brand": _brand(scratch, paper), "front": asdict(front), "slides": entries, "layered": False, "rooms": True}
    document = _typeset(scratch, "deck.typ", data)
    rooms = {}
    for found in cast(list[dict[str, Any]], document.query("query(<tabard-room>).map(m => m.value)")):
        number = int(found["slide"])
        rooms[number] = float(found["room"])
        build.captions.update(zip(filled[number], found["captions"], strict=True))
    return rooms


def _pictures(
    build: _Build,
    front: Front,
    slides: Sequence[Slide],
    paper: tuple[float, float],
    rooms: Mapping[int, float],
    footer: str | None,
) -> dict[tuple[int, str], tuple[float, float]]:
    """The box each image area holding an image with markers draws its picture in (its size, the bleed in it), measured
    by laying out the slides that have one: an area's height is known only once its rows are laid out, and the
    markers are sized by the picture as drawn.

    Returns:
        The width and height in points, by slide number and area name.
    """
    marked = [
        (number, entry)
        for number, entry in enumerate(slides, start=1)
        if any(
            isinstance(block, Image) and block.markers
            for name, block in entry.areas.items()
            if entry.layout.areas[name].takes == "image"
        )
    ]
    if not marked:
        return {}
    scratch = _Build(build.brand, build.mode, build.medium, build.headings, labels=False, boxes=True)
    entries = [_slide(entry, number, scratch, paper, rooms.get(number), footer=footer) for number, entry in marked]
    data = {
        "brand": _brand(scratch, paper),
        "front": asdict(front),
        "slides": entries,
        "layered": False,
        "rooms": False,
    }
    found = _Found(scratch, _typeset(scratch, "deck.typ", data))
    sizes: dict[tuple[int, str], tuple[float, float]] = {}
    for entry in entries:
        for area in cast(list[dict[str, Any]], entry["areas"]):
            if area["takes"] == "image":
                box = found.boxes[area["box"], "block"]
                sizes[cast(int, entry["number"]), area["name"]] = (box.width, box.height)
    return sizes


def _stacked(
    slides: Sequence[Slide], build: _Build, paper: tuple[float, float], rooms: Mapping[int, float]
) -> list[Slide]:
    """`slides`, each whose figure the deck set beside its text (columns with their shares) and whose text would fall
    below the brand's minimum there now stacked, the figure across the body's full width.

    Returns:
        The slides, in order.
    """
    out = []
    for number, entry in enumerate(slides, start=1):
        items = cast(tuple[Block, ...], entry.areas.get(BODY, ()))
        beside = items[0] if len(items) == 1 and number in rooms else None
        if isinstance(beside, Columns) and beside.shares is not None:
            width = _width(entry.layout.areas[BODY], entry.layout, build.brand, paper)
            for item, column in zip(beside.items, _column_widths(beside, build, width), strict=True):
                if not isinstance(item, FigureBlock):
                    continue
                height = rooms[number] - build.captions[column, item.caption] - ROOM_SLACK
                drawing = build.draw(item, column, height)
                if any(problem.what == BELOW_MINIMUM for problem in drawing.problems):
                    entry = dataclasses.replace(entry, areas=MappingProxyType({**entry.areas, BODY: beside.items}))
        out.append(entry)
    return out


def _slots(block: Block, build: _Build, width: float) -> list[tuple[float, str | None]]:
    """The figures that fill the place `block` takes when it is `width` points wide: the block itself when it is a
    figure, the figures in columns (each column is as tall as the place).

    Returns:
        Each figure's width in points and its caption.
    """
    if isinstance(block, FigureBlock):
        return [(width, block.caption)]
    if isinstance(block, Columns):
        return [
            slot
            for item, column in zip(block.items, _column_widths(block, build, width), strict=True)
            for slot in _slots(item, build, column)
        ]
    return []


# --- a slide in its layout --------------------------------------------------------------------------------------------


def _color(color: str, brand: Brand, mode: str) -> str:
    """A layout's colour (a role, or `#RRGGBB` of its own) in `mode`."""
    return color if color.startswith("#") else brand.color(cast(ColorRole, color), mode)


def _columns(layout: Layout, brand: Brand, paper: tuple[float, float]) -> tuple[list[float], float]:
    """The width in points of each of `layout`'s grid columns on a slide of `paper`, and the gap between them: each
    column's share of what the gaps leave of the content box.

    Returns:
        The widths, in the columns' order, and the gap.
    """
    gap = brand.space(layout.gap, "slide") * POINTS_PER_MM
    width = paper[0] - 2 * brand.space("margin", "slide") * POINTS_PER_MM - gap * (len(layout.columns) - 1)
    return [width * share / sum(layout.columns) for share in layout.columns], gap


def _width(area: Area, layout: Layout, brand: Brand, paper: tuple[float, float]) -> float:
    """The width in points `area`'s content has: the columns it spans and the gaps between them, less the `band`
    space on each side when it has a fill.

    Returns:
        The width.
    """
    columns, gap = _columns(layout, brand, paper)
    _, column, _, span = area.cells
    pad = 2 * brand.space("band", "slide") * POINTS_PER_MM if area.fill is not None else 0
    return sum(columns[column : column + span]) + gap * (span - 1) - pad


def _fills(area: Area, layout: Layout) -> bool:
    """Whether `area` spans only rows that share the height (none as tall as its content).

    Returns:
        True when its box has a height of its own, which it can fill and its content can overflow.
    """
    row, _, rows, _ = area.cells
    return all(share is not None for share in layout.rows[row : row + rows])


def _slide(
    entry: Slide,
    number: int,
    build: _Build,
    paper: tuple[float, float],
    room: float | None,
    *,
    measuring: bool = False,
    footer: str | None = None,
) -> dict[str, object]:
    """Slide `entry` as the templates read it: its layout's grid, background, art, logo and number, and each area
    filled, every colour resolved and every size in points. Measuring, its body's item that holds figures is left
    empty (its room is measured).

    Returns:
        The slide's data.
    """
    layout, brand, mode = entry.layout, build.brand, build.mode
    margin = brand.space("margin", "slide") * POINTS_PER_MM
    background = _color(layout.background, brand, mode)
    columns, gap = _columns(layout, brand, paper)
    logo = None
    margins = [margin] * 4  # left, top, right, bottom
    if layout.logo != "none":
        logo = {"file": _logo(build, brand.logo(brand.logos[0], variant(background))), "at": layout.logo}
        # the logo sits centred in its margin; the content keeps `logo_clear` from its inner edge
        tall = brand.space("logo", "slide") * POINTS_PER_MM
        clear = brand.style("slide").logo_clear * POINTS_PER_MM
        side = 1 if layout.logo.startswith("top") else 3
        margins[side] = max(margin, (margin + tall) / 2 + clear)
    if (
        footer is not None
    ):  # the footer sits centred in the bottom margin, as a logo does: the same room under the content
        tall = brand.space("logo", "slide") * POINTS_PER_MM
        clear = brand.style("slide").logo_clear * POINTS_PER_MM
        margins[3] = max(margins[3], (margin + tall) / 2 + clear)
    pieces = iter(range(1, 10_000))
    areas: dict[str, dict[str, object]] = {}
    for name, area in layout.areas.items():
        if area.takes != TITLE and name not in entry.areas:
            continue
        row, column, rows, span = area.cells
        edges = (column == 0, row == 0, column + span == len(columns), row + rows == len(layout.rows))
        data: dict[str, object] = {
            "name": name,
            "takes": area.takes,
            "cells": list(area.cells),
            "h": next((side for side in ("left", "right") if side in area.align), "center"),
            "v": next((side for side in ("top", "bottom") if side in area.align), "middle"),
            "fills": _fills(area, layout),
            "rule": None if area.rule is None else _color(area.rule, brand, mode),
            "rule_length": area.rule_length,
            "fill": None if area.fill is None else _color(area.fill, brand, mode),
            "bleed": [
                outset if area.bleed and edge and area.over is None else 0
                for outset, edge in zip(margins, edges, strict=True)
            ],
            "over": [],
        }
        if area.takes in WORDED or area.takes == BODY:
            text = brand.style("text", mode, "slide")
            data |= {
                "size": brand.size(area.size, "slide"),
                "color": _color(area.color, brand, mode),
                "label": _color(area.label, brand, mode),
                "label_size": brand.style("metric", mode, "slide").label_size,
                "font": brand.font(area.font).family,
                "role": area.font,
                "weight": area.weight,
                "leading": text.heading_line_spacing if area.size in DISPLAY else text.line_spacing,
            }
        width = _width(area, layout, brand, paper)
        if area.takes == BODY:
            items = cast(tuple[Block, ...], entry.areas[name])
            data["items"] = [
                {
                    "piece": next(pieces),
                    # measuring, the item that holds figures is the room left to measure
                    "block": {"kind": "room"}
                    if measuring and _slots(item, build, width)
                    else _block(item, build, width, room),
                }
                for item in items
            ]
            data["piece"] = data["items"][0]["piece"] if items else 0  # type: ignore[index]  # a list, built above
        else:
            data["piece"] = next(pieces)
        if area.takes == "image":
            data |= _image(cast(Image, entry.areas[name]), build, *build.pictures.get((number, name), (width, None)))
            data |= {
                "crop": area.crop,
                "overlay": None if area.overlay is None else _color(area.overlay, brand, mode),
                "opacity": area.overlay_opacity,
            }
        elif area.takes in ("text", "deck", "metrics"):
            given = cast(Text | Metrics, entry.areas[name])
            # an area's metrics are set large in its columns (`numbers` in deck.typ checks their widths), not as tiles
            data["content"] = _metrics(given, build) if isinstance(given, Metrics) else _block(given, build, width)
            data["box"] = cast(dict[str, object], data["content"])["box"]
        elif area.takes == TITLE:
            data["box"] = build.locate(Text((Paragraph((Run(entry.title),)),)))
        areas[name] = data
    for name, area in layout.areas.items():
        if area.over is not None and name in areas:
            cast(list[object], areas[area.over]["over"]).append(areas.pop(name))
    return {
        "number": number,
        "footer": footer,
        "title": entry.title,
        "pieces": max((cast(int, data["piece"]) for data in _all(areas.values())), default=0),
        "layout": {
            "background": background,
            "columns": list(layout.columns),
            "rows": list(layout.rows),
            "gap": gap,
            "art": [_art(art, build, background, art.on(paper)) for _, art in _slide_art(layout, brand)],
            "logo": logo,
            "margins": margins,
            "number": layout.number,
        },
        "areas": list(areas.values()),
    }


def _all(areas: Iterable[Mapping[str, object]]) -> Iterator[Mapping[str, object]]:
    """Every area's data, those drawn over another's after it."""
    for data in areas:
        yield data
        yield from cast(list[Mapping[str, object]], data["over"])
        yield from cast(list[Mapping[str, object]], data.get("items", []))


def _slide_art(layout: Layout, brand: Brand) -> list[tuple[str, Art]]:
    """The art a slide in `layout` draws, in order, each with its key: the kit's own (unless the layout opts out),
    then the layout's.

    Returns:
        The (key, art) pairs.
    """
    kit = [(f"art.slide[{index}]", art) for index, art in enumerate(brand.art["slide"]) if layout.kit_art]
    return kit + [(f"art[{index}]", art) for index, art in enumerate(layout.art)]


def _art(art: Art, build: _Build, background: str, box: tuple[float, ...]) -> dict[str, object]:
    """A piece of art as the template draws it at `box` (its place on the page, `Art.on`, in points): the SVG in the
    variant `background` needs (as a file the template reads, at the art's opacity), or its shape, colour and opacity.

    Returns:
        The art's data.
    """
    data: dict[str, object] = {
        "box": list(box),
        "shape": art.shape,
        "color": None if art.color is None else _color(art.color, build.brand, build.mode),
        "opacity": art.opacity,
        "file": None,
        "asset": None,
    }
    if art.asset is not None:
        name = data["asset"] = art.asset[variant(background)]
        if art.fit == "contain":
            root = ElementTree.fromstring(as_svg(build.brand.folder / name))  # noqa: S314  (the kit's own, checked at load)
            data["box"] = _contained(box, view_box(root))
        # named by the file and the opacity: art never shares a file unless it is the same picture, as strong; an SVG
        data["file"] = f"art/{art.opacity:g}/{posixpath.normpath(name)}.svg"
        build.files[cast(str, data["file"])] = _faded(as_svg(build.brand.folder / name), art.opacity)
    return data


def _contained(box: tuple[float, ...], view: tuple[float, float, float, float] | None) -> list[float]:
    """`box` (left, top, width, height) shrunk to the shape of a picture with view box `view` (checked at load), centred
    in it: the largest of that shape it holds, so the picture shows whole.

    Returns:
        The smaller box.
    """
    left, top, width, height = box
    _, _, wide, tall = cast(tuple[float, ...], view)
    scale = min(width / wide, height / tall)
    return [left + (width - wide * scale) / 2, top + (height - tall * scale) / 2, wide * scale, tall * scale]


def _logo(build: _Build, path: Path) -> str:
    """A logo of the kit, its file `path` (`Brand.logo`: a logo in one variant), as a file the templates read, named by
    its place in the kit.

    Returns:
        The file's name.
    """
    name = f"logos/{posixpath.normpath(path.relative_to(build.brand.folder).as_posix())}.svg"
    build.files[name] = as_svg(path)
    return name


def _faded(svg: bytes, opacity: float) -> bytes:
    """The SVG document `svg` drawn at `opacity`: its content in a group of that opacity (a Typst image takes none).

    Returns:
        The document.
    """
    if opacity == 1:
        return svg
    ElementTree.register_namespace("", SVG)
    ElementTree.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    root = ElementTree.fromstring(svg)  # noqa: S314  (a kit's SVG, read at load; expat caps expansion, fetches nothing)
    group = ElementTree.Element(f"{{{SVG}}}g", opacity=f"{opacity:g}")
    group.extend(list(root))
    for child in list(root):
        root.remove(child)
    root.append(group)
    return ElementTree.tostring(root)


def _over_shapes(
    areas: Sequence[Mapping[str, Any]],
    slides: Sequence[Slide],
    names: Sequence[str],
    brand: Brand,
    mode: str,
    paper: tuple[float, float],
) -> list[Problem]:
    """A problem for each text area set over a layout's shape its text does not read on (`MIN_TEXT_CONTRAST`), its box
    where its content landed.

    Returns:
        The problems, in the slides' order.
    """
    problems = []
    for found in areas:
        layout = slides[found["slide"] - 1].layout
        area = layout.areas[found["area"]]
        if area.takes not in WORDED:
            continue
        box = (found["x"], found["y"], found["x"] + found["width"], found["y"] + min(found["need"], found["have"]))
        background = _color(layout.background, brand, mode)
        for key, art in _slide_art(layout, brand):
            if art.shape is None or art.color is None:
                continue
            left, top, width, height = art.on(paper)
            shape = (left, top, left + width, top + height)
            if box[0] >= shape[2] or shape[0] >= box[2] or box[1] >= shape[3] or shape[1] >= box[3]:
                continue
            # the shape at its opacity over the slide's background
            ground = mix(background, _color(art.color, brand, mode), art.opacity)
            for text in dict.fromkeys((area.color, area.label) if area.takes == "metrics" else (area.color,)):
                color = _color(text, brand, mode)
                ratio = contrast(color, ground)
                if ratio < MIN_TEXT_CONTRAST:
                    problems.append(
                        Problem(
                            "text over a shape does not read",
                            f"{names[found['slide'] - 1]}, area {area.name}",
                            f"{color} on {key} {ground} has contrast {ratio:.2f}:1, below {MIN_TEXT_CONTRAST}:1",
                        )
                    )
    return problems


def _under_kit_art(
    laid: Sequence[Laid], slides: Sequence[Slide], names: Sequence[str], brand: Brand, paper: tuple[float, float]
) -> list[Problem]:
    """A problem for each area of a slide whose table, figure or metric lies under a piece of the kit's art, or its
    body's under a piece of its layout's, drawn stronger than `[art] under-content`: the content keeps the contrast
    the kit's styles promise on the page, which art under it would change (a layout's own art is placed for its other
    areas, which are read on it). Text is checked by its contrast (`_over_shapes`): its box is its area's width, not
    its words', so a short title beside art would count as under it.

    Returns:
        The problems, in the slides' order.
    """
    most = brand.art_under_content
    problems = []
    for slide, entry, name in zip(laid, slides, names, strict=True):
        for key, art in _slide_art(entry.layout, brand):
            if art.opacity <= most:
                continue
            left, top, width, height = art.on(paper)
            kit = key.startswith("art.slide[")
            for region in slide.regions:
                if not kit and entry.layout.areas[region.name].takes != BODY:
                    continue
                boxes = [box for placed in region.placed for box in _content(placed)]
                if any(
                    box.x < left + width
                    and left < box.x + box.width
                    and box.y < top + height
                    and top < box.y + box.height
                    for box in boxes
                ):
                    problems.append(
                        Problem(
                            "kit art lies under content" if kit else "layout art lies under the body",
                            f"{name}, area {region.name}",
                            f"{key} at opacity {art.opacity:g} in layout {entry.layout.name!r}, above [art] "
                            f"under-content {most:g}",
                        )
                    )
    return problems


def _footer_clashes(laid: Sequence[Laid], names: Sequence[str], paper: tuple[float, float]) -> list[Problem]:
    """A problem for each slide whose footer line runs into the slide's number, its logo or the content of one of its
    areas, or off the foot of the slide: the footer is laid in the width the number and logo leave, so only a footer
    too long for the margin at the foot gets there.

    Returns:
        The problems, in the slides' order.
    """

    def edges(box: Box) -> tuple[float, float, float, float]:
        return box.x, box.y, box.x + box.width, box.y + box.height

    problems = []
    for slide, name in zip(laid, names, strict=True):
        if slide.footer is None:
            continue
        footer = edges(slide.footer[1])
        if footer[3] > paper[1] + EDGE:
            problems.append(
                Problem("the footer runs off the slide", name, "shorten it, or the kit's `[running] footer`")
            )
        beside = [("the slide number", slide.number), ("the logo", slide.logo)]
        beside += [(f"area {region.name}", box) for region in slide.regions for box in _boxes(region.placed)]
        for what, box in beside:
            if box is not None and shared(footer, edges(box)) is not None:
                problems.append(Problem(f"the footer runs into {what}", name, "shorten the footer to one line"))
    return problems


def _boxes(placed: Iterable[Placed]) -> Iterator[Box]:
    """Where each of `placed` landed, its parts' and its caption too."""
    for one in placed:
        yield from (box for box in (one.box, one.caption) if box is not None)
        yield from _boxes(one.parts)


def _content(placed: Placed) -> Iterator[Box]:
    """Where `placed` drew a table, a figure or a metric, art showing through: its box, its parts'."""
    if isinstance(placed.block, Table | FigureBlock | Metric) and placed.box is not None:
        yield placed.box
    for part in placed.parts:
        yield from _content(part)


def _uncovered(texts: Sequence[tuple[str, str]], brand: Brand) -> list[Problem]:
    """A problem for each of `texts` (where it is, the text) holding characters none of the brand's fonts draws: each
    shows as an empty box, as no other font stands in.

    Returns:
        The problems, in the order of `texts`.
    """
    missing = engine.uncovered([text for _, text in texts], brand.font_files)
    return [
        Problem(UNCOVERED, where, f"{', '.join(map(repr, chars))} in {text[:60]!r}")
        for (where, text), chars in zip(texts, missing, strict=True)
        if chars
    ]


def _warnings(document: engine.Typeset) -> list[Problem]:
    return [Problem("the layout engine warned", "document", warning) for warning in document.warnings]


def _brand(build: _Build, paper: tuple[float, float]) -> dict[str, object]:
    """The brand as the templates read it: paper and spaces in points, resolved styles, fonts by family, layout."""
    brand, mode, medium = build.brand, build.mode, build.medium
    return {
        "paper": list(paper),
        "space": {name: brand.space(name, medium) * POINTS_PER_MM for name in SPACES},
        "background": brand.color("background", mode),
        "fonts": {role: brand.font(role).family for role in ("heading", "body", "mono", "math")},
        "styles": {element: asdict(brand.style(element, mode, medium)) for element in STYLES},
        "headings": [brand.heading_size(depth, medium) for depth in range(6)],
        "lead_in": brand.page.lead_in,
        "markers": list(MARKERS),
        "entry_hang": ENTRY_HANG,
    }


# --- headings and the links to them -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Headings:
    """The document's top heading level, and the ids its headings give."""

    top: int
    ids: frozenset[str]


def _headings(blocks: Sequence[Block]) -> _Headings:
    """The headings of `blocks`, checked: ids are unique, and every `#id` link names one.

    Returns:
        The top level and the ids.

    Raises:
        InvalidError: a link to `#id` names no heading, or two headings share an id.
    """
    found = [item for block in blocks for item in prose(block)]
    ids = [item.id for item in found if isinstance(item, Heading) and item.id is not None]
    for name in ids:
        if ids.count(name) > 1:
            raise InvalidError(f"two headings have the id {name!r}; give each its own {{#id}}")
    for run in (run for item in found for run in with_notes(item.runs)):
        if run.link is not None and run.link.startswith("#") and run.link[1:] not in ids:
            raise InvalidError(
                unknown("link", run.link, [f"#{name}" for name in ids])
                if ids
                else f"link {run.link!r}: no heading has an id; name one with {{#id}}"
            )
    return _Headings(top_level(blocks), frozenset(ids))


# --- blocks as the data the templates read ----------------------------------------------------------------------------


@functools.singledispatch
def _block(block: Block, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    """`block` as data, laid out `width` points wide, filling a place `room` points tall when it has one."""
    raise TypeError(f"tabard cannot lay out {type(block).__name__}")


@_block.register
def _(block: Text, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    content = [_prose_data(item, build) for item in block.content]
    return {"kind": "text", "box": build.locate(block), "width": width, "content": content}


@_block.register
def _(block: Note, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    box = build.locate(block)
    return {
        "kind": "note",
        "box": box,
        "note": block.kind,
        "title": block.title,
        "body": _block(block.body, build, width),
    }


@_block.register
def _(block: Metric, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    return _block(Metrics((block,)), build, width)


@_block.register
def _(block: PageBreak, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    return {"kind": "break", "box": build.locate(block)}


@_block.register
def _(block: Metrics, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    """Metrics as tiles side by side, each value checked against its tile: a value too wide would wrap unseen."""
    mark, name = build.mark("metrics", None)
    brand, medium = build.brand, build.medium
    style = brand.style("metric", build.mode, medium)
    gap, pad = (brand.space(space, medium) * POINTS_PER_MM for space in ("gap", "pad"))
    count = len(block.items)
    room_left = (width - gap * (count - 1)) / count - 2 * pad  # row() in blocks.typ: equal columns, each inset by pad
    family = brand.font("heading").family
    values = [(item.value, family, style.value_size, style.value_weight) for item in block.items]
    build.problems += [
        (
            mark,
            Problem("a number is wider than its tile", name, f"{value!r} needs {need:.0f} pt, has {room_left:.0f} pt"),
        )
        for (value, *_), (need, _) in zip(values, engine.measure(values, brand.font_files), strict=True)
        if need > room_left + FIT_SLACK
    ]
    return _metrics(block, build) | {"mark": mark}


def _metrics(block: Metrics, build: _Build) -> dict[str, object]:
    """Metrics as data: each item's words and where it lands."""
    return {
        "kind": "metrics",
        "box": build.locate(block),
        "items": [asdict(item) | {"box": build.locate(item)} for item in block.items],
    }


@_block.register
def _(block: Card, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    box = build.locate(block)
    return {"kind": "card", "box": box, "title": block.title, "body": _block(block.body, build, width)}


@_block.register
def _(block: Columns, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    box = build.locate(block)
    widths = _column_widths(block, build, width)
    return {
        "kind": "columns",
        "box": box,
        "widths": widths,
        # on a slide, a shorter column sits where a short body does; on a page, at the top
        "position": build.brand.style("slide").body_position if build.medium == "slide" else 0,
        "items": [_block(item, build, column, room) for item, column in zip(block.items, widths, strict=True)],
    }


def _column_widths(block: Columns, build: _Build, width: float) -> list[float]:
    """The width in points of each of `block`'s columns in a place `width` points wide: its share (else an equal one) of
    what the gaps between them leave.

    Returns:
        The widths, in the columns' order.
    """
    gap = build.brand.space("gap", build.medium) * POINTS_PER_MM
    shares = (1 / len(block.items),) * len(block.items) if block.shares is None else block.shares
    return [(width - gap * (len(block.items) - 1)) * share for share in shares]


@_block.register
def _(block: Table, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    mark, name = build.mark("table", block.caption)
    data: dict[str, object] = {
        "kind": "table",
        "mark": mark,
        "box": build.locate(block),
        "columns": list(block.columns),
        "rows": [list(row) for row in block.rows],
        "looks": [
            [
                {"tone": tone, "strong": strong, "runs": [_run(run, build) for run in cell_runs(cell)]}
                for cell, (tone, strong) in ((cell, cell_look(cell)) for cell in row)
            ]
            for row in block.rows
        ],
        "numeric": list(block.numeric),
        "caption": _caption(block.caption, build),
        "breaks": [],  # rows a report's page breaks before, where a split leaves too few on a page (`_split_tables`)
        "flow": False,  # a report's table that splits at its page's foot though it fits on a page (`_flow_tables`)
    }
    build.tables.append((mark, name, block, width, data))
    return data


@_block.register
def _(block: FigureBlock, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    mark, name = build.mark("figure", block.caption)
    height = None if room is None else room - build.captions[width, block.caption] - ROOM_SLACK
    box, file = build.locate(block), f"figures/{mark}.svg"
    data = {
        "kind": "figure",
        "mark": mark,
        "box": box,
        "file": file,
        "width": width,
        "caption": _caption(block.caption, build),
        "place": block.place,
    }
    build.figures[mark] = (name, block, data)
    build.resizable[mark] = _ResizableFigure(build, mark)
    _draw_figure(build, mark, build.draw(block, width, height))
    return data


@dataclass(frozen=True)
class _ResizableFigure:
    """A figure drawn again for the height."""

    build: _Build
    mark: int
    kind: str = "figure"

    def resize(self, height: float, current: float, *, cut: bool) -> bool:
        _, block, data = self.build.figures[self.mark]
        drawing = self.build.draw(block, cast(float, data["width"]), height)
        if not cut and any(problem.what == BELOW_MINIMUM for problem in drawing.problems):
            return False
        _draw_figure(self.build, self.mark, drawing)
        return True


def _draw_figure(build: _Build, mark: int, drawing: Drawing) -> None:
    """Put `drawing` in the place of the figure `mark`, its problems in place of any it had."""
    name, block, data = build.figures[mark]
    width = cast(float, data["width"])
    if not isinstance(drawing, Drawing):
        raise TypeError(f"{type(block.source).__name__}.draw returned {type(drawing).__name__}, not a Drawing")
    build.problems = [(at, problem) for at, problem in build.problems if at != mark]
    build.problems += [
        (mark, Problem(problem.what, f"{name}, {problem.where}", problem.why)) for problem in drawing.problems
    ]
    build.scripts.update(dict.fromkeys(drawing.scripts))
    drawn = _svg_width(drawing.svg)
    if drawn is None or abs(drawn - width) > 0.5:
        build.problems.append(
            (
                mark,
                Problem(
                    "figure drawn for another width", name, f"drawn {drawn or 0:.0f} pt wide for a {width:.0f} pt place"
                ),
            )
        )
    typeset = by_font(drawing.svg, build.brand)  # usvg falls back to another font for a whole text, not a character
    build.files[cast(str, data["file"])] = (_framed(typeset) if build.frames else typeset).encode()
    build.svgs[cast(int, data["box"])] = drawing.svg


@_block.register
def _(block: Image, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    return _image(block, build, width)


def _image(block: Image, build: _Build, width: float, height: float | None = None) -> dict[str, object]:
    """`block`'s data and files, drawn `width` points wide; `height`, where it is an image area's, the box it covers.

    Returns:
        The block's data for the template.
    """
    mark, name = build.mark("image", block.caption)
    data = _place_image(block, build, width, mark, name, height)
    build.resizable[mark] = (_ResizableMarkedImage if block.markers else _ResizableImage)(build, mark)
    return data


def _place_image(
    block: Image, build: _Build, width: float, mark: int, name: str, height: float | None = None
) -> dict[str, object]:
    """`block`'s data and files for the image `mark`, called `name` in a problem, drawn `width` points wide. With
    markers it is drawn as one SVG (`markers.draw`); `height`, where it is an area's, says how large the picture shows.

    Returns:
        The block's data for the template.

    Raises:
        InvalidError: an SVG that is not valid.
    """
    suffix = ".svg" if block.markers else block.path.suffix.lower()
    file = f"images/{mark}{suffix}"
    box = build.locate(block)
    if block.markers:
        _draw_markers(build, mark, name, block, width, height, file, box)
    else:
        build.files[file] = block.path.read_bytes()
    smallest = None
    if block.path.suffix.lower() == ".svg" and not block.markers:
        try:
            drawn = engine.svg_texts(build.files[file].decode("utf-8"), build.brand.font_files)
        except (InvalidError, UnicodeDecodeError) as error:
            raise InvalidError(f"image {block.path}: not valid SVG: {error}") from error
        sizes = [span.size for text in drawn.texts for span in text.spans]
        smallest = min(sizes) * width / drawn.width if sizes else None
        for family in foreign_families(drawn, build.brand):
            why = f"set in {family!r}, which this brand does not have: use one of its fonts, or outline the text"
            build.problems.append((mark, Problem(FOREIGN_FONT, name, why)))
    data: dict[str, object] = {
        "kind": "image",
        "mark": mark,
        "box": box,
        "file": file,
        "alt": block.alt,
        "caption": _caption(block.caption, build),
        "legend": [{"label": item.label, "note": item.note} for item in block.markers],
        "width": width,
        "scale": 1.0,  # the share of its place's width it is drawn at, less once scaled (`_shrink_figures`)
    }
    build.images[mark] = (name, data, smallest)
    _check_image_text(build, mark)
    return data


def _draw_markers(
    build: _Build, mark: int, name: str, block: Image, width: float, height: float | None, file: str, box: int
) -> None:
    """Draw `block`, the image `mark` called `name` in a problem, with its markers (`markers.draw`) as the file `file`
    and the figure `box`, and report what the drawing finds: the problems of a marked image are all its drawing's, so
    a drawing again replaces them."""
    drawing = markers.draw(block, build.brand, build.mode, build.medium, width, height)
    build.files[file] = by_font(drawing.svg, build.brand).encode()
    build.svgs[box] = drawing.svg
    build.problems = [(at, problem) for at, problem in build.problems if at != mark] + [
        (mark, Problem(problem.what, f"{name}, {problem.where}", problem.why)) for problem in drawing.problems
    ]


def _check_image_text(build: _Build, mark: int) -> None:
    """Replace the small-text problem of the image `mark`, if it had one, with the one its text has at its scale now:
    its smallest text, drawn at that scale, below the brand's minimum."""
    name, data, smallest = build.images[mark]
    build.problems = [(at, problem) for at, problem in build.problems if at != mark or problem.what != SMALL_IMAGE_TEXT]
    if smallest is None:
        return
    shown = smallest * cast(float, data["scale"])
    minimum = build.brand.size("minimum", build.medium)
    if shown < minimum:
        build.problems.append((mark, Problem(SMALL_IMAGE_TEXT, name, too_small(shown, minimum))))


@_block.register
def _(block: Equation, build: _Build, width: float, room: float | None = None) -> dict[str, object]:
    engine.check_math(block.source)
    mark, _ = build.mark("equation", None)
    return {"kind": "equation", "mark": mark, "box": build.locate(block), "source": block.source, "tag": block.tag}


def _prose_data(item: Prose, build: _Build) -> dict[str, object]:
    """`item` as data, set at the text's full width (`inset` 0: a report narrows its running text, `_narrow`)."""
    return {"inset": 0.0, **_prose_kind(item, build)}


def _prose_kind(item: Prose, build: _Build) -> dict[str, object]:
    match item:
        case Paragraph(runs, entry, column):
            return {
                "kind": "paragraph",
                "runs": [_run(run, build) for run in runs],
                "entry": None if entry is None else [_run(run, build) for run in entry],
                "column": column,
            }
        case Heading(level, runs, id):
            label = None if id is None or not build.labels else HEADING_LABEL + id
            depth = level - build.headings.top
            return {"kind": "heading", "depth": depth, "runs": [_run(run, build) for run in runs], "label": label}
        case ListBlock(ordered, items, start):
            return {
                "kind": "list",
                "ordered": ordered,
                "start": start,
                "items": [[_prose_data(part, build) for part in entry] for entry in items],
            }
        case Quote(content):
            return {"kind": "quote", "content": [_prose_data(part, build) for part in content]}
        case CodeBlock(code):
            return {"kind": "code", "code": code}
        case Rule():
            return {"kind": "rule"}


def _caption(caption: str | None, build: _Build) -> list[dict[str, object]] | None:
    """A caption as the page sets it: its runs (text, and inline maths)."""
    return None if caption is None else [_run(run, build) for run in caption_runs(caption)]


def _run(run: Run, build: _Build) -> dict[str, object]:
    internal = run.link is not None and run.link.startswith("#")
    if run.math:
        engine.check_math(run.text)  # the one place a user's text reaches Typst as code: only maths passes
    return {
        "text": run.text,
        "strong": run.strong,
        "emphasis": run.emphasis,
        "code": run.code,
        "math": run.math,
        "small_caps": run.small_caps,
        "script": run.script,
        "link": None if internal else run.link,
        "label": HEADING_LABEL + run.link[1:] if internal and run.link is not None and build.labels else None,
        "footnote": None
        if run.footnote is None
        else [[_run(inner, build) for inner in paragraph.runs] for paragraph in run.footnote.body],
    }


# --- the checks that need measuring -----------------------------------------------------------------------------------


def _split_tables(document: engine.Typeset, blocks: Sequence[dict[str, Any]], least: int) -> bool:
    """Move where `blocks`' tables split across `document`'s pages (their `breaks`) where a page holds fewer than
    `least` of a table's rows: a table that starts with too few starts on the next page (its caption, over it, with
    it); one that ends with too few breaks earlier, so the last page holds `least` rows. A table in columns too: the
    columns start on the next page, or its last part does.

    Returns:
        Whether any table's breaks changed, so the report needs laying out again.
    """
    query = "query(<tabard-split>).map(m => (m.value.table, m.value.row, m.location().page()))"
    pages: dict[int, dict[int, int]] = {}
    for table, row, page in cast(list[tuple[int, int, int]], document.query(query)):
        pages.setdefault(table, {})[row] = page
    changed = False
    placed = (item for block in blocks for item in (block["items"] if block["kind"] == "columns" else [block]))
    for block in (block for block in placed if block["kind"] == "table"):
        on = pages[block["mark"]]
        counts = [list(on.values()).count(page) for page in sorted(set(on.values()))]
        breaks = cast(list[int], block["breaks"])
        move = 0 if counts[0] < least else len(on) - least if counts[-1] < least else None
        if len(counts) > 1 and move is not None and move >= 0 and move not in breaks:
            block["breaks"] = sorted({*breaks, move})
            changed = True
    return changed


def _empty(document: engine.Typeset, share: float, whole: float, gap: float) -> Callable[[int], float]:
    """How many points `[page] empty` (`share`) allows to stay empty at the foot of each page of `document`: that share
    of what a page holds (`whole`), which in columns is less on the page where the title block and the summary span the
    columns above them (their height and the `gap` below it).

    Returns:
        The points, by page number.
    """
    query = "query(<tabard-head>).map(m => (m.value, m.location().page()))"
    heads = {page: height + gap for height, page in cast(list[tuple[float, int]], document.query(query))}
    return lambda page: share * (whole - heads.get(page, 0.0))


def _flow_tables(
    document: engine.Typeset, blocks: Sequence[dict[str, Any]], foot: float, empty: Callable[[int], float]
) -> bool:
    """Let each of `blocks`' tables kept whole that moved to the next page of `document` and left more than `empty` of
    the page it left (points) empty above `foot` split at its page's foot instead (`flow`); `_split_tables` then keeps
    `[table] split-rows` rows on each page, or moves it whole again.

    Returns:
        Whether any table flows now, so the report needs laying out again.
    """
    pages = dict(
        cast(list[tuple[int, int]], document.query("query(<tabard-mark>).map(m => (m.value, m.location().page()))"))
    )
    tables = {block["mark"]: block for block in blocks if block["kind"] == "table"}
    query = "query(<tabard-left>).map(m => (m.value, m.location().page(), m.location().position().y.pt()))"
    changed = False
    for mark, page, y in cast(list[tuple[int, int, float]], document.query(query)):
        table = tables[mark]
        if pages[mark] != page and foot - y > empty(page) and not (table["flow"] or table["breaks"]):
            table["flow"] = changed = True
    return changed


def _shrink_figures(document: engine.Typeset, build: _Build, foot: float, whole: float) -> bool:
    """Draw again, shorter, each figure and each image of the report's own flow (not inside a `columns` block, which
    moves as one) that moved to the next page of `document` while the room it left above `foot` (the lowest a block's
    top edge reaches a page, in points) is at least `[page] figure-shrink` of its height with its caption: to fill that
    room, unless its text would fall below the brand's minimum there. A figure is drawn again for the height, an image
    scaled in its shape. One taller with its caption than `whole` (the most a page holds, in points), which a page would
    cut, is drawn to fit `whole`, its text below the minimum a problem.

    Returns:
        Whether any was drawn again, so the report needs laying out again.
    """
    share = build.brand.page.figure_shrink
    pages = dict(
        cast(list[tuple[int, int]], document.query("query(<tabard-mark>).map(m => (m.value, m.location().page()))"))
    )
    query = "query(<tabard-room>).map(m => (m.value, m.location().page(), m.location().position().y.pt()))"
    changed = False
    for found, page, y in cast(list[tuple[dict[str, Any], int, float]], document.query(query)):
        mark, room, cut = found["mark"], foot - y, found["height"] > whole
        if cut:
            room = whole
        elif page == pages[mark] or room < share * found["height"]:
            continue
        resized = build.resizable[mark].resize(
            room - found["caption"] - ROOM_SLACK, found["height"] - found["caption"], cut=cut
        )
        changed = changed or resized
    return changed


@dataclass(frozen=True)
class _ResizableMarkedImage:
    """An image with markers drawn again, narrower: the picture shrinks, each marker keeps its size in points unless
    that would crowd them (`markers.draw`), and the problems of the drawing are found again."""

    build: _Build
    mark: int
    kind: str = "image"

    def resize(self, height: float, current: float, *, cut: bool) -> bool:
        name, data, _ = self.build.images[self.mark]
        block = self.build.blocks[cast(int, data["box"])]
        scale = cast(float, data["scale"]) * height / current
        _draw_markers(
            self.build,
            self.mark,
            name,
            cast(Image, block),
            cast(float, data["width"]) * scale,
            None,
            cast(str, data["file"]),
            cast(int, data["box"]),
        )
        data["scale"] = scale
        return True


@dataclass(frozen=True)
class _ResizableImage:
    """An image scaled in its shape."""

    build: _Build
    mark: int
    kind: str = "image"

    def resize(self, height: float, current: float, *, cut: bool) -> bool:
        _, data, smallest = self.build.images[self.mark]
        scale = cast(float, data["scale"]) * height / current
        if not cut and smallest is not None and smallest * scale < self.build.brand.size("minimum", self.build.medium):
            return False
        data["scale"] = scale
        _check_image_text(self.build, self.mark)
        return True


def _gaps(
    document: engine.Typeset, build: _Build, foot: float, whole: float, empty: Callable[[int], float]
) -> list[Problem]:
    """A problem for each of the report's own figures and images that moved whole to the next page of `document` and
    left more than `[page] empty` of `whole` (the most a page holds, in points) empty above `foot`, in the final
    layout: one `_shrink_figures` could not draw shorter to stay. A table that would leave as much splits instead
    (`_flow_tables`).

    Returns:
        The problems, each on the page the figure left.
    """
    pages = dict(
        cast(list[tuple[int, int]], document.query("query(<tabard-mark>).map(m => (m.value, m.location().page()))"))
    )
    query = "query(<tabard-room>).map(m => (m.value, m.location().page(), m.location().position().y.pt()))"

    def gap(found: dict[str, Any], page: int, room: float) -> Problem:
        mark, kind = found["mark"], build.resizable[found["mark"]].kind
        return Problem(
            GAP,
            f"page {page}, {build.names[mark]}",
            f"{room:.0f} of {whole:.0f} pt: the {kind}, {found['height']:.0f} pt with its caption, moved whole to "
            f"page {pages[mark]}. To fill the page, move the {kind} later in the text (after the next paragraph) or "
            "make it shorter; to allow the gap, set the kit's `[page] empty` higher (1 never reports it)",
        )

    return [
        gap(found, page, room)
        for found, page, y in cast(list[tuple[dict[str, Any], int, float]], document.query(query))
        if page != pages[found["mark"]] and (room := foot - y) > empty(page)
    ]


def _fit_tables(build: _Build) -> list[tuple[int, Problem]]:
    """Give each table's columns their widths, as a browser lays out an auto table: each column needs its longest piece
    (a cell wraps at its spaces, and a word, such as a link, at `BREAKS`) and wants its widest cell, both plus the
    cell's inset on each side. When every column gets what it wants, the room left is shared in proportion; when not,
    each gets what it needs and the rest is shared in proportion to what it still wants. A table whose needs exceed its
    place is a problem, and its columns get what they need.

    Returns:
        One problem per table wider than its place.
    """
    brand = build.brand
    style = brand.style("table", build.mode, build.medium)
    family = brand.font("body").family
    inset = 2 * brand.space("cell", build.medium) * POINTS_PER_MM

    def texts(column: Sequence[str]) -> tuple[list[_Shaped], list[_Shaped]]:
        """The unbreakable pieces and the whole cells of a column, header first, as `engine.measure` takes them."""
        weights = [style.header_weight, *[REGULAR] * (len(column) - 1)]
        words = [
            (piece, family, style.size, weight)
            for cell, weight in zip(column, weights, strict=True)
            for word in cell.split()
            for piece in BREAKS.split(word)
        ]
        cells = [
            (cell, family, style.size, weight) for cell, weight in zip(column, weights, strict=True) if cell.strip()
        ]
        return words, cells

    columns = [
        [texts(column) for column in zip(block.columns, *block.rows, strict=True)] for _, _, block, _, _ in build.tables
    ]
    shaped = list(dict.fromkeys(text for table in columns for words, cells in table for text in words + cells))
    widths = dict(zip(shaped, engine.measure(shaped, brand.font_files), strict=True)) if shaped else {}
    problems = []
    for (mark, name, _, width, data), table in zip(build.tables, columns, strict=True):
        need = [max((widths[word][0] for word in words), default=0.0) + inset for words, _ in table]
        want = [max((widths[cell][0] for cell in cells), default=0.0) + inset for _, cells in table]
        if sum(want) <= width:
            data["widths"] = [part * width / sum(want) for part in want]
        elif sum(need) <= width:
            room, extra = width - sum(need), sum(want) - sum(need)
            data["widths"] = [low + room * (high - low) / extra for low, high in zip(need, want, strict=True)]
        else:
            data["widths"] = need
            problems.append(
                (
                    mark,
                    Problem("table wider than its place", name, f"needs {sum(need):.0f} pt, has {width:.0f} pt"),
                )
            )
    return problems


def _framed(svg: str) -> str:
    """The SVG document `svg` grown, about its middle, to the height in points its `data-frame` asks of a live page
    whose places are fixed (a diagram's, for the bands its script cuts from that place); as it is without one.

    Returns:
        The SVG document.
    """
    root = ElementTree.fromstring(svg)  # noqa: S314  (expat caps entity expansion, fetches nothing)
    frame = root.get("data-frame")
    if frame is None:
        return svg
    left, top, wide, tall = map(float, root.get("viewBox", "").split())
    grown = tall * float(frame) / cast(float, points(root.get("height")))
    svg = FRAME_HEIGHT.sub(f'height="{frame}pt"', svg, count=1)  # the root's: the first tag's
    return FRAME_VIEW.sub(f'viewBox="{left:g} {top - (grown - tall) / 2:g} {wide:g} {grown:g}"', svg, count=1)


def _svg_width(svg: str) -> float | None:
    """The width in points of the SVG document `svg` (its `width` attribute), None when it gives none in a length."""
    return points(ElementTree.fromstring(svg).get("width"))  # noqa: S314  (expat caps entity expansion, fetches nothing)


# --- joining documents ------------------------------------------------------------------------------------------------


def join(documents: Sequence[Pages]) -> engine.Typeset:
    """`documents` as one document, their pages in order, each as it was laid out (its size, its colours, its text):
    a brand's specimen in each of its modes.

    Returns:
        The joined document.
    """
    files = {f"{index}.pdf": pages.document.pdf() for index, pages in enumerate(documents)}
    placed = [
        f'#image("{index}.pdf", page: {page})'
        for index, pages in enumerate(documents)
        for page in range(1, pages.document.pages + 1)
    ]
    files["join.typ"] = (
        "#set page(width: auto, height: auto, margin: 0pt)\n" + "\n#pagebreak()\n".join(placed)
    ).encode()
    return engine.typeset("join.typ", files, [])
