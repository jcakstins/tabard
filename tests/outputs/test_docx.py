"""A report saved as Word (`Report.save("x.docx")`), read back as Word reads it: the report's text, headings, lists and
tables are Word's own, in named styles that name the brand's fonts; the page is the brand's paper and margins; the
running text, the logo and the kit's page art are in the headers and footers; figures are pictures with an SVG and a
PNG; links reach the web and their headings; the page and every heading show the brand's colours in each built-in
theme; and the same report gives the same bytes. The rules every Office file keeps, over every theme: test_ooxml.py.

Oracles: python-docx (tests only), reading the file as Word's object model; ISO 216 and ANSI paper sizes in Word's
twentieths of a point; the ECMA-376 rules Word repairs a file for (ids, relationships) and resolves a run's colour by
(its own, its paragraph style's and the styles that is based on, the document's default).
"""

import io
import itertools
import posixpath
import re
import xml.etree.ElementTree as ElementTree
import zipfile
from pathlib import Path
from typing import cast

import pdfplumber
import pytest
from docx import Document
from docx.enum.section import WD_ORIENT
from PIL import Image as PILImage
from PIL import ImageFont

import tabard as tb
from tabard.blocks import Paragraph, Run, Text

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
SVG_BLIP = "{http://schemas.microsoft.com/office/drawing/2016/SVG/main}svgBlip"
PAPER = {"a4": (11906, 16838), "us-letter": (12240, 15840)}
"""Each paper in Word's twentieths of a point: ISO 216 A4 (210 by 297 mm) and ANSI Letter (8.5 by 11 in), as Word
itself writes them."""


WORDS = [
    "Harbour review", "The winter quarter", "Harbour office", "2026", "412", "boardings", "+12", "97 %", "on time",
    "Danger", "Tides", "Tides close the inner berth twice a week.", "Launches", "second", "the log", "first berth",
    "second berth", "day crew", "night crew", "Berth", "Calls", "North", "140", "South", "96", "Calls per berth", "Day",
    "Two pilots.", "Night", "One pilot.", "schedule --tide high", "Words the pilots said.", "The route", "The harbour",
    "Back to", "launches",
]  # fmt: skip


@pytest.fixture(scope="module")
def saved(tmp_path_factory, a_report):
    """The every-kind report saved as Word in each mode."""
    folder = tmp_path_factory.mktemp("docx")
    report = a_report()
    assert report.save(folder / "light.docx") == []
    assert report.save(folder / "dark.docx", mode="dark") == []
    return folder


def parts(path: Path) -> dict[str, bytes]:
    """Every part of the file at `path`, by its name in the zip."""
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def xml(data: bytes) -> ElementTree.Element:
    """A part's XML."""
    return ElementTree.fromstring(data)  # noqa: S314  (our own output)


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


def value(element: ElementTree.Element, path: str) -> str:
    """The `w:val` of the element at `path` under `element` (a missing one fails the test)."""
    return next(element.iterfind(path)).attrib[f"{W}val"]


def every_text(path: Path) -> str:
    """Every text of the document's body, its tables (and tables in them) included, as one string."""
    body = xml(parts(path)["word/document.xml"])
    return " ".join("".join(t.text or "" for t in paragraph.iter(f"{W}t")) for paragraph in body.iter(f"{W}p"))


# --- what Word reads --------------------------------------------------------------------------------------------------


def test_every_word_of_the_report_is_text_in_the_file(saved):
    text = every_text(saved / "light.docx")
    assert [word for word in WORDS if word not in text] == []


@pytest.mark.parametrize(
    ("written", "read"),
    [
        pytest.param("a\x0bb", "ab", id="vertical tab, which XML 1.0 cannot hold, is left out"),
        pytest.param("a\x00b\x08c\x0cd\x0ee\x1ff", "abcdef", id="the other control characters are left out"),
        pytest.param("a\x7fb", "a\x7fb", id="delete, which XML 1.0 holds, stays"),
        pytest.param("a b\u00a0c", "a b\u00a0c", id="spaces stay"),
    ],
)
def test_a_character_xml_cannot_hold_is_left_out_of_the_text(written, read, tmp_path):
    report = tb.Report("Controls")
    report.add(f"x{written}y")
    assert report.save(tmp_path / "controls.docx") == []
    assert f"x{read}y" in every_text(tmp_path / "controls.docx")


def test_the_title_block_and_headings_are_in_their_styles(saved):
    document = Document(saved / "light.docx")
    cells = (cell for table in document.tables for row in table.rows for cell in row.cells)
    paragraphs = [*document.paragraphs, *(paragraph for cell in cells for paragraph in cell.paragraphs)]  # a cover's
    styled = {paragraph.text: getattr(paragraph.style, "name", None) for paragraph in paragraphs if paragraph.text}
    assert styled["Harbour review"] == "Title"
    assert styled["The winter quarter"] == "Subtitle"
    assert styled["Launches"] == "Heading 1"  # the report's top heading level
    assert styled["Calls per berth"] == "Caption"


@pytest.mark.parametrize("title", ["plain", "band", "cover"])
def test_a_cover_rule_is_a_border_over_the_title_its_share_of_the_measure(title, tmp_path, light_only_kit):
    toml = f'\n[page]\ntitle = "{title}"\n\n[cover]\nrule = "primary"\nrule-length = 0.25\n'
    kit = light_only_kit(tmp_path / "kit", toml)
    report = tb.Report("Ruled", brand=kit)
    report.add("Words.")
    report.save(tmp_path / "r.docx")
    paragraphs = list(xml(parts(tmp_path / "r.docx")["word/document.xml"]).iter(f"{W}p"))
    ruled = [index for index, paragraph in enumerate(paragraphs) if paragraph.find(f".//{W}pBdr/{W}top") is not None]
    assert len(ruled) == 1
    rule = paragraphs[ruled[0]]
    assert next(rule.iterfind(f".//{W}pBdr/{W}top")).attrib[f"{W}color"] == "7B2D8E"
    assert "".join(t.text or "" for t in paragraphs[ruled[0] + 1].iter(f"{W}t")) == "Ruled", "over the title"
    width = (210 - 2 * 22) / 25.4 * 1440  # A4 less the theme's margins (22 mm), in twips
    right = int(next(rule.iterfind(f".//{W}ind")).attrib[f"{W}right"])
    assert right == pytest.approx(0.75 * width, abs=2), "the border spans the first quarter of the measure"


def named_styles(styles: ElementTree.Element) -> dict[str, str]:
    """Each style's name by its id."""
    return {style.attrib[f"{W}styleId"]: value(style, f"{W}name") for style in styles.iter(f"{W}style")}


def words_of(element: ElementTree.Element) -> str:
    """The text of `element`."""
    return "".join(t.text or "" for t in element.iter(f"{W}t"))


def test_each_kind_of_text_is_in_a_named_style_with_the_brands_look_and_no_look_of_its_own(saved, word_look):
    # a user's Word file carried every font, size and colour on each run: choosing a style in Word gave none of it
    brand = tb.Brand.load().plain  # a report's look by default: the title block a band in [cover]'s colours
    text, quote, code = brand.style("text", "light", "page"), brand.style("quote"), brand.style("code", "light", "page")
    table, note, card = brand.style("table", "light", "page"), brand.style("note"), brand.style("card", "light", "page")
    metric, cover = brand.style("metric", "light", "page"), brand.style("cover", "light", "page")
    expected = {  # the paragraph's words: its style's name, then its font role, size, colour and slant
        "Harbour review": ("Title", "heading", cover.title_size, cover.title, False),
        "The winter quarter": ("Subtitle", "body", cover.subtitle_size, cover.text, False),
        "Launches": ("heading 1", "heading", brand.heading_size(0, "page"), text.heading, False),
        "first berth": ("List Number", "body", text.size, text.color, False),
        "day crew": ("List Bullet", "body", text.size, text.color, False),
        "Words the pilots said.": ("Quote", quote.font, quote.size, quote.color, quote.style == "italic"),
        "schedule --tide high": ("Code", "mono", code.size, code.color, False),
        "Calls per berth": ("caption", "body", text.caption_size, text.muted, False),
        "Berth": ("Table Heading", "body", table.size, table.header_text, False),
        "North": ("Table Text", "body", table.size, table.text, False),
        "Tides": ("Note Title", "body", note.title_size, note.text, False),
        "Tides close the inner berth twice a week.": ("Note Text", "body", note.size, note.text, False),
        "Day": ("Card Title", "heading", card.title_size, card.title, False),
        "Two pilots.": ("Card Text", "body", card.size, card.text, False),
        "412": ("Metric Value", "heading", metric.value_size, metric.value, False),
        "boardings+12": ("Metric Label", "body", metric.label_size, metric.label, False),
    }
    files = parts(saved / "light.docx")
    styles = xml(files["word/styles.xml"])
    names = named_styles(styles)
    found: dict[str, tuple[object, ...]] = {}
    faces: dict[str, str] = {}
    for paragraph in xml(files["word/document.xml"]).iter(f"{W}p"):
        words = words_of(paragraph)
        if words in expected:
            named = [names[style.attrib[f"{W}val"]] for style in paragraph.iterfind(f"{W}pPr/{W}pStyle")]
            first = next(paragraph.iterfind(f"{W}r"))
            given, said = word_look(styles, paragraph, first)
            shown = given | said
            own = [element.tag[len(W) :] for element in first.iterfind(f"{W}rPr/*")]
            found[words] = (named, float(str(shown["sz"])) / 2, f"#{shown['color']}", shown.get("i", False), own)
            faces[words] = str(shown["rFonts"])
    assert found == {
        words: ([named], pytest.approx(size, abs=0.25), color.upper(), italic, [])  # sizes in half-points
        for words, (named, _, size, color, italic) in expected.items()
    }
    families = {words: brand.font(role).family for words, (_, role, *_) in expected.items()}
    assert {words: face for words, face in faces.items() if not face.startswith(families[words])} == {}


