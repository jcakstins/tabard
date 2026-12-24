"""Slide layouts: the TOML format that arranges one kind of slide, read and checked on its own (docs/design.md,
"Layouts").

A layout is a grid of named areas over the slide's content box, what each area takes and how it looks, and what sits
behind it (a background, shapes, the kit's art). The language is declarative: names, numbers and colours, nothing
evaluated. A value names something of the kit that reads the layout (a role, a type element, a space, a font role), or
opts in to a colour of its own (`#RRGGBB`); `Names` says what the kit allows and what an area takes when its file gives
nothing. The files beside this module are tabard's own layouts.

Dependency direction: the style layer, below `brand`, which reads every kit's layouts through `read` and checks each
`Layout.readable` pair in the kit's modes. It imports `errors` only.
"""

import functools
import re
import tomllib
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, cast

from .. import formats
from ..errors import InvalidError, unknown

__all__ = [
    "BUILT_IN",
    "EDGES",
    "FLOW",
    "FORMATS",
    "SAMPLE_PHOTO",
    "TITLES",
    "VARIANTS",
    "Area",
    "Art",
    "Layout",
    "Names",
    "Problems",
    "Readable",
    "read",
    "read_art",
]

BUILT_IN = Path(__file__).parent
"""The folder of tabard's own layouts: the slides every deck has, and a few more."""
SAMPLE_PHOTO = BUILT_IN / "sample-photo.svg"
"""A neutral picture standing in for a photo on a layout's sample slide: grey, so it says nothing about a kit's
colours."""
FORMATS = (1,)
"""The layout formats this tabard reads (`format` in a file)."""
KINDS = ("text", "image", "metrics", "deck")
"""What an area other than `title` and `body` takes (`takes`)."""
TITLE, BODY = "title", "body"
"""The area showing the slide's title and the one taking its items: known by their names, given no `takes`."""
WORDED = (TITLE, "text", "metrics", "deck", "report")
"""The kinds of area that set text of their own, and so take `size`, `color`, `font` (and on a slide `over`)."""
FACTS = ("title", "author", "date", "chapter")
"""What a `deck` area may show: the deck's title, author and date, and the number of the chapter a slide opens."""
ALIGNS = ("top-left", "top", "top-right", "left", "center", "right", "bottom-left", "bottom", "bottom-right")
"""Where an area's content sits in its box; a name without top or bottom sits at the theme's optical middle."""
PLACES: Mapping[str, str] = MappingProxyType(
    {
        "top-left": "at the top, left",
        "top": "at the top, centred across",
        "top-right": "at the top, right",
        "left": "at the optical middle (a little above centre), left",
        "center": "at the optical middle, centred across",
        "right": "at the optical middle, right",
        "bottom-left": "at the foot, left",
        "bottom": "at the foot, centred across",
        "bottom-right": "at the foot, right",
    }
)
"""Where each of `ALIGNS` sets an area's content, in words, for a layout's listing."""
CROPS = ("rect", "rounded", "circle")
SHAPES = ("rect", "circle")
FITS = ("cover", "contain")
"""How a picture of art fills its box: cut to cover it (the default), or whole inside it, at its own shape."""
VARIANTS: tuple[str, ...] = ("on-light", "on-dark")
"""The variants of a logo or a piece of art: for a light ground and for a dark one."""
RESERVED = ("layout", "notes")
"""Names an area cannot have: they are parameters of `Deck.slide`."""
LAYOUT_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
"""A layout's name (its file's name without `.toml`): lowercase words joined by hyphens, as a shell or URL writes it."""
AREA_NAME = re.compile(r"[a-z][a-z0-9_]*")
"""An area's name: a lowercase Python identifier, as `Deck.slide` takes it by keyword."""
HEX = re.compile(r"#[0-9A-Fa-f]{6}")
REACH = 1.0
"""How far a piece of art's box may reach past an edge of the slide or page, in shares of it: art bleeds off the edge,
cut at it, and a box far beyond is a slip, not a design."""
AUTO = "auto"
"""A row as tall as its content."""

MEDIA = ("slide", "page")
"""What a layout arranges: a slide (the default), or a page of a report."""
PAGE_KINDS = ("text", "image", "logo", "report", "flow")
"""What an area of a page layout takes: Markdown or an image by keyword, the kit's first logo, the report's facts, or
the report's flow of content (one area)."""
FLOW = "flow"
REGULAR = 400
"""The regular weight (CSS Fonts, OpenType usWeightClass): an area's text outside the heading font, a table's cells.
Typst draws text in an SVG image that asks for it with a variable font's default instance, so a variable font's
default must be this weight."""
REPORT_FACTS = ("title", "subtitle", "author", "date", "page")
"""What a page's `report` area may show: the report's title block's parts, and the page's number."""
TITLES = ("plain", "band", "cover")
"""How a page layout's first page opens its flow with the report's title block (`title`): on the paper, in a band
across it in `[cover]`'s colours, or on a page of its own in those colours, the content from the next."""
EDGES = ("top", "bottom")
"""Where a page area with no box sits (`edge`): in the running line in the page's top or bottom margin."""
LINE = ("left", "center", "right")
"""Where an area at an edge sits in its running line (`align`): at its start, its middle or its end."""
TOP = (
    "format",
    "medium",
    "description",
    "grid",
    "columns",
    "rows",
    "gap",
    "background",
    "art",
    "kit-art",
    "logo",
    "number",
    "areas",
)
PAGE_TOP = ("format", "medium", "description", "next", "title", "paper", "background", "art", "kit-art", "areas")
"""The keys of a page layout: no grid, no corner logo or number (areas place them); a page with a flow has the
paper's ground and the kit's paper, one without may name its own (`background`, `paper`)."""
FLOWING = ("next", "title")
"""The keys of a page layout that only a layout with a flow takes: the later pages, the title block."""
STILL = ("paper", "background")
"""The keys of a page layout that only a layout without a flow takes: what it is drawn for, its ground."""
ONLY: Mapping[str, str] = MappingProxyType(
    {
        "title": "how a report's flow opens",
        "next": "the pages a report's flow runs onto",
        "paper": "a document's page; a report runs on the kit's paper or the format it is given",
        "background": "a document's page; a report's content is set on the paper",
    }
)
"""What each of `FLOWING` and `STILL` is for, for the message."""
VOICE = ("align", "size", "color", "font", "weight")
PAGE_KEYS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "text": ("takes", "box", "edge", *VOICE, "fill", "optional", "text", "lines"),
        "report": ("takes", "box", "edge", *VOICE, "fill", "show"),
        "image": ("takes", "box", "optional"),
        "logo": ("takes", "box", "edge", "align", "logo"),
        FLOW: ("takes", "box"),
    }
)
"""The keys an area of each kind of a page layout takes."""
WORDS = ("size", "color", "font", "weight", "fill", "bleed", "over")
RULE = ("rule", "rule-length")
KEYS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        TITLE: ("align", "prompt", *RULE, *WORDS),
        BODY: ("align", "prompt", *RULE, "optional", "size"),
        "text": ("takes", "align", "prompt", *RULE, "optional", *WORDS),
        "metrics": ("takes", "align", "prompt", *RULE, "optional", *WORDS),
        "deck": ("takes", "align", "prompt", *RULE, "show", *WORDS),
        "image": ("takes", "align", "prompt", *RULE, "optional", "crop", "overlay", "overlay-opacity", "bleed"),
    }
)
"""The keys an area of each kind takes."""


