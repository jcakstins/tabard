"""Formats through the public contract: the catalogue's sizes, a size written by hand, and the turn to landscape or
portrait.

Oracles are the standards themselves, not the catalogue's table: ISO 216's rules (A0 is one square metre with sides in
the ratio of the square root of two; each next size halves the one before, rounded down to the millimetre; B is the
geometric mean of neighbouring A sizes), inches times 25.4 for the ANSI sizes, and PowerPoint's slides measured in
inches.
"""

import math

import pytest
from pypdf import PdfReader

import tabard as tb
from tabard import formats

INCH = 25.4  # millimetres: the international inch
POINTS = 72 / INCH  # points per millimetre: a point is 1/72 inch


def _halved(size: tuple[int, int]) -> tuple[int, int]:
    """ISO 216: the next size is the last folded across its long side, each side rounded down to the millimetre."""
    width, height = size
    return height // 2, width


def _iso_series(first: tuple[int, int]) -> list[tuple[int, int]]:
    sizes = [first]
    for _ in range(8):
        sizes.append(_halved(sizes[-1]))
    return sizes


def test_the_a_series_halves_from_a0_a_square_metre_with_sides_in_root_two():
    a0 = (round(1000 / 2**0.25), round(1000 * 2**0.25))  # w * h = 1 m^2, h / w = sqrt 2: 841 by 1189 mm
    for n, size in enumerate(_iso_series(a0)):
        assert tb.FORMATS[f"a{n}"] == size


def test_the_b_series_halves_from_b0_a_metre_wide():
    # B0 is the geometric mean of A0 and the size twice as large (1189 by 1682): 1000 by 1414 mm
    b0 = (1000, round(1000 * 2**0.5))
    for n, size in enumerate(_iso_series(b0)):
        assert tb.FORMATS[f"b{n}"] == size


@pytest.mark.parametrize(
    ("name", "inches"),
    [
        pytest.param("us-letter", (8.5, 11), id="ANSI A letter"),
        pytest.param("us-legal", (8.5, 14), id="legal"),
        pytest.param("tabloid", (11, 17), id="ANSI B tabloid"),
        pytest.param("ledger", (17, 11), id="ANSI B ledger is tabloid turned"),
        pytest.param("arch-c", (18, 24), id="ARCH C, an 18 by 24 in poster"),
        pytest.param("arch-d", (24, 36), id="ARCH D"),
        pytest.param("arch-e", (36, 48), id="ARCH E"),
        pytest.param("us-business-card", (3.5, 2), id="US business card"),
        pytest.param("us-postcard", (6, 4), id="US postcard"),
        pytest.param("16:9", (40 / 3, 7.5), id="PowerPoint Widescreen"),
        pytest.param("4:3", (10, 7.5), id="PowerPoint Standard"),
        pytest.param("16:10", (12, 7.5), id="16:10 at the slides' height"),
    ],
)
def test_sizes_set_in_inches_are_their_inches_in_millimetres(name, inches):
    assert tb.FORMATS[name] == pytest.approx((inches[0] * INCH, inches[1] * INCH), abs=1e-9)


def test_slides_share_one_height_so_their_type_reads_alike():
    for name in ("16:9", "16:10", "4:3"):
        width, height = tb.FORMATS[name]
        across, up = (int(part) for part in name.split(":"))
        assert height == pytest.approx(7.5 * INCH)
        assert width / height == pytest.approx(across / up)


@pytest.mark.parametrize(
    ("name", "size"),
    [
        pytest.param("c4", (229, 324), id="ISO 269 C4 holds A4 flat"),
        pytest.param("c5", (162, 229), id="C5 holds A4 folded once"),
        pytest.param("c6", (114, 162), id="C6 holds A4 folded twice"),
        pytest.param("dl", (110, 220), id="DL holds A4 folded in three"),
        pytest.param("business-card", (85, 55), id="the European business card"),
        pytest.param("id-1", (85.60, 53.98), id="ISO/IEC 7810 ID-1, a bank card"),
        pytest.param("postcard", (148, 105), id="A6 landscape"),
    ],
)
def test_cards_and_envelopes_are_their_standard_sizes(name, size):
    assert tb.FORMATS[name] == pytest.approx(size)