def test_the_styles_hold_the_spacing_the_document_uses(saved):
    # styles had no space before or after: a paragraph typed in Word sat on the one above it
    files = parts(saved / "light.docx")
    styles = xml(files["word/styles.xml"])
    names = named_styles(styles)
    by_name = {names[style.attrib[f"{W}styleId"]]: style for style in styles.iter(f"{W}style")}
    body = xml(files["word/document.xml"])
    spaced = {  # a paragraph in the flow of the text, its style's name
        "The second launch carried the gain; see the log.": "Normal",
        "Launches": "heading 1",
        "Calls per berth": "caption",
    }
    found = {
        names.get(next((s.attrib[f"{W}val"] for s in p.iterfind(f"{W}pPr/{W}pStyle")), "Normal"), "Normal"): (
            next(p.iterfind(f"{W}pPr/{W}spacing")).attrib
        )
        for p in body.iter(f"{W}p")
        if words_of(p) in spaced
    }
    held = {name: next(by_name[name].iterfind(f"{W}pPr/{W}spacing")).attrib for name in spaced.values()}
    # each is under a line of another kind (a heading, a box, a table), so only its line is its style's
    lines = {name: (spacing[f"{W}line"], spacing[f"{W}lineRule"]) for name, spacing in held.items()}
    assert {name: (spacing[f"{W}line"], spacing[f"{W}lineRule"]) for name, spacing in found.items()} == lines
    assert all(int(spacing[f"{W}before"]) > 0 for spacing in held.values())


def test_a_paragraph_under_its_own_kind_has_its_styles_spacing(tmp_path):
    # a style's space is the one under a line of its own kind: what a paragraph typed in Word gets
    report = tb.Report("Spacing", title_block="plain")
    report.add("The first launch.", "The second launch.")
    report.save(tmp_path / "spacing.docx")
    files = parts(tmp_path / "spacing.docx")
    [normal] = [
        style for style in xml(files["word/styles.xml"]).iter(f"{W}style") if style.get(f"{W}styleId") == "Normal"
    ]
    [second] = [p for p in xml(files["word/document.xml"]).iter(f"{W}p") if words_of(p) == "The second launch."]
    spacing = [next(element.iterfind(f"{W}pPr/{W}spacing")).attrib for element in (second, normal)]
    assert spacing[0] == spacing[1]


def test_lists_are_in_list_styles_whose_numbering_is_their_kind(saved):
    files = parts(saved / "light.docx")
    styles = xml(files["word/styles.xml"])
    numbering = xml(files["word/numbering.xml"])
    abstract = {num.attrib[f"{W}numId"]: value(num, f"{W}abstractNumId") for num in numbering.iter(f"{W}num")}
    formats = {
        element.attrib[f"{W}abstractNumId"]: value(element, f"{W}lvl/{W}numFmt")
        for element in numbering.iter(f"{W}abstractNum")
    }
    kinds = {
        value(style, f"{W}name"): formats[abstract[value(style, f"{W}pPr/{W}numPr/{W}numId")]]
        for style in styles.iter(f"{W}style")
        if style.find(f"{W}pPr/{W}numPr") is not None
    }
    assert kinds == {"List Bullet": "bullet", "List Number": "decimal"}


def test_a_table_is_in_a_table_style_with_the_brands_header_rules_and_stripes(tmp_path):
    brand = tb.Brand.load().replace({"plain": {"table": {"stripes": True}}})
    report = tb.Report("Stripes", brand=brand)
    report.add(tb.table([{"Berth": "North"}, {"Berth": "South"}, {"Berth": "East"}]))
    report.save(tmp_path / "r.docx")
    files = parts(tmp_path / "r.docx")
    look_of = brand.plain.style("table", "light", "page")  # a report's look by default
    [table] = [t for t in xml(files["word/document.xml"]).iter(f"{W}tbl") if "Berth" in words_of(t)]
    named = value(table, f"{W}tblPr/{W}tblStyle")
    [style] = [s for s in xml(files["word/styles.xml"]).iter(f"{W}style") if s.attrib[f"{W}styleId"] == named]
    parts_of = {kind.attrib[f"{W}type"]: kind for kind in style.iterfind(f"{W}tblStylePr")}
    tblLook = next(table.iterfind(f"{W}tblPr/{W}tblLook"))
    assert (tblLook.attrib[f"{W}firstRow"], tblLook.attrib[f"{W}noHBand"]) == ("1", "0")
    assert {
        "header": shown(next(parts_of["firstRow"].iterfind(f"{W}tcPr/{W}shd")), f"{W}fill"),
        "header text": shown(next(parts_of["firstRow"].iterfind(f"{W}rPr/{W}color"))),
        "stripe": shown(next(parts_of["band2Horz"].iterfind(f"{W}tcPr/{W}shd")), f"{W}fill"),
        "rules": shown(next(style.iterfind(f"{W}tblPr/{W}tblBorders/{W}insideH")), f"{W}color"),
    } == {
        "header": look_of.header.upper(),
        "header text": look_of.header_text.upper(),
        "stripe": look_of.stripe.upper(),
        "rules": look_of.border.upper(),
    }


def test_each_style_names_the_brands_fonts(saved):
    styles = Document(saved / "light.docx").styles
    # the heading weight (600) by its legacy family, as fontTools reads name ID 1 of Figtree-SemiBold.ttf
    assert styles["Heading 1"].font.name == "Figtree SemiBold"
    assert styles["Normal"].font.name == "Figtree"
    assert styles["Code"].font.name == "IBM Plex Mono"
    brand = tb.Brand.load()
    assert styles["Normal"].font.size.pt == pytest.approx(brand.size("body", "page"), abs=0.25)  # half-points


def test_a_table_is_a_native_table_its_header_repeated_on_each_page(saved):
    document = Document(saved / "light.docx")
    [table] = [table for table in document.tables if table.cell(0, 0).text == "Berth"]
    assert [[cell.text for cell in row.cells] for row in table.rows] == [
        ["Berth", "Calls"],
        ["North", "140"],
        ["South", "96"],
    ]
    header = table.rows[0]._tr  # noqa: SLF001  (python-docx's own element, the oracle's)
    assert header.find(f"{W}trPr/{W}tblHeader") is not None


@pytest.mark.parametrize(
    ("items", "said"),
    [
        pytest.param(["One.", tb.page_break(), "Two."], ["One.", "break", "Two."], id="what follows starts a page"),
        pytest.param(["One.", tb.page_break(), tb.page_break(), "Two."], ["One.", "break", "Two."], id="two make one"),
        pytest.param(["One.", tb.page_break()], ["One."], id="at the end, none"),
        pytest.param([tb.page_break(), "One."], ["break", "One."], id="after the title block, one"),
    ],
)
def test_a_page_break_starts_what_follows_on_a_new_page(items, said, tmp_path):
    report = tb.Report("Breaks")
    report.add(*items)
    report.save(tmp_path / "r.docx")
    body = next(xml(parts(tmp_path / "r.docx")["word/document.xml"]).iter(f"{W}body"))
    found = [
        "break" if child.find(f"{W}pPr/{W}pageBreakBefore") is not None else words_of(child)
        for child in body
        if child.tag == f"{W}p"
    ]
    assert [part for part in found if part in ("One.", "Two.", "break")] == said


TWIPS_PER_MM = 1440 / 25.4
EMU_PER_MM = 36000
"""ECMA-376 Part 1, 20.1.2.1: 360000 EMU to the centimetre."""


