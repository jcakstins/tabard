"""`tabard.Deck` through its public API: one page per slide, each in a layout, where a slide's items are drawn, what
`lint` finds about an area that overflows, the files it writes, and the errors a caller gets.

Oracles are independent of tabard: pypdf reads the PDFs; a 16:9 slide is PowerPoint's Widescreen, 13.333 by 7.5 inches
(960 by 540 points); a point is 25.4 / 72 mm.
"""

import hashlib
import itertools
import re
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Any

import pytest
from PIL import Image as PILImage
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pypdf import PdfReader

import tabard as tb
from tabard.blocks import Image, front
from tabard.deck import sample
from tabard.pages import lay_out_deck

MM = 72 / 25.4  # points per millimetre
SLIDE = (960, 540)  # points: 13.333 by 7.5 inches at 72 points to the inch


class Recorder:
    """A figure that draws an empty box as wide as it is asked and `height` points tall, and keeps each (medium, width,
    height) it was asked for."""

    def __init__(self, height: float = 40) -> None:
        self.calls: list[tuple[str, float, float | None]] = []
        self.height = height

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        self.calls.append((medium, width_pt, height_pt))
        return tb.Drawing(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="{self.height}pt"/>')


class Filler(Recorder):
    """A figure that draws itself as tall as its place, plus `extra` points."""

    def __init__(self, extra: float = 0) -> None:
        super().__init__()
        self.extra = extra

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        assert height_pt is not None, "a figure that fills its place is told its height"
        self.height = height_pt + self.extra
        return super().draw(brand, mode, medium, width_pt, height_pt)


def a_photo(folder: Path) -> Image:
    """A picture to fill an image area, written to `folder`: a sky over the sea."""
    path = folder / "harbour.svg"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="200">'
        '<rect width="300" height="120" fill="#8FB3D9"/><rect y="120" width="300" height="80" fill="#2F5D8A"/></svg>',
        encoding="utf-8",
    )
    return tb.image(path, alt="A harbour at dusk")


def a_deck() -> tb.Deck:
    """A deck in each of tabard's own layouts that take no photo, each slide with its own words."""
    deck = tb.Deck("Harbour pilots", author="Harbour office", date="November 2026")
    deck.slide(
        "The winter plan", layout="cover", subtitle="Every berth working through the storms", notes="Welcome everyone."
    )
    deck.slide("Where we stand", layout="chapter")
    deck.slide(
        "Pilot hours are back to plan",
        tb.metrics(tb.metric("412", "boardings"), tb.metric("97 %", "on time")),
        "Most of the gain came from **the second launch**.",
        notes="Thank the launch crew.",
    )
    deck.slide("Tides decide the schedule", Recorder(), "Pilots board two hours before high water.")
    deck.slide("Three ways to cover nights", tb.columns(tb.card("Keep", "On call."), tb.card("Hire", "A third pilot.")))
    deck.slide("What changes", layout="chapter")
    deck.slide(
        "Boardings rose all autumn",
        layout="numbers",
        numbers=tb.metrics(tb.metric("412", "boardings"), tb.metric("6", "storm days", change="+2")),
        source="Harbour log, 2026",
    )
    deck.slide("We hire a third pilot by January.")
    deck.slide("Questions?", layout="end", subtitle="office@harbour.example")
    return deck


PAGES = [  # what each slide's page says, in order
    ["The winter plan", "Every berth working through the storms", "Harbour office", "November 2026"],
    ["01", "Where we stand"],
    ["Pilot hours are back to plan", "412", "boardings", "97 %", "on time", "the second launch"],
    ["Tides decide the schedule", "Pilots board two hours before high water."],
    ["Three ways to cover nights", "Keep", "On call.", "Hire", "A third pilot."],
    ["02", "What changes"],
    ["Boardings rose all autumn", "412", "boardings", "6", "storm days", "+2", "Harbour log, 2026"],
    ["We hire a third pilot by January."],
    ["Questions?", "office@harbour.example"],
]


def test_a_deck_has_one_pdf_page_per_slide_each_saying_what_its_slide_says(tmp_path, pdf_text):
    assert a_deck().save(tmp_path / "deck.pdf") == []
    pages = pdf_text(tmp_path / "deck.pdf", pages=True)
    assert len(pages) == len(PAGES)
    assert [[words for words in said if words not in page] for said, page in zip(PAGES, pages, strict=True)] == [
        [] for _ in PAGES
    ]


def test_speaker_notes_stay_off_the_slides(tmp_path, pdf_text):
    a_deck().save(tmp_path / "deck.pdf")
    text = pdf_text(tmp_path / "deck.pdf")
    assert "Welcome" not in text
    assert "launch crew" not in text


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda: tb.Deck("d").slide("Creep follows Norton [@norton1929]"), id="a slide's title"),
        pytest.param(lambda: tb.Deck("d").slide("T", "x", notes="see [@norton1929]"), id="a slide's notes"),
        pytest.param(lambda: tb.Deck("d").slide("T", "x", notes="see @fig:a"), id="a cross-reference in the notes"),
        pytest.param(lambda: tb.Deck("d", footer="after [@norton1929]"), id="the footer"),
        pytest.param(lambda: tb.Deck("d [@norton1929]"), id="the deck's title"),
        pytest.param(lambda: tb.Document("d [@norton1929]"), id="a document's title"),
    ],
)
def test_a_citation_or_cross_reference_where_the_text_is_shown_as_written_is_refused(build):
    with pytest.raises(tb.InvalidError, match="belong to a Report"):
        build()


def test_a_footnote_on_a_slide_is_refused():
    with pytest.raises(tb.InvalidError, match="footnotes belong to a Report"):
        tb.Deck("d").slide("T", "A claim[^1].\n\n[^1]: The proof.")


def test_light_and_dark_give_the_same_slides_and_text(tmp_path, pdf_text):
    deck = a_deck()
    deck.save(tmp_path / "light.pdf")
    deck.save(tmp_path / "dark.pdf", mode="dark")
    assert pdf_text(tmp_path / "dark.pdf", pages=True) == pdf_text(tmp_path / "light.pdf", pages=True)


@pytest.mark.parametrize("suffix", [".pdf", ".html"])
def test_the_same_deck_gives_the_same_bytes(suffix, tmp_path):
    a_deck().save(tmp_path / f"one{suffix}")
    a_deck().save(tmp_path / f"two{suffix}")
    digests = {hashlib.sha256((tmp_path / f"{name}{suffix}").read_bytes()).hexdigest() for name in ("one", "two")}
    assert len(digests) == 1


