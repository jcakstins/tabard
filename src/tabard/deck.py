"""A slide deck: slides in order, each in one of the brand's layouts, laid out in the brand and saved as PDF, PNG, SVG
or one HTML file to present from.

Dependency direction: the assemble layer, beside `report`. It imports `outputs` (the writers), `pages` (the layout),
`blocks` (to turn what a slide takes into blocks), `layouts`, `brand`, `errors` and `problems`.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import astuple, replace
from itertools import islice
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from .blocks import (
    Block,
    Columns,
    FigureBlock,
    Filling,
    Image,
    Metric,
    Metrics,
    PageBreak,
    Prose,
    References,
    Slide,
    Text,
    as_block,
    front,
    image,
    lines,
    markdown,
    metric,
    metrics,
    words,
)
from .brand import HEADLINE, SLIDE, Brand
from .charts import Chart
from .drawing import Figure
from .errors import InvalidError, unknown
from .formats import in_pixels, points
from .layouts import BODY, SAMPLE_PHOTO, TITLE, Layout
from .outputs import paged, pptx, slideshow
from .pages import OVERFLOW, Pages, kit_problems, lay_out_deck
from .problems import Problem, Problems
from .refs import bibliography_of, refuse, refuse_shared_references, resolve
from .webfonts import Fonts, check_fonts

__all__ = ["Deck", "sample"]


def _paged(
    deck: "Deck", slides: Sequence[Slide], pages: Pages, path: Path, mode: str | None, ppi: float, fonts: Fonts
) -> Sequence[Problem]:
    paged.write(pages, path, deck._brand, ppi=ppi, press=paged.Press())  # noqa: SLF001  (its own module)
    return ()


def _slideshow(
    deck: "Deck", slides: Sequence[Slide], pages: Pages, path: Path, mode: str | None, ppi: float, fonts: Fonts
) -> Sequence[Problem]:
    return slideshow.write(deck._front, slides, deck._brand, deck._paper, path, mode=mode, fonts=fonts)  # noqa: SLF001  (its own module)


def _pptx(
    deck: "Deck", slides: Sequence[Slide], pages: Pages, path: Path, mode: str | None, ppi: float, fonts: Fonts
) -> Sequence[Problem]:
    brand = deck._brand  # noqa: SLF001  (its own module)
    # every layout of the brand becomes a PowerPoint layout, its placeholders where its sample slide's areas landed
    samples = [sample(layout, brand) for layout in brand.layouts.values()]
    laid = lay_out_deck(deck._front, samples, brand, mode or "light", deck._paper)  # noqa: SLF001  (its own module)
    return pptx.write(deck._front, slides, pages, laid, brand, path, mode=mode or "light", paper=deck._paper)  # noqa: SLF001  (its own module)


WRITERS: Mapping[str, Callable[["Deck", Sequence[Slide], Pages, Path, str | None, float, Fonts], Sequence[Problem]]] = (
    MappingProxyType(
        {".pdf": _paged, ".png": _paged, ".svg": _paged, ".html": _slideshow, ".pptx": _pptx, ".potx": _pptx}
    )
)
"""The writer of each file suffix `save` takes."""


class Deck:
    """A slide deck: slides in the order you add them, laid out in a brand's look, one page per slide.

    Each slide is in one of the brand's layouts (`brand.layouts`: tabard's own, and any its kit adds), a grid of
    named areas it fills by keyword. Without a layout a slide is its title over its items, or its title alone, large,
    when it has none. In a body, one item fills it; a figure (or image) with Markdown text sits beside it; anything
    else is stacked top to bottom; `columns(...)` sets columns yourself.

    >>> import tabard as tb
    >>> d = tb.Deck("Q3 platform review", author="Platform team", date="October 2026")
    >>> d.slide("Q3 platform review", layout="cover", subtitle="What we shipped and what is next")
    >>> d.slide("Reliability", layout="chapter")
    >>> d.slide(
    ...     "Error budget is back in the green",
    ...     tb.metrics(tb.metric("99.95 %", "availability"), tb.metric("-62 %", "pages")),
    ...     "Most of the gain came from the **retry fix**.",
    ...     notes="Thank the storage team.",
    ... )
    >>> d.slide("We retire the legacy queue by March.")
    >>> d.slide("Questions?", layout="end")
    >>> d.lint()
    []
    >>> d.save("review.pdf")
    []
    """

    def __init__(
        self,
        title: str,
        *,
        author: str | None = None,
        date: str | None = None,
        footer: str | None = None,
        brand: Brand | Path | str | None = None,
        format: str = "16:9",  # noqa: A002  (the word the API uses: Report, Deck and Document take it)
        bibliography: str | Path | None = None,
        citation_style: str | Path | None = None,
    ) -> None:
        """Start a deck. `title` names the file (a PDF's title, an HTML page's); the cover shows its own.

        Args:
            title: What the deck is, in a few words.
            author: Who presents it: a person or a team; shown where a layout shows the deck's author (the cover).
            date: The date as it should read ("October 2026"), shown where a layout shows the deck's date (the
                cover); without one, none shows.
            footer: A line at the foot of every slide, bottom left, in the running text's look (a notice, an address);
                in PowerPoint a footer placeholder on the master, the layouts and each slide. Without one, the kit's
                `[running] footer`, else none.
            brand: A `Brand`, a kit folder, or an installed kit's name. Without one: `TABARD_BRAND`, else the nearest
                `tabard.toml` from the working directory up, else the built-in `tabard` theme.
            format: The slides' size: a name of `FORMATS` ("16:9", "4:3", "16:10", "a4 landscape") or a size,
                "254x190.5 mm" or "10x7.5 in"; "landscape" or "portrait" after it turns it.
            bibliography: A BibTeX or BibLaTeX file of the works the slides cite (`[@key]`, `[@a; @b, p. 4]`), listed by
                `references()`; as `Report` takes it.
            citation_style: How they are set: a name of a bundled CSL style (`ieee`, `apa`, ...) or the path of a
                `.csl` file; as `Report` takes it. Without one: `ieee`.

        Raises:
            InvalidError: `title` or another part is blank, `format` is not a format, or `citation_style` is given
                without a `bibliography`.
            CitationError: the bibliography is no file or no BibLaTeX, or the style is not one.
            TypeError: a part is not text (write a date as it should read).
            BrandError: the brand cannot be found or fails its checks.
        """
        self._front = front(title, author=author, date=date, footer=footer)
        refuse((), "a deck's titles, footer and notes", plain=astuple(self._front))
        self._format = format
        self._paper = points(format)
        self._brand = Brand.load(brand)
        self._bibliography = bibliography_of(bibliography, citation_style, self._brand.citations.form)
        self._slides: list[Slide] = []

    def slide(  # noqa: V105  (public API)
        self,
        title: str,
        *items: Block | Figure | Chart | str,
        layout: str | None = None,
        notes: str | None = None,
        **areas: str | Image | Metric | Metrics,
    ) -> None:
        """Add a slide in one of the brand's layouts (`brand.layouts`): `title`, `items` and `areas` fill its areas.

        Write the title as the slide's point ("Error budget is back in the green"), not its topic ("Errors"). The
        title names the slide (in problems, in the HTML file's text) and shows where the layout has a `title` area.

        A layout's other areas are filled by keyword: `d.slide("Readers want Sundays", layout="quote-photo",
        quote="I'd come every week.", photo=tb.image("reader.jpg", alt="A reader at a study table"))`.

        Args:
            title: The slide's point.
            *items: What the layout's `body` holds, as `Report.add` takes it: a string is Markdown, a block
                (`metrics`, `note`, `table`, `columns`, `figure`, `image`, ...) is placed as it is, and a figure
                becomes `figure(item)`. One item fills the body; one figure or image with Markdown text sits beside
                the text, in the order given; anything else is stacked. As in a report, Markdown cites (`[@key]`),
                a labelled figure, image, table or equation (`label="fig:mesh"`) is numbered through the whole deck
                ("Figure 1."), and `@fig:mesh` reads "Fig. 1". `references()` lists what the deck cites; it fills
                its slide alone, and a list too long for one slide runs over onto more, titled "References (1 of
                2)". The slide's title is the list's heading, so `references()` leaves its own out.
            layout: The layout's name. Without one: "slide" (the title over its items), or "headline" (the title
                alone, large) when nothing but a title is given.
            notes: What to say while it shows, as Markdown; the HTML file and the PowerPoint file show notes.
            **areas: The layout's other areas by name: Markdown for a text area, `image(...)` for an image area,
                `metric(...)` or `metrics(...)` for a metrics area. `print(brand.layouts[name])` lists them.

        Raises:
            InvalidError: the brand has no such layout, the layout has no such area or no body for items, an area
                it needs is missing, the slide fills none of its areas, a text is blank, the title or the notes hold a
                citation or a cross-reference (they are shown as written), a text holds a footnote, `references()`
                has other items on its slide, or an item is a page break (a slide is one page). A label used twice,
                a reference to no label, `@sec:...` (a deck numbers no sections) and a citation or `references()`
                with nothing to cite raise when the deck is laid out, as `Report` does.
            TypeError: an area is given what it does not take, or an item is not a block, Markdown or a figure.
            MarkdownError: a string holds a Markdown image; use `image(path, alt=...)`.
        """
        name = layout if layout is not None else SLIDE if items or areas else HEADLINE
        if name not in self._brand.layouts:
            raise InvalidError(f"{unknown('layout', name, self._brand.layouts)} (brand {self._brand.name!r})")
        plan = self._brand.layouts[name]
        chapter = 1 + sum(_opens_chapter(entry.layout) for entry in self._slides)
        facts = {
            "title": self._front.title,
            "author": self._front.author,
            "date": self._front.date,
            "chapter": f"{chapter:02d}" if _opens_chapter(plan) else None,
        }
        filled = _fill(plan, items, areas, facts, self._brand.style("slide").figure_share)
        slide = Slide(
            plan,
            words("title", title),
            MappingProxyType(filled),
            None if notes is None else markdown(words("notes", notes)),
        )
        refuse(slide.blocks, "a deck's slides", numbered=True)
        refuse(() if slide.notes is None else (slide.notes,), "a deck's titles, footer and notes", plain=(title,))
        self._slides.append(slide)

    def save(  # noqa: V105  (public API)
        self,
        path: str | Path,
        *more: str | Path,
        mode: Literal["light", "dark"] | None = None,
        ppi: float | None = None,
        fonts: Fonts = "embedded",
    ) -> Problems:
        """Lay the deck out and write it to `path` and each of `more`, its format by the suffix: `.pdf` one page per
        slide; `.png` (slides to look at) and `.svg` one file per slide beside it, numbered from 1 with as many digits
        as the last number (`deck.png` gives `deck-1.png`, ..., or `deck-01.png`, ... from 10 slides); `.html` one file
        to present from, offline: arrow keys move, N shows the notes, F fills the screen, D switches light and dark;
        `.pptx` a PowerPoint file to edit, `.potx` a PowerPoint template (the same file, a template's type, the kit's
        logo once on its master where the kit places one, `[page] logo`; else the problems say so). Folders on the way
        are made.

        A PowerPoint file has the brand as its theme, each of the brand's layouts as a slide layout, and each slide's
        text and tables as text and tables, where the PDF has them. What it cannot keep: exact line breaks (PowerPoint
        sets the text itself; a reader without the brand's fonts sees others, as they are named, not embedded),
        what a figure holds (it is a picture, its text drawn as outlines), a code block's fill and a rule in a slide's
        text, and the other mode.

        Args:
            path: The file to write.
            *more: More files to write from the same layout, each in its format (`save("d.pdf", "d.pptx")`).
            mode: The brand's light or dark colours. Without one, a PDF, PNG, SVG or PowerPoint file is light and an
                HTML file carries every mode the brand has, with a switch, opening in the reader's own setting; with
                one, an HTML file carries that mode only.
            ppi: A PNG slide's resolution, in pixels per inch (72 draws a point as a pixel). Without one: 144, or
                72 for a format in pixels (`social-story`, "1080x1920 px"), so the PNG has exactly its pixels. Other
                formats ignore it.
            fonts: Where an HTML file's fonts come from: `embedded` (the brand's files inside it) or `host` (no
                `@font-face`: its text names the brand's family, then the generic one, for the host's own rules
                to draw; its policy loads fonts from its own origin, where a diagram's download fetches them to
                carry them inside); other formats ignore it.

        Returns:
            The problems found, as `lint` gives them, each once however many files share the layout; the files are
            written either way.

        Raises:
            InvalidError: a suffix is not one of those (every file is checked before any is written), `mode` is not
                light or dark, the brand has no dark mode, `ppi` is not above 0, `fonts` is not `embedded` or
                `host`, a link to `#id` names no heading, a `.pptx` slide is outside PowerPoint's sizes (1 to 56
                in a side), a label is used twice, a reference names no label, or `references()` has nothing cited.
            CitationError: a citation, or `references()`, in a deck without a bibliography, or a citation of a key
                the bibliography lacks.
        """
        files = [Path(one) for one in (path, *more)]
        ppi = paged.resolution(ppi, pixels=self._in_pixels())
        check_fonts(fonts)
        for file in files:
            if file.suffix.lower() not in WRITERS:
                raise InvalidError(unknown("suffix", file.suffix, WRITERS))
            if file.suffix.lower() in (".pptx", ".potx"):
                pptx.check_paper(self._paper)
        slides = self._numbered()
        pages = self._lay_out(slides, mode or "light")
        problems = [*kit_problems(self._brand, mode, files), *pages.problems]
        for file in files:
            file.parent.mkdir(parents=True, exist_ok=True)
            problems += WRITERS[file.suffix.lower()](self, slides, pages, file, mode, ppi, fonts)
        return Problems(problems)

    def _in_pixels(self) -> bool:
        return in_pixels(self._format)

    def lint(self, *, mode: Literal["light", "dark"] = "light") -> Problems:  # noqa: V105  (public API)
        """Lay the deck out and say what is wrong with it, without writing a file.

        Args:
            mode: The brand's light or dark colours; the layout, and so the problems, are the same in both.

        Returns:
            The problems of the brand's kit (`Brand.lint`: a graphic below 3:1 contrast), each once, and of the layout,
            each naming its slide's number and title: content that does not fit its slide, a table
            wider than its place, a figure's own problems, text in an image set below the brand's minimum size or
            in a family none of the brand's fonts is, a warning of the layout engine. An empty list when there are none.

        Raises:
            InvalidError: `mode` is not light or dark, the brand has no dark mode, a link to `#id` names no heading, a
                label is used twice, a reference names no label, or `references()` has nothing cited.
            CitationError: a citation, or `references()`, in a deck without a bibliography, or a citation of a key
                the bibliography lacks.
        """
        return Problems([*self._brand.lint(mode=mode), *self._lay_out(self._numbered(), mode).problems])

    def _lay_out(self, slides: Sequence[Slide], mode: str) -> Pages:
        self._brand.color("background", mode)  # the mode is checked here, naming the allowed ones
        return lay_out_deck(self._front, slides, self._brand, mode, self._paper)

    def _numbered(self) -> list[Slide]:
        """The slides with their references written out (`refs.resolve`), numbered through the whole deck, a
        `references()` slide spread over as many slides as its list needs.

        Returns:
            The slides to lay out and write.
        """
        every = [block for slide in self._slides for block in slide.blocks]
        done = iter(resolve(every, self._bibliography, self._brand, titled=True))
        out: list[Slide] = []
        for slide in self._slides:
            listed = any(isinstance(block, References) for block in slide.blocks)
            written = slide.rewritten(islice(done, len(slide.blocks)))
            out += self._spread(written) if listed else [written]
        return out

    def _spread(self, slide: Slide) -> list[Slide]:
        """A slide whose body is a list of entries as the slides that hold it, each as many entries as fit its body,
        laid out here to see (the titles are numbered, "References (1 of 2)", when there is more than one).

        Returns:
            The slides, in order; the one slide itself when the list fits.
        """
        body = slide.areas[BODY]
        assert isinstance(body, tuple)  # noqa: S101  (a body holds items)
        [text] = body
        assert isinstance(text, Text)  # noqa: S101  (resolve wrote the list into one text)
        entries = text.content

        def held(part: tuple[Prose, ...], title: str) -> Slide:
            return replace(slide, title=title, areas=MappingProxyType({**slide.areas, BODY: (Text(part),)}))

        def fits(part: tuple[Prose, ...]) -> bool:
            laid = lay_out_deck(self._front, [held(part, slide.title)], self._brand, "light", self._paper)
            return not any(problem.what == OVERFLOW for problem in laid.problems)

        parts: list[tuple[Prose, ...]] = []
        rest = entries
        while rest:
            low, high = 1, len(rest) - 1  # one entry always goes, as a slide's own; the whole list does not fit
            if fits(rest):
                low = high = len(rest)
            while low < high:
                middle = (low + high + 1) // 2
                if fits(rest[:middle]):
                    low = middle
                else:
                    high = middle - 1
            parts.append(rest[:low])
            rest = rest[low:]
        if len(parts) == 1:
            return [slide]
        return [held(part, f"{slide.title} ({n} of {len(parts)})") for n, part in enumerate(parts, start=1)]

    def __repr__(self) -> str:
        """The deck as one line: its title, how many slides it holds, its brand."""
        return f"Deck({self._front.title!r}, {len(self._slides)} slides, brand {self._brand.name!r})"


KEYWORDS = ("text", "image", "metrics")
"""The kinds of area a slide fills by keyword."""


def _opens_chapter(layout: Layout) -> bool:
    """Whether a slide in `layout` starts a new chapter: it shows the chapter's number."""
    return any("chapter" in area.show for area in layout.areas.values())