def anchored_at(anchor: ElementTree.Element) -> tuple[int, int, int, int]:
    """Where a drawing anchored to the page is, in EMU: its left, its top, its width and its height."""
    extent = next(anchor.iterfind(f"{WP}extent")).attrib
    across, down = (int(anchor.findtext(f"{WP}{side}/{WP}posOffset") or "") for side in ("positionH", "positionV"))
    return across, down, int(extent["cx"]), int(extent["cy"])


def test_a_page_layouts_areas_are_text_boxes_at_their_boxes_on_the_pages_that_show_them(tmp_path, a_letter):
    # Pages ignores a frame's place (a paragraph's framePr): it set the letter's address, date and subject in the text.
    # A text box anchored to the page is where every reader shows it: the first page's in the text's first paragraph,
    # the later pages' in their header
    a_letter().save(tmp_path / "letter.docx")
    files = parts(tmp_path / "letter.docx")
    expected = {  # the words an area shows, on the first page and on the later ones: its box on A4 in millimetres,
        # as letter.toml and letter-next.toml give it (a negative width reaching that far from the right edge)
        "word/document.xml": {
            "Ms A ReedHarbour Ltd": (25, 50, 85, 40),
            "4 December 2026": (125, 50, 210 - 20 - 125, 6),
            "Berth fees for 2027": (25, 98, 210 - 20 - 25, 12),
        },
        "word/header2.xml": {"Ms A Reed": (60, 13, 70, 6)},
    }
    for part, areas in expected.items():
        anchors = list(xml(files[part]).iter(f"{WP}anchor"))
        found = {
            words_of(box): anchored_at(anchor)
            for anchor in anchors
            for box in anchor.iter(f"{W}txbxContent")
            if words_of(box) in areas
        }
        assert found == {words: tuple(side * EMU_PER_MM for side in box) for words, box in areas.items()}, part
        sides = {
            position.attrib["relativeFrom"] for anchor in anchors for position in anchor if "position" in position.tag
        }
        assert sides == {"page"}, part
    numbers = [field.attrib[f"{W}instr"] for field in xml(files["word/header2.xml"]).iter(f"{W}fldSimple")]
    assert numbers == ["PAGE"], "the later pages' number"
    body = xml(files["word/document.xml"])
    assert "Title" not in {named.attrib[f"{W}val"] for named in body.iter(f"{W}pStyle")}, "no title block"
    margins = next(body.iter(f"{W}pgMar")).attrib
    assert [int(margins[f"{W}{side}"]) for side in ("top", "left", "right", "bottom")] == [
        round(mm * TWIPS_PER_MM) for mm in (30, 25, 20, 40)
    ], "the later pages' flow"
    # the first page's flow starts lower, by two paragraphs as tall, the first holding its areas: Quick Look sets an
    # empty line of any height as a line of text, and Pages drops the space before the document's first paragraph
    first, spacer = list(next(body.iter(f"{W}body")))[:2]
    spacings = [next(paragraph.iterfind(f"{W}pPr/{W}spacing")).attrib for paragraph in (first, spacer)]
    tall = sum(int(spacing[f"{W}before"]) + int(spacing[f"{W}line"]) for spacing in spacings)
    assert tall == pytest.approx((116 - 30) * TWIPS_PER_MM, abs=1)
    assert {words_of(box) for box in first.iter(f"{W}txbxContent")} >= set(expected["word/document.xml"])


NOTICE = """\
format = 1
medium = "page"
description = "A report that says on every page that it is confidential."
title = "plain"

[areas.body]
takes = "flow"

[areas.notice]
takes = "text"
text = "Confidential"
edge = "bottom"

[areas.page]
takes = "report"
show = ["page"]
edge = "bottom"
align = "right"
"""


def test_a_page_layouts_lines_in_the_margins_are_each_pages_footer(tmp_path, light_only_kit):
    kit = light_only_kit(tmp_path / "kit", "", **{".tabard/layouts/notice.toml": NOTICE})
    report = tb.Report("Ships", brand=kit, layout="notice")
    report.add("Words of the report. " * 900)
    report.save(tmp_path / "r.docx")
    files = parts(tmp_path / "r.docx")
    for part in ("word/footer1.xml", "word/footer2.xml"):
        [line] = xml(files[part]).iter(f"{W}p")
        assert words_of(line) == "Confidential2", part  # the number a field, its text Word's own
        assert [field.attrib[f"{W}instr"] for field in line.iter(f"{W}fldSimple")] == ["PAGE"], part
    assert "Ships" in words_of(xml(files["word/document.xml"])), "the title block"


FOOTER = """\
format = 1
medium = "page"
description = "A report's later pages: the kit's mark at the start of the foot, the page number at its end."

[areas.body]
takes = "flow"

[areas.mark]
takes = "logo"
logo = "mark"
edge = "bottom"
align = "left"

[areas.page]
takes = "report"
show = ["page"]
edge = "bottom"
align = "right"
"""
"""A kit's own later pages (`report-quiet`) with its logo in the footer's line."""


def test_a_logo_in_a_margins_line_is_a_picture_in_the_later_pages_footer(tmp_path, light_only_kit):
    files = {"logos/mark.svg": LOGO, ".tabard/layouts/report-quiet.toml": FOOTER}
    kit = light_only_kit(tmp_path / "kit", '\n[logos]\nmark = { on-light = "logos/mark.svg" }\n', **files)
    report = tb.Report("Ships", brand=kit)
    report.add("Words of the report. " * 900)
    assert report.save(tmp_path / "r.docx") == []
    saved = parts(tmp_path / "r.docx")
    pictures = [len(list(xml(saved[f"word/footer{n}.xml"]).iter(f"{WP}inline"))) for n in (1, 2)]
    assert pictures == [0, 1], "the first page's footer has none; the later pages' the logo"
    [line] = xml(saved["word/footer2.xml"]).iter(f"{W}p")
    assert [field.attrib[f"{W}instr"] for field in line.iter(f"{W}fldSimple")] == ["PAGE"], "the number beside it"


def test_a_paragraph_leading_into_what_follows_keeps_with_it_and_no_other(tmp_path):
    picture = tmp_path / "box.svg"
    picture.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="30"/>', encoding="utf-8")
    report = tb.Report("Lead-ins")
    report.add("A plain opening.", "Counted at dawn:", "- wrens\n- robins", "Then this one, before a table.")
    report.add(tb.table([{"Bird": "Wren", "Count": 4}]), "Before a picture.", tb.image(picture, alt="A box"))
    report.add("The last word.")
    report.save(tmp_path / "r.docx")
    kept = {p.text: bool(p.paragraph_format.keep_with_next) for p in Document(str(tmp_path / "r.docx")).paragraphs}
    assert {words: kept[words] for words in ("A plain opening.", "The last word.")} == dict.fromkeys(
        ("A plain opening.", "The last word."), False
    )
    assert all(kept[words] for words in ("Counted at dawn:", "Then this one, before a table.", "Before a picture."))


def test_a_hard_line_break_is_a_break_inside_its_paragraph(tmp_path):
    # an address block showed on one line in Word: the break had joined the text around it
    report = tb.Report("Breaks")
    report.add("Harbour Ltd  \n12 Dock Road\\\nBristol")
    report.save(tmp_path / "r.docx")
    body = xml(parts(tmp_path / "r.docx")["word/document.xml"])
    [paragraph] = [p for p in body.iter(f"{W}p") if "Bristol" in "".join(t.text or "" for t in p.iter(f"{W}t"))]
    shown = [
        "\n" if run.find(f"{W}br") is not None else "".join(t.text or "" for t in run.iter(f"{W}t"))
        for run in paragraph.iter(f"{W}r")
    ]
    assert shown == ["Harbour Ltd", "\n", "12 Dock Road", "\n", "Bristol"]


def test_lists_are_numbered_and_bulleted_each_numbered_list_from_one(saved):
    files = parts(saved / "light.docx")
    body = xml(files["word/document.xml"])
    numbered = {
        "".join(t.text or "" for t in paragraph.iter(f"{W}t")): value(paragraph, f"{W}pPr/{W}numPr/{W}numId")
        for paragraph in body.iter(f"{W}p")
        if paragraph.find(f"{W}pPr/{W}numPr") is not None
    }
    assert set(numbered) == {"first berth", "second berth", "day crew", "night crew"}
    assert numbered["first berth"] == numbered["second berth"] != numbered["day crew"] == numbered["night crew"]
    numbering = xml(files["word/numbering.xml"])
    formats = {
        num.attrib[f"{W}numId"]: next(
            value(abstract, f"{W}lvl/{W}numFmt")
            for abstract in numbering.iter(f"{W}abstractNum")
            if abstract.attrib[f"{W}abstractNumId"] == value(num, f"{W}abstractNumId")
        )
        for num in numbering.iter(f"{W}num")
    }
    assert (formats[numbered["first berth"]], formats[numbered["day crew"]]) == ("decimal", "bullet")


