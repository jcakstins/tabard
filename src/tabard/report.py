"""A report: a title block, then content in order, laid out as pages in the brand and saved as PDF, PNG, SVG or one
HTML page.

Dependency direction: the assemble layer, beside `deck`. It imports `outputs` (the writers), `pages` (the layout),
`source` (to turn what `add` takes into blocks), `brand`, `errors` and `problems`.
"""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from .blocks import POINTS_PER_MM, Block, Heading, Image, Paragraph, Text, front, markdown
from .brand import Brand
from .charts import Chart
from .drawing import Figure
from .errors import BrandError, InvalidError, unknown
from .formats import in_pixels, size
from .layouts import FLOW, TITLES
from .outputs import docx, paged, web
from .pages import Pages, kit_problems, lay_out
from .problems import Problem, Problems
from .refs import bibliography_of, refuse, resolve
from .source import as_blocks
from .webfonts import Fonts, check_fonts

__all__ = ["Report"]

LINES = "it takes lines (paragraphs, headings), not a list, a quote or a code block, which Word's header cannot hold"
"""Why an area in a margin's line refuses a block."""


def _lines(text: Text) -> bool:
    """Whether `text` is lines only (paragraphs, headings): what an area in a margin's line holds.

    Returns:
        True when it holds no other block.
    """
    return all(isinstance(item, Paragraph | Heading) for item in text.content)


def _paged(
    report: "Report", pages: Pages, path: Path, mode: str | None, ppi: float, press: paged.Press, fonts: Fonts
) -> Sequence[Problem]:
    paged.write(pages, path, report._brand, ppi=ppi, press=press)  # noqa: SLF001  (its own module)
    return ()


def _web(
    report: "Report", pages: Pages, path: Path, mode: str | None, ppi: float, press: paged.Press, fonts: Fonts
) -> Sequence[Problem]:
    summary, blocks = report._resolved()  # noqa: SLF001  (its own module)
    return web.write(
        report._front,  # noqa: SLF001  (its own module)
        summary,
        blocks,
        report._brand,  # noqa: SLF001  (its own module)
        path,
        mode=mode,
        sheets=pages.sheets,
        paper=pages.paper,
        fonts=fonts,
        columns=pages.columns,
    )


def _docx(
    report: "Report", pages: Pages, path: Path, mode: str | None, ppi: float, press: paged.Press, fonts: Fonts
) -> Sequence[Problem]:
    docx.write(report._front, pages, report._brand, path, mode=mode or "light")  # noqa: SLF001  (its own module)
    return ()


WRITERS: Mapping[str, Callable[["Report", Pages, Path, str | None, float, paged.Press, Fonts], Sequence[Problem]]] = (
    MappingProxyType({".pdf": _paged, ".png": _paged, ".svg": _paged, ".html": _web, ".docx": _docx, ".dotx": _docx})
)
"""The writer of each file suffix `save` takes."""


