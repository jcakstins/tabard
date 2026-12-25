"""`tabard.Document` through its public API: a page per call in a page layout without a flow, its areas filled by
name; its paper (a format, else what its first layout is drawn for), a layout drawn for one paper scaled to another;
and a print shop's options: a bleed, crop marks, pages set side by side on a sheet, fronts and backs for duplex.

Oracles are independent of tabard: pypdf reads each page's size and where its text landed; the sizes are the standards'
(ISO 216 A4 and A2, a business card 85 by 55 mm) and hand arithmetic in millimetres; a page drawn as pixels (PNG, or
the PDF drawn by Typst's own reader) is read for its colours where a ground or a crop mark must be.
"""

import io
import re
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
from PIL import Image as PILImage
from pptx import Presentation
from pypdf import PdfReader

import tabard as tb
from tabard import engine
from tabard.blocks import Image

MM = 72 / 25.4  # points per millimetre
PPI = 144  # a PNG page's resolution where a test measures it: a pixel is 0.18 mm
CARD = (85, 55)  # millimetres: the European business card
FOLDER = ".tabard/layouts"

FRONT = """\
format = 1
medium = "page"
description = "A tag's front: a name, a line under it, the date at the foot."
paper = "business-card"

[areas.name]
takes = "text"
box = [6, 8, -6, 12]
size = "heading"

[areas.line]
takes = "text"
box = [6, 24, -6, 8]
size = "caption"
optional = true

[areas.when]
takes = "report"
show = ["date"]
box = [6, -12, -6, 6]
size = "label"
"""

BACK = """\
format = 1
medium = "page"
description = "A tag's back: the kit's colour edge to edge, a word on it."
paper = "business-card"
background = "primary"

[areas.word]
takes = "text"
box = [6, 20, -6, 12]
color = "on-primary"
"""

POSTER = """\
format = 1
medium = "page"
description = "A poster drawn on A4: its headline."
paper = "a4"

[areas.headline]
takes = "text"
box = [20, 30, -20, 40]
size = "title"
"""


SWATCH = """\
format = 1
medium = "page"
description = "A card that is one picture, edge to edge."
paper = "business-card"

[areas.picture]
takes = "image"
box = [0, 0, 85, 55]
"""

LABEL = """\
format = 1
medium = "page"
description = "A label drawn for any paper: its boxes in millimetres as they are."

[areas.word]
takes = "text"
box = [10, 10, 60, 20]
"""


MARKED = """\
format = 1
medium = "page"
description = "A card: two marks of the layout's own, a name in points, a logo by its name."
paper = "business-card"

[[art]]                    # 10 mm in, 40 mm down, 20 by 6 mm
shape = "rect"
color = "#C03020"
box = [10, 40, 20, 6]

[[art]]                    # 25 mm from the right edge, 15 mm from the foot, 15 by 10 mm
shape = "rect"
color = "#2030C0"
box = [-25, -15, 15, 10]

[areas.name]
takes = "text"
box = [6, 6, -6, 12]
size = 12

[areas.mark]
takes = "logo"
logo = "stacked"
box = [6, 20, 40, 10]
"""

MARKED_BACK = """\
format = 1
medium = "page"
description = "A card's back: the kit's colour, the stacked logo on it."
paper = "business-card"
background = "primary"

[areas.mark]
takes = "logo"
logo = "stacked"
box = [6, 20, 40, 10]
"""

WORDMARK = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="60" height="12">'
    '<text x="0" y="10" font-family="Lexend" font-size="10" fill="{}">{}</text></svg>'
)
LOGOS = '\n[logos]\nmark = "logos/mark.svg"\nstacked = { on-light = "logos/stacked.svg", on-dark = "logos/dark.svg" }\n'
WORDS = {"logos/mark.svg": ("#654321", "Fernmark"), "logos/stacked.svg": ("#123456", "Stackmark")}
WORDS |= {"logos/dark.svg": ("#ABCDEF", "Darkmark")}
"""Each logo file's colour and word: what tells them apart in a PDF's text and in an Office file's pictures."""


@pytest.fixture
def card_kit(tmp_path, light_only_kit) -> Path:
    """A made-up kit with two logos, `mark` and `stacked` (one picture for a light ground, one for a dark: each a word
    in a colour of its own, `WORDS`), and a card's front (`MARKED`) and back (`MARKED_BACK`)."""
    files = {name: WORDMARK.format(*look) for name, look in WORDS.items()}
    files |= {f"{FOLDER}/marked.toml": MARKED, f"{FOLDER}/marked-back.toml": MARKED_BACK}
    return light_only_kit(tmp_path / "kit", LOGOS, **files)


@pytest.mark.parametrize(("paper", "size"), [("business-card", CARD), ("us-business-card", (3.5 * 25.4, 2 * 25.4))])
def test_art_on_a_page_is_boxed_in_millimetres_as_its_areas_and_scales_with_them(paper, size, card_kit, tmp_path):
    card = tb.Document("Card", brand=card_kit, format=paper)
    card.page(layout="marked", name="Ana Berg")
    assert card.save(tmp_path / "card.png", ppi=254) == []  # 10 pixels to the millimetre
    scale = min(size[0] / CARD[0], size[1] / CARD[1])  # as far as both sides allow
    with PILImage.open(tmp_path / "card-1.png") as page:
        drawn = page.convert("RGB")

    def at(x_mm: float, y_mm: float) -> tuple[int, int, int]:
        return cast(tuple[int, int, int], drawn.getpixel((round(x_mm * 10), round(y_mm * 10))))

    # the first mark's middle, (10 + 20 / 2, 40 + 6 / 2) mm, and the paper just left of it
    assert _near(at(20 * scale, 43 * scale), (0xC0, 0x30, 0x20))
    assert at(8 * scale, 43 * scale) == at(1, 1), "the paper"
    # the second's middle: 25 mm in from the right edge and 15 up from the foot, then half its 15 by 10 mm in
    assert _near(at(size[0] - 17.5 * scale, size[1] - 10 * scale), (0x20, 0x30, 0xC0))


