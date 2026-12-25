"""Brand kits: found by folder, name or environment, checked when they load, colours derived where the kit gives none,
type and space taken from the built-in theme where it gives none.

Every kit here is made up ("Fernhill"), with the test fonts of tests/fonts (Lexend, Courier Prime). Expected contrast
ratios come from the WebAIM contrast checker and colour-science 0.4 (`colour.delta_E`, CIE 1976, for the CIELAB
distances), never from tabard's own formulas.
"""

import re
import shutil
import struct
import tempfile
import zlib
from pathlib import Path

import pytest
from hypothesis import assume, event, given
from hypothesis import strategies as st
from PIL import Image as PILImage

import tabard as tb
from tabard import Brand, BrandError, InvalidError
from tabard.brand import ColorRole, Font, contrast
from tabard.engine import measure, picture, typeset

LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'
KIT = """\
name = "Fernhill"

[colors.light]
primary = "#7B2D8E"

[fonts]
heading = "fonts/Sans.ttf"
body = "fonts/Sans.ttf"
mono = "fonts/Mono.ttf"

[logos]
mark = { on-light = "logos/mark.svg" }
"""
THEME = Brand.load("tabard")
FONTS = Path(__file__).parent / "fonts"
SANS, MONO = FONTS / "lexend" / "Lexend-wght.ttf", FONTS / "courier-prime" / "CourierPrime-Regular.ttf"


def write_kit(folder: Path, toml: str = KIT, **files: str) -> Path:
    """A made-up kit in `folder`: `toml` as its tabard.toml, two fonts, one logo and `files` (relative path: text)."""
    (folder / "fonts").mkdir(parents=True, exist_ok=True)
    for name, source in (("Sans.ttf", SANS), ("Mono.ttf", MONO)):
        shutil.copyfile(source, folder / "fonts" / name)
    for name, text in {"logos/mark.svg": LOGO, **files}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    (folder / "tabard.toml").write_text(toml, encoding="utf-8")
    return folder


def with_colors(*lines: str, mode: str = "light") -> str:
    """The kit's tabard.toml with `lines` added to its [colors.light], or a [colors.dark] of `lines`."""
    if mode == "dark":
        return KIT.replace("[fonts]", "[colors.dark]\n" + "".join(f"{line}\n" for line in lines) + "\n[fonts]")
    return KIT.replace('primary = "#7B2D8E"\n', 'primary = "#7B2D8E"\n' + "".join(f"{line}\n" for line in lines))


def with_table(text: str) -> str:
    """The kit's tabard.toml with `text` (whole tables) added at the end."""
    return KIT + "\n" + text


# --- contrast ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("first", "second", "ratio"),
    [
        pytest.param("#000000", "#FFFFFF", 21.0, id="black on white is the maximum"),
        pytest.param("#FFFFFF", "#000000", 21.0, id="order does not matter"),
        pytest.param("#777777", "#FFFFFF", 4.4781, id="the grey that just fails AA"),
        pytest.param("#767676", "#FFFFFF", 4.5422, id="the grey that just passes AA"),
        pytest.param("#949494", "#FFFFFF", 3.0335, id="the grey that just passes 3 to 1"),
        pytest.param("#FF0000", "#FFFFFF", 3.9985, id="red weighs little"),
        pytest.param("#00FF00", "#FFFFFF", 1.3722, id="green weighs most"),
        pytest.param("#0000FF", "#FFFFFF", 8.5925, id="blue weighs least"),
        pytest.param("#595959", "#EEEEEE", 6.0374, id="two greys"),
        pytest.param("#0A0A0A", "#FFFFFF", 19.7981, id="a channel on sRGB's linear segment"),
        pytest.param("#333333", "#FFFFFF", 12.6347, id="a dark channel past the linear segment"),
        pytest.param("#5B3CC4", "#5B3CC4", 1.0, id="a colour on itself"),
    ],
)
def test_contrast_is_the_wcag_ratio(first, second, ratio):
    assert contrast(first, second) == pytest.approx(ratio, abs=1e-3)


# Each pair the kit must keep, just passing and just failing (ratios above, from the WebAIM checker): 4.5:1 for text,
# 3:1 for status colours, which mark things.
CONTRAST_PAIRS = {
    "text on background": (
        ['text = "#767676"'],
        ['text = "#777777"'],
        "colors.light.text #777777 on background #FFFFFF",
    ),
    "text on surface": (
        ['text = "#595959"', 'surface = "#EEEEEE"'],
        ['text = "#767676"', 'surface = "#EEEEEE"'],
        "colors.light.text #767676 on surface #EEEEEE",
    ),
    "text on sunken": (
        ['text = "#595959"', 'sunken = "#EEEEEE"'],
        ['text = "#767676"', 'sunken = "#EEEEEE"'],
        "colors.light.text #767676 on sunken #EEEEEE",
    ),
    "text on a soft fill": (
        ['text = "#595959"', 'caution-soft = "#EEEEEE"'],
        ['text = "#767676"', 'caution-soft = "#EEEEEE"'],
        "colors.light.text #767676 on caution-soft #EEEEEE",
    ),
    "muted text on background": (
        ['text-muted = "#767676"'],
        ['text-muted = "#777777"'],
        "colors.light.text-muted #777777 on background #FFFFFF",
    ),
    "muted text on surface": (
        ['text-muted = "#595959"', 'surface = "#EEEEEE"'],
        ['text-muted = "#767676"', 'surface = "#EEEEEE"'],
        "colors.light.text-muted #767676 on surface #EEEEEE",
    ),
    "text on the primary": (
        ['primary = "#767676"', 'on-primary = "#FFFFFF"'],
        ['primary = "#777777"', 'on-primary = "#FFFFFF"'],
        "colors.light.on-primary #FFFFFF on primary #777777",
    ),
    "a status colour on background": (
        ['negative = "#949494"'],
        ['negative = "#959595"'],
        "colors.light.negative #959595 on background #FFFFFF",
    ),
    "the dark mode is checked too": (
        ['primary = "#A99DFF"', 'background = "#000000"', 'text = "#767676"'],
        ['primary = "#A99DFF"', 'background = "#000000"', 'text = "#222222"'],
        "colors.dark.text #222222 on background #000000",
    ),
}


def kit_with(lines: list[str]) -> str:
    """The kit with `lines` in its light colours, or as its dark colours when they set a dark background."""
    if any("#000000" in line for line in lines):
        return with_colors(*lines, mode="dark")
    primary = [line for line in lines if line.startswith("primary")]
    toml = KIT.replace('primary = "#7B2D8E"', primary[0]) if primary else KIT
    rest = [line for line in lines if not line.startswith("primary")]
    return toml.replace("[colors.light]\n", "[colors.light]\n" + "".join(f"{line}\n" for line in rest))


@pytest.mark.parametrize(("good", "bad", "pair"), CONTRAST_PAIRS.values(), ids=CONTRAST_PAIRS.keys())
def test_a_kit_whose_colours_miss_their_contrast_cannot_load(good, bad, pair, tmp_path):
    Brand.load(write_kit(tmp_path / "good", kit_with(good)))
    with pytest.raises(BrandError) as failure:
        Brand.load(write_kit(tmp_path / "bad", kit_with(bad)))
    message = str(failure.value)
    assert pair in message
    assert str(tmp_path / "bad" / "tabard.toml") in message
    assert "below" in message


# --- graphics ---------------------------------------------------------------------------------------------------------

DARK_LINK = """
[colors.light]
primary = "#7B2D8E"
border-strong = "#6B6B6B"

[colors.dark]
primary = "#A99DFF"
border-strong = "{strong}"

[diagram]
link = "border-strong"
"""

# What a reader needs to follow the content reaches 3:1 (WCAG 1.4.11) on what it is drawn on: a kit that just passes,
# one that just fails (ratios from the WebAIM checker: #949494 3.03:1 on white, #959595 2.99:1), and the failing line.
GRAPHIC_PAIRS = {
    "a series colour on the page": (
        with_colors('series = ["#7B2D8E", "#949494"]'),
        with_colors('series = ["#7B2D8E", "#959595"]'),
        r"colors.light.series\[1\] #959595 on background #FFFFFF has contrast",
    ),
    "a diagram's link in the dark mode, the light mode holding": (
        KIT.replace(KIT[KIT.index("[colors.light]") : KIT.index("[fonts]")], DARK_LINK.format(strong="#7B7B7B")),
        KIT.replace(KIT[KIT.index("[colors.light]") : KIT.index("[fonts]")], DARK_LINK.format(strong="#2A2A2A")),
        "diagram.link #2A2A2A on background #121212 has contrast .* in the dark mode, below 3:1",
    ),
    "a diagram's link on a box": (
        with_colors('sunken = "#F2F2F2"', 'border-strong = "#8A8A8A"') + '\n[diagram]\nlink = "border-strong"\n',
        with_colors('sunken = "#C2C2C2"', 'border-strong = "#8A8A8A"') + '\n[diagram]\nlink = "border-strong"\n',
        "diagram.link #8A8A8A on box #C2C2C2 has contrast .* in the light mode, below 3:1",
    ),
    "a diagram's icon on its tile": (
        with_table('[diagram]\nicon = "text-muted"\nicon-fill = "sunken"\n'),
        with_table('[diagram]\nicon = "border"\nicon-fill = "sunken"\n'),
        "diagram.icon #.* on icon-fill #.* has contrast .* in the light mode, below 3:1",
    ),
    "a diagram's highlight on the page": (
        with_colors('secondary = "#8A8A8A"'),
        with_colors('secondary = "#959595"'),
        "diagram.highlight #959595 on background #FFFFFF has contrast",
    ),
    "the focus ring on the page": (
        with_table('[diagram]\nfocus = "text"\n'),
        with_table('[diagram]\nfocus = "sunken"\n'),
        "diagram.focus #.* on background #FFFFFF has contrast .* in the light mode, below 3:1",
    ),
    "a chart's ramp reaches a colour that shows": (
        with_table('[chart]\nramp-end = "primary"\n'),
        with_table('[chart]\nramp-end = "sunken"\n'),
        "chart.ramp-end #.* on background #FFFFFF has contrast .* in the light mode, below 3:1",
    ),
    "a marker's ring against its circle": (
        with_table('[marker]\nring = "background"\n'),
        with_table('[marker]\nring = "primary"\n'),
        "marker.ring #7B2D8E on fill #7B2D8E has contrast 1.00:1 in the light mode, below 3:1",
    ),
}


@pytest.mark.parametrize(("good", "bad", "pair"), GRAPHIC_PAIRS.values(), ids=GRAPHIC_PAIRS.keys())
def test_a_kit_whose_graphics_miss_their_contrast_loads_and_reports_the_pair(good, bad, pair, tmp_path):
    assert Brand.load(write_kit(tmp_path / "good", good)).lint() == []
    problems = Brand.load(write_kit(tmp_path / "bad", bad)).lint()
    assert any(re.search(pair, str(problem)) for problem in problems), problems


