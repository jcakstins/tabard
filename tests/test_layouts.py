"""Slide layouts through the public API: a kit's layout files load with it and are checked, a bad file failing at load
naming the file and the key; where layouts come from and which one wins; and what a slide in a layout draws: each area
in its grid cell, art under the content, the logo in the variant its background needs, a pack in each brand's colours.

Oracles are independent of tabard: the grid's cells computed by hand from the slide's size, its margin, the shares and
the gap; pypdf reads where text landed; an SVG page is read for the colours it holds and their order.
"""

import base64
import io
import re
import xml.etree.ElementTree as ElementTree
import zipfile
from pathlib import Path
from typing import Any, cast

import pytest
from PIL import Image as PILImage
from PIL import ImageChops
from pypdf import PdfReader

import tabard as tb
from tabard.blocks import Image, markdown
from tabard.deck import sample
from tabard.engine import measure

MM = 72 / 25.4  # points per millimetre
SLIDE = (960, 540)  # points: 16:9, 13.333 by 7.5 inches
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")
SVG = "{http://www.w3.org/2000/svg}"
FOLDER = ".tabard/layouts"

GOOD = """\
format = 1
description = "A point and a picture beside it."
grid = ["point photo"]
columns = [2, 1]
# the slide's own keys

[areas.point]
takes = "text"
size = "heading"

[areas.photo]
takes = "image"
bleed = true
"""


def good(keys: str) -> str:
    """`GOOD` with more of the slide's own `keys` (TOML lines), set before its areas."""
    return GOOD.replace("# the slide's own keys\n", keys)


def a_kit(light_only_kit, folder: Path, layouts: dict[str, str], more: str = "", **files: str) -> Path:
    """A made-up kit in `folder` with `layouts` (name: TOML) in its own layout folder, the TOML `more` in its
    tabard.toml, and `files` (path: text) beside it."""
    return light_only_kit(folder, more, **{f"{FOLDER}/{name}.toml": text for name, text in layouts.items()}, **files)


def areas_of(layout: object) -> list[str]:
    """A layout's listing without each area's placement line or the note on boxes: what each area takes."""
    return [line for line in str(layout).splitlines() if not line.startswith(("      ", "  (boxes"))]


def a_photo(folder: Path) -> Image:
    """A picture for an image area, written to `folder`."""
    path = folder / "photo.svg"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="200"><rect width="300" height="200" '
        'fill="#8FB3D9"/></svg>',
        encoding="utf-8",
    )
    return tb.image(path, alt="A sky")


# --- a layout file is checked when its kit loads ----------------------------------------------------------------------


def test_a_kits_layout_loads_with_it_and_lists_its_areas(light_only_kit, tmp_path):
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"beside": GOOD}))
    layout = brand.layouts["beside"]
    heading = 22 * 1.25**2  # the built-in theme's slide base, two steps of its 1.25 ratio up
    assert str(layout).splitlines() == [
        "beside: A point and a picture beside it.",
        "  point: text (Markdown)",
        f"      grid row 1, column 1; size heading = {heading:.1f} pt; align top-left: at the top, left",
        "  photo: an image (tb.image), cropped to fill the area, never stretched",
        "      grid row 1, column 2; align top-left: at the top, left",
        "  (the title names the slide; this layout does not show it)",
    ]
    assert repr(layout) == "Layout('beside', areas: point, photo)"
    assert {"cover", "chapter", "slide", "headline", "end"} <= set(brand.layouts), "tabard's own come too"


def test_a_page_layouts_listing_gives_each_areas_box_in_mm_its_size_in_points_and_its_paper():
    card = tb.Brand.load().pages["card-front"]
    listing = str(card)
    left, top, width, height = card.areas["name"].box or (0, 0, 0, 0)
    heading = 10.5 * 1.25**2  # the built-in theme's page base, two steps of its 1.25 ratio up
    assert f"box {left:g}, {top:g}, {width:g} x {height:g} mm; size heading = {heading:.1f} pt" in listing
    assert "drawn for 85 by 55 mm" in listing
    assert "text never below 7.5 pt" in listing
    assert "the kit's first logo, in its variant for the ground under it" in listing


NINE = """\
format = 1
medium = "page"
description = "One word, where `align` sets it in a box at 10, 10, 60 by 40 mm."
paper = "a6 landscape"

[areas.word]
takes = "text"
box = [10, 10, 60, 40]
align = "{align}"
optional = true
"""


@pytest.mark.parametrize(
    ("align", "across", "down"),
    [
        ("top-left", "left", "top"),
        ("top", "centre", "top"),
        ("top-right", "right", "top"),
        ("left", "left", "middle"),
        ("center", "centre", "middle"),
        ("right", "right", "middle"),
        ("bottom-left", "left", "foot"),
        ("bottom", "centre", "foot"),
        ("bottom-right", "right", "foot"),
    ],
)
def test_align_sets_the_text_where_the_listing_says(align, across, down, light_only_kit, tmp_path, painted):
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"nine": NINE.format(align=align)}))
    assert f"align {align}: at the {'optical middle' if down == 'middle' else down}" in str(brand.pages["nine"])
    for name, words in (("blank", {}), ("word", {"word": "Word"})):
        document = tb.Document("Align", brand=brand)
        document.page(layout="nine", **words)
        document.save(tmp_path / f"{name}.png", ppi=144)
    left, top, right, bottom = painted(tmp_path / "word-1.png", 144, tmp_path / "blank-1.png")
    sides = {"left": left - 10, "centre": (left + right) / 2 - 40, "right": right - 70}
    assert sides[across] == pytest.approx(0, abs=1.5)
    heights = {"top": top - 10, "middle": (top + bottom) / 2 - 30, "foot": bottom - 50}
    assert heights[down] == pytest.approx(0, abs=4), "the optical middle sits a little above the box's centre"
    if down == "middle":
        assert (top + bottom) / 2 < 30, "above the centre"


ONE = """\
format = 1
description = "One word across the slide's content box, where `align` sets it."
grid = ["word"]
number = false

[areas.word]
takes = "text"
align = "{align}"
optional = true
"""


@pytest.mark.parametrize(
    ("align", "across", "down"),
    [
        ("top-left", "left", "top"),
        ("top", "centre", "top"),
        ("center", "centre", "middle"),
        ("right", "right", "middle"),
        ("bottom", "centre", "foot"),
    ],
)
def test_align_sets_a_slides_text_where_the_listing_says(align, across, down, light_only_kit, tmp_path):
    """A slide's area fills its grid cell, here the content box: each third of the slide is where the words land, as
    the pixels that are not the slide's ground show."""
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"one": ONE.format(align=align)}))
    assert f"align {align}: at the {'optical middle' if down == 'middle' else down}" in str(brand.layouts["one"])
    deck = tb.Deck("Align", brand=brand)
    deck.slide("Align", layout="one", word="Word")
    deck.save(tmp_path / "word.png", ppi=72)
    with PILImage.open(tmp_path / "word-1.png") as page:
        drawn = page.convert("RGB")
        ground = PILImage.new("RGB", drawn.size, cast(tuple[int, int, int], drawn.getpixel((0, 0))))
        found = ImageChops.difference(drawn, ground).convert("L").point(lambda value: 255 if value > 8 else 0).getbbox()
    assert found is not None
    width, height = drawn.size
    left, top, right, bottom = found
    sides = {"left": right < width / 3, "centre": abs((left + right) / 2 - width / 2) < width / 20}
    sides["right"] = left > 2 * width / 3
    heights = {"top": bottom < height / 3, "middle": height / 3 < (top + bottom) / 2 < height / 2}
    heights["foot"] = top > 2 * height / 3
    assert (sides[across], heights[down]) == (True, True), (left, top, right, bottom)


def test_an_areas_size_may_name_a_heading_level_set_as_a_heading_is(light_only_kit, tmp_path, baseline):
    # the kit's top heading level is its heading size ([text] heading-size), so h1 sets text as `heading` does
    layouts = {"element": GOOD, "level": GOOD.replace('"heading"', '"h1"')}
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", layouts))
    gaps = []
    for name in layouts:
        deck = tb.Deck("Levels", brand=brand)
        deck.slide(name, layout=name, point="Alpha\\\nBravo", photo=a_photo(tmp_path))
        assert deck.save(tmp_path / f"{name}.pdf") == []
        gaps.append(baseline(tmp_path / f"{name}.pdf", "Alpha") - baseline(tmp_path / f"{name}.pdf", "Bravo"))
    assert gaps[1] == pytest.approx(gaps[0], abs=0.1), "a level's lines are as close as a heading's"


BAD = {  # the layout file, the files the kit needs beside it, what the problem says (after the file's path)
    "an unknown key names the closest": (good("colums = [2, 1]\n"), {}, r"key 'colums' .*did you mean 'columns'"),
    "a grid name needs its area": (
        GOOD.replace('"point photo"', '"point photo note"').replace("[2, 1]", "[2, 1, 1]"),
        {},
        r"grid names area 'note', which has no \[areas.note\]",
    ),
    "an area is in the grid": (
        GOOD + '[areas.aside]\ntakes = "text"\n',
        {},
        "areas.aside: area 'aside' is neither in the grid nor over an image area",
    ),
    "an area is one rectangle": (
        GOOD.replace('grid = ["point photo"]', 'grid = ["point photo", "photo photo"]'),
        {},
        "grid: area 'photo' is not one rectangle of cells",
    ),
    "the columns match the grid": (GOOD.replace("[2, 1]", "[2, 1, 1]"), {}, "columns must be a list of 2 shares"),
    "a colour is a role or the layout's own": (
        GOOD + 'color = "red"\n',
        {},
        r"areas.photo key 'color'",
    ),
    "a text's colour is a role or #RRGGBB": (
        GOOD.replace('size = "heading"', 'color = "txet"'),
        {},
        r"areas.point.color 'txet' is not one of .*did you mean 'text'\? \(or a colour of the layout's own",
    ),
    "a size is a type element": (
        GOOD.replace('size = "heading"', 'size = "huge"'),
        {},
        "areas.point.size 'huge' is not one of",
    ),
    "a slide area's weight is a font weight": (
        GOOD.replace('size = "heading"', "weight = 1000"),
        {},
        r"areas\.point\.weight 1000 must be a font weight",
    ),
    "a body's size is a type element": (
        'format = 1\ndescription = "Items."\ngrid = ["body"]\n\n[areas.body]\nsize = "huge"\n',
        {},
        "areas.body.size 'huge' is not one of",
    ),
    "a picture has no weight": (
        GOOD.replace("bleed = true", "weight = 300"),
        {},
        "areas.photo key 'weight' is not one of",
    ),
    "the format is given": (GOOD.replace("format = 1\n", ""), {}, "format is missing: write format = 1"),
    "a newer format asks for a newer tabard": (
        GOOD.replace("format = 1", "format = 2"),
        {},
        r"format 2 is newer than this tabard reads \(1\): upgrade tabard",
    ),
    "an area's name is a keyword of Deck.slide": (
        GOOD.replace("point", "notes"),
        {},
        "areas.notes: an area's name is a lowercase identifier",
    ),
    "a key belongs to its area's kind": (
        GOOD.replace('size = "heading"', 'crop = "circle"'),
        {},
        "areas.point key 'crop' is not one of",
    ),
    "text on a photo needs a veil": (
        GOOD + '[areas.caption]\ntakes = "text"\nover = "photo"\n',
        {},
        "areas.caption is set on photo 'photo', which has no overlay",
    ),
    "art reaches at most a slide past an edge": (
        GOOD + '[[art]]\nshape = "rect"\ncolor = "sunken"\nbox = [0.5, 0, 1.6, 1]\n',
        {},
        r"art\[0\].box \[0.5, 0, 1.6, 1\] reaches too far off the slide or page",
    ),
    "art shows on the slide": (
        GOOD + '[[art]]\nshape = "rect"\ncolor = "sunken"\nbox = [1, 0, 0.5, 1]\n',
        {},
        r"art\[0\].box \[1, 0, 0.5, 1\] lies wholly off the slide or page",
    ),
    "art has a size": (
        GOOD + '[[art]]\nshape = "rect"\ncolor = "sunken"\nbox = [0, 0, 0, 1]\n',
        {},
        r"art\[0\].box\[2\] 0 must be a number above 0",
    ),
    "art names a file of the kit": (
        GOOD + '[[art]]\nasset = "assets/arcs.svg"\nbox = [0, 0, 1, 1]\n',
        {"assets/waves.svg": '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>'},
        r"art\[0\]\.asset: no file 'assets/arcs.svg' in the kit",
    ),
    "art is a picture": (
        GOOD + '[[art]]\nasset = "assets/cover.pdf"\nbox = [0, 0, 1, 1]\n',
        {"assets/cover.pdf": "%PDF-1.7"},
        r"art\[0\]\.asset 'assets/cover\.pdf' is not a \.svg or \.png or .* file",
    ),
    "art's opacity is a share": (
        GOOD + '[[art]]\nshape = "rect"\ncolor = "sunken"\nbox = [0, 0, 1, 1]\nopacity = 2\n',
        {},
        r"art\[0\]\.opacity 2 must be a number from 0 to 1",
    ),
    "the kit's art is drawn or not": (good('kit-art = "no"\n'), {}, "kit-art 'no' must be true or false"),
    "a rule's length needs a rule": (
        GOOD.replace('size = "heading"', "rule-length = 0.2"),
        {},
        r"areas\.point\.rule-length sizes a rule: give the area a rule",
    ),
    "a rule's length is a share of its area": (
        GOOD.replace('size = "heading"', 'rule = "secondary"\nrule-length = 1.5'),
        {},
        r"areas\.point\.rule-length 1\.5 must be a number from 0 to 1",
    ),
    "text reads on its background": (
        good('background = "text"\n'),
        {},
        r"areas.point.color #\w{6} on background #\w{6} has contrast 1.00:1 in the light mode, below 4.5:1",
    ),
    "text reads on the layout's own colour": (
        good('background = "#202020"\n'),
        {},
        r"areas.point.color #\w{6} on background #202020 has contrast .* below 4.5:1",
    ),
    "a picture needs a row that shares the height": (
        'format = 1\ndescription = "x"\ngrid = ["title", "photo"]\nrows = ["auto", "auto"]\n'
        '[areas.title]\n[areas.photo]\ntakes = "image"\n',
        {},
        "areas.photo: a picture needs a row that shares the slide's height",
    ),
    "a body keeps the page's background": (
        'format = 1\ndescription = "x"\nbackground = "#0E1A2B"\nnumber = false\ngrid = ["title", "body"]\n'
        '[areas.title]\ncolor = "#FFFFFF"\n[areas.body]\n',
        {},
        "areas.body sits on the slide's background '#0E1A2B'",
    ),
    "only an image or a fill bleeds": (
        GOOD.replace('size = "heading"', "bleed = true"),
        {},
        "areas.point.bleed: only an image or a fill runs to the edge",
    ),
    "a layout file nests tables at most 32 levels": (
        GOOD + "\n[" + ".".join(["a"] * 40) + "]\n",
        {},
        "not valid TOML: tables and keys nest at most 32 levels",
    ),
    "a placed logo needs the kit's logo": (
        good('logo = "top-left"\n'),
        {},
        r"logo places a logo, but the kit has no \[logos\]",
    ),
}


