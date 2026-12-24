"""Numbered callout markers on an image (`tb.image(..., markers=[tb.marker(...)])`) through the public API, in every
output: a Report, a Deck and a Document drawn as pixels, PDF text, HTML, Word and PowerPoint.

Oracles are independent of tabard: a picture of one flat colour, so its box on a page is found by its colour; a
marker's place is that box and the shares given (hand arithmetic); its size is the kit's `[marker]` numbers in points
at the page's resolution; the legend is the text the markers were made with, in the order they were given; pypdf reads
a PDF's text, zipfile and python-pptx the Office files.
"""

import io
import math
import re
import xml.etree.ElementTree as ElementTree
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image as PILImage
from pptx import Presentation
from pypdf import PdfReader

import tabard as tb

PPI = 144
PICTURE = (250, 240, 160)  # a pale yellow no theme paints with
SIZE = (400, 200)  # pixels: twice as wide as it is tall
NOTES = {"1": "Trachea", "2": "Left bronchus"}
Box = tuple[int, int, int, int]


@pytest.fixture
def scan(tmp_path: Path) -> Path:
    """A picture of one flat colour."""
    path = tmp_path / "scan.png"
    PILImage.new("RGB", SIZE, PICTURE).save(path)
    return path


def callouts(*, target: tuple[float, float] | None = None) -> list:
    """Two markers: the first at (0.25, 0.5), perhaps with a `target`, the second at (0.75, 0.25)."""
    return [
        tb.marker(x=0.25, y=0.5, label="1", note=NOTES["1"], target=target),
        tb.marker(x=0.75, y=0.25, label="2", note=NOTES["2"]),
    ]


def page_of(report: tb.Report, folder: Path) -> PILImage.Image:
    """The report's one page as pixels."""
    assert report.save(folder / "page.png", ppi=PPI) == []
    return PILImage.open(folder / "page-1.png").convert("RGB")


def where(page: PILImage.Image, color: tuple[int, int, int], within: Box | None = None) -> Box | None:
    """The bounding box of the pixels within a few levels of `color`, in `within` (left, top, right, bottom) of the page
    when given; None when there are none."""
    left, top, right, bottom = within or (0, 0, *page.size)
    shown = np.asarray(page, dtype=int)[top:bottom, left:right]
    ys, xs = np.nonzero(np.abs(shown - color).max(axis=2) <= 8)
    if not len(xs):
        return None
    return int(left + xs.min()), int(top + ys.min()), int(left + xs.max() + 1), int(top + ys.max() + 1)


def picture_box(page: PILImage.Image) -> Box:
    """Where the flat picture is on the page."""
    found = where(page, PICTURE)
    assert found is not None
    return found


def rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


# --- where and how large ----------------------------------------------------------------------------------------------


def test_a_marker_sits_where_its_shares_say_and_is_as_large_as_the_kit_says(scan, tmp_path):
    report = tb.Report("Scan", title_block="plain")
    report.add(tb.image(scan, alt="A flat scan", markers=callouts()))
    page = page_of(report, tmp_path)
    brand = tb.Brand.load()
    style = brand.style("marker", "light", "page")
    diameter = style.diameter * style.size * PPI / 72  # pixels
    left, top, right, bottom = picture_box(page)  # the picture's box on the page
    assert (right - left) / (bottom - top) == pytest.approx(SIZE[0] / SIZE[1], rel=0.02)  # not stretched
    for (across, down), label in (((0.25, 0.5), "1"), ((0.75, 0.25), "2")):
        x, y = left + across * (right - left), top + down * (bottom - top)
        near = (int(x - diameter), int(y - diameter), int(x + diameter), int(y + diameter))
        found = where(page, rgb(brand.color("primary", "light")), near)
        assert found is not None, label
        assert (found[0] + found[2]) / 2 == pytest.approx(x, abs=diameter / 4), label
        assert (found[1] + found[3]) / 2 == pytest.approx(y, abs=diameter / 4), label
        assert found[2] - found[0] == pytest.approx(diameter, rel=0.3), label  # less the ring's half on each side


