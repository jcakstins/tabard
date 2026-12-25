"""A deck saved as PowerPoint (`Deck.save("x.pptx")`), read back as PowerPoint reads it: every layout of the brand is a
slide layout with typed placeholders where the layout's areas land, each slide fills its layout's placeholders, its
text and tables are native, its figures are pictures with an SVG and a PNG, the theme holds the brand's colours and
fonts, and the same deck gives the same bytes. The rules every Office file keeps, over every theme: test_ooxml.py.

Oracles: python-pptx (tests only), reading the file as PowerPoint's object model; the ECMA-376 rules PowerPoint
repairs a file for (ids, relationships, placeholders) and an Office reader resolves a colour by (a part's layout and
master through its relationships, the master's colour map, the theme's slots); PowerPoint's published 16:9 slide size.
"""

import itertools
import posixpath
import re
import xml.etree.ElementTree as ElementTree
import zipfile
from pathlib import Path
from typing import cast

import pytest
from matplotlib import ft2font
from PIL import ImageFont
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.presentation import Presentation as Deck
from pptx.util import Length
from pypdf import PdfReader
from pypdf.generic import DictionaryObject

import tabard as tb
from tabard.blocks import front
from tabard.deck import sample
from tabard.pages import lay_out_deck
from tabard.problems import INLINE_MATHS

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
SVG_BLIP = "{http://schemas.microsoft.com/office/drawing/2016/SVG/main}svgBlip"
WIDESCREEN = (12192000, 6858000)
"""PowerPoint's Widescreen (16:9) slide in EMU: 13.333 by 7.5 inches."""


WORDS = [
    "The winter plan", "Every berth working", "Harbour office", "November 2026", "Welcome", "everyone",
    "Where we stand", "01", "Pilot hours are back to plan", "412", "boardings", "+12", "97 %", "on time",
    "Harbour log, October", "Launches carry the gain", "Launches", "the second launch", "night", "the log", "Tides",
    "Danger", "Tides close the inner berth twice a week.", "Berths by month", "North", "140", "South", "96",
    "Calls per berth", "Three crews", "Day", "Two pilots.", "Night", "One pilot.", "Tides decide the schedule",
    "The route", "Board before high water.", "Run it", "schedule --tide high", "Show the", "output",
    "Words the pilots said.", "Amira, a pilot", "We hire a third pilot by January.", "Questions?",
]  # fmt: skip


@pytest.fixture(scope="module")
def saved(tmp_path_factory, a_deck):
    """The every-kind deck saved as PowerPoint in each mode."""
    folder = tmp_path_factory.mktemp("pptx")
    deck = a_deck()
    assert deck.save(folder / "light.pptx") == []
    assert deck.save(folder / "dark.pptx", mode="dark") == []
    return folder


def parts(path: Path) -> dict[str, bytes]:
    """Every part of the file at `path`, by its name in the zip."""
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def xml(data: bytes) -> ElementTree.Element:
    """A part's XML."""
    return ElementTree.fromstring(data)  # noqa: S314  (our own output)


def all_text(presentation: Deck) -> str:
    """Every text the slides, their tables and their notes hold, as one string."""
    found = []
    for slide in presentation.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                found.append(shape.text_frame.text)
            if shape.has_table:
                found += [cell.text for row in shape.table.rows for cell in row.cells]
        if slide.has_notes_slide:
            found.append(slide.notes_slide.notes_text_frame.text)
    return "\n".join(found)


# --- what PowerPoint reads --------------------------------------------------------------------------------------------


def test_the_slides_are_the_decks_in_its_brands_layouts(saved):
    presentation = Presentation(saved / "light.pptx")
    names = [layout.name for layout in presentation.slide_layouts]
    assert names == list(tb.Brand.load().layouts)
    assert [slide.slide_layout.name for slide in presentation.slides] == [
        "cover", "chapter", "numbers", "slide", "slide", "slide", "slide", "slide", "quote-photo", "headline", "end",
    ]  # fmt: skip
    assert (presentation.slide_width, presentation.slide_height) == WIDESCREEN


def test_every_word_of_the_deck_is_text_in_the_file(saved):
    text = all_text(Presentation(saved / "light.pptx"))
    assert [word for word in WORDS if word not in text] == []