# A kit that loaded when graphics were not checked (a series of three light colours on a pale grey, 2.56, 1.97 and
# 2.45:1 on it, WebAIM): it still loads, and each colour is a problem wherever the kit's problems are reported.
FAINT = with_colors('background = "#F3F4F7"', 'series = ["#1BAF7A", "#EDA100", "#E87BA4"]')
FAINT_SERIES = [
    r"colors\.light\.series\[0\] #1BAF7A on background #F3F4F7 has contrast 2\.56:1, below 3:1",
    r"colors\.light\.series\[1\] #EDA100 on background #F3F4F7 has contrast 1\.97:1, below 3:1",
    r"colors\.light\.series\[2\] #E87BA4 on background #F3F4F7 has contrast 2\.45:1, below 3:1",
]


def test_a_kit_with_faint_series_colours_loads_and_names_each_in_its_lint(tmp_path):
    brand = Brand.load(write_kit(tmp_path, FAINT))
    assert brand.color("series") == ("#1BAF7A", "#EDA100", "#E87BA4")
    assert all(re.search(expected, str(found)) for expected, found in zip(FAINT_SERIES, brand.lint(), strict=True))
    assert len(brand.lint()) == 3
    assert brand.lint(mode="light") == brand.lint()


def test_a_graphic_faint_in_one_mode_is_reported_for_that_mode_only(tmp_path):
    toml = FAINT + '\n[colors.dark]\nprimary = "#A99DFF"\n'
    brand = Brand.load(write_kit(tmp_path, toml))
    assert len(brand.lint(mode="light")) == 3
    assert brand.lint(mode="dark") == []
    assert brand.lint() == brand.lint(mode="light")


def test_a_kit_that_fails_in_text_and_in_graphics_refuses_for_the_text_alone(tmp_path):
    toml = FAINT.replace("[colors.light]\n", '[colors.light]\ntext = "#999999"\n')
    with pytest.raises(BrandError) as refusal:
        Brand.load(write_kit(tmp_path, toml))
    assert "colors.light.text #999999 on background" in str(refusal.value)
    assert "series" not in str(refusal.value)


def test_replacing_a_value_of_a_kit_keeps_what_its_lint_says_of_the_rest(tmp_path):
    brand = Brand.load(write_kit(tmp_path, FAINT))
    assert len(brand.replace({"table": {"stripes": False}}).lint()) == 3
    assert brand.replace({"colors": {"light": {"series": ["#000000", "#7B2D8E"]}}}).lint() == []


def make_report(brand):
    report = tb.Report("Faint", brand=brand, plain=False)
    report.add("A paragraph.")
    return report


def make_deck(brand):
    deck = tb.Deck("Faint", brand=brand)
    deck.slide("First", "A paragraph.")
    deck.slide("Second", "Another.")
    return deck


def make_document(brand):
    cards = tb.Document("Faint", brand=brand, format="business-card")
    cards.page(layout="card-front", name="Ana Berg")
    cards.page(layout="card-front", name="Bo Dahl")
    return cards


@pytest.mark.parametrize("make", [make_report, make_deck, make_document], ids=["report", "deck", "document"])
def test_a_document_in_a_kit_with_faint_graphics_returns_each_problem_once_from_lint_and_save(make, tmp_path):
    brand = Brand.load(write_kit(tmp_path / "kit", FAINT))
    document = make(brand)
    for found in (document.lint(), document.save(tmp_path / "out.pdf")):
        assert [str(problem) for problem in found] == [str(problem) for problem in brand.lint()]
        assert all(re.search(expected, str(one)) for expected, one in zip(FAINT_SERIES, found, strict=True))
    assert (tmp_path / "out.pdf").is_file()


def art(kind: str, opacity: float, limit: str = "", color: str = "border-strong") -> str:
    """The kit's tabard.toml, its diagram links `border-strong` (#8A8A8A, 3.45:1 on white, WebAIM) and its text near
    black, with a rectangle of `color` over the whole of its `kind` (page or slide) art, at `opacity`, and `limit` in
    its `[art]`: a ground under what a page or a slide holds."""
    piece = f'[[art.{kind}]]\nshape = "rect"\ncolor = "{color}"\nbox = [0, 0, 1, 1]\nopacity = {opacity}\n'
    colors = with_colors('text = "#000000"', 'text-muted = "#222222"', 'border-strong = "#8A8A8A"')
    return f'{colors}\n[diagram]\nlink = "border-strong"\n\n[art]\n{limit}\n{piece}'


# Art under content is a ground its text and graphics are seen on (a page's at its own opacity, a slide's up to the
# kit's `[art] under-content`, the most it lets lie under a slide's content): faint, the kit's styles keep their
# contrast on it; strong, the diagram's links (3:1, #8A8A8A) do not, and the near-black text still does.
ART_GROUNDS = {
    "a page's art under the content": (
        art("page", 0.1),
        art("page", 0.8),
        r"art\.page\[0\] border-strong at 0\.8 over background #FFFFFF leaves diagram\.link #8A8A8A at contrast",
    ),
    "a slide's art, as strong as the kit lets it be under content": (
        art("slide", 0.1, "under-content = 0.1"),
        art("slide", 0.8, "under-content = 0.8"),
        r"art\.slide\[0\] border-strong at 0\.8 over background #FFFFFF leaves diagram\.link #8A8A8A at contrast",
    ),
    "a slide's art the kit keeps from lying under content": (
        art("slide", 0.8, "under-content = 0"),
        art("slide", 0.8, "under-content = 0.8"),
        r"art\.slide\[0\] border-strong at 0\.8 over background #FFFFFF leaves diagram\.link",
    ),
}


@pytest.mark.parametrize(("good", "bad", "pair"), ART_GROUNDS.values(), ids=ART_GROUNDS.keys())
def test_a_kit_whose_art_under_content_changes_the_contrast_of_its_styles_loads_and_reports_it(
    good, bad, pair, tmp_path
):
    assert Brand.load(write_kit(tmp_path / "good", good)).lint() == []
    problems = Brand.load(write_kit(tmp_path / "bad", bad)).lint()
    assert any(re.search(pair, str(problem)) for problem in problems), problems


def test_a_kit_whose_art_under_content_leaves_its_text_unreadable_cannot_load(tmp_path):
    with pytest.raises(BrandError, match=r"art\.page\[0\] text at 0\.8 over background #FFFFFF leaves text\.color"):
        Brand.load(write_kit(tmp_path, art("page", 0.8, color="text")))


# Graphics the standard does not ask for: no ring is drawn, a control that does nothing (WCAG 1.4.11 leaves inactive
# components out), a ramp's smallest value, a node's outline and a chart's axis and grid beside the text and the
# values that say what they hold.
EXEMPT = {
    "a marker without a ring": '[marker]\nring = "none"\n',
    "a control that does nothing": '[diagram]\ncontrol-off = "background"\n',
    "the smallest value of a ramp": '[chart]\nramp-start = "background"\n',
    "the outlines of a node and a box": '[diagram]\nnode-border = "background"\nbox-border = "background"\n',
    "a chart's axis and grid": '[chart]\naxis = "background"\ngrid = "background"\n',
}


@pytest.mark.parametrize("table", EXEMPT.values(), ids=EXEMPT.keys())
def test_a_graphic_the_standard_leaves_out_is_not_held_to_3_to_1(table, tmp_path):
    Brand.load(write_kit(tmp_path, with_table(table)))


# --- series -----------------------------------------------------------------------------------------------------------

# CIE76 distances (colour-science): #777777-#474747 19.87, #777777-#464646 20.31, #FF0000-#0000FF 176.3 (each colour
# holds 3:1 on the white paper)
SERIES = {
    "two greys just far enough apart": (["#777777", "#464646"], None),
    "two greys just too close": (["#777777", "#474747"], "#777777 and #474747"),
    "the close pair is found among others": (["#777777", "#FF0000", "#474747"], "#777777 and #474747"),
    "red and blue": (["#FF0000", "#0000FF"], None),
}


@pytest.mark.parametrize(("series", "close"), SERIES.values(), ids=SERIES.keys())
def test_series_colours_must_be_told_apart(series, close, tmp_path):
    folder = write_kit(tmp_path, with_colors(f"series = {series!r}".replace("'", '"')))
    if close is None:
        assert Brand.load(folder).color("series") == tuple(series)
    else:
        with pytest.raises(BrandError, match=f"colors.light.series {close} are too alike"):
            Brand.load(folder)


# --- every other load check: the default kit loads, one change breaks it ----------------------------------------------