@pytest.mark.parametrize(
    ("kit", "drawn"),
    [
        pytest.param("", True, id="the theme draws a leader"),
        pytest.param('[marker]\nleader = "none"\n', False, id="none"),
    ],
)
def test_a_leader_runs_from_a_marker_to_its_target_unless_the_kit_says_none(kit, drawn, scan, tmp_path, light_only_kit):
    brand = tb.Brand.load(light_only_kit(tmp_path / "kit", kit))
    report = tb.Report("Scan", title_block="plain", brand=brand)
    report.add(tb.image(scan, alt="A flat scan", markers=callouts(target=(0.5, 0.9))))
    page = page_of(report, tmp_path)
    left, top, right, bottom = picture_box(page)
    # the middle of the line from (0.25, 0.5) to (0.5, 0.9): far from both circles, over open picture
    x, y = left + 0.375 * (right - left), top + 0.7 * (bottom - top)
    found = where(page, rgb(brand.color("primary", "light")), (int(x) - 4, int(y) - 4, int(x) + 5, int(y) + 5))
    assert (found is not None) is drawn


# --- the legend, in each output ---------------------------------------------------------------------------------------


def test_the_legend_lists_each_label_and_note_under_the_caption_in_a_pdf(scan, tmp_path):
    report = tb.Report("Scan", title_block="plain")
    report.add(tb.image(scan, alt="A flat scan", caption="Chest scan", markers=callouts()))
    report.save(tmp_path / "scan.pdf")
    text = " ".join(page.extract_text() for page in PdfReader(tmp_path / "scan.pdf").pages)
    order = [text.index(word) for word in ("Chest scan", "Trachea", "Left bronchus")]
    assert order == sorted(order)
    assert re.search(r"1\s+Trachea", text)
    assert re.search(r"2\s+Left bronchus", text)


def test_an_html_page_draws_the_markers_in_the_page_colours_with_a_tooltip_each_and_a_legend(scan, tmp_path):
    report = tb.Report("Scan", title_block="plain")
    report.add(tb.image(scan, alt="A flat scan", caption="Chest scan", markers=callouts()))
    report.add(tb.image(scan, alt="Another scan", markers=callouts()))
    report.save(tmp_path / "scan.html")
    page = (tmp_path / "scan.html").read_text(encoding="utf-8")
    assert re.findall(r'<g class="marker" data-tooltip="([^"]*)"', page) == ["Trachea", "Left bronchus"] * 2
    assert "var(--marker-fill)" in page  # one drawing for both modes: the page's own custom property
    assert page.count("The tooltips of an image's markers") == 1  # the script that shows them, once for the page
    legend = re.findall(r'<ul class="legend">(.*?)</ul>', page)
    assert len(legend) == 2
    assert re.findall(r'<span class="badge">(\d)</span><span>([^<]*)</span>', legend[0]) == [
        ("1", "Trachea"),
        ("2", "Left bronchus"),
    ]
    assert page.index("Chest scan") < page.index('class="legend"')  # the legend is under the caption


def test_an_image_without_markers_is_as_before(scan, tmp_path):
    report = tb.Report("Scan", title_block="plain")
    report.add(tb.image(scan, alt="A flat scan", caption="Chest scan"))
    report.save(tmp_path / "scan.html")
    page = (tmp_path / "scan.html").read_text(encoding="utf-8")
    assert 'class="legend"' not in page
    assert "data-tooltip" not in page
    assert '<img src="data:image/png' in page


def test_word_holds_the_picture_with_its_markers_and_the_legend(scan, tmp_path):
    report = tb.Report("Scan", title_block="plain")
    report.add(tb.image(scan, alt="A flat scan", caption="Chest scan", markers=callouts()))
    report.save(tmp_path / "scan.docx")
    with zipfile.ZipFile(tmp_path / "scan.docx") as package:
        document = package.read("word/document.xml").decode()
        pictures = [
            PILImage.open(io.BytesIO(package.read(name))).convert("RGB")
            for name in package.namelist()
            if name.endswith(".png")
        ]
    order = [document.index(word) for word in ("Chest scan", "Trachea", "Left bronchus")]
    assert order == sorted(order)
    fill = rgb(tb.Brand.load().color("primary", "light"))
    # the picture Word shows where an SVG is not read: the flat colour with the two circles on it
    assert any(where(found, PICTURE) and where(found, fill) for found in pictures)


# --- a deck and a document --------------------------------------------------------------------------------------------