@pytest.mark.parametrize(("layout", "files", "problem"), BAD.values(), ids=BAD.keys())
def test_a_layout_that_breaks_a_rule_fails_at_load_naming_its_file_and_key(
    layout, files, problem, light_only_kit, tmp_path
):
    folder = a_kit(light_only_kit, tmp_path / "kit", {"beside": layout}, **files)
    with pytest.raises(tb.BrandError, match=rf"{re.escape(str(folder / FOLDER / 'beside.toml'))}: {problem}"):
        tb.Brand.load(folder)


# --- where layouts come from ------------------------------------------------------------------------------------------

COVER = 'format = 1\ndescription = "{}"\ngrid = ["title"]\n\n[areas.title]\n'


def install_pack(site: Path, name: str, layouts: dict[str, str]) -> None:
    """Install a made-up layout pack as a package would: its layout files in the package's folder, registered as
    `name` under `tabard.layouts`."""
    package = site / f"{name}_layouts"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    for layout, text in layouts.items():
        (package / f"{layout}.toml").write_text(text, encoding="utf-8")
    info = site / f"{name}_layouts-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}-layouts\nVersion: 1.0\n", encoding="utf-8")
    (info / "entry_points.txt").write_text(f"[tabard.layouts]\n{name} = {name}_layouts\n", encoding="utf-8")


def test_a_kits_own_layout_replaces_tabards_of_the_same_name(light_only_kit, tmp_path):
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"cover": COVER.format("The kit's cover.")}))
    assert brand.layouts["cover"].description == "The kit's cover."


def test_a_pack_replaces_tabards_and_the_kits_own_replace_the_packs(light_only_kit, tmp_path, site):
    install_pack(
        site, "editorial", {"cover": COVER.format("The pack's cover."), "end": COVER.format("The pack's end.")}
    )
    folder = a_kit(
        light_only_kit, tmp_path / "kit", {"end": COVER.format("The kit's end.")}, '[layout]\npacks = ["editorial"]\n'
    )
    brand = tb.Brand.load(folder)
    assert (brand.layouts["cover"].description, brand.layouts["end"].description) == (
        "The pack's cover.",
        "The kit's end.",
    )


def test_only_the_packs_a_kit_names_load(light_only_kit, tmp_path, site):
    install_pack(site, "editorial", {"extra": COVER.format("An extra.")})
    assert "extra" not in tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {})).layouts


def test_a_pack_not_installed_names_the_closest(light_only_kit, tmp_path, site):
    install_pack(site, "editorial", {"extra": COVER.format("An extra.")})
    folder = a_kit(light_only_kit, tmp_path / "kit", {}, '[layout]\npacks = ["editorail"]\n')
    with pytest.raises(tb.BrandError, match=r"layout\.packs pack 'editorail' is not one of 'editorial'"):
        tb.Brand.load(folder)


def test_each_folder_is_a_place_of_its_own_the_later_winning(light_only_kit, tmp_path):
    # a shared folder of layouts, then the kit's own: one layout of the shared folder replaced, the rest kept
    folder = light_only_kit(
        tmp_path / "kit",
        '[layout]\npaths = ["shared", "own"]\n',
        **{
            "shared/cover.toml": COVER.format("Shared cover."),
            "shared/end.toml": COVER.format("Shared end."),
            "own/cover.toml": COVER.format("Own cover."),
        },
    )
    brand = tb.Brand.load(folder)
    assert (brand.layouts["cover"].description, brand.layouts["end"].description) == ("Own cover.", "Shared end.")


def test_each_pack_is_a_place_of_its_own_the_later_winning(light_only_kit, tmp_path, site):
    install_pack(site, "first", {"cover": COVER.format("First's cover."), "end": COVER.format("First's end.")})
    install_pack(site, "second", {"cover": COVER.format("Second's cover.")})
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {}, '[layout]\npacks = ["first", "second"]\n'))
    assert (brand.layouts["cover"].description, brand.layouts["end"].description) == (
        "Second's cover.",
        "First's end.",
    )


def test_a_kit_hides_the_layouts_it_does_not_want(light_only_kit, tmp_path):
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {}, '[layout]\nhide = ["timeline", "numbers"]\n'))
    assert {"timeline", "numbers"}.isdisjoint(brand.layouts)
    assert {"cover", "slide", "headline"} <= set(brand.layouts)


def test_a_hidden_layout_is_not_read(light_only_kit, tmp_path):
    folder = a_kit(light_only_kit, tmp_path / "kit", {"broken": "format = 1\n"}, '[layout]\nhide = ["broken"]\n')
    assert "broken" not in tb.Brand.load(folder).layouts


HIDDEN = {
    "a hidden layout exists": ('hide = ["timline"]', r"layout\.hide layout 'timline' is not one of .*'timeline'"),
    "the deck's own layouts stay": ('hide = ["slide"]', r"layout\.hide 'slide': a deck needs it"),
    "a report's own pages stay": ('hide = ["report-quiet"]', r"layout\.hide 'report-quiet': a report needs it"),
    "hide is a list of names": ('hide = "timeline"', r"layout\.hide must be a list of layouts' names"),
}


@pytest.mark.parametrize(("keys", "problem"), HIDDEN.values(), ids=HIDDEN.keys())
def test_hiding_a_layout_is_checked(keys, problem, light_only_kit, tmp_path):
    with pytest.raises(tb.BrandError, match=problem):
        tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {}, f"[layout]\n{keys}\n"))


def test_a_sample_slide_shows_each_areas_prompt(light_only_kit, tmp_path):
    layout = GOOD.replace('size = "heading"', 'prompt = "The point, in a sentence"')
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"beside": layout}))
    areas = brand.layouts["beside"].areas
    assert (areas["point"].prompt, areas["photo"].prompt) == ("The point, in a sentence", "Photo")
    shown = sample(brand.layouts["beside"], brand).areas
    assert shown["point"] == markdown("The point, in a sentence")
    assert cast(Image, shown["photo"]).alt == "Photo"


def test_tabards_own_text_areas_prompt_in_words_not_their_names(theme):
    for layout in theme.layouts.values():
        shown = sample(layout, theme).areas
        for name, area in layout.areas.items():
            if area.takes == "text":
                assert area.prompt.lower() != name, f"{layout.name}.{name} prompts with its bare name"
                assert shown[name] == markdown(area.prompt)


def test_a_folder_in_the_home_folder_is_named_with_a_tilde(light_only_kit, tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "designs").mkdir(parents=True)
    (home / "designs" / "mine.toml").write_text(COVER.format("Mine."), encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))  # the home folder `~` means on Windows
    brand = tb.Brand.load(light_only_kit(tmp_path / "kit", '[layout]\npaths = ["~/designs"]\n'))
    assert brand.layouts["mine"].description == "Mine."


def test_a_folder_a_kit_names_must_exist(light_only_kit, tmp_path):
    folder = light_only_kit(tmp_path / "kit", '[layout]\npaths = ["designs"]\n')
    with pytest.raises(tb.BrandError, match=r"layout\.paths: no folder 'designs'"):
        tb.Brand.load(folder)


def test_python_can_point_a_brand_at_more_layouts(tmp_path):
    (tmp_path / "designs").mkdir()
    (tmp_path / "designs" / "mine.toml").write_text(COVER.format("Mine."), encoding="utf-8")
    brand = tb.Brand.load().replace({"layout": {"paths": [str(tmp_path / "designs")]}})
    assert brand.layouts["mine"].description == "Mine."


def test_one_file_is_a_logo_for_every_ground(light_only_kit, tmp_path):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20"/>'
    brand = tb.Brand.load(
        light_only_kit(tmp_path / "kit", '[logos]\nmark = "logos/mark.svg"\n', **{"logos/mark.svg": svg})
    )
    assert brand.logo("mark", "on-light") == brand.logo("mark", "on-dark") == tmp_path / "kit" / "logos" / "mark.svg"


# --- what a slide in a layout draws -----------------------------------------------------------------------------------

FOUR = """\
format = 1
description = "Four words in a grid of unequal shares."
grid = ["a b", "c d"]
columns = [1, 3]
rows = [2, 1]
gap = "section"
number = false

[areas.a]
takes = "text"

[areas.b]
takes = "text"

[areas.c]
takes = "text"

[areas.d]
takes = "text"
align = "bottom-left"
"""


def test_each_area_lands_in_its_grid_cell(light_only_kit, tmp_path, spot):
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"four": FOUR}))
    deck = tb.Deck("Grid", brand=brand)
    deck.slide("Four words", layout="four", a="Alpha", b="Bravo", c="Charlie", d="Delta")
    assert deck.save(tmp_path / "grid.pdf") == []

    margin, gap = brand.space("margin", "slide") * MM, brand.space("section", "slide") * MM
    width, height = SLIDE[0] - 2 * margin - gap, SLIDE[1] - 2 * margin - gap
    left = [margin, margin + width / 4 + gap]  # columns 1 : 3
    top = [margin, margin + height * 2 / 3 + gap]  # rows 2 : 1
    bottom = [margin + height * 2 / 3, SLIDE[1] - margin]
    size = brand.size("body", "slide")
    for word, (row, column) in {"Alpha": (0, 0), "Bravo": (0, 1), "Charlie": (1, 0)}.items():
        x, baseline = spot(tmp_path / "grid.pdf", word)
        assert x == pytest.approx(left[column], abs=2), f"{word} starts at its column's left edge"
        assert top[row] < baseline < top[row] + 1.5 * size, f"{word}'s first line sits at its row's top"
    x, baseline = spot(tmp_path / "grid.pdf", "Delta")
    assert x == pytest.approx(left[1], abs=2)
    assert baseline == pytest.approx(bottom[1], abs=0.5), "set bottom-left, Delta's baseline is its cell's bottom"
    assert size == pytest.approx(brand.size("body", "slide"))


ART = """\
format = 1
description = "A title on the kit's colour, a band of the layout's own behind it."
background = "sunken"
grid = ["title"]

[[art]]
shape = "rect"
color = "#C8D2DC"
box = [0, 0.4, 1, 0.2]

[areas.title]
size = "title"
align = "left"
"""


def test_art_is_drawn_under_the_content(light_only_kit, tmp_path):
    deck = tb.Deck("Art", brand=a_kit(light_only_kit, tmp_path / "kit", {"band": ART}))
    deck.slide("Over the band", layout="band")
    assert deck.save(tmp_path / "art.svg") == []
    svg = (tmp_path / "art-1.svg").read_text(encoding="utf-8")
    glyph = '<use xlink:href="#g'  # a glyph of the title drawn
    assert svg.upper().index("#C8D2DC") < svg.index(glyph), "the band is drawn before the title"


def test_a_slide_that_fills_none_of_its_layouts_areas_is_refused_naming_the_layout(light_only_kit, tmp_path):
    aside = 'format = 1\ndescription = "A note."\ngrid = ["note"]\n[areas.note]\ntakes = "text"\noptional = true\n'
    deck = tb.Deck("Empty", brand=a_kit(light_only_kit, tmp_path / "kit", {"aside": aside}))
    with pytest.raises(tb.InvalidError, match="layout 'aside'"):
        deck.slide("Nothing to show", layout="aside")


def test_two_layouts_with_art_of_their_own_each_draw_their_own(light_only_kit, tmp_path):
    def picture(fill: str) -> str:
        rect = f'<rect width="10" height="10" fill="{fill}"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">{rect}</svg>'

    art = '[[art]]\nasset = "assets/{}.svg"\nbox = [0, 0, 1, 1]\n'
    layouts = {
        "red": 'format = 1\ndescription = "Red art."\ngrid = ["title"]\n' + art.format("red") + "[areas.title]\n",
        "blue": 'format = 1\ndescription = "Blue art."\ngrid = ["title"]\n' + art.format("blue") + "[areas.title]\n",
    }
    files = {"assets/red.svg": picture("#AA0000"), "assets/blue.svg": picture("#0000AA")}
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", layouts, **files))
    deck = tb.Deck("Art", brand=brand)
    deck.slide("Red", layout="red")
    deck.slide("Blue", layout="blue")
    assert deck.save(tmp_path / "art.svg") == []
    first, second = ((tmp_path / f"art-{n}.svg").read_text(encoding="utf-8") for n in (1, 2))
    first, second = first.upper(), second.upper()
    assert "#AA0000" in first, "the red slide draws its own art"
    assert "#0000AA" not in first, "the red slide draws no blue art"
    assert "#0000AA" in second, "the blue slide draws its own art"
    assert "#AA0000" not in second, "the blue slide draws no red art"