def test_every_envelope_holds_the_a_sheet_it_is_made_for():
    for envelope, sheet in (("c4", "a4"), ("c5", "a5"), ("c6", "a6")):
        assert all(e > s for e, s in zip(tb.FORMATS[envelope], tb.FORMATS[sheet], strict=True))


@pytest.mark.parametrize(
    ("value", "size"),
    [
        pytest.param("a4", (210, 297), id="a name"),
        pytest.param("A4", (210, 297), id="any case"),
        pytest.param("a4 landscape", (297, 210), id="turned to landscape"),
        pytest.param("a4 portrait", (210, 297), id="portrait as named"),
        pytest.param("business-card portrait", (55, 85), id="a card turned upright"),
        pytest.param("85x55 mm", (85, 55), id="millimetres"),
        pytest.param("85 x 55mm", (85, 55), id="spaces as you like"),
        pytest.param("3.5x2 in", (3.5 * INCH, 2 * INCH), id="inches"),
        pytest.param("100x50 mm portrait", (50, 100), id="a size turned"),
        pytest.param("50x50 mm landscape", (50, 50), id="a square stays"),
    ],
)
def test_a_format_is_a_name_or_a_size_and_may_be_turned(value, size, tmp_path):
    deck = tb.Deck("Sizes", format=value)
    deck.slide("A slide of that size")
    deck.save(tmp_path / "sizes.pdf")
    box = PdfReader(tmp_path / "sizes.pdf").pages[0].mediabox
    assert (float(box.width), float(box.height)) == pytest.approx((size[0] * POINTS, size[1] * POINTS), abs=0.01)


@pytest.mark.parametrize(
    ("value", "match"),
    [
        pytest.param("a44", r"format 'a44' is not one of .*did you mean 'a4'", id="a name names the closest"),
        pytest.param("a4 sideways", r"format 'a4 sideways'", id="only landscape or portrait turns"),
        pytest.param("0x55 mm", r"format '0x55 mm'.*above 0", id="a side above zero"),
        pytest.param("85x55 cm", r"format '85x55 cm'", id="mm or in"),
    ],
)
def test_a_format_that_is_neither_names_the_closest(value, match):
    with pytest.raises(tb.InvalidError, match=match):
        tb.Deck("Sizes", format=value)


def test_every_name_is_its_own_format_and_none_is_a_turn_of_another_but_two_standard_names():
    turned = {(height, width): name for name, (width, height) in tb.FORMATS.items()}
    twins = {
        tuple(sorted((name, turned[size])))
        for name, size in tb.FORMATS.items()
        if size in turned and size[0] != size[1]
    }  # a square is its own turn
    # ANSI B is tabloid upright and ledger across; a postcard is A6 across; any other turn is "<name> landscape"
    assert twins == {("ledger", "tabloid"), ("a6", "postcard")}
    assert len(set(tb.FORMATS.values())) == len(tb.FORMATS), "one name per size"
    assert all(math.isfinite(side) and side > 0 for size in tb.FORMATS.values() for side in size)


# --- pixels: a pixel is a point, 1/72 in ------------------------------------------------------------------------------

SOCIAL = {  # name: width and height in pixels, as the post is made
    "social-square": (1080, 1080),
    "social-portrait": (1080, 1350),
    "social-story": (1080, 1920),
    "social-link": (1200, 630),
}


@pytest.mark.parametrize(("name", "pixels"), SOCIAL.items())
def test_the_social_formats_are_their_pixels_at_a_point_to_the_pixel(name, pixels):
    assert tb.FORMATS[name] == pytest.approx((pixels[0] * INCH / 72, pixels[1] * INCH / 72), abs=1e-9)


def test_a_size_in_px_is_a_size_in_points():
    assert formats.size("1080x1350 px") == pytest.approx((1080 * INCH / 72, 1350 * INCH / 72), abs=1e-9)
    assert formats.points("1080x1350 px") == (1080, 1350)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param("1080x1080 px", True, id="a size in px"),
        pytest.param("social-story", True, id="a named pixel format"),
        pytest.param("Social-Link landscape", True, id="any case, turned"),
        pytest.param("a4", False, id="paper"),
        pytest.param("85x55 mm", False, id="millimetres"),
        pytest.param("3.5x2 in", False, id="inches"),
    ],
)
def test_a_format_in_pixels_is_known_by_its_unit_or_its_name(value, expected):
    assert formats.in_pixels(value) is expected
