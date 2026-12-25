"""`tabard.Report` through its public API: the files it writes, the text and fonts a reader finds in them, where
figures are drawn, what `lint` finds, and the errors a caller gets.

Oracles are independent of tabard: pypdf reads the PDFs; A4 is 210 mm wide (ISO 216) and a point 25.4 / 72 mm.
"""

import base64
import hashlib
import re
import statistics
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, cast

import pdfplumber
import pytest
from PIL import Image, ImageChops, ImageStat
from pypdf import PdfReader

import tabard as tb
from tabard import engine
from tabard.problems import BELOW_MINIMUM

MM = 72 / 25.4  # points per millimetre
A4_WIDTH = 210  # mm, ISO 216
A4_HEIGHT = 297  # mm, ISO 216


def fonts_of(path: Path) -> set[str]:
    """The base font names a PDF embeds, on its pages and in the forms they draw, without their subset tags."""
    found = set()

    def walk(resources: Any) -> None:
        resources = resources.get_object() if hasattr(resources, "get_object") else resources
        if not resources:
            return
        for font in resources.get("/Font", {}).values():
            found.add(str(font.get_object()["/BaseFont"]).lstrip("/").split("+")[-1])
        for form in resources.get("/XObject", {}).values():
            walk(form.get_object().get("/Resources"))

    for page in PdfReader(path).pages:
        walk(page.get("/Resources"))
    return found


def every_block() -> tb.Report:
    """A two-page report holding every kind of block, each with its own words."""
    report = tb.Report(
        "Quarterly harbour review", subtitle="Tides and berths", author="Harbour office", date="Q3", title_block="band"
    )
    report.add(
        tb.metrics(tb.metric("412", "vessels", change="+12"), tb.metric("97 %", "berths filled")),
        tb.note("Dredging finished **early** in August.", kind="success", title="Next"),
        "## Berths {#berths}",
        "The *north* quay took `lighters` again; see [berths](#berths) and [the office](https://example.test).",
        tb.table([{"Quay": "North", "Ships": 140}, {"Quay": "South", "Ships": 272}], caption="Ships per quay"),
        tb.columns(tb.card("Keep", "Pilots stay aboard."), tb.card("Change", "Tugs book online.")),
        "- buoys repainted\n- lamps replaced\n\n1. survey\n2. report",
        "> Calm water ahead.",
        "```\nberth = 7\n```",
        "---",
        "Paragraph " * 280,
    )
    return report


WORDS = [
    "Quarterly",
    "harbour",
    "review",
    "Tides",
    "and",
    "berths",
    "Harbour",
    "office",
    "Q3",
    "412",
    "vessels",
    "+12",
    "97",
    "%",
    "berths",
    "filled",
    "Dredging",
    "finished",
    "early",
    "in",
    "August.",
    "Next",
    "Berths",
    "north",
    "quay",
    "took",
    "lighters",
    "again;",
    "the",
    "office",
    "Quay",
    "Ships",
    "North",
    "140",
    "South",
    "272",
    "Ships",
    "per",
    "quay",
    "Keep",
    "Pilots",
    "stay",
    "aboard.",
    "Change",
    "Tugs",
    "book",
    "online.",
    "buoys",
    "repainted",
    "lamps",
    "replaced",
    "survey",
    "report",
    "Calm",
    "water",
    "ahead.",
    "berth",
    "=",
    "7",
]


@pytest.fixture(scope="module")
def saved(tmp_path_factory) -> Path:
    """The every-block report saved as a light PDF."""
    path = tmp_path_factory.mktemp("saved") / "report.pdf"
    assert every_block().save(path) == []
    return path


def test_every_word_of_every_block_reaches_the_pdf(saved, pdf_text):
    found = set(pdf_text(saved).split())
    assert [word for word in WORDS if word not in found] == []


def test_the_same_report_gives_the_same_pdf_bytes(saved, tmp_path):
    every_block().save(tmp_path / "again.pdf")
    assert (
        hashlib.sha256((tmp_path / "again.pdf").read_bytes()).hexdigest()
        == hashlib.sha256(saved.read_bytes()).hexdigest()
    )


def test_the_pdf_embeds_only_the_brands_fonts(saved):
    brand = tb.Brand.load()
    families = {brand.font(role).family.replace(" ", "") for role in ("heading", "body", "mono")}
    fonts = fonts_of(saved)
    assert fonts, "the PDF embeds no font"
    assert {font for font in fonts if not font.startswith(tuple(families))} == set()


def test_light_and_dark_give_the_same_pages_and_text(saved, tmp_path, pdf_text):
    every_block().save(tmp_path / "dark.pdf", mode="dark")
    assert len(PdfReader(tmp_path / "dark.pdf").pages) == len(PdfReader(saved).pages) == 2
    assert pdf_text(tmp_path / "dark.pdf") == pdf_text(saved)


@pytest.mark.parametrize("suffix", [".png", ".svg"])
def test_png_and_svg_write_one_numbered_file_per_page(suffix, tmp_path):
    every_block().save(tmp_path / "out" / f"pages{suffix}")
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == [f"pages-{n}{suffix}" for n in (1, 2)]


@pytest.mark.parametrize(("ppi", "pixels"), [(72, 595), (300, 2480)], ids=["72 ppi", "300 ppi"])
def test_a_png_page_has_the_resolution_asked_for(ppi, pixels, tmp_path):
    """An A4 page is 210 mm, 595.3 points, wide: as many pixels at 72 ppi, 2480 at 300 (the print standard)."""
    tb.Report("Sharp").save(tmp_path / "page.png", ppi=ppi)
    header = (tmp_path / "page-1.png").read_bytes()[:24]
    assert int.from_bytes(header[16:20], "big") == pytest.approx(pixels, abs=1)  # IHDR width (PNG, ISO/IEC 15948)


# --- user text is never Typst code ------------------------------------------------------------------------------------

HOSTILE = '#read("x") $5 $1 Vec<u8> <a> ] [b] #set text(red) @cite'
PLACES = {
    "a title": lambda text: (tb.Report(text), []),
    "a subtitle and an author": lambda text: (tb.Report("T", subtitle=text, author=text), []),
    "a paragraph": lambda text: (tb.Report("T"), [text]),
    "a table cell and caption": lambda text: (tb.Report("T"), [tb.table([[text]], columns=["c"], caption=text)]),
    "a metric": lambda text: (tb.Report("T"), [tb.metrics(tb.metric(text, text, change=text))]),
    "a note and a card title": lambda text: (tb.Report("T"), [tb.note("n", title=text), tb.card(text, "c")]),
}


@pytest.mark.parametrize("place", PLACES.values(), ids=PLACES.keys())
def test_user_text_is_set_as_it_was_written(place, tmp_path, pdf_text):
    report, items = place(HOSTILE)
    report.add(*items)
    assert report.save(tmp_path / "r.pdf") == []
    assert HOSTILE in pdf_text(tmp_path / "r.pdf")


# --- where things are drawn -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("plain", [True, False])
def test_a_byline_too_long_for_its_line_wraps_inside_the_margins(plain, tmp_path, spot):
    # a cover's author and date ran off the paper's right edge: they were set side by side, never broken
    author = "Harbour Office of Strategic Infrastructure Planning and Coastal Operations, Northern Division"
    report = tb.Report("Byline", author=author, date="Thursday 4 December 2026", plain=plain)
    report.add("Words.")
    report.save(tmp_path / "r.pdf")
    (x, y), (date_x, date_y) = spot(tmp_path / "r.pdf", "Harbour Office"), spot(tmp_path / "r.pdf", "Thursday")
    assert (date_x, date_y > y) == (pytest.approx(x), True), "the date starts the next line, at the block's start"


def test_a_hard_line_break_starts_a_line_under_the_one_before(tmp_path, spot):
    report = tb.Report("Breaks", title_block="band")
    report.add("Harbour Ltd  \n12 Dock Road")
    report.save(tmp_path / "r.pdf")
    (x, y), (under_x, under_y) = spot(tmp_path / "r.pdf", "Harbour Ltd"), spot(tmp_path / "r.pdf", "12 Dock Road")
    assert (under_x, under_y > y) == (pytest.approx(x), True)


class Recorder:
    """A figure that draws an empty box as wide as it is asked, and keeps each width it was asked for."""

    def __init__(self, problems: tuple[tb.Problem, ...] = ()) -> None:
        self.widths: list[float] = []
        self.problems = problems

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        self.widths.append(width_pt)
        return tb.Drawing(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="20pt"/>', self.problems
        )


def test_a_figure_is_drawn_as_wide_as_its_place():
    brand = tb.Brand.load()
    full = (A4_WIDTH - 2 * brand.space("margin", "page")) * MM
    half = (full - brand.space("gap", "page") * MM) / 2
    alone, left, right = Recorder(), Recorder(), Recorder()
    report = tb.Report("Figures")
    report.add(tb.figure(alone), tb.columns(left, right))
    assert report.lint() == []
    assert alone.widths == pytest.approx([full])
    assert left.widths == right.widths == pytest.approx([half])


class Tall:
    """A figure that draws an empty box as wide as it is asked and `height` points tall."""

    def __init__(self, height: float) -> None:
        self.height = height

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        return tb.Drawing(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="{self.height}pt"/>')


def test_on_a_page_text_beside_a_figure_starts_at_the_top_of_its_row(tmp_path, baseline):
    places = []
    for height in (20, 300):
        report = tb.Report("Rows", brand=tb.Brand.load().replace({"page": {"title": "plain"}}))  # words on page 1
        report.add(tb.columns(Tall(height), "Beside words."))
        report.save(tmp_path / f"{height}.pdf")
        places.append(baseline(tmp_path / f"{height}.pdf", "Beside"))
    assert places[0] == pytest.approx(places[1], abs=0.01)


def test_a_figures_own_problems_name_its_page_and_caption():
    report = tb.Report("Figures", title_block="band")
    report.add(
        "Words " * 640, tb.figure(Recorder((tb.Problem("text too small", "node 'db'", "6 pt"),)), caption="Flow")
    )
    assert [str(problem) for problem in report.lint()] == ["page 2, figure 'Flow', node 'db': text too small (6 pt)"]


class Fixed:
    """A figure that ignores the width it is asked for."""

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        return tb.Drawing('<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="20pt"/>')


def test_a_figure_drawn_for_another_width_is_a_problem():
    report = tb.Report("Figures", title_block="band")
    report.add(tb.figure(Fixed()))
    [problem] = report.lint()
    assert (problem.what, problem.where) == ("figure drawn for another width", "page 1, figure 1")
    assert problem.why.startswith("drawn 100 pt wide for a")


@pytest.mark.parametrize(
    ("size", "problems"),
    [pytest.param(12, 0, id="readable text in an image"), pytest.param(4, 1, id="text scaled below the minimum")],
)
def test_text_in_an_svg_image_below_the_minimum_is_a_problem(size, problems, tmp_path):
    # the image is 1000 user units wide and drawn about 470 pt wide: its text shrinks to about 0.47 of its size
    svg = tmp_path / "chart.svg"
    svg.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 100"><text font-size="{size * 2}">a</text></svg>',
        encoding="utf-8",
    )
    report = tb.Report("Images", title_block="band")
    report.add(tb.image(svg, alt="A chart", caption="Chart"))
    found = report.lint()
    assert len(found) == problems
    assert all(problem.where == "page 1, image 'Chart'" for problem in found)


@pytest.mark.parametrize(
    ("body", "problems"),
    [
        pytest.param('<text style="font-size:8px">a</text>', 1, id="style attribute"),
        pytest.param("<style>text{font-size:8px}</style><text>a</text>", 1, id="rule by element"),
        pytest.param("<style>.small{font-size:8px}</style><text class='small'>a</text>", 1, id="rule by class"),
        pytest.param("<style>#note{font-size:8px}</style><text id='note'>a</text>", 1, id="rule by id"),
        pytest.param("<style>g > text{font-size:8px}</style><g><text>a</text></g>", 1, id="rule by child"),
        pytest.param('<g font-size="8"><text>a</text></g>', 1, id="inherited from a group's attribute"),
        pytest.param('<g style="font-size:8px"><g><text>a</text></g></g>', 1, id="inherited from a group's style"),
        pytest.param(
            '<text font-size="40"><tspan font-size="8">a</tspan></text>', 1, id="a span smaller than its text"
        ),
        pytest.param('<g transform="scale(0.5)"><text font-size="16">a</text></g>', 1, id="a group's scale shrinks it"),
        pytest.param('<text style="font:8px serif">a</text>', 1, id="the font shorthand"),
        pytest.param('<text font-size="40" style="font-size:8px">a</text>', 1, id="style beats the attribute"),
        pytest.param(
            '<style>text{font-size:8px}</style><text font-size="40">a</text>', 1, id="a rule beats the attribute"
        ),
        pytest.param("<text>a</text>", 1, id="no size: the renderer's 12 units"),
        pytest.param('<text font-size="24">a</text>', 0, id="an attribute that reads"),
        pytest.param('<text style="font-size:24px">a</text>', 0, id="a style that reads"),
        pytest.param("<style>text{font-size:24px}</style><text>a</text>", 0, id="a rule that reads"),
        pytest.param('<g font-size="24"><text>a</text></g>', 0, id="a group's size that reads"),
        pytest.param('<g transform="scale(2)"><text font-size="12">a</text></g>', 0, id="a group's scale grows it"),
        pytest.param('<g font-size="8"><text font-size="24">a</text></g>', 0, id="its own size beats the group's"),
        pytest.param('<g font-size="8"><rect width="9" height="9"/></g><text font-size="24">a</text>', 0, id="no text"),
    ],
)
def test_the_size_svg_text_is_drawn_at_decides_whether_it_is_a_problem(body, problems, tmp_path):
    """The image is 1000 user units wide and drawn about 470 pt wide: a text 8 units tall is 3.8 pt, one of 24 is 11 pt,
    the brand's minimum is 7.5 pt."""
    svg = tmp_path / "chart.svg"
    svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 100">{body}</svg>', encoding="utf-8")
    report = tb.Report("Images", title_block="band")
    report.add(tb.image(svg, alt="A chart", caption="Chart"))
    assert len(report.lint()) == problems