@pytest.mark.parametrize(
    ("layout", "types"),
    [
        pytest.param("cover", {"title": PP_PLACEHOLDER.TITLE, "subtitle": PP_PLACEHOLDER.BODY}, id="title and text"),
        pytest.param("slide", {"title": PP_PLACEHOLDER.TITLE, "body": PP_PLACEHOLDER.OBJECT}, id="a body"),
        pytest.param("quote-photo", {"photo": PP_PLACEHOLDER.PICTURE, "quote": PP_PLACEHOLDER.BODY}, id="a photo"),
        pytest.param("slide", {"number": PP_PLACEHOLDER.SLIDE_NUMBER}, id="the slide number"),
    ],
)
def test_a_layouts_areas_are_typed_placeholders(layout, types, saved):
    presentation = Presentation(saved / "light.pptx")
    [found] = [each for each in presentation.slide_layouts if each.name == layout]
    placeholders = {shape.name: shape.placeholder_format.type for shape in found.shapes if shape.is_placeholder}
    assert {name: placeholders.get(name) for name in types} == types


def test_a_layouts_placeholders_are_where_its_sample_slide_puts_its_areas(saved):
    brand = tb.Brand.load()
    samples = [sample(layout, brand) for layout in brand.layouts.values()]
    laid = lay_out_deck(front("Samples"), samples, brand, "light", (960, 540)).laid  # 16:9 in points
    presentation = Presentation(saved / "light.pptx")
    for layout, slide in zip(presentation.slide_layouts, laid, strict=True):
        rooms = {region.name: region.room for region in slide.regions}
        for shape in (shape for shape in layout.shapes if shape.is_placeholder):
            if shape.name == "number":
                continue
            room = rooms[shape.name]
            found = (shape.left.pt, shape.top.pt, shape.width.pt, shape.height.pt)
            assert found == pytest.approx((room.x, room.y, room.width, room.height), abs=0.01), (
                layout.name,
                shape.name,
            )


def test_a_slide_fills_its_layouts_placeholders(saved):
    presentation = Presentation(saved / "light.pptx")
    cover, _, numbers, launches = list(presentation.slides)[:4]
    assert cover.shapes.title.text_frame.text == "The winter plan"
    assert [shape.name for shape in cover.placeholders] == ["title", "author", "date", "subtitle"]
    texts = [shape.text_frame.text for shape in numbers.shapes if shape.shape_type == MSO_SHAPE_TYPE.TEXT_BOX]
    assert texts == ["412", "boardings\v+12", "97 %", "on time"]  # a metrics area's numbers: text boxes of their own
    [body] = [shape for shape in launches.placeholders if shape.placeholder_format.type == PP_PLACEHOLDER.OBJECT]
    assert body.text_frame.text.startswith("Launches\nthe second launch\na night crew")


def test_a_table_is_a_native_table_of_its_cells(saved):
    slide = Presentation(saved / "light.pptx").slides[4]
    [table] = [shape.table for shape in slide.shapes if shape.has_table]
    assert [[cell.text for cell in row.cells] for row in table.rows] == [
        ["Berth", "Calls"],
        ["North", "140"],
        ["South", "96"],
    ]


def test_notes_are_the_slides_notes(saved):
    presentation = Presentation(saved / "light.pptx")
    notes = {
        number: slide.notes_slide.notes_text_frame.text
        for number, slide in enumerate(presentation.slides, 1)
        if slide.has_notes_slide
    }
    assert notes == {1: "Welcome everyone.", 8: "Show the schedule output."}


def test_shapes_lie_on_their_slide(saved):
    presentation = Presentation(saved / "light.pptx")
    for number, slide in enumerate(presentation.slides, start=1):
        for shape in slide.shapes:
            if shape.width is None:
                continue  # inherits its layout's place
            box = (shape.left, shape.top, shape.left + shape.width, shape.top + shape.height)
            # a picture that bleeds runs to the slide's edge, never past it
            assert 0 <= box[0] <= box[2] <= WIDESCREEN[0], (number, shape.name)
            assert 0 <= box[1] <= box[3] <= WIDESCREEN[1], (number, shape.name)


# --- pictures, the theme, links ---------------------------------------------------------------------------------------


