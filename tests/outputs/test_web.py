"""A report saved as HTML (`Report.save("x.html")`), read as a browser reads it: it parses without an error, ids are
unique, every image has alternative text, all the report's words are in it, it loads nothing from the network, it
carries the brand's modes and only the brand's colours, and user text stays text.

Oracle: html5lib, strict (the WHATWG parsing algorithm; every parse error fails).
"""

import base64
import csv
import hashlib
import io
import json
import re
import struct
import urllib.parse
import xml.etree.ElementTree as ElementTree
import zlib
from pathlib import Path
from typing import Any

import altair as alt
import pdfplumber
import pytest

import tabard as tb
from tabard.engine import chart_scripts, font_characters

SVG = "{http://www.w3.org/2000/svg}"


def png() -> bytes:
    """A white PNG of one pixel, built by the PNG specification: the signature, then IHDR, IDAT and IEND chunks, each
    its length, type, data and CRC-32."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)  # 1 by 1, 8 bits, truecolour, no interlace
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\xff\xff"))
        + chunk(b"IEND", b"")
    )


class Shape:
    """A figure that draws a box with a clip path (an id of its own, and a reference to it) and a label, and keeps each
    (mode, medium, width) it was drawn for."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, float]] = []

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        self.calls.append((mode, medium, width_pt))
        return tb.Drawing(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="30pt">'
            '<defs><clipPath id="edge"><rect width="10" height="10"/></clipPath></defs>'
            f'<rect clip-path="url(#edge)" width="10" height="10" fill="{brand.color("primary", mode)}"/>'
            '<text x="12" y="10" font-size="10">Sorting desk</text></svg>'
        )


def a_report(folder: Path, brand: tb.Brand | Path | None = None) -> tb.Report:
    """A report holding every kind of block, two figures that use the same id inside, and two images."""
    (folder / "photo.png").write_bytes(png())
    (folder / "plan.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 4"><rect width="10" height="4"/></svg>',
        encoding="utf-8",
    )
    report = tb.Report("Harbour review", subtitle="Tides and berths", author="Harbour office", date="Q3", brand=brand)
    report.add(
        tb.metrics(tb.metric("412", "vessels", change="+12"), tb.metric("97 %", "berths filled")),
        tb.note("Dredging finished **early**.", kind="danger", title="Watch"),
        "## Berths {#berths}",
        "The *north* quay took `lighters`; see [berths](#berths) and [the office](https://example.test/office).",
        tb.table([{"Quay": "North", "Ships": 140}, {"Quay": "South", "Ships": 272}], caption="Ships per quay"),
        tb.columns(tb.card("Keep", "Pilots stay aboard."), tb.card("Change", "Tugs book online.")),
        "- buoys repainted\n- lamps replaced\n\n1. survey\n2. report",
        "> Calm water ahead.",
        "```\nberth = 7\n```",
        "---",
        tb.figure(Shape(), caption="The quay"),
        tb.figure(Shape()),
        tb.image(folder / "photo.png", alt="The north quay at dawn", caption="North quay"),
        tb.image(folder / "plan.svg", alt="A plan of the berths"),
    )
    return report


WORDS = [
    "Harbour review", "Tides and berths", "Harbour office", "Q3", "412", "vessels", "+12", "97 %", "berths filled",
    "Danger", "Watch", "Dredging finished early.", "Berths", "north", "lighters", "the office", "Quay", "Ships",
    "North", "140", "South", "272", "Ships per quay", "Keep", "Pilots stay aboard.", "Change", "Tugs book online.",
    "buoys repainted", "lamps replaced", "survey", "report", "Calm water ahead.", "berth = 7", "Sorting desk",
    "The quay", "North quay",
]  # fmt: skip


@pytest.fixture
def saved(tmp_path, page):
    """The every-block report saved as HTML, parsed."""
    assert a_report(tmp_path).save(tmp_path / "report.html") == []
    return page(tmp_path / "report.html")


def test_the_page_parses_and_its_ids_are_unique(saved):
    ids = saved.ids
    assert ids
    assert sorted(name for name in set(ids) if ids.count(name) > 1) == []


def test_every_reference_inside_a_drawing_names_an_id_of_the_page(saved):
    references = [found for value in saved.addresses for found in re.findall(r"^#(.+)$", value)]
    assert "berths" in references
    assert set(references) <= set(saved.ids)


class Scoped:
    """A figure whose style sheet scopes its rules by its own ids, as Mermaid's does (`#tile .box { ... }`), and
    colours with hex values that read like ids."""

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        return tb.Drawing(
            f'<svg xmlns="http://www.w3.org/2000/svg" id="tile" width="{width_pt}pt" height="20pt">'
            "<style>#tile .box { fill: #abcdef; } #mark{stroke:#fedcba}</style>"
            '<rect class="box" width="10" height="10"/><rect id="mark" x="12" width="10" height="10"/></svg>'
        )