@pytest.mark.parametrize("paper", ["a4", "us-letter"])
def test_the_page_is_the_brands_paper_and_margins(paper, tmp_path):
    brand = tb.Brand.load().replace({"page": {"paper": paper}})
    report = tb.Report("Paper", brand=brand)
    report.add("Words.")
    report.save(tmp_path / "paper.docx")
    margin = brand.space("margin", "page") / 25.4 * 1440  # mm to twips
    for section in Document(tmp_path / "paper.docx").sections:  # the cover's and the content's
        sizes = (section.page_width, section.page_height, section.top_margin, section.left_margin)
        width, height, top, left = (getattr(size, "twips", None) for size in sizes)
        assert (width, height) == pytest.approx(PAPER[paper], abs=2)
        assert (top, left) == pytest.approx((margin, margin), abs=1)


def test_a_reports_format_is_its_word_page_turned_as_it_is(tmp_path):
    report = tb.Report("Paper", format="a5 landscape")
    report.add("Words.")
    report.save(tmp_path / "paper.docx")
    for section in Document(tmp_path / "paper.docx").sections:
        width, height = (getattr(size, "twips", None) for size in (section.page_width, section.page_height))
        assert (width, height) == pytest.approx((210 / 25.4 * 1440, 148 / 25.4 * 1440), abs=2)  # ISO A5 across
        assert section.orientation == WD_ORIENT.LANDSCAPE


@pytest.mark.parametrize(
    ("title", "first_page"),
    [
        pytest.param("plain", "first", id="one section, its first page's footer apart"),
        pytest.param("cover", "default", id="a cover's own section, then the content's"),
    ],
)
def test_the_page_number_runs_from_the_second_page(title, first_page, tmp_path):
    report = tb.Report("Numbers", brand=tb.Brand.load().replace({"page": {"title": title}}), plain=False)
    report.add("Words " * 900)
    report.save(tmp_path / "r.docx")
    files = parts(tmp_path / "r.docx")
    related = relations(files, "word/document.xml")
    sections = list(xml(files["word/document.xml"]).iter(f"{W}sectPr"))

    def numbers(section: ElementTree.Element, which: str) -> list[str]:
        """The fields of the footer `section` gives its `which` pages."""
        [named] = [ref for ref in section.iterfind(f"{W}footerReference") if ref.attrib[f"{W}type"] == which]
        footer = xml(files[related[named.attrib[f"{R}id"]]])
        return [field.attrib[f"{W}instr"] for field in footer.iter(f"{W}fldSimple")]

    assert (numbers(sections[0], first_page), numbers(sections[-1], "default")) == ([], ["PAGE"])
    assert (sections[0].find(f"{W}titlePg") is not None) == (first_page == "first")


# --- pictures, the theme, links ---------------------------------------------------------------------------------------


def test_figures_and_images_are_pictures_with_an_svg_its_text_outlined_and_a_png(saved):
    files = parts(saved / "light.docx")
    related = relations(files, "word/document.xml")
    blips = list(xml(files["word/document.xml"]).iter(f"{A}blip"))
    assert len(blips) == 2  # the figure and the image
    for blip in blips:
        assert files[related[blip.attrib[f"{R}embed"]]].startswith(b"\x89PNG\r\n\x1a\n")
        [svg] = list(blip.iter(SVG_BLIP))
        assert b"<text" not in files[related[svg.attrib[f"{R}embed"]]]


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_theme_is_the_brands_in_the_mode_saved(mode, saved):
    brand = tb.Brand.load().plain  # a report's look by default
    files = parts(saved / f"{mode}.docx")
    theme = xml(files["word/theme/theme1.xml"])
    slots = {
        element.tag[len(A) :]: element[0].attrib["val"]
        for element in theme.iter()
        if element.tag[len(A) :] in ("dk1", "lt1")
    }
    assert slots == {"dk1": brand.color("text", mode)[1:], "lt1": brand.color("background", mode)[1:]}


@pytest.mark.parametrize("plain", [True, False])
def test_a_plain_report_has_no_page_colour_and_the_kits_own_look_its_paper(plain, tmp_path):
    brand = tb.Brand.load("larchmere")  # pale rose paper
    report = tb.Report("Paper", brand=brand, plain=plain)
    report.add("Words.")
    assert report.save(tmp_path / "r.docx") == []
    files = parts(tmp_path / "r.docx")
    background = xml(files["word/document.xml"]).find(f"{W}background")
    shows = xml(files["word/settings.xml"]).find(f"{W}displayBackgroundShape") is not None
    if plain:
        assert (background, shows) == (None, False)
    else:
        assert background is not None
        assert (shown(background, f"{W}color"), shows) == (brand.color("background").upper(), True)


@pytest.mark.parametrize("ending", ["summary", "page break", "cover"])
def test_what_starts_a_page_has_no_space_above_it(ending, tmp_path):
    # Typst drops the space above a block at a page's top; Word kept a heading's, and LibreOffice set the report
    # proper's first page 25 points low, and the page after a cover 30
    report = tb.Report("Breaks", brand="moraine", title_block="band" if ending == "page break" else "cover")
    if ending == "cover":
        report.add("## Introduction", "Words.")
    elif ending == "summary":
        report.summary("The short of it.")
        report.add("## Introduction", "Words.")
    else:
        report.add("Words.", tb.page_break(), "## Introduction", "Words.")
    report.save(tmp_path / "r.docx")
    assert space_before(tmp_path / "r.docx", "Introduction") == 0


@pytest.mark.parametrize(
    ("summary", "title_block", "breaks"),
    [
        pytest.param(True, "plain", 0, id="a summary runs on into the report"),
        pytest.param(True, "band", 0, id="under a band too"),
        pytest.param(True, "cover", 1, id="after a cover it ends its page"),
        pytest.param(False, "band", 0, id="no summary, no break"),
    ],
)
def test_the_summary_ends_its_page_in_word_only_after_a_cover(summary, title_block, breaks, tmp_path):
    report = tb.Report("Summary first", title_block=title_block)
    report.add("## Introduction", "Words of the report.")
    if summary:
        report.summary("The short of it.")
    assert report.save(tmp_path / "r.docx") == []
    body = next(xml(parts(tmp_path / "r.docx")["word/document.xml"]).iter(f"{W}body"))
    words = ["".join(t.text or "" for t in child.iter(f"{W}t")) for child in body]
    found = [at for at, child in enumerate(body) if child.find(f"{W}pPr/{W}pageBreakBefore") is not None]
    assert len(found) == breaks
    if breaks:
        before, after = " ".join(words[: found[0]]), " ".join(words[found[0] :])
        assert "The short of it." in before
        assert after.split()[:2] == ["Introduction", "Words"]


def related(files: dict[str, bytes], part: str, kind: str) -> str:
    """The one part `part` (the package for `""`) relates to by a relationship of `kind` (the last word of its type)."""
    folder, name = posixpath.split(part)
    [target] = [
        posixpath.normpath(posixpath.join(folder, element.attrib["Target"]))
        for element in xml(files[posixpath.join(folder, "_rels", f"{name}.rels")])
        if element.attrib["Type"].rsplit("/", 1)[1] == kind
    ]
    return target


def shown(element: ElementTree.Element, attribute: str = f"{W}val") -> str:
    """The colour a `w:color` or `w:background` shows: its literal. Word shows a `w:themeColor` instead, which the
    writer names nowhere: resolve it here before it does."""
    assert f"{W}themeColor" not in element.attrib
    return "#" + element.attrib[attribute].upper()


def run_color(styles: ElementTree.Element, paragraph: ElementTree.Element) -> str:
    """The colour of `paragraph`'s first run as Word resolves it (ECMA-376 Part 1, 17.7.2): the run's own, else its
    paragraph style's, else that of each style it is based on in turn, else the document's default."""
    by_id = {style.attrib[f"{W}styleId"]: style for style in styles.iter(f"{W}style")}
    found = list(next(paragraph.iterfind(f"{W}r")).iterfind(f"{W}rPr/{W}color"))
    named = [element.attrib[f"{W}val"] for element in paragraph.iterfind(f"{W}pPr/{W}pStyle")]
    while named:
        style = by_id[named[0]]
        found += style.iterfind(f"{W}rPr/{W}color")
        named = [element.attrib[f"{W}val"] for element in style.iterfind(f"{W}basedOn")]
    found += styles.iterfind(f"{W}docDefaults/{W}rPrDefault/{W}rPr/{W}color")
    return shown(found[0])