def test_a_figure_is_a_picture_with_an_svg_its_text_outlined_and_a_png(saved):
    files = parts(saved / "light.pptx")
    slide = "ppt/slides/slide7.xml"
    relationships = relations(files, slide)
    [blip] = list(xml(files[slide]).iter(f"{A}blip"))
    png = relationships[blip.attrib[f"{R}embed"]]
    [svg_blip] = list(blip.iter(SVG_BLIP))
    svg = relationships[svg_blip.attrib[f"{R}embed"]]
    assert files[png].startswith(b"\x89PNG\r\n\x1a\n")
    assert b"<svg" in files[svg]
    assert b"<text" not in files[svg]  # outlined: it needs no font


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_theme_is_the_brands_colours_and_fonts_in_the_mode_saved(mode, saved):
    brand = tb.Brand.load()
    theme = xml(parts(saved / f"{mode}.pptx")["ppt/theme/theme1.xml"])
    slots = {
        element.tag[len(A) :]: element[0].attrib["val"] for element in theme.iter() if element.tag[len(A) :] in SLOTS
    }
    series = brand.color("series", mode)
    expected = {
        "dk1": brand.color("text", mode), "lt1": brand.color("background", mode),
        "dk2": brand.color("text-muted", mode), "lt2": brand.color("sunken", mode),
        **{f"accent{n}": series[(n - 1) % len(series)] for n in range(1, 6)},
        "accent6": brand.color("secondary", mode), "hlink": brand.style("text", mode).link,
        "folHlink": brand.color("text-muted", mode),
    }  # fmt: skip
    assert slots == {slot: color[1:].upper() for slot, color in expected.items()}
    faces = {
        element.tag[len(A) :]: next(element.iter(f"{A}latin")).attrib["typeface"]
        for element in theme.iter()
        if element.tag in (f"{A}majorFont", f"{A}minorFont")
    }
    # the heading weight (600) by its legacy family, as fontTools reads name ID 1 of Figtree-SemiBold.ttf
    assert faces == {"majorFont": "Figtree SemiBold", "minorFont": "Figtree"}


SLOTS = (
    "dk1",
    "lt1",
    "dk2",
    "lt2",
    "accent1",
    "accent2",
    "accent3",
    "accent4",
    "accent5",
    "accent6",
    "hlink",
    "folHlink",
)


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_every_colour_in_the_file_is_the_brands_in_the_mode_saved(mode, saved, colors_of):
    brand = tb.Brand.load()
    files = parts(saved / f"{mode}.pptx")
    found = {
        element.attrib["val"]
        for name, data in files.items()
        if name.startswith("ppt/") and name.endswith(".xml")
        for element in xml(data).iter(f"{A}srgbClr")
    }
    slots = {element.attrib["val"] for element in xml(files["ppt/theme/theme1.xml"]).iter(f"{A}srgbClr")}
    assert found
    assert {f"#{color}" for color in found} <= {color.upper() for color in colors_of(brand)}
    other = "dark" if mode == "light" else "light"
    assert slots != {
        element.attrib["val"]
        for element in xml(parts(saved / f"{other}.pptx")["ppt/theme/theme1.xml"]).iter(f"{A}srgbClr")
    }


def test_a_colour_the_theme_holds_is_written_as_its_slot_so_re_theming_reaches_it(saved):
    files = parts(saved / "light.pptx")
    slots = {element.attrib["val"] for element in xml(files["ppt/theme/theme1.xml"]).iter(f"{A}srgbClr")}
    slides = [data for name, data in files.items() if re.fullmatch(r"ppt/(slides|slideLayouts)/\w+\.xml", name)]
    literal = {element.attrib["val"] for data in slides for element in xml(data).iter(f"{A}srgbClr")}
    themed = {element.attrib["val"] for data in slides for element in xml(data).iter(f"{A}schemeClr")}
    assert literal.isdisjoint(slots)
    assert {"tx1", "bg1"} <= themed  # the text and the background


TALL = """format = 1
description = "A title over a body as tall as its content."
grid = ["title", "body"]
rows = ["auto", "auto"]

[areas.title]

[areas.body]
"""