BROKEN = {
    "an unknown section names the closest": (
        KIT.replace("[logos]", "[logo]"),
        {},
        "tabard.toml key 'logo' is not one of .*did you mean 'logos'",
    ),
    "an unknown mode names the closest": (
        KIT.replace("[colors.light]", "[colors.lihgt]"),
        {},
        "colors key 'lihgt' is not one of 'dark', 'light'; did you mean 'light'",
    ),
    "a moved key says where it went": (
        with_table('[layout]\nlogo = "top-left"\n'),
        {},
        r"layout key 'logo' is not one of .*; it moved to \[page\] logo",
    ),
    "the light mode is required": (KIT.replace("[colors.light]", "[colors.dark]"), {}, r"\[colors.light\] is required"),
    "an unknown colour role names the closest": (
        KIT.replace("primary =", "primry ="),
        {},
        "did you mean 'primary'",
    ),
    "the primary colour is required": (
        KIT.replace('primary = "#7B2D8E"', 'text = "#111111"'),
        {},
        "colors.light.primary is required",
    ),
    "a colour is #RRGGBB": (KIT.replace('"#7B2D8E"', '"purple"'), {}, "colors.light.primary 'purple' is not a colour"),
    "a name is required": (KIT.replace('name = "Fernhill"', ""), {}, "name must be a non-empty string"),
    "a style names a role": (with_table('[table]\nheader = "primry"\n'), {}, "table.header 'primry' .*'primary'"),
    "a style names a type element": (with_table('[card]\nsize = "captoin"\n'), {}, "card.size 'captoin' .*'caption'"),
    "a style key names the closest": (with_table('[table]\nheadr = "primary"\n'), {}, "table key 'headr' .*'header'"),
    "a style section names the closest": (with_table('[tabel]\nheader = "primary"\n'), {}, "did you mean 'table'"),
    "a safe edge is millimetres, 0 or more": (with_table("[print]\ntrim = -1\n"), {}, "print.trim -1 must be a"),
    "a citation form names a form": (
        with_table('[citations]\nform = "raised"\n'),
        {},
        "citations.form 'raised' .*'superscript'",
    ),
    "a print edge is a number": (with_table('[print]\noffice = "5 mm"\n'), {}, "print.office '5 mm'"),
    "the guide names a role": (with_table('[print]\nguide = "negativ"\n'), {}, "print.guide 'negativ' .*'negative'"),
    "a print minimum is points, 0 or more": (with_table("[print]\nminimum = -1\n"), {}, "print.minimum -1 must be a"),
    "avoiding white is true or false": (
        with_table('[print]\navoid-white = "yes"\n'),
        {},
        "print.avoid-white 'yes' must be true or false",
    ),
    "a flag is true or false": (
        with_table('[table]\nstripes = "yes"\n'),
        {},
        "table.stripes 'yes' must be true or false",
    ),
    "a note kind's colour has a fill": (with_table('[note]\ninfo = "border"\n'), {}, "note.info 'border' is not one"),
    "a style's text reads on its ground": (
        with_table('[table]\nheader = "sunken"\nheader-text = "on-primary"\n'),
        {},
        "table.header-text #FFFFFF on header #F2F2F2 has contrast .* in the light mode, below 4.5:1",
    ),
    "a style's text reads on the page itself": (
        with_colors('background = "#EEEEEE"', 'surface = "#FFFFFF"', 'info = "#767676"') + '\n[text]\nlink = "info"\n',
        {},
        "text.link #767676 on background #EEEEEE has contrast 3.91:1",
    ),
    "a derivation share is from 0 to 1": (with_table("[derive]\nsoft-share = 1.5\n"), {}, "derive.soft-share 1.5"),
    "a derived series has a length": (with_table("[derive]\nseries-length = 0\n"), {}, "series-length 0 must be a"),
    "a font weight is at most 1000": (with_table("[diagram]\nweight = 1200\n"), {}, "diagram.weight 1200 must be a"),
    "a font weight is whole": (with_table("[diagram]\nweight = 600.5\n"), {}, "diagram.weight 600.5 must be a font"),
    "a diagram length is not negative": (with_table("[diagram]\ngap = -1\n"), {}, "diagram.gap -1 must be a number"),
    "a diagram's labels read on its nodes": (
        with_table('[diagram]\nnode = "primary"\n'),
        {},
        "diagram.text #.* on node #7B2D8E has contrast",
    ),
    "a diagram's link labels read on its live ground": (
        with_table('[diagram]\nlive-ground = "text-muted"\n'),
        {},
        "diagram.link-label #.* on live-ground #.* has contrast",
    ),
    "a marker's label reads on its circle": (
        with_table('[marker]\ntext = "primary"\n'),
        {},
        "marker.text #.* on fill #7B2D8E has contrast",
    ),
    "a marker's circle has a width": (
        with_table("[marker]\ndiameter = -1\n"),
        {},
        "marker.diameter -1 must be a number",
    ),
    "a marker's ring is a colour role or none": (
        with_table('[marker]\nring = "mauve"\n'),
        {},
        "marker.ring 'mauve' is not",
    ),
    "a chart's labels read on the page": (
        with_table('[chart]\nlabel = "border"\n'),
        {},
        "chart.label #.* on background #.* has contrast",
    ),
    "a derived background is a colour": (
        with_table('[derive]\nbackground-light = "white"\n'),
        {},
        "derive.background-light 'white' is not a colour",
    ),
    "a font file must exist": (KIT.replace("fonts/Mono.ttf", "fonts/Missing.ttf"), {}, "no file 'fonts/Missing.ttf'"),
    "a style's role is a name, not a list: the layouts read after it see no list": (
        with_table("[running]\ntext = []\n"),
        {},
        r"running.text \[\] is not one of",
    ),
    "a table header nests at most 32 levels, however the parser would fare": (
        "[" + ".".join(["a"] * 40) + "]\n" + KIT,
        {},
        "not valid TOML: tables and keys nest at most 32 levels",
    ),
    "a TOML key of a thousand parts is the same refusal on every Python": (
        "[" + ".".join(["a"] * 1200) + "]\n" + KIT,
        {},
        "not valid TOML: tables and keys nest at most 32 levels",
    ),
    "inline tables nest at most 32 levels": (
        KIT + "\nx = " + "{a = " * 40 + "1" + "}" * 40 + "\n",
        {},
        "not valid TOML: tables and keys nest at most 32 levels",
    ),
    "inline tables too deep for the parser's stack are the same refusal": (
        KIT + "\nx = " + "{a = " * 5000 + "1" + "}" * 5000 + "\n",
        {},
        "not valid TOML: tables and keys nest at most 32 levels",
    ),
    "a number is finite": (with_table("[text]\nline-spacing = nan\n"), {}, r"text.line-spacing nan must be a number"),
    "a type step too large for a size is a problem, not an OverflowError": (
        with_table("[type.steps]\nheading = 1e308\n"),
        {},
        r"type.steps.heading .* larger than",
    ),
    "a type size above the limit is a problem": (
        with_table("[type.page]\nbase = 1e300\n"),
        {},
        r"type.page.base 1e\+300 must be a number .*at most",
    ),
    "the type table is a table": ('type = "0"\n' + KIT, {}, r"type must be a table, not '0'"),
    "a font name too long for the system is refused, not an OSError": (
        KIT.replace("fonts/Mono.ttf", "fonts/" + "a" * 300 + ".ttf"),
        {},
        "fonts.mono 'fonts/a+.ttf' is not a path this system can look up",
    ),
    "a font name with a NUL is refused, not a ValueError": (
        KIT.replace("fonts/Mono.ttf", "fonts/M\\u0000.ttf"),
        {},
        "fonts.mono 'fonts/M.x00.ttf' is not a path this system can look up",
    ),
    "a layout folder too long for the system is refused": (
        with_table('[layout]\npaths = ["' + "a" * 300 + '"]\n'),
        {},
        "layout.paths 'a+' is not a path this system can look up",
    ),
    "a layout folder of an unknown user's home is refused": (
        with_table('[layout]\npaths = ["~no-such-user-here/designs"]\n'),
        {},
        "layout.paths '~no-such-user-here/designs' is not a path this system can look up",
    ),
    "a font is a ttf or otf file": (KIT.replace("fonts/Mono.ttf", "logos/mark.svg"), {}, "not a .ttf or .otf file"),
    "a font file holds a font": (
        KIT.replace("fonts/Mono.ttf", "fonts/Broken.ttf"),
        {"fonts/Broken.ttf": "not a font"},
        "fonts.mono: fonts/Broken.ttf is not a readable font",
    ),
    "a role holds one family": (
        KIT.replace('body = "fonts/Sans.ttf"', 'body = ["fonts/Sans.ttf", "fonts/Mono.ttf"]'),
        {},
        "fonts.body mixes families \\(fonts/Sans.ttf is 'Lexend', fonts/Mono.ttf is 'Courier Prime'\\)",
    ),
    "a math font has an OpenType MATH table": (
        KIT.replace('body = "fonts/Sans.ttf"', 'body = "fonts/Sans.ttf"\nmath = "fonts/Mono.ttf"'),
        {},
        "fonts.math: fonts/Mono.ttf has no OpenType MATH table",
    ),
    "a shared font is one tabard ships": (
        KIT.replace("fonts/Mono.ttf", "tabard:STIXTwoMaths-Regular.otf"),
        {},
        "fonts.mono font of tabard's own 'STIXTwoMaths-Regular.otf' is not one of .*did you mean 'STIXTwoMath",
    ),
    "a path may not leave the kit": (KIT.replace("fonts/Mono.ttf", "../Mono.ttf"), {}, "is outside the kit"),
    "a path is relative": (KIT.replace("fonts/Mono.ttf", "/fonts/Mono.ttf"), {}, "is outside the kit"),
    "a logo variant is on-light or on-dark": (
        KIT.replace("on-light", "on-drak"),
        {},
        "variant 'on-drak' is not one of .*did you mean 'on-dark'",
    ),
    "a logo parses as XML": (KIT, {"logos/mark.svg": "<svg"}, "logos.mark.on-light 'logos/mark.svg' is not valid SVG"),
    "a logo is SVG": (KIT, {"logos/mark.svg": "<html/>"}, "its root element is 'html', not <svg>"),
    "an asset is a picture or a PDF": (KIT, {"assets/team.gif": "x"}, "'assets/team.gif' is not SVG, PDF"),
    "an icon's logo is one the kit has": (
        with_table('[icons]\nhub = { logo = "mrak" }\n'),
        {},
        "icons.hub.logo 'mrak' is not one of 'mark'; did you mean 'mark'",
    ),
    "an icon's logo has both variants": (
        with_table('[icons]\nhub = { logo = "mark" }\n'),
        {},
        "icons.hub: give both variants",
    ),
    "an icon is an SVG file": (
        with_table('[icons]\nhub = "icons/hub.png"\n'),
        {"icons/hub.png": "x"},
        "icons.hub.on-light 'icons/hub.png' is not a .svg file",
    ),
    "an icon gives both variants": (
        with_table('[icons]\nhub = { on-light = "icons/hub.svg" }\n'),
        {"icons/hub.svg": LOGO},
        "icons.hub: give both variants",
    ),
    "an icon has a view box": (
        with_table('[icons]\nhub = "icons/hub.svg"\n'),
        {"icons/hub.svg": '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect/></svg>'},
        "icons.hub.on-light 'hub.svg' has no view box",
    ),
    "an icon's view box has a size": (
        with_table('[icons]\nhub = "icons/hub.svg"\n'),
        {"icons/hub.svg": LOGO.replace('viewBox="0 0 10 10"', 'viewBox="0 0 10 0"')},
        "icons.hub.on-light 'hub.svg' has no view box",
    ),
    "an icon holds no style sheet": (
        with_table('[icons]\nhub = "icons/hub.svg"\n'),
        {"icons/hub.svg": LOGO.replace("<rect", "<style>.a { fill: red }</style><rect")},
        "icons.hub.on-light 'hub.svg' holds a <style> element",
    ),
    "a raster logo is what its name says": (
        KIT.replace("logos/mark.svg", "logos/mark.png"),
        {"logos/mark.png": "<svg/>"},
        "logos.mark.on-light 'logos/mark.png' is not a PNG",
    ),
    "a page option names the closest": (
        with_table('[page]\nlogo = "top-rigth"\n'),
        {},
        "page.logo 'top-rigth' is not one of .*did you mean 'top-right'",
    ),
    "a running arrangement names the closest": (
        with_table('[page]\nrunning = "ful"\n'),
        {},
        "page.running 'ful' is not one of 'full', 'quiet'; did you mean 'full'",
    ),
    "a title block names the closest": (
        with_table('[page]\ntitle = "bnad"\n'),
        {},
        "page.title 'bnad' is not one of 'band', 'cover', 'plain'; did you mean 'band'",
    ),
    "a lead-in is a whole number of lines": (
        with_table("[page]\nlead-in = 1.5\n"),
        {},
        "page.lead-in 1.5 must be a whole number of lines, 0 or more",
    ),
    "columns are a whole number of one or more": (
        with_table("[page]\ncolumns = 0\n"),
        {},
        "page.columns 0 must be a whole number, 1 or more",
    ),
    "a gutter is not negative": (
        with_table("[page]\ngutter = -1\n"),
        {},
        "page.gutter -1 must be a number of at least 0",
    ),
    "a measure is a number of characters": (
        with_table('[page]\nmeasure = "wide"\n'),
        {},
        "page.measure 'wide' must be a number of at least 20",
    ),
    "a measure is not narrower than a column of print": (
        with_table("[page]\nmeasure = 10\n"),
        {},
        "page.measure 10 must be a number of at least 20",
    ),
    "a paper names the closest": (
        with_table('[page]\npaper = "a-4"\n'),
        {},
        "page.paper 'a-4' .*did you mean 'a4'",
    ),
    "a placed logo has the variant every mode's page needs": (
        with_colors('primary = "#C9A8FF"', mode="dark") + '\n[page]\nlogo = "top-right"\n',
        {},
        "page.logo places logo 'mark' .* in the dark mode, which needs its on-dark variant",
    ),
    "a placed logo has the variant a report's cover needs": (
        with_table('[page]\ntitle = "cover"\nlogo = "top-right"\n'),  # [cover] background: the ink text
        {},
        "page.logo places logo 'mark' .* a report's cover, in the light mode, which needs its on-dark variant",
    ),
    "cover art has the variant its cover's ground needs": (
        with_table(
            '[page]\ntitle = "cover"\n\n[[art.cover]]\nasset = { on-light = "logos/mark.svg" }\nbox = [0, 0, 1, 1]\n'
        ),
        {},
        "art.cover.0. has no on-dark asset, which a report's cover in the light mode needs",
    ),
    "a weight is from 100 to 900": (
        with_table("[text]\nheading-weight = 950\n"),
        {},
        "text.heading-weight 950 must be a font weight, a whole number from 100 to 900",
    ),
    "an easing is four numbers": (
        with_table("[motion]\neasing = [0.2, 1, 0.3]\n"),
        {},
        r"motion.easing \[0.2, 1, 0.3\] must be four numbers \[x1, y1, x2, y2\], x1 and x2 from 0 to 1",
    ),
    "an easing's x stays within 0 to 1": (
        with_table("[motion]\neasing = [0.2, 1, 1.3, 1]\n"),
        {},
        r"motion.easing \[0.2, 1, 1.3, 1\] must be four numbers",
    ),
    "an easing's numbers are numbers": (
        with_table('[motion]\neasing = [0.2, 1, "0.3", 1]\n'),
        {},
        r"motion.easing .* must be four numbers",
    ),
    "a placed logo needs a logo": (
        KIT.replace('[logos]\nmark = { on-light = "logos/mark.svg" }\n', "") + '\n[page]\nlogo = "top-right"\n',
        {},
        "page.logo places a logo, but the kit has no",
    ),
    "a type key names the closest": (
        with_table("[type.steps]\ncaptoin = -1\n"),
        {},
        "type.steps key 'captoin' is not one of .*did you mean 'caption'",
    ),
    "a type size is not set below the minimum": (
        with_table("[type.page]\nminimum = 8.5\n"),
        {},
        r"type.steps.caption sets caption text at 8.40 pt on a page, below type.page.minimum 8.5 pt",
    ),
    "a medium's step names an element": (
        with_table("[type.slide.steps]\ntabel = 0\n"),
        {},
        "type.slide.steps key 'tabel' is not one of .*did you mean 'table'",
    ),
    "a medium's step is not set below its minimum": (
        with_table("[type.slide.steps]\ntable = -3\n"),
        {},
        r"type.slide.steps.table sets table text at 11.26 pt on a slide, below type.slide.minimum 14 pt",
    ),
    "a size names a type element or a heading level": (
        with_table('[cover]\ntitle-size = "h7"\n'),
        {},
        "cover.title-size 'h7' is not one of",
    ),
    "the text's own sizes, which the heading levels step from, name type elements": (
        with_table('[text]\nheading-size = "h2"\n'),
        {},
        "text.heading-size 'h2' is not one of .*: the heading levels are sized from it",
    ),
    "a base size is a positive number": (with_table("[type.slide]\nbase = 0\n"), {}, "type.slide.base 0 must be"),
    "the scale does not shrink": (with_table("[type]\nratio = 0.9\n"), {}, "type.ratio 0.9 must be a number of at"),
    "a margin is not negative": (with_table("[space.page]\nmargin = -1\n"), {}, "space.page.margin -1 must be"),
    "a space is a number": (with_table('[space.slide]\ngap = "6mm"\n'), {}, "space.slide.gap '6mm' must be a number"),
    "tabard.toml is TOML": (KIT + "\n[colors\n", {}, "not valid TOML"),
    "a plain key names a section": (
        with_table("[plain]\ncolours = 1\n"),
        {},
        "plain key 'colours' is not one of .*did you mean 'colors'",
    ),
    "a plain value is checked as the kit's own, naming plain": (
        with_table('[plain.table]\nheader = "primry"\n'),
        {},
        r"with its \[plain\] keys: .*table.header 'primry' .*'primary'",
    ),
    "plain text reads on its plain ground": (
        with_table('[plain.table]\nheader = "text"\nheader-text = "text"\n'),
        {},
        r"(?s)with its \[plain\] keys: .*table.header-text #\w{6} on header #\w{6} has contrast",
    ),
    "the plain look sets no title": (
        with_table('[plain]\npage.title = "band"\n'),
        {},
        r"\[plain\] page.title: the plain look changes the page only .*title_block",
    ),
    "a title band shows on the paper": (
        with_table('[cover]\nbackground = "background"\ntitle = "text"\ntext = "text"\n'),
        {},
        r"cover.background is the paper's colour in the light mode, so a report's title band would not show",
    ),
    "a cover ground that is written out is a colour": (
        with_table('[cover]\nbackground = "#0B132"\n'),
        {},
        r"cover.background '#0B132' is not a colour; write it as '#RRGGBB'",
    ),
    "a cover colour that is not written out is a role": (
        with_table('[cover]\ntitle = "prmary"\n'),
        {},
        r"cover.title 'prmary' is not one of .*did you mean 'primary'",
    ),
    "a cover's text reads on a ground written out": (
        with_table('[cover]\nbackground = "#0B1320"\ntitle = "#FFFFFF"\ntext = "#101010"\n'),
        {},
        r"cover.text #101010 on background #0B1320 has contrast 1.\d\d:1 in the light mode, below",
    ),
    "the plain look sets no title colours": (
        with_table('[plain.cover]\nbackground = "background"\n'),
        {},
        r"\[plain\] cover.\*: the plain look changes the page only",
    ),
}