def test_every_id_a_drawings_style_sheet_selects_is_an_id_of_the_page(tmp_path, page):
    report = tb.Report("Tiles")
    report.add(tb.figure(Scoped()), tb.figure(Scoped()))
    assert report.save(tmp_path / "tiles.html") == []
    saved = page(tmp_path / "tiles.html")
    sheets = [style.text or "" for style in saved.all(f"{SVG}style")]
    selected = [name for sheet in sheets for name in re.findall(r"#([\w-]+)\s*[.{]", sheet)]
    assert len(selected) == 8  # two rules in each of two figures, each drawn light and dark
    assert set(selected) <= set(saved.ids)
    assert all("#abcdef" in sheet and "#fedcba" in sheet for sheet in sheets)  # colours are no ids


class Fetching:
    """A figure whose paint and style sheet ask for files elsewhere, in every way SVG and CSS can, and keep one in the
    drawing (`#edge`)."""

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        return tb.Drawing(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="20pt">'
            "<style>@import url(https://example.invalid/a.css); @import 'https://example.invalid/b.css';"
            " .box { fill: url( 'https://example.invalid/c.svg#p' ) } .own { clip-path: url(#edge) }</style>"
            '<defs><clipPath id="edge"><rect width="10" height="10"/></clipPath></defs>'
            '<rect class="box own" width="10" height="10" fill="url(https://example.invalid/d.svg#p)"'
            ' style="stroke: url(&quot;https://example.invalid/e.svg#p&quot;)"/></svg>'
        )


def test_a_drawing_asks_for_nothing_outside_the_page(tmp_path, page):
    report = tb.Report("Fetching")
    report.add(tb.figure(Fetching()))
    assert report.save(tmp_path / "fetching.html") == []
    saved = page(tmp_path / "fetching.html")
    assert "example.invalid" not in saved.source
    assert re.search(r"clip-path: url\(#[\w-]+edge\)", saved.source), "a reference inside the drawing stays"


def test_every_image_has_text_that_stands_in_for_it(saved):
    images = saved.all("img")
    assert len(images) == 2
    assert [image.get("alt") for image in images] == ["The north quay at dawn", "A plan of the berths"]


def test_every_word_of_the_report_is_in_the_page(saved):
    text = saved.text()
    assert [words for words in WORDS if words not in text] == []


def test_a_table_downloads_as_csv_with_a_formula_made_text(tmp_path, page):
    report = tb.Report("Ledger")
    rows = [{"Item": "=1+1", "Amount": "-5"}, {"Item": "Paper, A4", "Amount": "12"}]
    report.add(tb.table(rows, caption="Ledger lines"))
    report.save(tmp_path / "ledger.html")
    [link] = [found for found in page(tmp_path / "ledger.html").all("a") if found.get("class") == "download"]
    assert link.get("download") == "Ledger-lines.csv"
    head, _, body = link.get("href").partition(",")
    assert head == "data:text/csv;charset=utf-8"
    cells = list(csv.reader(io.StringIO(urllib.parse.unquote(body))))  # the oracle: Python's own CSV reader
    assert cells == [["Item", "Amount"], ["'=1+1", "-5"], ["Paper, A4", "12"]]  # a formula made text, -5 a number


def test_a_hard_line_break_is_a_break_inside_its_paragraph(tmp_path, page):
    report = tb.Report("Breaks")
    report.add("Harbour Ltd  \n12 Dock Road")
    report.save(tmp_path / "r.html")
    [paragraph] = [p for p in page(tmp_path / "r.html").all("p") if "Harbour" in (p.text or "")]
    assert (paragraph.text, [child.tag for child in paragraph], paragraph[0].tail) == (
        "Harbour Ltd",
        ["br"],
        "12 Dock Road",
    )


@pytest.mark.parametrize(
    ("items", "breaks"),
    [
        pytest.param(["One.", tb.page_break(), "Two."], ["One.", "Two."], id="what follows starts a printed page"),
        pytest.param(["One.", tb.page_break(), tb.page_break(), "Two."], ["One.", "Two."], id="two make one"),
        pytest.param(["One.", tb.page_break()], [], id="at the end, none"),
    ],
)
def test_a_page_break_starts_a_printed_page_and_shows_nothing(items, breaks, tmp_path, page):
    report = tb.Report("Breaks")
    report.add(*items)
    report.save(tmp_path / "r.html")
    read = page(tmp_path / "r.html")
    [main] = read.all("main")
    children = list(main)
    found = [
        (read.text(children[at - 1]), read.text(child), read.text(children[at + 1]), child.get("style"))
        for at, child in enumerate(children)
        if "page-break" in (child.get("class") or "")
    ]
    assert found == ([(*breaks[:1], "", *breaks[1:], "break-after: page")] if breaks else [])