@pytest.mark.parametrize(("paper", "points"), [("business-card", 12.0), ("us-business-card", 12 * 2 * 25.4 / 55)])
def test_an_areas_size_in_points_is_its_own_and_scales_with_its_paper(paper, points, card_kit, tmp_path):
    card = tb.Document("Card", brand=card_kit, format=paper)
    card.page(layout="marked", name="Ana Berg")
    assert card.save(tmp_path / "card.pdf") == []
    assert _sizes_of(tmp_path / "card.pdf", "Ana Berg") == pytest.approx([points], abs=0.01)


def test_a_logo_area_shows_the_logo_it_names_in_the_variant_its_ground_needs(card_kit, tmp_path, pdf_text):
    cards = tb.Document("Cards", brand=card_kit, plain=False)
    cards.page(layout="marked", name="Ana Berg")
    cards.page(layout="marked-back")
    assert cards.save(tmp_path / "cards.pdf") == []
    front, back = pdf_text(tmp_path / "cards.pdf", pages=True)
    assert [word in front for word in ("Stackmark", "Darkmark", "Fernmark")] == [True, False, False]
    assert [word in back for word in ("Stackmark", "Darkmark", "Fernmark")] == [False, True, False], "on the primary"
    assert cards.save(tmp_path / "cards.pptx") == []  # its pictures draw the words as shapes, in their colours
    with zipfile.ZipFile(tmp_path / "cards.pptx") as deck:
        media = b"".join(deck.read(name) for name in deck.namelist() if name.endswith(".svg")).upper()
    assert [color in media for color in (b"#123456", b"#ABCDEF", b"#654321")] == [True, True, False]


def test_a_page_layouts_listing_says_its_points_its_named_logo_and_its_art_in_millimetres(card_kit):
    listing = str(tb.Brand.load(card_kit).pages["marked"])
    assert ("size 12 pt" in listing, "the kit's logo 'stacked'" in listing, "boxed in mm" in listing) == (True,) * 3


def test_a_logo_area_naming_a_logo_the_kit_has_not_fails_at_load(card_kit):
    layout = card_kit / FOLDER / "marked.toml"
    layout.write_text(MARKED.replace('logo = "stacked"', 'logo = "stackd"'), encoding="utf-8")
    with pytest.raises(tb.BrandError, match=r"marked\.toml: areas\.mark\.logo 'stackd' is not one of .*'stacked'"):
        tb.Brand.load(card_kit)


PIXEL_POSTS = {  # a format, and the pixels a PNG of it has
    "1080x1080 px": (1080, 1080),
    "social-square": (1080, 1080),
    "social-portrait": (1080, 1350),
    "social-story": (1080, 1920),
    "social-link": (1200, 630),
    "1200x630 px landscape": (1200, 630),
}


@pytest.mark.parametrize(("format_", "pixels"), PIXEL_POSTS.items(), ids=PIXEL_POSTS.keys())
def test_a_document_in_a_pixel_format_saved_as_png_has_exactly_those_pixels(format_, pixels, tmp_path, kit):
    post = tb.Document("Post", brand=kit, format=format_)
    post.page(layout="label", word="A")
    assert post.save(tmp_path / "post.png") == []
    with PILImage.open(tmp_path / "post-1.png") as page:
        assert page.size == pixels


def test_a_layout_drawn_for_pixels_saved_as_png_has_exactly_those_pixels(tmp_path, light_only_kit):
    layout = STRIP.format(left=0, width=100).replace('paper = "8.6x2 in"', 'paper = "social-square"')
    kit = light_only_kit(tmp_path / "kit", **{f"{FOLDER}/post.toml": layout})
    post = tb.Document("Post", brand=kit)
    post.page(layout="post", word="A")
    post.save(tmp_path / "post.png")
    with PILImage.open(tmp_path / "post-1.png") as page:
        assert page.size == (1080, 1080)


def test_a_document_saves_as_a_powerpoint_template_by_its_suffix(tmp_path, kit):
    cards = _tags(kit, ["Ana"])
    assert cards.save(tmp_path / "tags.pptx", tmp_path / "tags.potx") == []
    with zipfile.ZipFile(tmp_path / "tags.potx") as template, zipfile.ZipFile(tmp_path / "tags.pptx") as deck:
        assert b"presentationml.template.main+xml" in template.read("[Content_Types].xml")
        assert b"presentationml.presentation.main+xml" in deck.read("[Content_Types].xml")


def test_a_png_of_paper_still_has_the_default_resolution_and_a_ppi_still_overrides(tmp_path, kit):
    page = tb.Document("Page", brand=kit, format="a6")
    page.page(layout="label", word="A")
    page.save(tmp_path / "a6.png")
    page.save(tmp_path / "half.png", ppi=72)
    with PILImage.open(tmp_path / "a6-1.png") as normal, PILImage.open(tmp_path / "half-1.png") as small:
        assert normal.size == pytest.approx((105 / 25.4 * 144, 148 / 25.4 * 144), abs=1)
        assert small.size == pytest.approx((105 / 25.4 * 72, 148 / 25.4 * 72), abs=1)