@pytest.mark.parametrize(
    ("value", "problems"),
    [
        pytest.param("4,000", [], id="a value that fits its tile is no problem"),
        pytest.param(
            "1,234,567,890",
            [("a number is wider than its tile", "page 1, metrics 1")],
            id="a value too wide for its tile, which would wrap, is one",
        ),
    ],
)
def test_a_metric_value_wider_than_its_tile_is_a_problem_naming_it(value, problems):
    report = tb.Report("Metrics", title_block="band")
    report.add(tb.metrics(*(tb.metric(v, "a label") for v in (value, "12", "34", "56"))))
    found = report.lint()
    assert [(problem.what, problem.where) for problem in found] == problems
    assert all(re.fullmatch(rf"'{value}' needs \d+ pt, has \d+ pt", problem.why) for problem in found)


# --- tables -----------------------------------------------------------------------------------------------------------


def rows_per_page(path: Path, rows: int) -> list[int]:
    """How many rows of `a_table(rows)` each page of a PDF holds, pages without any left out."""
    pages = [page.extract_text() for page in PdfReader(path).pages]
    counts = [sum(f"Row {n:03}" in page for n in range(rows)) for page in pages]
    return [count for count in counts if count]


def a_table(rows: int) -> Any:
    """A table of `rows` rows, each named in its first cell."""
    return tb.table([[f"Row {n:03}", "a cell"] for n in range(rows)], columns=["Name", "Value"], caption="Rows")


def test_a_tables_caption_is_over_it_and_a_figures_under_it_in_pdf_and_word(tmp_path):
    report = tb.Report("Captions", title_block="plain")
    report.add("Intro.", a_table(3), tb.figure(Recorder(), caption="FIGCAP"))
    report.save(tmp_path / "c.pdf", tmp_path / "c.docx")
    ys = {
        key: next(y for text, _, y in line_starts(tmp_path / "c.pdf") if key in text)
        for key in ("Rows", "Name", "Row 002")
    }
    assert ys["Rows"] < ys["Name"] < ys["Row 002"]  # the caption, then the header, then the rows
    figure = next(y for text, _, y in line_starts(tmp_path / "c.pdf") if "FIGCAP" in text)
    assert figure > ys["Row 002"]
    with zipfile.ZipFile(tmp_path / "c.docx") as package:
        word = re.sub(r"<[^>]+>", " ", package.read("word/document.xml").decode("utf-8"))
    assert word.index("Rows") < word.index("Name") < word.index("Row 002") < word.index("FIGCAP")


@pytest.mark.parametrize("rows", [3, 30, 60])
def test_a_tables_caption_stays_with_its_first_rows_when_the_table_splits(rows, tmp_path):
    for filler in range(20, 44):  # brings the table's start down the page past where it fits whole
        report = tb.Report("Captions")
        report.add(*(f"Line {n} of the text before the table." for n in range(filler)), a_table(rows))
        report.save(tmp_path / "c.pdf")
        pages = [page.extract_text() for page in PdfReader(tmp_path / "c.pdf").pages]
        caption = next(n for n, page in enumerate(pages) if "Rows" in page)
        assert "Row 000" in pages[caption], (filler, "the caption is on a page of its own")


def test_a_short_table_after_most_of_a_page_moves_whole_to_the_next(tmp_path):
    for filler in range(30, 46):  # brings the table's start down the page past where four rows still fit
        report = tb.Report("Short")
        report.add(*(f"Line {n} of the text before the table." for n in range(filler)), a_table(4))
        report.save(tmp_path / "short.pdf")
        assert rows_per_page(tmp_path / "short.pdf", 4) == [4], filler


MEASURES = [
    [
        "Lead time, claimed → landed",
        "S: median 2.4 h. M: 15, 33, 45, 53 h",
        "Ready to landed median: 13.7 h. One ticket's 53 h include a session that built another",
    ],
    [
        "Lead tokens, 9 to 12 Dec (all lead activity)",
        "Lead 232 M over 15 tickets; setup lead 93 M over 4",
        "About 15 M per ticket (1.5× a worker's median); 23 M per setup ticket (10× its workers)",
    ],
    [
        "Clean runs (no return, stall or park)",
        "13 of 19 (68 %)",
        "26 of 29 stalls were one ticket, restarted every 30 minutes",
    ],
    ["Fix share", "12 of 19 (8 bug, 4 incident)", "Most of the week's capacity went into fixes"],
    [
        "Change failure rate",
        "1 clear, 2 likely, of 19",
        "One relay change broke the VM tests. Likely: a flaky timing test, a dependency bump. Bugs surface later",
    ],
    ["Setup incidents filed", "33", "Against 23 landings"],
    [
        "Gate first-pass yield",
        "4 of 7 live worktrees",
        "2 of 9 red runs turned green at the same commit: flaky or environment",
    ],
]
"""The original case: a short table, a third of a page, that moved whole to the next page and left its room empty."""


@pytest.mark.parametrize(
    "lead",
    [
        pytest.param((), id="after a paragraph"),
        pytest.param(("## Week-1 numbers",), id="under its heading"),
        pytest.param(
            ("## Week-1 numbers\n\nW50 had 23 landings of 19 tickets.",), id="under its heading and a lead-in"
        ),
    ],
)
def test_a_table_that_would_leave_much_of_its_page_empty_splits_instead(lead, tmp_path, spot):
    margin = tb.Brand.load().space("margin", "page")
    foot, body = (A4_HEIGHT - margin) * MM, (A4_HEIGHT - 2 * margin) * MM
    split = []
    for filler in range(10, 45):  # brings the table's start down the page, past where it fits whole
        report = tb.Report("Week")
        lines = [f"Line {n} of the text before the table." for n in range(filler)]
        report.add(*lines, *lead, tb.table(MEASURES, columns=["Measure", "Value", "Note"]))
        report.save(tmp_path / "week.pdf")
        pages = [page.extract_text() for page in PdfReader(tmp_path / "week.pdf").pages]
        start = next(n for n, page in enumerate(pages) if "Lead time" in page)
        end = next(n for n, page in enumerate(pages) if "Gate first-pass" in page)
        before = [line for line in lines if start > 0 and line in pages[start - 1]]
        if before:  # the table moved whole: what it left empty above the foot is at most a quarter of the page,
            # within one line's step (the layout measures from where the next block would start, not a baseline)
            last, above = (spot(tmp_path / "week.pdf", line, start - 1)[1] for line in (before[-1], before[-2]))
            room = foot - last
            assert room <= body / 4 + (last - above), (filler, f"{room:.0f} of {body:.0f} pt left empty")
        split.append(start != end)
    assert any(split), "the table did split"


def test_a_short_code_block_after_most_of_a_page_moves_whole_to_the_next(tmp_path):
    code = "```\n" + "\n".join(f"step_{n:02}()" for n in range(8)) + "\n```"
    for filler in range(26, 46):  # brings the block's start down the page past where its eight lines still fit
        report = tb.Report("Code")
        report.add(*(f"Line {n} of the text before the code." for n in range(filler)), code)
        report.save(tmp_path / "code.pdf")
        pages = [page.extract_text() for page in PdfReader(tmp_path / "code.pdf").pages]
        assert [page for page in pages if "step_" in page] == [pages[-1]], filler
        assert all(f"step_{n:02}" in pages[-1] for n in range(8)), filler


def test_a_heading_a_picture_and_its_caption_stay_on_one_page(tmp_path):
    picture = tmp_path / "box.svg"
    picture.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300"><rect width="400" height="300"/></svg>',
        encoding="utf-8",
    )
    for filler in range(8, 20):  # brings the heading down the page past where the picture still fits under it
        report = tb.Report("Pictures")
        report.add(*(f"Line {n} of the text before." for n in range(filler)), "## Where it goes")
        report.add(tb.image(picture, alt="A box", caption="The picture's caption"))
        report.save(tmp_path / "picture.pdf")
        pages = [page.extract_text() for page in PdfReader(tmp_path / "picture.pdf").pages]
        heading, caption = (
            next(n for n, page in enumerate(pages) if words in page) for words in ("Where", "picture's")
        )
        assert heading == caption, filler


INK = "#2E8B57"  # what an `Elastic` figure is filled with: a colour no theme puts on a page


class Elastic:
    """A figure `tall` points tall (200) that fills any height it is asked for with `INK`, and names the height it was
    drawn at in a problem. `scales`: its text shrinks with it, so drawn shorter it says its text falls below the
    minimum."""

    def __init__(self, *, scales: bool = False, tall: float = 200) -> None:
        self.scales = scales
        self.tall = tall

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        height = self.tall if height_pt is None else height_pt
        problems = [tb.Problem("drawn", "its height", f"{height}")]
        if self.scales and height < self.tall:
            problems.append(tb.Problem(BELOW_MINIMUM, "a label", "5 pt"))
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="{height}pt">'
            f'<rect width="100%" height="100%" fill="{INK}"/></svg>'
        )
        return tb.Drawing(svg, tuple(problems))


def drawn_after_lines(lines: int, figure: Elastic, brand: tb.Brand | None = None) -> tuple[int, float]:
    """The page `figure` lands on after `lines` lines of text, and the height it is drawn at there."""
    report = tb.Report("Figures", brand=brand)
    report.add(*(f"Line {n} of the text before the figure." for n in range(lines)), tb.figure(figure, caption="Chart"))
    [problem] = [problem for problem in report.lint() if problem.what == "drawn"]
    return int(problem.where.split(",")[0].removeprefix("page ")), float(problem.why)


def test_a_figure_that_almost_fits_at_the_foot_of_a_page_is_drawn_in_the_room_left():
    landed = [drawn_after_lines(lines, Elastic()) for lines in range(10, 40)]
    first = min(page for page, _ in landed)  # the text's first page (after a cover, if the theme has one)
    assert all(height <= 200 for _, height in landed)
    assert any(page == first and height < 200 for page, height in landed), "a figure was drawn shorter to stay"
    assert any(page == first + 1 and height == 200 for page, height in landed), "a figure moved whole"


def test_a_lower_page_share_keeps_more_figures_drawn_shorter_at_the_foot_of_a_page():
    kept = []
    for share in (1, 0.8, 0.5):  # 1: a figure is never drawn shorter, as the room it needs is all of its height
        brand = tb.Brand.load().replace({"page": {"figure-shrink": share}})
        landed = [drawn_after_lines(lines, Elastic(), brand) for lines in range(10, 40)]
        kept.append(sum(height < 200 for _, height in landed))
    assert kept[0] == 0
    assert kept[0] < kept[1] < kept[2], kept


def test_a_figure_whose_text_would_fall_below_the_minimum_moves_whole_instead():
    for lines in range(10, 40):
        page, height = drawn_after_lines(lines, Elastic(scales=True))
        assert height == 200, (lines, page)


def landed_and_gaps(lines: int, brand: tb.Brand) -> tuple[int, list[str]]:
    """The page a figure 400 pt tall that cannot be drawn shorter lands on after `lines` lines of text, and where the
    report says part of a page was left empty."""
    report = tb.Report("Figures", brand=brand)
    report.add(
        *(f"Line {n} of the text before the figure." for n in range(lines)),
        tb.figure(Elastic(scales=True, tall=400), caption="Chart"),
    )
    problems = report.lint()
    [drawn] = [problem for problem in problems if problem.what == "drawn"]
    page = int(drawn.where.split(",")[0].removeprefix("page "))
    return page, [problem.where for problem in problems if problem.what == "part of a page left empty"]


def test_a_figure_that_moves_whole_and_leaves_much_of_its_page_empty_says_so():
    """The original case: a figure after a short key moved whole to the next page and left half of page 1 empty,
    unwarned. A figure that moves whole and leaves more than `[page] empty` of the page it left says so there."""
    said, moved = {}, {}
    for empty in (0, 0.25, 1):
        brand = tb.Brand.load().replace({"page": {"empty": empty}})
        landed = {lines: landed_and_gaps(lines, brand) for lines in range(5, 40, 2)}  # the text on one page
        first = min(page for page, _ in landed.values())
        assert all(gaps in ([], [f"page {page - 1}, figure 'Chart'"]) for page, gaps in landed.values())
        moved[empty] = [lines for lines, (page, _) in landed.items() if page > first]
        said[empty] = [lines for lines, (_, gaps) in landed.items() if gaps]
    assert said[0] == moved[0]
    assert said[1] == []
    assert 0 < len(said[0.25]) < len(moved[0.25]), said  # the larger rooms, left when the figure first moves
    assert said[0.25] == moved[0.25][: len(said[0.25])]


def test_the_empty_part_of_a_page_says_how_to_be_rid_of_it():
    """The original case: the problem said what happened and gave no way out, so a build that made problems fatal
    could not be mended by reading it."""
    brand = tb.Brand.load().replace({"page": {"empty": 0}})
    for lines in range(5, 40, 2):
        report = tb.Report("Figures", brand=brand)
        report.add(
            *(f"Line {n} of the text before the figure." for n in range(lines)),
            tb.figure(Elastic(scales=True, tall=400), caption="Chart"),
        )
        gaps = [problem for problem in report.lint() if problem.what == "part of a page left empty"]
        if gaps:
            break
    [gap] = gaps
    assert "move the figure later in the text (after the next paragraph)" in gap.why
    assert "make it shorter" in gap.why
    assert "[page] empty" in gap.why


AFTER = "Closing words after the figure."