def test_text_over_a_shape_it_does_not_read_on_is_a_problem(light_only_kit, tmp_path):
    clash = ART.replace("#C8D2DC", "text")
    deck = tb.Deck("Art", brand=a_kit(light_only_kit, tmp_path / "kit", {"band": clash}))
    deck.slide("Over the band", layout="band")
    [problem] = deck.lint()
    assert (problem.what, problem.where) == ("text over a shape does not read", "slide 1 'Over the band', area title")
    assert "on art[0]" in problem.why


DARK = """\
format = 1
description = "A dark opener in a light deck."
background = "text"
number = false
grid = ["title"]

[areas.title]
color = "background"
"""


def test_the_logo_takes_the_variant_its_slides_background_needs(light_only_kit, tmp_path):
    def logo(fill: str) -> str:
        rect = f'<rect width="40" height="20" fill="{fill}"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20">{rect}</svg>'

    folder = a_kit(
        light_only_kit,
        tmp_path / "kit",
        {"dark": DARK},
        '[logos]\nmark = { on-light = "logos/light.svg", on-dark = "logos/dark.svg" }\n[page]\nlogo = "bottom-right"\n',
        **{"logos/light.svg": logo("#101010"), "logos/dark.svg": logo("#EFEFEF")},
    )
    deck = tb.Deck("Logos", brand=folder)
    deck.slide("On the light page")
    deck.slide("On the dark opener", layout="dark")
    assert deck.save(tmp_path / "logos.svg") == []
    light, dark = (
        {c.upper() for c in HEX.findall((tmp_path / f"logos-{n}.svg").read_text(encoding="utf-8"))} for n in (1, 2)
    )
    assert ("#101010" in light, "#EFEFEF" in light) == (True, False)
    assert ("#101010" in dark, "#EFEFEF" in dark) == (False, True)


def box_of(svg: str, fill: str) -> tuple[float, float, float, float]:
    """Where the inline `<svg>` drawing a rectangle in `fill` lands on an SVG page: (x, y, width, height) in points, its
    ancestors' transforms composed (SVG 1.1, 7.4: translate and matrix, as Typst writes them)."""
    number = r"-?[\d.]+(?:e-?\d+)?"

    def affine(transform: str) -> tuple[float, ...]:
        if found := re.fullmatch(rf"translate\(({number})(?:[ ,]+({number}))?\)", transform.strip()):
            return (1, 0, 0, 1, float(found[1]), float(found[2] or 0))
        if found := re.fullmatch(
            rf"matrix\(({number})[ ,]+({number})[ ,]+({number})[ ,]+({number})[ ,]+({number})[ ,]+({number})\)",
            transform.strip(),
        ):
            return tuple(map(float, found.groups()))
        return (1, 0, 0, 1, 0, 0)

    def compose(outer: tuple[float, ...], inner: tuple[float, ...]) -> tuple[float, ...]:
        a, b, c, d, e, f = outer
        g, h, i, j, k, m = inner
        return (a * g + c * h, b * g + d * h, a * i + c * j, b * i + d * j, a * k + c * m + e, b * k + d * m + f)

    def walk(element: ElementTree.Element, at: tuple[float, ...]) -> tuple[float, float, float, float] | None:
        at = compose(at, affine(element.get("transform", "")))
        if (
            element.tag == f"{SVG}svg"
            and element.get("width")
            and any((child.get("fill") or "").upper() == fill for child in element)
        ):
            width, height = float(element.get("width", 0)), float(element.get("height", 0))
            return at[4], at[5], width * at[0], height * at[3]
        for child in element:
            if found := walk(child, at):
                return found
        return None

    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    return next(filter(None, (walk(child, (1, 0, 0, 1, 0, 0)) for child in root)))


def test_the_logo_sits_inside_the_slide_centred_in_its_margin(light_only_kit, tmp_path):
    rect = '<rect width="40" height="20" fill="#101010"/>'
    mark = f'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20">{rect}</svg>'
    more = '[logos]\nmark = "logos/mark.svg"\n[page]\nlogo = "bottom-right"\n[space.slide]\nlogo = 12\n'
    brand = tb.Brand.load(light_only_kit(tmp_path / "kit", more, **{"logos/mark.svg": mark}))
    deck = tb.Deck("Logo", brand=brand)
    deck.slide("A slide with a tall logo")
    assert deck.save(tmp_path / "logo.svg") == []
    x, y, width, height = box_of((tmp_path / "logo-1.svg").read_text(encoding="utf-8"), "#101010")
    margin = brand.space("margin", "slide") * MM
    assert height == pytest.approx(12 * MM, abs=0.01)
    assert y + height < SLIDE[1], "inside the slide"
    assert y + height / 2 == pytest.approx(SLIDE[1] - margin / 2, abs=0.01), "centred in the bottom margin"
    assert x + width == pytest.approx(SLIDE[0] - margin, abs=0.01), "its right edge on the content's"


CAP_HEIGHT = 0.7  # Lexend's cap height, 700 of 1000 units (OS/2 sCapHeight): Typst's top edge of a line


def lines_of(path: Path) -> list[tuple[float, float]]:
    """Each line of content on a one-page PDF as (baseline, size): the baseline from the page's top edge, both in
    points, as pypdf reads them. The slide's number ("1"), which sits in the margin beside the logo, is not content."""
    sheet = PdfReader(path).pages[0]
    found = []

    def visit(text: str, cm: list[float], tm: list[float], _: object, size: float) -> None:
        if text.strip() not in ("", "1"):
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            found.append((float(sheet.mediabox.height) - y, size * tm[3] * cm[3]))

    sheet.extract_text(visitor_text=visit)
    return found


@pytest.mark.parametrize("corner", ["bottom-left", "top-right"])
def test_the_logo_keeps_its_clear_space_from_the_content_on_every_built_in_layout(light_only_kit, tmp_path, corner):
    """Content here is text: a line's box runs from its baseline (Typst's bottom edge) up its cap height (its top edge).
    A photo that bleeds runs to the slide's edge under the logo's corner by design, so it is not content here."""
    rect = '<rect width="40" height="20" fill="#101010"/>'
    mark = f'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20">{rect}</svg>'
    more = f'[logos]\nmark = "logos/mark.svg"\n[page]\nlogo = "{corner}"\n'
    brand = tb.Brand.load(light_only_kit(tmp_path / "kit", more, **{"logos/mark.svg": mark}))
    clear = brand.style("slide").logo_clear * MM
    fills = {
        "text": "Words in an area",
        "image": a_photo(tmp_path),
        "metrics": tb.metric("62 %", "asked for Sundays"),
    }
    for name, layout in brand.layouts.items():
        deck = tb.Deck("Logo", author="Riverbend Library", date="November 2026", brand=brand)
        areas = {a.name: fills[a.takes] for a in layout.areas.values() if a.takes in fills}
        items = ("- a point\n- another point",) if "body" in layout.areas else ()
        deck.slide("A slide with a logo", *items, layout=name, **areas)  # type: ignore[arg-type]  # no area is named layout or notes (a layout refuses it)
        assert deck.save(tmp_path / f"{name}.svg") == [], name
        deck.save(tmp_path / f"{name}.pdf")
        _, y, _, height = box_of((tmp_path / f"{name}-1.svg").read_text(encoding="utf-8"), "#101010")
        lines = lines_of(tmp_path / f"{name}.pdf")
        if corner.startswith("bottom"):
            gap = y - max(baseline for baseline, _ in lines)
        else:
            gap = min(baseline - CAP_HEIGHT * size for baseline, size in lines) - (y + height)
        assert gap >= clear - 0.5, f"{name}: {gap:.1f} pt from the logo, clear space {clear:.1f} pt"


STAGE = """\
format = 1
description = "The slide's point on the brand's own colour."
background = "primary"
number = false
grid = ["title"]

[areas.title]
color = "on-primary"
size = "title"
align = "left"
"""


def test_a_pack_draws_in_the_colours_of_each_brand_that_uses_it(light_only_kit, tmp_path, site):
    install_pack(site, "stages", {"stage": STAGE})
    colours = {}
    for name, primary in (("plum", "#7B2D8E"), ("pine", "#0B6E4F")):
        folder = light_only_kit(tmp_path / name, '[layout]\npacks = ["stages"]\n')
        toml = (folder / "tabard.toml").read_text(encoding="utf-8").replace("#7B2D8E", primary)
        (folder / "tabard.toml").write_text(toml, encoding="utf-8")
        brand = tb.Brand.load(folder)
        deck = tb.Deck("Pack", brand=brand)
        deck.slide("The same layout", layout="stage")
        assert deck.save(tmp_path / f"{name}.svg") == []
        found = {c.upper() for c in HEX.findall((tmp_path / f"{name}-1.svg").read_text(encoding="utf-8"))}
        palette = {brand.color(role) for role in tb.brand.ROLES[:-1]}  # every role of the light mode
        assert found <= palette, f"{name}: only its own colours"
        assert brand.color("primary") in found, f"{name}: the stage is its primary"
        colours[name] = found
    assert colours["plum"] != colours["pine"]


def test_text_over_a_veiled_photo_reads_on_any_photo_or_the_kit_does_not_load(light_only_kit, tmp_path):
    veiled = (
        'format = 1\ndescription = "A photo, its point over a veil."\ngrid = ["photo"]\nnumber = false\n'
        '[areas.photo]\ntakes = "image"\nbleed = true\noverlay = "text"\noverlay-opacity = {}\n'
        '[areas.title]\nover = "photo"\ncolor = "background"\nsize = "title"\nalign = "bottom-left"\n'
    )
    thin = a_kit(light_only_kit, tmp_path / "thin", {"veil": veiled.format(0.3)})
    with pytest.raises(tb.BrandError, match=r"areas.title.color .* on areas.photo.overlay .* at 0.3 over any photo"):
        tb.Brand.load(thin)
    deck = tb.Deck("Veil", brand=a_kit(light_only_kit, tmp_path / "thick", {"veil": veiled.format(0.85)}))
    deck.slide("Over the photo", layout="veil", photo=a_photo(tmp_path))
    assert deck.lint() == []


# --- the kit's own art, art's opacity and a rule's length -------------------------------------------------------------


def mark(fill: str) -> str:
    """An SVG filled in `fill`, so a page shows whether it is drawn."""
    rect = f'<rect width="10" height="10" fill="{fill}"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">{rect}</svg>'


MARK = {"marks/arc.svg": mark("#AA0000")}  # outside assets/: art names any SVG in the kit, as a logo does
ESCAPES = {
    "a parent folder": "../outside.svg",
    "an absolute path": "{outside}",
    "a link out of the kit": "assets/link.svg",
}


@pytest.mark.parametrize("asset", ESCAPES.values(), ids=ESCAPES.keys())
@pytest.mark.parametrize("where", ["layout", "art.slide", "art.page"])
def test_art_outside_the_kit_fails_at_load_naming_its_file_and_key(asset, where, light_only_kit, tmp_path):
    outside = tmp_path / "outside.svg"
    outside.write_text(mark("#AA0000"), encoding="utf-8")
    asset = asset.format(outside=outside.as_posix())  # a Windows path's backslashes are escapes in a TOML string
    piece = f'asset = "{asset}"\nbox = [0, 0, 1, 1]\n'
    layouts = {"beside": f"{GOOD}[[art]]\n{piece}"} if where == "layout" else {}
    folder = a_kit(light_only_kit, tmp_path / "kit", layouts, "" if where == "layout" else f"\n[[{where}]]\n{piece}")
    (folder / "assets").mkdir()
    (folder / "assets" / "link.svg").symlink_to(outside)
    key = f"{folder / FOLDER / 'beside.toml'}: art[0]" if where == "layout" else f"{where}[0]"
    with pytest.raises(tb.BrandError, match=re.escape(f"{key}.asset {asset!r} is outside the kit")):
        tb.Brand.load(folder)


def test_the_kits_art_without_a_variant_its_slides_need_is_named_once(light_only_kit, tmp_path):
    more = '\n[[art.slide]]\nasset = { on-light = "marks/arc.svg" }\nbox = [0, 0, 1, 1]\n'
    folder = a_kit(light_only_kit, tmp_path / "kit", {"dark": DARK, "darker": DARK}, more, **MARK)
    with pytest.raises(tb.BrandError) as raised:
        tb.Brand.load(folder)
    assert str(raised.value).count("art.slide[0] has no on-dark asset") == 1


@pytest.mark.parametrize(
    "drawn", ['shape = "rect"\ncolor = "#AA0000"\n', 'asset = "marks/arc.svg"\n'], ids=["shape", "svg"]
)
@pytest.mark.parametrize(
    ("kit", "piece", "expected"),
    [
        pytest.param("", "", 1.0, id="the theme's: whole"),
        pytest.param("[art]\nopacity = 0.3\n", "", 0.3, id="the kit's, for a piece that sets none"),
        pytest.param("[art]\nopacity = 0.3\n", "opacity = 0.6\n", 0.6, id="a piece's own"),
    ],
)
def test_art_is_drawn_at_its_opacity(drawn, kit, piece, expected, light_only_kit, tmp_path, strength):
    more = f"\n{kit}[[art.slide]]\n{drawn}box = [0, 0, 1, 0.05]\n{piece}"  # a strip in the top margin
    deck = tb.Deck("Strength", brand=a_kit(light_only_kit, tmp_path / "kit", {}, more, **MARK))
    deck.slide("A mark behind")
    assert deck.save(tmp_path / "s.svg") == []
    svg = (tmp_path / "s-1.svg").read_text(encoding="utf-8")
    assert strength(svg, "#AA0000") == pytest.approx(expected, abs=1 / 255)