def test_a_page_layouts_areas_come_in_reading_order_around_the_text(tmp_path, page):
    # a web page has no pages: the first page's areas above its flow come before the text, those under it after; a
    # later page's (its number) are for paper
    report = tb.Report("Berth fees for 2027", date="4 December 2026", layout="letter")
    report.place(sender="Fernhill Harbour Office", address="Ms A Reed  \nHarbour Ltd", company="Fernhill Harbour Ltd")
    report.add("Dear Ms Reed,")
    report.save(tmp_path / "r.html")
    read = page(tmp_path / "r.html")
    [body] = read.all("body")
    text = read.text(body)  # not the head's title
    said = ("Fernhill Harbour Office", "Ms A Reed", "4 December 2026", "Berth fees for 2027", "Dear Ms Reed,")
    places = [text.index(words) for words in (*said, "Fernhill Harbour Ltd")]
    assert places == sorted(places)
    assert read.having("class", "title-block") == [], "no title block: the subject is an area"
    assert [area.get("data-area") for area in read.having("class", "area")] == [
        "sender", "address", "date", "subject", "company",
    ]  # fmt: skip


def test_the_page_loads_nothing_from_the_network(saved):
    assert [address for address in saved.addresses if not address.startswith(("#", "data:"))] == [
        "https://example.test/office"
    ]
    assert "<script src" not in saved.source
    assert "<link" not in saved.source
    # nor can a picture's CSS make it: the page's policy lets it load only its own text and data: URIs
    assert saved.policy["default-src"] == {"'none'"}
    assert set().union(*saved.policy.values()) <= {"'none'", "'unsafe-inline'", "'unsafe-eval'", "data:"}


def test_headings_step_down_from_the_title(saved):
    assert [element.tag for element in saved.root.iter() if re.fullmatch(r"h[1-6]", str(element.tag))] == ["h1", "h2"]


def test_a_figure_is_drawn_for_the_pages_width_in_each_mode(tmp_path):
    figure = Shape()
    report = tb.Report("Figures")
    report.add(tb.figure(figure))
    report.save(tmp_path / "report.html")
    brand = tb.Brand.load()
    measure = (210 - 2 * brand.space("margin", "page")) * 72 / 25.4  # A4 is 210 mm wide (ISO 216)
    drawn = {(mode, medium) for mode, medium, width in figure.calls if width == pytest.approx(measure)}
    assert {("light", "page"), ("dark", "page")} <= drawn


def test_without_a_mode_the_page_carries_both_and_a_switch_and_opens_in_the_readers_own(tmp_path, page):
    a_report(tmp_path).save(tmp_path / "report.html")
    saved = page(tmp_path / "report.html")
    assert saved.root.get("data-mode") is None
    assert len(saved.having("class", "for-light")) == len(saved.having("class", "for-dark")) == 2
    assert "prefers-color-scheme: dark" in saved.css
    assert [button.get("data-action") for button in saved.all("button")] == ["mode"]


@pytest.mark.parametrize(("mode", "other"), [("light", "dark"), ("dark", "light")])
def test_a_mode_asked_for_is_the_only_one_the_page_carries(mode, other, tmp_path, page):
    a_report(tmp_path).save(tmp_path / "report.html", mode=mode)
    saved = page(tmp_path / "report.html")
    brand = tb.Brand.load()
    assert saved.root.get("data-mode") == mode
    assert len(saved.having("class", f"for-{mode}")) == 2
    assert saved.having("class", f"for-{other}") == []
    assert saved.all("button") == []
    assert "prefers-color-scheme" not in saved.css
    assert brand.color("background", other) not in saved.css.upper()


def test_a_light_only_kit_gives_a_light_page_without_a_switch(tmp_path, page, light_only_kit):
    a_report(tmp_path, brand=light_only_kit(tmp_path / "kit")).save(tmp_path / "report.html")
    saved = page(tmp_path / "report.html")
    assert saved.having("class", "for-dark") == []
    assert saved.all("button") == []
    assert "prefers-color-scheme" not in saved.css


def test_every_colour_of_the_stylesheet_is_the_brands(tmp_path, page, colors_of, light_only_kit):
    kit = tb.Brand.load(light_only_kit(tmp_path / "fernhill"))
    for name, brand in {"theme": tb.Brand.load(), "kit": kit}.items():
        (tmp_path / name).mkdir()
        a_report(tmp_path / name, brand=brand).save(tmp_path / name / "report.html")
        used = {color.upper() for color in re.findall(r"#[0-9A-Fa-f]{6}\b", page(tmp_path / name / "report.html").css)}
        assert used
        assert used <= colors_of(brand.plain), name  # a report's look by default