def test_a_slide_shows_the_markers_and_gives_powerpoint_the_legend(tmp_path):
    wide = tmp_path / "wide.png"
    PILImage.new("RGB", (1200, 150), PICTURE).save(wide)  # a strip, which the slide's body holds with its legend
    deck = tb.Deck("Scans")
    deck.slide(
        "The trachea sits left of the aorta", tb.image(wide, alt="A strip", caption="Chest scan", markers=callouts())
    )
    assert deck.save(tmp_path / "scans.pdf") == []
    assert deck.save(tmp_path / "scans.pptx") == []
    shapes = [shape for slide in Presentation(tmp_path / "scans.pptx").slides for shape in slide.shapes]
    words = " ".join(shape.text_frame.text for shape in shapes if shape.has_text_frame)
    assert "Trachea" in words
    assert "Left bronchus" in words
    text = " ".join(page.extract_text() for page in PdfReader(tmp_path / "scans.pdf").pages)
    assert re.search(r"1\s+Trachea", text)
    assert re.search(r"2\s+Left bronchus", text)


SWATCH = """\
format = 1
medium = "page"
description = "A card that is one picture, edge to edge."
paper = "business-card"

[areas.picture]
takes = "image"
box = [0, 0, 85, 55]
"""
CARD_RATIO = 85 / 55


def test_a_marker_on_a_picture_an_area_covers_keeps_its_place_on_the_picture_and_one_cut_off_is_a_problem(
    scan, tmp_path, light_only_kit
):
    kit = light_only_kit(tmp_path / "kit", **{".tabard/layouts/swatch.toml": SWATCH})
    # the 2:1 picture covers the 85:55 card by height: the card shows this share of its width, centred
    shown = CARD_RATIO / (SIZE[0] / SIZE[1])
    left_edge = (1 - shown) / 2
    document = tb.Document("Card", brand=kit)
    inside, outside = (
        tb.marker(x=0.25, y=0.5, label="1", note="In view"),
        tb.marker(x=0.05, y=0.5, label="2", note="Cut off"),
    )
    document.page(layout="swatch", picture=tb.image(scan, alt="A flat scan", markers=[inside, outside]))
    problems = document.save(tmp_path / "card.png", ppi=PPI)
    assert [str(problem) for problem in problems if "marker '2'" in str(problem)] != []
    assert not [problem for problem in problems if "marker '1'" in str(problem)]
    page = PILImage.open(tmp_path / "card-1.png").convert("RGB")
    brand = tb.Brand.load(kit)
    style = brand.style("marker", "light", "page")
    diameter = style.diameter * style.size * PPI / 72
    x, y = (0.25 - left_edge) / shown * page.width, 0.5 * page.height  # hand arithmetic: the cover's crop
    found = where(
        page,
        rgb(brand.color("primary", "light")),
        (int(x - diameter), int(y - diameter), int(x + diameter), int(y + diameter)),
    )
    assert found is not None
    assert (found[0] + found[2]) / 2 == pytest.approx(x, abs=diameter / 4)
    assert (found[1] + found[3]) / 2 == pytest.approx(y, abs=diameter / 4)


# --- markers that fit the box the picture is drawn in -----------------------------------------------------------------

STRIP = """\
format = 1
description = "A short strip of picture over the slide's point."
grid = ["strip", "title", "rest"]
rows = [1, "auto", 5]
number = false
kit-art = false

[areas.title]
size = "heading"

[areas.strip]
takes = "image"

[areas.rest]
takes = "text"
optional = true
"""
SIDE = """\
format = 1
description = "A narrow tall picture beside the slide's point."
grid = ["title strip"]
columns = [3, 1]
number = false
kit-art = false

[areas.title]
size = "heading"

[areas.strip]
takes = "image"
"""
LABEL = """\
format = 1
medium = "page"
description = "A small strip of picture on a card."
paper = "business-card"

[areas.strip]
takes = "image"
box = [5, 5, 60, 10]
"""
FILL = "#7b2d8e"  # the made-up kit's primary, as an SVG writes it
NO_RING = '[marker]\nring = "none"\n'
Circle = tuple[float, float, float]  # the middle and radius, in points


def five(step: float) -> list:
    """Five markers in a row, `step` of the picture's width apart, labelled by digits with no hole in them (the pixel
    oracle counts the circles' colour: the hole of a 4 would count again)."""
    return [tb.marker(x=0.3 + n * step, y=0.5, label=label, note=f"Part {label}") for n, label in enumerate("12357")]


def deck_of(kit: Path, picture: Path, pins: list, layout: str = "strip") -> tb.Deck:
    """A one-slide deck of the made-up kit with the picture, marked, in its layout's image area."""
    deck = tb.Deck("Strip", brand=kit)
    deck.slide("Where the parts sit", layout=layout, strip=tb.image(picture, alt="A flat strip", markers=pins))
    return deck