def pages_of_figure_and_after(
    tmp_path: Path, pdf_text, lines: int, place: Literal["here", "auto", "top", "bottom"]
) -> tuple[int, int, int]:
    """The pages of the text's first line, of a 400 pt figure that cannot be drawn shorter and of the text written
    after it, when `lines` lines of text come before the figure."""
    report = tb.Report("Figures", title_block="plain")
    report.add(
        *(f"Line {n} of the text before the figure." for n in range(lines)),
        tb.figure(Elastic(scales=True, tall=400), caption="Chart", place=place),
        AFTER,
    )
    problems = report.save(tmp_path / "r.pdf")
    [drawn] = [problem for problem in problems if problem.what == "drawn"]
    figure_page = int(drawn.where.split(",")[0].removeprefix("page "))
    texts = pdf_text(tmp_path / "r.pdf", pages=True)
    [first] = [n for n, text in enumerate(texts, start=1) if "Line 0 of" in text]
    [after] = [n for n, text in enumerate(texts, start=1) if AFTER in text]
    return first, figure_page, after


@pytest.mark.parametrize("place", ["auto", "top", "bottom"])
def test_text_after_a_floated_figure_fills_the_page_the_figure_missed(place, tmp_path, pdf_text):
    """In one column a figure that does not fit moves to the next page; placed as a float it does too, and the text
    after it flows up into the room it left."""
    for lines in range(5, 40, 2):
        first, figure_page, after_page = pages_of_figure_and_after(tmp_path, pdf_text, lines, "here")
        if figure_page > first:  # the figure moved whole to the next page and the text after it followed
            assert after_page == figure_page
            break
    else:
        pytest.fail("no length of text made the figure miss the foot of its page")
    assert pages_of_figure_and_after(tmp_path, pdf_text, lines, place) == (first, first + 1, first), (place, lines)


def test_a_floated_figure_taller_than_its_page_is_a_problem_naming_it_and_the_way_out():
    report = tb.Report("Figures", title_block="plain")
    report.add("A line before the figure.", tb.figure(Elastic(tall=2000), caption="Chart", place="top"))
    [found] = [problem for problem in report.lint() if problem.what == "float taller than a page"]
    assert "figure 'Chart'" in found.where
    assert "leave out `place`" in found.why


@pytest.mark.parametrize("wide", [False, True])
@pytest.mark.parametrize("columns", [1, 2])
@pytest.mark.parametrize("place", ["top", "bottom"])
def test_a_figure_floats_at_the_edge_it_names(place, columns, wide, tmp_path, pdf_text):
    """On a page of text, the figure's caption reads before the text for `top` and after it for `bottom`: in one
    column, in a column, and across the columns (`wide`)."""
    report = tb.Report("Paper", title_block="plain", columns=columns)
    report.add("Before. " * 5, tb.figure(Elastic(tall=100), caption="Across", wide=wide, place=place), "After. " * 5)
    report.save(tmp_path / "r.pdf")
    words = pdf_text(tmp_path / "r.pdf").split()
    if place == "top":
        assert words.index("Across") < words.index("Before.")
    else:
        assert words.index("Across") > words.index("After.")


def test_a_figure_is_placed_here_unless_it_says_otherwise():
    assert tb.figure(Elastic(), caption="Chart").place == "here"


def test_a_figure_placed_nowhere_known_is_refused():
    with pytest.raises(tb.InvalidError, match=r"place.*'sideways'"):
        tb.figure(Elastic(), place="sideways")  # type: ignore[arg-type]  # a caller's wrong word, at runtime


def picture(folder: Path, *, text: float | None = None, tall: int = 300) -> Path:
    """An SVG filled with `INK`, 400 units wide and `tall` high, with a word set `text` units tall when given."""
    word = "" if text is None else f'<text x="10" y="150" font-size="{text}" fill="#fff">Quay</text>'
    path = folder / "picture.svg"
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 {tall}" width="400" height="{tall}">'
        f'<rect width="400" height="{tall}" fill="{INK}"/>{word}</svg>',
        encoding="utf-8",
    )
    return path


def image_after_lines(
    lines: int, folder: Path, brand: tb.Brand, *, text: float | None = None, tall: int = 300, markers: bool = False
) -> tuple[int, float, float, list[str]]:
    """The page the image lands on after `lines` lines of text, its width and height there in millimetres, and where
    the report says part of a page was left empty."""
    report = tb.Report("Images", brand=brand)
    report.add(
        *(f"Line {n} of the text before the image." for n in range(lines)),
        tb.image(
            picture(folder, text=text, tall=tall),
            alt="A picture",
            caption="Chart",
            markers=[tb.marker(x=0.5, y=0.5, label="1", note="The middle")] if markers else [],
        ),
    )
    problems = report.save(folder / "r.png", ppi=PPI)
    boxes = {}
    for page in sorted(folder.glob("r-*.png")):
        with Image.open(page) as drawn:
            solid = Image.new("RGB", drawn.size, tuple(int(INK[n : n + 2], 16) for n in (1, 3, 5)))
            found = ImageChops.difference(drawn.convert("RGB"), solid).convert("L").point(lambda v: 255 if v < 3 else 0)
            if (box := found.getbbox()) is not None:
                boxes[int(page.stem.split("-")[1])] = box
    [(number, (left, top, right, bottom))] = boxes.items()
    gaps = [problem.where for problem in problems if problem.what == "part of a page left empty"]
    return number, (right - left) / PPI * 25.4, (bottom - top) / PPI * 25.4, gaps


def test_an_image_that_almost_fits_at_the_foot_of_a_page_is_drawn_smaller_in_the_room_left(tmp_path):
    landed = [image_after_lines(lines, tmp_path, tb.Brand.load())[:3] for lines in range(5, 45)]
    first = min(page for page, _, _ in landed)  # the text's first page (after a cover, if the theme has one)
    whole = max(width for _, width, _ in landed)
    assert all(height == pytest.approx(width * 3 / 4, abs=0.4) for _, width, height in landed), "its shape is kept"
    assert any(page == first and width < whole - 1 for page, width, _ in landed), "an image was drawn smaller to stay"
    assert any(page == first + 1 and width == pytest.approx(whole, abs=0.4) for page, width, _ in landed)


def test_an_image_with_markers_at_the_foot_of_a_page_is_drawn_smaller_in_the_room_left(tmp_path):
    """Its markers are drawn again with the picture, so they keep their size in points and the legend stays under it."""
    landed = [image_after_lines(lines, tmp_path, tb.Brand.load(), markers=True)[:3] for lines in range(5, 45)]
    first = min(page for page, _, _ in landed)
    whole = max(width for _, width, _ in landed)
    assert all(height == pytest.approx(width * 3 / 4, abs=0.4) for _, width, height in landed), "its shape is kept"
    assert any(page == first and width < whole - 1 for page, width, _ in landed), "an image was drawn smaller to stay"


def test_an_image_whose_text_would_fall_below_the_minimum_moves_whole_instead(tmp_path):
    """A word 6.5 units tall in a 400-unit picture is 7.6 pt across the text of an A4 page, above the 7.5 pt minimum,
    and below it once the picture is 2 % smaller."""
    brand = tb.Brand.load().replace({"page": {"empty": 0}})
    landed = [image_after_lines(lines, tmp_path, brand, text=6.5) for lines in range(5, 45)]
    first = min(page for page, *_ in landed)
    whole = max(width for _, width, *_ in landed)
    assert all(width == pytest.approx(whole, abs=0.4) for _, width, *_ in landed)
    moved = [gaps for page, _, _, gaps in landed if page > first]
    assert moved
    assert any(gaps == [f"page {first}, image 'Chart'"] for gaps in moved), "the empty page is said"


def test_an_image_taller_than_its_page_is_drawn_whole_on_one_page(tmp_path):
    _page, width, height, _ = image_after_lines(1, tmp_path, tb.Brand.load(), tall=2000)  # five times as tall as wide
    assert height == pytest.approx(width * 5, abs=1)  # its shape is kept: all of it shows, no page margin cuts it
    assert height < A4_HEIGHT


@pytest.mark.parametrize("scales", [False, True], ids=["reads shorter", "too small shorter"])
def test_a_figure_taller_than_its_page_is_drawn_whole_on_one_page(scales, tmp_path, painted):
    report = tb.Report("Figures")
    report.add("A line before the figure.", tb.figure(Elastic(scales=scales, tall=2000), caption="Chart"))
    problems = report.save(tmp_path / "r.png", ppi=PPI)
    [drawn] = [problem for problem in problems if problem.what == "drawn"]
    page = int(drawn.where.split(",")[0].removeprefix("page "))
    _, top, _, bottom = painted(tmp_path / f"r-{page}.png", PPI, INK)
    assert bottom - top == pytest.approx(float(drawn.why) / MM, abs=0.4)  # all of it shows: no page margin cuts it
    small = [problem for problem in problems if problem.what == BELOW_MINIMUM]
    assert [problem.where.split(", ")[1] for problem in small] == (["figure 'Chart'"] if scales else [])


def test_a_heading_moves_with_the_figure_under_it(tmp_path):
    seen = set()
    for lines in range(10, 40):  # brings the heading down the page past where the figure still fits under it
        report = tb.Report("Figures")
        report.add(*(f"Line {n} of the text before." for n in range(lines)), "## Where it goes")
        report.add(tb.figure(Elastic(scales=True), caption="The figure's caption"))
        report.save(tmp_path / "figure.pdf")
        pages = [page.extract_text() for page in PdfReader(tmp_path / "figure.pdf").pages]
        heading, caption = (next(n for n, page in enumerate(pages) if words in page) for words in ("Where", "figure's"))
        assert heading == caption, lines
        seen.add(heading)
    assert len(seen) == 2, "the heading and its figure moved to the next page"


FOLLOWERS: dict[str, Callable[[], Any]] = {
    "a figure": lambda: tb.figure(Elastic(scales=True), caption="The follower's caption"),
    "a table": lambda: tb.table(
        [{"Bird": f"The follower's wren {n}", "Count": n} for n in range(12)], caption="The follower's caption"
    ),
    "a list after a colon": lambda: "\n".join(f"- The follower's item {n}" for n in range(12)),
}


@pytest.mark.parametrize("follower", FOLLOWERS.values(), ids=FOLLOWERS.keys())
def test_the_paragraph_leading_into_what_follows_moves_with_it(follower, tmp_path):
    seen = set()
    for lines in range(10, 40):  # brings the lead-in down the page past where what follows still fits under it
        report = tb.Report("Lead-ins")
        report.add(*(f"Line {n} of the text before." for n in range(lines)), "Here is what we counted:")
        report.add(follower())
        report.save(tmp_path / "lead.pdf")
        pages = [page.extract_text() for page in PdfReader(tmp_path / "lead.pdf").pages]
        lead, follows = (next(n for n, page in enumerate(pages) if words in page) for words in ("counted", "follower"))
        assert lead == follows, lines
        seen.add(lead)
    assert len(seen) == 2, "the lead-in and what follows moved to the next page"


def test_a_lead_in_of_zero_lines_keeps_no_paragraph_with_what_follows(tmp_path):
    brand = tb.Brand.load().replace({"page": {"lead-in": 0}, "plain": {"page": {"lead-in": 0}}})
    apart = []
    for lines in range(10, 40):
        report = tb.Report("Lead-ins", brand=brand)
        report.add(*(f"Line {n} of the text before." for n in range(lines)), "Here is what we counted:")
        report.add(FOLLOWERS["a table"]())
        report.save(tmp_path / "lead.pdf")
        pages = [page.extract_text() for page in PdfReader(tmp_path / "lead.pdf").pages]
        lead, follows = (next(n for n, page in enumerate(pages) if words in page) for words in ("counted", "follower"))
        apart.append(lead != follows)
    assert any(apart)


def test_a_long_paragraph_before_a_figure_stays_where_it_starts(tmp_path):
    report = tb.Report("Lead-ins")
    report.add("An opening line.", " ".join(f"w{n}" for n in range(900)), FOLLOWERS["a figure"]())
    report.save(tmp_path / "long.pdf")
    pages = [page.extract_text() for page in PdfReader(tmp_path / "long.pdf").pages]
    assert "w0 " in next(page for page in pages if "opening" in page)


@pytest.mark.parametrize(
    "placed",
    [
        pytest.param(lambda table: table, id="a table of the report's own"),
        pytest.param(lambda table: tb.columns(table, "Beside words."), id="a table in columns"),
    ],
)
def test_a_table_too_long_for_a_page_splits_with_two_rows_at_least_on_each_side(placed, tmp_path, spot):
    table = a_table(60)
    foot = (A4_HEIGHT - tb.Brand.load().space("margin", "page")) * MM
    seen = set()
    for filler in range(50):  # the table starts a line lower each time, down the whole first page
        report = tb.Report("Long")
        report.add(*(f"Line {n} of the text before the table." for n in range(filler)), placed(table))
        report.save(tmp_path / "long.pdf")
        counts = rows_per_page(tmp_path / "long.pdf", 60)
        assert sum(counts) == 60
        assert min(counts) >= 2, (filler, counts)
        assert all("Name" in page.extract_text() for page in PdfReader(tmp_path / "long.pdf").pages[-len(counts) :])
        texts = [page.extract_text() for page in PdfReader(tmp_path / "long.pdf").pages]
        first = next(n for n, page in enumerate(texts) if "Row 000" in page)
        assert "Rows" in texts[first], (filler, "the caption, over the table, is with its first rows")
        assert spot(tmp_path / "long.pdf", "Rows", first)[1] < foot, (filler, "the caption ran into the margin")
        seen.add(len(counts))
    assert seen >= {2}, "the table did split"