def test_an_svg_slide_carries_its_diagram_inline_as_text_in_the_brands_font(tmp_path):
    deck = tb.Deck("Pictures")
    deck.slide("Every request starts at the help desk", fan(2))
    deck.save(tmp_path / "deck.svg")
    svg = (tmp_path / "deck-1.svg").read_text(encoding="utf-8")
    assert "data:image/svg+xml" not in svg, "the diagram is not a picture of itself"
    texts = {"".join(text.itertext()) for text in ElementTree.fromstring(svg).iter("{http://www.w3.org/2000/svg}text")}  # noqa: S314  (our own output)
    assert {"Help desk", "the rota", "Reader", "Shelves"} <= texts
    family = tb.Brand.load().font("body").family
    assert re.search(rf'@font-face\s*{{[^}}]*font-family:\s*"{family}"', svg), (
        "the file carries the font its text names"
    )


class Styled:
    """A figure whose text takes its font from a style sheet only, as Mermaid's does."""

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        return tb.Drawing(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="30pt">'
            "<style>.label { font-family: 'Courier Prime', monospace; }</style>"
            '<text class="label" x="0" y="20" font-size="12">berth 7</text></svg>'
        )


def test_an_svg_slide_carries_the_font_a_drawings_style_sheet_names(tmp_path, light_only_kit):
    deck = tb.Deck("Styled", brand=light_only_kit(tmp_path / "kit"))  # its code font: Courier Prime
    deck.slide("A styled drawing", tb.figure(Styled()))
    deck.save(tmp_path / "deck.svg")
    svg = (tmp_path / "deck-1.svg").read_text(encoding="utf-8")
    assert re.search(r'@font-face\s*{[^}]*font-family:\s*"Courier Prime"', svg)


SVG_OPEN = '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="60" viewBox="0 0 100 60">'
RUN = "document.title='tabard-ran'"
SCRIPTED = {
    "a script": f"{SVG_OPEN}<script>{RUN}</script><rect width='9' height='9'/></svg>",
    "a script in no namespace": f'{SVG_OPEN}<script xmlns="">{RUN}</script><rect width="9" height="9"/></svg>',
    "an event attribute": f'{SVG_OPEN}<rect width="9" height="9" onclick="{RUN}"/></svg>',
    "a link a browser runs": f'{SVG_OPEN}<a href=" javascript:{RUN}"><rect width="9" height="9"/></a></svg>',
    "an animation that sets a link": (
        f'{SVG_OPEN}<a><animate attributeName="href" values="javascript:{RUN}"/><rect width="9" height="9"/></a></svg>'
    ),
}


@pytest.mark.parametrize("svg", SCRIPTED.values(), ids=SCRIPTED.keys())
def test_an_svg_slide_brings_a_pictures_drawing_and_never_a_script(tmp_path, svg):
    """A picture drawn into an SVG slide comes in as its drawing, which a browser shows as a document of its own: only
    SVG's still drawing comes in."""
    picture = tmp_path / "picture.svg"
    picture.write_text(svg, encoding="utf-8")
    deck = tb.Deck("Pictures")
    deck.slide("A picture", tb.image(picture, alt="A picture"))
    deck.save(tmp_path / "deck.svg")
    saved = (tmp_path / "deck-1.svg").read_text(encoding="utf-8")
    assert "data:image/svg+xml" not in saved, "the picture is drawn inline"
    assert "tabard-ran" not in saved


def test_a_deck_in_a_pixel_format_saved_as_png_has_exactly_those_pixels(tmp_path):
    deck = tb.Deck("Link card", format="social-link")
    deck.slide("A link card", "Words.")
    deck.save(tmp_path / "card.png")
    with PILImage.open(tmp_path / "card-1.png") as page:
        assert page.size == (1200, 630)


def test_png_writes_one_numbered_file_per_slide(tmp_path):
    deck = tb.Deck("Pictures")
    deck.slide("One")
    deck.slide("Two")
    deck.save(tmp_path / "out" / "deck.png")
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["deck-1.png", "deck-2.png"]


# --- formats: a slide of any size, in every output --------------------------------------------------------------------

SIZES = {  # a deck's format and its slide in inches: PowerPoint's Standard; ISO 216 A4 turned
    "4:3": ("4:3", (10, 7.5)),
    "a4 landscape": ("a4 landscape", (297 / 25.4, 210 / 25.4)),
}


@pytest.mark.parametrize(("value", "inches"), SIZES.values(), ids=SIZES.keys())
def test_a_decks_format_sizes_its_slides_in_every_output(value, inches, tmp_path):
    deck = tb.Deck("Opening on Sundays", format=value)
    deck.slide("Opening on Sundays", layout="cover", subtitle="A twelve-week pilot")
    deck.slide("Readers want Sundays", "- Most asked for them\n- Many came twice")
    deck.save(tmp_path / "deck.pdf")
    deck.save(tmp_path / "deck.pptx")
    deck.save(tmp_path / "deck.html")
    for page in PdfReader(tmp_path / "deck.pdf").pages:
        assert (float(page.mediabox.width), float(page.mediabox.height)) == pytest.approx(
            (inches[0] * 72, inches[1] * 72), abs=0.01
        )
    presentation = Presentation(tmp_path / "deck.pptx")
    emu = (inches[0] * 914400, inches[1] * 914400)  # English Metric Units: 914400 to the inch
    assert (presentation.slide_width, presentation.slide_height) == pytest.approx(emu, abs=1)
    page = (tmp_path / "deck.html").read_text(encoding="utf-8")
    found = re.search(r"--slide-width: ([0-9.]+); --slide-height: ([0-9.]+);", page)
    assert found is not None
    assert (float(found[1]), float(found[2])) == pytest.approx((inches[0] * 72, inches[1] * 72), abs=0.01)
    assert deck.lint() == []


@pytest.mark.parametrize("theme", ["tabard", "altmatt", "larchmere", "moraine", "sunmoth"])
def test_every_layout_reads_on_a_4_by_3_slide_in_every_theme(theme):
    brand = tb.Brand.load(theme)
    samples = [sample(layout, brand) for layout in brand.layouts.values()]
    assert lay_out_deck(front(theme), samples, brand, "light", (720, 540)).problems == ()  # 10 by 7.5 in


# --- overflow: an area that does not fit is one problem naming it -----------------------------------------------------

OVERFLOWS = {  # the slide's title, how it overflows, the area that does
    "text that runs long": ("Too long", lambda deck, tmp: deck.slide("Too long", "Words " * 600), "body"),
    "a box taller than the slide": (
        "Too tall",
        lambda deck, tmp: deck.slide("Too tall", tb.note("A line.\n\n" * 30)),
        "body",
    ),
    "a figure taller than the slide": (
        "Too big",
        lambda deck, tmp: deck.slide("Too big", Recorder(height=900)),
        "body",
    ),
    "a figure beside text, too tall": (
        "Beside",
        lambda deck, tmp: deck.slide("Beside", Recorder(height=900), "Words."),
        "body",
    ),
    "a headline too long": ("Word " * 120, lambda deck, tmp: deck.slide("Word " * 120), "title"),
    "a cover title too long": ("Word " * 120, lambda deck, tmp: deck.slide("Word " * 120, layout="cover"), "title"),
    "a quote too long": (
        "Quoted",
        lambda deck, tmp: deck.slide("Quoted", layout="quote-photo", quote="Word " * 200, photo=a_photo(tmp)),
        "quote",
    ),
}