RASTERS = {"png": "PNG", "jpeg": "JPEG", "webp": "WEBP"}


@pytest.mark.parametrize("kind", RASTERS)
def test_raster_art_and_logos_are_drawn_as_svg_ones_are(kind, light_only_kit, tmp_path):
    # a flat square in the top-left margin at half strength over white; a logo four times as wide as it is tall
    more = (
        f'\n[logos]\nmark = "marks/wide.{kind}"\n[page]\nlogo = "bottom-right"\n\n'
        f'[[art.slide]]\nasset = "marks/flat.{kind}"\nbox = [0, 0, 0.05, 0.05]\nopacity = 0.5\n'
    )
    folder = a_kit(light_only_kit, tmp_path / "kit", {}, more)
    (folder / "marks").mkdir()
    for name, size, color in (("flat", (40, 40), "#2060A0"), ("wide", (160, 40), "#A02060")):
        PILImage.new("RGB", size, color).save(folder / "marks" / f"{name}.{kind}", RASTERS[kind], quality=100)
    deck = tb.Deck("Raster", brand=folder)
    deck.slide("A picture behind")
    assert deck.save(tmp_path / "r.png") == []
    with PILImage.open(tmp_path / "r-1.png") as page:
        drawn = page.convert("RGB")
    half = (0x20 + 0xFF) / 2, (0x60 + 0xFF) / 2, (0xA0 + 0xFF) / 2  # the colour at half strength over white
    assert drawn.getpixel((2, 2)) == pytest.approx(half, abs=3)
    # the logo's pixels: those within a few levels of its colour
    near = ImageChops.difference(drawn, PILImage.new("RGB", drawn.size, "#A02060")).convert("L")
    logo = near.point(lambda level: 255 if level <= 8 else 0)
    left, top, right, bottom = cast(tuple[int, int, int, int], logo.getbbox())
    assert (right - left) / (bottom - top) == pytest.approx(4, rel=0.05), "the logo keeps its picture's shape"
    pixels_per_point = drawn.size[0] / SLIDE[0]
    tall = tb.Brand.load(folder).space("logo", "slide") * MM * pixels_per_point
    assert bottom - top == pytest.approx(tall, abs=2), "the logo is as tall as the kit says"
    for suffix in ("pptx", "html", "pdf"):
        assert deck.save(tmp_path / f"r.{suffix}") == []
    assert f"image/{kind}" in (tmp_path / "r.html").read_text(encoding="utf-8")
    with zipfile.ZipFile(tmp_path / "r.pptx") as package:
        drawn_sizes = {
            PILImage.open(io.BytesIO(package.read(name))).size
            for name in package.namelist()
            if name.startswith("ppt/media/") and name.endswith(".png")
        }
    assert (160, 40) in drawn_sizes, "PowerPoint's fallback picture of the logo keeps its own pixels"
    # the art's box (a twentieth of the slide each way) is wider than the square: cut to its shape in the picture,
    # which keeps its own pixels, all 40 across
    tall = 40 * SLIDE[1] / SLIDE[0]
    assert any(wide == 40 and abs(high - tall) <= 1 for wide, high in drawn_sizes), drawn_sizes


@pytest.mark.parametrize("where", ["art.slide", "art.page"])
def test_art_bleeds_off_the_edge_cut_at_it(where, light_only_kit, tmp_path):
    # a square past the top-left corner: a fifth of the page beyond each edge, a fifth on it
    more = (
        f'\n[page]\ntitle = "plain"\n\n[[{where}]]\nshape = "rect"\ncolor = "#F0DCDC"\nbox = [-0.2, -0.2, 0.4, 0.4]\n'
    )
    brand = a_kit(light_only_kit, tmp_path / "kit", {}, more)
    document: tb.Deck | tb.Report
    if where == "art.slide":
        document = deck = tb.Deck("Bleed", brand=brand)
        deck.slide("A mark past the corner")
    else:
        document = report = tb.Report("Bleed", brand=brand, plain=False)  # a plain report draws no page art
        report.add("Some words.")
    assert document.save(tmp_path / "b.png") == []
    with PILImage.open(tmp_path / "b-1.png") as page:
        drawn = page.convert("RGB")
        art = (0xF0, 0xDC, 0xDC)
        width = drawn.size[0]
        # along the top edge, in the margin: the art from the corner to a fifth of the width, then the page
        assert drawn.getpixel((1, 1)) == art, "drawn to the corner"
        assert drawn.getpixel((round(width * 0.19), 1)) == art, "a fifth of the page on it"
        assert drawn.getpixel((round(width * 0.21), 1)) != art, "cut at a fifth"


def test_the_kits_art_is_under_every_slide_but_those_whose_layout_opts_out(light_only_kit, tmp_path, strength):
    plain = 'format = 1\ndescription = "A title, nothing behind."\nkit-art = false\ngrid = ["title"]\n[areas.title]\n'
    more = '\n[[art.slide]]\nasset = "marks/arc.svg"\nbox = [0, 0, 0.05, 0.05]\n'  # in the top-left margin
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"plain": plain}, more, **MARK))
    deck = tb.Deck("Behind", author="A. Author", date="May 2026", brand=brand)
    photo = a_photo(tmp_path)
    for name, layout in brand.layouts.items():
        content: dict[str, Any] = {
            area: photo if part.takes == "image" else tb.metric("12", "things") if part.takes == "metrics" else "Words"
            for area, part in layout.areas.items()
            if part.takes in ("text", "image", "metrics")
        }
        deck.slide(f"The {name} layout", *(["Some words"] if "body" in layout.areas else []), layout=name, **content)
    assert deck.save(tmp_path / "all.svg") == []
    pages = sorted(tmp_path.glob("all-*.svg"))
    drawn = {
        name
        for name, page in zip(brand.layouts, pages, strict=True)
        if strength(page.read_text(encoding="utf-8"), "#AA0000") is not None
    }
    assert set(brand.layouts) - drawn == {"photo", "quote-photo", "plain"}


def test_the_kits_art_is_under_the_layouts_and_both_under_the_content(light_only_kit, tmp_path):
    more = '\n[[art.slide]]\nshape = "rect"\ncolor = "#AA0000"\nbox = [0, 0, 1, 0.05]\n'
    deck = tb.Deck("Order", brand=a_kit(light_only_kit, tmp_path / "kit", {"band": ART}, more))
    deck.slide("Over the band", layout="band")
    assert deck.save(tmp_path / "order.svg") == []
    svg = (tmp_path / "order-1.svg").read_text(encoding="utf-8").upper()
    glyph = '<USE XLINK:HREF="#G'  # a glyph of the title drawn
    assert svg.index("#AA0000") < svg.index("#C8D2DC") < svg.index(glyph), "the kit's art, the layout's, the title"


@pytest.mark.parametrize(
    ("opacity", "problems"),
    [pytest.param(1, 1, id="whole: the title does not read on it"), pytest.param(0.1, 0, id="faint: it reads")],
)
def test_text_over_the_kits_art_is_checked_on_the_art_at_its_opacity(opacity, problems, light_only_kit, tmp_path):
    more = f'\n[[art.slide]]\nshape = "rect"\ncolor = "text"\nbox = [0, 0, 1, 1]\nopacity = {opacity}\n'
    deck = tb.Deck("Faint", brand=a_kit(light_only_kit, tmp_path / "kit", {}, more))
    deck.slide("Over the kit's art")
    found = deck.lint()
    assert len(found) == problems
    assert all("on art.slide[0]" in problem.why for problem in found)


RULES = """\
format = 1
description = "Two words, each under a rule."
grid = ["a b"]
number = false

[areas.a]
takes = "text"
rule = "#0000AA"
rule-length = 0.25

[areas.b]
takes = "text"
rule = "#00AA00"
"""


BAND = """\
format = 1
description = "Text beside a filled band in a row as tall as its content, the body under them."
grid = ["side band", "body body"]
rows = ["auto", 1]

[areas.body]

[areas.side]
takes = "text"

[areas.band]
takes = "text"
fill = "#00AA00"
"""


def test_a_filled_area_in_a_content_tall_row_fills_the_rows_height(light_only_kit, tmp_path, spot):
    deck = tb.Deck("Band", brand=a_kit(light_only_kit, tmp_path / "kit", {"band": BAND}))
    side = "\\\n".join(f"Line {n}" for n in range(1, 7))
    deck.slide("Band", "The body.", layout="band", side=side, band="Short.")
    assert deck.save(tmp_path / "band.svg") == []
    assert deck.save(tmp_path / "band.pdf") == []
    root = ElementTree.fromstring((tmp_path / "band-1.svg").read_text(encoding="utf-8"))  # noqa: S314  (our own output)
    (height,) = [
        float(re.fullmatch(r"M 0 0v ([\d.]+)h [\d.]+v -[\d.]+Z ?", path.get("d", ""))[1])  # type: ignore[index]  # a box
        for path in root.iter(f"{SVG}path")
        if path.get("fill", "").upper() == "#00AA00"
    ]
    lines = spot(tmp_path / "band.pdf", "Line 6")[1] - spot(tmp_path / "band.pdf", "Line 1")[1]
    assert height > lines, "the band reaches as far down as the text beside it"


def test_a_rule_is_its_share_of_its_areas_width(light_only_kit, tmp_path):
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"rules": RULES}, "\n[slide]\nrule-length = 0.5\n"))
    deck = tb.Deck("Rules", brand=brand)
    deck.slide("Rules", layout="rules", a="Alpha", b="Bravo")
    assert deck.save(tmp_path / "rules.svg") == []
    margin, gap = brand.space("margin", "slide") * MM, brand.space("gap", "slide") * MM
    column = (SLIDE[0] - 2 * margin - gap) / 2  # two equal columns
    root = ElementTree.fromstring((tmp_path / "rules-1.svg").read_text(encoding="utf-8"))  # noqa: S314  (our own output)
    lengths = {
        stroke: float(re.fullmatch(r"M 0 0h ([\d.]+)", path.get("d", ""))[1])  # type: ignore[index]  # a hairline
        for path in root.iter(f"{SVG}path")
        if (stroke := path.get("stroke", "").upper()) in ("#0000AA", "#00AA00")
    }
    assert lengths == pytest.approx({"#0000AA": column * 0.25, "#00AA00": column * 0.5}, abs=0.01)


LEVEL = """\
format = 1
description = "Words beside numbers, both at the top of one row, in one voice."
grid = ["words numbers"]

[areas.words]
takes = "text"
size = "title"
font = "heading"

[areas.numbers]
takes = "metrics"
size = "title"
font = "heading"
"""


def test_a_metric_value_starts_level_with_words_set_beside_it(light_only_kit, tmp_path, spot):
    deck = tb.Deck("Level", brand=a_kit(light_only_kit, tmp_path / "kit", {"level": LEVEL}))
    deck.slide("Level", layout="level", words="Ships", numbers=tb.metric("42", "berths"))
    assert deck.save(tmp_path / "level.pdf") == []
    words, value = (spot(tmp_path / "level.pdf", text)[1] for text in ("Ships", "42"))
    assert value == pytest.approx(words, abs=0.5), "two areas set at the top of one row start on one line"


BACKED = """\
format = 1
description = "A title, the body under it, a coloured band of the layout's own behind {where}."
grid = ["title", "body"]
rows = ["auto", 1]
number = false

[areas.title]

[areas.body]

[[art]]
shape = "rect"
color = "text"
box = {box}
opacity = {opacity}
"""
TOP, WHOLE = "[0, 0, 1, 0.1]", "[0, 0, 1, 1]"
UNDER_THE_BODY = {
    "a band behind the body": (WHOLE, 0.8, "", 1),
    "a band the kit lets lie under content": (WHOLE, 0.04, "[art]\nunder-content = 0.05\n", 0),
    "a band behind the title only": (TOP, 0.8, "", 0),
}


@pytest.mark.parametrize(("box", "opacity", "more", "problems"), UNDER_THE_BODY.values(), ids=UNDER_THE_BODY.keys())
def test_a_layouts_own_art_under_the_slides_body_is_a_problem_unless_the_kit_allows_it(
    box, opacity, more, problems, light_only_kit, tmp_path
):
    layout = BACKED.format(where="the body", box=box, opacity=opacity)
    deck = tb.Deck("Backed", brand=a_kit(light_only_kit, tmp_path / "kit", {"backed": layout}, more))
    deck.slide("Counts", tb.table([{"Bird": "Wren", "Count": 4}]), layout="backed")
    found = [problem for problem in deck.lint() if problem.what == "layout art lies under the body"]
    assert [problem.where for problem in found] == ["slide 1 'Counts', area body"] * problems
    for problem in found:
        assert "art[0]" in problem.why
        assert "layout 'backed'" in problem.why


# --- page layouts: text placed anywhere on a report's pages -----------------------------------------------------------

MEMO = """\
format = 1
medium = "page"
description = "A memo: who it is for in a box at the top, the text under it."
next = "memo-next"

[areas.routing]
takes = "text"
box = [20, 20, 80, 30]

[areas.stamp]
takes = "report"
show = ["date"]
box = [-60, 20, 40, 8]
align = "top-right"

[areas.body]
takes = "flow"
box = [20, 60, -20, -20]
"""
MEMO_NEXT = """\
format = 1
medium = "page"
description = "A memo's later pages: the page number at the top."

[areas.number]
takes = "report"
show = ["page"]
box = [-40, 10, 20, 6]
align = "top-right"

[areas.body]
takes = "flow"
box = [20, 30, -20, -20]
"""