@pytest.mark.parametrize(
    ("columns", "cell", "problems"),
    [
        pytest.param(3, "Incomprehensibilities", [], id="a table that fits"),
        pytest.param(4, "a sentence long enough to wrap in its cell " * 4, [], id="a table that fits by wrapping"),
        pytest.param(12, "Incomprehensibilities", ["table 'Wide'"], id="a table too wide"),
    ],
)
def test_a_table_wider_than_its_place_is_one_problem_naming_it(columns, cell, problems):
    report = tb.Report("Tables", title_block="band")
    report.add(tb.table([[cell] * columns], columns=[f"Column {n}" for n in range(columns)], caption="Wide"))
    found = report.lint()
    assert [problem.where.removeprefix("page 1, ") for problem in found] == problems
    assert all(re.fullmatch(r"needs \d+ pt, has \d+ pt", problem.why) for problem in found)


def test_a_link_wider_than_its_column_breaks_after_its_slashes_and_hyphens(tmp_path, spot):
    """The original case: a table of sources whose links, each one word, made the table wider than the page; its
    last column ran off the paper."""
    links = [
        "https://dora.dev/guides/dora-metrics-four-keys/measuring-software-delivery-performance-and-stability",
        "https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents-and-their-harnesses",
        "https://metr.org/blog/2025-06-05-recent-reward-hacking-in-frontier-models/",
    ]
    report = tb.Report("Sources")
    report.add(
        tb.table(
            [[f"Source {n}", link, "Verified"] for n, link in enumerate(links)], columns=["Source", "Link", "Verdict"]
        )
    )
    assert report.save(tmp_path / "sources.pdf") == []
    right = (A4_WIDTH - tb.Brand.load().space("margin", "page")) * MM
    assert spot(tmp_path / "sources.pdf", "Verdict", 1)[0] < right, "the last column starts on the page"
    text = "".join(PdfReader(tmp_path / "sources.pdf").pages[1].extract_text().split())
    assert all(link in text for link in links), "each link is there whole, on as many lines as it needs"


def needs(report: tb.Report) -> int:
    """The width in points the one problem of `report` says its table needs."""
    [problem] = report.lint()
    found = re.fullmatch(r"needs (\d+) pt, has \d+ pt", problem.why)
    assert found is not None, problem.why
    return int(found[1])


def test_each_column_needs_its_cell_inset_on_both_sides():
    def wide(cell_mm: float) -> tb.Report:
        report = tb.Report("Tables", brand=tb.Brand.load().replace({"space": {"page": {"cell": cell_mm}}}))
        report.add(tb.table([["Incomprehensibilities"] * 12], columns=[f"c{n}" for n in range(12)]))
        return report

    # 12 columns, each 10 mm more inset on both sides: 240 mm more, give or take the rounding to whole points
    assert needs(wide(12)) - needs(wide(2)) == pytest.approx(12 * 2 * 10 * MM, abs=1)


# --- links and headings -----------------------------------------------------------------------------------------------


def test_a_heading_id_like_the_templates_own_label_still_links():
    report = tb.Report("Links")
    report.add("## Marks {#tabard-mark}", "See [marks](#tabard-mark).", tb.table([["1"]], columns=["n"]))
    assert report.lint() == []


# --- the layout options of the brand ----------------------------------------------------------------------------------


@pytest.mark.parametrize("title", ["plain", "band", "cover"])
def test_a_cover_rule_is_a_hairline_over_the_title_its_share_of_the_measure(title, tmp_path, light_only_kit):
    toml = f'\n[page]\ntitle = "{title}"\n\n[cover]\nrule = "primary"\nrule-length = 0.25\n'
    report = tb.Report("Ruled", brand=light_only_kit(tmp_path / "kit", toml), plain=False)
    report.add("Words.")
    assert report.save(tmp_path / "out" / "r.svg") == []
    first = sorted((tmp_path / "out").glob("r-*.svg"))[0].read_text(encoding="utf-8")
    lines = re.findall(r'<path [^>]*stroke="#7b2d8e"[^>]* d="M 0 0h ([\d.]+)"', first, re.IGNORECASE)
    measure = (210 - 2 * 22) * 72 / 25.4  # A4 less the theme's margins (22 mm), in points
    assert [float(length) for length in lines] == pytest.approx([0.25 * measure], rel=1e-3)


def test_no_cover_rule_draws_no_line(tmp_path, light_only_kit):
    report = tb.Report(
        "Unruled", brand=light_only_kit(tmp_path / "kit", '\n[page]\ntitle = "plain"\n\n[cover]\nrule = "none"\n')
    )
    report.add("Words.")
    assert report.save(tmp_path / "out" / "r.svg") == []
    assert "stroke=" not in sorted((tmp_path / "out").glob("r-*.svg"))[0].read_text(encoding="utf-8")


@pytest.mark.parametrize("title", ["plain", "band", "cover"])
@pytest.mark.parametrize("running", ["quiet", "full"])
def test_each_layout_option_shows_the_title_block_and_the_running_text(title, running, tmp_path):
    brand = tb.Brand.load().replace({"page": {"title": title, "running": running}})
    report = tb.Report("Layouts", subtitle="Options", author="Office", brand=brand, plain=False)
    report.add("Words " * 900)
    assert report.save(tmp_path / "r.pdf") == []
    pages = [" ".join(page.extract_text().split()) for page in PdfReader(tmp_path / "r.pdf").pages]
    assert pages[0].startswith("Layouts Options Office")
    assert ("Words" in pages[0]) == (title != "cover"), "a cover is a page of its own"
    second = pages[1].split()
    assert second[-1] == "2", "the page number ends the second page"
    assert (second[0] == "Layouts" and "Office" in second) == (running == "full")


@pytest.mark.parametrize(("font", "face"), [("body", "SpaceGrotesk"), ("heading", "SpaceMono")])
def test_a_quote_is_set_in_the_font_its_style_names(font, face, tmp_path):
    """Moraine's heading face (Space Mono) is not its body face (Space Grotesk)."""
    brand = tb.Brand.load("moraine").replace({"quote": {"font": font}})
    report = tb.Report("Quotes", brand=brand)
    report.add("Before the quote.", "> Quoted words", "After it.")
    assert report.save(tmp_path / "q.pdf") == []
    faces = set()

    def visit(text: str, _cm: object, _tm: object, font: dict[str, Any] | None, _size: float) -> None:
        if "Quoted" in text and font is not None:
            faces.add(str(font["/BaseFont"]))

    for page in PdfReader(tmp_path / "q.pdf").pages:
        page.extract_text(visitor_text=visit)
    assert faces
    assert all(face in name for name in faces), faces


def test_a_placed_logo_is_on_every_page(tmp_path, light_only_kit):
    logo = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="60" height="12">'
        '<text x="0" y="10" font-family="Lexend" font-size="10">Fernmark</text></svg>'
    )
    toml = '\n[logos]\nmark = { on-light = "logos/mark.svg" }\n\n[page]\ntitle = "plain"\nlogo = "top-right"\n'
    report = tb.Report("Logos", brand=light_only_kit(tmp_path / "kit", toml, **{"logos/mark.svg": logo}))
    report.add("Words " * 900)
    assert report.save(tmp_path / "r.pdf") == []
    assert ["Fernmark" in page.extract_text() for page in PdfReader(tmp_path / "r.pdf").pages] == [True, True]


PAGE_ART = (
    '\n[page]\ntitle = "plain"\n\n[[art.page]]\nasset = "marks/arc.svg"\nbox = [0.6, 0.7, 0.4, 0.3]\nopacity = 0.3\n'
)
ARC = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="#AA0000"/></svg>'
)


def test_the_kits_page_art_is_behind_every_page_at_its_opacity(tmp_path, light_only_kit, strength):
    report = tb.Report("Art", brand=light_only_kit(tmp_path / "kit", PAGE_ART, **{"marks/arc.svg": ARC}), plain=False)
    report.add("Words " * 900)
    assert report.save(tmp_path / "out" / "r.svg") == []
    pages = sorted((tmp_path / "out").glob("r-*.svg"))
    assert len(pages) == 2
    for page in pages:
        svg = page.read_text(encoding="utf-8")
        assert strength(svg, "#AA0000") == pytest.approx(0.3, abs=1 / 255), page.name
        assert svg.upper().index("#AA0000") < svg.index('<use xlink:href="#g'), f"{page.name}: under the text"


def test_the_kits_page_art_is_a_sheet_behind_the_web_page_at_its_box_and_opacity(tmp_path, light_only_kit):
    report = tb.Report("Art", brand=light_only_kit(tmp_path / "kit", PAGE_ART, **{"marks/arc.svg": ARC}), plain=False)
    report.add("Words.")
    assert report.save(tmp_path / "r.html") == []
    page = (tmp_path / "r.html").read_text(encoding="utf-8")
    layer = re.search(
        r'<body><div class="art for-light" aria-hidden="true" style="background-image: url\(([^)]+)\)"', page
    )
    assert layer is not None, "the art is the page's first, hidden from screen readers"
    sheet = unpacked(layer[1])
    assert "#AA0000" in sheet
    width, height = 210 * 72 / 25.4, 297 * 72 / 25.4  # A4 in points
    at = re.search(r'<image x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" opacity="([\d.]+)"', sheet)
    assert at is not None
    expected = [0.6 * width, 0.7 * height, 0.4 * width, 0.3 * height, 0.3]  # the box in shares of the paper
    assert [float(value) for value in at.groups()] == pytest.approx(expected, rel=1e-4)


ON_LIGHT, ON_DARK, PAGE_FILL = (
    "#AA0000",
    "#00AA00",
    "#0000AA",
)  # each variant its own colour: a page shows which it drew
VARIANTS = '{ on-light = "marks/on-light.svg", on-dark = "marks/on-dark.svg" }'


def square(fill: str) -> str:
    """An SVG of one square filled in `fill`."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="{fill}"/>'
        + "</svg>"
    )


def cover_pages(tmp_path: Path, kit: Path) -> list[str]:
    """The pages of a report in `kit` with a cover and one page of words, as SVG documents."""
    report = tb.Report("Cover", subtitle="Its ground", brand=kit, plain=False)
    report.add("Words.")
    assert report.save(tmp_path / "out" / "r.svg") == []
    return [page.read_text(encoding="utf-8") for page in sorted((tmp_path / "out").glob("r-*.svg"))]


COVER_ART = (
    '\n[page]\ntitle = "cover"\n'  # [cover] background: the ink text, a dark ground on the light paper
    f"\n[[art.cover]]\nasset = {VARIANTS}\nbox = [0.5, 0.5, 0.5, 0.5]\n"
    '\n[[art.page]]\nasset = "marks/page.svg"\nbox = [0.6, 0.7, 0.4, 0.3]\nopacity = 0.3\n'
)
COVER_LOGO = f'\n[logos]\nmark = {VARIANTS}\n\n[page]\ntitle = "cover"\nlogo = "bottom-left"\n'
MARKS = {
    "marks/on-light.svg": square(ON_LIGHT),
    "marks/on-dark.svg": square(ON_DARK),
    "marks/page.svg": square(PAGE_FILL),
}


def test_a_cover_draws_its_own_art_in_its_grounds_variant_and_the_pages_theirs(tmp_path, light_only_kit, strength):
    cover, page = cover_pages(tmp_path, light_only_kit(tmp_path / "kit", COVER_ART, **MARKS))
    assert (strength(cover, ON_DARK), strength(cover, ON_LIGHT), strength(cover, PAGE_FILL)) == (1, None, None)
    assert (strength(page, ON_DARK), strength(page, ON_LIGHT)) == (None, None)
    assert strength(page, PAGE_FILL) == pytest.approx(0.3, abs=1 / 255)


def test_a_cover_carries_the_logo_in_its_grounds_variant(tmp_path, light_only_kit, strength):
    cover, page = cover_pages(tmp_path, light_only_kit(tmp_path / "kit", COVER_LOGO, **MARKS))
    assert (strength(cover, ON_DARK), strength(cover, ON_LIGHT)) == (1, None)
    assert (strength(page, ON_DARK), strength(page, ON_LIGHT)) == (None, 1)


def unpacked(text: str) -> str:
    """`text` with each SVG data URI in it replaced by the SVG it holds, those inside that too."""
    return re.sub(
        r"data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)",
        lambda found: unpacked(base64.b64decode(found[1]).decode()),
        text,
    )


def web_cover(tmp_path: Path, kit: Path) -> tuple[str, str]:
    """A report in `kit` with a cover and words, as a web page with its SVGs unpacked: its cover, and the rest."""
    report = tb.Report("Cover", subtitle="Its ground", brand=kit, plain=False)
    report.add("Words.")
    assert report.save(tmp_path / "r.html") == []
    page = unpacked((tmp_path / "r.html").read_text(encoding="utf-8"))
    cover = re.search(r'<header class="title-block" data-title="cover"[^>]*>.*?</header>', page, re.DOTALL)
    assert cover is not None
    return cover[0], page.replace(cover[0], "")


def test_a_web_cover_draws_its_own_art_in_its_grounds_variant_and_the_page_its_own(tmp_path, light_only_kit):
    cover, rest = web_cover(tmp_path, light_only_kit(tmp_path / "kit", COVER_ART, **MARKS))
    assert (ON_DARK in cover, ON_LIGHT in cover, PAGE_FILL in cover) == (True, False, False)
    assert (ON_DARK in rest, ON_LIGHT in rest, PAGE_FILL in rest) == (False, False, True)


def test_a_web_cover_carries_the_logo_in_its_grounds_variant(tmp_path, light_only_kit):
    cover, _ = web_cover(tmp_path, light_only_kit(tmp_path / "kit", COVER_LOGO, **MARKS))
    assert (ON_DARK in cover, ON_LIGHT in cover) == (True, False)


DARK_COVER = f"""
[colors.dark]
primary = "#E0E8F0"