def test_content_that_runs_past_its_slide_lies_below_it_as_on_the_next_pdf_page(tmp_path, light_only_kit):
    kit = light_only_kit(tmp_path / "kit", **{".tabard/layouts/tall.toml": TALL})
    deck = tb.Deck("Too much", brand=kit)
    deck.slide("A long list", *(tb.note(f"Note {number}") for number in range(1, 13)), layout="tall")
    problems = deck.save(tmp_path / "long.pptx")
    assert [problem.what for problem in problems] == ["content overflows the slide"]
    slide = Presentation(tmp_path / "long.pptx").slides[0]
    tops = {shape.text_frame.text: shape.top for shape in slide.shapes if shape.name.startswith("note")}
    assert tops["Note 1"] < WIDESCREEN[1] <= tops["Note 12"]
    [number] = [shape for shape in slide.shapes if shape.name == "number"]
    assert number.top + number.height <= WIDESCREEN[1]  # its own number, not a later page's


ART = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="#AA0000"/></svg>'
)


def test_slide_art_is_faded_in_its_own_picture_not_by_a_setting_a_reader_may_ignore(
    tmp_path, light_only_kit, strength, alpha
):
    # Quick Look ignores a:alphaModFix: it drew the art at full strength
    more = '\n[[art.slide]]\nasset = "marks/arc.svg"\nbox = [0.6, 0.7, 0.4, 0.3]\nopacity = 0.3\n'
    kit = light_only_kit(tmp_path / "kit", more, **{"marks/arc.svg": ART})
    deck = tb.Deck("Faded", brand=kit)
    deck.slide("Words over art")
    deck.save(tmp_path / "faded.pptx")
    files = parts(tmp_path / "faded.pptx")
    pictures = [
        (files[found[next(blip.iter(SVG_BLIP)).attrib[f"{R}embed"]]].decode(), files[found[blip.attrib[f"{R}embed"]]])
        for name in files
        if re.fullmatch(r"ppt/slideLayouts/\w+\.xml", name)
        for found in (relations(files, name),)
        for blip in xml(files[name]).iter(f"{A}blip")
    ]
    faded = {(svg, png) for svg, png in pictures if strength(svg, "#AA0000") is not None}
    assert faded
    for svg, png in faded:
        assert (strength(svg, "#AA0000"), alpha(png)) == pytest.approx((0.3, 0.3), abs=1 / 255)  # the kit's opacity


def test_links_reach_the_web_and_the_slide_of_their_heading(saved):
    files = parts(saved / "light.pptx")
    assert "https://example.test/log" in relations(files, "ppt/slides/slide4.xml").values()
    slide = "ppt/slides/slide6.xml"
    jumps = [
        link for link in xml(files[slide]).iter(f"{A}hlinkClick") if link.get("action") == "ppaction://hlinksldjump"
    ]
    [jump] = jumps
    assert relations(files, slide)[jump.attrib[f"{R}id"]] == "ppt/slides/slide4.xml"


# --- a file PowerPoint opens without repairing it ---------------------------------------------------------------------


def relations(files: dict[str, bytes], part: str) -> dict[str, str]:
    """The relationships of `part` (the package's own for `""`), by id: each target, a part's name or, for a link to
    the web, its address."""
    folder, name = posixpath.split(part)
    path = posixpath.join(folder, "_rels", f"{name}.rels")
    if path not in files:
        return {}
    found = {}
    for element in xml(files[path]):
        target = element.attrib["Target"]
        outside = element.get("TargetMode") == "External"
        found[element.attrib["Id"]] = target if outside else posixpath.normpath(posixpath.join(folder, target))
    return found


def test_the_same_deck_gives_the_same_bytes(tmp_path, a_deck):
    deck = a_deck()
    deck.save(tmp_path / "first.pptx")
    deck.save(tmp_path / "second.pptx")
    assert (tmp_path / "first.pptx").read_bytes() == (tmp_path / "second.pptx").read_bytes()


def space_before(path: Path, words: str) -> int:
    """The space before the paragraph on a slide that says `words`, in hundredths of a point."""
    files = parts(path)
    slides = [xml(data) for name, data in files.items() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)]
    [paragraph] = [
        p for slide in slides for p in slide.iter(f"{A}p") if "".join(t.text or "" for t in p.iter(f"{A}t")) == words
    ]
    return int(next(paragraph.iterfind(f"{A}pPr/{A}spcBef/{A}spcPts")).attrib["val"])