def _fill(
    layout: Layout,
    items: tuple[Block | Figure | Chart | str, ...],
    given: Mapping[str, object],
    facts: Mapping[str, str | None],
    share: float,
) -> dict[str, Filling]:
    """What fills each of `layout`'s areas: the `items` its body, `given` its keyword areas, the deck's `facts` its deck
    areas; each checked against what the area takes. An optional area left empty is left out.

    Returns:
        The fillings by area name, in the layout's order.

    Raises:
        InvalidError: an area `given` that the layout does not fill by keyword, items without a body, a needed area
            left empty, no area filled at all, a page break among the items.
        TypeError: an area given what it does not take.
    """
    named = [name for name, area in layout.areas.items() if area.takes in KEYWORDS]
    for name in given:
        if name not in named:
            area = layout.areas.get(name)
            why = (
                unknown(f"layout {layout.name!r} area", name, named)
                if area is None
                else f"area {name!r} of layout {layout.name!r} is filled by the deck, not by keyword"
                if area.takes == "deck"
                else f"layout {layout.name!r}: the title is slide()'s first argument"
                if name == TITLE
                else f"layout {layout.name!r}: the body takes the items given after the title"
            )
            raise InvalidError(f"{why}\n{layout}")
    if items and BODY not in layout.areas:
        raise InvalidError(f"layout {layout.name!r} has no body for items; fill its areas by keyword\n{layout}")
    filled: dict[str, Filling] = {}
    for name, area in layout.areas.items():
        if area.takes == "deck":
            shown = [fact for fact in (facts[part] for part in area.show) if fact is not None]
            if shown:
                filled[name] = lines(*shown)
            continue
        if area.takes == TITLE:
            continue
        if not items if area.takes == BODY else name not in given:
            if not area.optional:
                raise InvalidError(f"layout {layout.name!r} needs area {name!r}: {area}\n{layout}")
            continue
        if area.takes == BODY:
            blocks = tuple(as_block(item) for item in items)
            if any(isinstance(block, PageBreak) for block in blocks):
                raise InvalidError("a page break cannot sit on a slide: a slide is one page; start another slide")
            refuse_shared_references(blocks)
            filled[name] = _place(blocks, share)
        else:
            filled[name] = _filling(layout, area.name, area.takes, given[name])
    if not filled and all(area.takes != TITLE for area in layout.areas.values()):
        raise InvalidError(f"layout {layout.name!r}: the slide fills none of its areas; give one\n{layout}")
    return filled