def test_the_page_and_each_heading_are_the_brands_colours_as_word_resolves_them(built_in, tmp_path):
    brand, mode = built_in
    report = tb.Report("Harbour review", brand=brand, plain=False)  # the kit's own paper
    report.add("## Launches", "The second launch carried the gain.", "### At night", "One pilot.")
    assert report.save(tmp_path / "report.docx", mode=mode) == []
    files = parts(tmp_path / "report.docx")
    document = related(files, "", "officeDocument")
    body = xml(files[document])
    settings = xml(files[related(files, document, "settings")])
    styles = xml(files[related(files, document, "styles")])
    headings = {
        "".join(t.text or "" for t in paragraph.iter(f"{W}t")): run_color(styles, paragraph)
        for paragraph in body.iter(f"{W}p")
        if any(value.startswith("Heading") for value in (e.attrib[f"{W}val"] for e in paragraph.iter(f"{W}pStyle")))
    }
    for depth in (1, 2):  # a heading typed in Word: its style's colour
        typed = f'<w:p xmlns:w="{W[1:-1]}"><w:pPr><w:pStyle w:val="Heading{depth}"/></w:pPr><w:r/></w:p>'
        headings[f"Heading{depth}"] = run_color(styles, xml(typed.encode()))
    heading = brand.style("text", mode).heading.upper()
    paper, found = brand.color("background", mode).upper(), body.find(f"{W}background")
    shows = settings.find(f"{W}displayBackgroundShape") is not None  # else Word shows no page colour
    page = (None, False) if found is None else (shown(found, f"{W}color"), shows)
    assert page == ((None, False) if paper == "#FFFFFF" else (paper, True)), "white paper is Word's own"
    assert headings == dict.fromkeys(("Launches", "At night", "Heading1", "Heading2"), heading)


def test_every_colour_in_the_document_is_the_brands(saved, colors_of):
    files = parts(saved / "light.docx")
    found = {
        value
        for name in ("word/document.xml", "word/styles.xml", "word/footer2.xml")
        for element in xml(files[name]).iter()
        for key, value in element.attrib.items()
        if key in (f"{W}color", f"{W}fill") and value != "auto"
    }
    assert found
    assert {f"#{color}" for color in found} <= {color.upper() for color in colors_of(tb.Brand.load())}


def test_links_reach_the_web_and_the_bookmark_on_their_heading(saved):
    files = parts(saved / "light.docx")
    body = xml(files["word/document.xml"])
    links = list(body.iter(f"{W}hyperlink"))
    outside = [
        relations(files, "word/document.xml")[link.attrib[f"{R}id"]] for link in links if f"{R}id" in link.attrib
    ]
    assert outside == ["https://example.test/log"]
    [anchor] = [link.attrib[f"{W}anchor"] for link in links if f"{W}anchor" in link.attrib]
    [mark] = [mark for mark in body.iter(f"{W}bookmarkStart") if mark.attrib[f"{W}name"] == anchor]
    heading = next(paragraph for paragraph in body.iter(f"{W}p") if mark in list(paragraph))
    assert "".join(t.text or "" for t in heading.iter(f"{W}t")) == "Launches"
    assert re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", anchor)  # a name Word keeps (ECMA-376 Part 1, 17.13.6.2)


LOGO = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="60" height="12">'
    '<text x="0" y="10" font-family="Lexend" font-size="10">Fernmark</text></svg>'
)
ART = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="#AA0000"/></svg>'
)
KIT = (
    '\n[logos]\nmark = { on-light = "logos/mark.svg" }\n\n[page]\ntitle = "plain"\nlogo = "top-right"\n'
    'running = "full"\n'
    '\n[[art.page]]\nasset = "marks/arc.svg"\nbox = [0.6, 0.7, 0.4, 0.3]\nopacity = 0.3\n'
)


def test_the_logo_running_text_and_page_art_are_on_every_page(tmp_path, light_only_kit):
    kit = light_only_kit(tmp_path / "kit", KIT, **{"logos/mark.svg": LOGO, "marks/arc.svg": ART})
    report = tb.Report("Logos", author="Harbour office", brand=kit, plain=False)
    report.add("Words.")
    report.save(tmp_path / "kit.docx")
    files = parts(tmp_path / "kit.docx")
    # the first page's art in its text, with what else is on that page at a box; the later ones' in their header
    for part in ("word/document.xml", "word/header2.xml"):
        anchored = [anchor for anchor in xml(files[part]).iter(f"{WP}anchor") if anchor.attrib["behindDoc"] == "1"]
        assert [anchored_at(anchor)[0] for anchor in anchored] == [round(0.6 * 210 * EMU_PER_MM)], part  # 60 % of A4
    for header in ("word/header1.xml", "word/header2.xml"):
        assert len(list(xml(files[header]).iter(f"{WP}inline"))) == 1, header  # the logo, top right
    second = " ".join(t.text or "" for t in xml(files["word/header2.xml"]).iter(f"{W}t"))
    assert "Logos" in second  # the running title, from the second page
    assert "Logos" not in " ".join(t.text or "" for t in xml(files["word/header1.xml"]).iter(f"{W}t"))


@pytest.mark.parametrize(
    ("corner", "layouts", "kind"),
    [
        pytest.param("top-left", {}, "header", id="the kit's corner, top"),
        pytest.param("bottom-right", {}, "footer", id="the kit's corner, bottom"),
        pytest.param("none", {".tabard/layouts/report-quiet.toml": FOOTER}, "footer", id="a logo area at an edge"),
    ],
)
@pytest.mark.parametrize("logo", [7, 12])
def test_a_logo_sits_in_the_margin_where_typst_sets_it_clear_of_the_text(
    corner, layouts, kind, logo, tmp_path, light_only_kit
):
    # a 12 mm logo over a plain title touched it in LibreOffice: the header was placed for a line of text, so the logo
    # hung down to the text. Typst ends a header 30 % of the margin above the text (and starts a footer as far below
    # it): `page.header-ascent` and `footer-descent`, its defaults
    toml = f'\n[logos]\nmark = {{ on-light = "logos/mark.svg" }}\n\n[page]\ntitle = "plain"\nlogo = "{corner}"\n'
    files = {"logos/mark.svg": LOGO, **layouts}
    kit = light_only_kit(tmp_path / "kit", toml + f"\n[space.page]\nlogo = {logo}\n", **files)
    report = tb.Report("Logo", brand=kit, plain=False)
    report.add("Words.")
    report.save(tmp_path / "r.docx")
    files = parts(tmp_path / "r.docx")
    margin = tb.Brand.load(kit).space("margin", "page") / 25.4 * 72
    section = next(xml(files["word/document.xml"]).iter(f"{W}pgMar"))
    edge = int(section.attrib[f"{W}{kind}"]) / 20  # from the paper's edge to the header's top, the footer's bottom
    [inline] = list(xml(files[f"word/{kind}2.xml"]).iter(f"{WP}inline"))
    tall = int(next(inline.iterfind(f"{WP}extent")).attrib["cy"]) / 12700
    assert tall == pytest.approx(logo / 25.4 * 72, abs=0.1)
    assert edge + tall <= margin * 0.7 + 0.5, "the logo stays 30 % of the margin clear of the text"
    assert edge + tall == pytest.approx(margin * 0.7, abs=3), "as near the text as Typst sets it"


LETTERHEAD = """
format = 1
medium = "page"
description = "A letterhead: the sender's lines at the right of the top margin's line."

[areas.sender]
takes = "text"
edge = "top"
align = "right"

[areas.body]
takes = "flow"
"""


def test_a_running_line_of_more_lines_starts_higher_so_it_ends_where_one_line_does(tmp_path, light_only_kit):
    # Typst grows a header up from 30 % of the margin above the text: LibreOffice pushed a letterhead's text 32 pt down
    # when its three lines started where one would
    toml = '\n[logos]\nmark = "logos/mark.svg"\n\n[page]\nlogo = "top-left"\n'
    marks = {"logos/mark.svg": LOGO, ".tabard/layouts/letterhead.toml": LETTERHEAD}
    kit = light_only_kit(tmp_path / "kit", toml, **marks)
    distances = []
    for sender in ("A", "A  \nB  \nC"):
        report = tb.Report("Letterhead", brand=kit, layout="letterhead")
        report.place(sender=sender)
        report.add("Words.")
        report.save(tmp_path / "r.docx")
        files = parts(tmp_path / "r.docx")
        distances.append(int(next(xml(files["word/document.xml"]).iter(f"{W}pgMar")).attrib[f"{W}header"]))
    styles = xml(files["word/styles.xml"])
    [header] = [style for style in styles.iter(f"{W}style") if style.get(f"{W}styleId") == "Header"]
    line = int(next(header.iterfind(f"{W}pPr/{W}spacing")).attrib[f"{W}line"])  # a line of the running text
    assert distances[0] - distances[1] == pytest.approx(2 * line, abs=1)