@dataclass(frozen=True)
class Names:
    """What a layout may name in the kit that reads it, and what it takes from the kit when its file gives nothing:
    each default a role, a type element or a font role, as the kit's own styles name them."""

    roles: Collection[str]
    sizes: Collection[str]
    """The type elements."""
    spaces: Collection[str]
    fonts: Collection[str]
    """The font roles."""
    corners: Collection[str]
    """Where a logo may sit, `none` among them."""
    title: tuple[str, str, str]
    """A title's (size, colour, font)."""
    text: tuple[str, str, str]
    """A text or deck area's (size, colour, font)."""
    value: tuple[str, str, str]
    """A metric value's (size, colour, font)."""
    label: str
    """The colour of a metric's label and change."""
    number: str
    """The colour of the slide number."""
    running: tuple[str, str]
    """A page's running text's (size, colour): an area at a page's edge takes them."""
    heading_weight: int
    """The weight of headings: a page area set in the heading font takes it unless it names one."""
    logo: str
    """The logo's corner."""
    rule_length: float
    """A rule's length, as a share of its area's width."""
    opacity: float
    """How strongly a piece of art is drawn, 0 to 1."""


@dataclass(frozen=True)
class Area:
    """One named area of a layout: what it takes, where it sits and how it looks, every value given or taken from the
    kit (colours are roles or `#RRGGBB`)."""

    name: str
    takes: str
    """`title` (the slide's title), `body` (its items), `text`, `image`, `metrics` or `deck` (facts the deck fills)."""
    cells: tuple[int, int, int, int]
    """Its first row, first column, and how many rows and columns it spans, counted from 0; an area drawn `over`
    another has that area's cells."""
    optional: bool
    """Whether a slide may leave it empty (a title is always given; deck facts may be missing)."""
    align: str
    """Where its content sits in its box (`ALIGNS`)."""
    size: str
    """The type element of its text; for a metric, of the value (its label and change are captions); for a body, of
    its text items (a heading in one keeps its share of it)."""
    color: str
    """The colour of its text."""
    label: str
    """The colour of a metric's label and change: `color` when the layout sets one, else the kit's."""
    font: str
    """The font role of its text."""
    fill: str | None
    """A colour behind the area, its content inset by the `pad` space."""
    rule: str | None
    """The colour of a hairline just above the area's content, from its start."""
    rule_length: float
    """The rule's length, as a share of the area's width."""
    bleed: bool
    """Whether its image or fill runs to the slide's edge on each side where the area meets the grid's edge."""
    crop: str
    """An image's shape: rect, rounded (the `radius` space), circle (the largest in the area)."""
    overlay: str | None
    """A veil over an image, for text set on it."""
    overlay_opacity: float
    """How much of the image the veil covers, 0 to 1."""
    over: str | None
    """The image area this one is drawn over, on top, in that area's box."""
    show: tuple[str, ...]
    """The facts a deck area shows, a line each (`FACTS`); a page's report area, the report's (`REPORT_FACTS`)."""
    prompt: str
    """What a sample slide (a kit's specimen, a PowerPoint layout's placeholder) shows in the area for a person to
    replace: the file's `prompt`, else the area's name as a word ("Subtitle")."""
    box: tuple[float, float, float, float] | None = None
    """A page area's left, top, width and height in millimetres from the paper's top-left corner, as its file gives
    them (`on` places them on a paper). None on a slide, whose areas are in its grid."""
    weight: int = 400
    """The text weight: the kit's heading weight in the heading font, else regular, unless the area names one."""
    text: str | None = None
    """A page text area's own Markdown, shown when the report places none: a kit's address or legal line."""
    lines: int | None = None
    """How many of its text's first lines a page text area shows (a later page's header: the address's first)."""
    edge: str | None = None
    """A page area with no box: the edge whose running line it sits in (`EDGES`), at its start, middle or end
    (`align`, one of `LINE`)."""
    points: float | None = None
    """A page area's text size in points, given in place of a type element: the kit's own number (`size` is then
    the kit's default). None: `size`'s."""
    logo: str | None = None
    """A page logo area's logo, by its name in the kit's `[logos]`; None: the first."""

    def on(self, paper: tuple[float, float], margin: float, scale: float = 1.0) -> tuple[float, float, float, float]:
        """A page area's box on `paper` (its width and height in millimetres): left, top, width and height from the
        paper's top-left corner; a negative left or top counted from the right or bottom edge, a negative width or
        height reaching that far from it. A flow without a box: the paper less the kit's `margin` on each side. Its
        layout drawn for another paper: every length times `scale` (`Layout.scale`).

        Returns:
            The box, in millimetres.
        """
        return _on_paper((margin, margin, -margin, -margin) if self.box is None else self.box, paper, scale)

    def __str__(self) -> str:
        """The area as a line of its layout's listing: its name, what it takes, whether a slide may leave it out."""
        what = {
            TITLE: "the slide's title",
            BODY: "the slide's items, given after its title",
            "text": "text (Markdown)",
            "image": "an image (tb.image), cropped to fill the area, never stretched",
            "metrics": "tb.metric or tb.metrics",
            "deck": f"the deck's {' and '.join(self.show)} (the deck fills it)",
            "report": f"the report's {' and '.join(self.show)} (the report fills it)",
            "logo": f"the kit's {'first logo' if self.logo is None else f'logo {self.logo!r}'}, in its variant for the "
            "ground under it (filled for you)",
            FLOW: "what the report adds, page after page",
        }[self.takes]
        filled = self.takes in ("deck", "report", "logo", FLOW)
        edge = "" if self.edge is None else f", in the {self.edge} margin"
        return f"{self.name}: {what}{', optional' if self.optional and not filled else ''}{edge}"