@pytest.fixture
def kit(tmp_path, light_only_kit) -> Path:
    """A made-up kit with a tag's front and back and a swatch (drawn for a business card), a poster (drawn on A4) and
    a label (drawn for any paper)."""
    layouts = {"tag-front": FRONT, "tag-back": BACK, "poster": POSTER, "swatch": SWATCH, "label": LABEL}
    return light_only_kit(tmp_path / "kit", **{f"{FOLDER}/{name}.toml": text for name, text in layouts.items()})


STRIP = """\
format = 1
medium = "page"
description = "A strip as wide as 8.6 in."
paper = "8.6x2 in"

[areas.word]
takes = "text"
box = [{left}, 0, {width}, 50.8]
"""


@pytest.mark.parametrize("left", ["0", "0.01", "10.1", "50.55", "100.3"])
def test_a_box_that_exactly_fits_a_paper_set_in_inches_is_on_it(tmp_path, light_only_kit, left):
    """8.6 in is 218.44 mm: a box ending at that edge fits, however it is split into left and width."""
    strip = STRIP.format(left=left, width=Decimal("218.44") - Decimal(left))
    kit = light_only_kit(tmp_path / "kit", **{f"{FOLDER}/strip.toml": strip})
    tb.Document("D", brand=kit).page(layout="strip", word="A")


def test_a_box_a_hundredth_of_a_millimetre_past_the_paper_is_off_it(tmp_path, light_only_kit):
    kit = light_only_kit(tmp_path / "kit", **{f"{FOLDER}/strip.toml": STRIP.format(left=0, width="218.45")})
    with pytest.raises(tb.BrandError, match="runs off the paper"):
        tb.Document("D", brand=kit).page(layout="strip", word="A")


def _swatches(folder: Path, count: int) -> list[tuple[tuple[int, int, int], Image]]:
    """`count` pictures, each one colour of its own: the colour and the image."""
    folder.mkdir(exist_ok=True)
    found = []
    for n in range(count):
        color = (40 + 20 * n, 200 - 15 * n, 60 + 17 * (n % 5))
        path = folder / f"swatch-{n}.png"
        PILImage.new("RGB", (34, 22), color).save(path)
        found.append((color, tb.image(path, alt=f"Swatch {n}")))
    return found


def _tags(kit: Path, people: list[str], **options: object) -> tb.Document:
    document = tb.Document("Tags", date="December 2026", brand=kit, **options)  # type: ignore[arg-type]
    for name in people:
        document.page(layout="tag-front", name=name, line="Harbour office")
        document.page(layout="tag-back", word=f"Back of {name}")
    return document


def _size(path: Path, page: int = 0) -> tuple[float, float]:
    box = PdfReader(path).pages[page].mediabox
    return float(box.width) / MM, float(box.height) / MM


def _sizes_of(path: Path, words: str) -> list[float]:
    """The size, in points, each run of text holding `words` is set at on a PDF's first page."""
    found = []

    def visit(text: str, cm: list[float], tm: list[float], font: object, size: float) -> None:
        if words in text:
            found.append(size * tm[3] * cm[3])

    PdfReader(path).pages[0].extract_text(visitor_text=visit)
    return found


def test_a_document_has_a_page_per_call_each_in_its_layout(kit, tmp_path, pdf_text):
    document = _tags(kit, ["Ana Berg", "Joe Hale"])
    assert document.save(tmp_path / "tags.pdf") == []
    pages = pdf_text(tmp_path / "tags.pdf", pages=True)
    assert len(pages) == 4
    assert ["Ana Berg" in pages[0], "Back of Ana Berg" in pages[1], "Joe Hale" in pages[2]] == [True, True, True]
    assert "December 2026" in pages[0], "a report area shows the document's facts"
    for page in range(4):  # without a format: the paper its first layout is drawn for
        assert _size(tmp_path / "tags.pdf", page) == pytest.approx(CARD, abs=0.01)


def test_a_format_sizes_every_page_and_a_layout_fits_it_as_its_paper_allows(kit, tmp_path):
    document = _tags(kit, ["Ana Berg"], format="us-business-card")
    assert document.lint() == []  # scaled by 50.8 / 55, its caption still above the minimum
    document.save(tmp_path / "tags.pdf")
    assert _size(tmp_path / "tags.pdf") == pytest.approx((3.5 * 25.4, 2 * 25.4), abs=0.01)


def test_a_layout_drawn_on_a4_grows_with_a2_its_text_twice_as_large(kit, tmp_path, spot):
    sizes, places = {}, {}
    for paper in ("a4", "a2"):
        poster = tb.Document("Open day", brand=kit, format=paper)
        poster.page(layout="poster", headline="Open day")
        poster.save(tmp_path / f"{paper}.pdf")
        [sizes[paper]] = _sizes_of(tmp_path / f"{paper}.pdf", "Open day")
        places[paper] = spot(tmp_path / f"{paper}.pdf", "Open day")
    # A2 is A4 twice over on each side (ISO 216: 420 by 594 mm, 210 by 297)
    assert sizes["a2"] / sizes["a4"] == pytest.approx(2, rel=1e-3)
    assert places["a2"][0] / places["a4"][0] == pytest.approx(2, rel=1e-3)  # the box's left, 20 mm then 40


@pytest.mark.parametrize("theme", ["tabard", "altmatt", "larchmere", "moraine", "sunmoth"])
def test_a_card_drawn_for_europe_shrinks_to_a_us_card_its_text_never_below_the_minimum(theme, tmp_path):
    cards = tb.Document("Cards", brand=theme, format="us-business-card")
    cards.page(layout="card-front", name="Ana Berg", role="Harbour Master", contact="+44 117 496 0123  \nana@x.example")
    cards.page(layout="card-back", company="Fernhill Harbour", line="fernhill.example")
    assert cards.save(tmp_path / "cards.pdf") == []
    found: list[float] = []

    def visit(text: str, cm: list[float], tm: list[float], font: object, size: float) -> None:
        if text.strip():
            found.append(size * tm[3] * cm[3])

    for page in PdfReader(tmp_path / "cards.pdf").pages:
        page.extract_text(visitor_text=visit)
    assert min(found) >= tb.Brand.load(theme).size("minimum", "page") - 0.01