def test_the_made_up_kit_loads_with_its_options(tmp_path):
    toml = with_table(
        '[page]\ntitle = "plain"\nlogo = "top-right"\n\n'  # the logo on the paper only: its one variant
        "[type.page]\nminimum = 8.3\n\n[space.page]\nmargin = 0\n\n[motion]\neasing = [0, -0.5, 1, 1.5]\n"
    )
    brand = Brand.load(write_kit(tmp_path, toml))
    assert (brand.name, brand.page.logo, brand.space("margin", "page")) == ("Fernhill", "top-right", 0.0)
    assert brand.style("motion").easing == (0.0, -0.5, 1.0, 1.5)  # y may leave 0 to 1: a curve that overshoots
    assert brand.size("minimum", "page") == 8.3


@pytest.mark.parametrize(("toml", "files", "message"), BROKEN.values(), ids=BROKEN.keys())
def test_a_kit_that_breaks_a_rule_cannot_load(toml, files, message, tmp_path):
    folder = write_kit(tmp_path / "kit", toml, **files)
    with pytest.raises(BrandError, match=message) as failure:
        Brand.load(folder)
    assert str(folder / "tabard.toml") in str(failure.value)


def test_a_folder_without_tabard_toml_is_not_a_kit(tmp_path):
    with pytest.raises(BrandError, match="not a brand kit"):
        Brand.load(tmp_path)


# --- type and space ---------------------------------------------------------------------------------------------------


def test_type_and_space_a_kit_leaves_out_come_from_the_built_in_theme(tmp_path):
    brand = Brand.load(write_kit(tmp_path))
    for medium in ("page", "slide"):
        for element in ("title", "heading", "body", "caption", "label", "table", "minimum"):
            assert brand.size(element, medium) == THEME.size(element, medium)
        for name in ("margin", "gap", "section", "pad", "cell", "radius", "rule", "logo"):
            assert brand.space(name, medium) == THEME.space(name, medium)
    assert brand.page == THEME.page


def test_a_kit_sets_how_citation_numbers_look_and_the_theme_leaves_each_styles_own(tmp_path):
    assert THEME.citations.form == "style"
    brand = Brand.load(write_kit(tmp_path, with_table('[citations]\nform = "superscript"\n')))
    assert brand.citations.form == "superscript"
    assert brand.plain.citations.form == "superscript"


def test_the_safe_edges_a_kit_gives_are_kept_and_the_rest_come_from_the_built_in_theme(tmp_path):
    brand = Brand.load(write_kit(tmp_path, with_table("[print]\noffice = 7.5\n")))
    assert brand.print.office == 7.5
    assert (brand.print.trim, brand.print.guide) == (THEME.print.trim, THEME.print.guide)


def test_every_built_in_theme_keeps_print_text_clear_of_the_edge_by_a_positive_distance(theme):
    assert theme.print.office > 0
    assert theme.print.trim > 0
    assert theme.color(theme.print.guide) != theme.color("background")


def test_sizes_follow_the_base_and_the_ratio_the_kit_sets(tmp_path):
    toml = with_table(
        "[type]\nratio = 1.5\n\n[type.steps]\nheading = 2\ncaption = -1\n\n[type.page]\nbase = 12\n\n"
        "[type.slide]\nminimum = 13\n"
    )
    brand = Brand.load(write_kit(tmp_path, toml))
    # 12 pt body; a heading two steps up is 12 x 1.5 x 1.5; a caption one step down is 12 / 1.5
    assert brand.size("body", "page") == 12.0
    assert brand.size("heading", "page") == 27.0
    assert brand.size("caption", "page") == 8.0


# body text 12 pt on a page and 20 pt on a slide, each step 1.5 times the one below
SCALE = "[type]\nratio = 1.5\n\n[type.page]\nbase = 12\nminimum = 5\n\n[type.slide]\nbase = 20\nminimum = 8\n\n"


@pytest.mark.parametrize(
    ("steps", "page", "slide"),
    [
        pytest.param(
            "[type.steps]\ntable = -2\n", 12 / 1.5**2, 20 / 1.5**2, id="the kit's own steps hold on every medium"
        ),
        pytest.param(
            "[type.steps]\ntable = -1\n\n[type.slide.steps]\ntable = 1\n", 12 / 1.5, 20 * 1.5, id="a medium's steps win"
        ),
        pytest.param("[type.steps]\ntable = -1\n\n[type.page.steps]\ntable = 0\n", 12.0, 20 / 1.5, id="on a page too"),
    ],
)
def test_an_element_can_take_other_steps_on_one_medium(steps, page, slide, tmp_path):
    brand = Brand.load(write_kit(tmp_path, with_table(SCALE + steps)))
    assert (brand.size("table", "page"), brand.size("table", "slide")) == pytest.approx((page, slide))


def test_a_heading_steps_down_the_scale_never_below_body_text(tmp_path):
    toml = with_table(
        "[type]\nratio = 1.5\n\n[type.steps]\nheading = 2\n\n[type.page]\nbase = 12\n\n[type.slide]\nminimum = 13\n"
    )
    brand = Brand.load(write_kit(tmp_path, toml))
    # the top level is the heading size, 12 x 1.5 x 1.5; each level below one step (/ 1.5) smaller, down to 12
    assert [brand.heading_size(depth, "page") for depth in range(4)] == [27.0, 18.0, 12.0, 12.0]