def a_memo_kit(light_only_kit, folder: Path, memo: str = MEMO) -> Path:
    """A made-up kit with the memo page layouts: `memo` (a variant of `MEMO`) and `MEMO_NEXT`."""
    return a_kit(light_only_kit, folder, {"memo": memo, "memo-next": MEMO_NEXT})


def a_backed_memo(box: str, opacity: float) -> str:
    """`MEMO` with a rectangle of the text colour at `box` (millimetres) behind it, at `opacity`."""
    piece = f'\n[[art]]\nshape = "rect"\ncolor = "text"\nbox = {box}\nopacity = {opacity}\n'
    return MEMO + piece


UNDER_THE_FLOW = {
    "a faint band under the flow": ("[0, 50, 210, 240]", 0.1, ""),
    "a strong band beside the flow, in the foot margin": ("[0, 280, 210, 17]", 0.8, ""),
    "a strong band under the flow": ("[0, 50, 210, 240]", 0.8, r"art\[0\] text at 0\.8 under the flow leaves"),
}


@pytest.mark.parametrize(("box", "opacity", "refused"), UNDER_THE_FLOW.values(), ids=UNDER_THE_FLOW.keys())
def test_a_page_layouts_art_under_its_flow_is_a_ground_the_kits_styles_must_hold_on(
    box, opacity, refused, light_only_kit, tmp_path
):
    folder = a_memo_kit(light_only_kit, tmp_path / "kit", a_backed_memo(box, opacity))
    if refused:
        with pytest.raises(tb.BrandError, match=refused):
            tb.Brand.load(folder)
    else:
        tb.Brand.load(folder)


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


def test_a_page_layout_opens_with_the_title_block_and_sets_lines_in_its_margins(light_only_kit, tmp_path):
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"notice": NOTICE}))
    assert areas_of(brand.pages["notice"]) == [
        "notice: A report that says on every page that it is confidential.",
        "  body: what the report adds, page after page",
        "  notice: text (Markdown), optional, in the bottom margin",
        "  page: the report's page (the report fills it), in the bottom margin",
        "  (a report's page layout; the pages after the first: notice)",
    ]
    assert {"report-plain", "report-band", "report-cover", "report-quiet", "report-full"} <= set(brand.pages)


def test_a_page_layout_loads_apart_from_the_slides_and_lists_its_areas(light_only_kit, tmp_path):
    brand = tb.Brand.load(a_memo_kit(light_only_kit, tmp_path / "kit"))
    assert areas_of(brand.pages["memo"]) == [
        "memo: A memo: who it is for in a box at the top, the text under it.",
        "  routing: text (Markdown)",
        "  stamp: the report's date (the report fills it)",
        "  body: what the report adds, page after page",
        "  (a report's page layout; the pages after the first: memo-next)",
    ]
    assert {"letter", "letter-next"} <= set(brand.pages), "tabard's own come too"
    assert {"memo", "letter"}.isdisjoint(brand.layouts), "a deck never offers a page layout"


STILL = MEMO.replace('next = "memo-next"\n', "").replace('takes = "flow"', 'takes = "text"')
"""The memo as a document's page: no flow, so no later pages."""

PAGE_BAD = {
    "one flow at most": (
        MEMO.replace("[areas.routing]", '[areas.more]\ntakes = "flow"\nbox = [20, 100, -20, 20]\n\n[areas.routing]'),
        'areas: a page layout has at most one area that takes = "flow", .*not 2 \\(more, body\\)',
    ),
    "a page without a flow has no later pages": (
        MEMO.replace('takes = "flow"', 'takes = "text"'),
        "next: the pages a report's flow runs onto, so a page layout without a flow has none",
    ),
    "a report's page runs on the report's paper": (
        MEMO.replace('next = "memo-next"', 'next = "memo-next"\npaper = "a5"'),
        "paper: a document's page; a report runs on the kit's paper or the format it is given, so a page layout with a "
        "flow has none",
    ),
    "a report's page is the paper": (
        MEMO.replace('next = "memo-next"', 'next = "memo-next"\nbackground = "primary"'),
        "background: a document's page; a report's content is set on the paper, so a page layout with a flow has none",
    ),
    "a document's page is drawn for a format": (
        STILL.replace("[areas.routing]", 'paper = "a44"\n\n[areas.routing]'),
        r"paper 'a44' is not one of .*did you mean 'a4'",
    ),
    "a document's page has no margin's line": (
        STILL.replace("box = [20, 20, 80, 30]", 'edge = "top"'),
        r"areas\.routing\.edge: an edge's line is in a flow's margin; give the area a box, or for a report's pages "
        r'give the layout an area that takes = "flow"',
    ),
    "a document's page's ground is a role or a colour": (
        STILL.replace("[areas.routing]", 'background = "primry"\n\n[areas.routing]'),
        r"background 'primry' is not one of .*did you mean 'primary'",
    ),
    "a document's text reads on its ground": (
        STILL.replace("[areas.routing]", 'background = "primary"\n\n[areas.routing]'),
        r"areas\.routing\.color #[0-9A-F]{6} on background #7B2D8E has contrast [0-9.]+:1 in the light mode",
    ),
    "a box is four lengths": (MEMO.replace("box = [20, 20, 80, 30]", "box = [20, 20]"), r"areas\.routing\.box must be"),
    "a page area's key": (
        MEMO.replace("box = [20, 20, 80, 30]", 'box = [20, 20, 80, 30]\ncrop = "circle"'),
        r"areas\.routing key 'crop'",
    ),
    "a fact the report has": (
        MEMO.replace('show = ["date"]', 'show = ["dat"]'),
        r"areas\.stamp\.show\[0\] 'dat' is not one of .*'date'",
    ),
    "the next layout exists": (
        MEMO.replace('next = "memo-next"', 'next = "memo-nxt"'),
        r"next 'memo-nxt' is not one of .*'memo-next'",
    ),
    "an area on the paper": (
        MEMO.replace("box = [20, 20, 80, 30]", "box = [150, 20, 80, 30]"),
        r"areas\.routing\.box \[150\.0, 20\.0, 80\.0, 30\.0\] runs off the paper \(210 by 297 mm\)",
    ),
    "a flow Word can keep": (
        MEMO.replace("box = [20, 60, -20, -20]", "box = [30, 60, -20, -20]"),
        r"the flow \[30\.0, 60\.0, 160\.0, 217\.0\] of 'memo' and that of 'memo-next'.* must share their left, width",
    ),
    "a box or an edge, not both": (
        MEMO.replace('align = "top-right"', 'align = "top-right"\nedge = "top"'),
        r"areas\.stamp takes a box or an edge, not both",
    ),
    "an area other than the flow has a place": (
        MEMO.replace("box = [20, 20, 80, 30]\n", ""),
        r"areas\.routing needs a box, \[left, top, width, height\] in millimetres, or an edge \(top, bottom\) to sit "
        r"in the running line in that margin(?!, not both)",
    ),
    "a logo has a place too": (
        MEMO.replace("[areas.routing]", '[areas.mark]\ntakes = "logo"\n\n[areas.routing]'),
        r"areas\.mark needs a box, \[left, top, width, height\] in millimetres, or an edge \(top, bottom\)",
    ),
    "an edge is the top or the bottom": (
        MEMO.replace("box = [20, 20, 80, 30]", 'edge = "side"'),
        r"areas\.routing\.edge 'side' is not one of .*'top'",
    ),
    "an area at an edge sits at its start, its middle or its end": (
        MEMO.replace("box = [-60, 20, 40, 8]", 'edge = "top"'),
        r"areas\.stamp\.align 'top-right' is not one of .*'center'",
    ),
    "a title block is plain, band or cover": (
        MEMO.replace('next = "memo-next"', 'next = "memo-next"\ntitle = "banner"'),
        r"title 'banner' is not one of .*'band'",
    ),
    "a weight is a font weight": (
        MEMO.replace('align = "top-right"', 'align = "top-right"\nweight = 1000'),
        r"areas\.stamp\.weight 1000 must be a font weight",
    ),
    "a size is a type element or points": (
        MEMO.replace("box = [20, 20, 80, 30]", 'box = [20, 20, 80, 30]\nsize = "huge"'),
        r"areas\.routing\.size 'huge' is not one of .*\(or a size in points, such as 12\)",
    ),
    "a size in points is above 0": (
        MEMO.replace("box = [20, 20, 80, 30]", "box = [20, 20, 80, 30]\nsize = 0"),
        r"areas\.routing\.size 0 must be a size in points, above 0",
    ),
    "a size in points is at least the kit's minimum": (
        MEMO.replace("box = [20, 20, 80, 30]", "box = [20, 20, 80, 30]\nsize = 3.5"),
        r"areas\.routing\.size 3\.5 pt is below the kit's minimum for a page, [0-9.]+ pt \(\[type\.page\] minimum\)",
    ),
    "a named logo is the kit's": (
        MEMO + '\n[areas.mark]\ntakes = "logo"\nlogo = "stacked"\nbox = [20, 5, 30, 10]\n',
        r"areas\.mark\.logo names logo 'stacked', but the kit has no \[logos\]",
    ),
    "art on a page is boxed in millimetres": (
        MEMO + '\n[[art]]\nshape = "rect"\ncolor = "sunken"\nbox = [0, 0, 0, 5]\n',
        r"art\[0\]\.box \[0, 0, 0, 5\]: its width and height cannot be 0",
    ),
    "art on a page has a part on the paper": (
        MEMO + '\n[[art]]\nshape = "rect"\ncolor = "sunken"\nbox = [215, 0, 10, 5]\n',
        r"art\[0\]\.box \[215\.0, 0\.0, 10\.0, 5\.0\] lies wholly off the paper \(210 by 297 mm\)",
    ),
    "art on a page in shares, from before millimetres, names its box in mm": (
        MEMO + '\n[[art]]\nshape = "rect"\ncolor = "sunken"\nbox = [0.0952, 0.0673, 0.5238, 0.0741]\n',
        # A4, 210 by 297 mm: 0.0952 x 210, 0.0673 x 297, 0.5238 x 210, 0.0741 x 297, to a hundredth
        r"art\[0\]\.box \[0\.0952, 0\.0673, 0\.5238, 0\.0741\] reads as shares of the paper, but a page layout's art "
        r"is boxed in millimetres, as its areas are: on its paper \(210 by 297 mm\) write box = \[19\.99, 19\.99, 110, "
        r"22\.01\]$",
    ),
    "art in shares past the left and top edge starts at them in mm": (
        MEMO + '\n[[art]]\nshape = "rect"\ncolor = "sunken"\nbox = [-0.05, -0.05, 0.3, 1.1]\n',
        # -10.5 and -14.85 mm past the edges, 63 by 326.7 mm: from the edges, 52.5 by 311.85
        r"art\[0\]\.box \[-0\.05, -0\.05, 0\.3, 1\.1\] reads as shares of the paper, .* write box = \[0, 0, 52\.5, "
        r"311\.85\] \(from the edge it reached past: art at an edge runs into a bleed\)$",
    ),
}


@pytest.mark.parametrize(("memo", "problem"), PAGE_BAD.values(), ids=PAGE_BAD.keys())
def test_a_page_layout_that_breaks_a_rule_fails_at_load_naming_its_file_and_key(
    memo, problem, light_only_kit, tmp_path
):
    folder = a_memo_kit(light_only_kit, tmp_path / "kit", memo)
    with pytest.raises(tb.BrandError, match=rf"{re.escape(str(folder / FOLDER / 'memo.toml'))}: {problem}"):
        tb.Brand.load(folder)


CROWDED = {
    "an area keeps the page's gap from the flow": (
        MEMO.replace("box = [20, 20, 80, 30]", "box = [20, 20, 80, 38]"),
        r"areas\.routing\.box \[20\.0, 20\.0, 80\.0, 38\.0\] comes within 4 mm \(\[space\.page\] gap\) of the flow",
    ),
    "an area above the flow says where the flow would start clear of it": (
        MEMO.replace("box = [20, 20, 80, 30]", "box = [20, 20, 80, 38]"),
        # its foot 58 mm down, the gap 4: the flow from 62 mm, its left, right and foot as they were (A4, 210 by 297)
        r"areas\.routing\.box .* or start the flow under it: areas\.body\.box = \[20, 62, -20, -20\]",
    ),
    "the layout's own art beside the flow keeps the gap": (
        MEMO.replace(
            "[areas.routing]",
            '[[art]]\nshape = "rect"\ncolor = "border"\nbox = [20, 279, 170, 0.3]\n\n[areas.routing]',
        ),
        r"art\[0\]\.box \[20\.0, 279\.0, 170\.0, 0\.3\] comes within 4 mm \(\[space\.page\] gap\) of the flow",
    ),
}


@pytest.mark.parametrize(("memo", "problem"), CROWDED.values(), ids=CROWDED.keys())
def test_a_page_layout_crowding_its_flow_fails_when_a_report_takes_it(memo, problem, light_only_kit, tmp_path):
    folder = a_memo_kit(light_only_kit, tmp_path / "kit", memo)
    brand = tb.Brand.load(folder)  # a layout is checked against the kit's gap when a report takes it
    with pytest.raises(tb.BrandError, match=rf"{re.escape(str(folder / FOLDER / 'memo.toml'))}: {problem}"):
        tb.Report("Memo", brand=brand, layout="memo")