EDGE = """\
format = 1
medium = "page"
description = "A tag with a word {gap} mm from the left edge."
paper = "business-card"

[areas.word]
takes = "text"
box = [{gap}, 20, 40, 12]
"""


@pytest.mark.parametrize(
    ("gap", "problems"),
    [(-0.1, 1), (-2.0, 1), (0.0, 0), (5.0, 0)],
    ids=["a hair inside the safe edge", "well inside it", "exactly the safe distance in", "clear of it"],
)
def test_text_closer_to_the_trim_than_the_safe_distance_is_a_problem_naming_its_page_and_area(
    gap, problems, tmp_path, light_only_kit
):
    safe = tb.Brand.load().print.trim
    kit = light_only_kit(tmp_path / "kit", **{f"{FOLDER}/edge.toml": EDGE.format(gap=safe + gap)})
    document = tb.Document("Edge", brand=kit)
    document.page(layout="edge", word="Near")
    found = document.lint()
    assert [(one.what, one.where) for one in found] == [
        ("text is inside the safe edge", "page 1, area 'word'")
    ] * problems
    assert all(f"{safe + gap:.1f} mm" in one.why for one in found)


def test_an_svg_picture_with_text_below_the_minimum_is_a_problem_naming_its_page_and_area(tmp_path):
    small = tmp_path / "small.svg"
    small.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="80">'
        '<text x="0" y="40" font-size="4">Specimen machining</text></svg>',
        encoding="utf-8",
    )
    document = tb.Document("Poster")
    document.page(layout="poster", headline="Creep", picture=tb.image(small, alt="A flow"))
    found = document.lint()
    assert [(one.what, one.where) for one in found] == [
        ("text below the brand's minimum size", "page 1, area 'picture'")
    ]


def test_saving_several_files_at_once_reports_each_problem_once(tmp_path, light_only_kit):
    safe = tb.Brand.load().print.trim
    kit = light_only_kit(tmp_path / "kit", **{f"{FOLDER}/edge.toml": EDGE.format(gap=safe - 2)})
    document = tb.Document("Edge", brand=kit)
    document.page(layout="edge", word="Near")
    found = document.save(tmp_path / "out" / "edge.pdf", tmp_path / "out" / "edge.svg", bleed=3)
    assert found == document.lint() != []
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["edge-1.svg", "edge.pdf"]


WORD = """\
format = 1
medium = "page"
description = "A tag with one word in the middle."
paper = "business-card"

[areas.word]
takes = "text"
box = [20, 20, 45, 12]
{color}
"""


@pytest.mark.parametrize(
    ("rules", "color", "expected"),
    [
        pytest.param("", 'color = "#000000"', [], id="no print rules: nothing is named"),
        pytest.param(
            "minimum = 20",
            "",
            [("text is smaller than the print minimum", "page 1, area 'word'")],
            id="a body word under a 20 pt minimum",
        ),
        pytest.param("minimum = 10.5", "", [], id="body text at the minimum"),
        pytest.param(
            "avoid-white = true", "", [("pure white on a page to print", "page 1, its paper")], id="white paper"
        ),
        pytest.param(
            "avoid-black = true",
            'color = "#000000"',
            [("pure black on a page to print", "page 1, area 'word''s text")],
            id="black text",
        ),
        pytest.param("avoid-black = true", "", [], id="the kit's ink is not pure black"),
    ],
)
def test_the_kits_print_rules_name_what_breaks_them(rules, color, expected, tmp_path, light_only_kit):
    kit = light_only_kit(tmp_path / "kit", f"\n[print]\n{rules}\n", **{f"{FOLDER}/word.toml": WORD.format(color=color)})
    document = tb.Document("Rules", brand=kit)
    document.page(layout="word", word="Word")
    assert [(one.what, one.where) for one in document.lint()] == expected


def test_every_font_of_a_printed_document_is_embedded(theme, tmp_path):
    """Why `lint` has no rule for it: in each built-in theme, every font a saved PDF uses carries its file (a font
    descriptor's FontFile, FontFile2 or FontFile3, ISO 32000-1, 9.8; a composite font's in its descendant)."""
    cards = tb.Document("Cards", brand=theme)
    cards.page(layout="card-front", name="Ana Berg", role="Harbour Master", contact="ana@fernhill.example")
    cards.page(layout="card-back", company="Fernhill Harbour", line="fernhill.example")
    cards.save(tmp_path / "cards.pdf", bleed=3)  # crop marks place the pages as forms: the same fonts, nested
    fonts: list[Any] = []
    for page in PdfReader(tmp_path / "cards.pdf").pages:
        resources: Any = page["/Resources"]  # pypdf types a dictionary's values as any PDF object
        fonts += [font.get_object() for font in resources["/Font"].values()]
    simple = [font["/DescendantFonts"][0].get_object() if "/DescendantFonts" in font else font for font in fonts]
    assert simple
    assert [
        font["/BaseFont"]
        for font in simple
        if not {"/FontFile", "/FontFile2", "/FontFile3"} & set(font["/FontDescriptor"].get_object())
    ] == []