def test_a_raster_logo_and_raster_art_go_into_word_as_pictures(tmp_path, light_only_kit):
    # a PNG logo or piece of art stopped the Word file: it was read as an SVG's text
    toml = (
        '\n[logos]\nmark = { on-light = "logos/mark.png" }\n\n[page]\ntitle = "plain"\nlogo = "top-right"\n'
        '\n[[art.page]]\nasset = "marks/arc.png"\nbox = [0.6, 0.7, 0.4, 0.3]\n'
    )
    kit = light_only_kit(tmp_path / "kit", toml)
    for name, color in (("logos/mark.png", (170, 0, 0)), ("marks/arc.png", (0, 0, 170))):
        (kit / name).parent.mkdir(parents=True, exist_ok=True)
        picture = io.BytesIO()
        PILImage.new("RGB", (40, 20), color).save(picture, format="PNG")
        (kit / name).write_bytes(picture.getvalue())
    report = tb.Report("Pictures", brand=kit, plain=False)
    report.add("Words.")
    assert report.save(tmp_path / "r.docx") == []
    files = parts(tmp_path / "r.docx")
    related = relations(files, "word/header2.xml")
    pngs = [files[related[blip.attrib[f"{R}embed"]]] for blip in xml(files["word/header2.xml"]).iter(f"{A}blip")]
    assert len(pngs) == 2, "the art and the logo"
    assert all(png.startswith(b"\x89PNG\r\n\x1a\n") for png in pngs)


def test_art_is_cropped_to_its_box_in_its_own_picture_not_by_a_crop_a_reader_may_ignore(tmp_path):
    # LibreOffice ignored a:srcRect on an SVG picture: sunmoth's setting sun, cropped to its box, came out an ellipse
    report = tb.Report("Cover", brand="sunmoth", plain=False)
    report.add("Words.")
    report.save(tmp_path / "r.docx")
    files = parts(tmp_path / "r.docx")
    related = relations(files, "word/header1.xml")
    anchors = list(xml(files["word/header1.xml"]).iter(f"{WP}anchor"))
    assert [anchor for anchor in anchors if anchor.find(f".//{A}srcRect") is not None] == []
    for anchor in anchors:
        extent = next(anchor.iterfind(f"{WP}extent")).attrib
        svg = xml(files[related[next(anchor.iter(SVG_BLIP)).attrib[f"{R}embed"]]])
        drawn = float(svg.attrib["width"].removesuffix("pt")) / float(svg.attrib["height"].removesuffix("pt"))
        assert drawn == pytest.approx(int(extent["cx"]) / int(extent["cy"]), rel=0.01), (
            "the picture has its box's shape"
        )


def test_page_art_is_faded_in_its_own_picture_not_by_a_setting_a_reader_may_ignore(
    tmp_path, light_only_kit, strength, alpha
):
    # LibreOffice ignores a:alphaModFix in a header, Quick Look everywhere: they drew the art at full strength
    kit = light_only_kit(tmp_path / "kit", KIT, **{"logos/mark.svg": LOGO, "marks/arc.svg": ART})
    report = tb.Report("Faded", brand=kit, plain=False)
    report.add("Words.")
    report.save(tmp_path / "faded.docx")
    files = parts(tmp_path / "faded.docx")
    related = relations(files, "word/header2.xml")
    pictures = [
        (
            files[related[next(blip.iter(SVG_BLIP)).attrib[f"{R}embed"]]].decode(),
            files[related[blip.attrib[f"{R}embed"]]],
        )
        for blip in xml(files["word/header2.xml"]).iter(f"{A}blip")
    ]
    [(svg, png)] = [(svg, png) for svg, png in pictures if strength(svg, "#AA0000") is not None]
    assert (strength(svg, "#AA0000"), alpha(png)) == pytest.approx((0.3, 0.3), abs=1 / 255)  # the kit's opacity


ON_LIGHT, ON_DARK, PAGE_FILL = (
    "#AA0000",
    "#00AA00",
    "#0000AA",
)  # each variant its own colour: a page shows which it drew
VARIANTS = '{ on-light = "marks/on-light.svg", on-dark = "marks/on-dark.svg" }'
COVER = (
    f'\n[logos]\nmark = {VARIANTS}\n\n[page]\ntitle = "cover"\nlogo = "top-right"\n'
    f"\n[[art.cover]]\nasset = {VARIANTS}\nbox = [0.5, 0.5, 0.5, 0.5]\n"
    '\n[[art.page]]\nasset = "marks/page.svg"\nbox = [0.6, 0.7, 0.4, 0.3]\nopacity = 0.3\n'
)


def square(fill: str) -> str:
    """An SVG of one square filled in `fill`."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="{fill}"/>'
        + "</svg>"
    )


def drawn(files: dict[str, bytes], part: str) -> str:
    """The SVG of every picture in `part`, upper case, as one string: the colours it draws."""
    related = relations(files, part)
    return " ".join(
        files[related[blip.attrib[f"{R}embed"]]].decode().upper() for blip in xml(files[part]).iter(SVG_BLIP)
    )


def test_a_cover_is_a_section_of_its_own_with_its_art_and_logo_for_its_ground(tmp_path, light_only_kit):
    marks = {
        "marks/on-light.svg": square(ON_LIGHT),
        "marks/on-dark.svg": square(ON_DARK),
        "marks/page.svg": square(PAGE_FILL),
    }
    kit = light_only_kit(tmp_path / "kit", COVER, **marks)
    report = tb.Report("Cover", subtitle="Its ground", brand=kit, plain=False)
    report.add("Words.")
    report.save(tmp_path / "r.docx")
    files = parts(tmp_path / "r.docx")
    body = xml(files["word/document.xml"]).find(f"{W}body")
    assert body is not None
    texts, sections = [""], []
    for paragraph in body.iter(f"{W}p"):
        texts[-1] += "".join(t.text or "" for t in paragraph.iter(f"{W}t"))
        if (section := paragraph.find(f"{W}pPr/{W}sectPr")) is not None:
            sections.append(section)
            texts.append("")
    final = body.find(f"{W}sectPr")
    assert final is not None
    sections.append(final)
    assert texts == ["CoverIts ground", "Words."], "the cover holds the title block, the next section the content"
    cell = next(body.iter(f"{W}tc"))  # the title block at the cover's foot: at the bottom of a cell the page's height
    assert value(cell, f"{W}tcPr/{W}vAlign") == "bottom"
    assert "".join(t.text or "" for t in cell.iter(f"{W}t")) == "CoverIts ground"
    room = PAPER["a4"][1] - 2 * tb.Brand.load(kit).space("margin", "page") / 25.4 * 1440  # twips between the margins
    normal = next(s for s in xml(files["word/styles.xml"]).iter(f"{W}style") if s.get(f"{W}styleId") == "Normal")
    line = int(next(normal.iterfind(f"{W}pPr/{W}spacing")).attrib[f"{W}line"])  # a line of body text
    height = int(value(body, f"{W}tbl/{W}tr/{W}trPr/{W}trHeight"))
    children = list(body)
    end = next(index for index, child in enumerate(children) if child.find(f"{W}pPr/{W}sectPr") is not None)
    after = sum(  # the paragraphs after the cell, to the section's end: each its exact line
        int(next(paragraph.iterfind(f"{W}pPr/{W}spacing")).attrib[f"{W}line"]) for paragraph in children[1 : end + 1]
    )
    # Pages 14.2 set the section's last paragraph taller than its exact line: a cover cell 3 points short of the page
    # ran it onto a second page in the cover's ground; 12 points short did not
    assert room - line - 5 * 20 <= height + after <= room - line
    related = relations(files, "word/document.xml")
    cover, later = (drawn(files, related[next(s.iterfind(f"{W}headerReference")).attrib[f"{R}id"]]) for s in sections)
    ground = tb.Brand.load(kit).style("cover").background  # the cover's: ink on the light paper
    assert (ground in cover, ON_DARK in cover, ON_LIGHT in cover, PAGE_FILL in cover) == (True, True, False, False)
    assert (ground in later, ON_DARK in later, ON_LIGHT in later, PAGE_FILL in later) == (False, False, True, True)


# --- a file Word opens without repairing it ---------------------------------------------------------------------------


def space_before(path: Path, words: str) -> int:
    """The space before the paragraph that says `words`, in Word's twentieths of a point."""
    body = xml(parts(path)["word/document.xml"])
    [paragraph] = [p for p in body.iter(f"{W}p") if "".join(t.text or "" for t in p.iter(f"{W}t")) == words]
    return int(next(paragraph.iterfind(f"{W}pPr/{W}spacing")).attrib[f"{W}before"])


def test_a_flow_with_no_title_block_over_it_starts_with_no_space(tmp_path, a_letter):
    # as Typst sets the first block at the top of a page's flow: a letter's text began 21 pt lower in LibreOffice than
    # in the PDF, the space a title block leaves under it
    a_letter().save(tmp_path / "letter.docx")
    assert space_before(tmp_path / "letter.docx", "Dear Ms Reed,") == 0


