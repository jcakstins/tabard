"""A deck as a PowerPoint file: the brand as its theme, each of the brand's layouts as a slide layout, each slide's
text and tables as native objects at the boxes Typst measured for the PDF, figures as pictures (docs/design.md,
"Office: PowerPoint and Word").

Dependency direction: the write layer, beside `slideshow`. It imports `ooxml`, `pages`, `blocks`, `layouts`, `brand`
and `engine`.
"""

import functools
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

from .. import engine, markers
from ..blocks import (
    ENTRY_HANG,
    MARKERS,
    POINTS_PER_MM,
    Card,
    CodeBlock,
    Columns,
    Equation,
    FigureBlock,
    Front,
    Heading,
    Image,
    ListBlock,
    Marker,
    Metric,
    Metrics,
    Note,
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
    prose,
    top_level,
)
from ..brand import RASTERS, Brand, as_svg, variant
from ..errors import InvalidError
from ..layouts import BODY, TITLE, Layout
from ..pages import Box, Laid, Pages, Placed, Region, Sheet, Spot, Voice
from ..problems import INLINE_MATHS, NO_MASTER_LOGO, Problem
from .ooxml import (
    RECTANGLE,
    RELATIONSHIPS,
    Package,
    attribute,
    blip,
    cell_margin,
    emu,
    fitted,
    pictures_of_maths,
    pitch,
    share,
    slots,
    text,
    theme,
    typeface,
)

__all__ = ["SIDES", "check_paper", "write", "write_pages"]

DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"
PRESENTATION = "http://schemas.openxmlformats.org/presentationml/2006/main"
NAMESPACES = f'xmlns:a="{DRAWING}" xmlns:r="{RELATIONSHIPS}" xmlns:p="{PRESENTATION}"'
CONTENT = "application/vnd.openxmlformats-officedocument.presentationml"
THEME = "application/vnd.openxmlformats-officedocument.theme+xml"
MASTER = "ppt/slideMasters/slideMaster1.xml"
"""The slide master's part: the deck's one."""
MASTER_ID = 2**31
"""The id of the slide master; its layouts' ids follow (ECMA-376 Part 1, 19.7.17: at least 2^31)."""
FIRST_SLIDE = 256
"""The id of the first slide (ECMA-376 Part 1, 19.7.13: at least 256)."""
NOTES_SIZE = (6858000, 9144000)
"""A notes page's size in EMU: PowerPoint's own, 7.5 by 10 inches."""
NO_STYLE = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
"""PowerPoint's built-in table style "No Style, No Grid": a table's look is its cells' own."""
NUMBER_FIELD = "{5A6F3D2B-9C41-4E87-B2D0-7F1C6A3E8B54}"
"""The id of the slide-number field (any GUID; ECMA-376 Part 1, 21.1.2.2.4)."""
SCHEME = {"dk1": "tx1", "lt1": "bg1", "dk2": "tx2", "lt2": "bg2", "hlink": "hlink", "folHlink": "folHlink"} | {
    f"accent{n}": f"accent{n}" for n in range(1, 7)
}
"""Each theme slot as a slide's shapes name it, through the master's colour map (bg1 is lt1, tx1 dk1, ...)."""
COLOR_MAP = " ".join(f'{name}="{slot}"' for slot, name in SCHEME.items())
ALIGN = {"left": "l", "center": "ctr", "right": "r"}
ANCHOR = {"top": "t", "middle": "ctr", "bottom": "b"}
REGULAR = 400
"""The weight of plain text (OpenType's usWeightClass names 400 regular)."""
HUNDREDTHS = 100
"""DrawingML gives sizes and spacing in hundredths of a point (ECMA-376 Part 1, 20.1.10.72 and 21.1.2.3.7)."""
NUMBER_PH = '<p:ph type="sldNum" sz="quarter" idx="100"/>'
FOOTER_PH = '<p:ph type="ftr" sz="quarter" idx="101"/>'
"""The slide-number placeholder, the same on every layout and slide."""


SIDES = (72, 56 * 72)
"""The shortest and the longest side of a slide PowerPoint sets, in points: 1 and 56 inches (its Slide Size dialog
takes no other)."""


def check_paper(paper: tuple[float, float]) -> None:
    """Check that PowerPoint can hold a slide of `paper` (its width and height in points), before anything is laid out.

    Raises:
        InvalidError: a side is shorter than PowerPoint's 1 inch or longer than its 56.
    """
    if min(paper) < SIDES[0] or max(paper) > SIDES[1]:
        raise InvalidError(
            f"a slide of {paper[0] / 72:.4g} by {paper[1] / 72:.4g} in is outside PowerPoint's sizes, 1 to 56 in a "
            "side: save it as a PDF"
        )


def write(
    front: Front,
    slides: Sequence[Slide],
    pages: Pages,
    samples: Pages,
    brand: Brand,
    path: Path,
    *,
    mode: str,
    paper: tuple[float, float],
) -> list[Problem]:
    """Write `slides`, laid out as `pages`, to `path` as a PowerPoint file in `brand`'s `mode`: every layout of the
    brand a slide layout (its placeholders where `samples`, a sample slide of each layout in their order, put its
    areas), each slide in its layout's, its content where `pages` put it.

    Returns:
        The problem of a template (`.potx`) of a kit that has logos and none on the master: a deck draws a logo only
        where the kit places one (`[page] logo`, or a layout's logo area), so the template, which is the master and
        its layouts, has none to show; and each inline equation, shown as its source (`INLINE_MATHS`).
    """
    deck = _Deck(front, slides, brand, mode, paper, "slide")
    deck.share_logo(samples.laid)
    layouts = {
        layout.name: deck.layout(number, layout, laid, spread[0])
        for number, (layout, laid, spread) in enumerate(
            zip(brand.layouts.values(), samples.laid, samples.slides, strict=True), start=1
        )
    }
    deck.master(list(layouts.values()), samples.laid[0].footer)
    for number, (entry, laid, spread) in enumerate(zip(slides, pages.laid, pages.slides, strict=True), start=1):
        deck.slide(number, entry, laid, layouts[entry.layout.name], spread[0])
    deck.finish(path, len(slides))
    if path.suffix.lower() == ".potx" and brand.logos and deck.logo is None:
        why = 'the kit has logos but places none: set [page] logo, such as "top-left"'
        return [Problem(NO_MASTER_LOGO, "slide master", why), *deck.problems]
    return deck.problems


def write_pages(
    front: Front, pages: Pages, layouts: Mapping[str, Layout], brand: Brand, path: Path, *, mode: str
) -> None:
    """Write a document's `pages` (laid out without a bleed: a slide has none) to `path` as a PowerPoint file in
    `brand`'s `mode`, a slide per page at the page's size: each page layout of `layouts` its pages take a slide layout
    (its ground, its art and the logo as shapes and pictures, a placeholder per text and image area where its first
    page put it), each page a slide in its layout's, its areas' content in the placeholders, a filled area's colour a
    shape behind it."""
    deck = _Deck(front, (), brand, mode, pages.paper, "page")
    made: dict[str, _Layout] = {}
    for sheet in pages.sheets:
        if sheet.name not in made:
            made[sheet.name] = deck.page_layout(len(made) + 1, layouts[sheet.name], sheet)
    deck.master(list(made.values()))
    for number, sheet in enumerate(pages.sheets, start=1):
        deck.page(number, sheet, made[sheet.name])
    deck.finish(path, len(pages.sheets))