def test_a_picture_and_a_ground_may_run_to_the_trim_where_text_may_not(kit, tmp_path):
    document = tb.Document("Edges", brand=kit)
    document.page(layout="swatch", picture=_swatches(tmp_path / "swatches", 1)[0][1])
    document.page(layout="tag-back", word="Back")
    assert document.lint() == []


@pytest.mark.parametrize("bleed", [0, 3])
def test_show_safe_draws_the_trims_safe_edge_on_each_page_and_nothing_else(bleed, kit, tmp_path, painted):
    document = _tags(kit, ["A"])
    document.save(tmp_path / "plain.png", ppi=PPI, bleed=bleed)
    assert document.save(tmp_path / "guided.png", ppi=PPI, bleed=bleed, show_safe=True) == []
    edge = bleed + tb.Brand.load().print.trim
    for page in (1, 2):
        left, top, right, bottom = painted(tmp_path / f"guided-{page}.png", PPI, tmp_path / f"plain-{page}.png")
        assert (left, top) == pytest.approx((edge, edge), abs=0.4)
        assert (right, bottom) == pytest.approx((CARD[0] + 2 * bleed - edge, CARD[1] + 2 * bleed - edge), abs=0.4)


def test_a_bleed_grows_each_page_and_a_layouts_ground_runs_into_it(kit, tmp_path):
    document = _tags(kit, ["Ana Berg"])
    document.save(tmp_path / "tags.pdf", bleed=3)
    assert _size(tmp_path / "tags.pdf") == pytest.approx((85 + 6, 55 + 6), abs=0.01)
    document.save(tmp_path / "tags.png", bleed=3, ppi=72)
    with PILImage.open(tmp_path / "tags-2.png") as back, PILImage.open(tmp_path / "tags-1.png") as front:
        primary = (0x7B, 0x2D, 0x8E)
        corners = [(0, 0), (back.width - 1, back.height - 1)]  # in the bleed, outside the trim
        assert [back.convert("RGB").getpixel(corner) for corner in corners] == [primary, primary]
        assert front.convert("RGB").getpixel((0, 0)) == (255, 255, 255), "the front is plain paper"


GROUND = """\
format = 1
medium = "page"
description = "A card on the kit's paper, a word on it."
paper = "business-card"
background = "background"

[areas.word]
takes = "text"
box = [6, 20, -6, 12]
"""


@pytest.mark.parametrize(
    ("options", "paper"),
    [
        pytest.param({}, (0xE8, 0xF0, 0xF5), id="a-document-is-in-the-kits-full-look-its-paper"),
        pytest.param({"plain": True}, (255, 255, 255), id="plain-asks-for-white-paper"),
    ],
)
def test_a_layout_on_the_background_draws_the_paper_of_the_look(options, paper, tmp_path, light_only_kit):
    folder = light_only_kit(tmp_path / "kit", **{f"{FOLDER}/ground.toml": GROUND})
    toml = folder / "tabard.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace("[colors.light]", '[colors.light]\nbackground = "#E8F0F5"'),
        encoding="utf-8",
    )
    document = tb.Document("Ground", brand=folder, **options)
    document.page(layout="ground", word="Paper")
    document.save(tmp_path / "ground.png", ppi=72)
    with PILImage.open(tmp_path / "ground-1.png") as drawn:
        assert drawn.convert("RGB").getpixel((1, 1)) == paper


def _drawn(pdf: Path, ppi: float, page: int = 0) -> PILImage.Image:
    """A page of the PDF drawn as pixels by Typst's own PDF reader, through a page of exactly its size."""
    width, height = _size(pdf, page)
    source = (
        f"#set page(width: {width}mm, height: {height}mm, margin: 0pt)\n"
        f'#image("p.pdf", page: {page + 1}, width: 100%)\n'
    )
    drawn = engine.typeset("main.typ", {"main.typ": source.encode(), "p.pdf": pdf.read_bytes()}, [])
    return PILImage.open(io.BytesIO(drawn.png(ppi)[0])).convert("RGB")


def test_crop_marks_sit_on_the_trim_lines_outside_the_bleed(kit, tmp_path):
    [(color, picture)] = _swatches(tmp_path / "swatches", 1)
    card = tb.Document("Card", brand=kit)
    card.page(layout="swatch", picture=picture)
    card.save(tmp_path / "marked.pdf", bleed=3, marks=True)
    border = 3 + 5  # the marks start 3 mm out (past the 3 mm bleed) and run 5 mm
    assert _size(tmp_path / "marked.pdf") == pytest.approx((85 + 2 * border, 55 + 2 * border), abs=0.01)
    ppi = 600
    sheet = _drawn(tmp_path / "marked.pdf", ppi)
    grey = sheet.convert("L")

    def at(x_mm: float, y_mm: float) -> tuple[int, int]:
        return round(x_mm / 25.4 * ppi), round(y_mm / 25.4 * ppi)

    def ink(x_mm: float, y_mm: float) -> int:
        """The darkest pixel within half a millimetre of a point."""
        (px, py), reach = at(x_mm, y_mm), round(0.5 / 25.4 * ppi)
        darkest, _ = grey.crop((px - reach, py - reach, px + reach, py + reach)).getextrema()
        return cast(int, darkest)

    left, top = border, border  # the trim's top-left corner on the sheet
    assert ink(left, 2.5) < 128, "a mark above the trim's left edge, 0 to 5 mm from the sheet's top"
    assert ink(2.5, top) < 128, "a mark left of the trim's top edge"
    assert ink(left + 85, 55 + border + 3 + 2.5) < 128, "a mark below the trim's right edge"
    assert _near(sheet.getpixel(at(left + 1, top + 1)), color), "the card from its trim"
    assert _near(sheet.getpixel(at(left - 2, top - 2)), color), "its picture runs into the bleed"
    assert sheet.getpixel(at(left - 4, top - 4)) == (255, 255, 255), "past the bleed, the sheet"