def test_a_size_may_name_a_heading_level(tmp_path):
    toml = with_table(
        "[type]\nratio = 1.5\n\n[type.steps]\nheading = 2\n\n[type.page]\nbase = 12\n\n[type.slide]\nminimum = 13\n\n"
        '[cover]\ntitle-size = "h1"\nsubtitle-size = "h2"\n'
    )
    brand = Brand.load(write_kit(tmp_path, toml))
    cover = brand.style("cover")
    # h1 is the top heading level, 12 x 1.5 x 1.5; h2 one step smaller
    assert (cover.title_size, cover.subtitle_size, brand.size("h3", "page")) == (27.0, 18.0, 12.0)


def test_a_cover_written_in_colours_is_the_same_in_both_modes(tmp_path):
    cover = '\n[cover]\nbackground = "#0b1320"\ntitle = "#FFFFFF"\ntext = "#EEEEEE"\n'
    brand = Brand.load(write_kit(tmp_path, with_colors('primary = "#E0E8F0"', mode="dark") + cover))
    shown = [brand.style("cover", mode) for mode in ("light", "dark")]
    assert [(one.background, one.title, one.text) for one in shown] == [("#0B1320", "#FFFFFF", "#EEEEEE")] * 2


def test_a_cover_ground_written_out_leaves_the_roles_text_unread_in_the_mode_it_does_not_fit(tmp_path):
    cover = '\n[cover]\nbackground = "#0B1320"\n'  # title and text stay on-primary: dark in the dark mode
    toml = with_colors('primary = "#E0E8F0"', mode="dark") + cover
    with pytest.raises(BrandError, match=r"cover.title #\w{6} on background #0B1320 has contrast .* in the dark mode"):
        Brand.load(write_kit(tmp_path, toml))


# --- modes ------------------------------------------------------------------------------------------------------------


def test_a_kit_with_a_dark_mode_hands_out_both(tmp_path):
    brand = Brand.load(write_kit(tmp_path, with_colors('primary = "#C9A8FF"', 'background = "#101010"', mode="dark")))
    assert brand.modes == ("light", "dark")
    assert (brand.color("primary"), brand.color("primary", "dark")) == ("#7B2D8E", "#C9A8FF")
    assert brand.color("background", "dark") == "#101010"


def test_a_dark_mode_is_never_guessed_from_the_light_one(tmp_path):
    brand = Brand.load(write_kit(tmp_path))
    assert brand.modes == ("light",)
    with pytest.raises(InvalidError, match="brand 'Fernhill' has no dark mode"):
        brand.color("text", "dark")


def test_the_built_in_theme_has_both_modes_with_the_owners_values():
    assert THEME.modes == ("light", "dark")
    assert (THEME.color("background"), THEME.color("background", "dark")) == ("#F3F4F7", "#0D1015")
    assert len(THEME.color("series")) == len(THEME.color("series", "dark")) == 5


# --- derived colours --------------------------------------------------------------------------------------------------

GIVEN = {
    "background": "#fcfcfc",
    "surface": "#ffffff",
    "sunken": "#f0f0f0",
    "border": "#cccccc",
    "border-strong": "#999999",
    "text": "#111111",
    "text-muted": "#4a4a4a",
    "primary": "#7b2d8e",
    "on-primary": "#ffffff",
    "primary-soft": "#f3eaf6",
    "secondary": "#1d6f8a",
    "positive": "#1b7a3a",
    "positive-soft": "#eaf4ee",
    "caution": "#8a5a00",
    "caution-soft": "#fbf2d0",
    "info": "#1f5fb8",
    "info-soft": "#e8eef8",
    "negative": "#b3261e",
    "negative-soft": "#f8e9e8",
}


def test_every_colour_a_kit_gives_is_kept_exactly(tmp_path):
    toml = KIT.replace('primary = "#7B2D8E"\n', "".join(f'{role} = "{value}"\n' for role, value in GIVEN.items()))
    brand = Brand.load(write_kit(tmp_path, toml))
    assert {role: brand.color(role) for role in GIVEN} == {role: value.upper() for role, value in GIVEN.items()}


def test_a_kit_without_a_secondary_colour_uses_its_primary(tmp_path):
    brand = Brand.load(write_kit(tmp_path))
    assert brand.color("secondary") == brand.color("primary") == "#7B2D8E"


def between(color: str, first: str, second: str) -> bool:
    """Each channel of `color` lies between the same channel of `first` and `second`."""
    return all(
        min(int(first[i : i + 2], 16), int(second[i : i + 2], 16))
        <= int(color[i : i + 2], 16)
        <= max(int(first[i : i + 2], 16), int(second[i : i + 2], 16))
        for i in (1, 3, 5)
    )


@pytest.mark.parametrize(
    ("role", "ends"),
    [
        pytest.param("surface", ("background", "#FFFFFF"), id="the surface is the page raised toward white"),
        pytest.param("sunken", ("background", "#000000"), id="the sunken ground is the page set toward the ink"),
        pytest.param("primary-soft", ("background", "primary"), id="the soft primary is the page tinted by it"),
        pytest.param("negative-soft", ("background", "negative"), id="a soft status is the page tinted by it"),
        pytest.param("text", ("#000000", "primary"), id="the text is the ink tinted by the primary"),
        pytest.param("text-muted", ("text", "background"), id="muted text is the text faded toward the page"),
        pytest.param("border", ("background", "text"), id="the border is the page moved toward the text"),
        pytest.param("border-strong", ("border", "text"), id="the strong border lies further toward the text"),
    ],
)
def test_a_derived_colour_lies_strictly_between_the_two_it_mixes(role, ends, tmp_path):
    brand = Brand.load(write_kit(tmp_path, with_colors('background = "#F0F0F0"')))
    first, second = (end if end.startswith("#") else brand.color(end) for end in ends)
    assert brand.color(role) not in (first, second)
    assert between(brand.color(role), first, second)


def channels(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def test_derived_status_colours_read_as_green_amber_blue_and_red(tmp_path):
    brand = Brand.load(write_kit(tmp_path))
    (pr, pg, pb), (cr, cg, cb), (ir, ig, ib), (nr, ng, nb) = (
        channels(brand.color(role)) for role in ("positive", "caution", "info", "negative")
    )
    assert pg > max(pr, pb)
    assert min(cr, cg) > cb
    assert cr > cg
    assert ib > max(ir, ig)
    assert nr > max(ng, nb)


def test_the_text_on_the_primary_is_white_on_a_dark_one_and_black_on_a_light_one(tmp_path):
    dark = Brand.load(write_kit(tmp_path / "dark"))
    light = Brand.load(write_kit(tmp_path / "light", KIT.replace("#7B2D8E", "#CC5500")))
    assert (dark.color("on-primary"), light.color("on-primary")) == ("#FFFFFF", "#000000")


def test_on_a_dark_page_derived_data_and_status_colours_are_lighter(tmp_path):
    light = Brand.load(write_kit(tmp_path / "light"))
    dark = Brand.load(
        write_kit(tmp_path / "dark", KIT.replace('primary = "#7B2D8E"', 'primary = "#9B59B6"\nbackground = "#121212"'))
    )
    pairs = [(dark.color(role), light.color(role)) for role in ("positive", "caution", "info", "negative")]
    pairs += list(zip(dark.color("series")[1:], light.color("series")[1:], strict=True))
    assert all(contrast(on_dark, "#000000") > contrast(on_light, "#000000") for on_dark, on_light in pairs)


HEX = st.integers(0, 0xFFFFFF).map(lambda n: f"#{n:06X}")
GROUNDS: list[ColorRole] = [
    "background",
    "surface",
    "sunken",
    "primary-soft",
    "positive-soft",
    "caution-soft",
    "info-soft",
    "negative-soft",
]


def readable(brand: Brand, mode: str = "light") -> bool:
    """Every text role reaches 4.5:1 on every ground, the text on the primary too, and status colours 3:1 on the
    background (a kit that fails one does not load; its graphics below 3:1 are in `lint`)."""
    statuses: list[ColorRole] = ["positive", "caution", "info", "negative"]
    pairs: list[tuple[ColorRole, ColorRole, float]] = [
        *((text, ground, 4.5) for text in ("text", "text-muted") for ground in GROUNDS),
        ("on-primary", "primary", 4.5),
        *((status, "background", 3.0) for status in statuses),
    ]
    return all(contrast(brand.color(role, mode), brand.color(on, mode)) >= least for role, on, least in pairs)


@given(primary=HEX, background=st.none() | HEX, mode=st.sampled_from(["light", "dark"]))
def test_any_primary_on_any_background_gives_a_readable_kit(primary, background, mode):
    """Black or white text reaches 4.5:1 on any background, so a kit giving only these two always loads (but a
    primary that is the paper's colour: the report's band, in the brand colour, would not show; a mid-tone paper may
    leave no room for five series colours that are told apart and 3:1 on it: the refusal says so). A primary too
    close to the paper to be seen where it is drawn (an icon, a ring, a first series colour) loads, and `lint` names
    each of those graphics, and only those."""
    lines = [f'primary = "{primary}"'] + ([f'background = "{background}"'] if background else [])
    toml = with_colors(*lines, mode="dark") if mode == "dark" else KIT.replace('primary = "#7B2D8E"', "\n".join(lines))
    with tempfile.TemporaryDirectory() as folder:
        # the paper is the given background, else what the kit derives: ask a kit of the same background
        stand_in = "#C9B6FF" if mode == "dark" else "#7B2D8E"  # a primary every derived colour holds
        paper = background or Brand.load(write_kit(Path(folder) / "paper", toml.replace(primary, stand_in))).color(
            "background", mode
        )
        assume(primary.casefold() not in (paper.casefold(), "#ffffff"))  # white: the plain look's paper
        refusal = ""
        try:
            brand = Brand.load(write_kit(Path(folder), toml))
        except BrandError as error:
            refusal = str(error)
    if refusal:
        event("refused")
        problems = refusal.split("\n")[1:] if "problems:" in refusal else [refusal]
        alike = (
            r"colors\.\w+\.series #\w{6} and #\w{6} are too alike .* \(derived, each held at 3:1 on that background\)"
        )
        assert all(re.search(alike, problem) for problem in problems), refusal
        assert background, refusal  # the built-in papers leave room for a palette
        return
    event("loaded")
    assert readable(brand, mode)
    assert len(brand.color("series", mode)) == 5
    faint = brand.lint(mode=mode)  # each names the primary: the graphic itself, or the circle it is a ring on
    assert all(primary.casefold() in problem.why.casefold() for problem in faint), faint


@given(
    primary=HEX,
    others=st.dictionaries(st.sampled_from(["background", "surface", "sunken", "text", "text-muted", "info"]), HEX),
)
def test_any_colours_give_a_readable_kit_or_name_a_pair_the_kit_gave(primary, others):
    """A refusal always names a failing pair that holds a colour the kit gave; the pairs derived from it (a muted text
    on a tint of a background that is the text's own colour) fail with it. A graphic (an icon, a link, the first series
    colour) too faint on its ground does not refuse: `lint` names it, and no derived series colour but the primary is
    among them."""
    toml = with_colors(*(f'{role} = "{value}"' for role, value in others.items())).replace("#7B2D8E", primary)
    brand: Brand | None = None
    refusal = ""
    with tempfile.TemporaryDirectory() as folder:
        try:
            brand = Brand.load(write_kit(Path(folder), toml))
        except BrandError as error:
            refusal = str(error)
    if brand is not None:
        event("loaded")
        assert readable(brand)
        assert not re.search(
            r"series\[[1-9]\] #\w{6} on background #\w{6} has contrast.*\(derived\)", str(brand.lint())
        )
    else:
        event("refused")
        pairs = re.findall(r"colors\.light\.([\w-]+) #\w{6} on ([\w-]+) ", refusal)
        if "cover.background is the paper's colour" in refusal:  # the band is the primary: the kit made it the paper's
            assert primary == others.get("background", primary), refusal  # given, else derived from the primary
            return
        alike = (
            "background" in others and "(derived, each held at 3:1 on that background)" in refusal
        )  # a mid-tone paper
        assert pairs or alike, refusal
        assert any(set(pair) & set(others) for pair in pairs) or alike, refusal


def test_loading_a_kit_twice_gives_equal_brands(tmp_path):
    folder = write_kit(tmp_path)
    first, second = Brand.load(folder), Brand.load(folder)
    assert first == second
    assert hash(first) == hash(second)
    assert first != THEME


# --- finding a kit ----------------------------------------------------------------------------------------------------


def install_kit(site: Path, name: str, package: str) -> None:
    """Install a made-up kit as a package would: the kit is the package's folder, registered as `name`."""
    write_kit(site / package)
    (site / package / "__init__.py").write_text("", encoding="utf-8")
    info = site / f"{package}-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {package}\nVersion: 1.0\n", encoding="utf-8")
    (info / "entry_points.txt").write_text(f"[tabard.brands]\n{name} = {package}\n", encoding="utf-8")