@dataclass(frozen=True)
class _Style:
    """How text looks: its font role, size, colour, weight, line spacing (a share of the size), slant and its
    paragraphs' alignment."""

    role: str
    size: float
    color: str
    weight: int
    leading: float
    italic: bool = False
    align: str = "left"


@dataclass(frozen=True)
class _Layout:
    """A slide layout as made: its part, and the `p:ph` each area's placeholder has (a slide's shape names it)."""

    part: str
    placeholders: dict[str, str]


class _Deck:
    """The PowerPoint file being made: its package, the brand's colours and type in the saved mode, and the slide each
    heading id is on (a link to it jumps there)."""

    def __init__(
        self, front: Front, slides: Sequence[Slide], brand: Brand, mode: str, size: tuple[float, float], medium: str
    ) -> None:
        """Start a deck of `slides` in `brand`'s `mode`, its slides `size` points, its text and spaces the `medium`'s
        (a deck's slide, or a document's page)."""
        self.front, self.slides, self.brand, self.mode, self.size = front, slides, brand, mode, size
        self.medium = medium
        self.package = Package()
        self.slots = slots(brand, mode)
        self.top = top_level(block for entry in slides for block in entry.blocks)
        self.anchors = {
            item.id: number
            for number, entry in enumerate(slides, start=1)
            for block in entry.blocks
            for item in prose(block)
            if isinstance(item, Heading) and item.id is not None
        }
        self.text = brand.style("text", mode, medium)
        # room for the widest of the deck's numbers (and the next slide's), and a digit more: LibreOffice measures
        # digits a little wider than Typst, and broke "10" in a box exactly as wide
        running = brand.style("running", mode, "slide")
        numbers = [(f"{n}0", brand.font("body").family, running.size, REGULAR) for n in range(1, len(slides) + 2)]
        self.numbered = max(width for width, _ in engine.measure(numbers, brand.font_files))
        self.gap, self.section, self.pad, self.cell, self.radius, self.rule = (
            brand.space(name, medium) * POINTS_PER_MM for name in ("gap", "section", "pad", "cell", "radius", "rule")
        )
        self.notes = False
        self.problems: list[Problem] = []
        self.logo: tuple[Box, Path] | None = None  # the logo on the master: where, and the file in the variant drawn

    def share_logo(self, laid: Iterable[Laid]) -> None:
        """Put the logo that most of the layouts `laid` place, at the same box in the same file, on the master: a
        layout added in PowerPoint then has it, and changing it is one edit."""
        placed = Counter(self._placed(one) for one in laid if one.logo is not None)
        self.logo = placed.most_common(1)[0][0] if placed else None

    def _placed(self, laid: Laid) -> tuple[Box, Path]:
        """Where a layout puts the logo (on its page 0, as every layout's is) and the file in the variant it needs."""
        return replace(cast(Box, laid.logo), page=0), self.logo_file(laid)

    def logo_file(self, laid: Laid) -> Path:
        """The kit's logo in the variant a layout's ground needs."""
        return self.brand.logo(self.brand.logos[0], variant(laid.background))

    def on_master(self, laid: Laid) -> bool:
        """Whether a layout shows the master's logo: it places that one, and no art of its own covers it (the master's
        shapes are drawn under a layout's).

        Returns:
            True where it does.
        """
        if laid.logo is None or self.logo != self._placed(laid):
            return False
        logo = laid.logo
        return not any(
            piece.box.x < logo.x + logo.width
            and logo.x < piece.box.x + piece.box.width
            and piece.box.y < logo.y + logo.height
            and logo.y < piece.box.y + piece.box.height
            for piece in laid.art
        )

    # --- colours and text ---------------------------------------------------------------------------------------------

    def color(self, color: str, opacity: float = 1) -> str:
        """`color` (`#RRGGBB`) as a solid fill, at `opacity`: the theme's slot when it is one, so re-theming the file
        reaches it.

        Returns:
            The `a:solidFill`.
        """
        alpha = "" if opacity == 1 else f'<a:alpha val="{share(opacity)}"/>'
        slot = next((SCHEME[name] for name, value in self.slots.items() if value == color.upper()), None)
        if slot is None:
            return f'<a:solidFill><a:srgbClr val="{color[1:].upper()}">{alpha}</a:srgbClr></a:solidFill>'
        return f'<a:solidFill><a:schemeClr val="{slot}">{alpha}</a:schemeClr></a:solidFill>'

    def body(self, align: str = "left", size: float | None = None) -> _Style:
        """How a slide's body text looks: at the kit's text size, or at `size` points."""
        return _Style(
            "body",
            self.text.size if size is None else size,
            self.text.color,
            REGULAR,
            self.text.line_spacing,
            align=align,
        )

    def voice(self, voice: Voice, align: str) -> _Style:
        """How an area's words look."""
        return _Style(voice.role, voice.size, voice.color, voice.weight, voice.leading, align=align)

    def properties(self, style: _Style, *, size: float | None = None, color: str | None = None, extra: str = "") -> str:
        """The attributes and children of a run in `style` (its `a:rPr` without the tag's name): size, bold and italic
        switches, colour, the family Office selects the weight by.

        Returns:
            The attributes, the tag closed, and the children.
        """
        face = typeface(self.brand, style.role, style.weight)
        bold = ' b="1"' if face.bold else ' b="0"'
        italic = ' i="1"' if style.italic else ""
        return (
            f'lang="en-US" sz="{_hundredths(style.size if size is None else size)}"{bold}{italic}{extra} dirty="0">'
            f"{self.color(style.color if color is None else color)}<a:latin typeface={attribute(face.name)}/>"
        )

    def run(self, run: Run, style: _Style, part: str) -> str:
        """One run of text in `style` in part `part`, strong, emphasised, code and links as Typst sets them."""
        if run.text == "\n":
            return "<a:br/>"
        if run.math:
            # a picture cannot sit in a run of text: shown as its Typst math source, in the code font, and said so
            self.problems.append(Problem(INLINE_MATHS, part, f"{run.text!r} is shown as its source"))
            run = replace(run, code=True)
        look = replace(style, italic=style.italic or run.emphasis)
        if run.strong:
            look = replace(look, weight=self.text.strong_weight)
        if run.code:
            code = self.brand.style("code", self.mode, self.medium)
            look = replace(look, role="mono", size=code.size, color=code.color)
        link, underline = "", ""
        if run.link is not None:
            look, underline = replace(look, color=self.text.link), ' u="sng"'
            if run.link.startswith("#"):
                target = self.package.relate(part, f"ppt/slides/slide{self.anchors[run.link[1:]]}.xml", "slide")
                link = f'<a:hlinkClick r:id="{target}" action="ppaction://hlinksldjump"/>'
            else:
                link = f'<a:hlinkClick r:id="{self.package.link(part, run.link)}"/>'
        properties = self.properties(look, extra=underline)
        return f"<a:r><a:rPr {properties}{link}</a:rPr><a:t>{text(run.text)}</a:t></a:r>"

    def pitch(self, style: _Style, spacing: float | None = None) -> float:
        """The baseline-to-baseline distance of lines in `style` as Typst sets them (`ooxml.pitch`), `spacing` apart
        (the style's leading without one).

        Returns:
            The distance in points; with `spacing` 0, the cap height.
        """
        leading = style.leading if spacing is None else spacing
        return pitch(self.brand, self.brand.font(style.role).family, style.size, style.weight, leading)

    def paragraph(
        self, runs: str, style: _Style, *, before: float, margin: float = 0, hang: float = 0, bullet: str = ""
    ) -> str:
        """A paragraph of `runs` in `style`: `before` points of Typst's spacing after what is above it (none at the top
        of its shape), set in from the left by `margin`, its first line `hang` points out of it with `bullet`.

        Returns:
            The `a:p`.
        """
        line = self.pitch(style)
        # Office adds the space before a paragraph to its first line's pitch, which already holds the leading; Typst's
        # spacing runs from the baseline above to the paragraph's cap height
        space = max(0.0, before - style.leading * style.size)
        place = f' marL="{emu(margin)}" indent="{-emu(hang)}"' if margin or hang else ""
        return (
            f'<a:p><a:pPr algn="{ALIGN[style.align]}"{place}><a:lnSpc><a:spcPts val="{_hundredths(line)}"/></a:lnSpc>'
            f'<a:spcBef><a:spcPts val="{_hundredths(space)}"/></a:spcBef>{bullet or "<a:buNone/>"}</a:pPr>{runs}</a:p>'
        )

    def words(self, runs: Iterable[Run], style: _Style, part: str, *, before: float, margin: float = 0) -> str:
        """A paragraph of `runs` in `style`."""
        return self.paragraph("".join(self.run(run, style, part) for run in runs), style, before=before, margin=margin)

    def entry(
        self,
        runs: Iterable[Run],
        number: Iterable[Run],
        column: float,
        style: _Style,
        part: str,
        *,
        before: float,
        margin: float,
    ) -> str:
        """An entry of the reference list in `[references]`'s look: a numbered entry has its `number` in the number's
        colour, a tab and its `runs`, the text starting `column` ems of the entry's text from the left and the lines
        after the first there too; an entry with no number has the text alone, hanging by `ENTRY_HANG` when the kit says
        so.

        Returns:
            The `a:p`.
        """
        look = self.brand.style("references", self.mode, self.medium)
        body = replace(style, size=look.size)
        marked = "".join(self.run(run, replace(body, color=look.number), part) for run in number)
        hang = look.size * column if marked else look.size * ENTRY_HANG if look.hanging else 0.0
        gap = self.run(Run("\t"), body, part) if marked else ""
        words = "".join(self.run(run, body, part) for run in runs)
        return self.paragraph(marked + gap + words, body, before=before, margin=margin + hang, hang=hang)

    def prose(self, items: Iterable[Prose], style: _Style, part: str, *, before: float = 0, margin: float = 0) -> str:
        """`items` as paragraphs in `style` (headings, lists, quotes and code in their own looks), `before` points of
        space above the first (none: at the top of its shape).

        Returns:
            The paragraphs.
        """
        found = []
        for item in items:
            match item:
                case Paragraph(runs, entry, column) if entry is not None:
                    found.append(self.entry(runs, entry, column, style, part, before=before, margin=margin))
                case Paragraph(runs):
                    found.append(self.words(runs, style, part, before=before, margin=margin))
                case Heading(level, runs):
                    heading = _Style(
                        "heading",
                        self.brand.heading_size(level - self.top, "slide"),
                        self.text.heading,
                        self.text.heading_weight,
                        self.text.heading_line_spacing,
                        align=style.align,
                    )
                    above = max(before, self.section) if before else 0.0
                    found.append(self.words(runs, heading, part, before=above, margin=margin))
                case ListBlock():
                    found.append(self.items(item, style, part, before=before, margin=margin, depth=0))
                case Quote(content):
                    quiet = replace(style, color=self.text.muted, italic=True)
                    found.append(self.prose(content, quiet, part, before=before, margin=margin + self.pad))
                case CodeBlock(code):
                    found.append(self.code(code, style, part, before=before, margin=margin))
                case Rule():
                    continue  # lost in slide text (docs/design.md, "Office")
            before = self.gap
        return "".join(found)

    def items(self, block: ListBlock, style: _Style, part: str, *, before: float, margin: float, depth: int) -> str:
        """A list: each item's first paragraph after its marker, its text set in by the marker and half an em (Typst's
        `body-indent`); the item's other parts under its text, a list in it a level deeper.

        Returns:
            The paragraphs.
        """
        family = self.brand.font(style.role).family
        found = []
        for position, entry in enumerate(block.items):
            number = block.start + position
            marker = f"{number}." if block.ordered else MARKERS[depth % len(MARKERS)]
            hang = _width(self.brand.font_files, marker, family, style.size, style.weight) + style.size / 2
            bullet = (
                f'<a:buAutoNum type="arabicPeriod" startAt="{number}"/>'
                if block.ordered
                else f"<a:buChar char={attribute(marker)}/>"
            )
            space = before if position == 0 else 0.0  # items are a line apart: `list.spacing` is the leading
            for index, part_of in enumerate(entry):
                if index == 0 and isinstance(part_of, Paragraph):
                    runs = "".join(self.run(run, style, part) for run in part_of.runs)
                    found.append(
                        self.paragraph(runs, style, before=space, margin=margin + hang, hang=hang, bullet=bullet)
                    )
                elif isinstance(part_of, ListBlock):
                    found.append(self.items(part_of, style, part, before=0, margin=margin + hang, depth=depth + 1))
                else:
                    found.append(self.prose((part_of,), style, part, before=self.gap, margin=margin + hang))
        return "".join(found)

    def code(self, code: str, style: _Style, part: str, *, before: float, margin: float) -> str:
        """A code block as one paragraph in the mono font, its lines broken where the code breaks them."""
        look = self.brand.style("code", self.mode, self.medium)
        mono = replace(style, role="mono", size=look.size, color=look.color, weight=REGULAR, italic=False)
        lines = "<a:br/>".join(self.run(Run(line or " "), mono, part) for line in code.split("\n"))
        return self.paragraph(lines, mono, before=before, margin=margin)

    def text_body(self, paragraphs: str, *, inset: float = 0, anchor: str = "t") -> str:
        """A shape's text: `paragraphs` (an empty one when none), inset `inset` points from the shape's edges, set from
        its `anchor` (top, middle, bottom).

        Returns:
            The `p:txBody`.
        """
        pad = emu(inset)
        return (
            f'<p:txBody><a:bodyPr wrap="square" lIns="{pad}" tIns="{pad}" rIns="{pad}" bIns="{pad}" anchor="{anchor}">'
            f"<a:noAutofit/></a:bodyPr><a:lstStyle/>{paragraphs or '<a:p/>'}</p:txBody>"
        )

    def unbroken(self, box: Box, content: Iterable[Prose], style: _Style) -> Box:
        """`box` for `content`'s paragraphs in `style`, made wide enough for its widest word and a digit more: an
        Office reader breaks a word its box cannot hold, where Typst lets it run past, and measures a little wider
        (LibreOffice broke "Questions?" in two). It grows away from the text's alignment.

        Returns:
            The box.
        """
        family = self.brand.font(style.role).family
        words = [
            (word, self.text.strong_weight if run.strong else style.weight)
            for item in content
            if isinstance(item, Paragraph)
            for run in item.runs
            for word in run.text.split()
        ]
        if not words:
            return box
        files = self.brand.font_files
        need = max(_width(files, word, family, style.size, weight) for word, weight in words)
        need += _width(files, "0", family, style.size, style.weight)  # the slide numbers' slack: a digit
        more = need - box.width
        if more <= 0:
            return box
        return replace(box, x=box.x - more * {"left": 0, "center": 0.5, "right": 1}[style.align], width=need)

    def running(self, align: str = "right") -> _Style:
        """How the slide number and the footer look: the running text, right-aligned for the number."""
        running = self.brand.style("running", self.mode, "slide")
        return _Style("body", running.size, running.text, REGULAR, self.text.line_spacing, align=align)

    def footer(self, shown: str) -> str:
        """The footer's text: the running text's look, left-aligned."""
        style = self.running("left")
        return self.text_body(self.paragraph(self.run(Run(shown), style, MASTER), style, before=0))

    def number(self, shown: str) -> str:
        """The slide number's text: the number field, right-aligned, in the running text's look."""
        style = self.running()
        field = (
            f'<a:fld id="{NUMBER_FIELD}" type="slidenum"><a:rPr {self.properties(style)}</a:rPr>'
            f"<a:t>{text(shown)}</a:t></a:fld>"
        )
        return self.text_body(self.paragraph(field, style, before=0))

    def level(self, style: _Style, depth: int) -> str:
        """A text style's level `depth` (1 to 9): its line spacing, no bullet, its run's look."""
        line = self.pitch(style)
        return (
            f'<a:lvl{depth}pPr><a:lnSpc><a:spcPts val="{_hundredths(line)}"/></a:lnSpc><a:buNone/>'
            f"<a:defRPr {self.properties(style)}</a:defRPr></a:lvl{depth}pPr>"
        )

    # --- the parts ----------------------------------------------------------------------------------------------------

    def layout(self, number: int, layout: Layout, laid: Laid, first: int) -> _Layout:
        """Slide layout `number`: `layout`'s background, art and logo, and a placeholder for each area where its sample
        slide `laid` (on page `first`) put it: a title, a body (text, the deck's facts), an object (a body), a picture
        (an image); a metrics area's numbers are text boxes of each slide's own.

        Returns:
            The layout as made.
        """
        part = f"ppt/slideLayouts/slideLayout{number}.xml"
        # a reader finds the master, and with it the colour map and theme, only through this (ECMA-376 Part 1, 13.3.9)
        self.package.relate(part, MASTER, "slideMaster")
        tree = _Tree(self, part, first)
        tree.art(laid, logo=not self.on_master(laid))
        placeholders = {}
        for index, region in enumerate(laid.regions, start=1):
            takes = layout.areas[region.name].takes
            style = self.voice(region.voice, region.align[0]) if region.voice is not None else self.body()
            prompt = self.text_body(
                self.words((Run(layout.areas[region.name].prompt),), style, part, before=0),
                anchor=ANCHOR[region.align[1]],
            )
            if takes in (TITLE, "text", "deck"):
                placeholders[region.name] = (
                    '<p:ph type="title"/>' if takes == TITLE else f'<p:ph type="body" idx="{index}"/>'
                )
            elif takes == BODY:
                placeholders[region.name] = f'<p:ph idx="{index}"/>'
            elif takes == "image":
                placeholders[region.name] = f'<p:ph type="pic" idx="{index}"/>'
                prompt = self.text_body("")
            else:
                continue
            tree.placeholder(region.name, placeholders[region.name], region.room, prompt)
        if laid.number is not None:
            tree.number_at(laid.number, "‹#›")
        if laid.footer is not None:
            tree.footer_at(laid.footer[1], laid.footer[0])
        background = f"<p:bg><p:bgPr>{self.color(laid.background)}<a:effectLst/></p:bgPr></p:bg>"
        hides = "" if self.logo is None or self.on_master(laid) else ' showMasterSp="0"'
        self.package.add(
            part,
            f"{CONTENT}.slideLayout+xml",
            f'<p:sldLayout {NAMESPACES} preserve="1" userDrawn="1"{hides}><p:cSld name={attribute(layout.name)}>'
            f"{background}{tree.xml()}</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>",
        )
        return _Layout(part, placeholders)

    def master(self, layouts: Sequence[_Layout], footer: tuple[str, Box] | None = None) -> None:
        """The slide master its layouts follow: the background, the colour map, the title and body text styles, the
        logo it shares and the `footer` (its text and box) every slide shows; the theme."""
        part = MASTER
        ids = "".join(
            f'<p:sldLayoutId id="{MASTER_ID + index}" r:id="{self.package.relate(part, layout.part, "slideLayout")}"/>'
            for index, layout in enumerate(layouts, start=1)
        )
        self.package.relate(part, "ppt/theme/theme1.xml", "theme")
        self.package.add("ppt/theme/theme1.xml", THEME, theme(self.brand, self.mode))
        size = self.brand.style("slide", self.mode, self.medium).title_size
        title = _Style("heading", size, self.text.color, self.text.heading_weight, self.text.heading_line_spacing)
        styles = (
            f"<p:txStyles><p:titleStyle>{self.level(title, 1)}</p:titleStyle>"
            f"<p:bodyStyle>{''.join(self.level(self.body(), depth) for depth in range(1, 10))}</p:bodyStyle>"
            f"<p:otherStyle>{self.level(self.body(), 1)}</p:otherStyle></p:txStyles>"
        )
        background = self.color(self.brand.color("background", self.mode))
        tree = _Tree(self, part)
        if self.logo is not None:
            tree.logo_picture(*self.logo)
        if footer is not None:
            tree.footer_at(footer[1], footer[0])
        self.package.add(
            part,
            f"{CONTENT}.slideMaster+xml",
            f"<p:sldMaster {NAMESPACES}><p:cSld><p:bg><p:bgPr>{background}<a:effectLst/></p:bgPr></p:bg>"
            f"{tree.xml()}</p:cSld><p:clrMap {COLOR_MAP}/><p:sldLayoutIdLst>{ids}</p:sldLayoutIdLst>"
            f"{styles}</p:sldMaster>",
        )

    def slide(self, number: int, entry: Slide, laid: Laid, layout: _Layout, first: int) -> None:
        """Slide `number`: `entry` in its layout's placeholders and in shapes of its own, each where `laid` says it
        landed (`first`: the slide's first page); its notes page."""
        part = f"ppt/slides/slide{number}.xml"
        self.package.relate(part, layout.part, "slideLayout")
        tree = _Tree(self, part, first)
        for region in laid.regions:
            tree.region(region, entry.layout.areas[region.name].takes, layout.placeholders.get(region.name))
        if laid.number is not None:
            tree.number_at(laid.number, str(number))
        if laid.footer is not None:
            tree.footer_at(laid.footer[1], laid.footer[0])
        self.package.add(
            part,
            f"{CONTENT}.slide+xml",
            f"<p:sld {NAMESPACES}><p:cSld>{tree.xml()}</p:cSld>"
            "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>",
        )
        if entry.notes is not None:
            self.notes_page(number, part, entry.notes)

    def notes_page(self, number: int, slide: str, notes: Text) -> None:
        """The notes page of slide `number`: the slide's picture, and `notes` under it."""
        part = f"ppt/notesSlides/notesSlide{number}.xml"
        self.package.relate(slide, part, "notesSlide")
        self.package.relate(part, "ppt/notesMasters/notesMaster1.xml", "notesMaster")
        self.package.relate(part, slide, "slide")
        tree = _Tree(self, part)
        tree.placeholder("Slide image", '<p:ph type="sldImg"/>', None, "")
        words = self.text_body(self.prose(notes.content, self.body(), part))
        tree.placeholder("Notes", '<p:ph type="body" idx="1"/>', None, words)
        self.package.add(
            part,
            f"{CONTENT}.notesSlide+xml",
            f"<p:notes {NAMESPACES}><p:cSld>{tree.xml()}</p:cSld>"
            "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>",
        )
        self.notes = True

    def notes_master(self) -> str:
        """The notes master, which notes pages follow: the slide's picture over its notes; the theme it reads.

        Returns:
            Its part's name.
        """
        part = "ppt/notesMasters/notesMaster1.xml"
        self.package.relate(part, "ppt/theme/theme2.xml", "theme")
        self.package.add("ppt/theme/theme2.xml", THEME, theme(self.brand, self.mode))
        width, height = (side / 12700 for side in NOTES_SIZE)  # in points
        tree = _Tree(self, part)
        picture = Box(0, 0.1 * width, 0.08 * height, 0.8 * width, 0.4 * height)
        tree.placeholder("Slide image", '<p:ph type="sldImg" idx="2"/>', picture, "")
        words = Box(0, 0.1 * width, 0.52 * height, 0.8 * width, 0.4 * height)
        tree.placeholder("Notes", '<p:ph type="body" idx="3"/>', words, self.text_body(""))
        self.package.add(
            part,
            f"{CONTENT}.notesMaster+xml",
            f"<p:notesMaster {NAMESPACES}><p:cSld>{tree.xml()}</p:cSld><p:clrMap {COLOR_MAP}/></p:notesMaster>",
        )
        return part

    def page_layout(self, number: int, layout: Layout, sheet: Sheet) -> _Layout:
        """Slide layout `number` for a document's page `layout`, from its first page (`sheet`): its ground, its art and
        the logo, and a placeholder for each text area (its own words, else its prompt) and image area where that page
        put it.

        Returns:
            The layout as made.
        """
        part = f"ppt/slideLayouts/slideLayout{number}.xml"
        self.package.relate(part, MASTER, "slideMaster")
        tree = _Tree(self, part)
        tree.art(Laid((), None, None, sheet.ground, sheet.art))
        placeholders = {}
        for index, spot in enumerate(sheet.spots, start=1):
            if spot.takes == "logo":
                tree.logo(spot)
                continue
            if spot.takes == "image":
                placeholders[spot.name] = f'<p:ph type="pic" idx="{index}"/>'
                tree.placeholder(spot.name, placeholders[spot.name], spot.box, self.text_body(""))
                continue
            area = layout.areas[spot.name]
            style = self.voice(spot.voice, spot.align[0])
            prompt = self.words((Run(area.text or area.prompt),), style, part, before=0)
            placeholders[spot.name] = f'<p:ph type="body" idx="{index}"/>'
            tree.placeholder(spot.name, placeholders[spot.name], *self.spot_text(spot, prompt))
        background = f"<p:bg><p:bgPr>{self.color(sheet.ground)}<a:effectLst/></p:bgPr></p:bg>"
        self.package.add(
            part,
            f"{CONTENT}.slideLayout+xml",
            f'<p:sldLayout {NAMESPACES} preserve="1" userDrawn="1"><p:cSld name={attribute(layout.name)}>'
            f"{background}{tree.xml()}</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>",
        )
        return _Layout(part, placeholders)

    def spot_text(self, spot: Spot, paragraphs: str) -> tuple[Box, str]:
        """Where a page area's text goes and how: its box (its content inset on a fill), the text set from where its
        area aligns it. Office sets each line in its whole pitch, Typst from its cap height to its baseline, so the
        box is a leading taller, on the side away from where the text sits: the lines keep their place at the top, at
        the foot, or in the middle.

        Returns:
            The box and the text body.
        """
        style = self.voice(spot.voice, spot.align[0])
        lead = style.leading * style.size
        up = {"top": 0.0, "middle": 0.5, "bottom": 1.0}[spot.align[1]] * lead
        box = replace(spot.box, y=spot.box.y - up, height=spot.box.height + lead)
        return box, self.text_body(paragraphs, inset=spot.inset, anchor=ANCHOR[spot.align[1]])

    def image_data(self, image: Image, box: Box) -> tuple[bytes, str]:
        """What a picture of `image` filling `box` holds (content, suffix): the file as it is; with markers, one SVG of
        the picture and its markers, as they sit where it covers `box`.

        Returns:
            The bytes and the suffix, with its dot.
        """
        if image.markers:
            drawn = markers.draw(image, self.brand, self.mode, self.medium, box.width, box.height)
            return drawn.svg.encode(), ".svg"
        return image.path.read_bytes(), image.path.suffix.lower()

    def page(self, number: int, sheet: Sheet, layout: _Layout) -> None:
        """Slide `number`: a document's page (`sheet`), each area's content in its layout's placeholder, a filled
        area's colour a shape behind it."""
        part = f"ppt/slides/slide{number}.xml"
        self.package.relate(part, layout.part, "slideLayout")
        tree = _Tree(self, part)
        for spot in sheet.spots:
            if spot.fill is not None:
                tree.shape(f"{spot.name} fill", spot.box, fill=self.color(spot.fill))
            if spot.takes == "logo":
                continue
            ph = layout.placeholders[spot.name]
            if spot.image is not None:
                tree.picture(spot.name, spot.box, self.image_data(spot.image, spot.box), alt=spot.image.alt, ph=ph)
                continue
            style = self.voice(spot.voice, spot.align[0])
            if spot.text is not None:
                paragraphs = self.prose(spot.text.content, style, part)
            else:  # the document's facts, a line each; the page's number for none
                runs = [Run(str(number) if line is None else line) for line in spot.lines]
                paragraphs = "".join(self.words((run,), style, part, before=0) for run in runs)
            tree.placeholder(spot.name, ph, *self.spot_text(spot, paragraphs))
        self.package.add(
            part,
            f"{CONTENT}.slide+xml",
            f"<p:sld {NAMESPACES}><p:cSld>{tree.xml()}</p:cSld>"
            "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>",
        )

    def finish(self, path: Path, count: int) -> None:
        """The presentation of `count` slides and its properties; the package written to `path`."""
        package, part = self.package, "ppt/presentation.xml"
        package.relate("", part, "officeDocument")
        package.relate("", "docProps/core.xml", "core-properties")
        package.relate("", "docProps/app.xml", "extended-properties")
        master = package.relate(part, MASTER, "slideMaster")
        lists = f'<p:sldMasterIdLst><p:sldMasterId id="{MASTER_ID}" r:id="{master}"/></p:sldMasterIdLst>'
        if self.notes:
            notes = package.relate(part, self.notes_master(), "notesMaster")
            lists += f'<p:notesMasterIdLst><p:notesMasterId r:id="{notes}"/></p:notesMasterIdLst>'
        slides = "".join(
            f'<p:sldId id="{FIRST_SLIDE + number - 1}" r:id="{package.relate(part, slide, "slide")}"/>'
            for number, slide in ((n, f"ppt/slides/slide{n}.xml") for n in range(1, count + 1))
        )
        package.relate(part, "ppt/theme/theme1.xml", "theme")
        for kind, name, content_type, content in (
            ("presProps", "ppt/presProps.xml", f"{CONTENT}.presProps+xml", f"<p:presentationPr {NAMESPACES}/>"),
            ("viewProps", "ppt/viewProps.xml", f"{CONTENT}.viewProps+xml", f"<p:viewPr {NAMESPACES}/>"),
            (
                "tableStyles",
                "ppt/tableStyles.xml",
                f"{CONTENT}.tableStyles+xml",
                f'<a:tblStyleLst xmlns:a="{DRAWING}" def="{NO_STYLE}"/>',
            ),
        ):
            package.relate(part, name, kind)
            package.add(name, content_type, content)
        width, height = self.size
        package.add(
            part,
            f"{CONTENT}.presentation.main+xml",
            f"<p:presentation {NAMESPACES}>{lists}<p:sldIdLst>{slides}</p:sldIdLst>"
            f'<p:sldSz cx="{emu(width)}" cy="{emu(height)}"/><p:notesSz cx="{NOTES_SIZE[0]}" cy="{NOTES_SIZE[1]}"/>'
            "</p:presentation>",
        )
        _properties(package, self.front)
        package.write(path)