def _filling(layout: Layout, name: str, takes: str, value: object) -> Filling:
    """`value` as what fills keyword area `name`, which takes `takes`.

    Returns:
        The filling.

    Raises:
        TypeError: the area does not take such a value.
    """
    if takes == "text" and isinstance(value, str):
        return markdown(words(name, value))
    if takes == "image" and isinstance(value, Image):
        return value
    if takes == "metrics" and isinstance(value, Metric | Metrics):
        return Metrics((value,)) if isinstance(value, Metric) else value
    wanted = {"text": "Markdown text", "image": "image(path, alt=...)", "metrics": "metric(...) or metrics(...)"}
    raise TypeError(
        f"area {name!r} of layout {layout.name!r} takes {wanted[takes]}, not {type(value).__name__}: {value!r}"
    )


def sample(layout: Layout, brand: Brand) -> Slide:
    """A slide of `layout` with sample content in every area: each text area's prompt (the layout's name as the
    title), a body of Markdown, two metrics, a grey picture for each image, the brand's name and
    stand-in facts for the deck's: what a kit's specimen shows of each layout, and where a PowerPoint layout puts its
    placeholders.

    Returns:
        The slide.
    """
    facts = {"title": brand.name, "author": "tabard brand check", "date": "a date", "chapter": "01"}
    filled: dict[str, Filling] = {}
    for name, area in layout.areas.items():
        if area.takes == BODY:
            filled[name] = (markdown("A sample body in **Markdown**:\n\n- an item\n- another item"),)
        elif area.takes == "text":
            filled[name] = markdown(area.prompt)
        elif area.takes == "metrics":
            filled[name] = metrics(metric("42 %", "a metric", change="+4 pt"), metric("1,280", "another"))
        elif area.takes == "image":
            filled[name] = image(SAMPLE_PHOTO, alt=area.prompt)
        elif area.takes == "deck":
            filled[name] = lines(*(facts[fact] for fact in area.show))
    return Slide(layout, layout.name, MappingProxyType(filled))


def _place(items: tuple[Block, ...], share: float) -> tuple[Block, ...]:
    """A slide's items in their places: one figure or image with Markdown text side by side, in the order given (the
    text joined into one column), the figure taking `share` of the width; anything else as it is, stacked.

    Returns:
        The items to lay out, top to bottom.
    """
    figures = [item for item in items if isinstance(item, FigureBlock | Image)]
    texts = [item for item in items if isinstance(item, Text)]
    if len(figures) != 1 or not texts or len(figures) + len(texts) != len(items):
        return items
    text = Text(tuple(part for item in texts for part in item.content))
    if items[0] is figures[0]:
        return (Columns((figures[0], text), (share, 1 - share)),)
    return (Columns((text, figures[0]), (1 - share, share)),)