def test_an_installed_kit_loads_by_its_name(site):
    install_kit(site, "fernhill", "fernhill_kit")
    brand = Brand.load("fernhill")
    assert (brand.name, brand.folder) == ("Fernhill", site / "fernhill_kit")


def test_two_installed_kits_with_one_name_are_refused(site):
    install_kit(site, "fernhill", "fernhill_kit")
    install_kit(site, "fernhill", "fernhill_kit_two")
    with pytest.raises(BrandError, match="more than one installed kit"):
        Brand.load("fernhill")


def test_an_unknown_name_names_the_closest_kit(site):
    install_kit(site, "fernhill", "fernhill_kit")
    with pytest.raises(
        BrandError, match=r"brand 'fernhil' is not one of .*'fernhill', .*'tabard'; did you mean 'fernhill'"
    ):
        Brand.load("fernhil")


@pytest.mark.parametrize("source", [Path, str], ids=["a Path", "a string"])
def test_a_folder_loads_as_a_kit(source, tmp_path):
    assert Brand.load(source(write_kit(tmp_path))).name == "Fernhill"


def test_a_missing_folder_is_named(tmp_path):
    with pytest.raises(BrandError, match="no such kit folder"):
        Brand.load(f"{tmp_path}/missing")


def test_a_loaded_brand_is_used_as_it_is():
    assert Brand.load(THEME) is THEME


@pytest.mark.parametrize(
    ("environment", "name"),
    [
        pytest.param(None, "tabard", id="nothing set gives the built-in theme"),
        pytest.param("", "tabard", id="an empty variable is unset"),
        pytest.param("kit", "Fernhill", id="a folder"),
        pytest.param("tabard", "tabard", id="a name"),
    ],
)
def test_without_an_argument_tabard_brand_chooses(environment, name, tmp_path, monkeypatch):
    write_kit(tmp_path / "kit")
    if environment is not None:
        monkeypatch.setenv("TABARD_BRAND", str(tmp_path / environment) if environment == "kit" else environment)
    assert Brand.load().name == name


# --- asking a brand for what it holds ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ask", "message"),
    [
        pytest.param(lambda b: b.color("primry"), "role 'primry' .*did you mean 'primary'", id="a colour role"),
        pytest.param(lambda b: b.color("text", "drak"), "mode 'drak' .*did you mean 'dark'", id="a mode"),
        pytest.param(lambda b: b.size("captoin", "page"), "type element 'captoin' .*'caption'", id="a type element"),
        pytest.param(lambda b: b.size("body", "pages"), "medium 'pages' .*did you mean 'page'", id="a medium"),
        pytest.param(lambda b: b.space("gab", "slide"), "space 'gab' .*did you mean 'gap'", id="a space"),
        pytest.param(lambda b: b.font("monospace"), "font role 'monospace' .*did you mean 'mono'", id="a font role"),
        pytest.param(lambda b: b.logo("mrk"), "logo 'mrk' is not one of 'mark'; did you mean 'mark'", id="a logo"),
        pytest.param(lambda b: b.logo("mark", "on-dark"), "variant of logo 'mark' 'on-dark'", id="a logo variant"),
        pytest.param(lambda b: b.asset("team.jpg"), "has no assets", id="a kit without assets"),
        pytest.param(lambda b: b.style("tabel"), "element 'tabel' .*did you mean 'table'", id="a style's element"),
        pytest.param(lambda b: b.style("table", medium="pages"), "medium 'pages' .*'page'", id="a style's medium"),
        pytest.param(lambda b: b.style("table", "dark"), "has no dark mode", id="a style's mode"),
    ],
)
def test_a_misspelt_question_raises_at_once_naming_what_exists(ask, message, tmp_path):
    with pytest.raises(InvalidError, match=message):
        ask(Brand.load(write_kit(tmp_path)))


@pytest.mark.parametrize("suffix", [".png", ".jpg", ".jpeg", ".webp"])
def test_a_kits_logo_and_assets_may_be_raster_pictures(suffix, tmp_path):
    folder = write_kit(tmp_path, KIT.replace("logos/mark.svg", f"logos/mark{suffix}"))
    for path in (folder / "logos" / f"mark{suffix}", folder / "assets" / f"team{suffix}"):
        path.parent.mkdir(exist_ok=True)
        PILImage.new("RGB", (40, 20), "#7B2D8E").save(path, "JPEG" if suffix == ".jpg" else None)
    brand = Brand.load(folder)
    assert brand.logo("mark") == folder / "logos" / f"mark{suffix}"
    assert brand.asset(f"team{suffix}") == folder / "assets" / f"team{suffix}"


def test_a_kit_hands_out_its_logos_and_its_vector_assets(tmp_path):
    brand = Brand.load(write_kit(tmp_path, **{"assets/patterns/wave.svg": LOGO, "assets/cover.pdf": "%PDF-1.7"}))
    assert brand.logo("mark") == tmp_path / "logos" / "mark.svg"
    assert brand.asset("patterns/wave.svg") == tmp_path / "assets" / "patterns" / "wave.svg"
    assert brand.asset("cover.pdf") == tmp_path / "assets" / "cover.pdf"
    with pytest.raises(
        InvalidError, match=re.escape("asset 'wave.svg' is not one of 'cover.pdf', 'patterns/wave.svg'")
    ):
        brand.asset("wave.svg")


def test_a_kit_hands_out_its_icons_by_name_and_ground(tmp_path):
    toml = with_table(
        '[icons]\nhub = "icons/hub.svg"\nsensor = { on-light = "icons/s.svg", on-dark = "icons/s-dark.svg" }\n'
    )
    brand = Brand.load(write_kit(tmp_path, toml, **{f"icons/{name}.svg": LOGO for name in ("hub", "s", "s-dark")}))
    assert brand.icons == ("hub", "sensor")
    assert brand.icon("hub") == brand.icon("hub", "on-dark") == tmp_path / "icons" / "hub.svg"
    assert brand.icon("sensor", "on-dark") == tmp_path / "icons" / "s-dark.svg"
    with pytest.raises(InvalidError, match="icon 'hbu' is not one of 'hub', 'sensor'; did you mean 'hub'"):
        brand.icon("hbu")


def test_an_icon_may_be_a_logo_of_the_kit_in_its_place_among_the_icons(tmp_path):
    toml = KIT.replace('{ on-light = "logos/mark.svg" }', '"logos/mark.svg"')
    toml += '\n[icons]\nhub = "icons/hub.svg"\nmark = { logo = "mark" }\nsensor = "icons/s.svg"\n'
    brand = Brand.load(write_kit(tmp_path, toml, **{f"icons/{name}.svg": LOGO for name in ("hub", "s")}))
    assert brand.icons == ("hub", "mark", "sensor")
    assert brand.icon("mark") == brand.icon("mark", "on-dark") == tmp_path / "logos" / "mark.svg"


def test_an_icon_that_is_a_raster_logo_cannot_load(tmp_path):
    toml = KIT.replace('{ on-light = "logos/mark.svg" }', '"logos/mark.png"') + '\n[icons]\nhub = { logo = "mark" }\n'
    write_kit(tmp_path, toml)
    PILImage.new("RGB", (4, 4)).save(tmp_path / "logos" / "mark.png")
    with pytest.raises(BrandError, match=re.escape("icons.hub.on-light 'logos/mark.png' is not a .svg file")):
        Brand.load(tmp_path)


def test_the_built_in_theme_has_no_logos():
    with pytest.raises(InvalidError, match="brand 'tabard' has no logos"):
        THEME.logo("mark")


def test_the_built_in_theme_passes_its_own_checks_with_its_own_fonts():
    assert readable(THEME, "light")
    assert readable(THEME, "dark")
    families = {role: THEME.font(role).family for role in ("heading", "body", "mono")}
    assert families == {"heading": "Figtree", "body": "Figtree", "mono": "IBM Plex Mono"}


def test_a_font_role_is_named_by_its_family(tmp_path):
    brand = Brand.load(write_kit(tmp_path))
    assert (brand.font("body").family, brand.font("mono").family) == ("Lexend", "Courier Prime")
    assert brand.font("mono").files == (tmp_path / "fonts" / "Mono.ttf",)


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """A folder standing in for the system's fonts (`TABARD_FONT_PATHS`), Lexend installed in a folder inside it."""
    folder = tmp_path / "installed"
    (folder / "lexend").mkdir(parents=True)
    shutil.copyfile(SANS, folder / "lexend" / "Lexend.ttf")
    monkeypatch.setenv("TABARD_FONT_PATHS", str(folder))
    return folder


def test_a_font_role_may_name_an_installed_family(installed, tmp_path):
    brand = Brand.load(write_kit(tmp_path / "kit", KIT.replace('heading = "fonts/Sans.ttf"', 'heading = "lexend"')))
    assert brand.font("heading") == Font("Lexend", (installed / "lexend" / "Lexend.ttf",))


CONDENSED = FONTS / "courier-prime" / "CourierPrimeCondensed-Regular.ttf"
"""Courier Prime with narrower advances and a condensed width class: a cut of the design `MONO` is the regular of."""


def test_a_condensed_cut_and_the_regular_width_of_one_design_are_two_families(tmp_path):
    """Typst trims a style word from a family ("Courier Prime Condensed" is "Courier Prime"), so a kit that set its
    headings in a condensed cut and its mono in the regular width had one family for both and got whichever file the
    weight picked. Each role names its own family now, and a text set in it takes that cut's widths."""
    folder = write_kit(tmp_path, KIT.replace('heading = "fonts/Sans.ttf"', 'heading = "fonts/Condensed.ttf"'))
    shutil.copyfile(CONDENSED, folder / "fonts" / "Condensed.ttf")
    brand = Brand.load(folder)
    heading, mono = brand.font("heading"), brand.font("mono")
    assert (heading.family, mono.family) == ("Courier Prime Condensed", "Courier Prime")
    files = [*heading.files, *mono.files]
    narrow, wide = (
        measure([("Hamburgefonstiv", family, 20.0, 400)], files)[0][0] for family in (heading.family, mono.family)
    )
    assert narrow == pytest.approx(0.8 * wide, rel=0.01)  # the file's advances are 80 % of the regular's