[logos]
mark = {VARIANTS}

[page]
title = "cover"
logo = "bottom-left"

[[art.cover]]
asset = {VARIANTS}
box = [0, 0, 1, 1]

[cover]
background = "#0B1320"
title = "#FFFFFF"
text = "#EEEEEE"
"""  # a dark mode whose primary is light, and a cover that stays dark in both modes


def test_a_web_cover_on_a_colour_draws_that_grounds_logo_and_art_in_both_modes(tmp_path, light_only_kit):
    cover, _ = web_cover(tmp_path, light_only_kit(tmp_path / "kit", DARK_COVER, **MARKS))
    assert (ON_DARK in cover, ON_LIGHT in cover) == (True, False)


INK_PAGE = '\n[[art.page]]\nshape = "rect"\ncolor = "text"\nbox = [0, 0, 1, 1]\nopacity = {}\n'  # under all text


def test_page_art_the_text_does_not_read_on_fails_at_load(tmp_path, light_only_kit):
    with pytest.raises(tb.BrandError, match=r"art\.page\[0\] text at 1 over background #\w{6} leaves text\.color"):
        tb.Brand.load(light_only_kit(tmp_path / "kit", INK_PAGE.format(1)))


def test_page_art_faint_enough_for_the_text_draws_a_report_without_problems(tmp_path, light_only_kit):
    report = tb.Report("Faint", brand=light_only_kit(tmp_path / "kit", INK_PAGE.format(0.05)))
    report.add("Words over the art.")
    assert report.save(tmp_path / "r.pdf") == []


# --- plain paper and the summary page ---------------------------------------------------------------------------------

LIGHTNESS = 0.9
"""The least mean lightness (0 black, 1 white) of a plain report's page with a plain title: tiles, a table and text on
white paper. A full-page ink cover is near 0.1."""


def test_a_plain_report_is_white_paper_in_every_theme(theme, tmp_path):
    report = tb.Report(
        "On paper", subtitle="Printed", author="Harbour office", date="Q3", brand=theme, title_block="plain"
    )
    report.summary(
        "The short of it.",
        tb.metrics(tb.metric("412", "vessels"), tb.metric("97 %", "berths filled")),
        tb.table([["North", "140"], ["South", "272"]], columns=["Quay", "Ships"]),
    )
    report.add("## Berths", "Words " * 300)
    assert report.save(tmp_path / "r.png", ppi=24) == []
    for number, file in enumerate(sorted(tmp_path.glob("r-*.png")), start=1):
        with Image.open(file) as page:
            grey = page.convert("L")
            shades = grey.histogram()
            assert shades.index(max(shades)) == 255, f"page {number}: the paper (the most common shade) is white"
            assert ImageStat.Stat(grey).mean[0] / 255 > LIGHTNESS, f"page {number} is mostly paper"


@pytest.mark.parametrize("plain", [True, False])
def test_the_look_changes_the_page_never_the_title_block(plain, tmp_path, pdf_text):
    report = tb.Report("Covered", brand="moraine", plain=plain)  # moraine opens on an ink cover page
    report.add("Words.")
    assert report.save(tmp_path / "r.pdf") == []
    assert pdf_text(tmp_path / "r.pdf", pages=True) == ["Covered", "Covered Words. 2"], "a cover in both looks"


@pytest.mark.parametrize(
    ("title_block", "pages"),
    [
        pytest.param("plain", ["The short of it. 412 vessels And one more line. Introduction"], id="plain: one page"),
        pytest.param("band", ["The short of it. 412 vessels And one more line. Introduction"], id="band: one page"),
        pytest.param(
            "cover",
            ["Summary first", "The short of it. 412 vessels And one more line.", "Introduction"],
            id="a cover: the summary a page of its own",
        ),
    ],
)
def test_the_summary_comes_first_and_ends_its_page_only_after_a_cover(title_block, pages, tmp_path, pdf_text):
    report = tb.Report("Summary first", brand="moraine", title_block=title_block)
    report.add("## Introduction", "Words of the report.")
    report.summary("The short of it.", tb.metrics(tb.metric("412", "vessels")))  # first, whenever it is given
    report.summary("And one more line.")
    assert report.save(tmp_path / "r.pdf") == []
    found = pdf_text(tmp_path / "r.pdf", pages=True)
    assert len(found) == len(pages)
    for text, page in zip(pages, found, strict=True):
        assert text in page, page
    assert "Introduction" not in " ".join(found[:-1]), "the report proper after the summary"


@pytest.mark.parametrize("plain", [True, False])
@pytest.mark.parametrize(
    ("kit", "title_block", "shown"),
    [
        pytest.param("cover", None, "cover", id="the kit's cover"),
        pytest.param("band", None, "band", id="the kit's band"),
        pytest.param("cover", "band", "band", id="the call's band over the kit's cover"),
        pytest.param("cover", "plain", "plain", id="the call's plain over the kit's cover"),
        pytest.param("band", "cover", "cover", id="the call's cover over the kit's band"),
    ],
)
def test_title_block_overrides_the_kits_choice_in_either_look(
    kit, title_block, shown, plain, tmp_path, light_only_kit, pdf_text
):
    brand = light_only_kit(tmp_path / "kit", f'\n[page]\ntitle = "{kit}"\n')
    report = tb.Report("Weekly", brand=brand, title_block=title_block, plain=plain)
    report.add("Words of the report.")
    assert report.save(tmp_path / "r.pdf", tmp_path / "r.html") == []
    first = pdf_text(tmp_path / "r.pdf", pages=True)[0]
    assert first.startswith("Weekly")
    assert ("Words" not in first) == (shown == "cover"), "a cover is a page of its own"
    assert f'data-title="{shown}"' in (tmp_path / "r.html").read_text(encoding="utf-8")


def test_a_summary_alone_is_one_page(tmp_path, pdf_text):
    report = tb.Report("Only a summary", title_block="band")
    report.summary("The short of it.")
    assert report.save(tmp_path / "r.pdf") == []
    assert len(pdf_text(tmp_path / "r.pdf", pages=True)) == 1


@pytest.mark.parametrize("plain", [True, False])
@pytest.mark.parametrize(
    ("summary", "problems"),
    [
        pytest.param(["Words " * 40], 0, id="a short summary fits its page"),
        pytest.param(["Words " * 1500], 1, id="a long one runs over"),
        pytest.param(["Words.", tb.page_break(), "More."], 1, id="a page break in it runs it over"),
    ],
)
def test_a_summary_that_runs_over_its_page_is_one_problem_naming_it(summary, problems, plain):
    report = tb.Report("Long summary", brand="moraine", plain=plain)
    report.summary(*summary)
    report.add("## Report", "More words.")
    found = report.lint()
    assert len(found) == problems
    assert all("summary" in str(problem) for problem in found), found


@pytest.mark.parametrize(
    ("items", "pages"),
    [
        pytest.param(["One.", tb.page_break(), "Two."], ["One.", "Two."], id="what follows starts the next page"),
        pytest.param(["One.", tb.page_break(), tb.page_break(), "Two."], ["One.", "Two."], id="two make one break"),
        pytest.param(["One.", tb.page_break()], ["One."], id="at the end, no empty page"),
    ],
)
def test_a_page_break_starts_a_new_page_and_never_an_empty_one(items, pages, tmp_path, pdf_text):
    report = tb.Report("Breaks", title_block="band")
    report.add(*items)
    assert report.save(tmp_path / "r.pdf") == []
    found = pdf_text(tmp_path / "r.pdf", pages=True)
    assert [[words for words in ("One.", "Two.") if words in page] for page in found] == [[words] for words in pages]


# --- the error contract -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "size"),
    [
        pytest.param("a5", (148, 210), id="ISO A5"),
        pytest.param("us-legal landscape", (14 * 25.4, 8.5 * 25.4), id="legal, turned"),
    ],
)
def test_a_reports_format_is_its_paper(value, size, tmp_path):
    report = tb.Report("Berth fees", format=value)
    report.summary("Fees hold for the inner berths.")
    report.add("## The outer berths", "They rise by 3 % from April.")
    report.save(tmp_path / "r.pdf")
    for page in PdfReader(tmp_path / "r.pdf").pages:
        assert (float(page.mediabox.width), float(page.mediabox.height)) == pytest.approx(
            (size[0] * MM, size[1] * MM), abs=0.01
        )
    assert report.lint() == []


def test_a_reports_cover_runs_into_its_bleed_and_its_text_stays_put(tmp_path, spot):
    report = tb.Report("Berth fees", author="Harbour office", plain=False)  # the theme's full look: a cover page
    report.add("## The outer berths", "They rise by 3 % from April.")
    report.save(tmp_path / "trim.pdf")
    report.save(tmp_path / "bled.pdf", bleed=3)
    report.save(tmp_path / "bled.png", bleed=3, ppi=72)
    for sheet in PdfReader(tmp_path / "bled.pdf").pages:
        assert (float(sheet.mediabox.width), float(sheet.mediabox.height)) == pytest.approx(
            ((210 + 6) * MM, (297 + 6) * MM), abs=0.01
        )
    ground = tb.Brand.load().style("cover").background
    with Image.open(tmp_path / "bled-1.png") as cover:
        red, green, blue = cast(tuple[int, int, int], cover.convert("RGB").getpixel((0, 0)))
        assert f"#{red:02X}{green:02X}{blue:02X}" == ground
    for words, number in (("Berth fees", 0), ("The outer berths", 1)):
        x, y = spot(tmp_path / "trim.pdf", words, number)
        assert spot(tmp_path / "bled.pdf", words, number) == pytest.approx((x + 3 * MM, y + 3 * MM), abs=0.01)


# --- the safe edge: what an office printer leaves blank ---------------------------------------------------------------

PPI = 144  # a PNG page's resolution in these tests: a pixel is 0.18 mm


def test_a_plain_report_prints_nothing_where_an_office_printer_cannot(theme, tmp_path):
    report = tb.Report("Safe edge", subtitle="What a printer leaves blank", brand=theme, title_block="band")
    report.summary("A first page with its title block.")
    assert report.save(tmp_path / "r.png", ppi=PPI) == []
    edge = round((theme.print.office - 0.2) / 25.4 * PPI)  # a pixel short of the safe edge
    paper = theme.plain.color("background")
    with Image.open(tmp_path / "r-1.png") as page:
        drawn = page.convert("RGB")
        for strip in ((0, 0, edge, drawn.height), (drawn.width - edge, 0, drawn.width, drawn.height)):
            colors = cast(list[tuple[int, tuple[int, int, int]]], drawn.crop(strip).getcolors())
            assert [f"#{r:02X}{g:02X}{b:02X}" for _, (r, g, b) in colors] == [paper]


def test_a_plain_reports_title_band_stops_at_the_printers_safe_edge(tmp_path, painted):
    theme = tb.Brand.load()
    report = tb.Report("Safe edge", subtitle="What a printer leaves blank", brand=theme, title_block="band")
    assert report.save(tmp_path / "r.png", ppi=PPI) == []
    # the band in the kit's [cover] colours, as in the full look: a band, never the paper's colour
    assert theme.plain.style("cover").background == theme.style("cover").background != theme.plain.color("background")
    left, _, right, _ = painted(tmp_path / "r-1.png", PPI, theme.plain.style("cover").background)
    assert (left, right) == pytest.approx((theme.print.office, A4_WIDTH - theme.print.office), abs=0.4)


@pytest.mark.parametrize("title_block", ["band", "cover"])
def test_a_title_band_or_cover_is_the_kits_primary_colour_unless_the_kit_says_otherwise(
    title_block, tmp_path, light_only_kit, painted
):
    kit = light_only_kit(tmp_path / "kit")  # its colours: a primary (#7B2D8E), nothing for [cover]
    assert tb.Report("Fills", brand=kit, title_block=title_block).save(tmp_path / "r.png", ppi=PPI) == []
    left, top, right, bottom = painted(tmp_path / "r-1.png", PPI, "#7B2D8E")
    assert (right - left, bottom - top) > (100, 20)  # a block of it across the page, not a speck of text


def test_a_report_in_a_pixel_format_saved_as_png_has_exactly_those_pixels(tmp_path):
    report = tb.Report("Story", format="1080x1920 px", title_block="plain")
    report.add("Words.")
    report.save(tmp_path / "story.png")
    with Image.open(tmp_path / "story-1.png") as page:
        assert page.size == (1080, 1920)


def test_the_full_looks_band_still_runs_edge_to_edge(tmp_path, painted):
    brand = tb.Brand.load().replace({"page": {"title": "band"}})
    assert tb.Report("Screen", brand=brand, plain=False).save(tmp_path / "r.png", ppi=PPI) == []
    left, _, right, _ = painted(tmp_path / "r-1.png", PPI, brand.style("cover").background)
    assert (left, right) == pytest.approx((0, A4_WIDTH), abs=0.4)


def test_a_margin_inside_the_safe_edge_is_a_problem_naming_each_layout(tmp_path, light_only_kit):
    kit = light_only_kit(tmp_path / "kit", "\n[space.page]\nmargin = 3\n")
    problems = tb.Report("Tight", brand=kit, title_block="band").lint()
    assert [(problem.what, problem.where) for problem in problems] == [
        ("text is inside the safe edge", "layout 'report-band', its margins"),
        ("text is inside the safe edge", "layout 'report-quiet', its margins"),
    ]
    assert "3.0 mm" in problems[0].why


@pytest.mark.parametrize("bleed", [0, 3])
def test_show_safe_draws_the_printers_edge_on_each_page_and_nothing_else(bleed, tmp_path, painted):
    report = tb.Report("Guide", subtitle="Where a printer stops")
    report.add("Words.")
    report.save(tmp_path / "plain.png", ppi=PPI, bleed=bleed)
    assert report.save(tmp_path / "guided.png", ppi=PPI, bleed=bleed, show_safe=True) == []
    edge = bleed + tb.Brand.load().print.office
    left, top, right, bottom = painted(tmp_path / "guided-1.png", PPI, tmp_path / "plain-1.png")
    assert (left, top) == pytest.approx((edge, edge), abs=0.4)
    assert (right, bottom) == pytest.approx((A4_WIDTH + 2 * bleed - edge, A4_HEIGHT + 2 * bleed - edge), abs=0.4)


def test_a_report_repr_names_its_title_items_and_brand():
    report = tb.Report("Repr")
    report.add("One", "Two")
    assert repr(report) == "Report('Repr', 2 items, brand 'tabard')"


ERRORS = {
    "a suffix names the closest": (
        lambda report, tmp: report.save(tmp / "r.pfd"),
        tb.InvalidError,
        "suffix '.pfd' is not one of '.docx', '.dotx', '.html', '.pdf', '.png', '.svg'; did you mean '.pdf'",
    ),
    "a resolution is above 0": (
        lambda report, tmp: report.save(tmp / "r.png", ppi=0),
        tb.InvalidError,
        "ppi 0 ",
    ),
    "show_safe is for a page to look at": (
        lambda report, tmp: report.save(tmp / "r.docx", show_safe=True),
        tb.InvalidError,
        "show_safe is for a .pdf or .png to look at, not a .docx file",
    ),
    "show_safe would print on a sheet": (
        lambda report, tmp: report.save(tmp / "r.pdf", show_safe=True, marks=True),
        tb.InvalidError,
        "show_safe is a preview: it would print with marks or a sheet",
    ),
    "a report is not a PowerPoint file": (
        lambda report, tmp: report.save(tmp / "r.pptx"),
        tb.InvalidError,
        "suffix '.pptx' is not one of",
    ),
    "a mode names the closest": (
        lambda report, tmp: report.lint(mode="drak"),
        tb.InvalidError,
        "mode 'drak' is not one of 'dark', 'light'; did you mean 'dark'",
    ),
    "a link names a heading": (
        lambda report, tmp: (report.add("## Method {#method}", "See [it](#methd)."), report.lint()),
        tb.InvalidError,
        "link '#methd' is not one of '#method'; did you mean '#method'",
    ),
    "an id is given once": (
        lambda report, tmp: (report.add("## A {#a}", "## B {#a}"), report.lint()),
        tb.InvalidError,
        "two headings have the id 'a'",
    ),
    "an SVG image is SVG": (
        lambda report, tmp: (
            (tmp / "bad.svg").write_text("<svg", encoding="utf-8"),
            report.add(tb.image(tmp / "bad.svg", alt="A broken picture")),
            report.lint(),
        ),
        tb.InvalidError,
        "bad.svg: not valid SVG",
    ),
    "an SVG image nested a thousand deep is refused, not a RecursionError of the web page": (
        lambda report, tmp: (
            (tmp / "deep.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1">' + "<g>" * 1000 + "</g>" * 1000 + "</svg>",
                encoding="utf-8",
            ),
            report.add(tb.image(tmp / "deep.svg", alt="A deeply nested picture")),
            report.save(tmp / "r.html"),
        ),
        tb.InvalidError,
        "deep.svg: not valid SVG: .*nested more than 256 elements",
    ),
    "an SVG image whose filter chains a hundred primitives is refused, not drawn in gigabytes": (
        lambda report, tmp: (
            (tmp / "filter.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><defs><filter id="f">'
                + '<feGaussianBlur stdDeviation="1"/>' * 100
                + '</filter></defs><rect width="10" height="10" filter="url(#f)"/></svg>',
                encoding="utf-8",
            ),
            report.add(tb.image(tmp / "filter.svg", alt="A blurred picture")),
            report.save(tmp / "r.pdf"),
        ),
        tb.InvalidError,
        "filter.svg: not valid SVG: .*filter of more than 32 primitives",
    ),
    "an SVG image with a blur on three hundred rectangles is refused, not drawn for minutes": (
        lambda report, tmp: (
            (tmp / "many.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><defs><filter id="f">'
                '<feGaussianBlur stdDeviation="1"/></filter></defs>'
                + '<rect width="10" height="10" filter="url(#f)"/>' * 300
                + "</svg>",
                encoding="utf-8",
            ),
            report.add(tb.image(tmp / "many.svg", alt="Many blurred rectangles")),
            report.save(tmp / "r.pdf"),
        ),
        tb.InvalidError,
        "many.svg: not valid SVG: .*more than 128 filter primitives",
    ),
    "an SVG image that undeclares a namespace prefix is refused, not a ParseError of the web page": (
        lambda report, tmp: (
            (tmp / "prefix.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="" viewBox="0 0 1 1"><rect width="1" height="1"/>'
                "</svg>",
                encoding="utf-8",
            ),
            report.add(tb.image(tmp / "prefix.svg", alt="A picture")),
            report.save(tmp / "r.html"),
        ),
        tb.InvalidError,
        "prefix.svg: not valid SVG: .*undeclares a namespace prefix",
    ),
    "a Word page is at most 22 in a side": (
        lambda report, tmp: tb.Report("A poster", format="a2").save(tmp / "r.docx"),
        tb.InvalidError,
        r"a page of 16.54 by 23.39 in is larger than Word's largest, 22 in a side",
    ),
    "a format names the closest": (
        lambda report, tmp: tb.Report("Paper", format="a55"),
        tb.InvalidError,
        "format 'a55' is not one of .*did you mean 'a5'",
    ),
    "a letter does not fit a postcard": (
        lambda report, tmp: tb.Report("Berth fees", layout="letter", format="postcard"),
        tb.BrandError,
        r"letter.toml: areas\.subject\.box \[25\.0, 98\.0, -20\.0, 12\.0\] runs off the paper \(148 by 105 mm\)",
    ),
    "content is a block, Markdown or a figure": (
        lambda report, tmp: report.add(42),
        TypeError,
        "expected a block .*not int",
    ),
}


@pytest.mark.parametrize(("call", "error", "message"), ERRORS.values(), ids=ERRORS.keys())
def test_a_mistake_raises_at_once_naming_what_is_allowed(call, error, message, tmp_path):
    with pytest.raises(error, match=message):
        call(tb.Report("Errors"), tmp_path)


def test_dark_pages_of_a_light_only_kit_fail_naming_the_kit(tmp_path, light_only_kit):
    report = tb.Report("Modes", brand=light_only_kit(tmp_path / "kit"))
    with pytest.raises(tb.InvalidError, match="brand 'Fernhill' has no dark mode"):
        report.save(tmp_path / "r.pdf", mode="dark")


@pytest.mark.parametrize(
    ("arguments", "error", "message"),
    [
        pytest.param({"title": " "}, tb.InvalidError, "title is blank", id="a blank title"),
        pytest.param({"title": "T", "author": ""}, tb.InvalidError, "author is blank", id="a blank author"),
        pytest.param(
            {"title": "T", "date": 2026}, TypeError, "date is text, shown as written, not int", id="a date not as text"
        ),
        pytest.param(
            {"title": "T", "title_block": "banner"}, tb.InvalidError, "title_block 'banner'", id="an unknown style"
        ),
        pytest.param(
            {"title": "T", "title_block": "band", "layout": "letter"},
            tb.InvalidError,
            "title_block 'band' with layout 'letter'",
            id="a style and a layout, which names its own",
        ),
    ],
)
def test_a_title_block_takes_text(arguments, error, message):
    with pytest.raises(error, match=message):
        tb.Report(**arguments)


@pytest.mark.parametrize(("kind", "named"), [("danger", True), ("warning", False)])
def test_a_danger_note_names_its_kind_in_a_word_not_by_colour_alone(kind, named, tmp_path, pdf_text):
    report = tb.Report("Notes")
    report.add(tb.note("The disk is full.", kind=kind, title="Storage"))
    assert report.save(tmp_path / "r.pdf") == []
    assert ("Danger Storage" in pdf_text(tmp_path / "r.pdf")) == named


FLOCK = "群れ"  # Japanese: no glyph in the built-in theme's Latin fonts (Figtree, IBM Plex Mono: their character sets)

LACKING = {
    "a paragraph": lambda: (f"Birds fly in {FLOCK}.",),
    "a table cell": lambda: (tb.table([{"bird": FLOCK}]),),
    "a card's title": lambda: (tb.card(FLOCK, "Its body."),),
    "a metric's label": lambda: (tb.metric("12", FLOCK),),
    "a note in columns": lambda: (tb.columns(tb.note(f"A {FLOCK}."), "Words."),),
}


@pytest.mark.parametrize("items", LACKING.values(), ids=LACKING.keys())
def test_text_the_brands_fonts_cannot_draw_is_a_problem_naming_the_characters(items):
    report = tb.Report("Birds")
    report.add(*items())
    [problem] = report.lint()
    assert (problem.what, problem.where) == ("characters the brand's fonts lack", "block 1")
    assert "'群', 'れ'" in problem.why


def _lexend_kit(tmp_path: Path, light_only_kit: Callable[..., Path]) -> tb.Brand:
    return tb.Brand.load(light_only_kit(tmp_path / "kit"))


BRANDS = {"the built-in theme": lambda tmp_path, kit: tb.Brand.load(), "a made-up kit in Lexend": _lexend_kit}
"""The kits a text is set in: the theme (Figtree) and a made-up one (Lexend), neither of which draws Typst's own
second list marker or an emoji."""


@pytest.mark.parametrize("kit", BRANDS.values(), ids=BRANDS.keys())
@pytest.mark.parametrize("depth", [1, 3, 5], ids=["one level", "three levels", "five levels, the markers cycle"])
def test_every_level_of_a_bullet_list_is_a_glyph_the_kits_fonts_draw_in_the_pdf_and_the_word_file(
    kit, depth, tmp_path, light_only_kit, pdf_text
):
    brand = kit(tmp_path, light_only_kit)
    items = "\n".join(f"{'  ' * level}- level {level + 1}" for level in range(depth))
    report = tb.Report("Levels", brand=brand)
    report.add(items)
    assert report.save(tmp_path / "levels.pdf", tmp_path / "levels.docx") == []
    drawn = set().union(*(engine.font_characters(path.read_bytes()) for path in brand.font_files))
    with zipfile.ZipFile(tmp_path / "levels.docx") as docx:
        bullets = re.findall(r'w:lvlText w:val="([^"%]*)"', docx.read("word/numbering.xml").decode("utf-8"))
    marks = {char for char in pdf_text(tmp_path / "levels.pdf") if not char.isalnum() and not char.isspace()}
    assert len(marks) == min(depth, 3), "a mark for each level, the levels' own"
    assert marks <= drawn, "the PDF sets only glyphs the fonts have: no empty box"
    assert set(bullets) <= drawn, "so does Word"


@pytest.mark.parametrize(
    "markdown",
    [
        pytest.param("Lamp 🟢 on.", id="a paragraph"),
        pytest.param("# Lamp 🟢", id="a heading"),
        pytest.param("- one\n  - 🟢 two", id="a nested list item"),
        pytest.param("> 🟢 said", id="a quote"),
        pytest.param("| state |\n|---|\n| 🟢 |", id="a table cell"),
    ],
)
@pytest.mark.parametrize("kit", BRANDS.values(), ids=BRANDS.keys())
def test_an_emoji_in_text_is_a_problem_of_save_as_any_character_the_fonts_lack(kit, markdown, tmp_path, light_only_kit):
    report = tb.Report("Lamps", brand=kit(tmp_path, light_only_kit))
    report.add(markdown)
    [problem] = report.save(tmp_path / "lamps.pdf")
    assert problem.what == "characters the brand's fonts lack"
    assert "'🟢'" in problem.why


@pytest.mark.parametrize("kit", BRANDS.values(), ids=BRANDS.keys())
def test_what_tabard_adds_to_a_page_is_drawn_by_the_kits_fonts(kit, tmp_path, light_only_kit):
    """A footnote's link back, a negative number's sign: set by tabard, not by the caller, so never a problem."""
    report = tb.Report("Notes", brand=kit(tmp_path, light_only_kit))
    report.add("Text with a note.[^1]\n\n[^1]: The note.", tb.table([[-5, "1\u2026"]], columns=["n", "more"]))
    assert report.save(tmp_path / "notes.pdf", tmp_path / "notes.html", tmp_path / "notes.docx") == []


def test_saving_several_files_at_once_writes_each_and_reports_each_problem_once(tmp_path):
    report = tb.Report("Birds", title_block="band")
    report.add(f"Birds fly in {FLOCK}.")
    found = report.save(tmp_path / "birds.pdf", tmp_path / "birds.png", tmp_path / "birds.html")
    assert found == report.lint() != []
    assert [path.name for path in sorted(tmp_path.iterdir())] == ["birds-1.png", "birds.html", "birds.pdf"]


def test_saving_several_files_checks_every_one_before_writing_any(tmp_path):
    report = tb.Report("Birds")
    with pytest.raises(tb.InvalidError, match=r"\.txt"):
        report.save(tmp_path / "birds.pdf", tmp_path / "birds.txt")
    assert list(tmp_path.iterdir()) == []


def test_text_the_brands_fonts_draw_is_no_problem():
    report = tb.Report("Birds")
    report.add("Birds fly in flocks: naïve café, 12 %, “quoted”.")
    assert report.lint() == []


def test_a_deck_and_a_diagram_name_the_characters_their_fonts_lack():
    flock = tb.Diagram("Flock")
    flock.link(flock.add("Birds"), flock.add(FLOCK))
    deck = tb.Deck("Birds")
    deck.slide(f"A {FLOCK}")
    deck.slide("A diagram", flock)
    assert sorted((p.where, p.why) for p in deck.lint()) == [
        ("slide 1 'A 群れ'", "'群', 'れ' in 'A 群れ'"),
        ("slide 2 'A diagram', figure 1, diagram 'Flock'", "'群', 'れ' in '群れ'"),
    ]


def test_a_cell_is_drawn_in_its_tone_and_strength_in_the_pdf_and_the_svg(tmp_path, strength):
    brand = tb.Brand.load().replace({"plain": {"table": {"header-weight": 400}}})  # no other text of the page is strong
    look = brand.plain.style("table", "light", "page")
    rows = [[tb.cell("Late", tone="danger", strong=True), "Early"]]
    strong, plain = tb.Report("Cells", brand=brand), tb.Report("Cells", brand=brand)
    strong.add(tb.table(rows, columns=["State", "Other"]))
    plain.add(tb.table([["Late", "Early"]], columns=["State", "Other"]))
    strong.save(tmp_path / "strong.pdf")
    plain.save(tmp_path / "plain.pdf")
    strong.save(tmp_path / "strong" / "cells.svg")
    plain.save(tmp_path / "plain" / "cells.svg")
    assert "Figtree-SemiBold" in fonts_of(tmp_path / "strong.pdf"), "strong: the brand's strong weight"
    assert "Figtree-SemiBold" not in fonts_of(tmp_path / "plain.pdf")
    # every page of each report (the cover and the table's page: the file system lists them in no fixed order)
    strong_pages, plain_pages = (
        [page.read_text(encoding="utf-8") for page in (tmp_path / name).glob("cells-*.svg")]
        for name in ("strong", "plain")
    )
    assert any(strength(page, look.danger) is not None for page in strong_pages), "the tone: the table style's colour"
    assert all(strength(page, look.danger) is None for page in plain_pages)


def test_markdown_cells_are_runs_in_the_pdf(tmp_path):
    brand = tb.Brand.load().replace({"plain": {"table": {"header-weight": 400}}})  # no other text of the page is strong
    report = tb.Report("Cells", brand=brand)
    report.add(tb.table([["**Late** [log](https://example.test/log)"]], columns=["State"], markdown=True))
    report.save(tmp_path / "cells.pdf")
    assert "Figtree-SemiBold" in fonts_of(tmp_path / "cells.pdf"), "strong: the brand's strong weight"
    pages = PdfReader(tmp_path / "cells.pdf").pages
    assert "Late log" in "".join(page.extract_text() for page in pages)
    uris = [cast(Any, link.get_object())["/A"]["/URI"] for page in pages for link in page.get("/Annots", [])]
    assert uris == ["https://example.test/log"]


def test_a_pipe_table_and_a_mermaid_fence_in_added_text_are_a_table_and_a_diagram(tmp_path):
    text = (
        "Before the table:\n\n| Branch | Visits |\n|---|--:|\n| **Mill** | 410 |\n\nBetween.\n\n"
        "```mermaid\nflowchart LR\n  a[Intake] --> b[Done]\n```\n\nAfter."
    )
    report = tb.Report("Mixed")
    report.add(text)
    assert report.save(tmp_path / "mixed.html") == []
    html = (tmp_path / "mixed.html").read_text(encoding="utf-8")
    order = [
        html.index(word) for word in ("Before the table", "<table", "Mill", "Between.", "<svg", "Intake", "After.")
    ]
    assert order == sorted(order), "the prose around them stays, in order"
    assert "```" not in html
    assert "<strong>Mill</strong>" in html, "a pipe table's cells are Markdown"


def test_a_price_with_a_dollar_sign_stays_text_whatever_follows_it(tmp_path, pdf_text):
    report = tb.Report("Prices")
    report.add("A $5.50 ticket and US$ 5 and $10, or $x$ maths.")
    assert report.save(tmp_path / "prices.pdf") == []
    assert "A $5.50 ticket and US$ 5 and $10, or" in pdf_text(tmp_path / "prices.pdf")


@pytest.mark.parametrize(
    ("source", "dollars"),
    [
        pytest.param("It lives $10^5$ h.", 0, id="maths that starts with a digit"),
        pytest.param("A rate of $3 times 10^4$ per h.", 0, id="maths that starts with a digit and has a word in it"),
        pytest.param("Twice: $2x$.", 0, id="a digit and a letter"),
        pytest.param("US$5 or US$6, $5-$6.", 4, id="prices that pair across a digit"),
        pytest.param("It costs $5 and $10 and $2x^2$ ok.", 2, id="prices before maths from a digit"),
    ],
)
def test_maths_that_starts_with_a_digit_is_maths_and_a_price_is_text(source, dollars, tmp_path, pdf_text):
    report = tb.Report("Digits")
    report.add(source)
    assert report.save(tmp_path / "digits.pdf") == []
    assert pdf_text(tmp_path / "digits.pdf").count("$") == dollars


def test_a_negative_number_in_a_table_is_shown_with_a_minus_sign_and_other_hyphens_stay(tmp_path, pdf_text):
    report = tb.Report("Signs")
    report.add(tb.table([{"T (°C)": -73.6, "Rate": "-5 %", "Note": "a-b", "Range": "10-20"}], caption="Signs"))
    assert report.save(tmp_path / "signs.pdf", tmp_path / "signs.html") == []
    html = (tmp_path / "signs.html").read_text(encoding="utf-8")
    shown = pdf_text(tmp_path / "signs.pdf")
    for cell in ("\u221273.6", "\u22125 %", "a-b", "10-20"):
        assert cell in shown
        assert f">{cell}</td>" in html
    assert "-73.6" not in shown
    assert "%0D%0A-73.6%2C-5" in html, "the CSV download keeps the hyphen: a spreadsheet reads it"


def wide_equation() -> str:
    """A polynomial of 59 terms, one display line far wider than any column (the journal's case, entry 11)."""
    return "y = " + " + ".join(f"a_{n} x^{n}" for n in range(1, 60))


def test_a_display_equation_wider_than_its_column_is_a_problem_naming_it(tmp_path):
    report = tb.Report("Wide")
    report.add("Before.", tb.equation("a = b", label="eq:fits"), tb.equation(wide_equation(), label="eq:wide"))
    problems = [p for p in report.save(tmp_path / "wide.pdf") if "equation" in p.what]
    assert [p.what for p in problems] == ["equation wider than the text"]  # one column: the page's text, no column
    assert problems[0].where.endswith("equation 2"), problems[0]  # the second one, not the narrow first


def test_no_line_of_a_title_or_text_ends_on_the_dash_of_a_number_range(tmp_path):
    # a title and a paragraph are set with each length of a word before "550–650 °C", so some length would end its
    # line on the en dash: the range stays whole
    ended: list[tuple[int, str]] = []
    whole = 0
    for filler in range(1, 60):
        words = "Creep Creep Creep " + "m" * filler
        report = tb.Report(f"{words} at 550–650 °C", subtitle="x")
        report.add(f"{words} at 550–650 °C")
        report.save(tmp_path / f"{filler}.pdf")
        lines: list[str] = []

        def visit(text: str, _cm: object, _tm: object, _font: object, _size: float, lines: list[str] = lines) -> None:
            lines.append(text.strip())

        for page in PdfReader(tmp_path / f"{filler}.pdf").pages:
            page.extract_text(visitor_text=visit)
        ended += [(filler, line) for line in lines if line.endswith("–")]
        whole += sum("550–650" in line for line in lines)
    assert whole >= 59, "the range is found on a line, in the title and in the paragraph, mostly"
    assert ended == []


# --- columns ------------------------------------------------------------------------------------------------------


def line_starts(path: Path, page: int = 0) -> list[tuple[str, float, float]]:
    """Each text run of a PDF page, as pypdf reads it, with where it starts: (text, x from the left edge, y from the
    top edge to its baseline), in points."""
    sheet = PdfReader(path).pages[page]
    found: list[tuple[str, float, float]] = []

    def visit(text: str, cm: list[float], tm: list[float], *_: object) -> None:
        if text.strip():
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            found.append((text, x, float(sheet.mediabox.height) - y))

    sheet.extract_text(visitor_text=visit)
    return found


def column_geometry() -> tuple[float, float, float]:
    """The left margin, a column's width and the gutter of a two-column A4 report in the built-in theme, in points:
    the paper less the margins and the gutter, shared by two (the kit's own numbers, no layout's)."""
    brand = tb.Brand.load()
    margin, gutter = brand.space("margin", "page") * MM, brand.page.gutter * MM
    return margin, (A4_WIDTH * MM - 2 * margin - gutter) / 2, gutter


def paragraphs(count: int) -> list[str]:
    """`count` paragraphs of a few lines each, each opening with its own number, `P07`."""
    return [f"P{n:02d} " + "creep rate and rupture life of a steel under load. " * 6 for n in range(count)]


def test_text_flows_into_a_second_column_beside_the_first(tmp_path):
    margin, column, gutter = column_geometry()
    two = tb.Report("Paper", title_block="plain", columns=2)
    two.add(*paragraphs(30))
    assert two.save(tmp_path / "two.pdf") == []
    starts = [x for text, x, _ in line_starts(tmp_path / "two.pdf") if text.startswith("P")]
    assert sorted({round(x) for x in starts}) == [round(margin), round(margin + column + gutter)]
    runs = line_starts(tmp_path / "two.pdf", 1)  # a page with no title block over its columns
    tops = [min(y for _, at, y in runs if round(at) == round(x)) for x in (margin, margin + column + gutter)]
    assert tops[0] == pytest.approx(tops[1], abs=1)  # both columns start at the top


def test_a_table_that_would_leave_a_column_of_the_first_page_empty_splits_instead(tmp_path):
    margin, column, gutter = column_geometry()
    right = margin + column + gutter
    for before in range(2, 12):  # brings the table's start down the column, past where it fits whole
        report = tb.Report(
            "Creep rupture of a 9Cr-1Mo-V steel: coupled damage law and master curve",
            title_block="plain",
            columns=2,
            author="A. Researcher\n¹ Department of Materials",
        )
        report.summary("## Abstract", "S00 " + "a short abstract of the work. " * 12)
        report.add(*paragraphs(before), a_table(7), *paragraphs(12))
        report.save(tmp_path / "p.pdf")
        runs = line_starts(tmp_path / "p.pdf")
        left_ys = [y for _, x, y in runs if round(x) == round(margin) and y > 100]
        right_ys = [y for _, x, y in runs if x >= right - 1]
        assert right_ys, before
        # the foot of the left column is where a full column ends; the right one ends within a quarter of its height
        height = max(left_ys) - min(y for text, x, y in runs if text.startswith("P00"))
        assert max(left_ys) - max(right_ys) <= height / 4, (before, max(left_ys) - max(right_ys), height)


def test_the_date_stands_on_a_line_after_an_author_block_of_several_lines_in_every_page_format(tmp_path):
    lines = ["Anna Veldt¹, Jonas Aaltonen²", "¹ Department of Materials", "² Institute for Alloy Research"]
    report = tb.Report("Creep", author="\n".join(lines), date="December 2026", title_block="plain")
    report.add("Text.")
    report.save(tmp_path / "p.pdf", tmp_path / "p.docx")
    runs = line_starts(tmp_path / "p.pdf")
    top = {key: next(y for text, _, y in runs if key in text) for key in (*lines, "December")}
    assert top[lines[0]] < top[lines[1]] < top[lines[2]] < top["December"]  # each on a line of its own, the date last
    with zipfile.ZipFile(tmp_path / "p.docx") as package:
        word = package.read("word/document.xml").decode("utf-8")
    text = re.sub(r"<[^>]+>", "", word.replace("<w:br/>", "\n"))
    assert "\n".join(lines) + "\nDecember 2026" in text


def test_an_author_of_one_line_and_the_date_still_share_a_line(tmp_path):
    report = tb.Report("Creep", author="Anna Veldt", date="December 2026", title_block="plain")
    report.add("Text.")
    report.save(tmp_path / "p.pdf")
    runs = line_starts(tmp_path / "p.pdf")
    assert next(y for text, _, y in runs if "Anna" in text) == next(y for text, _, y in runs if "December" in text)


def test_the_title_and_the_summary_span_the_page_above_the_columns(tmp_path):
    margin, column, gutter = column_geometry()
    summary = Recorder()
    report = tb.Report("Paper", title_block="plain", columns=2)
    report.summary("## Abstract", "S00 " + "a short abstract of the work. " * 12, tb.figure(summary))
    report.add(*paragraphs(6))
    assert report.save(tmp_path / "p.pdf") == []
    starts = {text: (x, y) for text, x, y in line_starts(tmp_path / "p.pdf")}
    title, abstract, body = (
        next(v for k, v in starts.items() if k.startswith(word)) for word in ("Paper", "S00", "P00")
    )
    assert title[0] == pytest.approx(margin)
    assert title[1] < abstract[1] < body[1]
    assert summary.widths == pytest.approx([2 * column + gutter])  # the summary's figure spans both columns


def test_a_figure_fits_its_column_and_a_wide_one_spans_both():
    _, column, gutter = column_geometry()
    inside, across = Recorder(), Recorder()
    report = tb.Report("Paper", title_block="plain", columns=2)
    report.add(*paragraphs(3), tb.figure(inside, caption="In a column"), tb.figure(across, caption="Across", wide=True))
    assert report.lint() == []
    assert inside.widths == pytest.approx([column])
    assert across.widths == pytest.approx([2 * column + gutter])


def test_wide_changes_nothing_in_one_column():
    across = Recorder()
    report = tb.Report("Paper", title_block="plain")
    report.add(tb.figure(across, wide=True))
    assert report.lint() == []
    assert across.widths == pytest.approx([A4_WIDTH * MM - 2 * 22 * MM])


def test_a_wide_figure_is_laid_out_from_the_left_margin_across_the_page(tmp_path):
    margin = column_geometry()[0]
    report = tb.Report("Paper", title_block="plain", columns=2)
    report.add(*paragraphs(8), tb.figure(Recorder(), caption="WIDE-CAPTION", wide=True), *paragraphs(8))
    assert report.save(tmp_path / "p.pdf") == []
    caption = next(x for text, x, _ in line_starts(tmp_path / "p.pdf") if "WIDE-CAPTION" in text)
    assert caption == pytest.approx(margin, abs=1)


def test_numbering_and_references_read_as_in_one_column(tmp_path, pdf_text):
    def build(columns: int) -> tb.Report:
        report = tb.Report("Paper", title_block="plain", columns=columns)
        report.add(
            "See @fig:a, @tbl:t and @eq:e.",
            tb.figure(Recorder(), caption="First", label="fig:a"),
            tb.table([{"k": 1}], caption="Second", label="tbl:t", wide=True),
            tb.equation("a = b", label="eq:e"),
        )
        return report

    for columns in (1, 2):
        assert build(columns).save(tmp_path / f"{columns}.pdf") == []
    one, two = (pdf_text(tmp_path / f"{columns}.pdf") for columns in (1, 2))
    for words in ("See Fig. 1, Table 1 and Eq. (1).", "Figure 1. First", "Table 1. Second"):
        assert words in one
        assert words in two


def long_equation(terms: int) -> str:
    return "y = " + " + ".join(f"a_{n} x^{n}" for n in range(1, terms + 1))


@pytest.mark.parametrize(
    ("columns", "wide", "terms", "what"),
    [
        pytest.param(1, False, 9, [], id="fits the one column"),
        pytest.param(2, False, 9, ["equation wider than its column"], id="too long for a column of two"),
        pytest.param(2, True, 9, [], id="fits across both"),
        pytest.param(2, True, 15, ["equation wider than the text"], id="too long for the page though it spans"),
        pytest.param(1, False, 15, ["equation wider than the text"], id="too long for the page's one column"),
    ],
)
def test_an_equation_too_long_for_its_room_is_reported_naming_it(columns, wide, terms, what):
    report = tb.Report("Paper", title_block="plain", columns=columns)
    report.add(tb.equation(long_equation(terms), label="eq:long", wide=wide))
    assert [p.what for p in report.lint() if "equation" in p.what] == what


def test_a_wide_equation_stays_below_the_heading_that_introduces_it(tmp_path):
    report = tb.Report("Paper", title_block="plain", columns=2)
    report.add(
        *paragraphs(4), "## Appendix B: Long equation", tb.equation(long_equation(9), label="eq:long", wide=True)
    )
    report.add(*paragraphs(4))
    assert report.save(tmp_path / "p.pdf") == []
    starts = {text: y for text, _, y in line_starts(tmp_path / "p.pdf")}
    heading = next(y for text, y in starts.items() if text.startswith("Appendix B"))
    equation = next(y for text, y in starts.items() if text.strip() == "(1)")  # its number, drawn on its line
    assert heading < equation  # y counts down the page


@pytest.mark.parametrize("columns", [0, -1, True, 1.5])
def test_columns_are_a_whole_number_of_one_or_more(columns):
    with pytest.raises(tb.InvalidError, match="columns"):
        tb.Report("Paper", columns=columns)


def test_columns_that_leave_no_room_for_text_are_refused():
    brand = tb.Brand.load().replace({"page": {"gutter": 300}, "plain": {"page": {"gutter": 300}}})
    with pytest.raises(tb.InvalidError, match="no room"):
        tb.Report("Paper", brand=brand, columns=2)


def test_a_kit_can_set_columns_for_every_report_of_its_own_pages(tmp_path):
    brand = tb.Brand.load().replace({"page": {"columns": 2}, "plain": {"page": {"columns": 2}}})
    figure = Recorder()
    report = tb.Report("Paper", brand=brand, title_block="plain")
    report.add(tb.figure(figure))
    assert report.lint() == []
    assert figure.widths == pytest.approx([column_geometry()[1]])


@pytest.mark.parametrize(
    ("rows", "problems"),
    [
        pytest.param(5, [], id="a wide table that fits a page"),
        pytest.param(90, ["float taller than a page"], id="one that would be cut"),
    ],
)
def test_a_wide_table_taller_than_a_page_is_a_problem_naming_it(rows, problems):
    report = tb.Report("Paper", title_block="plain", columns=2)
    report.add("Before.", tb.table([{"n": n} for n in range(rows)], caption="Tests", wide=True))
    found = [p for p in report.lint() if p.what == "float taller than a page"]
    assert [p.what for p in found] == problems
    assert all("table 'Tests'" in p.where and "wide=True" in p.why for p in found)


def captioned_block(kind: str, caption: str) -> Any:
    """A figure, an image or a table with `caption`, numbered `x` (`@fig:x` or `@tbl:x` names it)."""
    if kind == "figure":
        fig, ax = tb.chart()
        ax.plot([1, 2, 3], [1, 4, 9])
        return tb.figure(fig, caption=caption, label="fig:x")
    if kind == "image":
        return tb.image(
            Path(__file__).parent / "outputs" / "photo.svg", alt="A harbour", caption=caption, label="fig:x"
        )
    return tb.table([{"k": "v"}], caption=caption, label="tbl:x")


@pytest.mark.parametrize("kind", ["figure", "image", "table"])
def test_maths_in_a_caption_is_set_as_maths_and_its_reference_is_resolved(kind, tmp_path, pdf_text):
    """The original case: `$10^(-4)$` in a figure's caption was printed as typed, with no problem, while `@fig:x` in the
    same caption resolved."""
    ref = "@tbl:x" if kind == "table" else "@fig:x"
    report = tb.Report("Reproduction", layout="report-plain")
    report.add(
        "## A section",
        "Some text before it.",
        captioned_block(kind, f"The scale stops at $10^(-4)$ and $Z$ is the factor of {ref}."),
    )
    assert report.save(tmp_path / "x.pdf", tmp_path / "x.png") == []
    shown = pdf_text(tmp_path / "x.pdf")
    assert "$" not in shown
    assert "^" not in shown
    assert ("Table 1" if kind == "table" else "Fig. 1") in shown


def test_a_caption_with_a_price_keeps_its_dollar_signs(tmp_path, pdf_text):
    report = tb.Report("Prices", layout="report-plain")
    report.add(captioned_block("table", "Costs $5 and $10 a head."))
    assert report.save(tmp_path / "p.pdf") == []
    assert "Costs $5 and $10 a head." in pdf_text(tmp_path / "p.pdf")


def test_an_ordered_list_keeps_the_number_it_starts_at_in_pdf(tmp_path, pdf_text):
    report = tb.Report("Steps", layout="report-plain")
    report.add("7. fetch the lines\n8. cast off\n\nThen:\n\n1. hoist the sail")
    assert report.save(tmp_path / "steps.pdf") == []
    shown = pdf_text(tmp_path / "steps.pdf")
    assert "7. fetch the lines 8. cast off" in shown
    assert "1. hoist the sail" in shown


@pytest.mark.parametrize(
    ("family", "problems"),
    [
        pytest.param("Zapfino", 1, id="a family the kit does not have"),
        pytest.param("Zapfino, Figtree", 0, id="a list the kit meets"),
        pytest.param("Figtree", 0, id="the kit's own font"),
        pytest.param("serif", 0, id="only a generic family names no font"),
    ],
)
def test_an_svg_images_text_in_a_font_the_brand_lacks_is_a_problem_naming_the_family(family, problems, tmp_path):
    svg = tmp_path / "words.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 40" width="300" height="40">'
        f'<text x="0" y="30" font-family="{family}" font-size="24">Hamburgefonstiv</text></svg>',
        encoding="utf-8",
    )
    report = tb.Report("Fonts in an image")
    report.add(tb.image(svg, alt="A word", caption="A picture"))
    found = report.lint()
    assert [one.what for one in found] == ["text in a font the brand does not have"] * problems
    assert all("'Zapfino'" in one.why for one in found)