@pytest.mark.parametrize(("title", "overflow", "area"), OVERFLOWS.values(), ids=OVERFLOWS.keys())
def test_an_area_that_overflows_is_one_problem_naming_its_slide_and_how_much(title, overflow, area, tmp_path):
    deck = tb.Deck("Overflow")
    deck.slide("Fits", "A line.")
    overflow(deck, tmp_path)
    deck.slide("Fits too", tb.metrics(tb.metric("1", "one")))
    [problem] = deck.lint()
    assert (problem.what, problem.where) == ("content overflows its area", f"slide 2 {title!r}, area {area}")
    found = re.fullmatch(r"needs (\d+) pt, has (\d+) pt", problem.why)
    assert found is not None, problem.why
    assert int(found[1]) > int(found[2])


def test_printing_what_save_or_lint_returns_shows_one_readable_line_for_each_problem(tmp_path):
    deck = tb.Deck("Overflow")
    deck.slide("Too long", "Words " * 600)
    deck.slide("Too tall", tb.note("A line.\n\n" * 30))
    saved = deck.save(tmp_path / "overflow.pdf")
    first, second = saved
    assert str(saved) == f"{first}\n{second}"
    assert str(first) == f"{first.where}: {first.what} ({first.why})"
    assert str(deck.lint()) == str(saved)


def test_nothing_to_print_when_there_is_no_problem(tmp_path):
    deck = tb.Deck("Fine")
    deck.slide("Fits", "A line.")
    problems = deck.save(tmp_path / "fine.pdf")
    assert not problems
    assert (str(problems), problems or "no problems") == ("", "no problems")


@pytest.mark.parametrize(
    ("first", "problems"),
    [
        pytest.param("12", [], id="numbers that fit their columns are no problem"),
        pytest.param(
            "1234567890123",
            [("a number is wider than its column", "slide 1 'Wide', area numbers")],
            id="a number too wide for its column, which would run into the next, is one",
        ),
    ],
)
def test_a_number_wider_than_its_column_is_a_problem_naming_it(first, problems):
    deck = tb.Deck("Numbers")
    deck.slide("Wide", layout="numbers", numbers=tb.metrics(*(tb.metric(v, "a label") for v in (first, "34", "56"))))
    assert [(problem.what, problem.where) for problem in deck.lint()] == problems


def test_a_headline_has_the_whole_room_between_the_margins():
    deck = tb.Deck("Overflow")
    deck.slide("Word " * 120)
    [problem] = deck.lint()
    found = re.fullmatch(r"needs (\d+) pt, has (\d+) pt", problem.why)
    assert found is not None, problem.why
    room = SLIDE[1] - 2 * tb.Brand.load().space("margin", "slide") * MM  # the slide's height between its margins
    assert int(found[2]) == round(room)


def test_save_returns_what_lint_finds(tmp_path):
    deck = tb.Deck("Overflow")
    deck.slide("Too long", "Words " * 600)
    assert deck.save(tmp_path / "deck.pdf") == deck.lint() != []


def test_saving_several_files_at_once_reports_each_problem_once(tmp_path):
    deck = tb.Deck("Overflow")
    deck.slide("Too long", "Words " * 600)
    assert deck.save(tmp_path / "deck.pdf", tmp_path / "deck.html") == deck.lint() != []
    assert (tmp_path / "deck.pdf").is_file()
    assert (tmp_path / "deck.html").is_file()


def test_a_figures_own_problems_name_its_slide():
    class Small(Recorder):
        def draw(
            self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
        ) -> tb.Drawing:
            drawing = super().draw(brand, mode, medium, width_pt, height_pt)
            return tb.Drawing(drawing.svg, (tb.Problem("text too small", "node 'db'", "6 pt"),))

    deck = tb.Deck("Figures")
    deck.slide("Intro")
    deck.slide("The flow", tb.figure(Small(), caption="Flow"))
    assert [str(problem) for problem in deck.lint()] == [
        "slide 2 'The flow', figure 'Flow', node 'db': text too small (6 pt)"
    ]


# --- where a slide places its items -----------------------------------------------------------------------------------


def body() -> float:
    """The width in points between a slide's margins."""
    return SLIDE[0] - 2 * tb.Brand.load().space("margin", "slide") * MM


def column() -> float:
    """The width in points of one of two columns on a slide."""
    return (body() - tb.Brand.load().space("gap", "slide") * MM) / 2


def beside() -> float:
    """The width in points of a figure beside text on a slide: the brand's share of the width the gap leaves."""
    brand = tb.Brand.load()
    return (body() - brand.space("gap", "slide") * MM) * brand.style("slide").figure_share


PLACES = {  # the items, the figure's width, whether it is told the height of the room it fills
    "one figure fills the slide": (lambda figure: (figure,), body, True),
    "a figure beside text": (lambda figure: (figure, "Some words."), beside, True),
    "text beside a figure": (lambda figure: ("Some words.", "More words.", figure), beside, True),
    "a figure with a note fills what the note leaves": (lambda figure: (figure, tb.note("A note.")), body, True),
    "two figures are stacked": (lambda figure: (figure, Recorder()), body, False),
    "columns set by hand": (lambda figure: (tb.columns(figure, "Words."),), column, True),
}


@pytest.mark.parametrize(("items", "width", "fills"), PLACES.values(), ids=PLACES.keys())
def test_a_slide_places_its_items(items, width, fills):
    figure = Recorder()
    deck = tb.Deck("Places")
    deck.slide("A slide", *items(figure))
    assert deck.lint() == []
    [(medium, drawn, height)] = figure.calls
    assert medium == "slide"
    assert drawn == pytest.approx(width())
    assert (height is not None) == fills


FILLS = {
    "a figure alone": lambda figure: (figure,),
    "a figure with a caption": lambda figure: (tb.figure(figure, caption="The caption under it"),),
    "a figure beside text": lambda figure: (figure, "Some words."),
    "a figure in columns set by hand": lambda figure: (tb.columns(tb.figure(figure, caption="Its caption"), "Words."),),
    "a figure under two points": lambda figure: ("- one point\n- another point", figure),
}


@pytest.mark.parametrize("items", FILLS.values(), ids=FILLS.keys())
@pytest.mark.parametrize(
    ("extra", "problems"),
    [
        pytest.param(0, [], id="drawn as tall as it is told, it fits"),
        pytest.param(2, ["content overflows its area"], id="2 pt taller, it overflows"),
    ],
)
def test_a_figure_that_fills_the_room_under_the_title_is_told_its_height_exactly(items, extra, problems):
    deck = tb.Deck("Rooms")
    deck.slide("A title over the room", *items(Filler(extra)))
    assert [problem.what for problem in deck.lint()] == problems


