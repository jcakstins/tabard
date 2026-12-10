"""The agent skill's material inspector (`plugin/skills/using-tabard/scripts/inspect_material.py`): what it reports of
a PDF, a PowerPoint file, a Word file and a picture, checked against what each was made with."""

import io
import json
import runpy
import zipfile
from pathlib import Path

import pytest
from defusedxml import EntitiesForbidden
from PIL import Image

import tabard as tb

SCRIPT = Path(__file__).resolve().parents[1] / "plugin" / "skills" / "using-tabard" / "scripts" / "inspect_material.py"
inspect_material = runpy.run_path(str(SCRIPT))["main"]

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
THEME = f"""<a:theme xmlns:a="{A}"><a:themeElements>
<a:clrScheme name="t"><a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>
<a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:accent1><a:srgbClr val="0B4F6C"/></a:accent1></a:clrScheme>
<a:fontScheme name="t"><a:majorFont><a:latin typeface="Lexend"/></a:majorFont>
<a:minorFont><a:latin typeface="Courier Prime"/></a:minorFont></a:fontScheme>
</a:themeElements></a:theme>"""
PLACED = '<a:xfrm><a:off x="609600" y="684000"/><a:ext cx="6096000" cy="1368000"/></a:xfrm>'
BELOW = '<a:xfrm><a:off x="609600" y="2736000"/><a:ext cx="10972800" cy="3420000"/></a:xfrm>'
LAYOUT = f"""<p:sldLayout xmlns:p="{P}" xmlns:a="{A}"><p:cSld name="Title Slide"><p:spTree>
<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
<p:spPr>{PLACED}</p:spPr></p:sp>
<p:sp><p:nvSpPr><p:cNvPr id="3" name="Body"/><p:cNvSpPr/><p:nvPr><p:ph idx="1"/></p:nvPr></p:nvSpPr>
<p:spPr>{BELOW}</p:spPr></p:sp>
<p:sp><p:nvSpPr><p:cNvPr id="4" name="Date"/><p:cNvSpPr/><p:nvPr><p:ph type="dt" idx="2"/></p:nvPr></p:nvSpPr>
<p:spPr/></p:sp>
<p:sp><p:nvSpPr><p:cNvPr id="5" name="Band"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{PLACED}</p:spPr></p:sp>
</p:spTree></p:cSld></p:sldLayout>"""
USES_LAYOUT_1 = '<Relationships><Relationship Id="rId1" Target="../slideLayouts/slideLayout1.xml"/></Relationships>'
STYLES = f"""<w:styles xmlns:w="{W}">
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/>
<w:rPr><w:rFonts w:ascii="Lexend"/><w:color w:val="0B4F6C"/><w:sz w:val="32"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Plain"><w:name w:val="plain"/></w:style>
<w:style w:type="character" w:styleId="Small"><w:name w:val="small"/><w:rPr><w:sz w:val="16"/></w:rPr></w:style>
</w:styles>"""
A4 = f"""<w:document xmlns:w="{W}"><w:body><w:sectPr><w:pgSz w:w="11906" w:h="16838"/>
<w:pgMar w:top="1440" w:right="1134" w:bottom="1440" w:left="1134"/></w:sectPr></w:body></w:document>"""
PANEL = """format = 1
description = "The slide's point on a panel in the primary colour, its text beside it."
grid = ["title body"]
columns = [1, 1]

[areas.title]
fill = "primary"
color = "on-primary"
bleed = true

[areas.body]
"""


def png(size: tuple[int, int], colour: str) -> bytes:
    """A one-colour PNG."""
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, format="PNG")
    return buffer.getvalue()


def package(path: Path, parts: dict[str, str | bytes]) -> Path:
    """An Office file at `path` holding `parts` (name: content)."""
    with zipfile.ZipFile(path, "w") as office:
        for name, content in parts.items():
            office.writestr(name, content)
    return path


def inspect(paths: list[Path], out: Path) -> dict:
    """Run the inspector on `paths`; its summary, by each file's path."""
    assert inspect_material([*map(str, paths), "--out", str(out)]) == 0
    return json.loads((out / "summary.json").read_text(encoding="utf-8"))


def test_a_pdf_gives_each_page_as_a_picture_with_its_colours_and_the_fonts_it_uses(tmp_path, light_only_kit):
    kit = light_only_kit(tmp_path / "kit", **{".tabard/layouts/panel.toml": PANEL})
    deck = tb.Deck("Panel", brand=kit)
    deck.slide("A point on the brand's colour", "Its text beside it.", layout="panel")
    assert deck.save(tmp_path / "deck.pdf") == []

    found = inspect([tmp_path / "deck.pdf"], tmp_path / "out")[(tmp_path / "deck.pdf").as_posix()]

    assert any(font.startswith("Lexend") for font in found["fonts"])  # the kit's body and heading font
    (page,) = found["pages"]
    with Image.open(tmp_path / "out" / page["png"]) as picture:
        assert picture.width == 1600
    assert "#7B2D8E" in [c["colour"] for c in page["colours"]]  # the kit's primary fills the panel
    width, height = page["size_mm"]
    assert width / height == pytest.approx(16 / 9, abs=0.02)