def test_a_boxs_title_is_title_gap_ems_of_its_text_above_what_follows(tmp_path, a_report):
    # as on the page, where one more em of `[text] title-gap` moves what follows a title down by the box's text size
    spaces = []
    for gap in (2, 3):
        a_report(tb.Brand.load().replace({"text": {"title-gap": gap}})).save(tmp_path / f"{gap}.docx")
        words = ("Tides", "Tides close the inner berth twice a week.", "Two pilots.")
        spaces.append([space_before(tmp_path / f"{gap}.docx", said) for said in words])
    brand = tb.Brand.load()
    note, card = brand.style("note", "light", "page").size, brand.style("card", "light", "page").size
    assert [after - before for before, after in zip(*spaces, strict=True)] == [note * 20, note * 20, card * 20]


def test_a_table_row_is_as_tall_as_typsts(built_in, tmp_path, spot):
    # a Word row is its cell's margins, its lines and the rule over it: LibreOffice drew taller rows than Typst's
    brand, mode = built_in
    report = tb.Report("Rows", brand=brand, title_block="band")
    report.add(tb.table([{"Berth": "North", "Calls": 140}, {"Berth": "South", "Calls": 96}]))
    report.save(tmp_path / "rows.pdf", mode=mode)
    report.save(tmp_path / "rows.docx", mode=mode)
    # Typst's rows of one line each: one row's baseline to the next's is its height
    lines = [spot(tmp_path / "rows.pdf", words)[1] for words in ("Berth", "North", "South")]
    typst = [below - above for above, below in itertools.pairwise(lines)]
    [table] = [table for table in Document(tmp_path / "rows.docx").tables if table.cell(0, 0).text == "Berth"]
    # a line "at least" its spacing is never shorter than its face's own: ascender to descender, as FreeType reads them
    regular = next(path for path in brand.font("body").files if ImageFont.truetype(path).getname()[1] == "Regular")
    face = sum(ImageFont.truetype(regular, 1000).getmetrics()) / 1000 * brand.style("table", mode, "page").size

    def height(cell: ElementTree.Element) -> float:
        margins = sum(
            int(next(cell.iterfind(f"{W}tcPr/{W}tcMar/{W}{side}")).attrib[f"{W}w"]) for side in ("top", "bottom")
        )
        line = max(int(next(cell.iterfind(f"{W}p/{W}pPr/{W}spacing")).attrib[f"{W}line"]) / 20, face)
        rule = cell.find(f"{W}tcPr/{W}tcBorders/{W}top")
        assert rule is not None
        ruled = rule.attrib[f"{W}val"] == "single"
        return margins / 20 + line + (int(rule.attrib[f"{W}sz"]) / 8 if ruled else 0)  # a border's eighths of a point

    office = [height(row.cells[0]._tc) for row in list(table.rows)[:2]]  # noqa: SLF001  (python-docx's own element)
    # Word's margins and line each in whole twentieths of a point: three roundings
    assert office == pytest.approx(typst, abs=3 / 40)


def test_the_same_report_gives_the_same_bytes(tmp_path, a_report):
    report = a_report()
    report.save(tmp_path / "first.docx")
    report.save(tmp_path / "second.docx")
    assert (tmp_path / "first.docx").read_bytes() == (tmp_path / "second.docx").read_bytes()


def test_a_cell_is_a_run_in_its_tone_and_strength_in_word(tmp_path):
    look = tb.Brand.load().style("table", "light", "page")
    report = tb.Report("Cells")
    report.add(tb.table([[tb.cell("Late", tone="danger", strong=True), "Early"]], columns=["State", "Other"]))
    report.save(tmp_path / "cells.docx")
    body = xml(parts(tmp_path / "cells.docx")["word/document.xml"])
    runs = {"".join(t.text or "" for t in run.iter(f"{W}t")): run for run in body.iter(f"{W}r")}
    late, early = runs["Late"], runs["Early"]
    assert value(late, f"{W}rPr/{W}color") == look.danger[1:].upper()
    fonts = cast(ElementTree.Element, late.find(f"{W}rPr/{W}rFonts"))
    assert late.find(f"{W}rPr/{W}b") is not None or "Semi" in str(fonts.attrib), "bold"
    assert early.find(f"{W}rPr/{W}color") is None


def test_markdown_cells_are_runs_in_word(tmp_path):
    report = tb.Report("Cells")
    rows = [["**Late** [log](https://example.test/log)", "plain"]]
    report.add(tb.table(rows, columns=["State", "Other"], markdown=True))
    report.save(tmp_path / "cells.docx")
    files = parts(tmp_path / "cells.docx")
    body = xml(files["word/document.xml"])
    [link] = body.iter(f"{W}hyperlink")
    assert relations(files, "word/document.xml")[link.attrib[f"{R}id"]] == "https://example.test/log"
    runs = {"".join(t.text or "" for t in run.iter(f"{W}t")): run for run in body.iter(f"{W}r")}
    fonts = cast(ElementTree.Element, runs["Late"].find(f"{W}rPr/{W}rFonts"))
    assert runs["Late"].find(f"{W}rPr/{W}b") is not None or "Semi" in str(fonts.attrib), "strong"
    assert "**" not in "".join(t.text or "" for t in body.iter(f"{W}t")), "the marks are not shown"


# --- a Word template: the same file, a template's content type --------------------------------------------------------

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
DOTX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml"


def _main_type(path: Path) -> str:
    """The content type [Content_Types].xml gives the main document part."""
    overrides = xml(parts(path)["[Content_Types].xml"]).iter(
        "{http://schemas.openxmlformats.org/package/2006/content-types}Override"
    )
    [main] = [one.attrib["ContentType"] for one in overrides if one.attrib["PartName"] == "/word/document.xml"]
    return main


def test_a_dotx_is_the_docx_with_a_template_content_type_the_suffix_decides(tmp_path):
    report = tb.Report("Letter", subtitle="A template", author="Harbour office")
    report.add("## Heading", "Words of the report.")
    assert report.save(tmp_path / "r.docx", tmp_path / "r.dotx") == []
    assert (_main_type(tmp_path / "r.docx"), _main_type(tmp_path / "r.dotx")) == (DOCX_TYPE, DOTX_TYPE)
    docx, dotx = parts(tmp_path / "r.docx"), parts(tmp_path / "r.dotx")
    assert {name: data for name, data in dotx.items() if name != "[Content_Types].xml"} == {
        name: data for name, data in docx.items() if name != "[Content_Types].xml"
    }


WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
PLACING = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"


def test_an_equation_is_a_picture_with_its_source_as_alt_text_and_its_number_at_the_end_of_the_line(tmp_path):
    report = tb.Report("Creep")
    report.add("The strain rate is $dot(epsilon) = A sigma^n$.", tb.equation("sigma = sqrt(3/2 s)", label="eq:vm"))
    report.save(tmp_path / "p.docx")
    files = parts(tmp_path / "p.docx")
    body = xml(files["word/document.xml"])
    alts = [element.attrib["descr"] for element in body.iter(f"{PLACING}docPr")]
    assert alts == ["dot(epsilon) = A sigma^n", "sigma = sqrt(3/2 s)"]  # the inline, then the display equation
    [display] = [
        p
        for p in body.iter(f"{WORD_NS}p")
        if next(p.iter(f"{PLACING}docPr"), None) is not None and p.find(f"{WORD_NS}pPr/{WORD_NS}tabs") is not None
    ]
    stops = [(tab.attrib[f"{WORD_NS}val"]) for tab in display.iter(f"{WORD_NS}tab") if f"{WORD_NS}pos" in tab.attrib]
    assert stops == ["center", "right"]
    assert "".join(t.text or "" for t in display.iter(f"{WORD_NS}t")) == "(1)"
    for blip in body.iter(f"{A}blip"):  # each is an SVG with its PNG fallback, as every picture
        assert list(blip.iter(SVG_BLIP))


@pytest.mark.parametrize(
    ("run", "element", "value"),
    [
        pytest.param(Run("2", script="super"), "vertAlign", "superscript", id="superscript"),
        pytest.param(Run("2", script="sub"), "vertAlign", "subscript", id="subscript"),
        pytest.param(Run("Smith", small_caps=True), "smallCaps", None, id="small capitals"),
    ],
)
def test_a_citation_styles_runs_keep_their_script_and_small_capitals(run, element, value, tmp_path):
    report = tb.Report("Marks")
    report.add(Text((Paragraph((Run("x"), run)),)))
    report.save(tmp_path / "p.docx")
    body = xml(parts(tmp_path / "p.docx")["word/document.xml"])
    [found] = list(body.iter(f"{WORD_NS}{element}"))
    assert value is None or found.attrib[f"{WORD_NS}val"] == value