@pytest.mark.parametrize("items", FILLS.values(), ids=FILLS.keys())
def test_a_figure_that_fills_the_room_is_told_the_room_a_footer_leaves(items):
    deck = tb.Deck("Rooms", footer="Tabard test, not a real institution")
    deck.slide("A title over the room", *items(Filler()))
    assert deck.lint() == []


class Wide(Recorder):
    """A figure whose text falls below the minimum when it is drawn narrower than a slide's body."""

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        drawing = super().draw(brand, mode, medium, width_pt, height_pt)
        small = width_pt < body() - 1
        return tb.Drawing(drawing.svg, (tb.Problem("text set below the minimum size", "it", "9 pt"),) if small else ())


@pytest.mark.parametrize(
    ("items", "width"),
    [
        pytest.param(lambda f: (f, "Some words."), body, id="beside its text, it takes the full width instead"),
        pytest.param(lambda f: (tb.columns(f, "Words."),), column, id="columns set by hand stay as set"),
    ],
)
def test_a_figure_that_cannot_be_read_beside_its_text_takes_the_full_width(items, width):
    figure = Wide()
    deck = tb.Deck("Wide")
    deck.slide("A wide figure", *items(figure))
    deck.lint()
    _, drawn, height = figure.calls[-1]
    assert drawn == pytest.approx(width())
    assert height is not None, "it fills the room the text leaves"


def test_a_caption_takes_its_height_from_the_figures_room():
    alone, captioned = Recorder(), Recorder()
    deck = tb.Deck("Captions")
    deck.slide("The same title", alone)
    deck.slide("The same title", tb.figure(captioned, caption="A caption"))
    deck.lint()
    [(_, _, room)], [(_, _, rest)] = alone.calls, captioned.calls
    assert room is not None
    assert rest is not None
    caption = tb.Brand.load().size("caption", "slide")
    assert room - rest > caption, "the caption's line, and the space above it"


def fan(spokes: int) -> tb.Diagram:
    """A diagram without a flow: a reader, a help desk, and `spokes` places the desk sends requests to."""
    g = tb.Diagram("Where a request goes")
    desk = g.add("Help desk", detail="the rota", icon="book-open")
    g.link(g.add("Reader", icon="user"), desk)
    for place in ["Shelves", "Study rooms", "Catalogue", "Events"][:spokes]:
        g.link(desk, g.add(place, icon="library"))
    return g


def chain(length: int) -> tb.Diagram:
    """A diagram whose `length` nodes follow one another, each link labelled."""
    g = tb.Diagram("A long way")
    nodes = [g.add(f"Step {number}", icon="user") for number in range(length)]
    for before, after in itertools.pairwise(nodes):
        g.link(before, after, "then")
    return g


@pytest.mark.parametrize("spokes", [2, 3, 4], ids=["4 nodes", "5 nodes", "6 nodes"])
def test_a_diagram_of_a_few_nodes_fits_beside_two_bullet_points(spokes):
    deck = tb.Deck("Fits")
    deck.slide("Every request starts at the help desk", fan(spokes), "- staffed by the rota\n- open 11:00 to 17:00")
    assert deck.lint() == []


def test_a_diagram_too_big_for_its_place_is_one_problem_about_its_text_not_an_overflow():
    deck = tb.Deck("Too big")
    deck.slide("A long way", chain(12), "- one\n- two")
    [problem] = deck.lint()
    assert problem.what == "text set below the minimum size"
    assert problem.where.startswith("slide 1 'A long way', figure 1, diagram 'A long way'")


# --- where a slide's body sits under its title ------------------------------------------------------------------------


BODIES = {  # a slide's items, and the first word of the text whose place is measured
    "a short body": (lambda: ("Balanced words on one line.",), "Balanced"),
    "short text beside a taller figure, in its row": (lambda: (Recorder(height=300), "Beside words."), "Beside"),
}


@pytest.mark.parametrize(("items", "words"), BODIES.values(), ids=BODIES.keys())
def test_a_short_body_sits_where_the_brand_says_in_the_room_under_the_title(items, words, tmp_path, baseline):
    def at(position: float) -> float:
        deck = tb.Deck("Balance", brand=tb.Brand.load().replace({"slide": {"body-position": position}}))
        deck.slide("A title over the body", *items())
        deck.save(tmp_path / f"at-{position}.pdf")
        return baseline(tmp_path / f"at-{position}.pdf", words)

    top, middle, bottom = at(0), at(0.5), at(1)
    assert top - bottom > 0, "a short body leaves room under it"
    assert top - middle == pytest.approx((top - bottom) / 2, abs=0.01)
    margin = tb.Brand.load().space("margin", "slide") * MM
    assert bottom == pytest.approx(margin, abs=0.01), "at 1, its last line ends on the bottom margin"


# --- user text is never Typst code ------------------------------------------------------------------------------------

HOSTILE = '#read("x") $5 $1 Vec<u8> <a> ] [b] #set text(red) @cite'
PLACES_OF_TEXT = {
    "a slide title": lambda deck, text, tmp: deck.slide(text),
    "a slide's Markdown": lambda deck, text, tmp: deck.slide("T", text),
    "a cover's subtitle": lambda deck, text, tmp: deck.slide("T", layout="cover", subtitle=text),
    "a chapter": lambda deck, text, tmp: deck.slide(text, layout="chapter"),
    "an end": lambda deck, text, tmp: deck.slide(text, layout="end", subtitle=text),
    "a quote": lambda deck, text, tmp: deck.slide("T", layout="quote-photo", quote=text, photo=a_photo(tmp)),
    "the numbers' source": lambda deck, text, tmp: deck.slide(
        "T", layout="numbers", numbers=tb.metric("12", text), source=text
    ),
}


@pytest.mark.parametrize("place", PLACES_OF_TEXT.values(), ids=PLACES_OF_TEXT.keys())
def test_user_text_is_set_as_it_was_written(place, tmp_path, pdf_text):
    deck = tb.Deck("Text")
    place(deck, HOSTILE, tmp_path)
    assert deck.save(tmp_path / "deck.pdf") == []
    assert HOSTILE in pdf_text(tmp_path / "deck.pdf")


# --- weights: each text is set in the weight the brand gives it -------------------------------------------------------


def font_instances(path: Path) -> set[str]:
    """The fonts a PDF embeds, each with its subset tag: text set at two weights is two of them."""
    found = set()

    def walk(resources: Any) -> None:
        resources = resources.get_object() if hasattr(resources, "get_object") else resources
        if not resources:
            return
        for font in resources.get("/Font", {}).values():
            found.add(str(font.get_object()["/BaseFont"]))
        for form in resources.get("/XObject", {}).values():
            walk(form.get_object().get("/Resources"))

    for page in PdfReader(path).pages:
        walk(page.get("/Resources"))
    return found