def test_a_boxs_title_is_title_gap_ems_of_its_text_above_what_follows(tmp_path, a_deck):
    # as on the slide's PDF page, where one more em of `[text] title-gap` moves what follows a title down by the
    # box's text size
    spaces = []
    for gap in (2, 3):
        a_deck(tb.Brand.load().replace({"text": {"title-gap": gap}})).save(tmp_path / f"{gap}.pptx")
        words = ("Tides", "Tides close the inner berth twice a week.", "Two pilots.")
        spaces.append([space_before(tmp_path / f"{gap}.pptx", said) for said in words])
    brand = tb.Brand.load()
    note, card = brand.style("note", "light", "slide").size, brand.style("card", "light", "slide").size
    assert [after - before for before, after in zip(*spaces, strict=True)] == pytest.approx(
        [note * 100, note * 100, card * 100], abs=1
    )


ROUNDED = 0.1
"""How far, in points, a box may fall short of `advances`: a .pptx holds a size in hundredths of a point and a length
in EMU. The digit a box adds is several points."""


def advances(font: Path, text: str, size: float) -> float:
    """The width in points of `text` at `size` from the font's own advance widths, unkerned and unhinted: FreeType at
    one pixel per font unit (hinting a size there changes no advance), in its basic layout (raqm or not)."""
    units = ft2font.FT2Font(str(font)).units_per_EM
    return ImageFont.truetype(str(font), units, layout_engine=ImageFont.Layout.BASIC).getlength(text) * size / units


def test_every_slide_number_has_room_for_the_decks_widest_number_and_a_digit_more(tmp_path):
    # LibreOffice measures digits a little wider than Typst: in a box exactly as wide, "10" broke into "1" and a "0"
    # below the slide's edge
    deck = tb.Deck("Twelve")
    for number in range(1, 13):
        deck.slide(f"Slide {number}", "Words.")
    deck.save(tmp_path / "twelve.pptx")
    presentation = Presentation(tmp_path / "twelve.pptx")
    shapes = [*presentation.slides, *presentation.slide_layouts]
    boxes = {
        (shape.left + shape.width, shape.width) for each in shapes for shape in each.shapes if shape.name == "number"
    }
    [(_, width)] = boxes  # one right edge, one width: the room every number has
    brand = tb.Brand.load()
    [regular] = [path for path in brand.font("body").files if path.stem.endswith("-Regular")]
    size = brand.style("running", "light", "slide").size
    widest = max(advances(regular, str(number), size) for number in range(1, 13))
    assert width / 12700 >= widest + advances(regular, "0", size) - ROUNDED


def test_a_word_wider_than_its_area_keeps_a_box_as_wide_and_a_digit_more(tmp_path):
    # LibreOffice broke Sunmoth's closing "Questions?" into "Question" and "s?": the word is wider than its area, which
    # Typst lets it run past; an Office reader breaks a word its box cannot hold
    brand = tb.Brand.load("sunmoth")
    deck = tb.Deck("Wide", brand=brand)
    deck.slide("Questions?", layout="end")
    deck.save(tmp_path / "wide.pptx")
    [title] = [shape for shape in Presentation(tmp_path / "wide.pptx").slides[0].shapes if shape.name == "title"]
    size = title.text_frame.paragraphs[0].runs[0].font.size.pt
    [black] = [path for path in brand.font("heading").files if path.stem.endswith("-Black")]
    need = advances(black, "Questions?", size) + advances(black, "0", size)
    assert cast(Length, title.width).pt >= need - ROUNDED


def test_a_table_row_needs_no_more_height_than_typst_gave_it(built_in, tmp_path, spot):
    # an Office row grows to its margins and lines: LibreOffice drew taller rows than Typst's, under the caption
    brand, mode = built_in
    deck = tb.Deck("Rows", brand=brand)
    deck.slide("Harbour", tb.table([{"Berth": "North", "Calls": 140}, {"Berth": "South", "Calls": 96}]))
    deck.save(tmp_path / "rows.pdf", mode=mode)
    deck.save(tmp_path / "rows.pptx", mode=mode)
    # Typst's rows of one line each: one row's baseline to the next's is the row's height
    lines = [spot(tmp_path / "rows.pdf", words)[1] for words in ("Berth", "North", "South")]
    typst = [below - above for above, below in itertools.pairwise(lines)]
    [table] = [shape.table for shape in Presentation(tmp_path / "rows.pptx").slides[0].shapes if shape.has_table]
    office = [
        (cell.margin_top + cell.margin_bottom) / 12700 + cell.text_frame.paragraphs[0].line_spacing.pt
        for cell in (row.cells[0] for row in list(table.rows)[:2])
    ]
    assert office == pytest.approx(typst, abs=0.05)