def test_every_colour_of_a_page_with_diagrams_and_a_chart_is_the_brands(tmp_path, light_only_kit, colors_of, colors_in):
    """The markup and style sheets outside scripts (a script's own defaults are never drawn): a Mermaid sequence, a
    diagram of tabard's own, a chart, and the page around them."""
    brand = tb.Brand.load(light_only_kit(tmp_path / "fernhill"))
    own = tb.Diagram("Returns", flow="right")
    own.link(own.add("Return box", icon="inbox"), own.add("Shelves", highlight=True), "scan")
    report = tb.Report("Harbour review", brand=brand)
    report.add(
        tb.figure(tb.Diagram.from_mermaid("sequenceDiagram\n  Note over A,B: Berth\n  A->>B: moor\n  B-->>A: done")),
        tb.figure(own),
        tb.figure(
            alt.Chart(alt.Data(values=[{"quay": "North", "ships": 140}])).mark_bar().encode(x="quay:N", y="ships:Q")
        ),
    )
    assert report.save(tmp_path / "report.html") == []
    found = colors_in((tmp_path / "report.html").read_text(encoding="utf-8"))
    assert found - colors_of(brand) - colors_of(brand.plain) == set()


def test_the_summary_is_a_section_of_its_own_before_the_report(tmp_path, page):
    report = tb.Report("Summary first")
    report.add("## Introduction", "Words of the report.")
    report.summary("The short of it.")
    report.save(tmp_path / "report.html")
    saved = page(tmp_path / "report.html")
    [section] = saved.having("class", "summary")
    assert section.tag == "section"
    assert saved.text(section) == "The short of it."
    assert saved.text().index("The short of it.") < saved.text().index("Introduction")


def test_the_same_report_gives_the_same_bytes(tmp_path):
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        a_report(tmp_path / name).save(tmp_path / name / "report.html")
    digests = {hashlib.sha256((tmp_path / name / "report.html").read_bytes()).hexdigest() for name in ("one", "two")}
    assert len(digests) == 1


HOSTILE = "</script><script>alert(1)</script> <b>bold</b> \" ' & <!--"


def test_user_text_stays_text(tmp_path, page):
    report = tb.Report(HOSTILE, subtitle=HOSTILE)
    report.add(tb.note("A note.", title=HOSTILE), tb.table([[HOSTILE]], columns=[HOSTILE], caption=HOSTILE))
    report.save(tmp_path / "report.html")
    saved = page(tmp_path / "report.html")
    # the page's <title>, the heading, the subtitle, the note's title, the column, the cell and the caption
    assert saved.text().count(" ".join(HOSTILE.split())) == 7
    assert saved.all("b") == []
    assert len(saved.all("script")) == 1


def test_a_fonts_family_name_stays_a_name_in_the_stylesheet(tmp_path, page, light_only_kit):
    """A kit's font file names its own family: one that would end the stylesheet stays a name inside it."""
    kit = light_only_kit(tmp_path / "kit")
    mono = kit / "fonts" / "Mono.ttf"
    family, hostile = "Courier Prime", "x</style><b>".ljust(13)  # the same length: the font's tables keep their places
    data = mono.read_bytes()
    for encoding in ("utf-16-be", "latin-1"):  # the font's name records, Windows and Macintosh
        data = data.replace(family.encode(encoding), hostile.encode(encoding))
    mono.write_bytes(data)
    report = tb.Report("Fonts", brand=tb.Brand.load(kit))
    report.add("Some `code`.")
    report.save(tmp_path / "report.html")
    saved = page(tmp_path / "report.html")
    assert saved.all("b") == []
    assert len(saved.all("script")) == 1


SHIPS = [{"quay": "North quay", "ships": 140}, {"quay": "South quay", "ships": 272}]


def test_a_chart_is_drawn_live_by_the_scripts_that_drew_it_carried_once(tmp_path, page):
    """Each chart, in each mode, carries its spec; the page carries the scripts the static chart was drawn with (the
    engine's) once, however many charts it has, and loads nothing."""
    chart = alt.Chart(alt.Data(values=SHIPS)).mark_bar().encode(x="ships:Q", y="quay:N", tooltip=["ships:Q"])
    report = tb.Report("Ships")
    report.add(chart, chart.mark_point())
    assert report.save(tmp_path / "ships.html") == []
    saved = page(tmp_path / "ships.html")
    live = saved.having("data-live", "vega-lite")
    assert len(live) == 4  # two charts, two modes
    for drawing in live:
        [metadata] = drawing.iter(f"{SVG}metadata")
        assert json.loads(metadata.text or "")["data"]["values"] == SHIPS
    sources = [element.text for element in saved.all("script")]
    assert [sources.count(source) for source in chart_scripts()] == [1, 1, 1]
    assert [address for address in saved.addresses if not address.startswith(("#", "data:"))] == []


