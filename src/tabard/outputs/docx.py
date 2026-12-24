"""A report as a Word file: the brand as its theme and named styles, the report's flow (title block, prose, lists,
tables, notes, cards, metrics, columns, figures) as Word's own paragraphs and tables, which Word lays out on its pages
(docs/design.md, "Office: PowerPoint and Word").

Dependency direction: the write layer, beside `web`. It imports `ooxml`, `pages`, `blocks` and `brand`.
"""

import re
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import cast

from .. import markers
from ..blocks import (
    ENTRY_HANG,
    MARKERS,
    POINTS_PER_MM,
    Card,
    CodeBlock,
    Columns,
    Equation,
    FigureBlock,
    Footnote,
    Front,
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
    References,
    Rule,
    Run,
    Table,
    Text,
    caption_runs,
    cell_look,
    cell_runs,
    points,
    prose,
    top_level,
)
from ..brand import WHITE, Brand, as_svg, variant
from ..errors import InvalidError
from ..layouts import LINE
from ..pages import ASCENT, Box, Pages, Piece, Placed, Sheet, Spot, measure_applies, running_inset
from .ooxml import (
    RECTANGLE,
    RELATIONSHIPS,
    Blip,
    Package,
    attribute,
    blip,
    cell_margin,
    emu,
    fitted,
    pictures_of_maths,
    pitch,
    reach,
    text,
    theme,
    typeface,
)

__all__ = ["LARGEST", "check_paper", "write"]

WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"
PLACING = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
PICTURE = "http://schemas.openxmlformats.org/drawingml/2006/picture"
SHAPE = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
NAMESPACES = (
    f'xmlns:w="{WORD}" xmlns:r="{RELATIONSHIPS}" xmlns:wp="{PLACING}" xmlns:a="{DRAWING}" xmlns:pic="{PICTURE}" '
    f'xmlns:wps="{SHAPE}"'
)
CONTENT = "application/vnd.openxmlformats-officedocument.wordprocessingml"
TWIPS = 20
"""Word's lengths are twentieths of a point (ECMA-376 Part 1, 17.18.104)."""
EIGHTHS = 8
"""Word's border widths are eighths of a point (17.3.4)."""
HALF = 2
VERTICAL = {"": "baseline", "super": "superscript", "sub": "subscript"}
"""A run's `script` as `w:vertAlign` says it (ECMA-376 Part 1, 17.18.96)."""
"""Word's font sizes are half-points (17.3.2.38)."""
REGULAR = 400
"""The weight of plain text (OpenType's usWeightClass names 400 regular)."""
LEVELS = 9
"""The levels of a Word list (17.9.6: `ilvl` 0 to 8)."""
BOOKMARK = re.compile(r"[^A-Za-z0-9_]")
"""What a bookmark's name cannot hold: Word takes letters, digits and underscores, a letter first (17.13.6.2)."""
SIDES = ("top", "left", "bottom", "right")
SEPARATOR = 1.0
"""The height in points of the paragraph after a table: Word joins two tables with no paragraph between them, and a
cell ends with one (17.4.66); one point shows nothing."""
PAGE_BREAK = (
    f'<w:p><w:pPr><w:pageBreakBefore/><w:spacing w:before="0" w:after="0" w:line="{round(SEPARATOR * TWIPS)}" '
    'w:lineRule="exact"/></w:pPr></w:p>'
)
"""A paragraph that starts a page, `SEPARATOR` tall: what follows it starts there."""
FOOTNOTE_PROPERTIES = '<w:footnotePr><w:footnote w:id="-1"/><w:footnote w:id="0"/></w:footnotePr>'
"""The settings that name a document's two separator footnotes (17.11.12), the ids Word writes."""
SEPARATORS = "".join(
    f'<w:footnote w:type="{kind}" w:id="{number}"><w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/>'
    f"</w:pPr><w:r><w:{kind}/></w:r></w:p></w:footnote>"
    for kind, number in (("separator", -1), ("continuationSeparator", 0))
)
"""The separator and the continuation separator: the rule above a page's notes (17.11.23)."""
BREAK = "<w:r><w:br/></w:r>"
"""A line break: the next run starts a line."""
WITH_NEXT = "<w:keepNext/>"
"""A paragraph on the page of the one after it (17.3.1.15): a heading, a picture over its caption."""
WHOLE = "<w:keepLines/>"
"""A paragraph's lines on one page (17.3.1.14): one of a block Typst keeps on a page (`breakable: false`, `whole`)."""
SHARE = {"left": 0.0, "top": 0.0, "center": 0.5, "middle": 0.5, "right": 1.0, "bottom": 1.0}
"""How far along the room an area leaves, across or down, its content sits, as its `align` names it."""
DOWN = {"top": "t", "middle": "ctr", "bottom": "b"}
"""A text box's `anchor` (20.1.10.59) for an area's `align` down."""
SMALLEST = 1.0
"""The narrowest side, in points, of a picture Quick Look draws: it left out a letter's 0.7 pt fold marks (drawn at 1
pt, not at 0.99)."""
TABLE_STYLE = "BrandTable"
"""The id of the table style a table of data is in: its header row, rules and stripes."""
EM_SPACE = " "
"""The space between the author and the date, and between items at a page's edge: an em, near Typst's `gap`."""


LARGEST = 22 * 72
"""The longest side of a page Word sets, in points: 22 inches (Word's Page Setup takes no more)."""


def check_paper(paper: tuple[float, float]) -> None:
    """Check that Word can hold a page of `paper` (its width and height in points), before anything is laid out.

    Raises:
        InvalidError: a side is longer than Word's 22 inches.
    """
    if max(paper) > LARGEST:
        raise InvalidError(
            f"a page of {paper[0] / 72:.4g} by {paper[1] / 72:.4g} in is larger than Word's largest, 22 in a side: "
            "save this paper as a PDF"
        )


def write(front: Front, pages: Pages, brand: Brand, path: Path, *, mode: str) -> None:
    """Write the report laid out as `pages` (its blocks as placed, its art) to `path` as a Word file in `brand`'s
    `mode`: its title block showing `front`, then its blocks in order."""
    report = _Report(front, pages, brand, mode)
    opening, over = report.title_block()
    # the content as sections of one or several columns, the summary and each wide block across the page
    sections: list[tuple[int, str]] = [(1, "")]
    broken = False
    for index, placed in enumerate(pages.placed):
        if isinstance(placed.block, PageBreak):
            broken = True  # the next block starts a page; as Typst's weak break, none at the end, two make one
            continue
        # after a cover, the report proper starts a page of its own; without one it runs on under the summary
        summary = bool(index) and index == pages.summary and pages.sheets[0].title == "cover"
        before = report.section if index in (0, pages.summary) else report.gap
        if not index and pages.sheets[0].title in ("cover", None):
            before = 0  # no title block over it (a cover's on a page of its own): at the flow's top, as Typst sets it
        across = index < pages.summary or getattr(placed.block, "wide", False)
        count = 1 if across else pages.columns
        if sections[-1][0] != count:
            sections.append((count, ""))
        xml = ""
        if broken or summary:
            xml += PAGE_BREAK
            before, over = 0, SEPARATOR  # at a page's top, as Typst: no space above
            broken = False
        xml += report.block(placed, report.width if across else report.column, before=before, over=over)
        sections[-1] = (count, sections[-1][1] + xml)
        over = report.end(placed)
    if not sections[0][1] and len(sections) > 1 and pages.sheets[0].title == "cover":
        sections.pop(0)  # no summary after a cover: the columns' section is the first
    report.finish(path, opening, sections)


@dataclass(frozen=True)
class _Style:
    """How text looks: its font role, size, colour, weight, line spacing (a share of the size) and slant."""

    role: str
    size: float
    color: str
    weight: int
    leading: float
    italic: bool = False


@dataclass(frozen=True)
class _Named:
    """A paragraph style: its id and the name Word shows, the look of its text, the space above it (Typst's, as
    `spacing` takes it) and its other paragraph properties (`extra` those Word reads before the spacing, `later`
    those after it)."""

    key: str
    name: str
    look: _Style
    before: float = 0
    extra: str = ""
    later: str = ""


@dataclass(frozen=True)
class _Boxed:
    """A box as Word draws it: a cell holding `content`, filled and outlined, its content inset (top, left, bottom,
    right) in points."""

    content: str
    fill: str
    outline: str
    inset: tuple[float, float, float, float]


type _Look = dict[str, str | int | bool]
"""A run's look as Word reads it, property by property: font, bold, italic, colour, size, underline."""