def cap_top(path: Path, words: str) -> float:
    """How far below the first page's top edge the PDF at `path` sets the cap height of the line saying `words`: its
    baseline less its font's cap height (the PDF's font descriptor), where Typst's text box starts."""
    found = []
    page = PdfReader(path).pages[0]

    def visit(text: str, cm: list[float], tm: list[float], font: DictionaryObject, size: float) -> None:
        if text.strip() == words:
            descriptor = cast(DictionaryObject, font["/DescendantFonts"][0].get_object()["/FontDescriptor"])  # type: ignore[index]
            baseline = float(page.mediabox.height) - (tm[5] * cm[3] + cm[5])
            found.append(baseline - float(cast(float, descriptor["/CapHeight"])) / 1000 * size * cm[0])

    page.extract_text(visitor_text=visit)
    return found[0]


def test_a_metrics_value_and_label_are_text_boxes_where_the_pdf_page_has_them(built_in, tmp_path):
    # LibreOffice set a numbers slide's labels 20 to 30 pt above Typst's in three themes: one box held a large value and
    # a small label, and a reader places a line at an exact spacing in its pitch as it likes
    brand, mode = built_in
    deck = tb.Deck("Numbers", brand=brand)
    deck.slide("The quarter", layout="numbers", numbers=tb.metrics(tb.metric("412", "boardings", change="+12")))
    deck.save(tmp_path / "numbers.pdf", mode=mode)
    deck.save(tmp_path / "numbers.pptx", mode=mode)
    shapes = {shape.name: shape for shape in Presentation(tmp_path / "numbers.pptx").slides[0].shapes}
    value, label = shapes["numbers 1"], shapes["numbers 1 label"]
    assert (value.text_frame.text, label.text_frame.text) == ("412", "boardings\v+12")
    # a text box's top is where Typst's text box starts: its first line's cap height
    found = (cast(Length, value.top).pt, cast(Length, label.top).pt)
    typst = (cap_top(tmp_path / "numbers.pdf", "412"), cap_top(tmp_path / "numbers.pdf", "boardings"))
    assert found == pytest.approx(typst, abs=0.05)


def test_a_deck_without_notes_has_no_notes_master(tmp_path):
    deck = tb.Deck("Short")
    deck.slide("Only a title.")
    deck.save(tmp_path / "short.pptx")
    files = parts(tmp_path / "short.pptx")
    assert not [name for name in files if "notes" in name.lower()]
    assert next(itertools.islice(xml(files["ppt/presentation.xml"]).iter(f"{P}notesMasterIdLst"), 1), None) is None


def test_a_cell_is_a_run_in_its_tone_and_strength_in_powerpoint(tmp_path):
    look = tb.Brand.load().style("table", "light", "slide")
    deck = tb.Deck("Cells")
    deck.slide("Status", tb.table([[tb.cell("Late", tone="danger", strong=True), "Early"]], columns=["State", "Other"]))
    deck.save(tmp_path / "cells.pptx")
    slide = xml(parts(tmp_path / "cells.pptx")["ppt/slides/slide1.xml"])
    runs = {cast(ElementTree.Element, run.find(f"{A}t")).text: run for run in slide.iter(f"{A}r")}
    late, early = (cast(ElementTree.Element, runs[name].find(f"{A}rPr")) for name in ("Late", "Early"))
    assert cast(ElementTree.Element, late.find(f"{A}solidFill/{A}srgbClr")).attrib["val"] == look.danger[1:].upper()
    assert look.danger[1:].upper() not in ElementTree.tostring(early, encoding="unicode").upper()
    faces = [cast(ElementTree.Element, rpr.find(f"{A}latin")).attrib["typeface"] for rpr in (late, early)]
    assert faces[0] != faces[1], "strong: the brand's strong weight is another face"