def test_a_page_without_a_chart_carries_none_of_their_scripts(saved):
    assert [source for source in chart_scripts() if source in saved.source] == []


def test_text_in_a_chart_stays_text(tmp_path, page):
    chart = alt.Chart(alt.Data(values=[{"quay": HOSTILE, "ships": 1}])).mark_bar().encode(x="ships:Q", y="quay:N")
    report = tb.Report("Ships")
    report.add(chart)
    report.save(tmp_path / "ships.html")
    saved = page(tmp_path / "ships.html")
    assert saved.all("b") == []
    assert len(saved.all("script")) == 1 + len(chart_scripts()) + 1  # the switch's, the engine's, the live charts'
    [metadata, _] = saved.all(f"{SVG}metadata")
    assert json.loads(metadata.text or "")["data"]["values"][0]["quay"] == HOSTILE


def test_a_cell_is_in_its_tone_and_strong_in_the_html(tmp_path, page):
    report = tb.Report("Cells")
    report.add(tb.table([[tb.cell("Late", tone="danger", strong=True), "Early"]], columns=["State", "Other"]))
    assert report.save(tmp_path / "cells.html") == []
    saved = page(tmp_path / "cells.html")
    late, early = saved.all("td")
    assert "--table-danger" in late.get("style", "")
    assert [child.tag for child in late] == ["strong"]
    assert late[0].text == "Late"
    assert early.get("style") is None
    assert len(early) == 0
    assert "--table-danger:" in saved.css, "the brand's colour for the tone is a property of the page"


def test_markdown_cells_are_runs_in_the_html(tmp_path, page):
    report = tb.Report("Cells")
    rows = [["**Late** [log](https://example.test/log)", "`cost`"], ["a < b", "*soon*"]]
    report.add(tb.table(rows, columns=["State", "Other"], markdown=True))
    assert report.save(tmp_path / "cells.html") == []
    late, cost, literal, soon = page(tmp_path / "cells.html").all("td")
    assert [child.tag for child in late] == ["strong", "a"]
    assert late[1].get("href") == "https://example.test/log"
    assert [child.tag for child in cost] == ["code"]
    assert [child.tag for child in soon] == ["em"]
    assert (literal.text, len(literal)) == ("a < b", 0), "text stays text"


MATH = "{http://www.w3.org/1998/Math/MathML}"


@pytest.fixture
def paper_page(page, tmp_path):
    """The HTML of a report with inline maths, a numbered display equation, one Typst cannot give as MathML (an
    overline), a citation and the bibliography."""
    (tmp_path / "refs.bib").write_text(
        "@article{adams2005, author = {Adams, Ann}, title = {On creep}, journaltitle = {J. Mat.}, "
        "volume = {7}, pages = {1--9}, date = {2005}}",
        encoding="utf-8",
    )
    report = tb.Report("Creep", bibliography=tmp_path / "refs.bib", citation_style="apa")
    report.add("Creep follows Norton's law [@adams2005], $dot(epsilon) = A sigma^n$ and the mean $overline(x)$.")
    report.add(tb.equation("sigma = sqrt(3/2 s)", label="eq:vm"), "Using @eq:vm.", tb.references())
    report.save(tmp_path / "p.html")
    return page(tmp_path / "p.html")


def test_an_equation_is_mathml_with_its_number_and_the_text_reads_the_reference(paper_page):
    display = [math for math in paper_page.all(f"{MATH}math") if math.get("display") == "block"]
    assert len(display) == 1
    assert display[0].find(f"{MATH}msqrt") is not None  # MathML Core: a square root
    assert paper_page.text(paper_page.having("class", "equation")[0]).endswith("(1)")
    assert "Using Eq. (1)." in paper_page.text()
    assert "(Adams, 2005)" in paper_page.text()


def test_an_equation_typst_cannot_export_as_mathml_is_a_picture_named_by_its_source(paper_page):
    [picture] = [svg for svg in paper_page.all(f"{SVG}svg") if svg.get("role") == "img"]
    assert picture.get("aria-label") == "overline(x)"
    assert "currentColor" in ElementTree.tostring(picture, encoding="unicode")


def test_the_page_carries_the_math_font_with_its_square_root_sign(paper_page):
    assert "STIX Two Math" in paper_page.css
    assert "math { font-family: var(--font-math)" in paper_page.css