def card_of(kit: Path, picture: Path, pins: list) -> tb.Document:
    """A one-page document of the made-up kit with the picture, marked, in its layout's image area."""
    document = tb.Document("Card", brand=kit)
    document.page(layout="label", strip=tb.image(picture, alt="A flat strip", markers=pins))
    return document


def circles_in(path: Path, fill: str) -> list[Circle]:
    """The circles of the picture with markers a .pptx holds (the one SVG with a picture in it), in points: the middle
    and radius of each shape of colour `fill` (`#rrggbb`), from the points of its outline and the scale PowerPoint's
    SVG is drawn at (the rewritten SVG has circles as paths in a scaled group)."""
    with zipfile.ZipFile(path) as package:
        found = [
            package.read(name).decode()
            for name in package.namelist()
            if name.endswith(".svg") and b"<image" in package.read(name)
        ]
    assert len(found) == 1
    ns = "{http://www.w3.org/2000/svg}"
    root = ElementTree.fromstring(found[0])  # noqa: S314  (our own output)
    group = root.find(f"{ns}g")
    assert group is not None
    scale = float(group.attrib["transform"].removeprefix("matrix(").split()[0])  # a unit of the picture, in SVG pixels
    points = scale * 72 / 96  # in points (CSS: 96 pixels to 72 points)
    circles = []
    for shape in root.iter(f"{ns}path"):
        if shape.attrib.get("fill") != fill:
            continue
        numbers = [float(number) for number in re.findall(r"-?\d+(?:\.\d+)?", shape.attrib["d"])]
        xs, ys = numbers[0::2], numbers[1::2]
        circles.append(
            ((min(xs) + max(xs)) / 2 * points, (min(ys) + max(ys)) / 2 * points, (max(xs) - min(xs)) / 2 * points)
        )
    return circles


def blobs(page: PILImage.Image, color: tuple[int, int, int]) -> int:
    """How many separate shapes of `color` the page holds (4-connected pixels within a few levels of it)."""
    shown = np.abs(np.asarray(page, dtype=int) - color).max(axis=2) <= 8
    seen = np.zeros_like(shown)
    count = 0
    for start in zip(*np.nonzero(shown), strict=True):
        if seen[start]:
            continue
        count += 1
        pending = [start]
        seen[start] = True
        while pending:
            y, x = pending.pop()
            for near in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= near[0] < shown.shape[0] and 0 <= near[1] < shown.shape[1] and shown[near] and not seen[near]:
                    seen[near] = True
                    pending.append(near)
    return count


def touching(circles: list[Circle]) -> list[tuple[int, int]]:
    """The pairs of circles (by position in `circles`) that touch or overlap: their middles nearer than their radii."""
    return [
        (one, other)
        for one in range(len(circles))
        for other in range(one + 1, len(circles))
        if math.dist(circles[one][:2], circles[other][:2]) <= circles[one][2] + circles[other][2]
    ]


SCENES = [
    pytest.param("strip", (1600, 120), 0.034, 0.02, id="a slide's short wide image area"),
    pytest.param("label", (1700, 280), 0.1, 0.05, id="a small image area of a card"),
]
"""Where five markers go: the layout, the picture's size in pixels (of the area's shape), the step between markers that
the kit's circles overlap at but smaller ones keep apart, and a step no allowed size keeps apart."""


def build(scene: str, kit: Path, picture: Path, pins: list) -> tb.Deck | tb.Document:
    """The scene's document."""
    return card_of(kit, picture, pins) if scene == "label" else deck_of(kit, picture, pins)


@pytest.fixture
def crowd_kit(tmp_path, light_only_kit) -> Path:
    """A made-up kit with the layouts of `SCENES` and `SIDE`, its markers drawn without a ring."""
    layouts = {"strip": STRIP, "side": SIDE, "label": LABEL}
    return light_only_kit(
        tmp_path / "kit", NO_RING, **{f".tabard/layouts/{name}.toml": text for name, text in layouts.items()}
    )


def flat(path: Path, size: tuple[int, int]) -> Path:
    """A picture of one flat colour, written to `path`."""
    PILImage.new("RGB", size, PICTURE).save(path)
    return path