def test_a_kit_with_a_wide_gap_loads_and_only_a_layout_it_crowds_refuses(light_only_kit, tmp_path):
    brand = tb.Brand.load(light_only_kit(tmp_path / "kit", "\n[space.page]\ngap = 8\n"))
    report = tb.Report("Ships", brand=brand)
    report.add("Words.")
    assert report.lint() == []
    with pytest.raises(tb.BrandError, match=r"letter\.toml: areas\.subject\.box .* comes within 8 mm"):
        tb.Report("Berth fees", brand=brand, layout="letter")


def test_each_area_lands_at_its_box_and_the_text_runs_on_in_the_next_layout(light_only_kit, tmp_path, spot, pdf_text):
    report = tb.Report(
        "Memo", date="4 December 2026", brand=a_memo_kit(light_only_kit, tmp_path / "kit"), layout="memo"
    )
    report.place(routing="To: the harbour board")
    report.add("Opening words.", "More words of the memo. " * 600)
    assert report.save(tmp_path / "memo.pdf") == []
    found = {words: spot(tmp_path / "memo.pdf", words) for words in ("To: the harbour", "4 December", "Opening")}
    (routing_x, routing_y), (stamp_x, stamp_y), (body_x, body_y) = found.values()
    assert routing_x == pytest.approx(20 * MM, abs=0.5)
    assert 20 * MM < routing_y < 28 * MM, "its first baseline a line under its box's top"
    assert (stamp_x > 105 * MM, 20 * MM < stamp_y < 28 * MM) == (True, True), "the date at the right of its box"
    assert body_x == pytest.approx(20 * MM, abs=0.5)
    assert 60 * MM < body_y < 68 * MM, "the first page's text starts at its flow's top"
    pages = pdf_text(tmp_path / "memo.pdf", pages=True)
    assert ("To: the harbour board" in pages[0], "To: the harbour board" in pages[1]) == (True, False)
    assert re.match(r"2 ", pages[1]), "a later page shows its number, first, at the top"
    later = spot(tmp_path / "memo.pdf", "More words", page=1)
    assert 30 * MM < later[1] < 38 * MM, "a later page's text starts at its own flow's top"


def test_content_too_tall_for_its_area_is_a_problem_naming_page_and_area(light_only_kit, tmp_path):
    report = tb.Report(
        "Memo", date="4 December 2026", brand=a_memo_kit(light_only_kit, tmp_path / "kit"), layout="memo"
    )
    report.place(routing="\\\n".join(f"Line {n}" for n in range(1, 13)))
    report.add("Words.")
    [problem] = report.lint()
    assert ("overflows its area" in str(problem), "page 1, area 'routing'" in str(problem)) == (True, True)


PLACING = {
    "a page layout the brand has": (
        lambda report: tb.Report("x", layout="lettre"),
        tb.InvalidError,
        "layout 'lettre' is not one of .*did you mean 'letter'",
    ),
    "an area the layout has": (
        lambda report: report.place(adress="Ms A Reed"),
        tb.InvalidError,
        "layout 'letter' area 'adress' is not one of .*did you mean 'address'",
    ),
    "a text area takes text": (
        lambda report: report.place(address=3),
        TypeError,
        "area 'address' of layout 'letter' takes Markdown text, not int",
    ),
    "a report fact is the report's": (
        lambda report: report.place(subject="Other"),
        tb.InvalidError,
        "area 'subject' is not one of",
    ),
    "an area it needs": (lambda report: report.lint(), tb.InvalidError, "layout 'letter' needs area 'address'"),
    "the brand's own pages have no area to fill": (
        lambda report: tb.Report("x").place(address="A"),
        tb.InvalidError,
        r"layout 'report-cover' has no area to fill",
    ),
}


@pytest.mark.parametrize(("call", "error", "message"), PLACING.values(), ids=PLACING.keys())
def test_a_placing_mistake_raises_at_once_naming_what_is_allowed(call, error, message):
    with pytest.raises(error, match=message):
        call(tb.Report("Berth fees", date="4 December 2026", layout="letter"))


def test_a_later_pages_area_shows_its_first_lines(tmp_path, pdf_text):
    report = tb.Report("Berth fees", date="4 December 2026", layout="letter")
    report.place(address="Ms A Reed  \nHarbour Ltd  \n12 Dock Road")
    report.add("Words of the letter. " * 900)
    assert report.save(tmp_path / "r.pdf") == []
    pages = pdf_text(tmp_path / "r.pdf", pages=True)
    assert ("Ms A Reed" in pages[1], "Harbour Ltd" in pages[1]) == (True, False), "the address's first line only"


def test_a_page_layouts_logo_and_art_may_be_raster_pictures_in_every_format(light_only_kit, tmp_path):
    memo = MEMO + '\n[areas.logo]\ntakes = "logo"\nbox = [-60, 30, 40, 10]\n'
    memo += '\n[[art]]\nasset = "marks/band.png"\nbox = [0, 0, 210, 6]\n'
    folder = a_kit(light_only_kit, tmp_path / "kit", {"memo": memo, "memo-next": MEMO_NEXT})
    with (folder / "tabard.toml").open("a", encoding="utf-8") as kit:
        kit.write('\n[logos]\nmark = "logos/mark.png"\n')
    for name in ("logos/mark.png", "marks/band.png"):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(a_png())
    report = tb.Report("Memo", date="4 December 2026", brand=folder, layout="memo")
    report.place(routing="To: the board")
    report.add("Words.")
    for suffix in (".pdf", ".html", ".docx"):
        assert report.save(tmp_path / f"memo{suffix}") == [], suffix


@pytest.mark.parametrize(("paper", "height"), [("a4", 297), ("us-letter", 279.4)])
def test_the_letters_foot_follows_the_papers_edge(paper, height, tmp_path, spot):
    # one file for both papers: the sender's details 26 mm above the paper's foot
    brand = tb.Brand.load().replace({"page": {"paper": paper}})
    report = tb.Report("Berth fees", date="4 December 2026", layout="letter", brand=brand)
    report.place(address="Ms A Reed", company="Fernhill Harbour Office Ltd")
    report.add("Words.")
    assert report.save(tmp_path / "r.pdf") == []
    baseline = spot(tmp_path / "r.pdf", "Fernhill Harbour")[1]
    assert (height - 26) * MM < baseline < (height - 26 + 6) * MM, "a line under its box's top, 26 mm above the foot"


def a_png() -> bytes:
    """A PNG of 4 by 2 pixels, one colour."""
    picture = io.BytesIO()
    PILImage.new("RGB", (4, 2), (0, 90, 170)).save(picture, format="PNG")
    return picture.getvalue()


@pytest.mark.parametrize("plain", [True, False])
@pytest.mark.parametrize("theme", ["tabard", "larchmere", "altmatt", "moraine", "sunmoth"])
def test_the_letter_reads_in_every_theme_and_every_format(theme, plain, tmp_path):
    report = tb.Report("Berth fees for 2027", date="4 December 2026", layout="letter", brand=theme, plain=plain)
    report.place(
        sender="**Fernhill Harbour Office**  \n4 Quay Street",
        address="Ms A Reed  \nHarbour Ltd  \n12 Dock Road",
        company="Fernhill Harbour Office Ltd",
    )
    report.add("Dear Ms Reed,", "Thank you for your letter.", "Yours sincerely,\\\n\\\n\\\nAna Berg")
    for suffix in (".pdf", ".html", ".docx"):
        assert report.save(tmp_path / f"letter{suffix}") == [], suffix


def test_a_report_sets_what_its_layout_puts_in_the_margins_on_every_page(light_only_kit, tmp_path, spot, pdf_text):
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"notice": NOTICE}))
    report = tb.Report("Ships", subtitle="A quarter", brand=brand, layout="notice")
    report.add("Words of the report. " * 900)
    assert report.save(tmp_path / "r.pdf") == []
    pages = pdf_text(tmp_path / "r.pdf", pages=True)
    assert len(pages) > 1
    assert pages[0].startswith("Ships A quarter"), "the title block opens the first page"
    margin = brand.space("margin", "page")
    for number, page in enumerate(pages):
        x, y = spot(tmp_path / "r.pdf", "Confidential", page=number)
        assert x == pytest.approx(margin * MM, abs=0.5), "at the start of the line"
        assert y > (297 - margin) * MM, "in the bottom margin of A4 (297 mm tall), under the text"
        assert page.split()[-1] == str(number + 1), "the page's number at the end of the line"
    assert report.save(tmp_path / "r.html") == []
    page = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert page.index("Confidential") > page.index("</main>"), "the first page's foot after the text"


def test_a_kit_gives_every_report_a_footer_by_its_own_later_pages(light_only_kit, tmp_path, pdf_text):
    quiet = NOTICE.replace('title = "plain"\n', "")
    report = tb.Report("Ships", brand=a_kit(light_only_kit, tmp_path / "kit", {"report-quiet": quiet}))
    report.add("Words of the report. " * 900)
    assert report.save(tmp_path / "r.pdf") == []
    pages = pdf_text(tmp_path / "r.pdf", pages=True)
    assert ["Confidential" in page for page in pages[:2]] == [False, True], "from the second page, as running text"


def test_a_kits_own_report_pages_keep_one_set_of_margins(light_only_kit, tmp_path):
    quiet = NOTICE.replace('title = "plain"\n', "").replace(
        'takes = "flow"\n', 'takes = "flow"\nbox = [30, 30, -30, -30]\n'
    )
    with pytest.raises(
        tb.BrandError, match=r"\[page\] title 'cover' and running 'quiet': the flow .* of 'report-cover'"
    ):
        tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"report-quiet": quiet}))


def test_a_fact_the_report_does_not_give_leaves_its_area_empty(tmp_path, pdf_text):
    report = tb.Report("Berth fees", layout="letter")  # no date: the letter's date area shows nothing
    report.place(address="Ms A Reed")
    report.add("Words.")
    assert report.save(tmp_path / "r.pdf") == []
    assert "1" not in pdf_text(tmp_path / "r.pdf").split(), "no page number where the date goes"


LOGO = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="60" height="12">'
    '<text x="0" y="10" font-family="Lexend" font-size="10">Fernmark</text></svg>'
)


@pytest.mark.parametrize(("layout", "shown"), [("notice", True), ("memo", False)], ids=["kit margins", "own box"])
def test_the_kits_corner_logo_is_on_a_layout_in_its_margins_only(layout, shown, light_only_kit, tmp_path, pdf_text):
    folder = a_kit(
        light_only_kit,
        tmp_path / "kit",
        {"notice": NOTICE, "memo": MEMO, "memo-next": MEMO_NEXT},
        '\n[logos]\nmark = { on-light = "logos/mark.svg" }\n\n[page]\ntitle = "plain"\nlogo = "top-right"\n',
        **{"logos/mark.svg": LOGO},
    )
    report = tb.Report("Logos", date="4 December 2026", brand=folder, layout=layout)
    if layout == "memo":
        report.place(routing="To: the board")
    report.add("Words.")
    assert report.save(tmp_path / "r.pdf") == []
    assert ("Fernmark" in pdf_text(tmp_path / "r.pdf")) == shown, "a layout with a box for its flow places its own"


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
"""A kit's own later pages with its logo in the footer's line (`LOGO`, as `[logos] mark`)."""
MARK_LOGO = '\n[logos]\nmark = { on-light = "logos/mark.svg" }\n'


def test_a_logo_area_takes_a_place_in_a_margins_line(light_only_kit, tmp_path):
    folder = a_kit(light_only_kit, tmp_path / "kit", {"report-quiet": FOOTER}, MARK_LOGO, **{"logos/mark.svg": LOGO})
    brand = tb.Brand.load(folder)
    assert (
        "  mark: the kit's logo 'mark', in its variant for the ground under it (filled for you), in the bottom margin"
        in areas_of(brand.pages["report-quiet"])
    )


@pytest.mark.parametrize(
    ("align", "page", "left"),
    [
        pytest.param("left", "right", lambda margin, wide: margin, id="at the start of the line"),
        pytest.param("center", "right", lambda margin, wide: (210 - wide) / 2, id="in its middle"),
        pytest.param("right", "left", lambda margin, wide: 210 - margin - wide, id="at its end"),
    ],
)
def test_a_kits_logo_sits_in_the_footer_of_every_page_from_the_second(
    align, page, left, light_only_kit, tmp_path, spot, pdf_text
):
    layout = FOOTER.replace('"page"]\nedge = "bottom"\nalign = "right"', f'"page"]\nedge = "bottom"\nalign = "{page}"')
    layout = layout.replace('"mark"\nedge = "bottom"\nalign = "left"', f'"mark"\nedge = "bottom"\nalign = "{align}"')
    folder = a_kit(light_only_kit, tmp_path / "kit", {"report-quiet": layout}, MARK_LOGO, **{"logos/mark.svg": LOGO})
    brand = tb.Brand.load(folder)
    report = tb.Report("Ships", brand=brand)
    report.add("Words of the report. " * 900)
    assert report.save(tmp_path / "r.pdf") == []
    pages = pdf_text(tmp_path / "r.pdf", pages=True)
    assert len(pages) > 2
    assert ["Fernmark" in text for text in pages] == [False] + [True] * (len(pages) - 1), "from the second page"
    margin, tall = brand.space("margin", "page"), brand.space("logo", "page")
    wide = tall * 60 / 12  # LOGO is 60 by 12, drawn the kit's logo height tall; its text starts at its left
    for number in range(1, len(pages)):
        x, y = spot(tmp_path / "r.pdf", "F", page=number)  # an SVG's text reads a glyph at a time: its first
        assert x == pytest.approx(left(margin, wide) * MM, abs=0.5)
        assert y > (297 - margin) * MM, "in the bottom margin of A4 (297 mm tall), under the text"