def test_columns_run_the_content_in_columns_on_a_wide_screen_and_a_wide_block_spans_them(tmp_path, page):
    inside, across, summary = Shape(), Shape(), Shape()
    report = tb.Report("Paper", columns=2)
    report.summary("Abstract.", tb.figure(summary))
    report.add("Text.", tb.figure(inside, caption="In a column"), tb.figure(across, caption="Across", wide=True))
    report.save(tmp_path / "report.html")
    saved = page(tmp_path / "report.html")
    brand = tb.Brand.load()
    full = (210 - 2 * brand.space("margin", "page")) * 72 / 25.4  # A4 is 210 mm wide (ISO 216)
    column = (full - brand.page.gutter * 72 / 25.4) / 2
    widths = [sorted({width for _, _, width in figure.calls}) for figure in (inside, across, summary)]
    assert widths == [pytest.approx([column]), pytest.approx([full]), pytest.approx([full])]
    main = next(iter(saved.all("main")))
    spanning = [child for child in main if child.get("data-wide") is not None]
    assert [[c.text for c in child.iter("figcaption")] for child in spanning] == [["Across"]]  # not the column one
    assert not any(child.get("data-wide") is not None for child in saved.all("section"))  # the summary is no wide block
    assert "column-count: var(--columns)" in saved.css
    assert "column-span: all" in saved.css


def test_a_report_in_one_column_has_no_columns_in_its_page(tmp_path, page):
    report = tb.Report("Paper")
    report.add("Text.", tb.figure(Shape(), caption="Across", wide=True))
    report.save(tmp_path / "report.html")
    saved = page(tmp_path / "report.html")
    assert "column-count" not in saved.css
    assert saved.having("data-wide", "") == []


@pytest.mark.parametrize("kind", ["figure", "table"])
def test_maths_in_a_caption_is_mathml_in_the_page(kind, page, tmp_path):
    """The original case: `$10^(-4)$` in a caption was text with its dollar signs."""
    block: Any
    if kind == "figure":
        fig, ax = tb.chart()
        ax.plot([1, 2, 3], [1, 4, 9])
        block, tag = tb.figure(fig, caption="Stops at $10^(-4)$ in @fig:x.", label="fig:x"), "figcaption"
    else:
        block, tag = tb.table([{"k": "v"}], caption="Stops at $10^(-4)$ in @tbl:x.", label="tbl:x"), "caption"
    report = tb.Report("Reproduction")
    report.add(block)
    report.save(tmp_path / "x.html")
    [caption] = page(tmp_path / "x.html").all(tag)
    assert [math.find(f"{MATH}msup") is not None for math in caption.iter(f"{MATH}math")] == [True]
    assert "$" not in "".join(caption.itertext())
    assert "".join(caption.itertext()).endswith(" in " + ("Fig. 1." if kind == "figure" else "Table 1."))


def test_an_ordered_list_starts_at_its_number_and_one_from_one_has_no_start(tmp_path):
    report = tb.Report("Steps", layout="report-plain")
    report.add("7. fetch the lines\n8. cast off\n\nThen:\n\n1. hoist the sail")
    assert report.save(tmp_path / "steps.html") == []
    page = (tmp_path / "steps.html").read_text(encoding="utf-8")
    assert page.count('<ol start="7" data-prose><li><p>fetch the lines</p></li><li><p>cast off</p></li></ol>') == 1
    assert page.count("<ol data-prose><li><p>hoist the sail</p></li></ol>") == 1


def band_kit(folder: Path, art: str, color: str, top: str = "") -> tb.Brand:
    """A made-up kit with both modes and a page layout `banded` whose title, in `color`, and flow sit as `art` (the
    layout's `[[art]]` tables) says."""
    files = {
        "tabard.toml": 'name = "Quay"\n[colors.light]\nprimary = "#1F7A8C"\n[colors.dark]\nprimary = "#7FD1E0"\n'
        '[layout]\npaths = ["layouts"]\n[[art.page]]\nshape = "rect"\ncolor = "sunken"\nbox = [0, 0, 1, 0.2]\n',
        "layouts/banded.toml": (
            'format = 1\nmedium = "page"\ndescription = "The title on a band, the flow under it."\n' + top + art + "\n"
            '[areas.title]\ntakes = "report"\nshow = ["title"]\nbox = [20, 20, 170, 30]\n'
            f'color = "{color}"\n'
            '[areas.body]\ntakes = "flow"\nbox = [20, 70, -20, -20]\n'
        ),
    }
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    return tb.Brand.load(folder)


def banded_page(tmp_path: Path, page, art: str, color: str, top: str = ""):
    """A report in layout `banded` of `band_kit` (art `art`, title in `color`), saved as HTML and parsed."""
    report = tb.Report(
        "Berth fees for 2027", brand=band_kit(tmp_path / "kit", art, color, top), layout="banded", plain=False
    )
    report.add("Hold the inner berths at this year's rates.")
    assert report.save(tmp_path / "r.html") == []
    return page(tmp_path / "r.html")