def _near(found: object, color: tuple[int, int, int]) -> bool:
    """Whether a pixel is `color`, give or take what drawing a picture does to a colour."""
    return all(abs(a - b) <= 8 for a, b in zip(cast(tuple[int, ...], found), color, strict=True))


def _cells(path: Path, page: int, colors: list[tuple[int, int, int]]) -> dict[tuple[int, int], int | None]:
    """Which of `colors` fills the middle of each cell of an A4 sheet's 2 by 5 grid of 85 by 55 mm cards (centred:
    from 20 mm left, 11 mm down) on sheet `page`, by (column, row); None where none does."""
    ppi = 50
    sheet = _drawn(path, ppi, page)
    found = {}
    for column in range(2):
        for row in range(5):
            middle = (20 + 85 * column + 42.5, 11 + 55 * row + 27.5)
            pixel = sheet.getpixel((round(middle[0] / 25.4 * ppi), round(middle[1] / 25.4 * ppi)))
            found[column, row] = next((n for n, color in enumerate(colors) if _near(pixel, color)), None)
    return found


def test_ten_cards_go_on_an_a4_sheet_two_across_five_down_in_order(kit, tmp_path):
    swatches = _swatches(tmp_path / "swatches", 11)
    cards = tb.Document("Cards", brand=kit)
    for _, picture in swatches:
        cards.page(layout="swatch", picture=picture)
    cards.save(tmp_path / "sheet.pdf", bleed=3, marks=True, sheet="a4")
    assert len(PdfReader(tmp_path / "sheet.pdf").pages) == 2, "ten on the first sheet, the eleventh on the next"
    assert _size(tmp_path / "sheet.pdf") == pytest.approx((210, 297), abs=0.01)
    colors = [color for color, _ in swatches]
    assert _cells(tmp_path / "sheet.pdf", 0, colors) == {(n % 2, n // 2): n for n in range(10)}
    assert _cells(tmp_path / "sheet.pdf", 1, colors) == {(n % 2, n // 2): 10 if n == 0 else None for n in range(10)}


def test_duplex_puts_each_back_behind_its_front_on_the_next_sheet(kit, tmp_path):
    swatches = _swatches(tmp_path / "swatches", 6)  # three cards: a front and a back each
    cards = tb.Document("Cards", brand=kit)
    for _, picture in swatches:
        cards.page(layout="swatch", picture=picture)
    cards.save(tmp_path / "duplex.pdf", bleed=3, sheet="a4", duplex=True)
    assert len(PdfReader(tmp_path / "duplex.pdf").pages) == 2
    colors = [color for color, _ in swatches]
    fronts, backs = _cells(tmp_path / "duplex.pdf", 0, colors), _cells(tmp_path / "duplex.pdf", 1, colors)
    # card n's front is swatch 2n, its back 2n + 1; turned over its side, a sheet's left column lands on the right
    assert {cell: n for cell, n in fronts.items() if n is not None} == {(0, 0): 0, (1, 0): 2, (0, 1): 4}
    assert {(1 - column, row): n - 1 for (column, row), n in backs.items() if n is not None} == {
        cell: n for cell, n in fronts.items() if n is not None
    }


def test_copies_fill_the_sheet_with_one_card_each_in_its_own_cell(kit, tmp_path):
    """A sheet of ten of one card, not the one card and nine empty places: each page is set `copies` times."""
    swatches = _swatches(tmp_path / "swatches", 2)
    cards = tb.Document("Cards", brand=kit)
    for _, picture in swatches:
        cards.page(layout="swatch", picture=picture)
    cards.save(tmp_path / "ten.pdf", bleed=3, marks=True, sheet="a4", copies=5)
    colors = [color for color, _ in swatches]
    assert len(PdfReader(tmp_path / "ten.pdf").pages) == 1
    assert _cells(tmp_path / "ten.pdf", 0, colors) == {(n % 2, n // 2): 0 if n < 5 else 1 for n in range(10)}


def test_duplex_copies_repeat_a_front_with_its_back_each_back_behind_its_front(kit, tmp_path):
    swatches = _swatches(tmp_path / "swatches", 2)  # one card: a front and a back
    cards = tb.Document("Cards", brand=kit)
    for _, picture in swatches:
        cards.page(layout="swatch", picture=picture)
    cards.save(tmp_path / "ten.pdf", bleed=3, sheet="a4", duplex=True, copies=10)
    colors = [color for color, _ in swatches]
    assert len(PdfReader(tmp_path / "ten.pdf").pages) == 2, "ten fronts, then their ten backs"
    assert set(_cells(tmp_path / "ten.pdf", 0, colors).values()) == {0}
    assert set(_cells(tmp_path / "ten.pdf", 1, colors).values()) == {1}


def test_copies_of_the_sheets_places_give_each_card_a_sheet_of_its_own(kit, tmp_path):
    """Two people's cards, `copies=10` on a ten-up sheet: their fronts, their backs, then the next person's."""
    swatches = _swatches(tmp_path / "swatches", 4)  # two cards: front and back each
    cards = tb.Document("Cards", brand=kit)
    for _, picture in swatches:
        cards.page(layout="swatch", picture=picture)
    cards.save(tmp_path / "two.pdf", bleed=3, sheet="a4", duplex=True, copies=10)
    colors = [color for color, _ in swatches]
    assert len(PdfReader(tmp_path / "two.pdf").pages) == 4
    assert [set(_cells(tmp_path / "two.pdf", sheet, colors).values()) for sheet in range(4)] == [{0}, {1}, {2}, {3}]


def test_html_draws_each_page_in_every_mode_and_says_what_it_shows(tmp_path):
    cards = tb.Document("Business cards")  # the built-in theme: light and dark
    cards.page(layout="card-front", name="Ana Berg", role="Harbour Master")
    cards.page(layout="card-back", company="Fernhill Harbour")
    cards.save(tmp_path / "cards.html")
    page = (tmp_path / "cards.html").read_text(encoding="utf-8")
    sections = page.split('<section class="page"')[1:]
    assert len(sections) == 2
    for section in sections:  # a drawing per mode
        assert [section.count(f'<div class="for-{mode}"><svg') for mode in ("light", "dark")] == [1, 1]
    copies = [section.split('<div class="copy">')[1] for section in sections]
    assert ("Ana Berg" in copies[0], "Harbour Master" in copies[0], "Fernhill Harbour" in copies[1]) == (True,) * 3
    assert '<button type="button" class="mode-switch"' in page, "a switch between the modes"
    cards.save(tmp_path / "dark.html", mode="dark")
    dark = (tmp_path / "dark.html").read_text(encoding="utf-8")
    assert ('data-mode="dark"' in dark, 'class="for-light"' in dark, 'class="mode-switch"' in dark) == (
        True,
        False,
        False,
    )


def test_powerpoint_holds_a_slide_per_page_at_its_size_each_layout_a_slide_layout(kit, tmp_path):
    _tags(kit, ["Ana Berg", "Joe Hale"]).save(tmp_path / "tags.pptx")
    deck = Presentation(tmp_path / "tags.pptx")
    emu = (85 / 25.4 * 914400, 55 / 25.4 * 914400)  # English Metric Units: 914400 to the inch
    assert (deck.slide_width, deck.slide_height) == pytest.approx(emu, abs=1)
    assert [slide.slide_layout.name for slide in deck.slides] == ["tag-front", "tag-back"] * 2
    said = [{shape.text_frame.text for shape in slide.shapes if shape.has_text_frame} for slide in deck.slides]
    assert ({"Ana Berg", "Harbour office"} <= said[0], "Back of Ana Berg" in said[1], "Joe Hale" in said[2]) == (
        True,
        True,
        True,
    )


ERRORS = {
    "a layout names the closest": (
        lambda kit, tmp: tb.Document("D", brand=kit).page(layout="tag-frnt", name="A"),
        tb.InvalidError,
        "layout 'tag-frnt' is not one of .*did you mean 'tag-front'",
    ),
    "a report's layout is not a document's page": (
        lambda kit, tmp: tb.Document("D", brand=kit).page(layout="letter"),
        tb.InvalidError,
        "layout 'letter' has a flow for a report's content: give it to a report",
    ),
    "a document's page is not a report's layout": (
        lambda kit, tmp: tb.Report("R", brand=kit, layout="tag-front"),
        tb.InvalidError,
        "layout 'tag-front' has no flow for a report's content",
    ),
    "an area names the closest": (
        lambda kit, tmp: tb.Document("D", brand=kit).page(layout="tag-front", nme="A"),
        tb.InvalidError,
        "layout 'tag-front' area 'nme' is not one of 'line', 'name'; did you mean 'name'",
    ),
    "a needed area is given": (
        lambda kit, tmp: tb.Document("D", brand=kit).page(layout="tag-front", line="A"),
        tb.InvalidError,
        "layout 'tag-front' needs area 'name'",
    ),
    "a text area takes text": (
        lambda kit, tmp: tb.Document("D", brand=kit).page(layout="tag-front", name=3),  # type: ignore[arg-type]
        TypeError,
        "area 'name' of layout 'tag-front' takes Markdown text, not int",
    ),
    "a text is not blank": (
        lambda kit, tmp: tb.Document("D", brand=kit).page(layout="tag-front", name=" "),
        tb.InvalidError,
        "name is blank",
    ),
    "a document has pages to save": (
        lambda kit, tmp: tb.Document("D", brand=kit).save(tmp / "d.pdf"),
        tb.InvalidError,
        "the document has no pages",
    ),
    "a format names the closest": (
        lambda kit, tmp: tb.Document("D", brand=kit, format="buisness-card"),
        tb.InvalidError,
        "format 'buisness-card' is not one of .*did you mean 'business-card'",
    ),
    "a layout drawn for any paper fits this one": (
        lambda kit, tmp: tb.Document("D", brand=kit, format="30x30 mm").page(layout="label", word="A"),
        tb.BrandError,
        r"label.toml: areas\.word\.box \[10\.0, 10\.0, 60\.0, 20\.0\] runs off the paper \(30 by 30 mm\)",
    ),
    "a bleed is 0 or more": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.pdf", bleed=-1),
        tb.InvalidError,
        "bleed -1 must be millimetres, 0 or more",
    ),
    "marks are for a PDF": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.png", marks=True),
        tb.InvalidError,
        "marks are for a PDF to print, not a .png file",
    ),
    "duplex needs a sheet": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.pdf", duplex=True),
        tb.InvalidError,
        "duplex sets fronts and backs on sheets: give the sheet",
    ),
    "duplex takes pairs": (
        lambda kit, tmp: _odd(kit).save(tmp / "d.pdf", sheet="a4", duplex=True),
        tb.InvalidError,
        "duplex takes pages in pairs, a front and its back; this document has 3",
    ),
    "copies need a sheet": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.pdf", copies=10),
        tb.InvalidError,
        "copies repeats each page on sheets: give the sheet",
    ),
    "copies are a whole number of 1 or more": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.pdf", sheet="a4", copies=0),
        tb.InvalidError,
        "copies 0 must be a whole number, 1 or more",
    ),
    "copies are for a PDF": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.png", sheet="a4", copies=2),
        tb.InvalidError,
        "sheet and copies are for a PDF to print, not a .png file",
    ),
    "a sheet holds a page": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.pdf", marks=True, sheet="business-card"),
        tb.InvalidError,
        "a sheet of 85 by 55 mm holds no page of 85 by 55 mm with its bleed and marks",
    ),
    "show_safe is not for PowerPoint": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.pptx", show_safe=True),
        tb.InvalidError,
        "show_safe is for a .pdf or .png to look at, not a .pptx file",
    ),
    "show_safe would print on a sheet": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.pdf", show_safe=True, sheet="a4"),
        tb.InvalidError,
        "show_safe is a preview: it would print with marks or a sheet",
    ),
    "a bleed is not for PowerPoint": (
        lambda kit, tmp: _tags(kit, ["A"]).save(tmp / "d.pptx", bleed=3),
        tb.InvalidError,
        "bleed is for a page to print, a .pdf, .png or .svg, not a .pptx file",
    ),
    "a bleed is not for Word": (
        lambda kit, tmp: tb.Report("R").save(tmp / "r.docx", bleed=3),
        tb.InvalidError,
        "bleed is for a page to print, a .pdf, .png or .svg, not a .docx file",
    ),
}