def test_a_powerpoint_file_gives_its_theme_layouts_and_pictures(tmp_path):
    logo = png((4, 4), "#0B4F6C")
    deck = package(
        tmp_path / "deck.pptx",
        {
            "ppt/theme/theme1.xml": THEME,
            "ppt/presentation.xml": f'<p:presentation xmlns:p="{P}"><p:sldSz cx="12192000" cy="6840000"/>'
            "</p:presentation>",
            "ppt/slideLayouts/slideLayout1.xml": LAYOUT,
            "ppt/slides/_rels/slide1.xml.rels": USES_LAYOUT_1,
            "ppt/slides/_rels/slide2.xml.rels": USES_LAYOUT_1,
            "ppt/media/image1.png": logo,
        },
    )

    found = inspect([deck], tmp_path / "out")[deck.as_posix()]

    assert found["theme"] == {
        "colours": {"dk1": "#000000", "lt1": "#FFFFFF", "accent1": "#0B4F6C"},
        "fonts": {"heading": "Lexend", "body": "Courier Prime"},
    }
    assert found["slide_mm"] == [339, 190]  # 12192000 / 36000 = 338.7, 6840000 / 36000 = 190
    # a placeholder with no type is a body; the date takes its master's place, the band is no placeholder
    assert found["layouts"] == [
        {
            "file": "slideLayout1.xml",
            "name": "Title Slide",
            "slides": 2,
            "placeholders": [
                {"type": "title", "x y width height": [0.05, 0.1, 0.5, 0.2]},
                {"type": "body", "x y width height": [0.05, 0.4, 0.9, 0.5]},
            ],
        }
    ]
    assert found["media"] == ["deck-media/image1.png"]
    assert (tmp_path / "out" / "deck-media" / "image1.png").read_bytes() == logo


def test_a_word_file_gives_its_styles_page_and_margins(tmp_path):
    document = package(
        tmp_path / "report.docx",
        {"word/theme/theme1.xml": THEME, "word/styles.xml": STYLES, "word/document.xml": A4},
    )

    found = inspect([document], tmp_path / "out")[document.as_posix()]

    assert found["theme"]["fonts"] == {"heading": "Lexend", "body": "Courier Prime"}
    # paragraph styles that set something: not `plain` (sets nothing), not `small` (a character style)
    assert found["styles"] == {"heading 1": {"font": "Lexend", "size_pt": 16.0, "colour": "#0B4F6C"}}
    assert found["page_mm"] == [210, 297]  # A4: 11906 x 16838 twips, 1440 to the inch
    assert found["margins_mm"] == {"top": 25, "right": 20, "bottom": 25, "left": 20}


def test_a_folder_is_read_file_by_file_a_picture_gives_its_colours_and_other_files_are_named(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    picture = Image.new("RGB", (40, 40), "#FFFFFF")
    picture.paste(Image.new("RGB", (40, 30), "#C0392B"))  # three quarters red, a quarter white
    picture.putpixel((39, 39), (0, 0, 0))  # one pixel in 1600: an edge, not a colour of the design
    picture.save(source / "logo.png")
    (source / "notes.txt").write_text("not material", encoding="utf-8")

    found = inspect([source], tmp_path / "out")

    assert found[(source / "logo.png").as_posix()] == {
        "colours": [{"colour": "#C0392B", "share": 0.75}, {"colour": "#FFFFFF", "share": 0.249}]
    }
    assert "skipped" in found[(source / "notes.txt").as_posix()]


def test_an_office_file_whose_xml_declares_entities_is_refused(tmp_path):
    expanding = '<!DOCTYPE t [<!ENTITY lol "lol">]><a:theme xmlns:a="' + A + '">&lol;</a:theme>'
    deck = package(tmp_path / "deck.pptx", {"ppt/theme/theme1.xml": expanding})

    with pytest.raises(EntitiesForbidden):
        inspect([deck], tmp_path / "out")


def unpacking_past_a_gibibyte(path: Path) -> Path:
    """A deck whose one picture unpacks to just over a gibibyte of zeros (a megabyte on disk), written in chunks."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as office:
        office.writestr("ppt/presentation.xml", f'<p:presentation xmlns:p="{P}"/>')
        with office.open("ppt/media/image1.png", "w", force_zip64=True) as part:
            chunk = bytes(1 << 24)
            for _ in range(65):  # 65 times 16 MiB
                part.write(chunk)
    return path


def of_ten_thousand_and_one_parts(path: Path) -> Path:
    """A deck of 10 001 parts, each empty."""
    return package(path, {f"ppt/media/image{n}.png": b"" for n in range(10_001)})


@pytest.mark.parametrize(
    ("make", "named"),
    [
        pytest.param(unpacking_past_a_gibibyte, "bytes", id="unpacking past a gibibyte"),
        pytest.param(of_ten_thousand_and_one_parts, "parts", id="of more than ten thousand parts"),
    ],
)
def test_an_office_file_that_unpacks_to_too_much_is_refused_before_any_part_is_read(tmp_path, make, named):
    deck = make(tmp_path / "deck.pptx")

    with pytest.raises(ValueError, match=named):
        inspect([deck], tmp_path / "out")
    assert not (tmp_path / "out" / "deck-media").exists()