BAND = '[[art]]\nshape = "rect"\ncolor = "primary"\nbox = [0, 0, 210, 60]\n'


def test_a_title_on_a_band_of_the_layouts_art_sits_in_the_bands_colour_in_each_mode(tmp_path, page):
    # the title's colour (on-primary) is chosen for the band: the band is on the page, behind the areas it holds, in
    # the colour role the page defines for each mode
    saved = banded_page(tmp_path, page, BAND, "on-primary")
    [band] = saved.having("class", "band")
    assert "var(--color-primary)" in band.get("style", "")
    assert [area.get("data-area") for area in band.iter() if area.get("data-area")] == ["title"]
    brand = tb.Brand.load(tmp_path / "kit")
    for mode in ("light", "dark"):
        assert f"--color-primary: {brand.color('primary', mode)}" in saved.css


def test_art_that_is_no_band_is_drawn_once_from_the_top_in_each_mode(tmp_path, page):
    # a circle holds no area: it is decoration, in its box as a share of the paper, in each mode's colour
    circle = '[[art]]\nshape = "circle"\ncolor = "primary"\nbox = [196, 200, 10, 10]\nopacity = 0.5\n'  # past the flow
    saved = banded_page(tmp_path, page, circle, "text")
    assert saved.having("class", "band") == []
    brand = tb.Brand.load(tmp_path / "kit")
    for mode in ("light", "dark"):
        [layer] = [one for one in saved.having("class", f"for-{mode}") if "once" in (one.get("class") or "").split()]
        [piece] = list(layer)
        style = dict(part.split(": ", 1) for part in (piece.get("style") or "").split("; ") if part)
        assert style["background-color"].upper() == brand.color("primary", mode).upper()
        assert style["opacity"] == "0.5"
        assert style["border-radius"] == "50%"
        assert [float(style[name].rstrip("%")) for name in ("left", "top", "width", "height")] == pytest.approx(
            [100 * 196 / 210, 100 * 200 / 297, 100 * 10 / 210, 100 * 10 / 297], abs=0.001
        )


@pytest.mark.parametrize(
    ("top", "layers"),
    [
        pytest.param("", 1, id="a layout takes the kit's page art, once for each mode"),
        pytest.param("kit-art = false\n", 0, id="kit-art = false: none of the kit's art under the page"),
    ],
)
def test_the_kits_page_art_is_drawn_unless_the_first_pages_layout_has_none(top, layers, tmp_path, page):
    saved = banded_page(tmp_path, page, BAND, "on-primary", top)
    kits = [one for one in saved.having("class", "art") if "once" not in (one.get("class") or "").split()]
    assert len(kits) == 2 * layers


def test_a_band_below_full_opacity_is_the_mix_of_its_colour_and_the_pages_ground(tmp_path, page):
    thin = BAND.replace("box = [0, 0, 210, 60]", "opacity = 0.97\nbox = [0, 0, 210, 60]")
    [band] = banded_page(tmp_path, page, thin, "on-primary").having("class", "band")
    assert (
        band.get("style") == "background-color: color-mix(in srgb, var(--color-primary) 97%, var(--color-background))"
    )


WORDMARK = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 12" width="80" height="12">'
    '<text x="0" y="10" font-family="Lexend" font-size="10">Zqxjk</text></svg>'
)


def carried_letters(svg: str, family: str) -> set[str]:
    """The letters of the font `family` that the SVG picture `svg` carries, in its `@font-face`."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    [faces] = root.iter(f"{SVG}style")
    [font] = re.findall(rf'font-family: "{family}"; src: url\(data:font/woff2;base64,([^)]+)\)', faces.text or "")
    return set(font_characters(base64.b64decode(font)))


def img_picture(page_source: str) -> str:
    """The one SVG picture (`<img>`) of the page, decoded."""
    [data] = re.findall(r'<img [^>]*src="data:image/svg\+xml;base64,([^"]+)"', page_source)
    return base64.b64decode(data).decode()


def test_the_text_of_a_logo_svg_carries_the_kit_font_it_is_set_in(tmp_path, page, light_only_kit):
    """Brands.md: text in a logo SVG is set in the kit's fonts. A logo is an `<img>`, which cannot reach the page's
    `@font-face`, so the picture carries the font itself, cut down to the letters it needs."""
    kit = light_only_kit(
        tmp_path / "kit",
        '\n[logos]\nmark = "logos/mark.svg"\n\n[page]\nlogo = "top-left"\ntitle = "plain"\n',
        **{"logos/mark.svg": WORDMARK},
    )
    report = tb.Report("Ships", brand=kit)
    report.add("Words of the report.")
    assert report.save(tmp_path / "r.html") == []
    assert set("Zqxjk") <= carried_letters(img_picture(page(tmp_path / "r.html").source), "Lexend")


def test_the_text_of_an_svg_image_carries_the_kit_font_it_is_set_in(tmp_path, page, light_only_kit):
    """An image is an `<img>` too: it cannot reach the page's `@font-face`, so the picture carries the font."""
    picture = tmp_path / "word.svg"
    picture.write_text(WORDMARK, encoding="utf-8")
    report = tb.Report("Ships", brand=light_only_kit(tmp_path / "kit"))
    report.add(tb.image(picture, alt="A word", caption="A picture"))
    assert report.save(tmp_path / "r.html") == []
    assert set("Zqxjk") <= carried_letters(img_picture(page(tmp_path / "r.html").source), "Lexend")