@pytest.mark.parametrize(
    ("strong", "instances"),
    [
        pytest.param(600, 2, id="strong at the title's weight adds no font to the body's and the title's"),
        pytest.param(700, 3, id="strong at a weight of its own adds one"),
    ],
)
def test_strong_text_is_set_in_the_brands_strong_weight(strong, instances, tmp_path):
    brand = tb.Brand.load().replace({"text": {"heading-weight": 600, "strong-weight": strong}})
    deck = tb.Deck("Weights", brand=brand)
    deck.slide("The title", "Plain words and **strong words**.")
    deck.save(tmp_path / "deck.pdf")
    assert len(font_instances(tmp_path / "deck.pdf")) == instances


# --- the error contract -----------------------------------------------------------------------------------------------


def test_a_deck_repr_names_its_title_slides_and_brand():
    deck = tb.Deck("Q3")
    deck.slide("Q3", layout="cover")
    deck.slide("One")
    assert repr(deck) == "Deck('Q3', 2 slides, brand 'tabard')"


ERRORS = {
    "a suffix names the closest": (
        lambda deck, tmp: deck.save(tmp / "deck.ppt"),
        tb.InvalidError,
        "suffix '.ppt' is not one of '.html', '.pdf', '.png', '.potx', '.pptx', '.svg'; did you mean '.pptx'",
    ),
    "a deck is not a Word file": (
        lambda deck, tmp: deck.save(tmp / "deck.docx"),
        tb.InvalidError,
        "suffix '.docx' is not one of",
    ),
    "a mode names the closest": (
        lambda deck, tmp: deck.lint(mode="drak"),
        tb.InvalidError,
        "mode 'drak' is not one of 'dark', 'light'; did you mean 'dark'",
    ),
    "a PowerPoint slide is at most 56 in a side": (
        lambda deck, tmp: tb.Deck("D", format="1500x1000 mm").save(tmp / "deck.pptx"),
        tb.InvalidError,
        r"a slide of 59.06 by 39.37 in is outside PowerPoint's sizes, 1 to 56 in",
    ),
    "a PowerPoint slide is at least an inch a side": (
        lambda deck, tmp: tb.Deck("D", format="2x0.5 in").save(tmp / "deck.pptx"),
        tb.InvalidError,
        r"a slide of 2 by 0.5 in is outside PowerPoint's sizes",
    ),
    "a slide's title is text": (lambda deck, tmp: deck.slide(" "), tb.InvalidError, "title is blank"),
    "notes are text": (lambda deck, tmp: deck.slide("T", notes=""), tb.InvalidError, "notes is blank"),
    "a text area takes text": (
        lambda deck, tmp: deck.slide("T", layout="cover", subtitle=3),
        TypeError,
        "area 'subtitle' of layout 'cover' takes Markdown text, not int",
    ),
    "a text area's text is not blank": (
        lambda deck, tmp: deck.slide("T", layout="cover", subtitle=" "),
        tb.InvalidError,
        "subtitle is blank",
    ),
    "a layout names the closest": (
        lambda deck, tmp: deck.slide("T", layout="cvoer"),
        tb.InvalidError,
        "layout 'cvoer' is not one of .*'cover'.*; did you mean 'cover'",
    ),
    "an area names the closest, and lists the layout's": (
        lambda deck, tmp: deck.slide("T", layout="cover", subtitel="x"),
        tb.InvalidError,
        r"layout 'cover' area 'subtitel' is not one of 'subtitle'; did you mean 'subtitle'\?\ncover: ",
    ),
    "an area a slide needs is given": (
        lambda deck, tmp: deck.slide("T", layout="quote-photo", quote="Words."),
        tb.InvalidError,
        "layout 'quote-photo' needs area 'photo': photo: an image",
    ),
    "a slide is one page: no page break": (
        lambda deck, tmp: deck.slide("T", "Words.", tb.page_break()),
        tb.InvalidError,
        "a page break cannot sit on a slide",
    ),
    "items need a body": (
        lambda deck, tmp: deck.slide("T", "Words.", layout="cover"),
        tb.InvalidError,
        "layout 'cover' has no body for items",
    ),
    "the deck fills its facts": (
        lambda deck, tmp: deck.slide("T", layout="cover", author="Me"),
        tb.InvalidError,
        "area 'author' of layout 'cover' is filled by the deck",
    ),
    "an image area takes an image": (
        lambda deck, tmp: deck.slide("T", layout="photo", photo="photo.jpg"),
        TypeError,
        r"area 'photo' of layout 'photo' takes image\(path, alt=...\), not str",
    ),
    "a metrics area takes metrics": (
        lambda deck, tmp: deck.slide("T", layout="numbers", numbers="62 %"),
        TypeError,
        r"area 'numbers' of layout 'numbers' takes metric\(...\) or metrics\(...\), not str",
    ),
    "an item is a block, Markdown or a figure": (
        lambda deck, tmp: deck.slide("T", 42),
        TypeError,
        "expected a block .*not int",
    ),
}


@pytest.mark.parametrize(("call", "error", "message"), ERRORS.values(), ids=ERRORS.keys())
def test_a_mistake_raises_at_once_naming_what_is_allowed(call, error, message, tmp_path):
    with pytest.raises(error, match=message):
        call(tb.Deck("Errors"), tmp_path)


def test_dark_slides_of_a_light_only_kit_fail_naming_the_kit(tmp_path, light_only_kit):
    deck = tb.Deck("Modes", brand=light_only_kit(tmp_path / "kit"))
    deck.slide("One")
    with pytest.raises(tb.InvalidError, match="brand 'Fernhill' has no dark mode"):
        deck.save(tmp_path / "deck.pdf", mode="dark")


def lines(path: Path) -> dict[str, tuple[float, float, float]]:
    """Where each run of text on a one-page PDF reaches, from the page's top edge in points: the top of its capitals,
    its baseline and the bottom of its descenders, by the PDF's own font metrics (`/CapHeight`, `/Descent`)."""
    sheet = PdfReader(path).pages[0]
    found: dict[str, tuple[float, float, float]] = {}

    def visit(text: str, cm: list[float], tm: list[float], font: Any, size: float) -> None:
        if text.strip() and font is not None:
            face = font["/DescendantFonts"][0].get_object() if "/DescendantFonts" in font else font
            metrics = face["/FontDescriptor"]
            scale = size * abs(tm[3] * cm[3]) / 1000
            base = float(sheet.mediabox.height) - (tm[4] * cm[1] + tm[5] * cm[3] + cm[5])
            found.setdefault(
                text.strip(),
                (base - metrics["/CapHeight"] * scale, base, base - metrics["/Descent"] * scale),
            )

    sheet.extract_text(visitor_text=visit)
    return found


@pytest.mark.parametrize(
    "slide",
    [
        pytest.param({"layout": "numbers", "numbers": tb.metric("4,000", "boardings")}, id="numbers, set large"),
        pytest.param({"items": (tb.metrics(tb.metric("4,000", "boardings")),)}, id="a tile"),
    ],
)
def test_a_metrics_label_starts_below_its_values_descenders(tmp_path, slide):
    deck = tb.Deck("Metrics")
    deck.slide("Ridership", *slide.pop("items", ()), **slide)
    assert deck.save(tmp_path / "metrics.pdf") == []
    at = lines(tmp_path / "metrics.pdf")
    (_, _, value_bottom), (label_top, _, _) = at["4,000"], at["boardings"]
    assert label_top > value_bottom, at


