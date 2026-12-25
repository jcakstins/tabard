"""A document of fixed pages: business cards, postcards, badges, certificates, posters. Each page is a page layout
without a flow, its areas filled by name; laid out in the brand and saved as PDF, PNG or SVG, ready to print.

Dependency direction: the assemble layer, beside `report` and `deck`. It imports `outputs` (the writers), `pages`
(the layout), `blocks`, `formats`, `layouts`, `brand`, `errors` and `problems`.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import astuple
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from .blocks import POINTS_PER_MM, Image, Text, front, image, markdown, words
from .brand import Brand
from .errors import BrandError, InvalidError, unknown
from .formats import in_pixels, size
from .layouts import SAMPLE_PHOTO, Layout
from .outputs import paged, pptx, proof
from .pages import Pages, kit_problems, lay_out
from .problems import Problem, Problems
from .refs import refuse
from .webfonts import Fonts, check_fonts

__all__ = ["Document", "sample"]


def _paged(
    document: "Document", pages: Pages, path: Path, mode: str | None, press: paged.Press, ppi: float, fonts: Fonts
) -> Sequence[Problem]:
    paged.write(pages, path, document._brand, ppi=ppi, press=press)  # noqa: SLF001  (its own module)
    return ()


def _proof(
    document: "Document", pages: Pages, path: Path, mode: str | None, press: paged.Press, ppi: float, fonts: Fonts
) -> Sequence[Problem]:
    brand = document._brand  # noqa: SLF001  (its own module)
    modes = brand.modes if mode is None else (mode,)
    # `pages` are laid out in the mode asked for, else the light one; the others are laid out here
    laid = {name: pages if name == (mode or "light") else document._lay_out(name, 0) for name in modes}  # noqa: SLF001  (its own module)
    return proof.write(document._front, laid, brand, path, mode=mode, fonts=fonts)  # noqa: SLF001  (its own module)


def _pptx(
    document: "Document", pages: Pages, path: Path, mode: str | None, press: paged.Press, ppi: float, fonts: Fonts
) -> Sequence[Problem]:
    brand = document._brand  # noqa: SLF001  (its own module)
    pptx.write_pages(document._front, pages, brand.pages, brand, path, mode=mode or "light")  # noqa: SLF001  (its own module)
    return ()


WRITERS: Mapping[str, Callable[["Document", Pages, Path, str | None, paged.Press, float, Fonts], Sequence[Problem]]] = (
    MappingProxyType({".pdf": _paged, ".png": _paged, ".svg": _paged, ".html": _proof, ".pptx": _pptx, ".potx": _pptx})
)
"""The writer of each file suffix `save` takes."""


class Document:
    """A document of fixed pages, each a page layout of the brand whose areas you fill by name: a set of business
    cards (a front and a back for each person), postcards, name badges, a certificate, a poster.

    >>> import tabard as tb
    >>> cards = tb.Document("Business cards", format="business-card")
    >>> cards.page(layout="card-front", name="Ana Berg", role="Harbour Master", contact="ana@fernhill.example")
    >>> cards.page(layout="card-back")
    >>> cards.save("cards.pdf", bleed=3, marks=True)
    []
    """

    def __init__(
        self,
        title: str,
        *,
        author: str | None = None,
        date: str | None = None,
        brand: Brand | Path | str | None = None,
        plain: bool = False,
        format: str | None = None,  # noqa: A002  (the word the API uses: Report, Deck and Document take it)
    ) -> None:
        """Start a document. `title` names the file (a PDF's title); a layout's `report` areas show it, the author
        and the date.

        Args:
            title: What the document is, in a few words.
            author: Who made it, a person or a team.
            date: The date as it should read ("December 2026"); without one, none shows.
            brand: A `Brand`, a kit folder, or an installed kit's name. Without one: `TABARD_BRAND`, else the nearest
                `tabard.toml` from the working directory up, else the built-in `tabard` theme.
            plain: The brand's plain look (`Brand.plain`): white paper, no page art, so a layout on `background`
                draws white. Without it: the kit's full look, its own paper colour.
            format: The paper: a name of `FORMATS` ("business-card", "a6", "a2", "a4 landscape") or a size, "85x55 mm"
                or "3.5x2 in"; "landscape" or "portrait" after it turns it. Without one: the paper the first page's
                layout is drawn for (its `paper`), else the kit's `[page] paper`.

        Raises:
            InvalidError: `title` or another part is blank, or `format` is not a format.
            TypeError: a part is not text (write a date as it should read).
            BrandError: the brand cannot be found or fails its checks.
        """
        self._front = front(title, author=author, date=date)
        refuse((), "a document", plain=astuple(self._front))
        loaded = Brand.load(brand)
        self._brand = loaded.plain if plain else loaded
        self._format = format
        if format is not None:
            size(format)
        self._pages: list[tuple[Layout, Mapping[str, Text | Image]]] = []

    def page(self, *, layout: str, **areas: str | Image) -> None:  # noqa: V105  (public API)
        """Add a page in one of the brand's page layouts without a flow (`brand.pages`: tabard's own, such as
        "card-front" and "card-back", and any its kit adds), its areas filled by name.

        >>> cards = Document("Business cards")
        >>> cards.page(layout="card-front", name="Ana Berg", role="Harbour Master")

        Args:
            layout: The page layout's name; `print(brand.pages[name])` lists its areas and what each takes.
            **areas: Its areas by name: Markdown for a text area (a line each: end a line with two spaces or a
                backslash), `image(...)` for an image area. An area that shows the document's facts or the logo is
                filled by the document.

        Raises:
            InvalidError: the brand has no such page layout, it has a flow (a report's), it has no such area to fill,
                an area it needs is missing, or a text is blank.
            TypeError: an area is given what it does not take.
            BrandError: the layout runs off the document's paper.
            MarkdownError: a text holds a Markdown image; give an image area `image(path, alt=...)`.
        """
        pages = self._brand.pages
        if layout not in pages:
            still = [name for name, one in pages.items() if not one.flows]
            raise InvalidError(f"{unknown('layout', layout, still)} (brand {self._brand.name!r})")
        plan = pages[layout]
        if plan.flows:
            raise InvalidError(
                f"layout {layout!r} has a flow for a report's content: give it to a report, "
                f"Report(..., layout={layout!r})\n{plan}"
            )
        fillable = {name: area.takes for name, area in plan.areas.items() if area.takes in ("text", "image")}
        filled: dict[str, Text | Image] = {}
        for name, value in areas.items():
            if name not in fillable:
                raise InvalidError(f"{unknown(f'layout {layout!r} area', name, fillable)}\n{plan}")
            if fillable[name] == "text" and isinstance(value, str):
                filled[name] = markdown(words(name, value))
            elif fillable[name] == "image" and isinstance(value, Image):
                filled[name] = value
            else:
                wanted = "Markdown text" if fillable[name] == "text" else "image(path, alt=...)"
                raise TypeError(f"area {name!r} of layout {layout!r} takes {wanted}, not {type(value).__name__}")
        for area in plan.areas.values():
            if not area.optional and area.name not in filled:
                raise InvalidError(f"layout {layout!r} needs area {area.name!r}: page(..., {area.name}=...)\n{plan}")
        refuse(tuple(filled.values()), "a document")
        paper = self._paper(plan)
        problems = plan.off(paper, self._brand.space("margin", "page"))
        if problems:
            raise BrandError("\n".join(f"{plan.file}: {problem}" for problem in problems))
        self._pages.append((plan, MappingProxyType(filled)))

    def _paper(self, first: Layout) -> tuple[float, float]:
        """The document's paper: its format, else what its first page's layout (`first`, before it has pages) is drawn
        for, else the kit's.

        Returns:
            Its width and height, in millimetres.
        """
        if self._format is not None:
            return size(self._format)
        drawn = (self._pages[0][0] if self._pages else first).paper
        return drawn if drawn is not None else size(self._brand.page.paper)

    def save(  # noqa: V105  (public API)
        self,
        path: str | Path,
        *more: str | Path,
        mode: Literal["light", "dark"] | None = None,
        ppi: float | None = None,
        bleed: float = 0,
        marks: bool = False,
        sheet: str | None = None,
        duplex: bool = False,
        copies: int = 1,
        show_safe: bool = False,
        fonts: Fonts = "embedded",
    ) -> Problems:
        """Lay the document out and write it to `path` and each of `more`, its format by the suffix: `.pdf` one file,
        ready to print; `.png` and `.svg` one file per page beside it, numbered from 1 with as many digits as the last
        number (`cards.png` gives `cards-1.png`, ..., or `cards-01.png`, ... from 10 pages); `.html` one web page to
        look at, offline, each page drawn as it prints, with its text for screen readers; `.pptx` a PowerPoint file to
        edit, a slide per page at the page's size, each page layout a slide layout and each area's text in a
        placeholder (`.potx` the same as a PowerPoint template). Folders on the way are made.

        A PowerPoint file has no bleed, crop marks or sheets (save the PDF for print), sets the text itself (lines may
        break a little differently; a reader without the brand's fonts sees others, as they are named, not embedded)
        and holds one mode.

        For a print shop: `bleed=3` makes each page 3 mm larger on every side, the page's ground, its art and its
        pictures that reach an edge running out to it, so a cut a little off shows no white; `marks=True` draws crop
        marks where to cut, outside the bleed; `sheet="a4"` sets as many pages as fit side by side on each sheet of
        that format, cut apart along shared lines (10 business cards on A4); `duplex=True` takes the pages as pairs,
        a front and its back, and puts each sheet of fronts before a sheet of their backs, mirrored, so each back lands
        behind its front when the sheet turns over its long edge. `copies=10` sets each page (with `duplex`, each front
        and back pair) ten times, so one card makes a full sheet of ten, a mark at each cut. Copies follow each
        other: set `copies` to the places on a sheet to give each card a sheet of its own; fewer, and the next card's
        copies share it.

        To see where text must stay for a print shop, `show_safe=True` draws a line at each page's safe edge
        (`[print] trim`, inside the trim), in a PDF or PNG made to look at, never to print.

        Args:
            path: The file to write.
            *more: More files to write from the same layout, each in its format (`save("c.pdf", "c.png")`).
            mode: The brand's light or dark colours. Without one, a PDF, PNG, SVG or PowerPoint file is light and an
                HTML page carries every mode the brand has, with a switch, opening in the reader's own setting.
            ppi: A PNG page's resolution, in pixels per inch (72 draws a point as a pixel). Without one: 144, or
                72 for a format in pixels (`social-story`, "1080x1920 px"), so the PNG has exactly its pixels. Other
                formats ignore it.
            bleed: Millimetres of bleed on every side of each page (PDF, PNG, SVG); 3 is a print shop's usual.
            marks: Crop marks at each page's corners (PDF).
            sheet: The format of the sheet to set the pages on, side by side (PDF).
            duplex: With a sheet, the pages as pairs of a front and its back (PDF).
            copies: With a sheet, how many times each page, or each pair, is set on the sheets (PDF).
            show_safe: A line at each page's safe edge, to look at (PDF, PNG).
            fonts: Where an HTML file's fonts come from: `embedded` (the brand's files inside it) or `host` (no
                `@font-face`: its text names the brand's family, then the generic one, for the host's own rules
                to draw; its policy loads fonts from its own origin, where a diagram's download fetches them to
                carry them inside); other formats ignore it.

        Returns:
            The problems found, as `lint` gives them, each once however many files share the layout; the files are
            written either way.

        Raises:
            InvalidError: a suffix is not one of those (every file is checked before any is written), the document has
                no pages, `mode` is not light or dark, the brand has no dark mode, `ppi` is not above 0, `fonts` is not
                `embedded` or `host`, `bleed` is
                below 0, a print option is given for a format that takes none, `sheet` is not a format or holds no page,
                `duplex` is asked of an odd number of pages or without a sheet, `copies` is not a whole number of 1 or
                more or is asked without a sheet, `show_safe` is asked of a file that is
                not a PDF or PNG or with marks or a sheet, or a `.pptx` page is outside PowerPoint's sizes (1 to 56 in a
                side).
        """
        files = [Path(one) for one in (path, *more)]
        ppi = paged.resolution(ppi, pixels=self._in_pixels())
        check_fonts(fonts)
        for file in files:  # a press is the same for every file it is allowed for: checked for each, kept once
            if file.suffix.lower() not in WRITERS:
                raise InvalidError(unknown("suffix", file.suffix, WRITERS))
            press = paged.press(
                file.suffix.lower(),
                bleed=bleed,
                marks=marks,
                sheet=sheet,
                duplex=duplex,
                show_safe=show_safe,
                copies=copies,
            )
            if file.suffix.lower() in (".pptx", ".potx") and self._pages:
                width, height = self._paper(self._pages[0][0])
                pptx.check_paper((width * POINTS_PER_MM, height * POINTS_PER_MM))
        pages = self._lay_out(mode or "light", press.bleed, guide=press.guide)
        if press.duplex and len(self._pages) % 2:
            raise InvalidError(
                f"duplex takes pages in pairs, a front and its back; this document has {len(self._pages)}"
            )
        problems = [*kit_problems(self._brand, mode, files), *pages.problems]
        for file in files:
            file.parent.mkdir(parents=True, exist_ok=True)
            problems += WRITERS[file.suffix.lower()](self, pages, file, mode, press, ppi, fonts)
        return Problems(problems)

    def _in_pixels(self) -> bool:
        """Whether the paper is in pixels: the format, else the first page's layout's paper, else the kit's."""
        if self._format is not None:
            return in_pixels(self._format)
        if self._pages and self._pages[0][0].paper is not None:
            return self._pages[0][0].pixels
        return in_pixels(self._brand.page.paper)

    def lint(self, *, mode: Literal["light", "dark"] = "light") -> Problems:  # noqa: V105  (public API)
        """Lay the document out and say what is wrong with it, without writing a file.

        Args:
            mode: The brand's light or dark colours; the layout, and so the problems, are the same in both.

        Returns:
            The problems of the brand's kit (`Brand.lint`: a graphic below 3:1 contrast), and each naming its page and
            area: text taller than its area, characters the brand's fonts lack,
            a warning of the layout engine. An empty list when there are none.

        Raises:
            InvalidError: the document has no pages, `mode` is not light or dark, or the brand has no dark mode.
        """
        return Problems([*self._brand.lint(mode=mode), *self._lay_out(mode, 0).problems])

    def _lay_out(self, mode: str, bleed: float, *, guide: bool = False) -> Pages:
        if not self._pages:
            raise InvalidError("the document has no pages: add one with page(layout=..., ...)")
        self._brand.color("background", mode)  # the mode is checked here, naming the allowed ones
        paper = self._paper(self._pages[0][0])
        return lay_out(
            self._front,
            (),
            self._brand,
            mode,
            sheets=self._pages,
            paper=paper,
            safe=self._brand.print.trim,
            bleed=bleed,
            guide=guide,
        )

    def __repr__(self) -> str:
        """The document as one line: its title, how many pages it holds, its brand."""
        return f"Document({self._front.title!r}, {len(self._pages)} pages, brand {self._brand.name!r})"


def sample(layout: Layout) -> Mapping[str, Text | Image]:
    """What a sample page of `layout` shows in its areas: each text area without text of its own its prompt (its name
    as a word), each image area a grey picture: what a kit's specimen shows of each document layout.

    Returns:
        The areas' content, by name.
    """
    filled: dict[str, Text | Image] = {}
    for name, area in layout.areas.items():
        if area.takes == "text" and area.text is None:
            filled[name] = markdown(area.prompt)
        elif area.takes == "image":
            filled[name] = image(SAMPLE_PHOTO, alt=area.prompt)
    return filled