@dataclass(frozen=True)
class Art:
    """A piece of art under every area: a picture of the kit (SVG, PNG, JPEG, WebP) by variant, or a shape in a colour;
    in its box, at its opacity."""

    asset: Mapping[str, str] | None
    """The picture to draw, by variant (`VARIANTS`): its path relative to the kit's folder, as `[logos]` names one."""
    shape: str | None
    """rect or circle (the largest circle in the box)."""
    color: str | None
    """A shape's colour."""
    box: tuple[float, float, float, float]
    """Left, top, width and height: a slide layout's and the kit's own in shares of the slide or paper, reaching past
    an edge by at most `REACH`; a page layout's in millimetres, as its areas' boxes (`mm`). Cut at the edge."""
    opacity: float
    """How strongly it is drawn: 0 (not at all) to 1."""
    mm: bool = False
    """Whether `box` is in millimetres (a page layout's art, read by its `medium`), else in shares."""
    fit: str = "cover"
    """A picture's fit (`FITS`): `cover` fills the box, cut to it; `contain` draws it whole at its own shape, centred
    in the box."""

    def on(self, paper: tuple[float, float], scale: float = 1.0) -> tuple[float, float, float, float]:
        """Its box on `paper` (its width and height; in millimetres for a box in millimetres): in shares, times the
        paper's sides; in millimetres, as an area's box (`Area.on`), every length times `scale` (`Layout.scale`).

        Returns:
            Its left, top, width and height from the paper's top-left corner, in the paper's unit.
        """
        if self.mm:
            return _on_paper(self.box, paper, scale)
        left, top, width, height = self.box
        return left * paper[0], top * paper[1], width * paper[0], height * paper[1]


@dataclass(frozen=True)
class Readable:
    """A text colour a layout sets and the ground it must read on (4.5:1): an area's fill, a band of the layout's art
    under it, the slide's or page's background, or a veil over a photo, the ground then at `veil` opacity over whatever
    colour the photo has beneath."""

    key: str
    """Where the text is set (`areas.<name>.color`, `number`), for the message."""
    text: str
    on: str
    """Where the ground is set (`background`, `areas.<name>.fill`, `areas.<photo>.overlay`), for the message."""
    ground: str
    veil: float = 1.0
    beneath: str | None = None
    """What the ground at `veil` opacity lies over, when the layout knows (the page's background, under a band of art);
    None: a photo of any colour."""