def test_an_inline_equation_picture_holds_all_its_ink(tmp_path):
    """The journal's inline equations (a subscript under the baseline, a dot over a letter, brackets, an exponent): a
    picture that cuts one off has ink on its outer rows or columns; LibreOffice, which draws the PNG, shows it cut."""
    report = tb.Report("Creep")
    report.add("Rate $dot(epsilon)_m$ on $[0, 1)$ with $(1 - omega)^(-n)$ and $sum_(i=1)^m a_i$ inline.")
    report.save(tmp_path / "creep.docx")
    with zipfile.ZipFile(tmp_path / "creep.docx") as package:
        pictures = [
            PILImage.open(io.BytesIO(package.read(name))).convert("RGBA")
            for name in package.namelist()
            if name.startswith("word/media/") and name.endswith(".png")
        ]
    equations = [picture for picture in pictures if picture.height < 60]  # a page's art and a logo are larger
    assert len(equations) == 4
    for picture in equations:
        alpha = picture.getchannel("A")
        width, height = picture.size
        edges = {
            "top": alpha.crop((0, 0, width, 1)),
            "bottom": alpha.crop((0, height - 1, width, height)),
            "left": alpha.crop((0, 0, 1, height)),
            "right": alpha.crop((width - 1, 0, width, height)),
        }
        assert {name for name, edge in edges.items() if edge.getbbox() is not None} == set(), picture.size


def sections_of(path: Path) -> list[tuple[int, str, str]]:
    """Each section of the document in order: its number of columns, how it starts, and the text its blocks hold."""
    body = xml(parts(path)["word/document.xml"]).find(f"{W}body")
    assert body is not None
    found, text = [], ""
    for child in body:
        text += "".join(t.text or "" for t in child.iter(f"{W}t"))
        properties = (
            child.find(f"{W}pPr/{W}sectPr") if child.tag == f"{W}p" else child if child.tag == f"{W}sectPr" else None
        )
        if properties is not None:
            cols = properties.find(f"{W}cols")
            kind = properties.find(f"{W}type")
            found.append(
                (
                    int(cols.attrib[f"{W}num"]) if cols is not None else 1,
                    kind.attrib[f"{W}val"] if kind is not None else "",
                    text,
                )
            )
            text = ""
    return found


def test_a_report_in_columns_is_sections_of_columns_with_the_wide_blocks_across_the_page(tmp_path):
    report = tb.Report("Paper", title_block="plain", columns=2)
    report.summary("Abstract words.")
    report.add(
        "Before words.",
        tb.table([{"k": "Wide cell"}], caption="Across caption", wide=True),
        "After words.",
    )
    assert report.save(tmp_path / "r.docx") == []
    found = sections_of(tmp_path / "r.docx")
    assert [(count, kind) for count, kind, _ in found] == [
        (1, ""),
        (2, "continuous"),
        (1, "continuous"),
        (2, "continuous"),
    ]
    assert "Abstract words." in found[0][2]
    assert "Paper" in found[0][2]  # the title block is in the first section, across the page
    assert [text for _, _, text in found[1:]] == ["Before words.", "Across captionkWide cell", "After words."]
    body = xml(parts(tmp_path / "r.docx")["word/document.xml"])
    gutter = {cols.attrib[f"{W}space"] for cols in body.iter(f"{W}cols")}
    assert gutter == {str(round(tb.Brand.load().page.gutter / 25.4 * 1440))}  # the kit's gutter in twips


def test_a_report_in_one_column_is_one_section(tmp_path):
    report = tb.Report("Paper", title_block="plain")
    report.add("Words.", tb.table([{"k": "v"}], wide=True))
    report.save(tmp_path / "r.docx")
    assert [(count, kind) for count, kind, _ in sections_of(tmp_path / "r.docx")] == [(1, "")]


def test_an_inline_equation_picture_holds_its_ink_and_no_more(tmp_path):
    """A picture taller than its ink makes Word set the line of text that holds it taller than Typst does: the first
    and last rows with ink are within two pixels of the picture's edges (`INK_MARGIN`), whatever the equation."""
    report = tb.Report("Creep")
    report.add("Rate $x$ and $dot(epsilon)_m$ and $sum_(i=1)^m a_i$ and $t_(o k) <= 24$ inline.")
    report.save(tmp_path / "creep.docx")
    with zipfile.ZipFile(tmp_path / "creep.docx") as package:
        pictures = [
            PILImage.open(io.BytesIO(package.read(name))).convert("RGBA")
            for name in package.namelist()
            if name.startswith("word/media/") and name.endswith(".png")
        ]
    equations = [picture for picture in pictures if picture.height < 60]
    assert len(equations) == 4
    for picture in equations:
        box = picture.getchannel("A").getbbox()
        assert box is not None
        assert box[1] <= 2
        assert picture.height - box[3] <= 2


def test_maths_in_a_caption_is_a_picture_in_the_caption_paragraph(tmp_path):
    report = tb.Report("Creep")
    report.add(tb.table([{"k": "v"}], caption="Rate $x$ and $dot(epsilon)_m$ in the dry."))
    report.save(tmp_path / "creep.docx")
    with zipfile.ZipFile(tmp_path / "creep.docx") as package:
        body = ElementTree.fromstring(package.read("word/document.xml"))  # noqa: S314  (our own output)
    [caption] = [
        paragraph
        for paragraph in body.iter(f"{W}p")
        if any(style.get(f"{W}val") == "Caption" for style in paragraph.iter(f"{W}pStyle"))
    ]
    assert len(list(caption.iter(f"{W}drawing"))) == 2
    assert "$" not in "".join(caption.itertext())


def test_a_numbered_list_counts_from_the_number_it_starts_at(tmp_path):
    report = tb.Report("Steps", layout="report-plain")
    report.add("7. fetch the lines\n8. cast off\n\nThen:\n\n1. hoist the sail")
    assert report.save(tmp_path / "steps.docx") == []
    files = parts(tmp_path / "steps.docx")
    body = xml(files["word/document.xml"])
    lists = {
        "".join(t.text or "" for t in paragraph.iter(f"{W}t")): value(paragraph, f"{W}pPr/{W}numPr/{W}numId")
        for paragraph in body.iter(f"{W}p")
        if paragraph.find(f"{W}pPr/{W}numPr") is not None
    }
    assert lists["fetch the lines"] == lists["cast off"] != lists["hoist the sail"]
    starts = {
        num.attrib[f"{W}numId"]: value(num, f"{W}lvlOverride/{W}startOverride")
        for num in xml(files["word/numbering.xml"]).iter(f"{W}num")
        if num.find(f"{W}lvlOverride") is not None  # the bullets' has none
    }
    assert (starts[lists["fetch the lines"]], starts[lists["hoist the sail"]]) == ("7", "1")


@pytest.mark.parametrize("measure", [45, 70])
def test_running_text_is_set_in_to_the_measure_and_blocks_are_not(measure, tmp_path):
    """Each paragraph and heading of the text, and each item of a list, is set in from both sides by what the PDF sets
    it in; a table and a note keep the text's whole width."""
    brand = tb.Brand.load().replace({"page": {"measure": measure}})
    report = tb.Report("Measure", brand=brand, title_block="plain")
    report.add("## Heading", "A paragraph of words. " * 120, "- one\n- two", tb.table([{"a": 1}]))
    assert report.save(tmp_path / "m.docx", tmp_path / "m.pdf") == []
    with pdfplumber.open(tmp_path / "m.pdf") as pdf:
        indent = min(line["x0"] for line in pdf.pages[0].extract_text_lines() if "A paragraph" in line["text"])
    indent -= brand.space("margin", "page") * 72 / 25.4  # in from the margin, in points
    body = xml(parts(tmp_path / "m.docx")["word/document.xml"])
    paragraphs = {
        "".join(t.text or "" for t in paragraph.iter(f"{W}t")): paragraph
        for paragraph in body.iter(f"{W}p")
        if paragraph.find(f"{W}pPr/{W}pStyle") is not None
    }

    def sides(paragraph: ElementTree.Element) -> tuple[float, float]:
        ind = paragraph.find(f"{W}pPr/{W}ind")
        assert ind is not None
        return int(ind.attrib.get(f"{W}left", 0)) / 20, int(ind.attrib.get(f"{W}right", 0)) / 20

    heading, paragraph, item = (paragraphs[key] for key in ("Heading", ("A paragraph of words. " * 120).strip(), "one"))
    assert sides(heading) == pytest.approx((indent, indent), abs=3)
    assert sides(paragraph) == pytest.approx((indent, indent), abs=3)
    left, right = sides(item)  # a list's items are further in from the left by their marker's hang
    assert right == pytest.approx(indent, abs=3)
    assert left > indent + 5
    assert body.find(f".//{W}tbl//{W}ind") is None  # a table's paragraphs are not set in