@dataclass
class _Report:
    """The Word file being made: its package, the brand in the saved mode, the lists, bookmarks and drawings so far."""

    front: Front
    pages: Pages
    brand: Brand
    mode: str
    package: Package = field(default_factory=Package)
    numbered: list[tuple[int, int]] = field(default_factory=list)
    """Each numbered list's level and first number, in order (its `numId` is its place from 2; 1 is the bullets)."""
    drawings: int = 0
    bookmarks: int = 0
    tall: dict[str, float] = field(default_factory=dict)
    """How tall the running line at each edge (top, bottom) is, the taller of the two layouts' (`line`)."""
    notes: list[Footnote] = field(default_factory=list)
    """The footnotes whose marks are written so far: their notes make the footnotes part (`footnotes`)."""
    part: str = "word/document.xml"
    """The part the runs being written go in: a picture or a link there is related from it (a note's: `footnotes`)."""

    def __post_init__(self) -> None:
        """The brand's text styles and spaces, and the page, in the saved mode; the bookmark of each heading id."""
        self.text = self.brand.style("text", self.mode, "page")
        self.gap, self.section, self.pad, self.cell, self.rule, self.logo_height, self.margin = (
            self.brand.space(name, "page") * POINTS_PER_MM
            for name in ("gap", "section", "pad", "cell", "rule", "logo", "margin")
        )
        self.paper = self.pages.paper
        self.width = self.pages.sheets[0].flow.width
        self.column = (self.width - (self.pages.columns - 1) * self.pages.gutter) / self.pages.columns
        blocks = [placed.block for placed in self.pages.placed]
        self.maths = pictures_of_maths(self.brand, blocks, size=self.text.size, ink=self.text.color)
        self.top = top_level(blocks)
        headings = (item for block in blocks for item in prose(block) if isinstance(item, Heading))
        self.anchors = {
            heading.id: f"h{number}_{BOOKMARK.sub('_', heading.id)[:30]}"
            for number, heading in enumerate(headings, start=1)
            if heading.id is not None
        }
        self.named = {style.key: style for style in self.named_styles()}
        code = self.brand.style("code", self.mode, "page")
        self.characters: dict[str, _Look] = {  # the character styles: what each sets over its paragraph's look
            "Hyperlink": {"color": self.text.link[1:].upper(), "underline": True},
            "CodeChar": {
                key: value
                for key, value in self.look(_Style("mono", code.size, code.color, REGULAR, 0)).items()
                if key in ("font", "color", "size")
            },
        }

    # --- text ---------------------------------------------------------------------------------------------------------

    def body(self) -> _Style:
        """How body text looks."""
        return _Style("body", self.text.size, self.text.color, REGULAR, self.text.line_spacing)

    def named_styles(self) -> list[_Named]:
        """The paragraph styles, one for each look the report's text takes, each with the space above it: body text,
        the title block's, headings, lists, quotes, code, captions, a table's cells, the boxes' titles and text, metric
        tiles' values and labels, the running text. A title block in `[cover]`'s colours (a band, a cover) has them.

        Returns:
            The styles, Normal first.
        """
        t, mode = self.text, self.mode
        quote, code = self.brand.style("quote", mode, "page"), self.brand.style("code", mode, "page")
        refs = self.brand.style("references", mode, "page")
        hang = f'<w:ind w:left="{_twips(refs.size * ENTRY_HANG)}" w:hanging="{_twips(refs.size * ENTRY_HANG)}"/>'
        cover, table = self.brand.style("cover", mode, "page"), self.brand.style("table", mode, "page")
        note, card = self.brand.style("note", mode, "page"), self.brand.style("card", mode, "page")
        metric, running = self.brand.style("metric", mode, "page"), self.brand.style("running", mode, "page")
        band = self.pages.sheets[0].title in ("band", "cover")
        title_color, words_color = (cover.title, cover.text) if band else (t.heading, t.muted)
        rule = ""
        if quote.rule is not None:
            space = min(31, round(self.pad))  # a border's space: 31 points at most (17.18.2)
            line = f'w:val="single" w:sz="{_eighths(self.rule)}" w:space="{space}" w:color="{quote.rule[1:]}"'
            rule = f"<w:pBdr><w:left {line}/></w:pBdr>"
        body = self.body()
        tab = f'<w:tabs><w:tab w:val="right" w:pos="{_twips(self.width)}"/></w:tabs>'
        headings = [
            _Named(
                f"Heading{depth + 1}",
                f"heading {depth + 1}",
                _Style(
                    "heading", self.brand.heading_size(depth, "page"), t.heading, t.heading_weight,
                    t.heading_line_spacing,
                ),
                self.section,
                WITH_NEXT,
                f'<w:outlineLvl w:val="{depth}"/>',
            )
            for depth in range(6)
        ]  # fmt: skip
        lists = [
            _Named(key, name, body, self.gap, f'<w:numPr><w:numId w:val="{number}"/></w:numPr>')
            for key, name, number in (("ListBullet", "List Bullet", 1), ("ListNumber", "List Number", 2))
        ]
        shade = f'<w:shd w:val="clear" w:color="auto" w:fill="{code.background[1:].upper()}"/>'
        leading, heads = t.line_spacing, t.heading_line_spacing
        return [
            _Named("Normal", "Normal", body, self.gap),
            _Named(
                "Title",
                "Title",
                _Style("heading", cover.title_size, title_color, cover.title_weight, heads),
                extra=WITH_NEXT + WHOLE,
            ),
            _Named(
                "Subtitle",
                "Subtitle",
                _Style("body", cover.subtitle_size, words_color, REGULAR, heads),
                self.gap,
                WITH_NEXT + WHOLE,
            ),
            _Named("Byline", "Byline", _Style("body", cover.size, words_color, REGULAR, heads), self.section, WHOLE),
            *headings,
            *lists,
            _Named(
                "Quote",
                "Quote",
                _Style(quote.font, quote.size, quote.color, quote.weight, leading, quote.style == "italic"),
                self.gap,
                WHOLE + rule,
                f'<w:ind w:left="{_twips(self.pad)}"/>',
            ),
            _Named("Code", "Code", _Style("mono", code.size, code.color, REGULAR, leading), self.gap, WHOLE + shade),
            # the caption's own space, or the gap under what it follows, the larger: as Typst sets two blocks apart
            _Named(
                "Caption",
                "caption",
                _Style("body", t.caption_size, t.muted, REGULAR, leading),
                max(self.cell, self.gap),
                WHOLE,
            ),
            _Named(  # `[references]`: the reference list's entries, the number a tab from the text
                "Bibliography",
                "Bibliography",
                _Style("body", refs.size, t.color, REGULAR, leading),
                self.gap,
                "",
                hang if refs.hanging else "",
            ),
            _Named("FootnoteText", "footnote text", replace(body, size=t.caption_size)),
            _Named("TableText", "Table Text", _Style("body", table.size, table.text, REGULAR, leading)),
            _Named(
                "TableHeading",
                "Table Heading",
                _Style("body", table.size, table.header_text, table.header_weight, leading),
            ),
            _Named("NoteTitle", "Note Title", _Style("body", note.title_size, note.text, note.title_weight, leading)),
            _Named("NoteText", "Note Text", _Style("body", note.size, note.text, REGULAR, leading), self.gap),
            _Named("CardTitle", "Card Title", _Style("heading", card.title_size, card.title, card.title_weight, heads)),
            _Named("CardText", "Card Text", _Style("body", card.size, card.text, REGULAR, leading), self.gap),
            _Named(
                "MetricValue",
                "Metric Value",
                _Style("heading", metric.value_size, metric.value, metric.value_weight, heads),
            ),
            _Named(
                "MetricLabel",
                "Metric Label",
                _Style("body", metric.label_size, metric.label, REGULAR, leading),
                self.cell,
            ),
            *(
                _Named(key, key.lower(), _Style("body", running.size, running.text, REGULAR, leading), extra=tab)
                for key in ("Header", "Footer")
            ),
            *(
                _Named(_area(sheet, spot), _area(sheet, spot, " "), self.voiced(spot))
                for sheet in self.pages.sheets
                for spot in sheet.spots
                if spot.takes in ("text", "report") and spot.edge is None
            ),
        ]

    @staticmethod
    def voiced(spot: Spot) -> _Style:
        """How a page area's text looks: its voice."""
        voice = spot.voice
        return _Style(voice.role, voice.size, voice.color, voice.weight, voice.leading)

    def look(self, style: _Style) -> _Look:
        """How Word reads text in `style`: the family it selects the weight by and the bold switch, italic, colour,
        size, and no underline.

        Returns:
            The look.
        """
        face = typeface(self.brand, style.role, style.weight)
        return {  # in the order the schema lists run properties (CT_RPr)
            "font": face.name,
            "bold": face.bold,
            "italic": style.italic,
            "small_caps": False,
            "color": style.color[1:].upper(),
            "size": round(style.size * HALF),
            "underline": False,
            "script": "",
        }

    @staticmethod
    def properties(look: _Look, given: _Look | None = None, character: str = "") -> str:
        """Run properties: the character style `character`, then each property of `look` that differs from `given`
        (what the run's styles already give it; all that are set, without them).

        Returns:
            The `w:rPr`, or nothing when the run has none of its own.
        """
        found = f'<w:rStyle w:val="{character}"/>' if character else ""
        for key, value in look.items():
            if (value in (False, "")) if given is None else given[key] == value:  # nothing to switch off, or given
                continue
            if key == "font":
                name = attribute(str(value))
                found += f"<w:rFonts w:ascii={name} w:hAnsi={name} w:cs={name}/>"
            elif key in ("bold", "italic"):
                found += f"<w:{key[0]}/>" if value else f'<w:{key[0]} w:val="0"/>'
            elif key == "small_caps":
                found += "<w:smallCaps/>" if value else '<w:smallCaps w:val="0"/>'
            elif key == "script":
                found += f'<w:vertAlign w:val="{VERTICAL[str(value)]}"/>'
            elif key == "color":
                found += f'<w:color w:val="{value}"/>'
            elif key == "size":
                found += f'<w:sz w:val="{value}"/>'
            else:
                found += f'<w:u w:val="{"single" if value else "none"}"/>'
        return f"<w:rPr>{found}</w:rPr>" if found else ""

    def room(self, style: _Style) -> tuple[float, float]:
        """How Word sets a line in `style` against Typst's (cap height to baseline): at least Typst's pitch apart
        (`spacing`), and never shorter than its face's own line (`reach`), which LibreOffice sets where a heading's
        tight line spacing gives a shorter pitch; its baseline the face's descender above its foot.

        Returns:
            What the line holds over Typst's, and how far of that is under the baseline, in points.
        """
        line = pitch(self.brand, self.brand.font(style.role).family, style.size, style.weight, style.leading)
        ascent, depth = reach(self.brand, style.role, style.size, style.weight)
        return max(line, ascent + depth) - (line - style.leading * style.size), depth

    def spacing(self, style: _Style, before: float, over: float | None = None) -> str:
        """A paragraph's spacing: lines at least Typst's pitch apart (an exact line cuts text set bigger, and a
        picture), `before` points of Typst's spacing above it, under what reaches `over` points under the baseline over
        it (`end`; without it, a line in `style`).

        Returns:
            The `w:spacing`.
        """
        line = pitch(self.brand, self.brand.font(style.role).family, style.size, style.weight, style.leading)
        # Typst's space runs from the baseline over it to this line's cap height; Word's from what reaches under that
        # baseline to this line's top, its baseline what the line holds over Typst's less its depth lower
        held, depth = self.room(style)
        space = max(0.0, before - held + depth - (depth if over is None else over))
        return f'<w:spacing w:before="{_twips(space)}" w:after="0" w:line="{_twips(line)}" w:lineRule="atLeast"/>'

    def run(self, run: Run, style: _Style, name: str) -> str:
        """One run in `style` in a paragraph of style `name`, strong, emphasised, code and links as Typst sets them: a
        link in the Hyperlink style, code in Code Char, and only what still differs from those and the paragraph's
        style its own.

        Returns:
            The `w:r`, in its `w:hyperlink` for a link.
        """
        if run.footnote is not None:
            self.notes.append(run.footnote)
            mark = f'<w:footnoteReference w:id="{run.footnote.number}"/>'
            return f'<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr>{mark}</w:r>'
        if run.text == "\n":
            return BREAK
        if run.math:
            made = self.maths[run.text, False]
            return self.inline(
                self.blip(made.svg.encode(), ".svg", self.part), (made.width, made.height), run.text, lower=made.lower
            )
        look = replace(style, italic=style.italic or run.emphasis)
        if run.strong:
            look = replace(look, weight=self.text.strong_weight)
        if run.code:
            code = self.brand.style("code", self.mode, "page")
            look = replace(look, role="mono", size=code.size, color=code.color)
        if run.link is not None:
            look = replace(look, color=self.text.link)
        character = "Hyperlink" if run.link is not None else "CodeChar" if run.code else ""
        given = self.look(self.named[name].look) | self.characters.get(character, {})
        shown = self.look(look) | {
            "underline": run.link is not None,
            "small_caps": run.small_caps,
            "script": run.script,
        }
        words = f'<w:r>{self.properties(shown, given, character)}<w:t xml:space="preserve">{text(run.text)}</w:t></w:r>'
        if run.link is None:
            return words
        if run.link.startswith("#"):
            return f'<w:hyperlink w:anchor="{self.anchors[run.link[1:]]}">{words}</w:hyperlink>'
        return f'<w:hyperlink r:id="{self.package.link(self.part, run.link)}">{words}</w:hyperlink>'

    def paragraph(
        self,
        runs: str,
        style: _Style,
        *,
        before: float,
        over: float | None = None,
        extra: str = "",
        later: str = "",
        name: str = "Normal",
    ) -> str:
        """A paragraph of `runs` in `style`, `before` points of Typst's spacing above it (under `over`: `spacing`),
        with more properties (`extra` those Word reads before the spacing, `later` those after it, each in their order)
        in the named style `name`. The spacing is the paragraph's own as well as its style's: a reader that ignores a
        style's spacing sets the same.

        Returns:
            The `w:p`.
        """
        spacing = self.spacing(style, before, over)
        return f'<w:p><w:pPr><w:pStyle w:val="{name}"/>{extra}{spacing}{later}</w:pPr>{runs}</w:p>'

    def words(
        self,
        runs: Iterable[Run],
        style: _Style,
        *,
        before: float,
        over: float | None = None,
        extra: str = "",
        later: str = "",
        name: str = "Normal",
    ) -> str:
        """A paragraph of `runs` in `style`, in the named style `name`."""
        runs_xml = "".join(self.run(run, style, name) for run in runs)
        return self.paragraph(runs_xml, style, before=before, over=over, extra=extra, later=later, name=name)

    def prose(
        self,
        items: Iterable[Prose],
        style: _Style,
        *,
        before: float = 0,
        indent: float = 0,
        extra: str = "",
        name: str = "Normal",
        kept: Sequence[bool] = (),
        over: float | None = None,
        side: float = 0,
    ) -> str:
        """`items` as paragraphs in `style` and the named style `name` (headings, lists, quotes, code and rules in
        their own), `before` points of space above the first (none at the top of what holds them) under `over`
        (`spacing`), each under the last line of the one before, set in by `indent`, each paragraph with the
        properties `extra` (a quote's rule); each item `kept` marks kept with the next (keepNext: Word lays it out
        itself, whatever its length). Running text (`blocks.RUNNING`) is set in `side` points from the right as well,
        and that much further from the left: the measure (`pages.running_inset`).

        Returns:
            The paragraphs.
        """
        found = []
        shift = self.indent(indent + side, side)
        for index, item in enumerate(items):
            match item:
                case Paragraph(runs, entry, column) if entry is not None:
                    found.append(self.entry(runs, entry, column, before=before, over=over, side=side))
                case Paragraph(runs):
                    keep = WITH_NEXT * (index < len(kept) and kept[index])
                    found.append(
                        self.words(runs, style, before=before, over=over, extra=keep + extra, later=shift, name=name)
                    )
                case Heading(level, runs, anchor):
                    space = max(before, self.section) if before else 0
                    found.append(self.heading(level, runs, anchor, before=space, over=over, side=side))
                case ListBlock():
                    found.append(self.items(item, style, before=before, over=over, depth=0, name=name, side=side))
                case Quote(content):
                    found.append(self.quote(content, before=before, over=over, indent=indent, side=side))
                case CodeBlock(code):
                    found.append(self.code(code, style, before=before, over=over))
                case Rule():
                    line = f'w:val="single" w:sz="{_eighths(self.rule)}" w:space="0" w:color="{self.text.rule[1:]}"'
                    rule = f"<w:pBdr><w:bottom {line}/></w:pBdr>"
                    found.append(self.paragraph("", style, before=before, over=over, extra=rule))
            before, over = self.gap, self.room(self.last(item, style))[1]
        return "".join(found)

    @staticmethod
    def indent(left: float, right: float = 0, hanging: float = 0) -> str:
        """The `w:ind` that sets a paragraph in `left` and `right` points (the first line `hanging` out of the left);
        nothing for none.

        Returns:
            The element, or an empty string.
        """
        if not (left or right or hanging):
            return ""
        out = f' w:right="{_twips(right)}"' if right else ""
        out += f' w:hanging="{_twips(hanging)}"' if hanging else ""
        return f'<w:ind w:left="{_twips(left)}"{out}/>'

    def entry(
        self,
        runs: Iterable[Run],
        number: Sequence[Run],
        column: float,
        *,
        before: float,
        over: float | None,
        side: float = 0,
    ) -> str:
        """An entry of the reference list in the Bibliography style (`[references]`): a numbered entry has its `number`
        in the number's colour, a tab stop and its `runs` after it, `column` ems of the entry's text from the left, the
        lines after the first starting there too, as every entry of its list; a style with no number (author-date) has
        the text alone, hanging by `ENTRY_HANG` when the kit says so.

        Returns:
            The `w:p`.
        """
        refs, named = self.brand.style("references", self.mode, "page"), self.named["Bibliography"]
        marked = replace(named.look, color=refs.number)
        hang = refs.size * column if number else refs.size * ENTRY_HANG if refs.hanging else 0
        stop = f'<w:tabs><w:tab w:val="left" w:pos="{_twips(side + hang)}"/></w:tabs>' if number else ""
        place = self.indent(side + hang, side, hang) if side or number else ""
        label = "".join(self.run(run, marked, "Bibliography") for run in number)
        gap = "<w:r><w:tab/></w:r>" if number else ""
        words = "".join(self.run(run, named.look, "Bibliography") for run in runs)
        return self.paragraph(
            label + gap + words, named.look, before=before, over=over, extra=stop, later=place, name="Bibliography"
        )

    def last(self, item: Prose, style: _Style) -> _Style:
        """How the last line of `item`, set in `style`, looks: a heading's, a quote's or code's own, else `style`."""
        match item:
            case Paragraph(entry=entry) if entry is not None:
                return self.named["Bibliography"].look
            case Heading(level):
                return self.heading_style(level)[0]
            case Quote():
                return self.named["Quote"].look
            case CodeBlock():
                return self.mono(style)
        return style

    def quote(
        self, content: Iterable[Prose], *, before: float, over: float | None, indent: float, side: float = 0
    ) -> str:
        """A quote in the Quote style, `[quote]`'s look, set in by the pad, its rule (where it has one) down its left
        side at the pad's distance from its text, as Typst draws it; on one page, as Typst keeps it: each paragraph's
        lines, each with the next but the last.

        Returns:
            The paragraphs.
        """
        quote, (*kept, last) = self.named["Quote"], content
        shift = indent + self.pad
        found = self.prose(
            kept,
            quote.look,
            before=before,
            over=over,
            indent=shift,
            extra=WITH_NEXT + quote.extra,
            name=quote.key,
            side=side,
        )
        before, over = (self.gap, self.room(self.last(kept[-1], quote.look))[1]) if kept else (before, over)
        return found + self.prose(
            (last,), quote.look, before=before, over=over, indent=shift, extra=quote.extra, name=quote.key, side=side
        )

    def heading_style(self, level: int) -> tuple[_Style, str]:
        """How a heading of `level` looks (one step smaller per level below the report's top), and its style's name.

        Returns:
            The look and the name.
        """
        depth = level - self.top
        style = _Style(
            "heading",
            self.brand.heading_size(depth, "page"),
            self.text.heading,
            self.text.heading_weight,
            self.text.heading_line_spacing,
        )
        return style, f"Heading{min(depth + 1, 6)}"

    def heading(
        self, level: int, runs: Sequence[Run], anchor: str | None, *, before: float, over: float | None, side: float = 0
    ) -> str:
        """A heading in its level's style (`heading_style`), kept with what follows it; a bookmark where it has an id,
        so a link to it lands there.

        Returns:
            The `w:p`.
        """
        style, named = self.heading_style(level)
        words = "".join(self.run(run, style, named) for run in runs)
        if anchor is not None:
            self.bookmarks += 1
            mark, name = self.bookmarks, self.anchors[anchor]
            words = f'<w:bookmarkStart w:id="{mark}" w:name="{name}"/>{words}<w:bookmarkEnd w:id="{mark}"/>'
        return self.paragraph(
            words, style, before=before, over=over, extra=WITH_NEXT, later=self.indent(side, side), name=named
        )

    def items(
        self,
        block: ListBlock,
        style: _Style,
        *,
        before: float,
        over: float | None = None,
        depth: int,
        name: str,
        side: float = 0,
    ) -> str:
        """A list in List Bullet or List Number: each item's first paragraph numbered or bulleted (a numbered list
        counts from its `start`), its other parts under its text in the named style `name` (the list's surroundings'),
        a list in it a level deeper.

        Returns:
            The paragraphs.
        """
        level = min(depth, LEVELS - 1)
        numbering = 1
        if block.ordered:
            self.numbered.append((level, block.start))
            numbering = len(self.numbered) + 1
        found = []
        for number, entry in enumerate(block.items, start=1):
            space = before if number == 1 else 0.0  # items are a line apart: `list.spacing` is the leading
            for index, part in enumerate(entry):
                if index == 0 and isinstance(part, Paragraph):
                    marked = f'<w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{numbering}"/></w:numPr>'
                    kind = "ListNumber" if block.ordered else "ListBullet"
                    under = over if number == 1 else None
                    place = self.indent(side + self.hang() * (level + 1), side, self.hang()) if side else ""
                    found.append(
                        self.words(part.runs, style, before=space, over=under, extra=marked, later=place, name=kind)
                    )
                elif isinstance(part, ListBlock):
                    found.append(self.items(part, style, before=0, depth=depth + 1, name=name, side=side))
                else:
                    shift = self.hang() * (level + 1)
                    found.append(self.prose((part,), style, before=self.gap, indent=shift, name=name, side=side))
        return "".join(found)

    def hang(self) -> float:
        """How far a list's text sits in from its marker, a level deeper each: the marker and half an em (Typst's
        `body-indent`), taken as one and a half of the body's size.

        Returns:
            The distance in points.
        """
        return self.text.size * 1.5

    def mono(self, style: _Style) -> _Style:
        """How a code block in text of `style` looks: `[code]`'s mono font, size and colour, upright, regular."""
        look = self.brand.style("code", self.mode, "page")
        return replace(style, role="mono", size=look.size, color=look.color, weight=REGULAR, italic=False)

    def code(self, code: str, style: _Style, *, before: float, over: float | None) -> str:
        """A code block: one paragraph in the mono font on its fill, its lines broken where the code breaks them."""
        mono = self.mono(style)
        lines = BREAK.join(self.run(Run(line or " "), mono, "Code") for line in code.split("\n"))
        return self.paragraph(lines, mono, before=before, over=over, extra=self.named["Code"].extra, name="Code")

    # --- blocks -------------------------------------------------------------------------------------------------------

    def block(self, placed: Placed, width: float, *, before: float, over: float, narrow: bool = True) -> str:
        """A block of the report `width` points wide, `before` points of space above it under what reaches `over`
        points under the baseline over it (`end`), as Word's paragraphs and tables (a table's space a paragraph as
        tall, less that). Running text is set in to the measure (`pages.running_inset`) unless it is not `narrow`, as in
        a column of a row.

        Returns:
            Its paragraphs and tables.

        Raises:
            AssertionError: a `References` block, which `refs.resolve` replaces before any writer.
        """
        block = placed.block
        above = max(0.0, before - over)
        match block:
            case Text(content):
                side = (
                    running_inset(self.brand, width)
                    if narrow and measure_applies(self.pages.sheets[0], self.pages.columns)
                    else 0
                )
                return self.prose(content, self.body(), before=before, over=over, kept=placed.kept, side=side)
            case Note() | Card() | Metric():
                return self.spacer(above) + self.row([self.boxed(block)], [width], width)
            case Metrics():
                return self.spacer(above) + self.row(
                    [self.boxed(cast(Metric, part.block)) for part in placed.parts], None, width
                )
            case Columns():
                # a box among them a cell of the row itself: LibreOffice moved or split a box in a table of its own
                items = [
                    self.boxed(part.block)
                    if isinstance(part.block, Note | Card | Metric)
                    else self.block(part, column, before=0, over=0, narrow=False)
                    for part, column in zip(placed.parts, placed.columns, strict=True)
                ]
                return self.spacer(above) + self.row(items, placed.columns, width)
            case Table():
                table = self.table(block, placed.columns)
                # the caption over it, on its first rows' page, a cell's space between them
                titled = self.caption(block.caption, over=0, kept=True) + self.spacer(self.cell, kept=True)
                return self.spacer(above) + (titled if block.caption is not None else "") + table
            case FigureBlock():
                svg = cast(str, placed.drawing)
                root = ElementTree.fromstring(svg)  # noqa: S314  (a figure's drawing: expat caps expansion, fetches nothing)
                size = (points(root.get("width")) or width, points(root.get("height")) or width)
                picture = self.inline(self.blip(svg.encode(), ".svg"), size, block.caption or "")
                return self.pictured(picture, block.caption, before=before, over=over)
            case Image(path, alt, caption, markers=marked) if marked:
                # the picture and its markers as one SVG, drawn as Typst draws them
                found = self.blip(cast(str, placed.drawing).encode(), ".svg")
                picture = self.inline(found, (width, width / found.aspect), alt)
                return self.pictured(picture, caption, before=before, over=over) + self.legend(marked)
            case Image(path, alt, caption):
                found = self.blip(path.read_bytes(), path.suffix.lower())
                picture = self.inline(found, (width, width / found.aspect), alt)
                return self.pictured(picture, caption, before=before, over=over)
            case Equation():
                return self.equation(block, width, before=before, over=over)
            case PageBreak():
                return PAGE_BREAK
            case References():
                raise AssertionError("refs.resolve leaves no References block for a writer")

    def equation(self, block: Equation, width: float, *, before: float, over: float) -> str:
        """A display equation as a picture, centred on its line, its number (`block.tag`) at the right margin: tab stops
        at the middle and the end of the line; the source is the picture's alternative text.

        Returns:
            The paragraph.
        """
        made = self.maths[block.source, True]
        scale = min(1.0, width / made.width)  # a line's width at most
        picture = self.inline(
            self.blip(made.svg.encode(), ".svg"), (made.width * scale, made.height * scale), block.source
        )
        middle = f'<w:tab w:val="center" w:pos="{_twips(width / 2)}"/>'
        end = f'<w:tab w:val="right" w:pos="{_twips(width)}"/>'
        stops = f"<w:tabs>{middle}{end}</w:tabs>"
        tab = "<w:r><w:tab/></w:r>"
        number = "" if block.tag is None else tab + self.run(Run(block.tag), self.body(), "Normal")
        held, depth = self.room(self.body())
        return self.paragraph(tab + picture + number, self.body(), before=before + held - depth, over=over, extra=stops)

    def pictured(self, picture: str, caption: str | None, *, before: float, over: float) -> str:
        """A picture in a paragraph of its own, `before` points under what reaches `over` under the baseline over it
        (`spacing`), its caption under it, on the caption's page, as Typst keeps them.

        Returns:
            The paragraphs.
        """
        held, depth = self.room(self.body())
        kept = WITH_NEXT * (caption is not None)
        # the picture is its line's top, its foot the baseline: the line holds only the descender more than Typst's
        found = self.paragraph(picture, self.body(), before=before + held - depth, over=over, extra=kept)
        return found + self.caption(caption, over=depth)

    def end(self, placed: Placed) -> float:
        """How far under its last baseline (a box's or table's foot) Word's `placed` block reaches: its last line's
        depth (a picture's line, the body's), or the paragraph after a table (`table_of`).

        Returns:
            The distance in points.
        """
        block = placed.block
        match block:
            case Text(content):
                return self.room(self.last(content[-1], self.body()))[1]
            case FigureBlock() | Image() if block.caption is not None:
                return self.room(self.named["Caption"].look)[1]
            case Image() if block.markers:  # its legend is in the Caption style
                return self.room(self.named["Caption"].look)[1]
            case FigureBlock() | Image() | Equation():
                return self.room(self.body())[1]
        return SEPARATOR

    def spacer(self, height: float, *, kept: bool = False) -> str:
        """An empty paragraph `height` points tall, on the next one's page when `kept`: the space above a table,
        which takes none of its own.

        Returns:
            The paragraph, or nothing for no space.
        """
        if not height:
            return ""
        line = f'w:line="{_twips(height)}" w:lineRule="exact"'
        return f'<w:p><w:pPr>{WITH_NEXT * kept}<w:spacing w:before="0" w:after="0" {line}/></w:pPr></w:p>'

    def caption(self, words: str | None, *, over: float, kept: bool = False) -> str:
        """A caption in the Caption style under a figure or image, which reaches `over` points under its foot or
        baseline (`end`); over a table, `kept` on its page.

        Returns:
            The `w:p`, or nothing without words.
        """
        if words is None:
            return ""
        caption = self.named["Caption"]
        return self.words(
            caption_runs(words),
            caption.look,
            before=0 if kept else caption.before,
            over=over,
            extra=WITH_NEXT * kept + caption.extra,
            name=caption.key,
        )

    def legend(self, markers: Sequence[Marker]) -> str:
        """An image's legend under its caption: a paragraph in the Caption style for each marker, its label strong, then
        its note (Word has no badge to draw beside it).

        Returns:
            The `w:p`s.
        """
        caption = self.named["Caption"]
        return "".join(
            self.words(
                (Run(item.label, strong=True), Run(f"  {item.note}")),
                caption.look,
                before=caption.before if not index else self.cell / 2,
                extra=caption.extra,
                name=caption.key,
            )
            for index, item in enumerate(markers)
        )

    def inset(self, first: _Style, last: _Style) -> tuple[float, float, float, float]:
        """The margins of an outlined box whose text Typst insets by the pad: above, less how much lower Word sets the
        `first` line's baseline (`room`); below, less how far the `last` line reaches under its baseline; each less the
        outline, which Word sets inside the box (Typst draws it on the edge).

        Returns:
            The top, left, bottom and right margins in points.
        """
        held, depth = self.room(first)
        outline = _eighths(self.rule) / EIGHTHS
        top, bottom = (max(0.0, self.pad - by - outline) for by in (held - depth, self.room(last)[1]))
        return top, self.pad, bottom, self.pad

    def boxed(self, block: Note | Card | Metric) -> _Boxed:
        """A note, a card or a metric's tile as Word draws it.

        Returns:
            The box.
        """
        match block:
            case Note():
                return self.note(block)
            case Card():
                return self.card(block)
            case Metric():
                return self.tile(block)

    def note(self, note: Note) -> _Boxed:
        """A note: its kind's outline and fill, its title (a danger note's kind before it) and its text.

        Returns:
            The box.
        """
        look = self.brand.style("note", self.mode, "page")
        outline, fill = cast(tuple[str, str], getattr(look, note.kind))
        title, words = self.named["NoteTitle"], self.named["NoteText"]
        heads = ([note.kind.capitalize()] if note.kind == "danger" else []) + ([note.title] if note.title else [])
        gap = self.text.title_gap * look.size
        content = "".join(
            self.words((Run(head),), title.look, before=0 if index == 0 else gap, name=title.key)
            for index, head in enumerate(heads)
        )
        under = self.room(title.look)[1] if heads else None
        content += self.prose(note.body.content, words.look, before=gap if heads else 0, over=under, name=words.key)
        inset = self.inset(title.look if heads else words.look, self.last(note.body.content[-1], words.look))
        return _Boxed(content, fill, outline, inset)

    def card(self, card: Card) -> _Boxed:
        """A card: its fill and outline, its title in the heading font and its text.

        Returns:
            The box.
        """
        look = self.brand.style("card", self.mode, "page")
        title, words = self.named["CardTitle"], self.named["CardText"]
        content = self.words((Run(card.title),), title.look, before=0, name=title.key)
        content += self.prose(
            card.body.content,
            words.look,
            before=self.text.title_gap * look.size,
            over=self.room(title.look)[1],
            name=words.key,
        )
        inset = self.inset(title.look, self.last(card.body.content[-1], words.look))
        return _Boxed(content, look.background, look.border, inset)

    def tile(self, metric: Metric) -> _Boxed:
        """A metric's tile: `[metric]`'s fill and outline, the value in the heading font, the label and change under
        it.

        Returns:
            The box.
        """
        look = self.brand.style("metric", self.mode, "page")
        value, label = self.named["MetricValue"], self.named["MetricLabel"]
        words = self.run(Run(metric.label), label.look, label.key)
        if metric.change is not None:
            change = replace(label.look, color=look.change)
            words += BREAK + self.run(Run(metric.change), change, label.key)
        content = self.words((Run(metric.value),), value.look, before=0, name=value.key)
        # Typst's value reaches its descenders (`bottom-edge`), as Word's line does: the label's space is from there
        content += self.paragraph(words, label.look, before=label.before, over=0.0, name=label.key)
        inset = self.inset(value.look, label.look)
        return _Boxed(content, look.background, look.border, inset)

    def row(self, items: Sequence[_Boxed | str], widths: Sequence[float] | None, width: float) -> str:
        """Items side by side, `widths` wide (without them: equal, as metric tiles are), a gap between them: a box a
        cell of its own, filled and outlined, anything else a cell's content; not split across pages with a box among
        them, as Typst keeps a box.

        Returns:
            The table.
        """
        if widths is None:
            widths = [(width - self.gap * (len(items) - 1)) / len(items)] * len(items)
        cells, columns = [], []
        for index, (item, column) in enumerate(zip(items, widths, strict=True)):
            if index:
                cells.append(self.cell_of("", self.gap))
                columns.append(self.gap)
            if isinstance(item, _Boxed):
                cells.append(self.cell_of(item.content, column, fill=item.fill, outline=item.outline, inset=item.inset))
            else:
                cells.append(self.cell_of(item, column))
            columns.append(column)
        return self.table_of([cells], columns, whole=any(isinstance(item, _Boxed) for item in items))

    def cell_of(
        self,
        content: str,
        width: float,
        *,
        fill: str = "",
        outline: str = "",
        rule: str = "",
        inset: tuple[float, ...] = (0, 0, 0, 0),
        align: str = "top",
    ) -> str:
        """A table cell `width` points wide holding `content` (it ends with a paragraph, 17.4.66): filled, outlined all
        round or ruled over its top, its content `inset` (top, left, bottom, right) points from its edges, at its
        `align` (top, center, bottom).

        Returns:
            The `w:tc`.
        """
        lines = ""
        for side in SIDES:
            color = outline or (rule if side == "top" else "")
            single = f'w:val="single" w:sz="{_eighths(self.rule)}" w:space="0" w:color="{color[1:].upper()}"'
            lines += f"<w:{side} {single}/>" if color else f'<w:{side} w:val="nil"/>'
        shade = f'<w:shd w:val="clear" w:color="auto" w:fill="{fill[1:].upper()}"/>' if fill else ""
        margins = "".join(f'<w:{side} w:w="{_twips(by)}" w:type="dxa"/>' for side, by in zip(SIDES, inset, strict=True))
        if not content.endswith("</w:p>"):
            content += "<w:p/>"
        return (
            f'<w:tc><w:tcPr><w:tcW w:w="{_twips(width)}" w:type="dxa"/><w:tcBorders>{lines}</w:tcBorders>{shade}'
            f'<w:tcMar>{margins}</w:tcMar><w:vAlign w:val="{align}"/></w:tcPr>{content}</w:tc>'
        )

    def table_of(
        self,
        rows: Sequence[Sequence[str]],
        widths: Sequence[float],
        *,
        header: bool = False,
        indent: float = 0,
        height: float = 0,
        whole: bool = False,
        kept: bool = False,
    ) -> str:
        """A table of `rows` of cells, its columns `widths` points wide, set as given (fixed), `indent` points in from
        the margin, each row `height` points tall exactly (0: as its content), not split across pages when `whole` (a
        box, as Typst keeps it); with a `header`, a table of data: its first row repeated on each page, in the Brand
        Table style (its header row and, where the brand stripes rows, its bands); an empty paragraph after it, as
        Word would join two tables with nothing between them, on the next one's page when `kept`.

        Returns:
            The table and the paragraph after it.
        """
        grid = "".join(f'<w:gridCol w:w="{_twips(width)}"/>' for width in widths)
        tall = f'<w:trHeight w:val="{_twips(height)}" w:hRule="exact"/>' if height else ""
        found = []
        for index, cells in enumerate(rows):
            props = "<w:cantSplit/>" * whole + tall + ("<w:tblHeader/>" if header and index == 0 else "")
            found.append(f"<w:tr>{f'<w:trPr>{props}</w:trPr>' if props else ''}{''.join(cells)}</w:tr>")
        named, look = "", ""
        if header:
            banded = self.brand.style("table", self.mode, "page").stripes
            # the parts of the table style it shows (17.4.56): the first row, and the row bands where it has stripes
            shown = 0x0020 | 0x0400 | (0 if banded else 0x0200)
            named = f'<w:tblStyle w:val="{TABLE_STYLE}"/>'
            look = (
                f'<w:tblLook w:val="{shown:04X}" w:firstRow="1" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" '
                f'w:noHBand="{0 if banded else 1}" w:noVBand="1"/>'
            )
        return (
            f'<w:tbl><w:tblPr>{named}<w:tblW w:w="{_twips(sum(widths))}" w:type="dxa"/>'
            f'<w:tblInd w:w="{_twips(indent)}" w:type="dxa"/><w:tblLayout w:type="fixed"/>{look}</w:tblPr>'
            f"<w:tblGrid>{grid}</w:tblGrid>{''.join(found)}</w:tbl>" + self.spacer(SEPARATOR, kept=kept)
        )

    def table(self, table: Table, widths: Sequence[float]) -> str:
        """A table: its columns as Typst sized them, the header filled and repeated on each page, rows striped and
        ruled, each cell inset as Typst insets it across, and above and below so its baseline is where Typst's is and
        its row as tall (`room`, the rule over it).

        Returns:
            The table and the paragraph after it.
        """
        look = self.brand.style("table", self.mode, "page")
        rows = []
        for y, values in enumerate((table.columns, *table.rows)):
            fill = look.header if y == 0 else look.stripe if look.stripes and y % 2 == 0 else ""
            named = self.named["TableHeading" if y == 0 else "TableText"]
            style = named.look
            cells = []
            for x, value in enumerate(values):
                align = '<w:jc w:val="right"/>' if table.numeric[x] else ""
                tone, strong = cell_look(value)
                shown = replace(style, color=getattr(look, tone) if tone else style.color)
                if strong:
                    shown = replace(shown, weight=self.text.strong_weight)
                content = self.words(cell_runs(value), shown, before=0, later=align, name=named.key)
                rule = look.border if y > 0 else ""  # a rule over every row but the header
                drawn = _eighths(self.rule) / EIGHTHS if rule else 0  # the rule as Word draws it, over the row
                held, depth = self.room(style)
                top, bottom = (max(0.0, self.cell - by) for by in (held - depth + drawn, depth))
                inset = (top, self.cell, bottom, self.cell)
                cells.append(self.cell_of(content, widths[x], fill=fill, rule=rule, inset=inset))
            rows.append(cells)
        return self.table_of(rows, widths, header=True)

    # --- pictures -----------------------------------------------------------------------------------------------------

    def blip(self, data: bytes, suffix: str, part: str = "word/document.xml", opacity: float = 1) -> Blip:
        """A picture's `a:blip` in `part`."""
        return blip(self.package, part, "word/media", data, suffix, self.brand, opacity=opacity)

    def inline(self, found: Blip, size: tuple[float, float], alt: str, *, lower: float = 0.0) -> str:
        """`found` inline at `size` (points), its `alt` text, as a run, `lower` points down (Word only)."""
        self.drawings += 1
        number = self.drawings
        position = f'<w:rPr><w:position w:val="{-round(lower * 2)}"/></w:rPr>' if lower else ""
        return (
            f'<w:r>{position}<w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
            f'<wp:extent cx="{emu(size[0])}" cy="{emu(size[1])}"/>'
            f'<wp:docPr id="{number}" name="Picture {number}" descr={attribute(alt)}/>'
            f'<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            f"{self.graphic(found, size, number)}</wp:inline></w:drawing></w:r>"
        )

    @staticmethod
    def anchored(box: Box, graphic: str, number: int, name: str, *, behind: bool, alt: str = "") -> str:
        """Drawing `number`, `graphic`, anchored to the page at `box`, behind the text or in front of it, the text not
        wrapped round it, named `name` (what Word's selection pane lists) with its `alt` text.

        Returns:
            The run holding the drawing.
        """
        return (
            '<w:r><w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" '
            f'relativeHeight="{number}" behindDoc="{int(behind)}" locked="1" layoutInCell="1" allowOverlap="1">'
            '<wp:simplePos x="0" y="0"/>'
            f'<wp:positionH relativeFrom="page"><wp:posOffset>{emu(box.x)}</wp:posOffset></wp:positionH>'
            f'<wp:positionV relativeFrom="page"><wp:posOffset>{emu(box.y)}</wp:posOffset></wp:positionV>'
            f'<wp:extent cx="{emu(box.width)}" cy="{emu(box.height)}"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
            f'<wp:wrapNone/><wp:docPr id="{number}" name={attribute(f"{name} {number}")} descr={attribute(alt)}/>'
            f"<wp:cNvGraphicFramePr/>{graphic}</wp:anchor></w:drawing></w:r>"
        )

    def graphic(self, found: Blip, size: tuple[float, float], number: int, cut: str = "") -> str:
        """The picture `found` at `size` (points), cropped by `cut`, as a drawing's `a:graphic`."""
        extent = f'cx="{emu(size[0])}" cy="{emu(size[1])}"'
        return (
            f'<a:graphic><a:graphicData uri="{PICTURE}"><pic:pic><pic:nvPicPr><pic:cNvPr id="{number}" '
            f'name="Picture {number}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill>{found.xml}{cut}<a:stretch>'
            f'<a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext {extent}/>'
            f"</a:xfrm>{RECTANGLE}</pic:spPr></pic:pic></a:graphicData></a:graphic>"
        )

    def behind(self, piece: Piece, part: str) -> str:
        """A piece of art in part `part`: anchored to the page at its box, behind the text; a shape drawn as a picture
        of itself (Word's own shapes are another drawing language), in a picture at least `SMALLEST` a side.

        Returns:
            The run holding the drawing.
        """
        self.drawings += 1
        number, box = self.drawings, piece.box
        if piece.asset is not None:
            cropped = fitted(as_svg(piece.asset), box.width, box.height)
            found = self.blip(cropped, ".svg", part, opacity=piece.opacity)
        else:
            side = min(box.width, box.height)
            shape = (
                f'<circle cx="{box.width / 2}" cy="{box.height / 2}" r="{side / 2}"/>'
                if piece.shape == "circle"
                else f'<rect width="{box.width}" height="{box.height}"/>'
            )
            across, down = (max(0.0, SMALLEST - length) / 2 for length in (box.width, box.height))
            box = Box(box.page, box.x - across, box.y - down, box.width + 2 * across, box.height + 2 * down)
            svg = (  # the shape where it was, in a picture the room around it larger
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{box.width}pt" height="{box.height}pt" '
                f'viewBox="{-across} {-down} {box.width} {box.height}"><g fill="{piece.color}" '
                f'opacity="{piece.opacity}">{shape}</g></svg>'
            )
            found = self.blip(svg.encode(), ".svg", part)
        return self.anchored(box, self.graphic(found, (box.width, box.height), number), number, "Art", behind=True)

    def area(self, spot: Spot, sheet: Sheet, part: str) -> str:
        """A page area in part `part`, anchored to the page in front of the text: a text box at its box holding its
        text in a style of its own, aligned across and down as the area sets it; a logo as large as its box holds, at
        its place there; an image covering its box.

        Returns:
            The run holding the drawing.
        """
        self.drawings += 1
        number, box = self.drawings, spot.box
        if spot.takes in ("text", "report"):
            named = self.named[_area(sheet, spot)]
            if spot.takes == "text":
                content = self.prose(cast(Text, spot.text).content, named.look, name=named.key)
            else:
                runs = BREAK.join(
                    f'<w:fldSimple w:instr="PAGE">{self.run(Run("1"), named.look, named.key)}</w:fldSimple>'
                    if line is None
                    else self.run(Run(line), named.look, named.key)
                    for line in spot.lines
                )
                content = self.paragraph(runs, named.look, before=0, name=named.key)
            if spot.align[0] != "left":
                content = content.replace("</w:pPr>", f'<w:jc w:val="{spot.align[0]}"/></w:pPr>')
            extent = f'cx="{emu(box.width)}" cy="{emu(box.height)}"'
            text_box = (
                f'<a:graphic><a:graphicData uri="{SHAPE}"><wps:wsp><wps:cNvSpPr txBox="1"/><wps:spPr><a:xfrm>'
                f'<a:off x="0" y="0"/><a:ext {extent}/></a:xfrm>{RECTANGLE}<a:noFill/><a:ln><a:noFill/></a:ln>'
                f"</wps:spPr><wps:txbx><w:txbxContent>{content}</w:txbxContent></wps:txbx>"
                f'<wps:bodyPr rot="0" vert="horz" wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" '
                f'anchor="{DOWN[spot.align[1]]}" anchorCtr="0"><a:noAutofit/></wps:bodyPr></wps:wsp></a:graphicData>'
                "</a:graphic>"
            )
            return self.anchored(box, text_box, number, spot.name, behind=False)
        if spot.logo is not None:
            logo = self.brand.logo(spot.logo, variant(spot.ground))
            found, cut, alt = self.blip(as_svg(logo), ".svg", part), "", self.brand.name
            tall = min(box.height, box.width / found.aspect)  # as large as the box holds
            size = (tall * found.aspect, tall)
            x = box.x + (box.width - size[0]) * SHARE[spot.align[0]]
            y = box.y + (box.height - size[1]) * SHARE[spot.align[1]]
            box = Box(box.page, x, y, *size)
        else:
            image, size = cast(Image, spot.image), (box.width, box.height)
            if image.markers:  # the picture and its markers as one SVG, cropped in it like any SVG
                drawn = markers.draw(image, self.brand, self.mode, "page", *size).svg.encode()
                found, cut = self.blip(fitted(drawn, *size), ".svg", part), ""
            elif image.path.suffix.lower() == ".svg":  # cropped in the picture: LibreOffice ignores an SVG's crop
                found, cut = self.blip(fitted(image.path.read_bytes(), *size), ".svg", part), ""
            else:
                found = self.blip(image.path.read_bytes(), image.path.suffix.lower(), part)
                cut = found.cover(*size)
            alt = image.alt
        return self.anchored(box, self.graphic(found, size, number, cut), number, spot.name, behind=False, alt=alt)

    def drawn(self, sheet: Sheet, part: str) -> str:
        """What `sheet`'s pages show at boxes, in part `part`: a cover's ground over the whole page, the art, the areas.

        Returns:
            The runs holding the drawings.
        """
        cover = sheet.title == "cover"
        ground = (Piece(Box(0, 0, 0, *self.paper), None, "rect", sheet.ground, 1),) if cover else ()
        art = "".join(self.behind(piece, part) for piece in (*ground, *sheet.art))
        return art + "".join(self.area(spot, sheet, part) for spot in sheet.spots if spot.edge is None)

    # --- the page -----------------------------------------------------------------------------------------------------

    def title_block(self) -> tuple[str, float]:
        """A paragraph a point tall holding what the first page shows at boxes (`drawn`; a cover's are in its own
        header: `edges`), then one whose space before makes the two as tall as the first page's flow starts below the
        later pages' (the section's margins are theirs). Then the title block the first page's layout opens with: the
        title, the subtitle, the author and the date; in `[cover]`'s colours in a band (across the page) or on a cover
        (a page of its own). Word sets the title's first line, and a space it cannot make as short as Typst's, lower
        (`room`): a band's margins take that back, and on the paper the space under the block must.

        Returns:
            Its paragraphs, or the table of its band or cover; and how far under Typst's end Word's reaches (`end`).
        """
        first, later = self.pages.sheets
        drawn = "" if first.title == "cover" else self.drawn(first, "word/document.xml")
        found, lower = "", first.flow.y - later.flow.y
        line = f'w:after="0" w:line="{_twips(SEPARATOR)}" w:lineRule="exact"'
        if lower > 0 or drawn:
            found = f'<w:p><w:pPr><w:spacing w:before="0" {line}/></w:pPr>{drawn}</w:p>'
        if lower > 0:
            # the space before an empty paragraph after it: Quick Look sets an empty paragraph's line, however tall, as
            # a line of text, and Pages drops the space before the document's first paragraph
            found += (
                f'<w:p><w:pPr><w:spacing w:before="{_twips(max(0.0, lower - 2 * SEPARATOR))}" {line}/></w:pPr></w:p>'
            )
        if first.title is None:
            return found, 0.0
        cover = self.brand.style("cover", self.mode, "page")
        content = ""
        # how far below Typst's Word sets the title's first baseline: its line holds `room` over Typst's (cap height to
        # baseline), the depth of it under the baseline
        held, depth = self.room(self.named["Title"].look)
        deeper = held - depth
        if cover.rule is not None:
            # the rule over the title: the top border of a paragraph the cell's space tall less that, a point at
            # least (what it lacks puts the rule higher), cut to its share of the block's width by its right indent
            border = _eighths(self.rule) / EIGHTHS
            tall = max(SEPARATOR, self.cell - border - deeper)
            deeper += tall + border - self.cell
            line = f'w:val="single" w:sz="{_eighths(self.rule)}" w:space="0" w:color="{cover.rule[1:].upper()}"'
            content += (
                f'<w:p><w:pPr><w:pBdr><w:top {line}/></w:pBdr><w:spacing w:before="0" w:after="0" '
                f'w:line="{_twips(tall)}" w:lineRule="exact"/>'
                f'<w:ind w:right="{_twips(self.width * (1 - cover.rule_length))}"/></w:pPr></w:p>'
            )
        byline = tuple(
            run
            for number, line in enumerate(self.front.byline)
            for run in (*(Run("\n"),) * (number > 0), Run(EM_SPACE.join(line)))
        )
        over: float | None = None  # how far the line over the next paragraph reaches under its baseline
        # what Word adds: each of the title's lines after its first (how tall Typst set it: `Pages.title`) its whole
        # line apart, not Typst's pitch; then each space Word cannot make as short as Typst's
        look = self.named["Title"].look
        step = pitch(self.brand, self.brand.font(look.role).family, look.size, look.weight, look.leading)
        cap = step - look.leading * look.size
        taller = (self.pages.title - cap) / step * (self.room(look)[0] + cap - step)
        for key, words in (
            ("Title", (Run(self.front.title),)),
            ("Subtitle", None if self.front.subtitle is None else (Run(self.front.subtitle),)),
            ("Byline", byline or None),
        ):
            if words is not None:
                named = self.named[key]
                held, depth = self.room(named.look)
                if over is not None:
                    taller += max(0.0, held - depth + over - named.before)  # what `spacing` cannot take off
                content += self.words(words, named.look, before=named.before, over=over, extra=named.extra, name=key)
                over = depth
        if first.title == "cover":
            # at the cover's foot: a cell as tall as its flow less the paragraph after it, the one ending the section
            # and a line of body text, its text at its bottom (Word alone aligns a section's own). Pages sets the
            # section's last paragraph taller than its exact line: 3 points of room ran it onto a second cover page
            # there, 12 did not
            body = self.body()
            text_line = pitch(self.brand, self.brand.font(body.role).family, body.size, body.weight, body.leading)
            room = first.flow.height - 2 * SEPARATOR - text_line
            cell = self.cell_of(content, self.width, align="bottom")
            return found + self.table_of([[cell]], [self.width], height=room), 0.0
        if first.title != "band":
            return found + content, deeper + taller + depth  # the last line's depth under it
        # a one-cell table out to the paper's edges, its text where the flow is, as Typst's band: its title's baseline
        # where Typst's is, its foot as far under the last baseline (Word's last line reaches its depth under it)
        excess = (deeper, depth + taller)
        top, bottom = (max(0.0, self.section - by) for by in excess)
        inset = (top, first.flow.x, bottom, self.paper[0] - first.flow.x - first.flow.width)
        cell = self.cell_of(content, self.paper[0], fill=cover.background, inset=inset)
        # under it, the paragraph after a table (`end`) and what its margins could not take back
        under = SEPARATOR + sum(max(0.0, by - self.section) for by in excess)
        return found + self.table_of([[cell]], [self.paper[0]], indent=-first.flow.x), under

    def running(self) -> bool:
        """Whether the pages have a running line (then each header and footer is that line, at Typst's distance from
        the paper's edge).

        Returns:
            True when either layout's pages have an area at an edge, or the kit's logo in its corner.
        """
        sheets = self.pages.sheets
        edged = any(spot.edge for sheet in sheets for spot in sheet.spots)
        return edged or any(sheet.corner != "none" for sheet in sheets)

    def edges(self) -> dict[str, str]:
        """The headers and footers, the first page's (1) and the later ones' (2): the later pages' header holding what
        they show at boxes (`drawn`), and a cover's, its section's own (the first page's are in the text:
        `title_block`); then the running line, or a paragraph a point tall when the pages have none.

        Returns:
            Each part's XML by its name.
        """
        separator = (
            f'<w:pPr><w:spacing w:before="0" w:after="0" w:line="{_twips(SEPARATOR)}" w:lineRule="exact"/></w:pPr>'
        )
        running = self.running()
        parts = {}
        for kind, edge in (("header", "top"), ("footer", "bottom")):
            for number, sheet in enumerate(self.pages.sheets, start=1):
                name, tag = f"word/{kind}{number}.xml", "w:hdr" if kind == "header" else "w:ftr"
                drawn = ""
                if kind == "header" and (number == 2 or sheet.title == "cover"):
                    drawn = self.drawn(sheet, name)
                line = self.line(sheet, edge, name, drawn) if running else f"<w:p>{separator}{drawn}</w:p>"
                parts[name] = f"<{tag} {NAMESPACES}>{line}</{tag}>"
        return parts

    def line(self, sheet: Sheet, edge: str, part: str, drawn: str) -> str:
        """The running line at `edge` (top, bottom) of `sheet`'s pages, in part `part` (a header or a footer), holding
        the drawings `drawn`: its areas there, at the line's start, middle or end, a logo the kit's logo height tall,
        the kit's logo in its corner there. Each line holds the start's and the end's, a right tab between them, and
        with a middle, a centre tab before it: after a break, a line without them sets the end's text at the start.

        Returns:
            The paragraph.
        """
        named = self.named["Header" if edge == "top" else "Footer"]
        space = self.run(Run(EM_SPACE), named.look, named.key)
        at = [spot for spot in sheet.spots if spot.edge == edge]

        def shown(spot: Spot) -> list[str]:
            return [self.mark(spot.logo, sheet, part)] if spot.logo is not None else self.edge_lines(spot, named.key)

        start, middle, end = ([shown(spot) for spot in at if spot.align[0] == side] for side in LINE)
        if sheet.corner.startswith(edge):
            picture = self.mark(self.brand.logos[0], sheet, part)
            if sheet.corner.endswith("left"):
                start.insert(0, [picture])
            else:
                end.append([picture])

        def side(items: list[list[str]], row: int) -> str:
            return space.join(lines[row] for lines in items if row < len(lines))

        rows = range(max((len(lines) for lines in (*start, *middle, *end)), default=1))
        step = pitch(self.brand, self.brand.font(named.look.role).family, named.look.size, REGULAR, named.look.leading)
        marked = sheet.corner.startswith(edge) or any(spot.logo is not None for spot in at)
        first = self.logo_height if marked else step  # its first line: the logo's, or a line
        self.tall[edge] = max(self.tall.get(edge, 0.0), first + step * (len(rows) - 1))
        tab = "<w:r><w:tab/></w:r>"
        if middle:
            centre = f'<w:tab w:val="center" w:pos="{_twips(self.width / 2)}"/>'
            runs = BREAK.join(f"{side(start, row)}{tab}{side(middle, row)}{tab}{side(end, row)}" for row in rows)
            tabs = named.extra.replace("<w:tabs>", f"<w:tabs>{centre}")
        else:
            runs, tabs = BREAK.join(f"{side(start, row)}{tab}{side(end, row)}" for row in rows), named.extra
        return self.paragraph(drawn + runs, named.look, before=0, extra=tabs, name=named.key)

    def mark(self, logo: str, sheet: Sheet, part: str) -> str:
        """Logo `logo` (a name of the kit's `[logos]`) in a running line of `sheet`'s pages, in part `part`: a picture
        in the line, the kit's logo height tall, in the variant the pages' ground needs.

        Returns:
            The run.
        """
        found = self.blip(as_svg(self.brand.logo(logo, variant(sheet.ground))), ".svg", part)
        return self.inline(found, (self.logo_height * found.aspect, self.logo_height), self.brand.name)

    def edge_lines(self, spot: Spot, name: str) -> list[str]:
        """An area at an edge as runs in its voice in a paragraph of style `name`, a line each: the report's facts (the
        page's number a field), or its text's paragraphs and headings.

        Returns:
            The runs of each line.
        """
        voice = self.voiced(spot)
        if spot.takes == "report":
            return [
                f'<w:fldSimple w:instr="PAGE">{self.run(Run("2"), voice, name)}</w:fldSimple>'
                if line is None
                else self.run(Run(line), voice, name)
                for line in spot.lines
            ]
        # paragraphs and headings only (a report refuses any other block in a margin's line), each break a line
        items = cast(Text, spot.text).content
        runs = ("".join(self.run(run, voice, name) for run in cast(Paragraph | Heading, item).runs) for item in items)
        return [line for words in runs for line in words.split(BREAK)]

    def finish(self, path: Path, title: str, sections: Sequence[tuple[int, str]]) -> None:
        """The document (the title block `title`, then `sections`, each its number of columns and its blocks), its
        styles, numbering, settings, theme, headers and footers; the package written to `path`. A cover is a section
        of its own, its title block at its foot, with the first header and footer; the content's first section has
        the later ones, the sections after it (continuous, on the page the last ends on) take them from it. Without a
        cover, the first section's first page has the first ones.
        """
        package, part = self.package, "word/document.xml"
        package.relate("", part, "officeDocument")
        package.relate("", "docProps/core.xml", "core-properties")
        package.relate("", "docProps/app.xml", "extended-properties")
        ids = {}
        for name, content in self.edges().items():
            kind = "header" if "header" in name else "footer"
            package.add(name, f"{CONTENT}.{kind}+xml", content)
            ids[name] = package.relate(part, name, kind)

        def references(number: int, which: str) -> str:
            """Header and footer `number` (1 the first page's, 2 the later ones') as a section's `which` ones."""
            return "".join(
                f'<w:{kind}Reference w:type="{which}" r:id="{ids[f"word/{kind}{number}.xml"]}"/>'
                for kind in ("header", "footer")
            )

        # Word measures from the paper's edge to the header's top and the footer's bottom: as far in as their running
        # line is tall (`tall`), so either ends where Typst's does, clear of the text (never past the paper's edge)
        first, later = self.pages.sheets
        # the later pages' flow is the section's
        flow, (width, height) = later.flow, self.paper
        top, left = _twips(flow.y), _twips(flow.x)
        right, bottom = _twips(width - flow.x - flow.width), _twips(height - flow.y - flow.height)
        header = footer = 0  # without a running line, at the paper's edge, holding only what is placed on the page
        if self.running():
            header, footer = (
                _twips(max(0.0, margin * (1 - ASCENT) - self.tall[edge]))
                for edge, margin in (("top", flow.y), ("bottom", height - flow.y - flow.height))
            )
        sheet = (
            f'<w:pgSz w:w="{_twips(width)}" w:h="{_twips(height)}"{' w:orient="landscape"' * (width > height)}/>'
            f'<w:pgMar w:top="{top}" w:right="{right}" w:bottom="{bottom}" w:left="{left}" w:header="{header}" '
            f'w:footer="{footer}" w:gutter="0"/>'
        )
        space = _twips(self.pages.gutter)

        def section(columns: int, refs: str, *, first_page: bool = False, continuous: bool = False) -> str:
            """A section's properties: its header and footer `refs`, how it starts, the page, its `columns`."""
            start = '<w:type w:val="continuous"/>' * continuous
            cols = f'<w:cols w:num="{columns}" w:space="{space}"/>' * (columns > 1)
            return f"<w:sectPr>{refs}{start}{sheet}{cols}{'<w:titlePg/>' * first_page}</w:sectPr>"

        # a section ends with a paragraph a point tall that holds its properties (under a cover's title block too)
        tall = f'w:line="{_twips(SEPARATOR)}" w:lineRule="exact"'
        if first.title == "cover":
            ending = section(1, references(1, "default"))
            title += f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" {tall}/>{ending}</w:pPr></w:p>'
            opening = references(2, "default")
        else:
            opening = references(1, "first") + references(2, "default")
        blocks = ""
        for number, (columns, content) in enumerate(sections):
            properties = section(
                columns,
                opening if number == 0 else "",
                first_page=number == 0 and first.title != "cover",
                continuous=number > 0,
            )
            if number < len(sections) - 1:
                blocks += f'{content}<w:p><w:pPr><w:spacing w:before="0" w:after="0" {tall}/>{properties}</w:pPr></w:p>'
            else:
                blocks += content
                page = properties
        paper = self.brand.color("background", self.mode)
        # a page colour only for paper that is not white, Word's own: none to print or to switch off
        background, shown = (
            ("", "") if paper == WHITE else (f'<w:background w:color="{paper[1:]}"/>', "<w:displayBackgroundShape/>")
        )
        package.add(
            part,
            f"{CONTENT}.document.main+xml",
            f"<w:document {NAMESPACES}>{background}<w:body>{title}{blocks}{page}</w:body></w:document>",
        )
        parts = [
            ("styles", "word/styles.xml", self.styles()),
            ("numbering", "word/numbering.xml", self.numbering()),
            (
                "settings",
                "word/settings.xml",
                f"<w:settings {NAMESPACES}>{shown}{FOOTNOTE_PROPERTIES if self.notes else ''}</w:settings>",
            ),
        ]
        if self.notes:
            parts.append(("footnotes", "word/footnotes.xml", self.footnotes()))
        for kind, name, content in parts:
            package.relate(part, name, kind)
            package.add(name, f"{CONTENT}.{kind}+xml", content)
        package.relate(part, "word/theme/theme1.xml", "theme")
        package.add(
            "word/theme/theme1.xml",
            "application/vnd.openxmlformats-officedocument.theme+xml",
            theme(self.brand, self.mode),
        )
        creator = "" if self.front.author is None else f"<dc:creator>{text(self.front.author)}</dc:creator>"
        package.add(
            "docProps/core.xml",
            "application/vnd.openxmlformats-package.core-properties+xml",
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{text(self.front.title)}</dc:title>{creator}'
            "</cp:coreProperties>",
        )
        package.add(
            "docProps/app.xml",
            "application/vnd.openxmlformats-officedocument.extended-properties+xml",
            '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
            "<Application>tabard</Application></Properties>",
        )
        package.write(path)

    def footnotes(self) -> str:
        """The footnotes part: Word's two separators, then each note (a numbered mark, a space, its paragraphs) in
        the order of the marks.

        Returns:
            The footnotes part.
        """
        style = self.named["FootnoteText"].look
        mark = (
            '<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteRef/></w:r>'
            '<w:r><w:t xml:space="preserve"> </w:t></w:r>'
        )
        entries = ""
        self.part = "word/footnotes.xml"
        for note in sorted({note.number: note for note in self.notes}.values(), key=lambda note: note.number or 0):
            paragraphs = "".join(
                self.paragraph(
                    ("" if index else mark) + "".join(self.run(run, style, "FootnoteText") for run in one.runs),
                    style,
                    before=0,
                    name="FootnoteText",
                )
                for index, one in enumerate(note.body)
            )
            entries += f'<w:footnote w:id="{note.number}">{paragraphs}</w:footnote>'
        self.part = "word/document.xml"
        return f"<w:footnotes {NAMESPACES}>{SEPARATORS}{entries}</w:footnotes>"

    def styles(self) -> str:
        """The styles, each naming its fonts (an app may not read the theme's) and holding the space above its
        paragraphs: the paragraph styles (`named_styles`), each followed by the one Word starts after it; the
        Hyperlink and Code Char character styles; Brand Table, a table of data's style: its text, the rule between
        rows, its cells' margins, its header row's fill and text, and its stripes where the brand has them.

        Returns:
            The styles part.
        """
        follows = {
            **{f"Heading{depth + 1}": "Normal" for depth in range(6)},
            "Title": "Subtitle",
            "Subtitle": "Byline",
            "Byline": "Normal",
            "Caption": "Normal",
            "NoteTitle": "NoteText",
            "CardTitle": "CardText",
            "MetricValue": "MetricLabel",
        }
        found = []
        for named in self.named.values():
            default = ' w:default="1"' if named.key == "Normal" else ""
            based = "" if named.key == "Normal" else '<w:basedOn w:val="Normal"/>'
            after = f'<w:next w:val="{follows[named.key]}"/>' if named.key in follows else ""
            link = '<w:link w:val="CodeChar"/>' if named.key == "Code" else ""
            spacing = self.spacing(named.look, named.before)
            found.append(
                f'<w:style w:type="paragraph"{default} w:styleId="{named.key}"><w:name w:val="{named.name}"/>{based}'
                f"{after}{link}<w:qFormat/><w:pPr>{named.extra}{spacing}{named.later}</w:pPr>"
                f"{self.properties(self.look(named.look))}</w:style>"
            )
        found.append(
            '<w:style w:type="character" w:styleId="Hyperlink"><w:name w:val="Hyperlink"/><w:unhideWhenUsed/>'
            f"{self.properties(self.characters['Hyperlink'])}</w:style>"
            '<w:style w:type="character" w:styleId="CodeChar"><w:name w:val="Code Char"/><w:link w:val="Code"/>'
            f"{self.properties(self.characters['CodeChar'])}</w:style>"
            '<w:style w:type="character" w:styleId="FootnoteReference"><w:name w:val="footnote reference"/>'
            '<w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>'
        )
        found.append(self.table_style())
        defaults = (
            f"<w:docDefaults><w:rPrDefault>{self.properties(self.look(self.body()))}</w:rPrDefault></w:docDefaults>"
        )
        return f"<w:styles {NAMESPACES}>{defaults}{''.join(found)}</w:styles>"

    def table_style(self) -> str:
        """Brand Table: what `table` gives a table of data's cells, for a table made in Word (17.7.6): Table Text's
        look and spacing, the rule between rows, the cells' margins; the header row in Table Heading's look on its
        fill, repeated on each page; every second row of data striped where the brand stripes rows.

        Returns:
            The `w:style`.
        """
        look = self.brand.style("table", self.mode, "page")
        text, heading = self.named["TableText"], self.named["TableHeading"]
        line = f'w:val="single" w:sz="{_eighths(self.rule)}" w:space="0" w:color="{look.border[1:].upper()}"'
        tight = cell_margin(self.cell, self.room(text.look)[0], _eighths(self.rule) / EIGHTHS)
        margins = "".join(
            f'<w:{side} w:w="{_twips(by)}" w:type="dxa"/>'
            for side, by in zip(SIDES, (tight, self.cell, tight, self.cell), strict=True)
        )

        def filled(color: str) -> str:
            return f'<w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="{color[1:].upper()}"/></w:tcPr>'

        # the first data row is band 1 (17.7.6.5): Typst stripes the second, fourth, ...
        stripes = f'<w:tblStylePr w:type="band2Horz">{filled(look.stripe)}</w:tblStylePr>' if look.stripes else ""
        return (
            f'<w:style w:type="table" w:styleId="{TABLE_STYLE}"><w:name w:val="Brand Table"/><w:qFormat/>'
            f"<w:pPr>{self.spacing(text.look, text.before)}</w:pPr>{self.properties(self.look(text.look))}"
            f'<w:tblPr><w:tblStyleRowBandSize w:val="1"/><w:tblBorders><w:insideH {line}/></w:tblBorders>'
            f"<w:tblCellMar>{margins}</w:tblCellMar></w:tblPr>"
            f'<w:tblStylePr w:type="firstRow">{self.properties(self.look(heading.look))}'
            f"<w:trPr><w:tblHeader/></w:trPr>{filled(look.header)}</w:tblStylePr>{stripes}</w:style>"
        )

    def numbering(self) -> str:
        """The lists' numbering: bullets (`blocks.MARKERS` by depth), and a decimal numbering per numbered list, each
        counting from its list's first number.

        Returns:
            The numbering part.
        """
        hang = _twips(self.hang())

        def levels(kind: str, text: Callable[[int], str]) -> str:
            return "".join(
                f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/><w:numFmt w:val="{kind}"/>'
                f'<w:lvlText w:val={attribute(text(level))}/><w:lvlJc w:val="left"/>'
                f'<w:pPr><w:ind w:left="{hang * (level + 1)}" w:hanging="{hang}"/></w:pPr></w:lvl>'
                for level in range(LEVELS)
            )

        bullets = levels("bullet", lambda level: MARKERS[level % len(MARKERS)])
        numbers = levels("decimal", lambda level: f"%{level + 1}.")
        nums = '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>' + "".join(
            f'<w:num w:numId="{number}"><w:abstractNumId w:val="1"/>'
            f'<w:lvlOverride w:ilvl="{level}"><w:startOverride w:val="{start}"/></w:lvlOverride></w:num>'
            for number, (level, start) in enumerate(self.numbered or [(0, 1)], start=2)  # 2, List Number's, used or not
        )
        return (
            f'<w:numbering {NAMESPACES}><w:abstractNum w:abstractNumId="0">{bullets}</w:abstractNum>'
            f'<w:abstractNum w:abstractNumId="1">{numbers}</w:abstractNum>{nums}</w:numbering>'
        )


def _area(sheet: Sheet, spot: Spot, join: str = "") -> str:
    """The style of a page area's text: its layout's and its own names as words, joined by `join` (an id: none)."""
    return join.join(word.capitalize() for word in re.split("[-_]", f"{sheet.name}-{spot.name}"))


def _twips(points: float) -> int:
    """`points` in Word's twentieths of a point."""
    return round(points * TWIPS)


def _eighths(points: float) -> int:
    """A border's `points` in Word's eighths of a point: at least 2, the thinnest Word draws (17.18.2)."""
    return max(2, round(points * EIGHTHS))