# --- the measure: how many characters a line of body text holds ------------------------------------------------------

PROSE = (
    "The harbour office keeps a ledger of every vessel that ties up at the north quay, and each entry "
    "notes the hour of arrival, the berth that was given and the cargo that came ashore. In the spring "
    "the tides run high and the pilots bring the larger ships in only at the top of the water, so the "
    "lighters wait in the lee of the breakwater until the channel is clear. Later in the season the "
    "traffic thins, the dredgers go back to work on the bar, and the clerks have time to copy the ledger "
    "out fair for the town council, which reads it once a year and asks, as it always does, why the "
    "harbour dues have not gone up. The answer has not changed in a generation: a quiet quay is worth "
    "more to the town than a crowded one, and the dues pay for the dredging, which is all that keeps the "
    "channel open at all."
)
"""One paragraph of ordinary English, long enough to fill a page's worth of lines at any measure the tests set."""


def body_lines(path: Path, words: str = PROSE) -> list[Any]:
    """The full lines of the paragraph `words` on the first page of the PDF at `path` (all but its last), pdfplumber's
    text lines with their positions."""
    with pdfplumber.open(path) as pdf:
        lines = pdf.pages[0].extract_text_lines()
    ours = [line for line in lines if line["text"] in words]
    return ours[:-1]