def test_a_font_role_may_name_an_installed_condensed_family_and_one_that_is_not_there_fails(tmp_path, monkeypatch):
    fonts = tmp_path / "installed"
    fonts.mkdir()
    shutil.copyfile(CONDENSED, fonts / "Condensed.ttf")
    shutil.copyfile(MONO, fonts / "Regular.ttf")
    monkeypatch.setenv("TABARD_FONT_PATHS", str(fonts))
    named = KIT.replace('heading = "fonts/Sans.ttf"', 'heading = "Courier Prime Condensed"')
    assert Brand.load(write_kit(tmp_path / "kit", named)).font("heading") == Font(
        "Courier Prime Condensed", (fonts / "Condensed.ttf",)
    )
    missing = KIT.replace('heading = "fonts/Sans.ttf"', 'heading = "Courier Prime Narrow"')
    with pytest.raises(BrandError, match=r"fonts.heading: no font family 'Courier Prime Narrow' is installed"):
        Brand.load(write_kit(tmp_path / "other", missing))


def wordmark(family: str) -> str:
    """A logo that spells its name in `family`, by an attribute of its own and a style of another element."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 30"><text x="0" y="22" font-size="20" '
        f'font-family="{family}">Harbour</text><text x="0" y="29" font-size="6" style="fill:#333;font-family:{family}">'
        "est. 1990</text></svg>"
    )


def test_a_logos_text_is_set_in_the_kits_own_fonts(tmp_path):
    """An SVG text names a family; the kit's fonts are the only ones a page has, so the family must be one of them, in
    any of the three roles, among a list's others and by a generic (sans-serif) after it."""
    folder = write_kit(
        tmp_path,
        KIT.replace('heading = "fonts/Sans.ttf"', 'heading = "fonts/Condensed.ttf"'),
        **{"logos/mark.svg": wordmark("'Courier Prime Condensed', sans-serif")},
    )
    shutil.copyfile(CONDENSED, folder / "fonts" / "Condensed.ttf")
    brand = Brand.load(folder)
    files = [file for role in ("heading", "body", "mono") for file in brand.font(role).files]
    drawn = picture(wordmark("Courier Prime Condensed"), files, 96)
    assert "<path" in drawn.svg
    assert "<text" not in drawn.svg


def lockup(family: str, anchor: str, width: float, text: str = "Harbour") -> str:
    """A logo of one line of `text` set at 20 px in `family`, anchored at the `anchor` end of a viewBox `width` wide."""
    x = {"start": 0, "middle": width / 2, "end": width}[anchor]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 30"><text x="{x}" y="22" font-size="20" '
        f'text-anchor="{anchor}" font-family="{family}">{text}</text></svg>'
    )


@pytest.mark.parametrize("anchor", ["start", "middle", "end"])
@pytest.mark.parametrize(("slack", "fits"), [(-5, False), (2, True)], ids=["runs past the viewBox", "fits it"])
def test_a_logos_text_must_fit_inside_its_viewbox(anchor, slack, fits, tmp_path):
    """The kit font's own width of the text (measured as a page sets it) against the box the logo's viewBox gives it,
    whichever end the text is anchored at: a tag line cut by the viewBox shows only on the page."""
    probe = Brand.load(write_kit(tmp_path / "probe"))
    family = probe.font("body").family
    [(needs, _)] = measure([("Harbour", family, 20.0, 400)], probe.font_files)
    folder = write_kit(tmp_path / "kit", **{"logos/mark.svg": lockup(family, anchor, needs + slack)})
    if fits:
        Brand.load(folder)
        return
    with pytest.raises(BrandError) as failure:
        Brand.load(folder)
    message = str(failure.value)
    assert "logos.mark.on-light" in message
    assert "logos/mark.svg" in message
    assert "'Harbour'" in message
    assert "viewBox" in message


LOOKS = {
    "a style attribute": lambda family: (
        f"<text x='0' y='22' style='font-size:20px' font-family=\"{family}\">Harbour</text>"
    ),
    "a rule by element": lambda family: (
        f"<style>text{{font-size:20px}}</style><text x='0' y='22' font-family=\"{family}\">Harbour</text>"
    ),
    "a rule by class": lambda family: (
        f"<style>.big{{font-size:20px}}</style><text class='big' x='0' y='22' font-family=\"{family}\">Harbour</text>"
    ),
    "a size inherited from a group": lambda family: (
        f"<g font-size='20'><text x='0' y='22' font-family=\"{family}\">Harbour</text></g>"
    ),
    "a family from a rule": lambda family: (
        f"<style>text{{font-family:'{family}'}}</style><text x='0' y='22' font-size='20'>Harbour</text>"
    ),
    "a family inherited from a group": lambda family: (
        f"<g font-family=\"{family}\"><text x='0' y='22' font-size='20'>Harbour</text></g>"
    ),
    "a group's scale": lambda family: (
        f"<g transform='scale(2)'><text x='0' y='11' font-size='10' font-family=\"{family}\">Harbour</text></g>"
    ),
    "spans": lambda family: (
        f"<text x='0' y='22' font-size='20' font-family=\"{family}\"><tspan>Har</tspan><tspan>bour</tspan></text>"
    ),
}


@pytest.mark.parametrize("look", LOOKS)
@pytest.mark.parametrize(("slack", "fits"), [(-5, False), (2, True)], ids=["runs past the viewBox", "fits it"])
def test_a_logos_text_is_measured_as_it_is_drawn_whatever_gives_its_size_and_family(look, slack, fits, tmp_path):
    """A text sized and set in a family by CSS, inheritance or a transform, not only by its own attributes, is cut by
    the viewBox when its drawn width passes it: the kit font's width of "Harbour" at 20 units is the box."""
    probe = Brand.load(write_kit(tmp_path / "probe"))
    family = probe.font("body").family
    [(needs, _)] = measure([("Harbour", family, 20.0, 400)], probe.font_files)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {needs + slack} 30">{LOOKS[look](family)}</svg>'
    folder = write_kit(tmp_path / "kit", **{"logos/mark.svg": svg})
    if fits:
        Brand.load(folder)
        return
    with pytest.raises(BrandError, match="runs past the viewBox") as failure:
        Brand.load(folder)
    assert "'Harbour'" in str(failure.value)


@pytest.mark.parametrize(
    ("text", "named"),
    [
        pytest.param("<style>text{font-family:'Saira Condensed'}</style><text>Harbour</text>", True, id="a rule"),
        pytest.param("<g style='font-family:Saira Condensed'><text>Harbour</text></g>", True, id="a group's style"),
        pytest.param(
            "<rect width='4' height='4' font-family='Saira Condensed'/><text>Harbour</text>", False, id="a shape"
        ),
    ],
)
def test_a_logos_text_family_is_the_one_it_is_drawn_in(text, named, tmp_path):
    """A family a rule or a group gives a text is the text's; one set on an element that draws no text is nothing."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 30">{text}</svg>'
    folder = write_kit(tmp_path, **{"logos/mark.svg": svg})
    if not named:
        Brand.load(folder)
        return
    with pytest.raises(BrandError, match="'Saira Condensed'"):
        Brand.load(folder)


@pytest.mark.parametrize("family", ["Saira Condensed", "'Saira Condensed', Arial, sans-serif"])
def test_a_logos_text_in_a_family_the_kit_lacks_fails_at_load_naming_the_logo_and_the_family(family, tmp_path):
    folder = write_kit(tmp_path, **{"logos/mark.svg": wordmark(family)})
    with pytest.raises(BrandError) as failure:
        Brand.load(folder)
    message = str(failure.value)
    assert "logos.mark.on-light" in message
    assert "logos/mark.svg" in message
    assert "'Saira Condensed'" in message


def test_a_family_not_installed_fails_at_load_naming_it(installed, tmp_path):
    folder = write_kit(tmp_path / "kit", KIT.replace('heading = "fonts/Sans.ttf"', 'heading = "Nonesuch Sans"'))
    with pytest.raises(BrandError, match=r"fonts.heading: no font family 'Nonesuch Sans' is installed"):
        Brand.load(folder)


def test_a_family_installed_only_in_a_collection_fails_at_load_naming_it(installed, tmp_path):
    (installed / "lexend" / "Lexend.ttf").rename(installed / "lexend" / "Lexend.ttc")  # a collection by its name
    folder = write_kit(tmp_path / "kit", KIT.replace('heading = "fonts/Sans.ttf"', 'heading = "Lexend"'))
    with pytest.raises(BrandError, match=r"fonts.heading: 'Lexend' is installed only in font collections"):
        Brand.load(folder)


def test_a_variable_font_whose_default_is_not_regular_cannot_load(tmp_path):
    """Typst draws regular-weight text in an SVG image (a chart, a diagram) with a variable font's default instance;
    variable Figtree's is Light (300). Lexend, variable with its default at 400, loads (the kits above)."""
    folder = write_kit(tmp_path, LEVEL_ONE.replace("fonts/Sans.ttf", "fonts/Figtree[wght].ttf"))
    shutil.copyfile(FONTS / "figtree" / "Figtree[wght].ttf", folder / "fonts" / "Figtree[wght].ttf")
    with pytest.raises(BrandError) as failure:
        Brand.load(folder)
    message = str(failure.value)
    assert "2 problems" in message
    assert "fonts.body: fonts/Figtree[wght].ttf is a variable font whose default weight is 300, not 400" in message
    assert "give static weights" in message