def _odd(kit: Path) -> tb.Document:
    document = _tags(kit, ["A"])
    document.page(layout="tag-back", word="B")
    return document


@pytest.mark.parametrize(("call", "error", "message"), ERRORS.values(), ids=ERRORS.keys())
def test_a_mistake_raises_at_once_naming_what_is_allowed(call, error, message, kit, tmp_path):
    with pytest.raises(error, match=message):
        call(kit, tmp_path)


def test_a_document_repr_names_its_title_pages_and_brand(kit):
    assert repr(_tags(kit, ["Ana Berg"])) == "Document('Tags', 2 pages, brand 'Fernhill')"


def _headline_pitch(folder: Path, spot: Any, out: Path) -> float:
    """The distance between the two baselines of a social post's two-line headline in the kit `folder`, in points."""
    post = tb.Document("Open mat", brand=folder)
    post.page(layout="social-square", headline="Open mat  \nevery Friday")
    assert post.save(out / "post.pdf") == []
    return spot(out / "post.pdf", "every")[1] - spot(out / "post.pdf", "Open mat")[1]


def test_a_headline_in_a_page_area_keeps_its_lines_as_close_as_a_heading_s_not_a_paragraph_s(
    light_only_kit, spot, tmp_path
):
    """A display headline set in the heading font takes the kit's `heading-line-spacing`, so a kit that tightens or
    loosens its headings moves the headline's lines by that share of its size (92 pt), and `line-spacing`, the body's,
    leaves them where they are."""

    def pitch(name: str, heading: float, body: float) -> float:
        folder = light_only_kit(tmp_path / name, f"\n[text]\nheading-line-spacing = {heading}\nline-spacing = {body}\n")
        return _headline_pitch(folder, spot, tmp_path)

    loose, tight = pitch("loose", 0.35, 0.7), pitch("tight", 0.10, 0.7)
    assert loose - tight == pytest.approx(0.25 * 92, abs=0.5)
    assert pitch("airy", 0.35, 1.4) == pytest.approx(loose, abs=0.5)