def median_characters(path: Path) -> float:
    """The median number of characters (spaces counted) on a full line of `PROSE` in the PDF at `path`."""
    return statistics.median(len(line["text"]) for line in body_lines(path))


def saved_prose(tmp_path: Path, brand: tb.Brand, name: str = "m.pdf") -> Path:
    """`PROSE` as a report in `brand` saved as a PDF in `tmp_path`."""
    report = tb.Report("Measure", brand=brand, title_block="plain")
    report.add(PROSE)
    assert report.save(tmp_path / name) == []
    return tmp_path / name


def test_the_built_in_themes_body_text_runs_near_70_characters_a_line(tmp_path):
    """Bringhurst: 66 is ideal; 45 to 75 is comfortable; WCAG 1.4.8 (AAA) asks for at most 80."""
    path = saved_prose(tmp_path, tb.Brand.load())
    assert 65 <= median_characters(path) <= 75


@pytest.mark.parametrize("measure", [45, 70, 100])
def test_a_kits_measure_is_the_characters_a_line_of_its_body_text_holds(measure, tmp_path):
    path = saved_prose(tmp_path, tb.Brand.load().replace({"page": {"measure": measure}}))
    assert median_characters(path) == pytest.approx(measure, rel=0.1)


def test_running_text_is_centred_on_the_page(tmp_path):
    """Left margin and right margin of the widest line differ by less than the ragged edge's slack (a word)."""
    lines = body_lines(saved_prose(tmp_path, tb.Brand.load()))
    left = min(line["x0"] for line in lines)
    right = A4_WIDTH * MM - max(line["x1"] for line in lines)
    assert left > tb.Brand.load().space("margin", "page") * MM + 20  # narrower than the margins alone leave
    assert 0 <= right - left <= 20