CENTRED = """\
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
align = "center"
"""


def test_text_in_the_middle_of_a_margins_line_is_centred_on_it(light_only_kit, tmp_path, spot):
    starts = {}
    for align in ("center", "right"):
        layout = CENTRED.replace('align = "center"', f'align = "{align}"')
        report = tb.Report("Ships", brand=a_kit(light_only_kit, tmp_path / align, {"notice": layout}), layout="notice")
        report.add("Words.")
        assert report.save(tmp_path / f"{align}.pdf") == []
        starts[align] = spot(tmp_path / f"{align}.pdf", "Confidential")[0]
    margin = tb.Brand.load(tmp_path / "right").space("margin", "page")
    wide = (210 - margin) * MM - starts["right"]  # set at the end, it ends at the right margin
    assert starts["center"] == pytest.approx((210 * MM - wide) / 2, abs=0.5)


@pytest.mark.parametrize(
    ("edge", "tag", "mark", "later"),
    [
        pytest.param("bottom", "footer", "</main>", True, id="the page's footer, after the text"),
        pytest.param("top", "div", "<h1>", False, id="a row before the title block"),
    ],
)
def test_a_kits_logo_in_a_margins_line_shows_once_in_html_in_each_modes_variant(
    edge, tag, mark, later, light_only_kit, tmp_path
):
    layout = FOOTER.replace('edge = "bottom"\nalign = "left"', f'edge = "{edge}"\nalign = "left"')
    variants = '\n[logos]\nmark = { on-light = "logos/light.svg", on-dark = "logos/dark.svg" }\n'
    files = {"logos/light.svg": LOGO, "logos/dark.svg": LOGO.replace("Fernmark", "Nightmark")}
    dark = '\n[colors.dark]\nprimary = "#C9A2DA"\n'
    kit = a_kit(light_only_kit, tmp_path / "kit", {"report-quiet": layout}, dark + variants, **files)
    report = tb.Report("Ships", brand=kit)
    report.add("Words of the report.")
    assert report.save(tmp_path / "r.html") == []
    page = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert page.count('class="running') == 1, "once, from whichever page has it"
    # the row, up to what follows it: the title block's title, or the page's script
    row = re.search(rf'<{tag} class="running measure" data-edge="{edge}">(.*?)(?:<h1>|<script>)', page, re.DOTALL)
    assert row is not None
    assert (row.start() > page.index(mark)) == later
    shown = {
        mode: base64.b64decode(data).decode()
        for mode, data in re.findall(r'<img class="for-(\w+)"[^>]*src="data:image/svg\+xml;base64,([^"]+)"', row[1])
    }
    assert {mode: "Nightmark" in svg for mode, svg in shown.items()} == {"light": False, "dark": True}
    assert 'data-area="page"' not in row[1], "the page's number is for paper"


def test_a_report_on_its_first_page_layout_gets_the_default_later_pages(tmp_path, pdf_text):
    report = tb.Report("Ships", date="4 December 2026", layout="report-band")
    report.add("Words of the report. " * 900)
    assert report.save(tmp_path / "r.pdf") == []
    pages = pdf_text(tmp_path / "r.pdf", pages=True)
    assert pages[1].split()[-1] == "2", "the later pages are report-quiet's: the page number ends the line"


def test_a_kits_footer_text_shows_once_in_html_after_the_text(light_only_kit, tmp_path):
    quiet = NOTICE.replace('title = "plain"\n', "")
    report = tb.Report("Ships", brand=a_kit(light_only_kit, tmp_path / "kit", {"report-quiet": quiet}))
    report.add("Words of the report.")
    assert report.save(tmp_path / "r.html") == []
    page = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert page.count("Confidential") == 1
    assert page.index("Confidential") > page.index("</main>"), "a footer's line after the text"


def test_header_text_shows_before_the_title_block_in_html(light_only_kit, tmp_path):
    header = NOTICE.replace('edge = "bottom"\n\n[areas.page]', 'edge = "top"\n\n[areas.page]')
    report = tb.Report("Ships", brand=a_kit(light_only_kit, tmp_path / "kit", {"notice": header}), layout="notice")
    report.add("Words of the report.")
    assert report.save(tmp_path / "r.html") == []
    page = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert page.count("Confidential") == 1
    assert page.index("Confidential") < page.index("<h1>"), "a header's line before the title block"


def test_text_too_tall_for_its_margin_is_a_problem_naming_page_and_area(light_only_kit, tmp_path):
    report = tb.Report("Ships", brand=a_kit(light_only_kit, tmp_path / "kit", {"notice": NOTICE}), layout="notice")
    report.place(notice="\\\n".join(f"Line {n}" for n in range(1, 13)))
    report.add("Words.")
    [problem] = report.lint()
    assert ("overflows its area" in str(problem), "page 1, area 'notice'" in str(problem)) == (True, True)


@pytest.mark.parametrize("block", ["- one\n- two", "> quoted", "```\ncode\n```"], ids=["a list", "a quote", "code"])
def test_a_margins_line_refuses_a_block_naming_the_area(block, light_only_kit, tmp_path):
    report = tb.Report("Ships", brand=a_kit(light_only_kit, tmp_path / "kit", {"notice": NOTICE}), layout="notice")
    with pytest.raises(tb.InvalidError, match=r"area 'notice' of layout 'notice' sits in the bottom margin"):
        report.place(notice=block)


def test_a_margins_own_text_with_a_block_fails_when_a_report_takes_it(light_only_kit, tmp_path):
    listed = NOTICE.replace('text = "Confidential"', 'text = "- Confidential"')
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", {"notice": listed}))
    with pytest.raises(tb.BrandError, match=r"notice\.toml: areas\.notice\.text sits in the bottom margin"):
        tb.Report("Ships", brand=brand, layout="notice")


# --- a logo or text on a band: what is behind it decides the logo's variant and what text must read on ---------------

ART_BAND = """\
format = 1
medium = "page"
description = "A band across the top with the logo and a headline on it."
paper = "a5"
{page}
[[art]]
shape = "rect"
color = "{band}"
box = {box}

[areas.logo]
takes = "logo"
box = [10, 10, 60, 14]

[areas.headline]
takes = "text"
box = [10, 28, 128, 10]
color = "{text}"
"""
BAND_LOGOS = '[logos]\nmark = { on-light = "logos/light.svg", on-dark = "logos/dark.svg" }\n'


def a_band_kit(light_only_kit, folder: Path, layout: str) -> Path:
    """A made-up kit with a logo whose two variants are drawn in two colours, and the page layout `band`."""

    def logo(fill: str) -> str:
        rect = f'<rect width="40" height="20" fill="{fill}"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20">{rect}</svg>'

    files = {"logos/light.svg": logo("#101010"), "logos/dark.svg": logo("#EFEFEF")}
    return a_kit(light_only_kit, folder, {"band": layout}, BAND_LOGOS, **files)


def band(*, page: str = "", color: str = "primary", text: str = "on-primary", box: str = "[0, 0, 148, 50]") -> str:
    return ART_BAND.format(page=page, band=color, text=text, box=box)


@pytest.mark.parametrize(
    ("layout", "variant"),
    [
        pytest.param(band(), "dark", id="a dark band on a light page: the on-dark logo"),
        pytest.param(band(color="sunken", text="text"), "light", id="a light band: the on-light logo"),
        pytest.param(
            band(page='background = "primary"', color="sunken", text="text"),
            "light",
            id="a light band on a dark page: the band decides, not the page",
        ),
        pytest.param(
            band(box="[0, 0, 148, 20]", text="text"), "light", id="a band that does not hold the logo is not under it"
        ),
    ],
)
def test_a_logo_takes_the_variant_the_band_under_it_needs(layout, variant, light_only_kit, tmp_path):
    kit = a_band_kit(light_only_kit, tmp_path / "kit", layout)
    page = tb.Document("Band", brand=kit)
    page.page(layout="band", headline="Open day")
    assert page.save(tmp_path / "band.svg") == []
    drawn = {c.upper() for file in tmp_path.glob("band*.svg") for c in HEX.findall(file.read_text(encoding="utf-8"))}
    assert ("#EFEFEF" in drawn, "#101010" in drawn) == (variant == "dark", variant == "light")


def test_a_logo_on_a_filled_area_takes_the_variant_the_fill_needs(light_only_kit, tmp_path):
    layout = (
        band(color="sunken", text="text", box="[0, 0, 1, 1]").split("[[art]]")[0]
        + '[areas.ground]\ntakes = "text"\nbox = [0, 0, 148, 50]\nfill = "primary"\ncolor = "on-primary"\n'
        + 'optional = true\n\n[areas.logo]\ntakes = "logo"\nbox = [10, 10, 60, 14]\n\n'
        + '[areas.headline]\ntakes = "text"\nbox = [10, 60, 128, 10]\n'
    )
    kit = a_band_kit(light_only_kit, tmp_path / "kit", layout)
    page = tb.Document("Band", brand=kit)
    page.page(layout="band", headline="Open day", ground="Open")
    assert page.save(tmp_path / "band.svg") == []
    drawn = {c.upper() for file in tmp_path.glob("band*.svg") for c in HEX.findall(file.read_text(encoding="utf-8"))}
    assert ("#EFEFEF" in drawn, "#101010" in drawn) == (True, False)


def test_text_that_reads_on_the_band_under_it_loads_on_a_page_it_would_not_read_on(light_only_kit, tmp_path):
    tb.Brand.load(a_band_kit(light_only_kit, tmp_path / "kit", band()))  # on-primary on primary; on the paper it fails


BANDS = {
    "light text on a light band": (
        band(color="sunken"),
        r"areas\.headline\.color #\w+ on art\[0\] #\w+ has contrast [\d.]+:1 in the light mode",
    ),
    "text only half on the band is read on the page": (
        band(box="[0, 0, 148, 33]"),
        r"areas\.headline\.color #\w+ on background #\w+ has contrast",
    ),
    "a band at half strength is read as it shows over the paper": (
        ART_BAND.format(page="", band="primary", text="on-primary", box="[0, 0, 148, 50]").replace(
            'color = "primary"', 'color = "primary"\nopacity = 0.2'
        ),
        r"areas\.headline\.color #\w+ on art\[0\] #\w+ at 0\.2 over #\w+ has contrast",
    ),
}


@pytest.mark.parametrize(("layout", "problem"), BANDS.values(), ids=BANDS.keys())
def test_text_a_band_does_not_let_read_fails_at_load_naming_the_band(layout, problem, light_only_kit, tmp_path):
    kit = a_band_kit(light_only_kit, tmp_path / "kit", layout)
    with pytest.raises(tb.BrandError, match=problem):
        tb.Brand.load(kit)


@pytest.mark.parametrize("band_space", [None, 2.0], ids=["the kit's default", "the kit's own band"])
def test_a_filled_areas_text_sits_in_by_the_kits_band_space(band_space, light_only_kit, tmp_path, spot):
    strip = (
        'format = 1\nmedium = "page"\ndescription = "A strip."\npaper = "a5"\n\n[areas.strip]\ntakes = "text"\n'
        'box = [20, 20, 100, 10]\nfill = "primary"\ncolor = "on-primary"\nsize = "caption"\nalign = "top-left"\n'
    )
    more = "" if band_space is None else f"[space.page]\nband = {band_space:g}\n"
    kit = a_kit(light_only_kit, tmp_path / "kit", {"strip": strip}, more)
    brand = tb.Brand.load(kit)
    inset = brand.space("band", "page")
    assert (inset == 5) == (band_space is None), "the theme's default, and a kit may set its own"
    page = tb.Document("Strip", brand=kit)
    page.page(layout="strip", strip="Tuesday")
    page.save(tmp_path / "strip.pdf")
    assert spot(tmp_path / "strip.pdf", "Tuesday")[0] == pytest.approx((20 + inset) * MM, abs=0.5)
    assert (page.lint() == []) == (inset < 5), "a 10 mm strip holds a caption line with a 2 mm inset, not a 5 mm one"


# --- art that holds a picture whole: fit = "contain" ----------------------------------------------------------------

CONTAIN = """\
format = 1
medium = "page"
description = "A picture of art, in a box of another shape."
paper = "a5"

[[art]]
asset = "art/square.svg"
box = [10, 10, 100, 40]
{fit}
[areas.headline]
takes = "text"
box = [10, 100, 128, 10]
"""
SQUARE = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20">'
    '<rect width="20" height="20" fill="#AA2233"/></svg>'
)
NO_VIEW_BOX = SQUARE.replace(' viewBox="0 0 20 20"', "")


def a_contain_kit(light_only_kit, folder: Path, fit: str) -> Path:
    return a_kit(light_only_kit, folder, {"cover": CONTAIN.format(fit=fit)}, **{"art/square.svg": SQUARE})


@pytest.mark.parametrize(
    ("fit", "drawn"),
    [
        pytest.param("", (10, 10 - 30, 100, 100), id="by default it covers its box, cut at it"),
        pytest.param('fit = "cover"\n', (10, 10 - 30, 100, 100), id="cover says so"),
        pytest.param('fit = "contain"\n', (40, 10, 40, 40), id="contain is whole, at its own shape, centred"),
    ],
)
def test_art_covers_its_box_or_is_contained_whole_in_it(fit, drawn, light_only_kit, tmp_path):
    kit = a_contain_kit(light_only_kit, tmp_path / "kit", fit)
    page = tb.Document("Art", brand=kit)
    page.page(layout="cover", headline="Words")
    assert page.save(tmp_path / "art.svg") == []
    [file] = tmp_path.glob("art*.svg")
    x, y, width, height = box_of(file.read_text(encoding="utf-8"), "#AA2233")
    assert (x, y, width, height) == pytest.approx(tuple(side * MM for side in drawn), abs=0.5)