class Report:
    """A report: a title block, a one-page summary if it has one, then the content you add, in order, laid out as pages
    in a brand's look.

    >>> import tabard as tb
    >>> r = tb.Report("Q3 reliability review", subtitle="What held and what broke", date="October 2026")
    >>> r.summary("Sync met its objective in **every** month.", tb.metrics(tb.metric("99.96 %", "uptime")))
    >>> r.add("## Introduction", "This review covers July to September.")
    >>> r.lint()
    []
    >>> r.save("review.pdf")
    []
    """

    def __init__(
        self,
        title: str,
        *,
        subtitle: str | None = None,
        author: str | None = None,
        date: str | None = None,
        brand: Brand | Path | str | None = None,
        plain: bool = True,
        title_block: Literal["plain", "band", "cover"] | None = None,
        layout: str | None = None,
        format: str | None = None,  # noqa: A002  (the word the API uses: Report, Deck and Document take it)
        columns: int | None = None,
        bibliography: str | Path | None = None,
        citation_style: str | Path | None = None,
        section_numbers: bool = False,
    ) -> None:
        """Start a report; its title block shows `title` and whichever of the others are given, as written.

        Args:
            title: What the report is, in a few words.
            subtitle: A line under the title, such as what the report covers.
            author: Who wrote it: a person or a team.
            date: The date to show, as it should read ("October 2026"); without one the report shows none.
            brand: A `Brand`, a kit folder, or an installed kit's name. Without one: `TABARD_BRAND`, else the nearest
                `tabard.toml` from the working directory up, else the built-in `tabard` theme.
            plain: The brand's plain look, for paper (`Brand.plain`): white paper, no page art. False: the brand's
                full look, for a screen: its art, its paper's colour. The pages only: never the title block.
            title_block: How the first page opens, over the kit's choice, in either look: "plain" (the title on the
                paper), "band" (a band across the page in `[cover]`'s colours) or "cover" (a page of its own in them,
                the content from the next). Without one: the kit's `[page] title`.
            layout: A page layout of the brand (`Brand.pages`) for the first page, which names the later pages' own:
                its areas show what `place` gives them, the report's facts and the logo, where it puts them, and the
                content runs in its flow, after the title block where the layout opens with one. Built in: "letter".
                Without one: the brand's own pages, the layouts `[page] title` and `running` name ("report-band",
                then "report-quiet").
            format: The paper: a name of `FORMATS` ("a5", "us-legal") or a size, "6x9 in" or "170x240 mm";
                "landscape" or "portrait" after it turns it. Without one: the kit's `[page] paper`.
            columns: How many columns the content runs in, as a journal's: the title block and the summary span the page
                above them, and a figure, image, table or equation made with `wide=True` spans them all. The space
                between them is the kit's `[page] gutter`. Without one: the kit's `[page] columns` (1) for the brand's
                own pages, 1 for a `layout`.
            bibliography: A BibTeX or BibLaTeX file of the works the text cites (`[@key]`, `[@a; @b, p. 4]`), listed
                by `references()`.
            citation_style: How they are set: a name of a bundled CSL style (`ieee`, `apa`, `chicago-author-date`,
                `elsevier-harvard`, `elsevier-with-titles`, `vancouver`, `ama`, ...;
                `engine.citation_styles()` lists them all) or the path of a `.csl` file. Without one: `ieee`.
            section_numbers: Number the headings, as a paper's sections: "1", "1.1", counted from the top heading
                level, and let `@sec:method` (a heading written `## Method {#sec:method}`) read "Section 2". The
                numbers are written for you: do not type them in the headings. A heading starting "Appendix", and every
                heading after it, is left unnumbered (write "Appendix A: ..."). Without it, headings are as written.

        Raises:
            InvalidError: `title` or another part is blank, `columns` is not a whole number of 1 or more or
                leaves the flow no room for a column, the brand has no such page layout, `title_block` is not
                one of those or is given with `layout`, `format` is not a format, or `citation_style` is given
                without a `bibliography`, or a text refers to a section (`@sec:method`) the report does not number
                or has no such heading.
            CitationError: the bibliography is no file or no BibLaTeX, or the style is not one (naming the close
                ones) or no CSL file.
            TypeError: a part is not text (write a date as it should read).
            BrandError: the brand cannot be found or fails its checks, or a page layout the report takes runs off its
                paper, crowds its flow (an area or a shape within the page's gap of it) or sets a block in a margin's
                line.
        """
        self._front = front(title, subtitle=subtitle, author=author, date=date)
        loaded = Brand.load(brand)
        self._brand = loaded.plain if plain else loaded
        self._plain = plain
        self._bibliography = bibliography_of(bibliography, citation_style, self._brand.citations.form)
        self._summary: list[Block] = []
        self._blocks: list[Block] = []
        self._filled: dict[str, Text | Image] = {}
        pages = self._brand.pages
        if layout is not None and layout not in pages:
            flowing = [name for name, one in pages.items() if one.flows]
            raise InvalidError(f"{unknown('layout', layout, flowing)} (brand {self._brand.name!r})")
        if layout is not None and not pages[layout].flows:
            raise InvalidError(
                f"layout {layout!r} has no flow for a report's content: it is a document's page, "
                f"Document(...).page(layout={layout!r}, ...)\n{pages[layout]}"
            )
        if title_block is not None and title_block not in TITLES:
            raise InvalidError(unknown("title_block", title_block, TITLES))
        if title_block is not None and layout is not None:
            raise InvalidError(f"title_block {title_block!r} with layout {layout!r}: the layout names its first page")
        first, later = self._brand.page.layouts
        first = first if title_block is None else f"report-{title_block}"
        self._layouts = (
            (pages[first], pages[later]) if layout is None else (pages[layout], pages[pages[layout].next or layout])
        )
        self._format = self._brand.page.paper if format is None else format
        self._paper = size(self._format)
        margin, gap = (self._brand.space(n, "page") for n in ("margin", "gap"))
        problems = [
            f"{one.file}: {problem}"
            for one in {one.name: one for one in self._layouts}.values()
            for problem in (*one.off(self._paper, margin), *one.crowding(self._paper, margin, gap))
        ]
        problems += [
            f"{one.file}: areas.{area.name}.text sits in the {area.edge} margin: {LINES}"
            for one in {one.name: one for one in self._layouts}.values()
            for area in one.areas.values()
            if area.edge is not None and area.text is not None and not _lines(markdown(area.text))
        ]
        if problems:
            raise BrandError("\n".join(problems))
        if columns is None:
            columns = self._brand.page.columns if layout is None else 1
        elif isinstance(columns, bool) or not isinstance(columns, int) or columns < 1:
            raise InvalidError(f"columns {columns!r} must be a whole number, 1 or more")
        self._columns = columns
        self._section_numbers = section_numbers
        for one in {one.name: one for one in self._layouts}.values():
            flow = next(area for area in one.areas.values() if area.takes == FLOW).on(self._paper, margin)[2]
            if flow <= (columns - 1) * self._brand.page.gutter:
                raise InvalidError(
                    f"columns {columns} with a gutter of {self._brand.page.gutter:g} mm leave no room in layout "
                    f"{one.name!r}'s flow, {flow:g} mm wide"
                )

    def place(self, **areas: str | Image) -> None:  # noqa: V105  (public API)
        """Fill the page layout's areas by name: Markdown for a text area (a line each: end a line with two spaces or
        a backslash), `image(...)` for an image area. An area of that name on the later pages shows the same.
        `print(brand.pages[name])` lists a layout's areas.

        >>> r = Report("Berth fees for 2027", date="4 December 2026", layout="letter")
        >>> r.place(address="**Ms A Reed**", reference="Our ref: HB/27")

        Args:
            **areas: The areas' content, by name.

        Raises:
            InvalidError: the report's page layouts have no such area to fill (naming those they have; a report in the
                brand's own pages has none, unless the kit gives them some), or an area in a margin's line is given a
                list, a quote or a code block.
            TypeError: an area is given what it does not take.
            MarkdownError: a text holds a Markdown image; give an image area `image(path, alt=...)`.
        """
        first = self._layouts[0]
        edges = {area.name: area.edge for one in self._layouts for area in one.areas.values() if area.edge}
        fillable = {
            area.name: area.takes
            for one in self._layouts
            for area in one.areas.values()
            if area.takes in ("text", "image")
        }
        for name, value in areas.items():
            if not fillable:
                raise InvalidError(
                    f"layout {first.name!r} has no area to fill: give the report a layout that has, "
                    f"Report(..., layout=...)\n{first}"
                )
            if name not in fillable:
                raise InvalidError(f"{unknown(f'layout {first.name!r} area', name, fillable)}\n{first}")
            if fillable[name] == "text" and isinstance(value, str):
                text = markdown(value)
                refuse((text,), "a page area")
                if name in edges and not _lines(text):
                    raise InvalidError(
                        f"area {name!r} of layout {first.name!r} sits in the {edges[name]} margin: {LINES}"
                    )
                self._filled[name] = text
            elif fillable[name] == "image" and isinstance(value, Image):
                self._filled[name] = value
            else:
                wanted = "Markdown text" if fillable[name] == "text" else "image(path, alt=...)"
                raise TypeError(f"area {name!r} of layout {first.name!r} takes {wanted}, not {type(value).__name__}")

    def summary(self, *items: Block | Figure | Chart | str) -> None:  # noqa: V105  (public API)
        """Add content to the summary: first, under the title block, before all that `add` adds, whenever it is
        called. Say what the report is, what it found and the numbers that matter. After a cover it is a page of its
        own and the rest starts on the next; without one the rest runs on under it (`page_break()` ends it). It is one
        page at most: `lint` says when it runs over.

        Args:
            *items: The content to add, as `add` takes it.

        Raises:
            TypeError: an item is none of those.
            MarkdownError: a string holds a Markdown image; use `image(path, alt=...)`.
        """
        self._summary.extend(block for item in items for block in as_blocks(item))

    def add(self, *items: Block | Figure | Chart | str) -> None:  # noqa: V105  (public API)
        """Add content, in order: a string is Markdown (headings, lists, emphasis, links, code; `{#id}` at the end of
        a heading names it for `[links](#id)`; a pipe table is a `table`, a ```mermaid fence a diagram), a block
        (`note`, `metrics`, `table`, `columns`, `figure`, `image`, ...) is placed as it is, and a figure becomes
        `figure(item)`. A footnote is `text[^1]` with `[^1]: the note` in the same string (each string is read alone).

        Args:
            *items: The content to add.

        Raises:
            TypeError: an item is none of those.
            MarkdownError: a string holds a Markdown image (use `image(path, alt=...)`), or a footnote that is unused,
                pointed to twice, nested or not paragraphs.
        """
        self._blocks.extend(block for item in items for block in as_blocks(item))

    def save(  # noqa: V105  (public API)
        self,
        path: str | Path,
        *more: str | Path,
        mode: Literal["light", "dark"] | None = None,
        ppi: float | None = None,
        bleed: float = 0,
        marks: bool = False,
        sheet: str | None = None,
        show_safe: bool = False,
        fonts: Fonts = "embedded",
    ) -> Problems:
        """Lay the report out and write it to `path` and each of `more`, its format by the suffix: `.pdf` one file;
        `.png` (pages to look at) and `.svg` one file per page beside it, numbered from 1 with as many digits as the
        last number: `report.png` gives `report-1.png`, ..., or `report-01.png`, ... from 10 pages; `.html` one web page
        that reflows to fit the screen and works offline;
        `.docx` a Word file to edit, `.dotx` a Word template (the same file, a template's type). Folders on the way
        are made.

        A Word file has the brand as its theme and its styles (Title, Heading 1 to 6, Caption, ...), and the report's
        text, lists and tables as Word's own. What it cannot keep: the PDF's pages (Word lays the text out itself, so
        lines and page breaks fall elsewhere; a reader without the brand's fonts sees others, as they are named, not
        embedded), what a figure holds (it is a picture, its text drawn as outlines), and the other mode.

        For a print shop, as `Document.save`: `bleed` (millimetres on every side, run into by the page's ground and
        art: a cover's), `marks` (crop marks) and `sheet` (the pages side by side on sheets of that format).

        To see what an office printer leaves blank, `show_safe=True` draws a line at the safe edge (`[print] office`)
        on every page, in a PDF or PNG made to look at, never to print.

        Args:
            path: The file to write.
            *more: More files to write from the same layout, each in its format (`save("r.pdf", "r.html")`).
            mode: The brand's light or dark colours. Without one, a PDF, PNG, SVG or Word file is light and an HTML page
                carries every mode the brand has, with a switch, opening in the reader's own setting; with one, an HTML
                page carries that mode only.
            ppi: A PNG page's resolution, in pixels per inch (72 draws a point as a pixel). Without one: 144, or
                72 for a format in pixels (`social-story`, "1080x1920 px"), so the PNG has exactly its pixels. Other
                formats ignore it.
            bleed: Millimetres of bleed on every side of each page (PDF, PNG, SVG).
            marks: Crop marks at each page's corners (PDF).
            sheet: The format of the sheet to set the pages on, side by side (PDF).
            show_safe: A line at each page's safe edge, to look at (PDF, PNG).
            fonts: Where an HTML file's fonts come from: `embedded` (the brand's files inside it) or `host` (no
                `@font-face`: its text names the brand's family, then the generic one, for the host's own rules
                to draw; its policy loads fonts from its own origin, where a diagram's download fetches them to
                carry them inside); other formats ignore it.

        Returns:
            The problems found, as `lint` gives them, each once however many files share the layout; the files are
            written either way.

        Raises:
            InvalidError: a suffix is not one of those (every file is checked before any is written), `mode` is not
                light or dark, the brand has no dark mode, `ppi` is not above 0, `fonts` is not `embedded` or `host`, a
                link to `#id` names no heading, the
                page layout needs an area not placed, the
                paper is larger than Word's 22 in a side for a `.docx`, `bleed` is below 0, a print option is given
                for a format that takes none, `sheet` is not a format or holds no page, or `show_safe` is asked of a
                file that is not a PDF or PNG, or with marks or a sheet.
        """
        files = [Path(one) for one in (path, *more)]
        ppi = paged.resolution(ppi, pixels=self._in_pixels())
        check_fonts(fonts)
        for file in files:  # a press is the same for every file it is allowed for: checked for each, kept once
            if file.suffix.lower() not in WRITERS:
                raise InvalidError(unknown("suffix", file.suffix, WRITERS))
            press = paged.press(
                file.suffix.lower(), bleed=bleed, marks=marks, sheet=sheet, duplex=False, show_safe=show_safe
            )
            if file.suffix.lower() in (".docx", ".dotx"):
                docx.check_paper((self._paper[0] * POINTS_PER_MM, self._paper[1] * POINTS_PER_MM))
        pages = self._lay_out(mode or "light", press.bleed, guide=press.guide)
        problems = [*kit_problems(self._brand, mode, files), *pages.problems]
        for file in files:
            file.parent.mkdir(parents=True, exist_ok=True)
            problems += WRITERS[file.suffix.lower()](self, pages, file, mode, ppi, press, fonts)
        return Problems(problems)

    def _in_pixels(self) -> bool:
        return in_pixels(self._format)

    def lint(self, *, mode: Literal["light", "dark"] = "light") -> Problems:  # noqa: V105  (public API)
        """Lay the report out and say what is wrong with it, without writing a file.

        Args:
            mode: The brand's light or dark colours; the layout, and so the problems, are the same in both.

        Returns:
            The problems of the brand's kit (`Brand.lint`: a graphic below 3:1 contrast) and of the layout, each naming
            its page: a summary longer than its page, a table wider than its place, a
            figure's own problems, text in an image set below the brand's minimum size or in a family none of the
            brand's fonts is, a warning of the layout engine. An empty list when there are none.

        Raises:
            InvalidError: `mode` is not light or dark, the brand has no dark mode, a link to `#id` names no heading, or
                the page layout needs an area not placed.
        """
        return Problems([*self._brand.lint(mode=mode), *self._lay_out(mode, 0).problems])

    def _lay_out(self, mode: str, bleed: float, *, guide: bool = False) -> Pages:
        self._brand.color("background", mode)  # the mode is checked here, naming the allowed ones
        for one in self._layouts:
            for area in one.areas.values():
                if not area.optional and area.name not in self._filled:
                    raise InvalidError(f"layout {one.name!r} needs area {area.name!r}: place({area.name}=...)\n{one}")
        summary, blocks = self._resolved()
        return lay_out(
            self._front,
            (*summary, *blocks),
            self._brand,
            mode,
            summary=len(summary),
            sheets=[(one, self._filled) for one in self._layouts],
            paper=self._paper,
            safe=self._brand.print.office,
            inset=self._plain,
            bleed=bleed,
            guide=guide,
            columns=self._columns,
        )

    def _resolved(self) -> tuple[list[Block], list[Block]]:
        """The summary and the content with their references written out (`refs.resolve`), numbered through both.

        Returns:
            The summary's blocks and the content's.
        """
        done = resolve(
            (*self._summary, *self._blocks),
            self._bibliography,
            self._brand,
            section_numbers=self._section_numbers,
            summary=len(self._summary),
        )
        return list(done[: len(self._summary)]), list(done[len(self._summary) :])

    def __repr__(self) -> str:
        """The report as one line: its title, how many items it holds, its brand."""
        items = len(self._summary) + len(self._blocks)
        return f"Report({self._front.title!r}, {items} items, brand {self._brand.name!r})"