def test_a_measure_wider_than_the_text_leaves_it_between_the_margins(tmp_path):
    brand = tb.Brand.load().replace({"page": {"measure": 300}})
    lines = body_lines(saved_prose(tmp_path, brand))
    margin = brand.space("margin", "page") * MM
    assert min(line["x0"] for line in lines) == pytest.approx(margin, abs=2)
    assert max(line["x1"] for line in lines) <= A4_WIDTH * MM - margin + 1


def test_in_columns_the_column_is_the_measure_and_the_measure_does_not_apply(tmp_path):
    """A two-column page's columns are about 80 mm, 48 characters of the built-in theme: a measure of 30 narrows
    neither them nor the summary above them, which keeps the page's whole text width."""
    brand = tb.Brand.load().replace({"page": {"measure": 30, "columns": 2}})
    lines = body_lines(saved_prose(tmp_path, brand))
    assert median_characters(saved_prose(tmp_path, brand, "n.pdf")) > 40
    assert min(line["x0"] for line in lines) == pytest.approx(brand.space("margin", "page") * MM, abs=1)


def test_blocks_keep_the_whole_text_width_while_running_text_is_narrowed(tmp_path):
    """A row of four metric tiles and a figure fit the text's full width as before; the paragraphs around them run in
    the measure: nothing that fit before the measure stops fitting."""
    brand = tb.Brand.load()
    full = (A4_WIDTH - 2 * brand.space("margin", "page")) * MM
    wide = Recorder()
    report = tb.Report("Fits", brand=brand, title_block="plain")
    report.add(
        PROSE,
        tb.metrics(*(tb.metric("99.96 %", "availability", change="+0.03 pt") for _ in range(4))),
        tb.table([{"Quay": "North", "Ships": 140}], caption="Ships"),
        tb.note("A note.", title="Note"),
        tb.figure(wide),
        PROSE,
    )
    assert report.save(tmp_path / "f.pdf") == []  # no tile wider than its place
    assert wide.widths == pytest.approx([full])
    with pdfplumber.open(tmp_path / "f.pdf") as pdf:
        lines = pdf.pages[0].extract_text_lines()
    tiles = next(line for line in lines if "availability" in line["text"])
    prose = [line for line in lines if line["text"] in PROSE]
    assert tiles["x1"] - tiles["x0"] > max(line["x1"] - line["x0"] for line in prose) + 40  # wider than the text
    assert min(line["x0"] for line in prose) > tiles["x0"] + 20


def test_an_svg_image_with_an_empty_style_attribute_is_a_picture_in_the_web_page(tmp_path):
    (tmp_path / "plain.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" style=""><text style="" y="5">Hi</text></svg>',
        encoding="utf-8",
    )
    report = tb.Report("A picture")
    report.add(tb.image(tmp_path / "plain.svg", alt="A greeting"))
    report.save(tmp_path / "r.html")
    assert "A greeting" in (tmp_path / "r.html").read_text(encoding="utf-8")