def baselines(path: Path) -> dict[str, float]:
    """The baseline of each run of text on a one-page PDF, from the page's top edge in points, as pypdf reads it."""
    sheet = PdfReader(path).pages[0]
    found: dict[str, float] = {}

    def visit(text: str, cm: list[float], tm: list[float], *_: object) -> None:
        if text.strip():
            found.setdefault(text.strip(), float(sheet.mediabox.height) - (tm[4] * cm[1] + tm[5] * cm[3] + cm[5]))

    sheet.extract_text(visitor_text=visit)
    return found


@pytest.mark.parametrize(
    "box",
    [
        pytest.param(tb.card("Rota", "Every librarian\\\nworks one Sunday\\\nin six"), id="card"),
        pytest.param(tb.note("Every librarian\\\nworks one Sunday\\\nin six", title="Rota"), id="note"),
    ],
)
def test_a_boxs_title_stands_further_from_its_text_than_the_texts_lines_from_each_other(tmp_path, box):
    deck = tb.Deck("Boxes")
    deck.slide("Staffing", tb.columns(box, "Text beside."))
    assert deck.save(tmp_path / "boxes.pdf") == []
    at = baselines(tmp_path / "boxes.pdf")
    title, first, second = at["Rota"], at["Every librarian"], at["works one Sunday"]
    assert first - title > second - first, (title, first, second)


@pytest.mark.parametrize("places", [2, 3, 4], ids=["4 nodes", "5 nodes", "6 nodes"])
def test_a_diagram_with_labelled_links_beside_two_points_is_legible(places):
    """A hub with every link labelled, beside two bullets at the figure's share of the width."""
    request = tb.Diagram("Where a Sunday request goes")
    desk = request.add("Help desk", detail="the rota", icon="book-open")
    request.link(request.add("Reader", icon="user"), desk, "asks")
    rooms = (("Shelves", "library"), ("Study rooms", "lamp-desk"), ("Computers", "monitor"), ("Printers", "printer"))
    for place, icon in rooms[:places]:
        request.link(desk, request.add(place, icon=icon), "sends")
    deck = tb.Deck("Requests")
    deck.slide("Every request starts at the desk", request, "- one librarian answers\n- the desk sends readers on")
    assert deck.lint() == []


def three(note: str | None, *, opens: bool) -> tb.Diagram:
    """Three nodes running right, with `note`; the middle one opening a level when `opens`."""
    inner = tb.Diagram("Inside")
    inner.link(inner.add("Reader"), inner.add("Writer"))
    g = tb.Diagram("Chain", flow="right", note=note)
    middle = g.add("Middle", inside=inner if opens else None)
    g.link(g.add("Start"), middle)
    g.link(middle, g.add("End"))
    return g


@pytest.mark.parametrize("note", [None, "A note on it."], ids=["no note", "a note"])
@pytest.mark.parametrize("opens", [False, True], ids=["one level", "a level it opens"])
def test_a_diagrams_caption_sits_just_under_it_on_a_slide(note, opens, tmp_path):
    deck = tb.Deck("Captions")
    deck.slide("A chain", tb.figure(three(note, opens=opens), caption="Under it"))
    deck.save(tmp_path / "deck.pptx")
    [slide] = Presentation(tmp_path / "deck.pptx").slides
    [picture] = [shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]
    [caption] = [shape for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text == "Under it"]
    gap = (caption.top - (picture.top + picture.height)) / 12700  # English Metric Units to points
    brand = tb.Brand.load()
    assert 0 <= gap <= brand.space("cell", "slide") * MM + brand.size("caption", "slide")


def drawn(diagram: tb.Diagram, folder: Path) -> tuple[float, float]:
    """Where `diagram`, alone on a slide with a caption, starts down the saved slide, and how tall it is, in points."""
    deck = tb.Deck("Place")
    deck.slide("A chain", tb.figure(diagram, caption="Under it"))
    deck.save(folder / "deck.pptx")
    [slide] = Presentation(str(folder / "deck.pptx")).slides
    [picture] = [shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]
    return picture.top / 12700, picture.height / 12700  # English Metric Units to points


@pytest.mark.parametrize("note", [None, "A note on it."], ids=["no note", "a note"])
@pytest.mark.parametrize("opens", [False, True], ids=["one level", "a level it opens"])
def test_a_diagram_on_a_slide_sits_where_its_top_level_alone_would(note, opens, tmp_path):
    # a static figure keeps no room for a level only HTML opens, nor for HTML's breadcrumb, toolbar and note
    (tmp_path / "alone").mkdir()
    (tmp_path / "framed").mkdir()
    alone = drawn(three(None, opens=False), tmp_path / "alone")
    assert drawn(three(note, opens=opens), tmp_path / "framed") == pytest.approx(alone, abs=0.5)


BLOT = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="5"/></svg>'
"""A kit's art: a disc, its colour its own."""

UNDER = {
    "faint art over the whole slide, above the kit's limit": ("[0, 0, 1, 1]", 0.04, "", 1),
    "the kit allows art that faint under content": ("[0, 0, 1, 1]", 0.04, "under-content = 0.05\n", 0),
    "art in a corner no content reaches": ("[0.98, 0.97, 0.02, 0.03]", 1.0, "", 0),
}


@pytest.mark.parametrize(("box", "opacity", "limit", "problems"), UNDER.values(), ids=UNDER.keys())
def test_kit_art_under_a_slides_content_is_a_problem_naming_the_layout_the_art_and_the_area(
    box, opacity, limit, problems, tmp_path, light_only_kit
):
    art = f'[art]\n{limit}[[art.slide]]\nasset = "art/blot.svg"\nbox = {box}\nopacity = {opacity}\n'
    deck = tb.Deck("Art", brand=light_only_kit(tmp_path / "kit", art, **{"art/blot.svg": BLOT}))
    deck.slide("Counts", tb.table([{"Bird": "Wren", "Count": 4}]))
    found = [problem for problem in deck.lint() if problem.what == "kit art lies under content"]
    assert [problem.where for problem in found] == ["slide 1 'Counts', area body"] * problems  # not the title: text
    for problem in found:
        assert "art.slide[0]" in problem.why
        assert "layout 'slide'" in problem.why


# --- a running footer: the same text on every slide -------------------------------------------------------------------

NOTICE = "A made-up harbour, not a real business"


def _page_texts(path: Path) -> list[str]:
    return [" ".join((page.extract_text() or "").split()) for page in PdfReader(path).pages]