def test_contained_art_is_whole_in_a_powerpoint_layout_too(light_only_kit, tmp_path):
    kit = a_contain_kit(light_only_kit, tmp_path / "kit", 'fit = "contain"\n')
    page = tb.Document("Art", brand=kit)
    page.page(layout="cover", headline="Words")
    assert page.save(tmp_path / "art.pptx") == []
    with zipfile.ZipFile(tmp_path / "art.pptx") as pptx:
        layout = pptx.read("ppt/slideLayouts/slideLayout1.xml").decode()
    emu = 36000  # a millimetre, ECMA-376 20.1.2.1
    placed = re.search(r'<p:pic>.*?<a:off x="(\d+)" y="(\d+)"/><a:ext cx="(\d+)" cy="(\d+)"', layout)
    assert placed is not None
    assert tuple(int(side) / emu for side in placed.groups()) == pytest.approx((40, 10, 40, 40), abs=0.1)


BAD_FIT = {
    "a fit that is none of the two": (
        CONTAIN.format(fit='fit = "stretch"\n'),
        r"art\[0\]\.fit 'stretch' is not one of 'contain', 'cover'",
    ),
    "a fit on a shape, which has none": (
        CONTAIN.replace('asset = "art/square.svg"', 'shape = "rect"\ncolor = "primary"').format(
            fit='fit = "contain"\n'
        ),
        r"art\[0\]\.fit: only a picture of art has a fit",
    ),
}


@pytest.mark.parametrize(("layout", "problem"), BAD_FIT.values(), ids=BAD_FIT.keys())
def test_a_fit_that_breaks_a_rule_fails_at_load_naming_its_file_and_key(layout, problem, light_only_kit, tmp_path):
    folder = a_kit(light_only_kit, tmp_path / "kit", {"cover": layout}, **{"art/square.svg": SQUARE})
    with pytest.raises(tb.BrandError, match=problem):
        tb.Brand.load(folder)


def test_an_svg_with_no_view_box_has_no_shape_to_fit_whole(light_only_kit, tmp_path):
    folder = a_kit(
        light_only_kit,
        tmp_path / "kit",
        {"cover": CONTAIN.format(fit='fit = "contain"\n')},
        **{"art/square.svg": NO_VIEW_BOX},
    )
    with pytest.raises(tb.BrandError, match=r"art\[0\]\.asset 'art/square.svg' has no view box"):
        tb.Brand.load(folder)


def test_the_kits_own_art_has_no_fit(light_only_kit, tmp_path):
    kit = light_only_kit(
        tmp_path / "kit",
        '[art]\npage = [{ asset = "art/square.svg", box = [0, 0, 1, 1], fit = "contain" }]\n',
        **{"art/square.svg": SQUARE},
    )
    with pytest.raises(tb.BrandError, match=r"fit"):
        tb.Brand.load(kit)


# --- the ready-made page layouts: a small business fills them from its own content -------------------------------

HARBOUR = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 200'><rect width='400' height='200' fill='#789'/></svg>"
)
LINE_ITEMS = [
    ["Day pass", "1", "12.00", "12.00"],
    ["Monthly membership", "2", "55.00", "110.00"],
    [tb.cell("Total due", strong=True), "", "", tb.cell("122.00", strong=True)],
]
SOCIAL_PIXELS = {"social-square": (1080, 1080), "social-portrait": (1080, 1350), "social-story": (1080, 1920)}


def a_picture(tmp_path: Path) -> Image:
    path = tmp_path / "harbour.svg"
    path.write_text(HARBOUR, encoding="utf-8")
    return tb.image(path, alt="Boats in the harbour")


def a_flyer(brand: tb.Brand, tmp_path: Path) -> tuple[Any, str]:
    document = tb.Document("Flyer", brand=brand)
    document.page(
        layout="flyer",
        title="Never tried it? Start here.",
        picture=a_picture(tmp_path),
        body="Six weeks from scratch: the basics, how to fall safely.  \n**Starts Monday 11 January**",
        cta="69 pounds for six weeks.",
        contact="Book at harbour.example  \nUnit 4, Quay Street",
    )
    return document, "Never tried it? Start here."


def a_post(layout: str):
    def build(brand: tb.Brand, tmp_path: Path) -> tuple[Any, str]:
        document = tb.Document("Post", brand=brand, format=layout)
        document.page(layout=layout, headline="Open mat every Friday", picture=a_picture(tmp_path))
        return document, "Open mat every Friday"

    return build


def an_invoice(brand: tb.Brand, tmp_path: Path) -> tuple[Any, str]:
    report = tb.Report("Invoice INV-0231", brand=brand, date="4 January 2027", layout="invoice")
    report.place(
        sender="**Harbour Office**  \n4 Quay Street",
        recipient="Ms Hannah Whitlock  \n17 Ashton Vale Road",
        reference="Invoice no. INV-0231  \nDue: 18 January 2027",
        terms="Please pay within 14 days.",
        payment="Quay Bank  \nSort code 00-00-00",
    )
    report.add(tb.table(LINE_ITEMS, columns=["Item", "Qty", "Unit price", "Amount"]))
    return report, "Please pay within 14 days."


def a_price_list(brand: tb.Brand, tmp_path: Path) -> tuple[Any, str]:
    report = tb.Report("Prices 2027", brand=brand, layout="price-list")
    report.place(note="Prices include VAT.")
    rows = [[f"Class {n}", f"{n * 5 + 10}.00"] for n in range(1, 60)]
    report.add(tb.table(rows, columns=["Class", "Price"]))
    return report, "Prices include VAT."


READY_MADE = {
    "flyer": a_flyer,
    "price-list": a_price_list,
    "invoice": an_invoice,
    **{layout: a_post(layout) for layout in SOCIAL_PIXELS},
}


@pytest.mark.parametrize("make", READY_MADE.values(), ids=READY_MADE.keys())
def test_a_ready_made_page_layout_fills_from_realistic_content_with_no_problem_in_every_kit_and_mode(
    make, built_in, tmp_path, pdf_text
):
    brand, mode = built_in
    document, said = make(brand, tmp_path)
    assert document.lint(mode=mode) == []
    assert document.save(tmp_path / "out.pdf", mode=mode) == []
    assert said in pdf_text(tmp_path / "out.pdf")


@pytest.mark.parametrize("layout", SOCIAL_PIXELS)
def test_a_social_layout_makes_a_png_of_exactly_its_formats_pixels(layout, tmp_path):
    document, _ = a_post(layout)(tb.Brand.load("tabard"), tmp_path)
    document.save(tmp_path / "post.png")
    with PILImage.open(tmp_path / "post-1.png") as png:
        assert png.size == SOCIAL_PIXELS[layout]


def test_a_price_list_runs_on_to_the_pages_its_table_needs_with_the_note_on_each(tmp_path, pdf_text):
    report, note = a_price_list(tb.Brand.load("tabard"), tmp_path)
    report.save(tmp_path / "prices.pdf")
    pages = pdf_text(tmp_path / "prices.pdf", pages=True)
    assert len(pages) > 1
    assert all(note in page for page in pages)


def test_an_invoice_with_more_line_items_than_a_page_holds_goes_on_to_a_later_page_with_its_foot(tmp_path, pdf_text):
    report = tb.Report("Quote Q-1042", brand="tabard", layout="invoice")
    report.place(terms="Valid for 30 days.", recipient="Ms Whitlock")
    report.add(
        tb.table([[f"Item {n}", "1", "9.00", "9.00"] for n in range(1, 80)], columns=["Item", "Qty", "Unit", "Amount"])
    )
    assert report.save(tmp_path / "quote.pdf") == []
    pages = pdf_text(tmp_path / "quote.pdf", pages=True)
    assert len(pages) > 1
    assert "Item 79" in pages[-1]


def test_a_heading_in_a_text_area_scales_with_the_areas_size(light_only_kit, tmp_path, size_of):
    # the flow sets a top-level heading at some multiple of its body text; a text area of 24 pt does the same, and a
    # second level one step of the type scale (ratio 1.25) smaller
    flow = tb.Report("Flow")
    flow.add("# Abstract", "Body words of the flow.")
    assert flow.save(tmp_path / "flow.pdf") == []
    ratio = size_of(tmp_path / "flow.pdf", "Abstract", 1) / size_of(
        tmp_path / "flow.pdf", "Body", 1
    )  # page 1: after the cover
    area = MEMO.replace("box = [20, 20, 80, 30]", "box = [20, 20, 170, 60]\nsize = 24").replace(
        "[20, 60, -20, -20]", "[20, 90, -20, -20]"
    )
    report = tb.Report(
        "Memo", date="4 December 2026", brand=a_memo_kit(light_only_kit, tmp_path / "kit", area), layout="memo"
    )
    report.place(routing="# Abstract\n\n## Method\n\nBody words of the area.")
    report.add("Text.")
    assert report.save(tmp_path / "memo.pdf") == []
    assert size_of(tmp_path / "memo.pdf", "Body") == pytest.approx(24, abs=0.1)
    assert size_of(tmp_path / "memo.pdf", "Abstract") == pytest.approx(24 * ratio, abs=0.2)
    assert size_of(tmp_path / "memo.pdf", "Method") == pytest.approx(24 * 1.25, abs=0.2)


VOICE = """\
format = 1
description = "One area, set in a weight and a size of its own."
grid = ["{name}"]
number = false
logo = "none"

[areas.{name}]
{takes}font = "heading"
{keys}
"""


def ink_width(deck: tb.Deck, tmp_path: Path, name: str) -> float:
    """The width in points of what the deck's one slide draws on its ground, as its pixels show."""
    deck.save(tmp_path / f"{name}.png", ppi=144)
    with PILImage.open(tmp_path / f"{name}-1.png") as page:
        drawn = page.convert("RGB")
        ground = PILImage.new("RGB", drawn.size, cast(tuple[int, int, int], drawn.getpixel((0, 0))))
        found = ImageChops.difference(drawn, ground).convert("L").point(lambda value: 255 if value > 8 else 0).getbbox()
    assert found is not None
    return (found[2] - found[0]) / 2  # 144 ppi: two pixels to a point


@pytest.mark.parametrize(
    ("name", "takes"), [("title", ""), ("point", 'takes = "text"\n')], ids=["title area", "text area"]
)
def test_a_slide_areas_weight_sets_its_text_and_falls_back_to_the_headings(name, takes, light_only_kit, tmp_path):
    layouts = {
        "unset": VOICE.format(name=name, takes=takes, keys=""),
        "light": VOICE.format(name=name, takes=takes, keys="weight = 300"),
        "black": VOICE.format(name=name, takes=takes, keys="weight = 800"),
    }
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", layouts))
    heading = brand.style("text", "light", "slide").heading_weight
    family, size = brand.font("heading").family, brand.size("title" if name == "title" else "body", "slide")
    words = "Waffles and Wombats and Wagons"
    widths = {}
    for layout in layouts:
        deck = tb.Deck("Weights", brand=brand)
        deck.slide(words, layout=layout, **({} if name == "title" else {name: words}))
        widths[layout] = ink_width(deck, tmp_path, layout)
    for layout, weight in (("light", 300), ("black", 800)):
        [(have, _), (was, _)] = measure(
            [(words, family, size, weight), (words, family, size, heading)], brand.font_files
        )
        assert widths[layout] / widths["unset"] == pytest.approx(have / was, rel=0.01), layout
        assert abs(have / was - 1) > 0.02, "the weights differ enough to tell apart"


def test_a_slides_body_sets_its_text_in_the_size_it_names(light_only_kit, tmp_path):
    layouts = {
        "plain": VOICE.format(name="body", takes="", keys="").replace('font = "heading"\n', ""),
        "small": VOICE.format(name="body", takes="", keys='size = "caption"').replace('font = "heading"\n', ""),
    }
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", layouts))
    words = "Waffles and Wombats and Wagons"
    widths = {}
    for layout in layouts:
        deck = tb.Deck("Sizes", brand=brand)
        deck.slide("Sizes", words, layout=layout)
        widths[layout] = ink_width(deck, tmp_path, layout)
    family = brand.font("body").family
    [(small, _), (plain, _)] = measure(
        [(words, family, brand.size("caption", "slide"), 400), (words, family, brand.size("body", "slide"), 400)],
        brand.font_files,
    )
    assert widths["small"] / widths["plain"] == pytest.approx(small / plain, rel=0.01)
    assert small / plain < 0.9, "the sizes differ enough to tell apart"


def test_a_slides_body_size_reaches_the_powerpoint_file(light_only_kit, tmp_path):
    layouts = {
        "both": 'format = 1\ndescription = "Both."\ngrid = ["title", "body"]\nrows = [1, 4]\n\n'
        '[areas.title]\n\n[areas.body]\nsize = "caption"\n'
    }
    brand = tb.Brand.load(a_kit(light_only_kit, tmp_path / "kit", layouts))
    deck = tb.Deck("Office", brand=brand)
    deck.slide("Heading words", "Body words", layout="both")
    assert deck.save(tmp_path / "office.pptx") == []
    with zipfile.ZipFile(tmp_path / "office.pptx") as package:
        slide = package.read("ppt/slides/slide1.xml").decode("utf-8")
    run = re.search(r'<a:rPr[^>]*\bsz="(\d+)"[^>]*>(?:(?!</a:r>).)*?<a:t>Body words</a:t>', slide, re.DOTALL)
    assert run is not None, slide
    assert int(run[1]) / 100 == pytest.approx(brand.size("caption", "slide"), abs=0.01)