@dataclass(frozen=True, repr=False)
class Layout:
    """A slide layout: its grid, its areas in the file's order, and what sits behind and over them."""

    name: str
    description: str
    file: Path
    """The file it was read from, for messages."""
    columns: tuple[float, ...]
    """Each column's share of the width the gaps leave."""
    rows: tuple[float | None, ...]
    """Each row's share of the height the gaps and the content-tall rows leave; None: as tall as its content."""
    gap: str
    """The space between rows and between columns."""
    background: str
    art: tuple[Art, ...]
    kit_art: bool
    """Whether the kit's own art for slides (`[art] slide`) is drawn under the layout's."""
    logo: str
    """The logo's corner, or none."""
    number: bool
    """Whether the slide shows its number."""
    areas: Mapping[str, Area]
    readable: tuple[Readable, ...]
    """Every text colour the layout sets and the ground it sits on, to check in each of the kit's modes. A body's own
    elements are the kit's, and keep the page background they are checked on."""
    medium: str = "slide"
    """What it arranges: a slide, or a page of a report (`MEDIA`)."""
    next: str | None = None
    """A page layout's: the layout of the pages after its first; None: itself."""
    title: str | None = None
    """A page layout's: how its first page opens its flow with the report's title block (`TITLES`); None: it does not
    (its areas show the report's facts)."""
    paper: tuple[float, float] | None = None
    """A page layout's without a flow: the paper it is drawn for, its width and height in millimetres; on another its
    boxes and its text scale with it (`scale`; text never below the kit's minimum). None: the kit's paper, drawn as it
    is on any."""
    pixels: bool = False
    """Whether `paper` is a size in pixels (`formats.in_pixels`): a PNG of its page has exactly its pixels."""
    sizes: Mapping[str, float] = field(default_factory=lambda: MappingProxyType({}), compare=False)
    """The kit's type sizes on the layout's medium in points, by name (`Brand.size`), and its `minimum`, for the
    listing: the brand gives them; empty for a layout read on its own."""

    @property
    def flows(self) -> bool:
        """Whether a page layout has a flow: a report's page (the content runs in it), else a document's (its areas
        only)."""
        return any(area.takes == FLOW for area in self.areas.values())

    def scale(self, paper: tuple[float, float]) -> float:
        """How much a page layout's boxes and text grow (or shrink) on `paper` (its width and height in millimetres):
        as far as both sides of the paper it is drawn for allow; 1 for a layout drawn for any.

        Returns:
            The factor.
        """
        if self.paper is None:
            return 1.0
        return min(paper[0] / self.paper[0], paper[1] / self.paper[1])

    def band(self, area: Area, paper: tuple[float, float], margin: float) -> tuple[int, Art] | None:
        """The band a page layout's `area` sits on: the topmost rectangle of the layout's art (its index and the art)
        whose box holds the area's whole box. A shape that holds only part of it is not under it: its text is read on
        what holds all of it. An area in a margin's line (`edge`) has no box, so no band.

        Returns:
            The band, or None.
        """
        if area.edge is not None:
            return None
        left, top, width, height = area.on(paper, margin, self.scale(paper))
        for index in reversed(range(len(self.art))):
            piece = self.art[index]
            if piece.shape != "rect":
                continue
            x, y, across, down = piece.on(paper, self.scale(paper))
            if x <= left and y <= top and left + width <= x + across and top + height <= y + down:
                return index, piece
        return None

    def reads(self, paper: tuple[float, float], margin: float) -> tuple[Readable, ...]:
        """Every text colour the layout sets and the ground it sits on, to check in each of the kit's modes: for a
        page layout on `paper` (its width and height) the band under an area counts (`band`), as does an area's fill.

        Returns:
            The pairs, in the areas' order.
        """
        if self.medium != "page":
            return self.readable
        return tuple(_readable(self.areas, self.background, None, lambda area: self.band(area, paper, margin)))

    def off(self, paper: tuple[float, float], margin: float) -> list[str]:
        """Each area of a page layout with a box that runs off `paper` (its width and height, and the kit's `margin`,
        in millimetres).

        Returns:
            A line for each, naming its key; none when every box is on the paper.
        """
        lines = []
        for area in self.areas.values():
            left, top, width, height = area.on(paper, margin, self.scale(paper))
            if area.edge is None and (left < 0 or top < 0 or left + width > paper[0] or top + height > paper[1]):
                lines.append(
                    f"areas.{area.name}.box {list(area.box or ())} runs off the paper ({paper[0]:g} by {paper[1]:g} mm)"
                )
        return lines + self._astray(paper)

    def _astray(self, paper: tuple[float, float]) -> list[str]:
        """Each piece of a page layout's art that would not show as meant on `paper` (its width and height in
        millimetres): a box in shares of the paper, as page art was before it was in millimetres (every value within
        what a box in shares could be, -`REACH` to 1 + `REACH`), which would draw a speck at the corner, named in
        millimetres on this paper; a box wholly off the paper, a slip. Art may run off an edge, into a bleed.

        Returns:
            A line for each, naming its key; none when every piece shows.
        """
        lines = []
        for index, piece in enumerate(self.art):
            key, size = f"art[{index}].box {list(piece.box)}", f"({paper[0]:g} by {paper[1]:g} mm)"
            if all(-REACH <= side <= 1 + REACH for side in piece.box):
                left, top, width, height = (
                    share * side for share, side in zip(piece.box, (*paper, *paper), strict=True)
                )
                # a box past the left or top edge starts at it: art at an edge runs into a bleed
                box = (max(left, 0), max(top, 0), width + min(left, 0), height + min(top, 0))
                past = (
                    " (from the edge it reached past: art at an edge runs into a bleed)" if min(left, top) < 0 else ""
                )
                lines.append(
                    f"{key} reads as shares of the paper, but a page layout's art is boxed in millimetres, as its "
                    f"areas are: on its paper {size} write box = [{', '.join(f'{round(side, 2):g}' for side in box)}]"
                    f"{past}"
                )
            elif not _meet(piece.on(paper, self.scale(paper)), (0.0, 0.0, *paper)):
                lines.append(f"{key} lies wholly off the paper {size}")
        return lines

    def crowding(self, paper: tuple[float, float], margin: float, gap: float) -> list[str]:
        """What comes within `gap` of a page layout's flow on `paper` (its width and height, the kit's `margin` and
        `gap`, all in millimetres): each other area with a box, and each piece of the layout's own art beside the flow
        (art under it is its ground).

        Returns:
            A line for each, naming its key; none when the flow keeps its gap.
        """
        flowing = next(area for area in self.areas.values() if area.takes == FLOW)
        flow = flowing.on(paper, margin)
        left, top, width, height = flow
        clear = (left - gap, top - gap, left + width + gap, top + height + gap)  # what nothing else may reach into
        beside = [
            (f"areas.{area.name}.box {list(cast(tuple[float, ...], area.box))}", area.on(paper, margin))
            for area in self.areas.values()
            if area.takes != FLOW and area.edge is None
        ]
        for index, piece in enumerate(self.art):
            box = piece.on(paper)
            if not _meet(box, (left, top, left + width, top + height)):
                beside.append((f"art[{index}].box {list(piece.box)}", box))
        # what starts above the flow (a logo, an address at the top) is cleared by starting the flow under it: its left,
        # right and foot kept, as the later pages' must match them
        right, foot = paper[0] - left - width, paper[1] - top - height
        return [
            f"{what} comes within {gap:g} mm ([space.page] gap) of the flow's box {list(flow)}: keep that gap between "
            "them"
            + (
                f", or start the flow under it: areas.{flowing.name}.box = "
                f"[{', '.join(f'{round(side, 2):g}' for side in (left, box[1] + box[3] + gap, -right, -foot))}]"
                if box[1] < top
                else ""
            )
            for what, box in beside
            if _meet(box, clear)
        ]

    def __str__(self) -> str:
        """The layout as an agent reads it: its areas (what each takes, box, size in points, align), paper and art."""
        lines = [f"{self.name}: {self.description}"]
        if self.medium == "page":
            lines.append(
                "  (boxes: left, top, width, height in mm from the paper's top-left corner; a negative left or top "
                "counts from the right or bottom edge, a negative width or height stops that far from it)"
            )
        for area in self.areas.values():
            lines += [f"  {area}", f"      {self._placed(area)}"]
        minimum = f", text never below {self.sizes['minimum']:g} pt" if "minimum" in self.sizes else ""
        if self.medium == "page" and self.flows:
            lines.append(f"  (a report's page layout; the pages after the first: {self.next or self.name})")
        elif self.medium == "page":
            drawn = "the kit's paper" if self.paper is None else f"{self.paper[0]:g} by {self.paper[1]:g} mm"
            lines.append(
                f"  (a document's page layout, Document.page(layout={self.name!r}, ...), drawn for {drawn}; on "
                f"another paper its boxes and text scale with it{minimum})"
            )
        elif TITLE not in self.areas:
            lines.append("  (the title names the slide; this layout does not show it)")
        if self.art:
            pieces = "1 piece" if len(self.art) == 1 else f"{len(self.art)} pieces"
            boxed = (
                "boxed in mm as the areas are, scaled with them; a box may run off an edge, into a bleed, and is cut "
                "at it"
                if self.medium == "page"
                else f"boxes in shares of the slide; a box may reach past an edge by up to {REACH:g} times the "
                "slide's size and is cut at it"
            )
            lines.append(f"  (art: {pieces} behind the areas, {boxed})")
        return "\n".join(lines)

    def _placed(self, area: Area) -> str:
        """Where `area` sits and how its text is set, for the listing: its box or grid cell, size and align."""
        if area.edge is not None:
            where = f"in the {area.edge} margin's running line"
        elif area.box is not None:
            left, top, width, height = area.box
            where = f"box {left:g}, {top:g}, {width:g} x {height:g} mm"
        else:
            row, column, rows, columns = area.cells
            spans = "".join(f", {count} {name}s" for count, name in ((rows, "row"), (columns, "column")) if count > 1)
            where = f"grid row {row + 1}, column {column + 1}{spans}"
        size = ""
        if area.takes in WORDED and area.points is not None:
            size = f"; size {area.points:g} pt"
        elif area.takes in WORDED:
            points = f" = {self.sizes[area.size]:.1f} pt" if area.size in self.sizes else ""
            size = f"; size {area.size}{points}"
        return f"{where}{size}; align {area.align}: {PLACES[area.align]}"

    def __repr__(self) -> str:
        """The layout as one line: its name and its areas' names; `print(layout)` says what each takes."""
        return f"Layout({self.name!r}, areas: {', '.join(self.areas)})"


class Problems(Exception):  # noqa: N818  (a file's problems, each naming its key; `brand` reports them with the kit's)
    """Every problem of one layout file, each a line naming the file and the key."""

    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems: tuple[str, ...] = tuple(problems)


def read(file: Path, names: Names) -> Layout:
    """The layout in `file`, its names checked against what the kit allows, what it leaves out taken from the kit.

    Returns:
        The layout.

    Raises:
        Problems: the file fails a check: every problem, each naming the file and the key.
    """
    reader = _Reader(names)
    layout = reader.layout(file)
    if reader.problems:
        raise Problems([f"{file}: {problem}" for problem in reader.problems])
    return layout


def read_art(key: str, value: object, names: Names) -> tuple[Art, ...]:
    """The art at `key` of a kit's file (a list of tables, `[[art.slide]]`), read as a layout's `[[art]]` is.

    Returns:
        The pieces, in order.

    Raises:
        Problems: the art fails a check: every problem, each naming its key.
    """
    reader = _Reader(names)
    pieces = tuple(reader.art(key, value))
    if reader.problems:
        raise Problems(reader.problems)
    return pieces


class _Stop(Exception):  # noqa: N818  (internal: ends the check of one value; its problem is kept)
    pass