@pytest.mark.parametrize("layout", [None, "cover", "end"])
def test_a_decks_footer_is_on_every_slide_in_every_layout(layout, tmp_path):
    deck = tb.Deck("Harbour", footer=NOTICE)
    deck.slide("Opening", layout="cover")
    deck.slide("The first point", "A line.")
    deck.slide("Closing", layout="end")
    assert deck.save(tmp_path / "d.pdf") == []
    assert [NOTICE in text for text in _page_texts(tmp_path / "d.pdf")] == [True, True, True]


ADDRESS = (
    "Fernhill Harbour Office · 4 Quay Street, Bristol BS1 4XX · Registered in England no. 01234567 · VAT GB 123 4567 89"
)


@pytest.mark.parametrize(
    "footer", [NOTICE, ADDRESS], ids=["a notice", "a notice with an address, which wraps in the foot"]
)
def test_a_footer_of_normal_length_clears_the_number_and_a_covers_subtitle(footer, tmp_path):
    deck = tb.Deck("Harbour", footer=footer)
    deck.slide("Opening", subtitle="The harbour year in one slide", layout="cover")
    deck.slide("The first point", "A line.")
    deck.slide("Closing", subtitle="Contact us", layout="end")
    assert deck.save(tmp_path / "d.pdf") == []
    assert deck.lint() == []


@pytest.mark.parametrize("layout", ["cover", "end"])
def test_a_footer_keeps_the_kits_logo_clear_under_the_content_of_a_cover_and_an_end_slide(layout, tmp_path, spot):
    """The footer sits centred in the bottom margin like a logo, and the content keeps the kit's logo clearance
    (`logo-clear`, 6 mm in the built-in theme) from the margin's band: the subtitle's baseline is above it."""
    brand = tb.Brand.load()
    mm = 72 / 25.4
    margin, tall = brand.space("margin", "slide") * mm, brand.space("logo", "slide") * mm
    clear = brand.style("slide").logo_clear * mm
    deck = tb.Deck("Harbour", footer=NOTICE)
    deck.slide("Opening", subtitle="Contact us", layout=layout)
    deck.save(tmp_path / "d.pdf")
    _, baseline = spot(tmp_path / "d.pdf", "Contact us")
    assert SLIDE[1] - baseline >= (margin + tall) / 2 + clear


def test_a_footer_too_long_for_the_foot_is_a_problem_naming_each_slide_it_runs_into(tmp_path):
    deck = tb.Deck("Harbour", footer="A notice that goes on and on about the harbour. " * 12)
    deck.slide("Opening", subtitle="The harbour year in one slide", layout="cover")
    deck.slide("The first point", "A line.")
    problems = [str(problem) for problem in deck.lint()]
    assert all("the footer" in problem for problem in problems), problems
    assert any("slide 1 'Opening'" in problem and "area subtitle" in problem for problem in problems), problems
    assert any("slide 2 'The first point'" in problem for problem in problems), problems


def test_a_deck_without_a_footer_shows_none(tmp_path):
    deck = tb.Deck("Harbour")
    deck.slide("The first point", "A line.")
    deck.save(tmp_path / "d.pdf")
    assert NOTICE not in _page_texts(tmp_path / "d.pdf")[0]


def test_a_kits_running_footer_is_every_decks_unless_the_deck_names_its_own(tmp_path, light_only_kit):
    kit = light_only_kit(tmp_path / "kit", f'\n[running]\nfooter = "{NOTICE}"\n')
    for footer, shown in ((None, NOTICE), ("Another line", "Another line")):
        deck = tb.Deck("Harbour", brand=kit, footer=footer)
        deck.slide("The first point", "A line.")
        deck.save(tmp_path / "d.pdf")
        [text] = _page_texts(tmp_path / "d.pdf")
        assert (shown in text, NOTICE in text and shown != NOTICE) == (True, False)


def test_a_footer_is_text(light_only_kit, tmp_path):
    kit = light_only_kit(tmp_path / "kit", "\n[running]\nfooter = 3\n")
    with pytest.raises(tb.BrandError, match=r"running\.footer 3 must be text"):
        tb.Brand.load(kit)
    with pytest.raises(tb.InvalidError, match="footer is blank"):
        tb.Deck("Harbour", footer=" ")


def test_a_display_equation_on_a_slide_is_set_larger_than_the_body_text(tmp_path, size_of):
    deck = tb.Deck("Talk")
    deck.slide("Rate follows a power law", "Body text under the title.", tb.equation("y = 5 x"))
    assert deck.save(tmp_path / "talk.pdf") == []
    # the built-in theme: a slide's body is 22 pt and the type scale steps by 1.25: "heading" is two steps up
    assert size_of(tmp_path / "talk.pdf", "Body text under") == pytest.approx(22, abs=0.1)
    assert size_of(tmp_path / "talk.pdf", "=") == pytest.approx(22 * 1.25**2, abs=0.1)


# --- citations, labels and references ---------------------------------------------------------------------------------


def a_bibliography(folder: Path, count: int = 2) -> Path:
    """A BibLaTeX file of `count` made-up articles, keyed `work1` ... and titled "Study of case 1" ..."""
    entries = [
        f"@article{{work{n}, author = {{Author{n}, Ann}}, title = {{Study of case {n}}}, "
        f"journaltitle = {{J. Cases}}, volume = {{{n}}}, pages = {{1--9}}, date = {{20{n % 20 + 10}}}}}"
        for n in range(1, count + 1)
    ]
    path = folder / "refs.bib"
    path.write_text("\n".join(entries), encoding="utf-8")
    return path


def cited_deck(folder: Path, **more: Any) -> tb.Deck:
    """A deck citing `work2` then `work1`, with two numbered figures and a table, references to them and its sources."""
    deck = tb.Deck("Cases", bibliography=a_bibliography(folder), **more)
    deck.slide("Cases agree", "Case two [@work2] matches case one [@work1].")
    deck.slide("The mesh holds", tb.figure(Recorder(), caption="The mesh", label="fig:mesh"), "See @fig:mesh.")
    deck.slide("Loads rose", tb.table([{"load": "12"}], caption="Loads", label="tbl:loads"), "@tbl:loads shows it.")
    deck.slide("Another view", tb.figure(Recorder(), caption="The beam", label="fig:beam"))
    deck.slide("References", tb.references())
    return deck


def test_a_citation_on_a_slide_is_numbered_as_the_style_numbers_it_in_order_of_first_citation(tmp_path, pdf_text):
    cited_deck(tmp_path).save(tmp_path / "deck.pdf")
    first, *_, last = pdf_text(tmp_path / "deck.pdf", pages=True)
    assert "Case two [1] matches case one [2]." in first
    assert last.index("[1]") < last.index("Study of case 2") < last.index("[2]") < last.index("Study of case 1")


def test_figures_and_tables_are_numbered_across_the_deck_and_references_to_them_say_the_number(tmp_path, pdf_text):
    cited_deck(tmp_path).save(tmp_path / "deck.pdf")
    _, mesh, loads, beam, _ = pdf_text(tmp_path / "deck.pdf", pages=True)
    assert "Figure 1. The mesh" in mesh
    assert "See Fig. 1." in mesh
    assert "Table 1. Loads" in loads
    assert "Table 1 shows it." in loads
    assert "Figure 2. The beam" in beam