@pytest.mark.parametrize(
    ("layout", "areas"),
    [
        pytest.param(
            "flyer", {"title": "Start here", "body": "Six weeks.", "cta": "Free", "contact": "a@b.example"}, id="flyer"
        ),
        pytest.param("social-square", {"headline": "Open mat"}, id="square"),
        pytest.param("social-portrait", {"headline": "Open mat"}, id="portrait"),
        pytest.param("social-story", {"headline": "Open mat"}, id="story"),
    ],
)
def test_a_built_in_flyer_and_social_post_take_an_optional_footer_line(layout, areas, tmp_path, pdf_text):
    """A legal line or a web address at the foot, empty unless given: the layout draws it inside its safe edge, in a
    colour its ground reads, and without it nothing changes."""
    words = "VAT 123456789, fernhill.example"
    with_footer = tb.Document("Footer")
    with_footer.page(layout=layout, footer=words, **areas)
    assert with_footer.save(tmp_path / "with.pdf") == []
    assert words in pdf_text(tmp_path / "with.pdf")
    without = tb.Document("Footer")
    without.page(layout=layout, **areas)
    assert without.save(tmp_path / "without.pdf") == []
    assert "VAT" not in pdf_text(tmp_path / "without.pdf")


def test_an_ordered_list_in_a_pages_text_keeps_the_number_it_starts_at_in_every_output(tmp_path, pdf_text):
    document = tb.Document("Offer")
    document.page(layout="flyer", title="Winter sale", body="7. coats\n8. boots", cta="Come in", contact="Dock Road")
    assert document.save(tmp_path / "offer.pdf", tmp_path / "offer.html", tmp_path / "offer.pptx") == []
    assert "7. coats 8. boots" in pdf_text(tmp_path / "offer.pdf")
    assert '<ol start="7">' in (tmp_path / "offer.html").read_text(encoding="utf-8")
    with zipfile.ZipFile(tmp_path / "offer.pptx") as deck:
        names = [name for name in deck.namelist() if name.startswith("ppt/slides/slide")]
        slides = [deck.read(name).decode("utf-8") for name in sorted(names)]
    assert re.findall(r'<a:buAutoNum type="arabicPeriod" startAt="(\d+)"/>', "".join(slides)) == ["7", "8"]