@pytest.mark.parametrize(("scene", "size", "step", "_"), SCENES)
def test_markers_that_would_overlap_are_drawn_smaller_until_they_keep_apart_in_every_output(
    scene, size, step, _, crowd_kit, tmp_path
):
    document = build(scene, crowd_kit, flat(tmp_path / "strip.png", size), five(step))
    assert document.save(tmp_path / "out.png", ppi=PPI) == []
    assert document.save(tmp_path / "out.pptx") == []
    brand = tb.Brand.load(crowd_kit)
    page = PILImage.open(tmp_path / "out-1.png").convert("RGB")
    assert blobs(page, rgb(brand.color("primary", "light"))) == 5  # five circles, none run into another
    circles = circles_in(tmp_path / "out.pptx", FILL)
    assert len(circles) == 5
    assert touching(circles) == []
    style = brand.style("marker", "light", "page" if scene == "label" else "slide")
    assert all(radius * 2 < style.diameter * style.size for _, _, radius in circles)  # smaller than the kit's


@pytest.mark.parametrize(("scene", "size", "_", "step"), SCENES)
def test_markers_no_allowed_size_keeps_apart_are_a_problem_that_names_them_and_are_all_drawn(
    scene, size, _, step, crowd_kit, tmp_path
):
    document = build(scene, crowd_kit, flat(tmp_path / "strip.png", size), five(step))
    for suffix in ("png", "pptx"):
        problems = [str(problem) for problem in document.save(tmp_path / f"out.{suffix}", ppi=PPI)]
        for pair in ("'1' and '2'", "'2' and '3'", "'3' and '5'", "'5' and '7'"):
            assert any(f"markers {pair}" in problem for problem in problems), (suffix, pair)
        assert not any("'1' and '3'" in problem for problem in problems), suffix  # two steps apart: room enough
    circles = circles_in(tmp_path / "out.pptx", FILL)
    assert len(circles) == 5  # none dropped
    brand = tb.Brand.load(crowd_kit)
    style = brand.style("marker", "light", "page" if scene == "label" else "slide")
    smallest = brand.size("minimum", "page" if scene == "label" else "slide") / style.size
    assert [radius * 2 for _, _, radius in circles] == pytest.approx(
        [style.diameter * style.size * smallest] * 5, rel=0.02
    )


def test_the_circles_of_an_image_area_are_the_kits_size_whatever_box_the_picture_covers(crowd_kit, tmp_path):
    # a 2:1 picture in a narrow tall area: it is covered by height, drawn much larger than its width alone says
    wide = flat(tmp_path / "wide.png", (1000, 500))
    pins = [tb.marker(x=0.5 + n * 0.04, y=0.5, label=str(n + 1), note="Part") for n in range(2)]
    deck = deck_of(crowd_kit, wide, pins, layout="side")
    assert deck.save(tmp_path / "side.png", ppi=PPI) == []
    assert deck.save(tmp_path / "side.pptx") == []
    brand = tb.Brand.load(crowd_kit)
    style = brand.style("marker", "light", "slide")
    kit_diameter = style.diameter * style.size
    page = PILImage.open(tmp_path / "side-1.png").convert("RGB")
    found = where(page, rgb(brand.color("primary", "light")))
    assert found is not None
    assert (found[3] - found[1]) * 72 / PPI == pytest.approx(kit_diameter, rel=0.1)  # Typst draws the kit's size
    assert [radius * 2 for _, _, radius in circles_in(tmp_path / "side.pptx", FILL)] == pytest.approx(
        [kit_diameter] * 2, rel=0.02
    )


def test_a_marker_the_crop_cuts_off_does_not_shrink_the_markers_in_view(crowd_kit, tmp_path):
    # a 1000 by 280 picture covers the 170 by 28 pt area by its width: the area shows the middle 59% of its height
    picture = flat(tmp_path / "strip.png", (1000, 280))
    pins = [
        tb.marker(x=0.3, y=0.5, label="1", note="In view"),
        tb.marker(x=0.3, y=0.15, label="2", note="Cut off"),  # 17 pt above the first: nearer than a circle needs
    ]
    document = card_of(crowd_kit, picture, pins)
    problems = document.save(tmp_path / "card.pptx")
    assert ["marker '2'" in str(problem) for problem in problems] == [True]
    style = tb.Brand.load(crowd_kit).style("marker", "light", "page")
    drawn = circles_in(tmp_path / "card.pptx", FILL)
    assert [radius * 2 for _, _, radius in drawn] == pytest.approx([style.diameter * style.size] * 2, rel=0.02)


def test_crowded_markers_on_a_reports_image_are_a_problem_that_names_them(scan, tmp_path):
    report = tb.Report("Scan", title_block="plain")
    report.add(tb.image(scan, alt="A flat scan", markers=five(0.004)))  # 1.6 pt apart on a page's width
    problems = [str(problem) for problem in report.save(tmp_path / "scan.pdf")]
    assert any("markers '1' and '2'" in problem for problem in problems)