type _Cells = Mapping[str, tuple[int, int, int, int]]


class _Reader:
    """Reads one file, collecting every problem; a value that fails is replaced by a stand-in so the rest is read."""

    def __init__(self, names: Names) -> None:
        self.names = names
        self.problems: list[str] = []

    def fail(self, message: str) -> _Stop:
        self.problems.append(message)
        return _Stop()

    def check[T](self, work: Callable[..., T], *args: Any, otherwise: T) -> T:
        """`work(*args)`, or `otherwise` when it fails (its problem is kept)."""
        try:
            return work(*args)
        except _Stop:
            return otherwise

    def keys(self, key: str, table: object, allowed: Collection[str] | None) -> Mapping[str, Any]:
        """The table at `key` without the keys not `allowed` (any when None), each of those a problem."""
        if not isinstance(table, dict):
            raise self.fail(f"{key} must be a table, not {table!r}")
        unknown_keys = [name for name in table if allowed is not None and name not in allowed]
        for name in unknown_keys:
            self.problems.append(unknown(f"{key} key" if key else "key", name, allowed or ()))
        return {name: value for name, value in table.items() if name not in unknown_keys}

    def choice(self, key: str, value: object, allowed: Collection[str]) -> str:
        if not isinstance(value, str) or value not in allowed:
            raise self.fail(unknown(key, value, allowed))
        return value

    def color(self, key: str, value: object) -> str:
        """A role of the kit, or a colour of the layout's own, `#RRGGBB`."""
        if isinstance(value, str) and HEX.fullmatch(value):
            return value.upper()
        if not isinstance(value, str) or value not in self.names.roles:
            raise self.fail(f"{unknown(key, value, self.names.roles)} (or a colour of the layout's own: '#RRGGBB')")
        return value

    def flag(self, key: str, value: object) -> bool:
        if not isinstance(value, bool):
            raise self.fail(f"{key} {value!r} must be true or false")
        return value

    def number(self, key: str, value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise self.fail(f"{key} {value!r} must be a number")
        return float(value)

    def share(self, key: str, value: object, *, above_zero: bool = False) -> float:
        """A number from 0 to 1; with `above_zero`, any number above 0 (a share of what is left, as a fraction)."""
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise self.fail(f"{key} {value!r} must be a number")
        if above_zero and value <= 0:
            raise self.fail(f"{key} {value!r} must be a number above 0")
        if not above_zero and not 0 <= value <= 1:
            raise self.fail(f"{key} {value!r} must be a number from 0 to 1")
        return float(value)

    def layout(self, file: Path) -> Layout:
        name = file.stem
        if not LAYOUT_NAME.fullmatch(name):
            self.problems.append(f"the file's name {name!r} must be lowercase words joined by hyphens")
        try:
            data = tomllib.loads(file.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
            raise Problems([f"{file}: not valid TOML: {error}"]) from error
        version = data.get("format")
        if version not in FORMATS:
            supported = ", ".join(map(str, FORMATS))
            if version is None:
                why = f"format is missing: write format = {FORMATS[-1]} at the top"
            elif isinstance(version, int) and not isinstance(version, bool) and version > FORMATS[-1]:
                why = f"format {version} is newer than this tabard reads ({supported}): upgrade tabard"
            else:
                why = f"format {version!r} is not one this tabard reads ({supported})"
            raise Problems([f"{file}: {why}"])
        if data.get("medium", "slide") == "page":
            return self.page(file, data)
        top = self.keys("", data, TOP)
        self.check(self.choice, "medium", top.get("medium", "slide"), MEDIA, otherwise="slide")
        description = self.description(top)
        grid: list[list[str]] = self.check(self.grid, top.get("grid"), otherwise=[])
        width, height = (len(grid[0]), len(grid)) if grid else (0, 0)
        cells = self.cells(grid)
        background = self.check(self.color, "background", top.get("background", "background"), otherwise="background")
        number = self.check(self.flag, "number", top.get("number", True), otherwise=True)
        areas = self.areas(top.get("areas", {}), cells, background)
        all_rows: tuple[float | None, ...] = (1.0,) * height
        rows = self.check(self.rows, top.get("rows"), height, otherwise=all_rows)
        for area in areas.values():
            first, span = area.cells[0], area.cells[2]
            if area.takes == "image" and all(share is None for share in rows[first : first + span]):
                self.problems.append(
                    f"areas.{area.name}: a picture needs a row that shares the slide's height, but every row it spans "
                    "is as tall as its content: give one of them a share"
                )
        return Layout(
            name=name,
            description=description,
            file=file,
            columns=self.check(self.columns, top.get("columns"), width, otherwise=(1.0,) * width),
            rows=rows,
            gap=self.check(self.choice, "gap", top.get("gap", "gap"), self.names.spaces, otherwise="gap"),
            background=background,
            art=tuple(self.art("art", top.get("art", []), layout=True)),
            kit_art=self.check(self.flag, "kit-art", top.get("kit-art", True), otherwise=True),
            logo=self.check(
                self.choice, "logo", top.get("logo", self.names.logo), self.names.corners, otherwise="none"
            ),
            number=number,
            areas=MappingProxyType(areas),
            readable=tuple(_readable(areas, background, self.names.number if number else None)),
        )

    def description(self, top: Mapping[str, Any]) -> str:
        description = top.get("description")
        if not isinstance(description, str) or not description.strip():
            self.problems.append(f"description must say in a sentence what the layout is for, not {description!r}")
        return str(description)

    def page(self, file: Path, data: Mapping[str, Any]) -> Layout:
        """A page layout: areas boxed on the paper, one of them the flow the report's content runs in."""
        top = self.keys("", data, PAGE_TOP)
        description = self.description(top)
        tables: Mapping[str, Any] = self.check(self.keys, "areas", top.get("areas", {}), None, otherwise={})
        areas = {
            name: area
            for name, table in tables.items()
            if (area := self.check(self.page_area, name, table, otherwise=None)) is not None
        }
        flows = [name for name, area in areas.items() if area.takes == FLOW]
        if len(flows) > 1:
            self.problems.append(
                f'areas: a page layout has at most one area that takes = "flow", where the report\'s content runs, not '
                f"{len(flows)} ({', '.join(flows)})"
            )
        for key in FLOWING if not flows else STILL:
            if key in top:
                self.problems.append(
                    f"{key}: {ONLY[key]}, so a page layout {'with' if flows else 'without'} a flow has none"
                )
        for area in areas.values():
            if area.edge is not None and not flows:
                self.problems.append(
                    f"areas.{area.name}.edge: an edge's line is in a flow's margin; give the area a box, or for a "
                    'report\'s pages give the layout an area that takes = "flow"'
                )
            if area.fill is not None and flows:
                self.problems.append(
                    f"areas.{area.name}.fill: a document's page fills an area; a report's content is set on the paper"
                )
        paper = self.check(self.paper, "paper", top["paper"], otherwise=None) if "paper" in top else None
        background = self.check(self.color, "background", top.get("background", "background"), otherwise="background")
        follows = top.get("next")
        if follows is not None and not (isinstance(follows, str) and LAYOUT_NAME.fullmatch(follows)):
            self.problems.append(f"next must name a page layout (lowercase words joined by hyphens), not {follows!r}")
            follows = None
        return Layout(
            name=file.stem,
            description=description,
            file=file,
            columns=(),
            rows=(),
            gap="gap",
            background=background,
            art=tuple(self.art("art", top.get("art", []), mm=True, layout=True)),
            kit_art=self.check(self.flag, "kit-art", top.get("kit-art", True), otherwise=True),
            logo="none",
            number=False,
            areas=MappingProxyType(areas),
            readable=tuple(_readable(areas, background, None)),
            medium="page",
            next=follows,
            title=self.check(self.choice, "title", top["title"], TITLES, otherwise=None) if "title" in top else None,
            paper=paper,
            pixels=paper is not None and formats.in_pixels(top["paper"]),
        )

    def paper(self, key: str, value: object) -> tuple[float, float]:
        """A format (`formats.size`).

        Returns:
            Its width and height, in millimetres.
        """
        try:
            return formats.size(cast(str, value), key=key)
        except (InvalidError, TypeError) as error:
            raise self.fail(str(error)) from None

    def page_area(self, name: str, table: object) -> Area:
        key = f"areas.{name}"
        if not AREA_NAME.fullmatch(name):
            raise self.fail(f"{key}: an area's name is a lowercase identifier (a keyword of Report.place)")
        if not isinstance(table, dict) or "takes" not in table:
            raise self.fail(f"{key} needs takes: one of {', '.join(PAGE_KINDS)}")
        kind = self.choice(f"{key}.takes", table["takes"], PAGE_KINDS)
        given = self.keys(key, table, PAGE_KEYS[kind])
        if "box" in given and "edge" in given:
            raise self.fail(f"{key} takes a box or an edge, not both")
        if "box" not in given and "edge" not in given and kind != FLOW:
            edged = "edge" in PAGE_KEYS[kind]
            or_edge = ", or an edge (top, bottom) to sit in the running line in that margin" if edged else ""
            raise self.fail(f"{key} needs a box, [left, top, width, height] in millimetres{or_edge}")
        edge = self.check(self.choice, f"{key}.edge", given["edge"], EDGES, otherwise=None) if "edge" in given else None
        size, color, font = self.names.text
        if edge is not None:
            size, color = self.names.running
        aligns, place = (LINE, "left") if edge is not None else (ALIGNS, "top-left")
        own = self.check(self.text, f"{key}.text", given["text"], otherwise=None) if "text" in given else None
        font = self.check(self.choice, f"{key}.font", given.get("font", font), self.names.fonts, otherwise=font)
        optional = self.check(self.flag, f"{key}.optional", given.get("optional", False), otherwise=False)
        named = given.get("size", size)
        numbered = isinstance(named, int | float) and not isinstance(named, bool)  # the kit's own size, in points
        points = self.check(self.points, f"{key}.size", named, otherwise=None) if numbered else None
        return Area(
            name=name,
            takes=kind,
            cells=(0, 0, 0, 0),
            # what the report fills, and text with its own, need nothing placed
            optional=kind in ("report", "logo", FLOW) or own is not None or optional,
            align=self.check(self.choice, f"{key}.align", given.get("align", place), aligns, otherwise=place),
            size=size if numbered else self.check(self.size, f"{key}.size", named, otherwise=size),
            color=self.check(self.color, f"{key}.color", given.get("color", color), otherwise=color),
            label=color,
            font=font,
            fill=self.check(self.color, f"{key}.fill", given["fill"], otherwise=None) if "fill" in given else None,
            rule=None,
            rule_length=1.0,
            bleed=False,
            crop="rect",
            overlay=None,
            overlay_opacity=1.0,
            over=None,
            show=tuple(self.check(self.facts, key, given.get("show"), otherwise=())) if kind == "report" else (),
            prompt=name.replace("_", " ").capitalize(),
            box=self.check(self.box, f"{key}.box", given["box"], otherwise=(0.0, 0.0, 1.0, 1.0))
            if "box" in given
            else None,
            weight=self.voice_weight(key, given, font),
            text=own,
            lines=self.check(self.count, f"{key}.lines", given["lines"], otherwise=None) if "lines" in given else None,
            edge=edge,
            points=points,
            logo=self.check(self.words, f"{key}.logo", given["logo"], otherwise=None) if "logo" in given else None,
        )

    def size(self, key: str, value: object) -> str:
        """A page area's type element of the kit (a number, its size in points, is read by `points`)."""
        if not isinstance(value, str) or value not in self.names.sizes:
            raise self.fail(f"{unknown(key, value, self.names.sizes)} (or a size in points, such as 12)")
        return value

    def points(self, key: str, value: float) -> float:
        """A page area's size in points: a number above 0."""
        if value <= 0:
            raise self.fail(f"{key} {value!r} must be a size in points, above 0")
        return float(value)

    def box(self, key: str, value: object) -> tuple[float, float, float, float]:
        """A box in millimetres; a negative left or top counts from the right or bottom edge, a negative width or
        height reaches that far from it.

        Returns:
            Its left, top, width and height, as the file gives them.
        """
        numbers = isinstance(value, list) and all(
            isinstance(part, int | float) and not isinstance(part, bool) for part in value
        )
        if not numbers or len(cast(list[float], value)) != 4:
            raise self.fail(f"{key} must be [left, top, width, height] in millimetres, not {value!r}")
        left, top, width, height = (float(part) for part in cast(list[float], value))
        if not width or not height:
            raise self.fail(f"{key} {value!r}: its width and height cannot be 0")
        return left, top, width, height

    def weight(self, key: str, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not 100 <= value <= 900:
            raise self.fail(f"{key} {value!r} must be a font weight, a whole number from 100 to 900 (400 regular)")
        return value

    def voice_weight(self, key: str, given: Mapping[str, Any], font: str) -> int:
        """An area's text weight: its `weight`, else the kit's heading weight in the heading font and regular in any
        other.

        Returns:
            The weight, 100 to 900.
        """
        fallback = self.names.heading_weight if font == "heading" else REGULAR
        return self.check(self.weight, f"{key}.weight", given.get("weight", fallback), otherwise=fallback)

    def count(self, key: str, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise self.fail(f"{key} {value!r} must be a whole number, 1 or more")
        return value

    def text(self, key: str, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise self.fail(f"{key} must be Markdown text, not {value!r}")
        return value

    def facts(self, key: str, value: object) -> list[str]:
        if not isinstance(value, list) or not value:
            raise self.fail(f"{key}.show must list what the report shows: some of {', '.join(REPORT_FACTS)}")
        return [self.choice(f"{key}.show[{index}]", item, REPORT_FACTS) for index, item in enumerate(value)]

    def grid(self, grid: object) -> list[list[str]]:
        """The grid's rows of names, every row as long as the first."""
        if not isinstance(grid, list) or not grid or not all(isinstance(row, str) and row.split() for row in grid):
            raise self.fail(f"grid must be a list of rows, each a string of area names, not {grid!r}")
        rows = [row.split() for row in grid]
        if any(len(row) != len(rows[0]) for row in rows):
            raise self.fail(f"grid rows must name as many cells each, not {[len(row) for row in rows]}")
        return rows

    def cells(self, grid: list[list[str]]) -> dict[str, tuple[int, int, int, int]]:
        """Each name's cells (first row, first column, rows, columns), each one rectangle."""
        found: dict[str, list[tuple[int, int]]] = {}
        for y, row in enumerate(grid):
            for x, name in enumerate(row):
                if name != ".":
                    found.setdefault(name, []).append((y, x))
        cells = {}
        for name, places in found.items():
            ys, xs = [y for y, _ in places], [x for _, x in places]
            top, left, rows, columns = min(ys), min(xs), max(ys) - min(ys) + 1, max(xs) - min(xs) + 1
            if len(places) != rows * columns:
                self.problems.append(f"grid: area {name!r} is not one rectangle of cells")
            cells[name] = (top, left, rows, columns)
        return cells

    def columns(self, value: object, count: int) -> tuple[float, ...]:
        if value is None:
            return (1.0,) * count
        if not isinstance(value, list) or len(value) != count:
            raise self.fail(f"columns must be a list of {count} shares, one per grid column, not {value!r}")
        return tuple(self.share(f"columns[{index}]", item, above_zero=True) for index, item in enumerate(value))

    def rows(self, value: object, count: int) -> tuple[float | None, ...]:
        if value is None:
            return (1.0,) * count
        if not isinstance(value, list) or len(value) != count:
            raise self.fail(f"rows must be a list of {count} shares or 'auto', one per grid row, not {value!r}")
        return tuple(
            None if item == AUTO else self.share(f"rows[{index}]", item, above_zero=True)
            for index, item in enumerate(value)
        )

    def art(self, key: str, value: object, *, mm: bool = False, layout: bool = False) -> Iterator[Art]:
        """The art at `key`, boxed in millimetres when `mm`, else in shares; a layout's own may set its `fit`."""
        if not isinstance(value, list):
            self.problems.append(f"{key} must be a list of tables ([[{key}]]), not {value!r}")
            return
        read = functools.partial(self.piece, mm=mm, layout=layout)
        for index, table in enumerate(value):
            piece = self.check(read, f"{key}[{index}]", table, otherwise=None)
            if piece is not None:
                yield piece

    def piece(self, key: str, table: object, *, mm: bool, layout: bool) -> Art:
        given = self.keys(key, table, ("asset", "shape", "color", "box", "opacity", *(("fit",) if layout else ())))
        if ("asset" in given) == ("shape" in given):
            raise self.fail(f"{key} takes an asset (a picture of the kit) or a shape (rect, circle), not both")
        box = self.box(f"{key}.box", given.get("box")) if mm else self.shares(f"{key}.box", given.get("box"))
        opacity = self.share(f"{key}.opacity", given.get("opacity", self.names.opacity))
        if "shape" in given:
            shape = self.choice(f"{key}.shape", given["shape"], SHAPES)
            if "color" not in given:
                raise self.fail(f"{key} draws a {shape}: give it a color")
            if "fit" in given:
                raise self.fail(f"{key}.fit: only a picture of art has a fit, not a {shape}")
            return Art(None, shape, self.color(f"{key}.color", given["color"]), box, opacity, mm=mm)
        if "color" in given:
            raise self.fail(f"{key}.color colours a shape; an asset has colours of its own")
        fit = self.choice(f"{key}.fit", given.get("fit", FITS[0]), FITS)
        asset = given["asset"]
        variants = (
            dict.fromkeys(VARIANTS, asset) if isinstance(asset, str) else self.keys(f"{key}.asset", asset, VARIANTS)
        )
        if not variants or not all(isinstance(part, str) for part in variants.values()):
            raise self.fail(f"{key}.asset must name a picture of the kit, or one per variant, not {asset!r}")
        return Art(MappingProxyType(dict(variants)), None, None, box, opacity, mm=mm, fit=fit)

    def shares(self, key: str, box: object) -> tuple[float, float, float, float]:
        """A box in shares of the slide or page: on it in part, reaching past an edge by at most `REACH`.

        Returns:
            Its left, top, width and height.
        """
        if not isinstance(box, list) or len(box) != 4:
            raise self.fail(f"{key} must be [left, top, width, height] in shares of the slide or page, not {box!r}")
        left, top = (self.number(f"{key}[{index}]", part) for index, part in enumerate(box[:2]))
        width, height = (self.share(f"{key}[{index + 2}]", part, above_zero=True) for index, part in enumerate(box[2:]))
        if min(left, top) < -REACH or max(left + width, top + height) > 1 + REACH:
            raise self.fail(
                f"{key} {box!r} reaches too far off the slide or page: each edge at most {REACH:g} of it past its "
                f"own (left and top from {-REACH:g}, left + width and top + height up to {1 + REACH:g})"
            )
        if left >= 1 or top >= 1 or left + width <= 0 or top + height <= 0:
            raise self.fail(f"{key} {box!r} lies wholly off the slide or page: give it a part on it")
        return left, top, width, height

    def areas(self, value: object, cells: _Cells, background: str) -> dict[str, Area]:
        given: Mapping[str, Any] = self.check(self.keys, "areas", value, None, otherwise={})
        tables = {
            name: table
            for name, table in given.items()
            if self.check(self.keys, f"areas.{name}", table, None, otherwise=None) is not None
        }
        if not tables:
            self.problems.append("areas: a layout needs at least one area, [areas.<name>]")
        for name in cells:
            if name not in tables:
                self.problems.append(f"grid names area {name!r}, which has no [areas.{name}]")
        kinds = {
            name: kind for name, table in tables.items() if (kind := self.check(self.kind, name, table, otherwise=None))
        }
        return {
            name: area
            for name in kinds
            if (area := self.check(self.area, name, tables, kinds, cells, background, otherwise=None)) is not None
        }

    def kind(self, name: str, table: Mapping[str, Any]) -> str:
        """The area's kind: by its name for a title or a body, else its `takes`."""
        if not AREA_NAME.fullmatch(name) or name in RESERVED:
            raise self.fail(
                f"areas.{name}: an area's name is a lowercase identifier (a keyword of Deck.slide), "
                f"and not {' or '.join(RESERVED)}"
            )
        if name in (TITLE, BODY):
            if "takes" in table:
                raise self.fail(f"areas.{name} takes the slide's {'title' if name == TITLE else 'items'}: drop takes")
            return name
        if "takes" not in table:
            raise self.fail(f"areas.{name} needs takes: one of {', '.join(KINDS)}")
        return self.choice(f"areas.{name}.takes", table["takes"], KINDS)

    def area(
        self, name: str, tables: Mapping[str, Any], kinds: Mapping[str, str], cells: _Cells, background: str
    ) -> Area:
        kind, key, names = kinds[name], f"areas.{name}", self.names
        given = self.keys(key, tables[name], KEYS[kinds[name]])
        over = given.get("over")
        if over is not None:
            if name in cells:
                raise self.fail(f"{key}.over: an area drawn over another is not in the grid; drop {name!r} from it")
            images = [other for other, other_kind in kinds.items() if other_kind == "image" and other in cells]
            if over not in images:
                raise self.fail(unknown(f"{key}.over", over, images) if images else f"{key}.over: no image area")
            place = cells[over]
        elif name in cells:
            place = cells[name]
        else:
            raise self.fail(f"{key}: area {name!r} is neither in the grid nor over an image area")
        if kind == BODY and background != "background":
            raise self.fail(
                f"{key} sits on the slide's background {background!r}, but a body's elements are made for the page's "
                "own: keep background = 'background', or give the content text, image or metrics areas"
            )
        fill = self.check(self.color, f"{key}.fill", given["fill"], otherwise=None) if "fill" in given else None
        bleed = self.check(self.flag, f"{key}.bleed", given.get("bleed", False), otherwise=False)
        if bleed and kind != "image" and fill is None:
            self.problems.append(f"{key}.bleed: only an image or a fill runs to the edge; give the area a fill")
        overlay = (
            self.check(self.color, f"{key}.overlay", given["overlay"], otherwise=None) if "overlay" in given else None
        )
        if "rule-length" in given and "rule" not in given:
            self.problems.append(f"{key}.rule-length sizes a rule: give the area a rule")
        if ("overlay" in given) != ("overlay-opacity" in given):
            self.problems.append(f"{key}: overlay and overlay-opacity go together: the veil's colour and how much")
        if over is not None and fill is None and "overlay" not in tables[over]:
            self.problems.append(
                f"{key} is set on photo {over!r}, which has no overlay: give {over!r} an overlay and an "
                "overlay-opacity, so the text reads on any photo"
            )
        size, color, font = names.title if kind == TITLE else names.value if kind == "metrics" else names.text
        own = self.check(self.color, f"{key}.color", given["color"], otherwise=None) if "color" in given else None
        return Area(
            name=name,
            takes=kind,
            cells=place,
            optional=kind == "deck"
            or self.check(self.flag, f"{key}.optional", given.get("optional", False), otherwise=False),
            align=self.check(self.choice, f"{key}.align", given.get("align", "top-left"), ALIGNS, otherwise="top-left"),
            size=self.check(self.choice, f"{key}.size", given.get("size", size), names.sizes, otherwise=size),
            color=own or color,
            label=own or names.label,
            font=(
                voice := self.check(self.choice, f"{key}.font", given.get("font", font), names.fonts, otherwise=font)
            ),
            weight=self.voice_weight(key, given, voice),
            fill=fill,
            rule=self.check(self.color, f"{key}.rule", given["rule"], otherwise=None) if "rule" in given else None,
            rule_length=self.check(
                self.share, f"{key}.rule-length", given.get("rule-length", names.rule_length), otherwise=1.0
            ),
            bleed=bleed,
            crop=self.check(self.choice, f"{key}.crop", given.get("crop", "rect"), CROPS, otherwise="rect"),
            overlay=overlay,
            overlay_opacity=self.check(
                self.share, f"{key}.overlay-opacity", given.get("overlay-opacity", 1.0), otherwise=1.0
            ),
            over=over,
            show=tuple(self.check(self.show, key, given.get("show"), otherwise=())) if kind == "deck" else (),
            prompt=self.check(
                self.words, f"{key}.prompt", given.get("prompt", name.replace("_", " ").capitalize()), otherwise=name
            ),
        )

    def words(self, key: str, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise self.fail(f"{key} must be words, not {value!r}")
        return value

    def show(self, key: str, value: object) -> list[str]:
        if not isinstance(value, list) or not value:
            raise self.fail(f"{key}.show must list what the deck shows: some of {', '.join(FACTS)}")
        return [self.choice(f"{key}.show[{index}]", item, FACTS) for index, item in enumerate(value)]


def _on_paper(
    box: tuple[float, float, float, float], paper: tuple[float, float], scale: float
) -> tuple[float, float, float, float]:
    """`box` (millimetres, as a page layout gives it) on `paper` (`Area.on`): every length times `scale`, then a
    negative left or top counted from the right or bottom edge, a negative width or height reaching that far from it.

    Returns:
        Its left, top, width and height from the paper's top-left corner, in millimetres.
    """
    left, top, width, height = (side * scale for side in box)
    left, top = paper[0] + left if left < 0 else left, paper[1] + top if top < 0 else top
    return (
        left,
        top,
        paper[0] + width - left if width < 0 else width,
        paper[1] + height - top if height < 0 else height,
    )


def _meet(box: tuple[float, float, float, float], edges: tuple[float, float, float, float]) -> bool:
    """Whether `box` (left, top, width, height) reaches into the rectangle `edges` (left, top, right, bottom).

    Returns:
        True when they share more than an edge.
    """
    left, top, width, height = box
    return left < edges[2] and left + width > edges[0] and top < edges[3] and top + height > edges[1]


def _readable(
    areas: Mapping[str, Area],
    background: str,
    number: str | None,
    band: Callable[[Area], tuple[int, Art] | None] = lambda area: None,
) -> Iterator[Readable]:
    """Every text colour the areas set with its ground: the area's fill, else the band of art it sits on (`band`),
    else a veil over the photo it is set on, else the slide's or page's background; and the slide number's, when it
    shows.

    Yields:
        The pairs, in the areas' order, the number last.
    """
    for area in areas.values():
        if area.takes not in WORDED:
            continue
        under = areas.get(area.over) if area.over else None
        key = f"areas.{area.name}.color"
        for text in dict.fromkeys((area.color, area.label) if area.takes == "metrics" else (area.color,)):
            if area.fill is not None:
                yield Readable(key, text, f"areas.{area.name}.fill", area.fill)
            elif (held := band(area)) is not None:
                index, piece = held
                yield Readable(key, text, f"art[{index}]", cast(str, piece.color), piece.opacity, beneath=background)
            elif under is not None and under.overlay is not None:
                yield Readable(key, text, f"areas.{under.name}.overlay", under.overlay, under.overlay_opacity)
            else:
                yield Readable(key, text, "background", background)
    if number is not None:
        yield Readable("number", number, "background", background)