def test_the_text_of_kit_art_carries_the_kit_font_it_is_set_in(tmp_path, page, light_only_kit):
    """Art is a CSS background, an image too: the sheet holds each SVG piece, which carries the font."""
    kit = light_only_kit(
        tmp_path / "kit",
        '\n[page]\ntitle = "cover"\n\n[[art.cover]]\nasset = "art/word.svg"\nbox = [0, 0, 1, 0.2]\n',
        **{"art/word.svg": WORDMARK},
    )
    report = tb.Report("Ships", brand=kit)
    report.add("Words of the report.")
    assert report.save(tmp_path / "r.html") == []
    [sheet] = re.findall(
        r'class="art for-light"[^>]*url\(data:image/svg\+xml;base64,([^)]+)\)', page(tmp_path / "r.html").source
    )
    [piece] = ElementTree.fromstring(base64.b64decode(sheet)).iter(f"{SVG}image")  # noqa: S314  (our own output)
    drawn = base64.b64decode((piece.get("href") or "").removeprefix("data:image/svg+xml;base64,")).decode()
    assert set("Zqxjk") <= carried_letters(drawn, "Lexend")


def test_the_text_of_an_svg_image_with_markers_is_set_in_the_page_font_it_carries(tmp_path, page, light_only_kit):
    """With markers the image is drawn inline, so its text is the page's: the page's fonts must hold its letters."""
    picture = tmp_path / "word.svg"
    picture.write_text(WORDMARK, encoding="utf-8")
    report = tb.Report("Ships", brand=light_only_kit(tmp_path / "kit"))
    report.add(tb.image(picture, alt="A word", markers=[tb.marker(x=0.5, y=0.5, label="1", note="Middle")]))
    assert report.save(tmp_path / "r.html") == []
    saved = page(tmp_path / "r.html")
    assert ["".join(text.itertext()) for text in saved.all(f"{SVG}text") if "Zqxjk" in "".join(text.itertext())] == [
        "Zqxjk"
    ]
    fonts = re.findall(r"url\(data:font/woff2;base64,([^)]+)\)", saved.css)
    assert set("Zqxjk") <= set().union(*(set(font_characters(base64.b64decode(font))) for font in fonts))


def test_running_text_at_the_top_of_the_page_is_no_wider_than_the_measure_and_blocks_are_not_narrowed(tmp_path, page):
    """`--prose` (points; its max-width scales with the reader's text size) is the width the PDF sets running text in;
    only the report's own paragraphs, headings, lists and quotes carry it, not a note's, a card's or a table's."""
    widths = {}
    for measure in (45, 70):
        brand = tb.Brand.load().replace({"page": {"measure": measure}})
        report = tb.Report("Measure", brand=brand, title_block="plain")
        report.add(
            "## Heading", "A paragraph of words. " * 120, "- one\n- two", "> quoted",
            tb.note("In a note.", title="Note"), tb.table([{"a": 1}]),
        )  # fmt: skip
        assert report.save(tmp_path / f"{measure}.html", tmp_path / f"{measure}.pdf") == []
        source = (tmp_path / f"{measure}.html").read_text(encoding="utf-8")
        widths[measure] = float(re.search(r"--prose: ([\d.]+);", source)[1])  # type: ignore[index]
        with pdfplumber.open(tmp_path / f"{measure}.pdf") as pdf:
            lines = pdf.pages[0].extract_text_lines()
        left = min(line["x0"] for line in lines if line["text"].startswith("A paragraph"))
        assert widths[measure] == pytest.approx(pdf.pages[0].width - 2 * left, abs=4)
        saved = page(tmp_path / f"{measure}.html")
        marked = [element for element in saved.root.iter() if "data-prose" in element.attrib]
        assert [element.tag for element in marked] == ["h2", "p", "ul", "blockquote"]
        assert all("data-prose" not in str(element.attrib) for element in saved.all("aside"))
    assert widths[45] / widths[70] == pytest.approx(45 / 70, rel=0.05)