def test_markdown_cells_are_runs_in_powerpoint(tmp_path):
    deck = tb.Deck("Cells")
    deck.slide("Status", tb.table([["**Late** [log](https://example.test/log)"]], columns=["State"], markdown=True))
    deck.save(tmp_path / "cells.pptx")
    files = parts(tmp_path / "cells.pptx")
    slide = xml(files["ppt/slides/slide1.xml"])
    [link] = slide.iter(f"{A}hlinkClick")
    assert relations(files, "ppt/slides/slide1.xml")[link.attrib[f"{R}id"]] == "https://example.test/log"
    assert "**" not in "".join(t.text or "" for t in slide.iter(f"{A}t")), "the marks are not shown"


# --- a PowerPoint template, and the logo on its master ----------------------------------------------------------------

MARK = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 10"><rect width="20" height="10" fill="#7B2D8E"/></svg>'
POTX_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.template.main+xml"
PPTX_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
CONTENT_TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"


def _logo_kit(tmp_path, light_only_kit):
    return light_only_kit(
        tmp_path / "kit",
        '\n[page]\nlogo = "top-right"\n\n[logos]\nmark = "logos/mark.svg"\n',
        **{"logos/mark.svg": MARK},
    )


def test_a_potx_is_the_pptx_with_a_template_content_type_the_suffix_decides(tmp_path):
    deck = tb.Deck("Template")
    deck.slide("A slide", "Words.")
    assert deck.save(tmp_path / "d.pptx", tmp_path / "d.potx") == []
    types = {}
    for name in ("d.pptx", "d.potx"):
        overrides = xml(parts(tmp_path / name)["[Content_Types].xml"]).iter(f"{CONTENT_TYPES}Override")
        [types[name]] = [
            one.attrib["ContentType"] for one in overrides if one.attrib["PartName"] == "/ppt/presentation.xml"
        ]
    assert types == {"d.pptx": PPTX_TYPE, "d.potx": POTX_TYPE}


@pytest.mark.parametrize(("slides", "kept"), [(0, 0), (3, 3)], ids=["a blank template", "a template with its slides"])
def test_a_potx_holds_the_slides_of_the_deck_it_is_saved_from(slides, kept, tmp_path):
    """The template is the deck as it is: "New from template" starts from its slides, so a blank one is a deck with none
    (the guide says so)."""
    deck = tb.Deck("Template")
    for number in range(slides):
        deck.slide(f"Slide {number}", "Words.")
    assert deck.save(tmp_path / "d.potx") == []
    held = [name for name in parts(tmp_path / "d.potx") if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)]
    assert len(held) == kept


def test_a_potx_of_a_kit_with_logos_and_no_page_logo_says_its_master_has_none(tmp_path, light_only_kit):
    """A deck draws no logo where the kit places none (`[page] logo`), in PDF as in PowerPoint; a template is only its
    master, so a template without a logo is told, naming the key that places one. A deck with slides is not."""
    kit = light_only_kit(tmp_path / "kit", '\n[logos]\nmark = "logos/mark.svg"\n', **{"logos/mark.svg": MARK})
    problems = tb.Deck("Logo", brand=kit).save(tmp_path / "d.potx")
    assert [(problem.where, "[page] logo" in problem.why) for problem in problems] == [("slide master", True)]
    deck = tb.Deck("Logo", brand=kit)
    deck.slide("A slide", "Words.")
    assert deck.save(tmp_path / "d.pptx", tmp_path / "d.pdf") == []