def ink(png: bytes) -> int:
    """The dark pixels (every colour channel below half) of an 8-bit RGB or RGBA PNG, decoded as ISO/IEC 15948 says:
    the IDAT chunks inflated, each scanline unfiltered (none, sub, up, average, Paeth)."""
    width, height, depth, color = struct.unpack(">IIBB", png[16:26])
    assert (depth, color) in ((8, 2), (8, 6)), "an 8-bit RGB or RGBA PNG"
    channels = 3 if color == 2 else 4
    chunks, at = [], 8
    while at < len(png):
        length, kind = struct.unpack(">I4s", png[at : at + 8])
        if kind == b"IDAT":
            chunks.append(png[at + 8 : at + 8 + length])
        at += 12 + length
    raw, stride = zlib.decompress(b"".join(chunks)), width * channels
    above, dark = bytearray(stride), 0
    for row in range(height):
        start = row * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride):
            left = line[i - channels] if i >= channels else 0
            corner = above[i - channels] if i >= channels else 0
            guess = left + above[i] - corner
            paeth = min((left, above[i], corner), key=lambda v: abs(guess - v))  # ties: left, above, corner
            line[i] = (line[i] + (0, left, above[i], (left + above[i]) // 2, paeth)[kind]) & 0xFF
        dark += sum(max(line[x : x + 3]) < 128 for x in range(0, stride, channels))
        above = line
    return dark


SAMPLE = "Quarterly revenue grew in every region"


@pytest.mark.parametrize("weight", [400, 600, 700])
def test_the_built_in_theme_draws_svg_text_at_the_weight_it_asks(weight):
    """Text in an SVG image (as charts and diagrams are drawn) makes as much ink as the same text set by Typst itself at
    that weight, the oracle: Typst's own text follows the weight."""
    font = THEME.font("body")
    page = "#set page(width: auto, height: auto, margin: 6pt, fill: white)\n"
    native = f'#text(font: "{font.family}", size: 40pt, weight: {weight})[{SAMPLE}]'
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900pt" height="56pt" viewBox="0 0 900 56">'
        f'<text x="0" y="42" font-family="{font.family}" font-size="40" font-weight="{weight}">{SAMPLE}</text></svg>'
    )
    drawn = {
        name: ink(
            typeset("main.typ", {"main.typ": (page + body).encode(), "t.svg": svg.encode()}, font.files).png(72)[0]
        )
        for name, body in (("native", native), ("svg", '#image("t.svg")'))
    }
    assert drawn["svg"] == pytest.approx(drawn["native"], rel=0.05), drawn


# --- levels, styles, every problem at once, replace, discovery --------------------------------------------------------

LEVEL_ONE = """\
name = "Fernhill"

[colors.light]
primary = "#7B2D8E"

[fonts]
heading = "fonts/Sans.ttf"
body = "fonts/Sans.ttf"
"""


@pytest.mark.parametrize(
    ("toml", "families"),
    [
        pytest.param(LEVEL_ONE, ("Lexend", "Lexend", "IBM Plex Mono"), id="a primary and two fonts"),
        pytest.param(LEVEL_ONE.split("[fonts]")[0], ("Figtree", "Figtree", "IBM Plex Mono"), id="a primary alone"),
    ],
)
def test_a_level_one_kit_is_complete_with_the_built_in_theme_filling_the_rest(toml, families, tmp_path):
    brand = Brand.load(write_kit(tmp_path, toml))
    assert tuple(brand.font(role).family for role in ("heading", "body", "mono")) == families
    assert brand.size("body", "slide") == THEME.size("body", "slide")
    assert brand.style("table").header == brand.color("sunken")


def test_a_style_names_roles_and_type_elements_that_resolve_for_a_mode_and_a_medium(tmp_path):
    toml = with_colors('primary = "#C9A8FF"', mode="dark") + (
        '\n[table]\nheader = "sunken"\nheader-text = "text"\nstripes = false\nsize = "caption"\n'
    )
    brand = Brand.load(write_kit(tmp_path, toml))
    for mode, medium in (("light", "page"), ("dark", "slide")):
        table = brand.style("table", mode, medium)
        assert (table.header, table.header_text) == (brand.color("sunken", mode), brand.color("text", mode))
        assert (table.stripes, table.size) == (False, brand.size("caption", medium))
    assert brand.style("note").warning == (brand.color("caution"), brand.color("caution-soft"))


def test_every_problem_in_a_kit_is_named_in_one_error(tmp_path):
    toml = KIT.replace("[logos]", "[logo]").replace('"#7B2D8E"', '"purple"') + '\n[table]\nsize = "huge"\n'
    with pytest.raises(BrandError) as failure:
        Brand.load(write_kit(tmp_path, toml))
    message = str(failure.value)
    assert message.startswith(f"{tmp_path / 'tabard.toml'}: 3 problems:")
    assert "key 'logo'" in message
    assert "colors.light.primary 'purple' is not a colour" in message
    assert "table.size 'huge' is not one of" in message


def test_replace_lays_changes_over_the_kit_and_checks_them(tmp_path):
    brand = Brand.load(write_kit(tmp_path))
    changed = brand.replace({"table": {"stripes": True}, "colors": {"light": {"secondary": "#1D6F8A"}}})
    assert (changed.style("table").stripes, brand.style("table").stripes) == (True, False)
    assert changed.color("secondary") == "#1D6F8A"
    assert changed.color("primary") == brand.color("primary")
    with pytest.raises(BrandError, match=r"table key 'stripe-s' .*did you mean 'stripes'"):
        brand.replace({"table": {"stripe-s": False}})


def test_a_kits_plain_keys_are_laid_over_it_in_its_plain_look(tmp_path):
    brand = Brand.load(write_kit(tmp_path, with_table("[plain.table]\nstripes = true\n")))
    assert (brand.plain.style("table").stripes, brand.style("table").stripes) == (True, False)
    assert brand.plain.color("primary") == brand.color("primary")
    assert brand.plain.plain == brand.plain, "the plain look is its own plain look"


def test_plain_keys_a_kit_leaves_out_come_from_the_built_in_theme(tmp_path):
    brand = Brand.load(write_kit(tmp_path))
    assert brand.plain.page.title == THEME.plain.page.title
    assert brand.plain.color("background") == THEME.plain.color("background")
    assert brand.plain.art["page"] == THEME.plain.art["page"]


@pytest.fixture
def repository(tmp_path, monkeypatch):
    """A made-up repository root (it holds `.git`), the working directory set to a folder deep inside it."""
    root = tmp_path / "outer" / "repo"
    (root / ".git").mkdir(parents=True)
    (root / "reports" / "q3").mkdir(parents=True)
    monkeypatch.chdir(root / "reports" / "q3")
    return root


def test_the_nearest_kit_up_from_the_working_directory_is_used(repository):
    write_kit(repository / "reports")
    assert Brand.load().folder == repository / "reports"


def test_the_search_stops_at_the_repository_root(repository):
    write_kit(repository.parent)  # outside the repository
    assert Brand.load().name == "tabard"


def test_tabard_brand_wins_over_a_kit_found_on_the_way_up(repository, monkeypatch):
    write_kit(repository)
    monkeypatch.setenv("TABARD_BRAND", "tabard")
    assert Brand.load().name == "tabard"


# --- a kit's logos as PNG files and one sheet ------------------------------------------------------------------------

FULL = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 40"><rect width="200" height="40" fill="#FF0000"/></svg>'
)
MARK_DARK = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" fill="#FFFFFF"/></svg>'
)
MARK_LIGHT = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" fill="#0000FF"/></svg>'
)
LOGOS = KIT.replace(
    '[logos]\nmark = { on-light = "logos/mark.svg" }\n',
    '[logos]\nfull = "logos/full.svg"\nmark = { on-light = "logos/mark-light.svg", on-dark = "logos/mark-dark.svg" }\n',
)


def logo_kit(folder: Path) -> Brand:
    """A kit with a full logo for every ground (red, 200 by 40) and a mark of each variant (blue, white; 40 by 40)."""
    files = {"logos/full.svg": FULL, "logos/mark-light.svg": MARK_LIGHT, "logos/mark-dark.svg": MARK_DARK}
    return Brand.load(write_kit(folder, LOGOS, **files))


def test_save_logos_writes_each_logo_variant_as_a_png_the_size_of_its_viewbox(tmp_path):
    brand = logo_kit(tmp_path / "kit")
    written = brand.save_logos(tmp_path / "out" / "logos", ppi=96)  # a user unit is a pixel at 96 ppi
    names = sorted(path.name for path in written)
    assert names == [
        "full-on-dark.png",
        "full-on-light.png",
        "logo-sheet.png",
        "mark-on-dark.png",
        "mark-on-light.png",
    ]
    assert all(path.parent == tmp_path / "out" / "logos" and path.is_file() for path in written)
    expected = {
        "full-on-light.png": ((200, 40), (255, 0, 0)),
        "mark-on-light.png": ((40, 40), (0, 0, 255)),
        "mark-on-dark.png": ((40, 40), (255, 255, 255)),
    }
    for path in written:
        if path.name in expected:
            size, color = expected[path.name]
            with PILImage.open(path) as image:
                assert image.size == size
                assert image.convert("RGB").getpixel((size[0] // 2, size[1] // 2)) == color


def test_a_logo_png_has_no_paper_behind_it(tmp_path):
    """A logo to hand out sits on a web page or an email of any colour: what the drawing leaves empty is transparent."""
    round_mark = MARK_LIGHT.replace('<rect width="40" height="40"', '<circle cx="20" cy="20" r="18"')
    files = {"logos/full.svg": FULL, "logos/mark-light.svg": round_mark, "logos/mark-dark.svg": MARK_DARK}
    brand = Brand.load(write_kit(tmp_path / "kit", LOGOS, **files))
    mark = next(path for path in brand.save_logos(tmp_path / "out", ppi=96) if path.name == "mark-on-light.png")
    with PILImage.open(mark) as image:
        rgba = image.convert("RGBA")
        assert rgba.getpixel((0, 0)) == (0, 0, 0, 0), "the corner, outside the circle"
        assert rgba.getpixel((20, 20)) == (0, 0, 255, 255), "the circle, opaque"


def test_the_logo_sheet_shows_every_variant_on_the_ground_it_is_made_for(tmp_path):
    brand = logo_kit(tmp_path / "kit")
    sheet = next(path for path in brand.save_logos(tmp_path / "out", ppi=96) if path.name == "logo-sheet.png")
    with PILImage.open(sheet) as image:
        colors = {rgb for _, rgb in image.convert("RGB").getcolors(maxcolors=1_000_000) or ()}
        assert image.convert("RGB").getpixel((0, 0)) == tuple(
            int(brand.color("background")[n : n + 2], 16) for n in (1, 3, 5)
        )
    assert {(255, 0, 0), (0, 0, 255), (255, 255, 255)} <= colors, "the full logo, and the mark on each ground"


def test_a_raster_logo_is_copied_as_it_is(tmp_path):
    png = tmp_path / "mark.png"
    PILImage.new("RGB", (8, 8), (10, 200, 30)).save(png)
    folder = write_kit(tmp_path / "kit", KIT.replace("logos/mark.svg", "logos/mark.png"))
    shutil.copyfile(png, folder / "logos" / "mark.png")
    written = Brand.load(folder).save_logos(tmp_path / "out")
    assert (tmp_path / "out" / "mark-on-light.png").read_bytes() == png.read_bytes()
    assert tmp_path / "out" / "logo-sheet.png" in written


def test_a_kit_without_logos_has_none_to_save(tmp_path):
    folder = write_kit(tmp_path / "kit", KIT.replace('[logos]\nmark = { on-light = "logos/mark.svg" }\n', ""))
    with pytest.raises(InvalidError, match="has no logos"):
        Brand.load(folder).save_logos(tmp_path / "out")


def test_a_kit_names_the_math_font_tabard_ships_without_a_copy_of_it(tmp_path):
    kit = KIT.replace('body = "fonts/Sans.ttf"', 'body = "fonts/Sans.ttf"\nmath = "tabard:STIXTwoMath-Regular.otf"')
    folder = write_kit(tmp_path / "kit", kit)
    brand = Brand.load(folder)
    assert brand.font("math") == THEME.font("math")
    assert not list(folder.rglob("STIXTwo*"))


def test_a_kit_without_a_math_table_uses_the_built_in_math_font(tmp_path):
    brand = Brand.load(write_kit(tmp_path / "kit"))
    assert brand.font("math") == THEME.font("math")
    assert brand.font("math").family == "STIX Two Math"
    assert brand.font("math").files[0] in brand.font_files