def _properties(package: Package, front: Front) -> None:
    """The file's core and app properties: its title and author, no date (the same document gives the same bytes)."""
    creator = "" if front.author is None else f"<dc:creator>{text(front.author)}</dc:creator>"
    package.add(
        "docProps/core.xml",
        "application/vnd.openxmlformats-package.core-properties+xml",
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{text(front.title)}</dc:title>{creator}'
        "</cp:coreProperties>",
    )
    package.add(
        "docProps/app.xml",
        "application/vnd.openxmlformats-officedocument.extended-properties+xml",
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>tabard</Application></Properties>",
    )


class _Tree:
    """The shapes of one part (a slide, a layout, a notes page), in the order drawn, each with the next id."""

    def __init__(self, deck: _Deck, part: str, first: int = 0) -> None:
        """Start the shapes of `part`; a box on a later page than `first` (content that ran past its slide) is moved
        down by whole slides, as the PDF shows it."""
        self.deck, self.part, self.first = deck, part, first
        self.shapes: list[str] = []
        self.next = 2  # the group itself is 1

    def id(self, name: str) -> str:
        """The next shape's `p:cNvPr` attributes."""
        number, self.next = self.next, self.next + 1
        return f'id="{number}" name={attribute(name)}'

    def xfrm(self, box: Box, tag: str = "a:xfrm") -> str:
        """`box` as a shape's position and size."""
        y = box.y + (box.page - self.first) * self.deck.size[1]
        # from its edges' own EMUs: a box at a slide's edge ends there, not one EMU past it
        size = f'<a:ext cx="{emu(box.x + box.width) - emu(box.x)}" cy="{emu(y + box.height) - emu(y)}"/>'
        return f'<{tag}><a:off x="{emu(box.x)}" y="{emu(y)}"/>{size}</{tag}>'

    def xml(self) -> str:
        """The shape tree."""
        group = '<a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/>'
        return (
            '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            f"<p:grpSpPr><a:xfrm>{group}</a:xfrm></p:grpSpPr>{''.join(self.shapes)}</p:spTree>"
        )

    def placeholder(self, name: str, ph: str, box: Box | None, body: str) -> None:
        """A placeholder named `name` (`ph`), at `box` (where its layout puts it without one), holding `body`."""
        # a place without a geometry is a shape Keynote drops, though PowerPoint inherits the layout's
        place = "<p:spPr/>" if box is None else f"<p:spPr>{self.xfrm(box)}{RECTANGLE}</p:spPr>"
        self.shapes.append(
            f'<p:sp><p:nvSpPr><p:cNvPr {self.id(name)}/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            f"<p:nvPr>{ph}</p:nvPr></p:nvSpPr>{place}{body}</p:sp>"
        )

    def number_at(self, box: Box, shown: str) -> None:
        """The slide number's placeholder showing `shown`, right-aligned at the right edge of `box` (where Typst set
        it), as wide as the deck's room for its numbers."""
        room = self.deck.numbered
        place = self.lines(replace(box, x=box.x + box.width - room, width=room), self.deck.running())
        self.placeholder("number", NUMBER_PH, place, self.deck.number(shown))

    def footer_at(self, box: Box, shown: str) -> None:
        """The footer's placeholder showing `shown`, left-aligned at the left edge of `box` (where Typst set it)."""
        place = self.lines(box, self.deck.running("left"))
        self.placeholder("footer", FOOTER_PH, place, self.deck.footer(shown))

    @staticmethod
    def lines(box: Box, style: _Style) -> Box:
        """A placeholder's box for text Typst set in `style` at `box` (cap height to the last baseline): a leading
        taller, as each line at an exact spacing takes its whole pitch. Keynote shrinks a placeholder's text to fit.

        Returns:
            The box.
        """
        return replace(box, height=box.height + style.leading * style.size)

    def shape(
        self, name: str, box: Box, *, geometry: str = "", fill: str = "<a:noFill/>", line: str = "", body: str = ""
    ) -> None:
        """A shape named `name` at `box`: its `geometry` (a rectangle without one), fill, outline and text."""
        shaped = geometry or RECTANGLE
        text_box = ' txBox="1"' if body and not geometry and fill == "<a:noFill/>" else ""
        self.shapes.append(
            f"<p:sp><p:nvSpPr><p:cNvPr {self.id(name)}/><p:cNvSpPr{text_box}/><p:nvPr/></p:nvSpPr>"
            f"<p:spPr>{self.xfrm(box)}{shaped}{fill}{line or '<a:ln><a:noFill/></a:ln>'}</p:spPr>{body}</p:sp>"
        )

    def picture(
        self,
        name: str,
        box: Box,
        image: tuple[bytes, str],
        *,
        alt: str = "",
        ph: str = "",
        crop: str = "rect",
        opacity: float = 1,
        raster: bool = False,
    ) -> None:
        """A picture named `name` (`image`: its content and suffix) filling `box`, cropped to it as Typst's `fit:
        "cover"` does, centred, and to the slide (PowerPoint's edit view shows art bleeding off it whole); an SVG in
        itself (LibreOffice ignores a crop on an SVG); its `alt` text; in placeholder `ph` when given. A `raster`
        picture in an SVG (a kit's PNG, JPEG or WebP) keeps its own pixels in the fallback."""
        width, height = self.deck.size
        left, top = max(box.x, 0), max(box.y, 0)
        right, bottom = min(box.x + box.width, width), min(box.y + box.height, height)
        if right <= left or bottom <= top:  # wholly off the slide
            return
        shown = (left - box.x, top - box.y, right - left, bottom - top)
        data, suffix = image
        if suffix == ".svg":
            data = fitted(data, box.width, box.height, shown, own=raster)
        found = blip(self.deck.package, self.part, "ppt/media", data, suffix, self.deck.brand, opacity=opacity)
        cut = "" if suffix == ".svg" else found.cover(box.width, box.height, shown)
        box = Box(box.page, left, top, right - left, bottom - top)
        self.shapes.append(
            f"<p:pic><p:nvPicPr><p:cNvPr {self.id(name)} descr={attribute(alt)}/><p:cNvPicPr>"
            f'<a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr>{ph}</p:nvPr></p:nvPicPr>'
            f"<p:blipFill>{found.xml}{cut}"
            "<a:stretch><a:fillRect/></a:stretch></p:blipFill>"
            f"<p:spPr>{self.xfrm(box)}{self.geometry(crop, box)}</p:spPr></p:pic>"
        )

    def logo(self, spot: Spot) -> None:
        """A document page's logo area: the kit's logo as large as the area's box holds at its own shape, where the
        area aligns it, as Typst draws it, in the variant the ground under it needs."""
        deck, box = self.deck, spot.box
        logo = deck.brand.logo(cast(str, spot.logo), variant(spot.ground))
        found = blip(deck.package, self.part, "ppt/media", as_svg(logo), ".svg", deck.brand)
        tall = min(box.height, box.width / found.aspect)
        wide = tall * found.aspect
        across = {"left": 0.0, "center": 0.5, "right": 1.0}[spot.align[0]] * (box.width - wide)
        down = {"top": 0.0, "middle": 0.5, "bottom": 1.0}[spot.align[1]] * (box.height - tall)
        shown = Box(box.page, box.x + across, box.y + down, wide, tall)
        self.shapes.append(
            f"<p:pic><p:nvPicPr><p:cNvPr {self.id('logo')} descr={attribute(deck.brand.name)}/><p:cNvPicPr>"
            '<a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f"<p:blipFill>{found.xml}<a:stretch><a:fillRect/></a:stretch></p:blipFill>"
            f"<p:spPr>{self.xfrm(shown)}{RECTANGLE}</p:spPr></p:pic>"
        )

    def geometry(self, crop: str, box: Box) -> str:
        """The preset geometry of a crop: a rectangle, one with the brand's corner radius, or an ellipse."""
        if crop == "circle":
            return '<a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>'
        if crop == "rounded":
            return self.rounded(box)
        return RECTANGLE

    def rounded(self, box: Box) -> str:
        """A rectangle with the brand's corner radius: a share of the box's shorter side, at most half of it."""
        part = min(share(self.deck.radius / min(box.width, box.height)), share(0.5))
        return f'<a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val {part}"/></a:avLst></a:prstGeom>'

    # --- what a slide holds -------------------------------------------------------------------------------------------

    def art(self, laid: Laid, *, logo: bool = True) -> None:
        """A layout's art, under everything else: SVGs and shapes in their boxes at their opacity; then the logo, unless
        the master has it (`logo` False)."""
        deck = self.deck
        for index, piece in enumerate(laid.art, start=1):
            if piece.asset is not None:
                raster = piece.asset.suffix.lower() in RASTERS
                image = (as_svg(piece.asset), ".svg")
                self.picture(f"art {index}", piece.box, image, opacity=piece.opacity, raster=raster)
                continue
            box, color = piece.box, cast(str, piece.color)  # a shape has its colour (layouts checks it)
            geometry = ""
            if piece.shape == "circle":  # the largest circle the box holds, centred in it
                side = min(box.width, box.height)
                box = Box(box.page, box.x + (box.width - side) / 2, box.y + (box.height - side) / 2, side, side)
                geometry = '<a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>'
            self.shape(f"art {index}", box, geometry=geometry, fill=deck.color(color, piece.opacity))
        if logo and laid.logo is not None:
            self.logo_picture(laid.logo, deck.logo_file(laid))

    def logo_picture(self, box: Box, file: Path) -> None:
        """The kit's logo `file` at `box`: on a layout, or the master."""
        self.picture(
            "logo", box, (as_svg(file), ".svg"), alt=self.deck.brand.name, raster=file.suffix.lower() in RASTERS
        )

    def region(self, region: Region, takes: str, ph: str | None) -> None:
        """An area of a slide: its fill, rule and veil as shapes, its content in its layout's placeholder (`ph`) where
        it has one, else in shapes of its own."""
        deck = self.deck
        if region.fill is not None:
            self.shape(f"{region.name} fill", region.fill.box, fill=deck.color(region.fill.color))
        if region.rule is not None:
            self.shape(f"{region.name} rule", region.rule.box, fill=deck.color(region.rule.color))
        if takes == "image":
            image = region.placed[0]
            box = cast(Box, image.box)
            area = cast(Image, image.block)
            self.picture(region.name, box, deck.image_data(area, box), alt=area.alt, ph=ph or "", crop=region.crop)
            if region.veil is not None:
                veil = region.veil
                self.shape(
                    f"{region.name} veil",
                    veil.box,
                    geometry=self.geometry(region.crop, veil.box),
                    fill=deck.color(veil.color, veil.opacity),
                )
        elif takes == "metrics":
            voice = cast(Voice, region.voice)
            for index, placed in enumerate(region.placed, start=1):
                self.number(f"{region.name} {index}", placed, voice, region.align[0])
        elif takes == BODY:
            lead = next((item for item in region.placed if isinstance(item.block, Text)), None)
            size = cast(Voice, region.voice).size  # the area's `size`: its text items' size
            for item in region.placed:
                if item is lead and ph is not None:
                    words = deck.prose(cast(Text, item.block).content, deck.body(size=size), self.part)
                    self.placeholder(
                        region.name, ph, self.lines(cast(Box, item.box), deck.body(size=size)), deck.text_body(words)
                    )
                else:
                    self.block(item, size)
        else:
            said = region.placed[0]
            style = deck.voice(cast(Voice, region.voice), region.align[0])
            content = cast(Text, said.block).content
            body = deck.text_body(deck.prose(content, style, self.part))
            box = deck.unbroken(cast(Box, said.box), content, style)
            if ph is None:
                self.shape(region.name, box, body=body)
            else:
                self.placeholder(region.name, ph, self.lines(box, style), body)

    def number(self, name: str, placed: Placed, voice: Voice, align: str) -> None:
        """A number of a metrics area (`placed`): its value in the area's voice, and its label and change under it, each
        a text box where Typst set it. Two boxes, as readers place a line at an exact spacing differently in its
        pitch, and a value's line and a label's differ in size: in one box the label drifted (LibreOffice: 20 to
        30 points)."""
        deck, box, metric = self.deck, cast(Box, placed.box), cast(Metric, placed.block)
        value = deck.voice(voice, align)
        label = _Style("body", voice.label_size, voice.label, REGULAR, deck.text.line_spacing, align=align)
        words = deck.run(Run(metric.label), label, self.part)
        if metric.change is not None:
            words += "<a:br/>" + deck.run(Run(metric.change), label, self.part)
        # Typst's box: the value's cap height to the label's last baseline
        lines = 1 + (metric.change is not None)
        under = box.y + box.height - (lines - 1) * deck.pitch(label) - deck.pitch(label, spacing=0)  # cap height
        self.shape(
            name,
            replace(box, height=deck.pitch(value)),
            body=deck.text_body(deck.words((Run(metric.value),), value, self.part, before=0)),
        )
        self.shape(
            f"{name} label",
            replace(box, y=under, height=lines * deck.pitch(label)),
            body=deck.text_body(deck.paragraph(words, label, before=0)),
        )

    def block(self, placed: Placed, size: float | None = None) -> None:
        """A block of a slide's body as a shape of its own, at its box: a row's items each at theirs; its text at
        `size` points, else the kit's text size."""
        deck, block = self.deck, placed.block
        match block:
            case Columns() | Metrics():
                for part in placed.parts:
                    self.block(part, size)
            case Text(content):
                words = deck.prose(content, deck.body(size=size), self.part)
                self.shape("text", cast(Box, placed.box), body=deck.text_body(words))
            case Note():
                self.note(placed, block)
            case Card():
                self.card(placed, block)
            case Metric():
                self.tile(placed, block)
            case Table():
                self.table(placed, block)
            case FigureBlock():
                svg = cast(str, placed.drawing).encode()
                self.picture("figure", cast(Box, placed.box), (svg, ".svg"), alt=block.caption or "")
                self.caption(placed, block.caption)
            case Image(_, alt, caption, markers=marked):
                self.picture("image", cast(Box, placed.box), deck.image_data(block, cast(Box, placed.box)), alt=alt)
                self.caption(placed, caption)
                self.legend(placed, marked)
            case Equation():
                self.equation(cast(Box, placed.box), block)

    def legend(self, placed: Placed, markers: Sequence[Marker]) -> None:
        """An image's legend as a text box where Typst set it: a line for each marker, its label strong, then its note
        (PowerPoint has no badge to draw beside it)."""
        if not markers or placed.legend is None:
            return
        deck = self.deck
        style = _Style("body", deck.text.caption_size, deck.text.color, REGULAR, deck.text.line_spacing)
        lines = "".join(
            deck.words((Run(item.label, strong=True), Run(f"  {item.note}")), style, self.part, before=0)
            for item in markers
        )
        self.shape("legend", placed.legend, body=deck.text_body(lines))

    def equation(self, box: Box, block: Equation) -> None:
        """A display equation as a picture, as large as it is drawn (or as the box allows), centred in `box`, its source
        the alternative text: PowerPoint has no maths a picture could stay editable as."""
        deck = self.deck
        [made] = pictures_of_maths(deck.brand, [block], size=deck.text.size, ink=deck.text.color).values()
        scale = min(1.0, box.width / made.width, box.height / made.height)
        width, height = made.width * scale, made.height * scale
        at = Box(box.page, box.x + (box.width - width) / 2, box.y + (box.height - height) / 2, width, height)
        self.picture("equation", at, (made.svg.encode(), ".svg"), alt=block.source)

    def caption(self, placed: Placed, words: str | None) -> None:
        """A block's caption, as a text box where Typst set it."""
        if words is None or placed.caption is None:
            return
        deck = self.deck
        style = _Style("body", deck.text.caption_size, deck.text.muted, REGULAR, deck.text.line_spacing)
        self.shape(
            "caption", placed.caption, body=deck.text_body(deck.words(caption_runs(words), style, self.part, before=0))
        )

    def boxed(self, placed: Placed, name: str, colors: tuple[str, str], paragraphs: str) -> None:
        """A rounded box (a note, a card, a metric's tile) at its box: its fill and outline (`colors`), its text inset
        by the brand's `pad`."""
        deck, box = self.deck, cast(Box, placed.box)
        fill, outline = colors
        line = f'<a:ln w="{emu(deck.rule)}">{deck.color(outline)}</a:ln>'
        body = deck.text_body(paragraphs, inset=deck.pad)
        self.shape(name, box, geometry=self.rounded(box), fill=deck.color(fill), line=line, body=body)

    def note(self, placed: Placed, note: Note) -> None:
        """A note: its kind's outline and fill, its title (a danger note's kind before it) and its text."""
        deck = self.deck
        look = deck.brand.style("note", deck.mode, "slide")
        outline, fill = cast(tuple[str, str], getattr(look, note.kind))
        title = _Style("body", look.title_size, look.text, look.title_weight, deck.text.line_spacing)
        words = _Style("body", look.size, look.text, REGULAR, deck.text.line_spacing)
        heads = ([note.kind.capitalize()] if note.kind == "danger" else []) + ([note.title] if note.title else [])
        gap = deck.text.title_gap * look.size
        paragraphs = "".join(
            deck.words((Run(head),), title, self.part, before=0 if index == 0 else gap)
            for index, head in enumerate(heads)
        )
        paragraphs += deck.prose(note.body.content, words, self.part, before=gap if heads else 0)
        self.boxed(placed, f"note {note.kind}", (fill, outline), paragraphs)

    def card(self, placed: Placed, card: Card) -> None:
        """A card: its fill and outline, its title in the heading font and its text."""
        deck = self.deck
        look = deck.brand.style("card", deck.mode, "slide")
        title = _Style("heading", look.title_size, look.title, look.title_weight, deck.text.heading_line_spacing)
        words = _Style("body", look.size, look.text, REGULAR, deck.text.line_spacing)
        paragraphs = deck.words((Run(card.title),), title, self.part, before=0)
        paragraphs += deck.prose(card.body.content, words, self.part, before=deck.text.title_gap * look.size)
        self.boxed(placed, "card", (look.background, look.border), paragraphs)

    def tile(self, placed: Placed, metric: Metric) -> None:
        """A metric's tile: its value in the heading font, its label and change under it."""
        deck = self.deck
        look = deck.brand.style("metric", deck.mode, "slide")
        value = _Style("heading", look.value_size, look.value, look.value_weight, deck.text.heading_line_spacing)
        label = _Style("body", look.label_size, look.label, REGULAR, deck.text.line_spacing)
        words = deck.run(Run(metric.label), label, self.part)
        if metric.change is not None:
            words += "<a:br/>" + deck.run(Run(metric.change), replace(label, color=look.change), self.part)
        paragraphs = deck.words((Run(metric.value),), value, self.part, before=0)
        paragraphs += deck.paragraph(words, label, before=max(deck.cell, deck.gap))
        self.boxed(placed, "metric", (look.background, look.border), paragraphs)

    def table(self, placed: Placed, table: Table) -> None:
        """A table at its box: its columns and rows as Typst set them, the header filled, rows striped and ruled, each
        cell inset as Typst insets it across and by `cell_margin` above and below: a row no taller than Typst's."""
        deck = self.deck
        look = deck.brand.style("table", deck.mode, "slide")
        margin = emu(deck.cell)
        tight = emu(cell_margin(deck.cell, deck.text.line_spacing * look.size))
        sides = {side: f'<a:ln{side} w="0"><a:noFill/></a:ln{side}>' for side in "LRTB"}
        rule = f'<a:lnT w="{emu(deck.rule)}">{deck.color(look.border)}</a:lnT>'
        rows = []
        for y, cells in enumerate((table.columns, *table.rows)):
            fill = look.header if y == 0 else look.stripe if look.stripes and y % 2 == 0 else None
            lines = sides["L"] + sides["R"] + (sides["T"] if y == 0 else rule) + sides["B"]
            shade = "<a:noFill/>" if fill is None else deck.color(fill)
            weight, color = (look.header_weight, look.header_text) if y == 0 else (REGULAR, look.text)
            found = []
            for x, cell in enumerate(cells):
                tone, strong = cell_look(cell)
                style = _Style(
                    "body",
                    look.size,
                    getattr(look, tone) if tone else color,
                    deck.text.strong_weight if strong else weight,
                    deck.text.line_spacing,
                    align="right" if table.numeric[x] else "left",
                )
                found.append(
                    f"<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>{deck.words(cell_runs(cell), style, self.part, before=0)}"
                    f'</a:txBody><a:tcPr marL="{margin}" marR="{margin}" marT="{tight}" marB="{tight}" anchor="t">'
                    f"{lines}{shade}</a:tcPr></a:tc>"
                )
            rows.append(f'<a:tr h="{emu(placed.rows[y])}">{"".join(found)}</a:tr>')
        grid = "".join(f'<a:gridCol w="{emu(width)}"/>' for width in placed.columns)
        box = replace(cast(Box, placed.box), width=sum(placed.columns))
        self.shapes.append(
            f"<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr {self.id('table')}/><p:cNvGraphicFramePr>"
            '<a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f"{self.xfrm(box, 'p:xfrm')}<a:graphic>"
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            f'<a:tbl><a:tblPr firstRow="1"><a:tableStyleId>{NO_STYLE}</a:tableStyleId></a:tblPr>'
            f"<a:tblGrid>{grid}</a:tblGrid>{''.join(rows)}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>"
        )
        self.caption(placed, table.caption)


def _hundredths(points: float) -> int:
    """`points` in DrawingML's hundredths of a point."""
    return round(points * HUNDREDTHS)


@functools.cache
def _width(files: tuple[Path, ...], words: str, family: str, size: float, weight: int) -> float:
    """The width of `words` in points, as Typst shapes it."""
    return engine.measure([(words, family, size, weight)], files)[0][0]