def test_the_logo_is_on_the_slide_master_once_and_a_layout_that_places_no_logo_hides_it(tmp_path, light_only_kit):
    kit = _logo_kit(tmp_path, light_only_kit)
    deck = tb.Deck("Logo", brand=kit)
    deck.slide("A slide", "Words.")
    assert deck.save(tmp_path / "d.potx") == []
    saved = parts(tmp_path / "d.potx")
    assert len(list(xml(saved["ppt/slideMasters/slideMaster1.xml"]).iter(f"{P}pic"))) == 1
    named = {layout.name: layout for layout in tb.Brand.load(kit).layouts.values()}
    seen = {}
    for name, data in saved.items():
        if name.startswith("ppt/slideLayouts/slideLayout") and name.endswith(".xml"):
            root = xml(data)
            [slide] = root.iter(f"{P}cSld")
            seen[slide.attrib["name"]] = (
                len(list(root.iter(f"{P}pic"))),
                root.attrib.get("showMasterSp", "1"),
            )
    assert seen.keys() == named.keys()
    for name, (pictures, shows) in seen.items():
        if named[name].logo == "top-right":
            assert (pictures, shows) == (0, "1"), f"{name}: the master's logo shows through"
        else:
            assert shows == "0", f"{name}: places no logo at the master's corner, so it hides the master's"


# --- a running footer: a footer placeholder on the master, in each layout and on each slide ---------------------------


def test_a_footer_is_a_footer_placeholder_in_the_master_each_layout_and_each_slide(tmp_path):
    deck = tb.Deck("Harbour", footer="A made-up harbour, not a real business")
    deck.slide("Opening", layout="cover")
    deck.slide("The first point", "A line.")
    assert deck.save(tmp_path / "d.potx") == []
    saved = parts(tmp_path / "d.potx")

    def footers(name: str) -> list[str]:
        """The text of each footer placeholder (`ftr`) in the part."""
        return [
            "".join(one.text or "" for one in shape.iter(f"{A}t"))
            for shape in xml(saved[name]).iter(f"{P}sp")
            if any(ph.attrib.get("type") == "ftr" for ph in shape.iter(f"{P}ph"))
        ]

    shown = "A made-up harbour, not a real business"
    layouts = sorted(name for name in saved if re.fullmatch(r"ppt/slideLayouts/slideLayout\d+\.xml", name))
    assert len(footers("ppt/slideMasters/slideMaster1.xml")) == 1
    assert [footers(name) for name in layouts] == [[shown]] * len(layouts)
    assert [footers(f"ppt/slides/slide{n}.xml") for n in (1, 2)] == [[shown], [shown]]


def test_a_display_equation_is_a_picture_named_by_its_source_and_inline_maths_is_its_source_and_a_problem(tmp_path):
    deck = tb.Deck("Talk")
    deck.slide("Norton's law", "Strain rate is $dot(epsilon) = A sigma^n$.", tb.equation("a^2 + b^2 = c^2"))
    problems = deck.save(tmp_path / "talk.pptx")
    with zipfile.ZipFile(tmp_path / "talk.pptx") as archive:
        slide = ElementTree.fromstring(archive.read("ppt/slides/slide1.xml"))  # noqa: S314  (our own output)
    pictures = [pic.find(f"{P}nvPicPr/{P}cNvPr") for pic in slide.iter(f"{P}pic")]
    assert [picture.attrib["descr"] for picture in pictures if picture is not None] == ["a^2 + b^2 = c^2"]
    assert "dot(epsilon) = A sigma^n" in all_text(Presentation(tmp_path / "talk.pptx"))
    assert [problem.what for problem in problems] == [INLINE_MATHS]


def test_maths_in_a_caption_is_its_source_and_a_problem(tmp_path):
    deck = tb.Deck("Talk")
    deck.slide("Norton's law", tb.table([{"k": "v"}], caption="Strain rate is $dot(epsilon) = A sigma^n$ here."))
    problems = deck.save(tmp_path / "talk.pptx")
    assert [problem.what for problem in problems] == [INLINE_MATHS]
    assert "dot(epsilon) = A sigma^n" in all_text(Presentation(tmp_path / "talk.pptx"))


def test_a_numbered_list_counts_from_the_number_it_starts_at(tmp_path):
    deck = tb.Deck("Steps")
    deck.slide("Cast off", "7. fetch the lines\n8. cast off")
    assert deck.save(tmp_path / "steps.pptx") == []
    slide = xml(parts(tmp_path / "steps.pptx")["ppt/slides/slide1.xml"])
    steps = {
        "".join(t.text or "" for t in paragraph.iter(f"{A}t")): step.get("startAt")
        for paragraph in slide.iter(f"{A}p")
        for step in paragraph.iter(f"{A}buAutoNum")
    }
    assert steps == {"fetch the lines": "7", "cast off": "8"}