def test_a_labelled_equation_on_a_slide_is_numbered_and_referred_to(tmp_path, pdf_text):
    deck = tb.Deck("Creep")
    deck.slide("Norton's law", tb.equation("a^2 + b^2 = c^2", label="eq:norton"), "Law: @eq:norton.")
    deck.save(tmp_path / "deck.pdf")
    text = pdf_text(tmp_path / "deck.pdf")
    assert "Law: Eq. (1)." in text
    assert "(1)" in text.replace("Eq. (1)", "")


def test_the_references_slide_is_titled_by_its_slide_and_lists_each_work_once(tmp_path, pdf_text):
    deck = tb.Deck("Cases", bibliography=a_bibliography(tmp_path))
    deck.slide("Sources", "[@work1] and [@work1].", "[@work1; @work2]")
    deck.slide("References", tb.references())
    deck.save(tmp_path / "deck.pdf")
    last = pdf_text(tmp_path / "deck.pdf", pages=True)[-1]
    assert last.count("References") == 1, "the slide's title is the heading"
    assert last.count("Study of case 1") == last.count("Study of case 2") == 1


def test_a_list_too_long_for_a_slide_runs_over_onto_the_next_with_every_work_once_and_nothing_overflowing(
    tmp_path, pdf_text
):
    deck = tb.Deck("Many", bibliography=a_bibliography(tmp_path, 40))
    deck.slide("Sources", " ".join(f"[@work{n}]" for n in range(1, 41)))
    deck.slide("References", tb.references())
    deck.slide("Questions?", layout="end")
    assert deck.lint() == []
    deck.save(tmp_path / "deck.pdf")
    pages = pdf_text(tmp_path / "deck.pdf", pages=True)
    listed = pages[1:-1]
    assert len(listed) >= 2, "40 works do not fit one slide"
    assert [n for n in range(1, 41) if sum(f"Study of case {n}," in page for page in listed) != 1] == []
    assert "Questions?" in pages[-1]
    assert all("References" in page for page in listed), "each slide of the list is titled as the list"


def test_the_numbers_of_a_long_list_continue_over_its_slides(tmp_path, pdf_text):
    deck = tb.Deck("Many", bibliography=a_bibliography(tmp_path, 40))
    deck.slide("Sources", " ".join(f"[@work{n}]" for n in range(1, 41)))
    deck.slide("References", tb.references())
    deck.save(tmp_path / "deck.pdf")
    text = " ".join(pdf_text(tmp_path / "deck.pdf", pages=True)[1:])
    assert [n for n in range(1, 41) if f"[{n}] A. Author{n}," not in text] == []


def test_an_html_deck_shows_the_numbers_and_the_list(tmp_path):
    cited_deck(tmp_path).save(tmp_path / "deck.html")
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", (tmp_path / "deck.html").read_text(encoding="utf-8")))
    for said in ("Case two [1] matches case one [2].", "Figure 1. The mesh", "See Fig. 1.", "Table 1. Loads"):
        assert said in text
    assert "Study of case 2" in text


def test_a_powerpoint_deck_has_the_numbers_and_the_list_as_text(tmp_path):
    cited_deck(tmp_path).save(tmp_path / "deck.pptx")
    slides = Presentation(tmp_path / "deck.pptx").slides
    said = [
        " ".join(" ".join(shape.text_frame.text.split()) for shape in s.shapes if shape.has_text_frame) for s in slides
    ]
    assert "Case two [1] matches case one [2]." in said[0]
    assert "See Fig. 1." in said[1]
    assert "Study of case 2" in said[-1]


def test_a_citation_style_sets_the_citations_of_a_deck(tmp_path, pdf_text):
    cited_deck(tmp_path, citation_style="apa").save(tmp_path / "deck.pdf")
    first = pdf_text(tmp_path / "deck.pdf", pages=True)[0]
    assert "(Author2, 2012)" in first
    assert "[1]" not in first


def cites(folder: Path, *items: Any, bibliography: bool = True) -> None:
    """Make a deck of one slide holding `items` and lay it out."""
    deck = tb.Deck("d", bibliography=a_bibliography(folder) if bibliography else None)
    deck.slide("T", *items)
    deck.lint()


@pytest.mark.parametrize(
    ("build", "error", "named"),
    [
        pytest.param(
            lambda tmp: cites(tmp, "see [@work1]", bibliography=False),
            tb.CitationError,
            "needs a bibliography",
            id="a citation without a bibliography",
        ),
        pytest.param(
            lambda tmp: cites(tmp, "see [@work9]"), tb.CitationError, "work9", id="a key the bibliography lacks"
        ),
        pytest.param(
            lambda tmp: cites(tmp, "see @fig:nowhere"), tb.InvalidError, "fig:nowhere", id="a label no figure has"
        ),
        pytest.param(
            lambda tmp: cites(tmp, "see @sec:intro"),
            tb.InvalidError,
            "sec:intro",
            id="a section reference: a deck numbers no sections",
        ),
        pytest.param(
            lambda tmp: cites(tmp, tb.references()),
            tb.InvalidError,
            "nothing is cited",
            id="references() with nothing cited",
        ),
        pytest.param(
            lambda tmp: cites(tmp, tb.figure(Recorder(), label="fig:a"), tb.figure(Recorder(), label="fig:a")),
            tb.InvalidError,
            "fig:a",
            id="a label on two figures",
        ),
        pytest.param(
            lambda tmp: cites(tmp, "[@work1]", tb.references(), "more text"),
            tb.InvalidError,
            "references() fills a slide",
            id="references() beside other items",
        ),
        pytest.param(
            lambda tmp: tb.Deck("d", citation_style="apa"),
            tb.InvalidError,
            "without a bibliography",
            id="a style without a bibliography",
        ),
        pytest.param(
            lambda tmp: tb.Deck("d", bibliography=tmp / "none.bib"),
            tb.CitationError,
            "none.bib",
            id="a bibliography that is no file",
        ),
    ],
)
def test_a_mistake_in_citing_or_numbering_a_deck_names_what_is_wrong(build, error, named, tmp_path):
    with pytest.raises(error, match=re.escape(named)):
        build(tmp_path)


def test_an_ordered_list_on_a_slide_keeps_the_number_it_starts_at_in_pdf_and_html(tmp_path, pdf_text):
    deck = tb.Deck("Steps")
    deck.slide("Cast off", "7. fetch the lines\n8. cast off")
    assert deck.save(tmp_path / "steps.pdf", tmp_path / "steps.html") == []
    assert "7. fetch the lines 8. cast off" in pdf_text(tmp_path / "steps.pdf")
    assert '<ol start="7">' in (tmp_path / "steps.html").read_text(encoding="utf-8")
