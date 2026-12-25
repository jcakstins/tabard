"""A brand kit, loaded and checked: colours by role and mode, fonts, type sizes, spacing, logos, assets, page options
and slide layouts.

A kit is a folder holding `tabard.toml` and the files it names, by paths relative to the folder (docs/design.md, "Brand
kits"). It is checked once, when it loads; a kit that fails a check cannot be used, and the `BrandError` names the
file, the key and the value; a graphic below 3:1 on its ground is no such failure: the kit loads and `Brand.lint` names
it. Colours a mode does not give are derived from those it does, by the rules and the named
parameters below; a colour the kit gives is kept exactly. Type, space and layout values a kit leaves out come from the
built-in `tabard` theme's file. A kit's slide layouts are tabard's own, then each pack's it names, then each of its own
folders' (`[layout]`), a later one replacing an earlier one of the same name, less those it hides; each read and checked
by `layouts`.

Dependency direction: the style layer. It imports `engine` (to read font files), `layouts`, `errors` and `problems`.
"""

import ast
import base64
import colorsys
import dataclasses
import functools
import inspect
import itertools
import json
import math
import os
import re
import struct
import textwrap
import tomllib
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Mapping, Sequence
from dataclasses import Field, dataclass, field, fields
from importlib import metadata, resources
from pathlib import Path
from types import MappingProxyType
from typing import Any, ClassVar, Literal, TypeVar, cast, get_args, overload
from xml.sax.saxutils import escape

from . import engine, formats, layouts
from .errors import BrandError, FontError, InvalidError, unknown
from .layouts import BODY, FLOW, REGULAR, TITLES, VARIANTS, Art, Layout, Names, Problems
from .problems import FAINT_GRAPHIC, Problem
from .problems import Problems as ProblemList

__all__ = [
    "Brand",
    "CardStyle",
    "ChartStyle",
    "CodeStyle",
    "ColorRole",
    "CoverStyle",
    "DiagramStyle",
    "Font",
    "MetricStyle",
    "NoteStyle",
    "Page",
    "RunningStyle",
    "Style",
    "TableStyle",
    "TextStyle",
    "contrast",
    "foreign_families",
    "mix",
    "variant",
    "view_box",
]

# --- the vocabulary ---------------------------------------------------------------------------------------------------

ColorRole = Literal[
    "background",
    "surface",
    "sunken",
    "border",
    "border-strong",
    "text",
    "text-muted",
    "primary",
    "on-primary",
    "primary-soft",
    "secondary",
    "positive",
    "positive-soft",
    "caution",
    "caution-soft",
    "info",
    "info-soft",
    "negative",
    "negative-soft",
]
ROLES: tuple[str, ...] = (*get_args(ColorRole), "series")
STATUS = ("positive", "caution", "info", "negative")
MODES = ("light", "dark")
MEDIA = ("page", "slide")
TYPE_ELEMENTS = ("display", "title", "heading", "body", "caption", "label", "table")
LEVELS = ("h1", "h2", "h3", "h4", "h5", "h6")
"""The heading levels, top first: a size may name one (`heading_size`) wherever it names a type element."""
SIZES = (*TYPE_ELEMENTS, *LEVELS)
SPACES = ("margin", "gap", "section", "pad", "band", "cell", "radius", "rule", "logo")
FONT_ROLES = ("heading", "body", "mono", "math")
LOGO_VARIANTS = VARIANTS
LOGO_PPI = 288.0
"""The resolution `Brand.save_logos` draws an SVG logo at: three pixels to an SVG unit (a unit is a pixel at 96 ppi)."""
SHEET_TILE = (360, 120)
"""A tile of the logo sheet, in pixels: the ground one logo variant is shown on."""
SHEET_PAD = 24
"""The space round and between the logo sheet's tiles, in pixels; a logo sits inset by half of it in its tile."""
SHEET_LABEL = 14
"""The size of the label under each tile of the logo sheet, in pixels."""
RASTER_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
"""The media types of the pictures a logo may be besides an SVG, for a data URI."""
LEGEND_PLACES = ("right", "top", "bottom", "left")
"""Where a chart's legend may sit, beside its plot (as Vega-Lite's legend `orient` names them)."""
LOGO_PLACES = ("top-left", "top-right", "bottom-left", "bottom-right", "none")
CLEAR = "none"
"""A ground that is no colour: what is under it shows through."""
RUNNING = ("quiet", "full")
FILLED = ("primary", "positive", "caution", "info", "negative")
"""The roles that have a `-soft` fill."""

KIT_FILE = "tabard.toml"
"""The file that makes a folder a brand kit."""
FONT_PATHS = "TABARD_FONT_PATHS"
"""The environment variable naming the folders a kit's installed font families are looked for in, instead of the
system's font folders: folders separated by the path separator (`os.pathsep`)."""
FONT_FILES = (".ttf", ".otf")
"""What a font file of a kit may be; a font role names a file by its path, any other value an installed family."""
SHARED_FONTS = Path(__file__).parent / "fonts"
"""The fonts that ship with tabard outside any kit, each stored once: a kit's font path `tabard:Name.otf` names the file
`Name.otf` here (STIX Two, shared by the built-in theme and `journal-ieee`)."""
SHARED_FONT_PREFIX = "tabard:"
"""What a kit's font path starts with to name a file of `SHARED_FONTS`."""
ENVIRONMENT = "TABARD_BRAND"
"""The environment variable naming the brand to use when a call names none: a kit folder or a kit's name."""
ENTRY_POINTS = "tabard.brands"
"""The entry point group an installed kit registers under: its name is the kit's name, its value a package whose folder
is the kit."""
PACKS = "tabard.layouts"
"""The entry point group an installed layout pack registers under: its name is the pack's name, its value a package
whose folder holds its layout files."""
LAYOUT_FOLDER = ".tabard/layouts"
"""Where a kit's own layouts are when its `[layout] paths` names no folder: read when it exists."""
BUILT_IN = MappingProxyType(
    {kit.parent.name: kit.parent for kit in sorted((Path(__file__).parent / "kits").glob(f"*/{KIT_FILE}"))}
)
"""The themes that ship with tabard, kits by name (each a folder of `kits/`): `tabard`, used when nothing names
another, and the others a call names (`brand="larchmere"`)."""
THEME = BUILT_IN["tabard"]
"""The kit whose fonts, type, space, layout and element styles fill what another kit leaves out."""

# --- the rules a kit must keep ----------------------------------------------------------------------------------------

MIN_TEXT_CONTRAST = 4.5
"""The least contrast text needs on what it sits on: WCAG 2.x success criterion 1.4.3 (contrast, level AA) for body
text. Applies to `text` and `text-muted` on every ground, and to `on-primary` on `primary`."""
MIN_MARK_CONTRAST = 3.0
"""The least contrast a graphic needs on what it sits on: WCAG 2.x success criterion 1.4.11 (non-text contrast), for
what a reader needs to understand the content. Applies to `positive`, `caution`, `info` and `negative` on `background`
(they mark things: icons, bars, changes: a kit below it does not load), and to each `series` colour on `background` and
the pairs of `SEEN` (a kit below it loads, and `Brand.lint` names each)."""


HEX = re.compile(r"#[0-9A-Fa-f]{6}")
SVG_ROOT = "{http://www.w3.org/2000/svg}svg"
SVG_STYLE = "{http://www.w3.org/2000/svg}style"
ICON_SUFFIXES = (".svg",)
"""What a kit's icon may be: vector, drawn into a diagram's own SVG."""
NUMBER = re.compile(r"[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")
"""A number as SVG writes one (SVG 2, "number")."""
RASTERS: Mapping[str, str] = MappingProxyType(
    {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
)
"""The raster pictures a kit may hold (a logo, art), by suffix: each format's media type. Vector (SVG) stays the better
choice: it is sharp at any size."""
PIXELS_PER_PX = 2
"""How many of a raster picture's pixels make one CSS pixel when it is drawn as an SVG (`as_svg`): Office's fallback
picture is drawn at 192 ppi (`outputs.ooxml.PNG_PPI`), two pixels to a CSS pixel, so there it keeps its own pixels."""
PICTURES = (".svg", *RASTERS)
"""What a logo or a piece of art may be."""
ASSET_SUFFIXES = (*PICTURES, ".pdf")
"""What a file of a kit's `assets/` folder may be."""
WHITE, BLACK = "#FFFFFF", "#000000"


# --- colour arithmetic ------------------------------------------------------------------------------------------------


def _rgb(color: str) -> tuple[float, float, float]:
    """`#RRGGBB` as three channels from 0 to 1."""
    return int(color[1:3], 16) / 255, int(color[3:5], 16) / 255, int(color[5:7], 16) / 255


def _hex(red: float, green: float, blue: float) -> str:
    """Three channels from 0 to 1 as `#RRGGBB`."""
    return "#" + "".join(f"{round(channel * 255):02X}" for channel in (red, green, blue))


def _linear(channel: float) -> float:
    """An sRGB channel decoded to linear light (IEC 61966-2-1; WCAG 2.x writes the threshold 0.03928, which gives the
    same value for every 8-bit channel).

    Returns:
        The linear value, 0 to 1.
    """
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def _luminance(color: str) -> float:
    """Relative luminance (WCAG 2.x, ITU-R BT.709 primaries): 0 for black, 1 for white."""
    red, green, blue = map(_linear, _rgb(color))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first: str, second: str) -> float:
    """The WCAG 2.x contrast ratio of two `#RRGGBB` colours; order does not matter.

    Returns:
        The ratio, from 1 (the same) to 21 (black on white).
    """
    lighter, darker = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _lab(color: str) -> tuple[float, float, float]:
    """CIELAB (D65 white, 2° observer) of an sRGB colour, through CIE XYZ (IEC 61966-2-1 matrix)."""
    red, green, blue = map(_linear, _rgb(color))
    x = (0.4124 * red + 0.3576 * green + 0.1805 * blue) / 0.95047
    y = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    z = (0.0193 * red + 0.1192 * green + 0.9505 * blue) / 1.08883

    def f(t: float) -> float:  # CIE 15: the cube root, linear below (6/29)^3
        return t ** (1 / 3) if t > (6 / 29) ** 3 else t / (3 * (6 / 29) ** 2) + 4 / 29

    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def _distance(first: str, second: str) -> float:
    """CIE76 colour difference ΔE*ab: the straight-line distance in CIELAB."""
    return math.dist(_lab(first), _lab(second))


def variant(color: str) -> str:
    """The variant of a logo or a piece of art made for a ground of `color`: `on-dark` when white reads better on it
    than black does, else `on-light`.

    Returns:
        The variant's name.
    """
    return "on-dark" if contrast(WHITE, color) > contrast(BLACK, color) else "on-light"


def mix(color: str, toward: str, share: float) -> str:
    """`color` moved `share` (0 to 1) of the way to `toward`, channel by channel in sRGB: also `toward` drawn at opacity
    `share` over `color`.

    Returns:
        The colour, `#RRGGBB`.
    """
    return _hex(*(a + (b - a) * share for a, b in zip(_rgb(color), _rgb(toward), strict=True)))


def _hls(color: str, *, turn: float, lightness: float, saturation: float) -> str:
    """`color` with its hue turned by `turn` of the wheel, at the given HLS lightness and saturation."""
    hue, _, _ = colorsys.rgb_to_hls(*_rgb(color))
    return _hex(*colorsys.hls_to_rgb((hue + turn) % 1, lightness, saturation))


def _steps(start: float, stop: float, step: float) -> list[float]:
    """Shares from `start` to `stop`, both included, about `step` apart."""
    count = round(abs(stop - start) / step)
    return [start + (stop - start) * step / count for step in range(count + 1)] if count else [start]


def _first(color: str, toward: str, shares: Sequence[float], keeps: Callable[[str], bool]) -> str:
    """`color` moved toward `toward` by the first of `shares` for which `keeps` holds.

    Returns:
        That colour, else `color` moved by the last share (the kit's check then names the pair).
    """
    for share in shares:
        candidate = mix(color, toward, share)
        if keeps(candidate):
            return candidate
    return mix(color, toward, shares[-1])


# --- the values a brand hands out -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Font:
    """The font of one role (heading, body, mono or math): the family it is set by, and its files (in the kit, or in the
    built-in theme for a role the kit leaves out)."""

    family: str  # noqa: V107  (public: the writers set text by it)
    files: tuple[Path, ...]


@dataclass(frozen=True)
class Page:
    """The page options of `[page]` in `tabard.toml`: named arrangements whose sizes and spaces come from the rest of
    the file."""

    paper: str
    """The paper of a report, as a format (`formats`): a4, us-letter, "a5 landscape", "6x9 in", ..."""
    title: str
    """The report's title block: plain (set on the paper), band (a band across the page in `[cover]`'s colours) or
    cover (a first page of its own in `[cover]`'s colours, the title block at its foot, the content from the next): the
    page layout `report-<title>` of a report's first page (`layouts`)."""
    running: str
    """The running text beside the content, from the second page on: quiet (the page number below) or full (the title
    above; the author and the page number below): the page layout `report-<running>` of a report's later pages."""
    logo: str
    """Where the kit's first logo sits on every page, and on every slide whose layout places it nowhere else: top-left,
    top-right, bottom-left, bottom-right or none."""
    figure_shrink: float
    """A report's figure or image that does not fit at the foot of a page is drawn again (an image, scaled in its shape)
    to fill the room left there when that room is at least this share (0 to 1) of its height with its caption, and its
    text stays at or above the minimum; else it moves whole to the next page. 1: never drawn shorter."""
    empty: float
    """A report's table that would move whole to the next page and leave more than this share (0 to 1) of the page it
    left empty splits there instead; a figure or image that does is a problem, naming the room left and its height.
    1: never."""
    lead_in: int
    """A paragraph that leads into what follows it (ends with a colon, or comes just before a table, figure or image)
    stays on that one's page when it is at most this many lines, as a heading does; a longer one stays where it is.
    0: none. A Word file marks every such paragraph keep-with-next, whatever its length: Word lays it out itself."""
    columns: int
    """How many columns a report's content runs in under its title block and summary, which span the page: 1 for one
    (a report's `columns=` overrides it; a report that names a `layout=` has columns only from `columns=`). A figure,
    image, table or equation made with `wide=True` spans them all."""
    gutter: float
    """The space between columns, in millimetres."""
    measure: float
    """How many characters a line of running text holds: a report's paragraphs, lists, quotes and headings run at most
    this wide, centred in the text's width (`Brand.measure_width` gives the width in millimetres). Typography puts a
    comfortable line at 45 to 75 characters (Bringhurst: 66), and WCAG 1.4.8 (AAA) asks for at most 80. Figures, images,
    tables, metrics, cards, columns, equations and code keep the text's whole width; a measure wider than the text
    leaves it as wide as it is. A report in several columns is not narrowed: its column is the measure."""

    @property
    def layouts(self) -> tuple[str, str]:
        """The page layouts of a report that names none (`Brand.pages`): its first page's, `report-<title>`, and its
        later pages', `report-<running>`."""
        return f"report-{self.title}", f"report-{self.running}"


# --- what the theme file decides: element styles and the derivation of colours ----------------------------------------
# Each type's fields are the keys of its section in tabard.toml (`_` written `-`); no field has a default in code, so
# the built-in theme's file gives every one and fills what a kit leaves out. A field's kind says what its value is:
ROLE = MappingProxyType({"kind": "role"})  # a colour role; a style resolves it to `#RRGGBB`
PAINT = MappingProxyType({"kind": "paint"})  # a role, or a colour `#RRGGBB` (one in every mode); a style resolves it
GROUND = MappingProxyType({"kind": "ground"})  # a role, or none (clear); a style resolves it to `#RRGGBB` or None
FILL = MappingProxyType({"kind": "fill"})  # a role with a -soft fill (FILLED); a style resolves it to (colour, fill)
SIZE = MappingProxyType({"kind": "size"})  # a type element or a heading level (SIZES); a style resolves it to points
FLAG = MappingProxyType({"kind": "flag"})  # true or false
TEXT = MappingProxyType({"kind": "text"})  # text, as written; empty: none
COLOR = MappingProxyType({"kind": "color"})  # a colour, `#RRGGBB`
SHARE = MappingProxyType({"kind": "share"})  # a number from 0 to 1
DEGREES = MappingProxyType({"kind": "degrees"})  # a hue on the colour wheel, 0 to 360
COUNT = MappingProxyType({"kind": "count"})  # a whole number, 1 or more
CITATION_FORMS = ("style", "superscript", "brackets")
CITATION_FORM = MappingProxyType({"kind": "citation-form"})  # how a numbered citation style's numbers are set
AMOUNT = MappingProxyType({"kind": "amount"})  # a number, 0 or more
EMS = MappingProxyType({"kind": "amount"})  # a length in ems of the element's text size: a number, 0 or more
WEIGHT = MappingProxyType({"kind": "weight"})  # a font weight, 100 (thin) to 900 (black); 400 is regular, 700 bold
PLACE = MappingProxyType({"kind": "place"})  # where a chart's legend sits: one of LEGEND_PLACES
FONT = MappingProxyType({"kind": "font"})  # a font role: heading, body or mono
SLANT = MappingProxyType({"kind": "slant"})  # upright or slanted text: normal or italic, as CSS font-style names them
CURVE = MappingProxyType({"kind": "curve"})  # a cubic Bézier easing, [x1, y1, x2, y2] with x1 and x2 from 0 to 1


@dataclass(frozen=True)
class TextStyle:
    """How prose looks ([text]): its text, headings, links, captions, quotes and rules."""

    color: str = field(metadata=ROLE)
    """The colour of body text."""
    heading: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of headings."""
    link: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of links (they are underlined too)."""
    muted: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of quieter text: captions, quotes, the meta lines of a title block."""
    rule: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of a horizontal rule."""
    size: float = field(metadata=SIZE)
    """The size of body text."""
    heading_size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of a top-level heading; lower levels step down the scale, never below `size`."""
    caption_size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of a caption under a table, a figure or an image."""
    heading_weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by writers through Brand.style)
    """The weight of headings."""
    strong_weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by writers through Brand.style)
    """The weight of strong text (`**strong**`)."""
    line_spacing: float = field(metadata=AMOUNT)  # noqa: V107  (read by writers through Brand.style)
    """The space between two lines of a paragraph, as a share of the text size."""
    heading_line_spacing: float = field(metadata=AMOUNT)  # noqa: V107  (read by writers through Brand.style)
    """The space between two lines of a heading or a title, as a share of its size."""
    title_gap: float = field(metadata=EMS)  # noqa: V107  (read by writers through Brand.style)
    """The space between a box's title and its text (a card's, a note's), in ems of the text's size: more than the
    space between two of its lines (`line-spacing`), so the title reads as the text's head."""
    READABLE: ClassVar = (
        ("color", "@background"),
        ("heading", "@background"),
        ("link", "@background"),
        ("muted", "@background"),
    )


@dataclass(frozen=True)
class QuoteStyle:
    """How a quote looks ([quote]): Markdown's `> ...`, in a report or on a slide; set large and ruled, a pull quote."""

    color: str = field(metadata=ROLE)
    """The colour of its text."""
    size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of its text."""
    font: str = field(metadata=FONT)  # noqa: V107  (read by writers through Brand.style)
    """The font role its text is set in."""
    weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by writers through Brand.style)
    """The weight of its text."""
    style: str = field(metadata=SLANT)  # noqa: V107  (read by writers through Brand.style)
    """Whether its text is upright (normal) or italic."""
    rule: str | None = field(metadata=GROUND)  # noqa: V107  (read by writers through Brand.style)
    """The colour of a line down its left side, or none."""
    READABLE: ClassVar = (("color", "@background"),)


@dataclass(frozen=True)
class CodeStyle:
    """How code looks ([code]), inline and in blocks."""

    color: str = field(metadata=ROLE)
    """The colour of code."""
    background: str = field(metadata=ROLE)
    """The fill behind a code block."""
    size: float = field(metadata=SIZE)
    """The size of code."""
    READABLE: ClassVar = (("color", "background"),)


@dataclass(frozen=True)
class ReferencesStyle:
    """How the reference list looks ([references]): `references()`'s entries, in a report and a deck."""

    size: float = field(metadata=SIZE)
    """The size of the entries (an academic document sets them a step smaller: `caption`)."""
    number: str = field(metadata=ROLE)
    """The colour of an entry's number or label (`[1]`); the entry's text keeps the text colour."""
    hanging: bool = field(metadata=FLAG)  # noqa: V107  (read by writers through Brand.style)
    """Whether the lines after the first of an entry with no number (author-date) start indented, by
    `blocks.ENTRY_HANG`. A numbered entry always has its label column (`Paragraph.column`) and hangs under its text."""
    READABLE: ClassVar = (("number", "@background"),)


@dataclass(frozen=True)
class TableStyle:
    """How a table looks ([table]): its header row, its cells, and stripes on every other row when `stripes`."""

    header: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The fill of the header row."""
    header_text: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of the header row's text."""
    text: str = field(metadata=ROLE)
    """The colour of cell text."""
    stripes: bool = field(metadata=FLAG)  # noqa: V107  (read by writers through Brand.style)
    """Whether every other row is filled with `stripe`."""
    stripe: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The fill of a striped row."""
    border: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of the rules between rows."""
    size: float = field(metadata=SIZE)
    """The size of cell and header text."""
    accent: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of a `tb.cell` with `tone="accent"`: the brand's `secondary`. The accent and the status tones
    (`success`, `warning`, `danger`) are marks, not checked as text (the status roles keep 3:1 on `background`, as
    marks do); `muted` is checked as text."""
    muted: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of a `tb.cell` with `tone="muted"`."""
    success: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of a `tb.cell` with `tone="success"`."""
    warning: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of a `tb.cell` with `tone="warning"`."""
    danger: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of a `tb.cell` with `tone="danger"`."""
    header_weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by writers through Brand.style)
    """The weight of the header row's text."""
    split_rows: int = field(metadata=COUNT)
    """The fewest rows a report's table leaves on a page when it must split across pages (it repeats its header on
    each); a table that fits on one page is never split."""
    READABLE: ClassVar = (
        ("header_text", "header"),
        ("text", "stripe"),
        ("text", "@background"),
        ("muted", "@background"),
    )


@dataclass(frozen=True)
class NoteStyle:
    """How a note looks ([note]): each kind's colour (the note's outline) and fill, its text and title sizes."""

    info: tuple[str, str] = field(metadata=FILL)  # noqa: V107  (read by writers through Brand.style)
    """An info note's (colour, fill)."""
    success: tuple[str, str] = field(metadata=FILL)  # noqa: V107  (read by writers through Brand.style)
    """A success note's (colour, fill)."""
    warning: tuple[str, str] = field(metadata=FILL)  # noqa: V107  (read by writers through Brand.style)
    """A warning note's (colour, fill)."""
    danger: tuple[str, str] = field(metadata=FILL)  # noqa: V107  (read by writers through Brand.style)
    """A danger note's (colour, fill)."""
    text: str = field(metadata=ROLE)
    """The colour of a note's text."""
    size: float = field(metadata=SIZE)
    """The size of a note's text."""
    title_size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of a note's title."""
    title_weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by writers through Brand.style)
    """The weight of a note's title."""
    READABLE: ClassVar = tuple(("text", kind) for kind in ("info", "success", "warning", "danger"))


@dataclass(frozen=True)
class MetricStyle:
    """How a metric looks ([metric]): its tile, value, label and change."""

    background: str = field(metadata=ROLE)
    """The fill of the tile."""
    border: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of the tile's outline."""
    value: str = field(metadata=ROLE)
    """The colour of the value."""
    label: str = field(metadata=ROLE)
    """The colour of the label."""
    change: str = field(metadata=ROLE)
    """The colour of the change."""
    value_size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of the value."""
    label_size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of the label and the change."""
    value_weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by writers through Brand.style)
    """The weight of the value."""
    READABLE: ClassVar = (("value", "background"), ("label", "background"), ("change", "background"))


@dataclass(frozen=True)
class CardStyle:
    """How a card looks ([card]): its box, title and text."""

    background: str = field(metadata=ROLE)
    """The fill of the card."""
    border: str = field(metadata=ROLE)  # noqa: V107  (read by writers through Brand.style)
    """The colour of the card's outline."""
    title: str = field(metadata=ROLE)
    """The colour of the title."""
    text: str = field(metadata=ROLE)
    """The colour of the text."""
    title_size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of the title."""
    size: float = field(metadata=SIZE)
    """The size of the text."""
    title_weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by writers through Brand.style)
    """The weight of the title."""
    READABLE: ClassVar = (("title", "background"), ("text", "background"))


@dataclass(frozen=True)
class CoverStyle:
    """How a report's title block looks ([cover]): its sizes, the rule over its title, and its colours when it is a
    band or a cover (`[page] title`; a plain one is set in `[text]`'s heading and muted colours on the paper). A
    deck's cover is a layout."""

    background: str = field(metadata=PAINT)
    """The fill of a band, and of a cover page: the kit's `primary` unless it says otherwise. A role changes with the
    mode; a colour `#RRGGBB` is the same in both, for a cover whose art keeps it dark (or light) in either."""
    title: str = field(metadata=PAINT)
    """The colour of the title on a band or a cover: a role, or a colour as `background`."""
    text: str = field(metadata=PAINT)
    """The colour of the subtitle, author and date on a band or a cover: a role, or a colour as `background`."""
    rule: str | None = field(metadata=GROUND)  # noqa: V107  (read by writers through Brand.style)
    """The colour of a short hairline over the title, or none."""
    rule_length: float = field(metadata=SHARE)  # noqa: V107  (read by writers through Brand.style)
    """The rule's length, as a share of the title block's width."""
    title_size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of the title."""
    subtitle_size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of the subtitle."""
    size: float = field(metadata=SIZE)
    """The size of the author and the date."""
    title_weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by writers through Brand.style)
    """The weight of the title."""
    READABLE: ClassVar = (("title", "background"), ("text", "background"))


@dataclass(frozen=True)
class RunningStyle:
    """How the running text beside the content looks ([running]): the title, author and page number that
    `[page] running` places, and a slide's number."""

    text: str = field(metadata=ROLE)
    """The colour of the running text."""
    size: float = field(metadata=SIZE)
    """The size of the running text."""
    footer: str = field(metadata=TEXT)  # noqa: V107  (read by writers through Brand.style)
    """A line at the foot of every slide of a deck (the bottom left): a notice, an address; none when empty. A deck's
    own `footer` replaces it."""
    READABLE: ClassVar = (("text", "@background"),)


@dataclass(frozen=True)
class DiagramStyle:
    """How a diagram looks ([diagram]): its nodes, boxes and links. Lengths are in ems of `size`, the label size, so a
    diagram keeps its proportions on a page and on a slide."""

    background: str | None = field(metadata=GROUND)
    """The ground the diagram is drawn on: a role, or none (clear: the slide or the page, and its art, show through)."""
    node: str = field(metadata=ROLE)
    """The fill of a node."""
    node_border: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The outline of a node."""
    text: str = field(metadata=ROLE)
    """The colour of a node's label."""
    detail: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The colour of a node's detail line."""
    icon: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The colour of an icon: at least 3:1 on its tile (`icon-fill`), as a graphic (WCAG 1.4.11)."""
    icon_fill: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The fill of the square tile behind an icon."""
    highlight: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The colour of a highlighted node's outline and icon, and of a highlighted link: at least 3:1 on the ground, a
    box and an icon's tile (WCAG 1.4.11)."""
    highlight_fill: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The fill of a highlighted node."""
    box: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The fill of a box that groups nodes."""
    box_border: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The outline of a box."""
    box_label: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The colour of a box's title."""
    link: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The colour of a link and its arrow: at least 3:1 on the ground and on a box (WCAG 1.4.11)."""
    link_label: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The colour of a link's label."""
    tooltip: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The ground of the box an HTML page shows when a reader points at a node or a link with a tooltip; its text is
    in `text`."""
    control: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The icons of the buttons an HTML page shows on a diagram to zoom in, zoom out and fit it again; each button is
    a tile (`tile`, `icon-size`) in `node`, outlined in `node-border`."""
    control_off: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The icon of such a button while it does nothing: previous and next while a diagram's scenes play. An inactive
    control, so no contrast is asked of it (WCAG 1.4.3)."""
    focus: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The ring round what has the keyboard's focus in HTML (a node, a button, the drawing): at least 3:1 against what
    is round it, the ground, a live band and the focus tint (WCAG 1.4.11, checked when the kit loads), thin and
    rounded."""
    focus_ground: str = field(metadata=ROLE)  # noqa: V107  (read by the diagram through Brand.style)
    """The soft tint a drawing takes while the keyboard has focus on it, behind its ring."""
    live_ground: str | None = field(metadata=GROUND)  # noqa: V107  (read by the diagram through Brand.style)
    """The ground of a live drawing's band on an HTML page (a report's, an embed's), on screen only, so a reader sees
    where the drawing is: a role, or none (no ground). Only where `background` is none; never printed, never in PDF,
    PNG or Office."""
    live_edge: str | None = field(metadata=GROUND)  # noqa: V107  (read by the diagram through Brand.style)
    """The hairline (`line` wide) around a live drawing's band on an HTML page, on screen only: a role, or none."""
    size: float = field(metadata=SIZE)
    """The size of a node's label; every length below is in ems of it."""
    detail_size: float = field(metadata=SIZE)  # noqa: V107  (read by the diagram through Brand.style)
    """The size of a node's detail line."""
    link_size: float = field(metadata=SIZE)  # noqa: V107  (read by the diagram through Brand.style)
    """The size of a link's label."""
    box_size: float = field(metadata=SIZE)  # noqa: V107  (read by the diagram through Brand.style)
    """The size of a box's title."""
    weight: int = field(metadata=WEIGHT)
    """The weight of node labels and box titles."""
    detail_weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by the diagram through Brand.style)
    """The weight of detail lines and link labels."""
    padding: float = field(metadata=EMS)
    """The space inside a node, around its icon and text."""
    tile: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The side of the square tile behind an icon."""
    icon_size: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The side of an icon, centred in its tile."""
    gap: float = field(metadata=EMS)
    """The space between an icon's tile and the text beside it."""
    leading: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The space between one line of text and the next (a label and its detail)."""
    radius: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The corner radius of a node; a tile's corners are rounded in proportion."""
    line: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The width of a node's and a box's outline."""
    node_width: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The least width of a node, so short labels still make even rows."""
    box_padding: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The space inside a box, around its title and nodes."""
    box_radius: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The corner radius of a box."""
    link_line: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The width of a link."""
    highlight_line: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The width of a highlighted link and of a highlighted node's outline."""
    bend: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The radius a link turns its corners with."""
    arrow: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The length of an arrowhead."""
    arrow_width: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The width of an arrowhead at its base."""
    dash: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The length of a dash of a dashed link, and of the gap after it."""
    node_gap: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The space between two nodes side by side, across the flow."""
    layer_gap: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The space between one step of the flow and the next."""
    label_layer_gap: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The space between one step of the flow and the next in a diagram whose links carry labels: a label sits between
    the steps with this space on either side of it, so a labelled step takes about `layer_gap` and its label."""
    link_gap: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The space between two links running side by side, and between a link and a node it passes; a link's step
    shorter than half of it is straightened."""
    label_gap: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """The space around a link's label, on the patch that clears the link behind it."""
    margin: float = field(metadata=EMS)
    """The space around the whole diagram."""
    halo: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """How far the halo of what a scene brings reaches past its outline: the part's outline traced this much wider
    each side, in `highlight`, under it, while that scene shows (a link is drawn in `highlight` at its own width)."""
    enter: float = field(metadata=AMOUNT)  # noqa: V107  (read by the diagram through Brand.style)
    """How long a node or a box a scene brings takes to fade and grow in, in milliseconds (in HTML, unless the reader
    asks for less motion, and in a GIF)."""
    draw: float = field(metadata=AMOUNT)  # noqa: V107  (read by the diagram through Brand.style)
    """How long a link a scene brings takes to draw itself from its source to its target, in milliseconds, after the
    link before it starts (`draw_stagger`)."""
    draw_stagger: float = field(metadata=AMOUNT)  # noqa: V107  (read by the diagram through Brand.style)
    """How long after the start of one link a scene brings the next starts, in milliseconds: links draw in sequence,
    overlapping, so the one reaching its target is the cue that the next has begun."""
    draw_easing: tuple[float, float, float, float] = field(metadata=CURVE)  # noqa: V107  (read by the diagram)
    """How a link draws: a cubic Bézier curve's control points, slow in and slow out (`[diagram] draw-easing`)."""
    flow_dash: float = field(metadata=EMS)  # noqa: V107  (read by the diagram through Brand.style)
    """While a diagram's scenes play, the links of the scene shown carry dashes this long, as far apart, that move
    towards the link's target (in HTML, unless the reader asks for less motion, and in a GIF)."""
    flow_speed: float = field(metadata=AMOUNT)  # noqa: V107  (read by the diagram through Brand.style)
    """How fast those dashes move, in ems a second."""
    frame_rate: float = field(metadata=AMOUNT)  # noqa: V107  (read by the diagram through Brand.style)
    """How many frames a second a GIF of a diagram's scenes has while what a scene brings comes in and its links
    flow."""
    READABLE: ClassVar = (
        ("text", "node"),
        ("detail", "node"),
        ("text", "highlight_fill"),
        ("detail", "highlight_fill"),
        ("box_label", "box"),
        ("link_label", "background"),
        ("link_label", "box"),
        ("link_label", "live_ground"),
        ("text", "tooltip"),
        ("control", "node"),
    )


@dataclass(frozen=True)
class ChartStyle:
    """How a chart looks ([chart]): a Vega-Lite chart (an Altair chart or a spec) and a `tb.chart()` matplotlib figure.
    Grid lines run across the value axes only, never across categories; an axis line shows on the other axes. The
    series colours are the mode's `series` role. Lengths are in ems of `size`, the label size, so a chart keeps its
    proportions on a page and on a slide."""

    text: str = field(metadata=ROLE)
    """The colour of the chart's title and of text marks."""
    label: str = field(metadata=ROLE)
    """The colour of axis and legend labels and titles."""
    axis: str = field(metadata=ROLE)  # noqa: V107  (read by the chart through Brand.style)
    """The colour of axis lines and ticks."""
    grid: str = field(metadata=ROLE)  # noqa: V107  (read by the chart through Brand.style)
    """The colour of grid lines."""
    gridlines: bool = field(metadata=FLAG)  # noqa: V107  (read by the chart through Brand.style)
    """Whether grid lines run across the value axes."""
    ticks: bool = field(metadata=FLAG)  # noqa: V107  (read by the chart through Brand.style)
    """Whether axes draw tick marks at their labels."""
    label_angle: float = field(metadata=AMOUNT)  # noqa: V107  (read by the chart through Brand.style)
    """How far the labels of a category axis across the chart turn, in degrees clockwise: 0 upright, 270 reading up."""
    tooltip: str = field(metadata=ROLE)  # noqa: V107  (read by the chart through Brand.style)
    """The fill of the box a live chart in an HTML page shows a mark's values in; its text is `text`, its outline
    `grid`."""
    ramp_start: str = field(metadata=ROLE)  # noqa: V107  (read by the chart through Brand.style)
    """The colour of the smallest value where colour shows a quantity (a heat map, a colour scale)."""
    ramp_end: str = field(metadata=ROLE)  # noqa: V107  (read by the chart through Brand.style)
    """The colour of the largest value where colour shows a quantity: at least 3:1 on the page (WCAG 1.4.11)."""
    size: float = field(metadata=SIZE)
    """The size of axis and legend labels and titles; every length below is in ems of it."""
    title_size: float = field(metadata=SIZE)  # noqa: V107  (read by the chart through Brand.style)
    """The size of the chart's own title (a document's caption is set apart from the chart)."""
    title_weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by the chart through Brand.style)
    """The weight of the chart's title."""
    weight: int = field(metadata=WEIGHT)
    """The weight of axis and legend labels and titles."""
    aspect: float = field(metadata=AMOUNT)  # noqa: V107  (read by the chart through Brand.style)
    """A chart's height as a share of its width where its place sets no height and the chart sets none itself (a
    chart of categories along its height takes `step` per category instead)."""
    line: float = field(metadata=EMS)  # noqa: V107  (read by the chart through Brand.style)
    """The width of a line mark."""
    point: float = field(metadata=EMS)  # noqa: V107  (read by the chart through Brand.style)
    """The width of a point mark."""
    bar_radius: float = field(metadata=EMS)  # noqa: V107  (read by the chart through Brand.style)
    """The corner radius at the end of a bar."""
    step: float = field(metadata=EMS)  # noqa: V107  (read by the chart through Brand.style)
    """The room one category takes along an axis of categories (a bar and the space beside it)."""
    rule: float = field(metadata=EMS)  # noqa: V107  (read by the chart through Brand.style)
    """The width of axis lines, ticks and grid lines."""
    legend: str = field(metadata=PLACE)  # noqa: V107  (read by the chart through Brand.style)
    """Where a Vega-Lite chart's legend sits beside its plot: right, top, bottom or left (a matplotlib figure keeps the
    legend where its plot puts it)."""
    tick_gap: float = field(metadata=EMS)  # noqa: V107  (read by the chart through Brand.style)
    """The room a value axis gives each labelled tick: an axis gets as many ticks as its length has room for, and Vega
    rounds the step between them to a round number (1, 2 or 5 times a power of ten), so a few more or fewer."""
    padding: float = field(metadata=EMS)
    """The space around the whole chart."""
    axis_title_gap: float = field(metadata=EMS)  # noqa: V107  (read by the chart through Brand.style)
    """The space between an axis's labels and its title: more than between two lines of text, so the title does not
    read as one more line of labels."""
    READABLE: ClassVar = (("text", "@background"), ("label", "@background"), ("text", "tooltip"))


@dataclass(frozen=True)
class MarkerStyle:
    """How a callout marker on an image looks ([marker]): a filled circle holding its label, with a ring round it where
    the picture is busy and, for a marker with a target, a leader line to the point it names. Lengths are in ems of
    `size`."""

    fill: str = field(metadata=ROLE)
    """The fill of the circle, and the colour of the legend's badges."""
    text: str = field(metadata=ROLE)
    """The colour of the label in the circle."""
    size: float = field(metadata=SIZE)
    """The size of the label; a crowded image draws it smaller, never below the brand's `minimum` type size."""
    weight: int = field(metadata=WEIGHT)  # noqa: V107  (read by writers through Brand.style)
    """The weight of the label."""
    diameter: float = field(metadata=EMS)  # noqa: V107  (read by writers through Brand.style)
    """The width of the circle."""
    line: float = field(metadata=EMS)  # noqa: V107  (read by writers through Brand.style)
    """The width of the ring and of the leader line, and the least gap between two circles' rings: circles that would
    be nearer are drawn smaller."""
    ring: str | None = field(metadata=GROUND)  # noqa: V107  (read by writers through Brand.style)
    """The colour of the ring round the circle, which keeps it apart from the picture; at least 3:1 against the circle
    (WCAG 1.4.11); none: no ring."""
    leader: str | None = field(metadata=GROUND)  # noqa: V107  (read by writers through Brand.style)
    """The colour of the leader line to a marker's target, and of the dot that ends it; none: a marker with a target
    shows no line."""
    READABLE: ClassVar = (("text", "fill"),)


@dataclass(frozen=True)
class SlideStyle:
    """What every slide layout shares ([slide]); a layout decides the rest, the slide number is `[running]`'s, the text
    and headings `[text]`'s."""

    title_size: float = field(metadata=SIZE)  # noqa: V107  (read by writers through Brand.style)
    """The size of a slide's title where its layout sets none."""
    equation_size: float = field(metadata=SIZE)  # noqa: V107  (read by the deck through Brand.style)
    """The size of a display equation on a slide: the slide's focus, set larger than its body text."""
    body_position: float = field(metadata=SHARE)  # noqa: V107  (read by writers through Brand.style)
    """Where content set in the middle of an area (a short body under its title) sits in the room it leaves: 0 at the
    top, 0.5 in the middle, 1 at the bottom."""
    figure_share: float = field(metadata=SHARE)  # noqa: V107  (read by the deck through Brand.style)
    """The share of a body's width a figure takes when it sits beside text; the text takes the rest."""
    rule_length: float = field(metadata=SHARE)
    """The length of an area's rule (the hairline over its content), as a share of the area's width, where its layout
    sets none."""
    logo_clear: float = field(metadata=AMOUNT)  # noqa: V107  (read by the layout through Brand.style)
    """The least space between the logo, in its margin, and the content, in millimetres: the content box moves in on
    the logo's side when the margin leaves less."""
    READABLE: ClassVar = ()


@dataclass(frozen=True)
class MotionStyle:
    """How an HTML slideshow brings a slide in ([motion]): each piece (each area of its layout, a body item by item)
    fades in and rises a little, one after another. Nothing moves for a reader whose system asks for reduced motion.
    Also how long a diagram's scene shows while its scenes play (`scene`)."""

    duration: float = field(metadata=AMOUNT)  # noqa: V107  (read by writers through Brand.style)
    """How long one piece takes to come in, in milliseconds."""
    stagger: float = field(metadata=AMOUNT)  # noqa: V107  (read by writers through Brand.style)
    """How long after the piece before it each piece starts, in milliseconds."""
    rise: float = field(metadata=AMOUNT)  # noqa: V107  (read by writers through Brand.style)
    """How far a piece rises as it comes in, in millimetres on the slide."""
    easing: tuple[float, float, float, float] = field(metadata=CURVE)  # noqa: V107  (read by writers through Brand.style)
    """The pace of the motion: a cubic Bézier curve's control points `[x1, y1, x2, y2]`, as CSS `cubic-bezier()`
    takes them (x1 and x2 from 0 to 1)."""
    scene: float = field(metadata=AMOUNT)  # noqa: V107  (read by the diagram through Brand.style)
    """How long a diagram's scene shows while its scenes play, in milliseconds: in HTML once a reader presses play, in
    a GIF always (its whole first frame twice as long)."""
    READABLE: ClassVar = ()


Style = (
    TextStyle
    | QuoteStyle
    | ReferencesStyle
    | CodeStyle
    | TableStyle
    | NoteStyle
    | MetricStyle
    | CardStyle
    | CoverStyle
    | RunningStyle
    | DiagramStyle
    | ChartStyle
    | MarkerStyle
    | SlideStyle
    | MotionStyle
)
STYLES: Mapping[str, type[Style]] = MappingProxyType(
    {
        "text": TextStyle,
        "quote": QuoteStyle,
        "references": ReferencesStyle,
        "code": CodeStyle,
        "table": TableStyle,
        "note": NoteStyle,
        "metric": MetricStyle,
        "card": CardStyle,
        "cover": CoverStyle,
        "running": RunningStyle,
        "diagram": DiagramStyle,
        "chart": ChartStyle,
        "marker": MarkerStyle,
        "slide": SlideStyle,
        "motion": MotionStyle,
    }
)
"""Each element's style, by the name of its section in tabard.toml. `READABLE` lists the (text, ground) pairs that must
reach `MIN_TEXT_CONTRAST`; `@role` is a ground outside the element."""
SEEN: Mapping[str, tuple[tuple[str, str], ...]] = MappingProxyType(
    {
        "diagram": (
            ("link", "background"),
            ("link", "box"),
            ("highlight", "background"),
            ("highlight", "box"),
            ("highlight", "icon_fill"),
            ("icon", "icon_fill"),
            ("focus", "background"),
            ("focus", "live_ground"),
            ("focus", "focus_ground"),
        ),
        "chart": (("ramp_end", "@background"),),
        "marker": (("ring", "fill"),),
    }
)
"""The graphics of an element's style: its (graphic, ground) pairs, in the notation of `READABLE`, that must reach
`MIN_MARK_CONTRAST`, else the kit still loads and `Brand.lint` names the pair. A graphic the reader needs to follow the
content: a link, an icon, a highlighted outline, the focus ring, the strongest colour of a ramp, a marker's ring against
its circle. Not checked: what text or a fill beside it already says (the outline and fill of a node, a box, a note, a
table's rules, a chart's axis and grid), the `ramp_start` end of a ramp (the smallest value), the inactive
`control_off`, and decoration (`art`)."""


@dataclass(frozen=True)
class Derivation:
    """How the colours a mode leaves out are made from those it gives ([derive]). A share is how far one colour moves
    toward another; a share that would leave text unreadable is lowered, `step` at a time, until the text reads."""

    background_light: str = field(metadata=COLOR)
    """`background` of a light mode that gives none."""
    background_dark: str = field(metadata=COLOR)
    """`background` of a dark mode that gives none."""
    text_tint: float = field(metadata=SHARE)
    """`text`: the ink (black or white, whichever reads better on `background`) moved this share toward `primary`."""
    muted_share: float = field(metadata=SHARE)
    """`text-muted`: `text` moved this share toward `background`."""
    surface_lift: float = field(metadata=SHARE)
    """`surface`: `background` moved this share toward white, raised above the page."""
    sunken_share: float = field(metadata=SHARE)
    """`sunken`: `background` moved this share toward the ink, set into the page."""
    soft_share: float = field(metadata=SHARE)
    """`primary-soft` and each status `-soft`: `background` moved this share toward the colour."""
    border_share: float = field(metadata=SHARE)
    """`border`: `background` moved this share toward `text`."""
    border_strong_share: float = field(metadata=SHARE)
    """`border-strong`: `background` moved this share toward `text`."""
    positive_hue: float = field(metadata=DEGREES)  # noqa: V107  (read by name when status colours are derived)
    """The hue of a derived `positive`."""
    caution_hue: float = field(metadata=DEGREES)  # noqa: V107  (read by name when status colours are derived)
    """The hue of a derived `caution`."""
    info_hue: float = field(metadata=DEGREES)  # noqa: V107  (read by name when status colours are derived)
    """The hue of a derived `info`."""
    negative_hue: float = field(metadata=DEGREES)  # noqa: V107  (read by name when status colours are derived)
    """The hue of a derived `negative`."""
    status_lightness: float = field(metadata=SHARE)
    """The HLS lightness a derived status colour starts from, before it moves toward the ink until it reads (4.5:1)."""
    status_saturation: float = field(metadata=SHARE)
    """The HLS saturation of a derived status colour."""
    series_length: int = field(metadata=COUNT)
    """How many colours a derived `series` has: `primary`, then hues evenly spaced round the wheel from it."""
    series_lightness: float = field(metadata=SHARE)
    """The HLS lightness a derived series colour after `primary` starts from, on a light page (1 minus it on a dark
    one); it then moves toward the ink until it reaches 3:1 on `background`."""
    series_saturation: float = field(metadata=SHARE)
    """The HLS saturation of the derived series colours after `primary`."""
    series_distance: float = field(metadata=AMOUNT)
    """The least CIE76 distance (ΔE*ab) between two `series` colours, given or derived, so a reader tells them apart."""
    step: float = field(metadata=SHARE)
    """How much a share changes at a time while a derived colour is fitted to the contrast it needs."""


@dataclass(frozen=True)
class Print:
    """What a printed page keeps clear of its edge ([print]): millimetres from the paper's edge that a printer cannot
    reach or a print shop's cut may take, and how a preview shows them."""

    office: float = field(metadata=AMOUNT)
    """How far in from the paper's edge a home or office printer prints, at least: a report's plain look keeps its
    title band inside it, and `lint` names text or a logo of a report outside it."""
    trim: float = field(metadata=AMOUNT)
    """How far inside the trim a print shop wants text and logos: `lint` names those of a document's page outside it."""
    guide: str = field(metadata=ROLE)
    """The colour role of the line `save(..., show_safe=True)` draws at the safe edge of a page."""
    minimum: float = field(metadata=AMOUNT)
    """The smallest text a printed page may hold, in points: `lint` names an area of a page layout set smaller (a
    layout scaled to a small paper sets its text smaller, never below `[type.page] minimum`). 0: no rule of its own."""
    avoid_white: bool = field(metadata=FLAG)
    """Whether `lint` names pure white (#FFFFFF) on a page layout: its paper, an area's text or fill, a shape of its
    art. For a print shop that prints white as no ink at all."""
    avoid_black: bool = field(metadata=FLAG)
    """Whether `lint` names pure black (#000000) on a page layout, as `avoid_white` white: for a print shop that wants
    a rich black."""


@dataclass(frozen=True)
class Citations:
    """How a report sets the numbers of a numbered citation style ([citations])."""

    form: str = field(metadata=CITATION_FORM)
    """`style`: each style's own (IEEE's and Elsevier's in square brackets, Vancouver's in parentheses, AMA's raised);
    `superscript`: raised, without the brackets; `brackets`: in line (a raised number gets square brackets). A style
    whose numbers are not the citation (author-date) ignores it."""


SECTIONS = (
    "name",
    "colors",
    "fonts",
    "logos",
    "icons",
    "type",
    "space",
    "page",
    "art",
    "layout",
    "derive",
    "print",
    "citations",
    *STYLES,
    "plain",
)
PLAIN = tuple(section for section in SECTIONS if section not in ("name", "plain", "cover"))
"""The sections `[plain]` may hold: its keys are the file's own, laid over the kit for its plain look. Not `[cover]`,
nor `page.title` (`SAME_TITLE`)."""
SAME_TITLE = (
    "the plain look changes the page only (its paper, its art); a report's title block is the same in both looks, "
    "the kit's [page] title in its [cover] colours, or the report's own (Report(..., title_block=...)): delete it"
)
"""Why `[plain]` cannot set the title block."""


def _title_keys(plain: Mapping[str, Any]) -> list[str]:
    """The keys of the table `plain` (a kit's `[plain]`) that would set the title block: `SAME_TITLE`."""
    page = plain.get("page")
    return (["page.title"] if isinstance(page, dict) and "title" in page else []) + (
        ["cover.*"] if "cover" in plain else []
    )


# the keys of the sections whose missing values come from the built-in theme: a table maps to its keys, None is a value
SYSTEM: dict[str, Mapping[str, Any]] = {
    "type": {"ratio": None, "steps": dict.fromkeys(TYPE_ELEMENTS)}
    | {m: {"base": None, "minimum": None, "steps": None} for m in MEDIA},  # a medium's steps: read by `_sizes`
    "space": {medium: dict.fromkeys(SPACES) for medium in MEDIA},
    "page": dict.fromkeys(
        ("paper", "title", "running", "logo", "figure-shrink", "empty", "lead-in", "columns", "gutter", "measure")
    ),
    "art": dict.fromkeys(("opacity", "under-content", *MEDIA, "cover")),
}
MOVED: Mapping[str, str] = MappingProxyType({"layout.logo": "[page] logo"})
"""Keys that moved, by their old place: a kit still using one is told the new place."""
WHERE = ("paths", "packs", "hide")
"""The keys of `[layout]`: where the kit's slide layouts come from, and those it hides. Not the theme's to fill: a kit
names its own."""
SLIDE, HEADLINE = "slide", "headline"
"""The layouts `Deck.slide` falls back to when it names none: `SLIDE` for a slide with items, `HEADLINE` for a title
alone. A kit cannot hide them."""
TYPED: Mapping[str, type[Any]] = MappingProxyType(
    {"derive": Derivation, "print": Print, "citations": Citations, **STYLES}
)
"""The sections read into a type: one key per field."""
SETTINGS: Mapping[str, Mapping[str, Any]] = MappingProxyType(
    SYSTEM | {name: dict.fromkeys(f.name.replace("_", "-") for f in fields(kind)) for name, kind in TYPED.items()}
)
NOTHING: Mapping[str, Any] = MappingProxyType({})
"""An empty table: what a section stands for when it is not a table (a problem already noted)."""


@dataclass(frozen=True)
class Brand:
    """A loaded, checked brand kit. Make one with `Brand.load`; every other call takes it, its name or its folder.

    >>> brand = Brand.load()            # TABARD_BRAND, else the built-in `tabard` theme
    >>> brand.color("primary"), brand.color("primary", mode="dark")
    ('#141922', '#E7EAF0')
    """

    name: str
    """The kit's display name (`name` in `tabard.toml`)."""
    folder: Path
    """The kit's folder, which every path in it is relative to."""
    modes: tuple[str, ...]
    """The colour modes the kit has: `("light",)` or `("light", "dark")`."""
    page: Page
    """The page options (`[page]`)."""
    print: Print
    """How far in from a page's edge print is safe (`[print]`): `office` for a printer at home or in an office, `trim`
    for a print shop's cut."""
    citations: Citations
    """How the numbers of a numbered citation style are set (`[citations]`): `form` is `style`, `superscript` or
    `brackets`."""
    layouts: Mapping[str, Layout] = field(hash=False)
    """The kit's slide layouts by name: tabard's own, each pack's it names, each of its own folders' (`[layout]`), a
    later one replacing an earlier one of the same name, less those it hides. `print(brand.layouts["cover"])` lists
    what a layout's areas take."""
    pages: Mapping[str, Layout] = field(hash=False)
    """The kit's page layouts by name (`medium = "page"`), from the same places as its slide layouts: where a report's
    areas sit on its pages and where its content runs. `print(brand.pages["letter"])` lists what its areas take."""
    art: Mapping[str, tuple[Art, ...]] = field(hash=False)
    """The kit's own art (`[art]`) by medium: `slide`, under every slide's layout art (unless the layout sets
    `kit-art = false`), `page`, behind every page of a report but a cover, and `cover`, behind a cover page."""
    art_under_content: float
    """The most opacity the kit's slide art may have where it lies under a slide's content (`[art] under-content`):
    placed for every layout at once, it may run under one's text, tables or figures; `lint` names each place it is
    stronger. 0: kit art keeps clear of content; 1: anywhere."""
    _colors: Mapping[str, Mapping[str, str]] = field(hash=False, repr=False)
    _series: Mapping[str, tuple[str, ...]] = field(hash=False, repr=False)
    _sizes: Mapping[tuple[str, str], float] = field(hash=False, repr=False)
    _ratio: float = field(repr=False)
    _spaces: Mapping[tuple[str, str], float] = field(hash=False, repr=False)
    _fonts: Mapping[str, Font] = field(hash=False, repr=False)
    _logos: Mapping[tuple[str, str], Path] = field(hash=False, repr=False)
    _icons: Mapping[tuple[str, str], Path] = field(hash=False, repr=False)
    _assets: Mapping[str, Path] = field(hash=False, repr=False)
    _styles: Mapping[str, Mapping[str, Any]] = field(hash=False, repr=False)
    _given: Mapping[str, Any] = field(hash=False, repr=False)
    _faint: tuple[tuple[str, str], ...] = field(hash=False, repr=False)
    _plain: "Brand | None" = field(hash=False, repr=False)

    def lint(self, *, mode: str | None = None) -> ProblemList:
        """What is wrong with the kit that does not stop it loading: each graphic a reader needs to follow a drawing
        (a series colour, a diagram's link, icon, highlight or focus ring, a chart ramp's strongest colour, a marker's
        ring, or one of them on a ground the kit's art makes) that falls below 3:1 contrast (`MIN_MARK_CONTRAST`, WCAG
        1.4.11) on its ground. A faint graphic degrades a drawing but leaves the text readable, so the kit loads; text
        below 4.5:1 does not load. Each problem is in the words `Brand.load` gave while graphics were refused. A
        report, a deck and a document return them from `save` and `lint`, once each however many pages they have.

        Args:
            mode: `"light"` or `"dark"` for the problems of that mode's colours; without one, each mode the kit has.

        Returns:
            The problems, in the order the checks found them: an empty list when every graphic holds its 3:1.
        """
        return ProblemList(
            Problem(FAINT_GRAPHIC, f"kit {self.name!r}", message)
            for found, message in self._faint
            if mode is None or found == mode
        )

    @property
    def plain(self) -> "Brand":
        """The brand's plain look, for paper (a report's by default, `tb.Report(plain=True)`): its `[plain]` keys laid
        over it, the built-in theme's where the kit gives none (white paper, no page art); the title block is the
        kit's own. The plain look of a plain look is itself."""
        return self._plain or self

    def replace(self, changes: Mapping[str, Any]) -> "Brand":  # noqa: V105  (public API)
        """A new brand: this kit with `changes` (the structure of a `tabard.toml`, such as
        `{"table": {"stripes": False}}`) laid over its file, checked as a kit is when it loads. Its plain look (`plain`,
        a report's by default) lays `[plain]` over that: a change to a key `[plain]` sets goes under `"plain"` too.

        Returns:
            The new brand; this one is unchanged.

        Raises:
            BrandError: the changed kit fails its checks; the message names every problem.
        """
        return _build(self.folder, _merge(self._given, changes))

    @property
    def logos(self) -> tuple[str, ...]:
        """The names of the kit's logos, in the order of `[logos]`; a page places the first (`[page] logo`)."""
        return tuple(dict.fromkeys(name for name, _ in self._logos))

    @property
    def icons(self) -> tuple[str, ...]:
        """The names of the kit's icons, in the order of `[icons]`: a diagram's node takes one as `icon=`, as it takes
        a Lucide icon's name; where both have a name, the kit's is drawn."""
        return tuple(dict.fromkeys(name for name, _ in self._icons))

    @staticmethod  # noqa: V105  (public API: vulture names the decorator's line)
    def load(source: "Brand | Path | str | None" = None) -> "Brand":
        """Load and check a brand kit.

        `source` is a loaded `Brand` (returned as it is), a kit folder (a `Path`, or a string naming an existing
        folder), or a kit's name: an installed kit (entry point group `tabard.brands`) or a built-in theme
        (`BUILT_IN`: `"tabard"`, `"larchmere"`, ...). Without one: `TABARD_BRAND` (a folder or a name), else the
        nearest `tabard.toml` from the working directory up to the repository root, else the built-in `tabard` theme.

        Returns:
            The brand.

        Raises:
            BrandError: no kit by that name or in that folder, or the kit fails its checks; the message names the
                file and every problem, each with its key and value.
        """
        if isinstance(source, Brand):
            return source
        if source is None:
            source = os.environ.get(ENVIRONMENT) or _discover(Path.cwd()) or "tabard"
        if isinstance(source, Path) or Path(source).is_dir():
            return _load(Path(source))
        if "/" in source or os.sep in source:
            raise BrandError(f"{source}: no such kit folder")
        return _load(_find(source))

    @overload
    def color(self, role: Literal["series"], mode: str = "light") -> tuple[str, ...]: ...
    @overload
    def color(self, role: ColorRole, mode: str = "light") -> str: ...
    @overload
    def color(self, role: str, mode: str = "light") -> str | tuple[str, ...]: ...
    def color(self, role: str, mode: str = "light") -> str | tuple[str, ...]:
        """The colour of `role` in `mode` (light or dark) as `#RRGGBB`; `"series"` gives the data palette, a tuple.

        Roles: background, surface, sunken, border, border-strong, text, text-muted, primary, on-primary, primary-soft,
        secondary (the primary when the kit gives none), positive, caution, info, negative, each of those four with a
        `-soft` fill, and series.

        Returns:
            The colour, or the series' colours.

        Raises:
            InvalidError: `role` or `mode` is not one of those, or the kit has no such mode.
        """
        colors = self._colors[self._mode(mode)]
        if role == "series":
            return self._series[mode]
        if role not in colors:
            raise InvalidError(unknown("role", role, ROLES))
        return colors[role]

    def _mode(self, mode: str) -> str:
        if mode not in MODES:
            raise InvalidError(unknown("mode", mode, MODES))
        if mode not in self.modes:
            raise InvalidError(f"brand {self.name!r} has no {mode} mode; give it [colors.{mode}] in its tabard.toml")
        return mode

    def size(self, element: str, medium: str) -> float:
        """The type size in points of `element` (display, title, heading, body, caption, label, table, a heading level
        h1 to h6 (`heading_size`), or `minimum`, the smallest size anything may be set in) on a `medium` (page or
        slide).

        Returns:
            The size in points.

        Raises:
            InvalidError: `element` or `medium` is not one of those.
        """
        if element in LEVELS and medium in MEDIA:
            return self.heading_size(LEVELS.index(element), medium)
        if (medium, element) not in self._sizes:
            if medium not in MEDIA:
                raise InvalidError(unknown("medium", medium, MEDIA))
            raise InvalidError(unknown("type element", element, (*SIZES, "minimum")))
        return self._sizes[medium, element]

    def heading_size(self, depth: int, medium: str) -> float:
        """The size in points of a heading `depth` levels below the top heading level a document uses (0 is the top):
        `[text] heading-size`, one step of the type scale smaller for each level, never smaller than `[text] size`.

        Returns:
            The size in points.

        Raises:
            InvalidError: `depth` is below 0, or `medium` is not page or slide.
        """
        if depth < 0:
            raise InvalidError(f"depth {depth} is below 0; the top heading level is 0")
        text = self._styles["text"]
        top = self.size(text["heading_size"], medium)
        return max(self.size(text["size"], medium), top / self._ratio**depth)

    def measure_width(self) -> float:
        """The width in millimetres of a line of running text: `[page] measure` characters of the body text (the body
        font at the page's body size, a character being the mean advance of ordinary English running text, spaces
        counted: `CHARACTER`).

        Returns:
            The width in millimetres.
        """
        size = self.size(self._styles["text"]["size"], "page")
        return self.page.measure * _character(self.font_files, self.font("body").family, size)

    def space(self, name: str, medium: str) -> float:
        """The space in millimetres of `name` on a `medium` (page or slide): margin (page edge to content), gap (between
        blocks, paragraphs and side-by-side items), section (above a heading), pad (inside a box: a note, card, metric
        or code block), band (inside a layout's filled area), cell (the small space: inside a table cell, under a title
        in a box, between a figure or table and its caption), radius (every box's corners), rule (the width of every
        line), logo (the height of the logo).

        Returns:
            The space in millimetres.

        Raises:
            InvalidError: `name` or `medium` is not one of those.
        """
        if (medium, name) not in self._spaces:
            if medium not in MEDIA:
                raise InvalidError(unknown("medium", medium, MEDIA))
            raise InvalidError(unknown("space", name, SPACES))
        return self._spaces[medium, name]

    @overload
    def style(self, element: Literal["text"], mode: str = "light", medium: str = "page") -> TextStyle: ...
    @overload
    def style(self, element: Literal["quote"], mode: str = "light", medium: str = "page") -> QuoteStyle: ...
    @overload
    def style(self, element: Literal["references"], mode: str = "light", medium: str = "page") -> ReferencesStyle: ...
    @overload
    def style(self, element: Literal["code"], mode: str = "light", medium: str = "page") -> CodeStyle: ...
    @overload
    def style(self, element: Literal["table"], mode: str = "light", medium: str = "page") -> TableStyle: ...
    @overload
    def style(self, element: Literal["note"], mode: str = "light", medium: str = "page") -> NoteStyle: ...
    @overload
    def style(self, element: Literal["metric"], mode: str = "light", medium: str = "page") -> MetricStyle: ...
    @overload
    def style(self, element: Literal["card"], mode: str = "light", medium: str = "page") -> CardStyle: ...
    @overload
    def style(self, element: Literal["cover"], mode: str = "light", medium: str = "page") -> CoverStyle: ...
    @overload
    def style(self, element: Literal["running"], mode: str = "light", medium: str = "page") -> RunningStyle: ...
    @overload
    def style(self, element: Literal["diagram"], mode: str = "light", medium: str = "page") -> DiagramStyle: ...
    @overload
    def style(self, element: Literal["chart"], mode: str = "light", medium: str = "page") -> ChartStyle: ...
    @overload
    def style(self, element: Literal["marker"], mode: str = "light", medium: str = "page") -> MarkerStyle: ...
    @overload
    def style(self, element: Literal["slide"], mode: str = "light", medium: str = "page") -> SlideStyle: ...
    @overload
    def style(self, element: Literal["motion"], mode: str = "light", medium: str = "page") -> MotionStyle: ...
    @overload
    def style(self, element: str, mode: str = "light", medium: str = "page") -> Style: ...
    def style(self, element: str, mode: str = "light", medium: str = "page") -> Style:
        """How `element` (text, code, table, note, metric, card, cover, running, diagram, chart, marker, slide, motion)
        looks in `mode` on a `medium` (page or slide): its colours as `#RRGGBB`, its sizes in points.

        Returns:
            The element's style type (`TextStyle`, ...), resolved.

        Raises:
            InvalidError: `element`, `mode` or `medium` is not one of those, or the kit has no such mode.
        """
        if element not in STYLES:
            raise InvalidError(unknown("element", element, STYLES))
        if medium not in MEDIA:
            raise InvalidError(unknown("medium", medium, MEDIA))
        self._mode(mode)
        values = self._styles[element]
        return STYLES[element](
            **{part.name: self._resolve(part, values[part.name], mode, medium) for part in fields(STYLES[element])}
        )

    def _resolve(self, part: Field[Any], value: Any, mode: str, medium: str) -> Any:
        """A style's value from the file (a role, a type element, a flag) as a writer uses it."""
        kind = part.metadata["kind"]
        if kind == "role":
            return self.color(value, mode)
        if kind == "paint":
            return value if value.startswith("#") else self.color(value, mode)
        if kind == "ground":
            return None if value == CLEAR else self.color(value, mode)
        if kind == "fill":
            return self.color(value, mode), self.color(f"{value}-soft", mode)
        if kind == "size":
            return self.size(value, medium)
        return value

    def font(self, role: str) -> Font:  # noqa: V105  (public API)
        """The font of `role`: heading, body, mono or math.

        Returns:
            Its family and files.

        Raises:
            InvalidError: `role` is not one of them.
        """
        if role not in self._fonts:
            raise InvalidError(unknown("font role", role, FONT_ROLES))
        return self._fonts[role]

    @property
    def font_files(self) -> tuple[Path, ...]:
        """Every font file of the brand's roles, each once: the only fonts its documents and drawings are set in."""
        return tuple(dict.fromkeys(path for role in FONT_ROLES for path in self._fonts[role].files))

    def logo(self, name: str, variant: str = "on-light") -> Path:
        """The file of logo `name` (a name the kit gives in `[logos]`) for a light (`on-light`) or dark (`on-dark`)
        background: an SVG, or a PNG, JPEG or WebP picture.

        Returns:
            The path of the file.

        Raises:
            InvalidError: the kit has no logo `name`, or not in that variant.
        """
        names = {logo for logo, _ in self._logos}
        if not names:
            raise InvalidError(f"brand {self.name!r} has no logos")
        if name not in names:
            raise InvalidError(unknown("logo", name, names))
        if (name, variant) not in self._logos:
            raise InvalidError(unknown(f"variant of logo {name!r}", variant, {v for n, v in self._logos if n == name}))
        return self._logos[name, variant]

    def save_logos(self, folder: Path | str, *, ppi: float = LOGO_PPI) -> list[Path]:  # noqa: V105  (public API)
        """Write every logo of the kit, in each variant it has, to `folder` (made if it is missing) as
        `<name>-<variant>.png` (`full-on-light.png`, `mark-on-dark.png`), and `logo-sheet.png`, one picture of them
        all, each on the ground it is made for, to look at or hand out. An SVG logo is drawn at `ppi` pixels per inch
        of its own size, its text in the kit's fonts; a PNG, JPEG or WebP logo is copied as it is:
        `tb.Brand.load("kits/fernhill").save_logos("logos")`.

        Args:
            folder: Where the files go.
            ppi: The resolution of the PNG of an SVG logo and of the sheet; the default is three pixels to an SVG unit.

        Returns:
            The files written: the logos in the order of `[logos]`, then the sheet.

        Raises:
            InvalidError: the kit has no logos, `ppi` is not above 0, or an SVG logo cannot be drawn.
        """
        if not self._logos:
            raise InvalidError(f"brand {self.name!r} has no logos")
        out = Path(folder)
        out.mkdir(parents=True, exist_ok=True)
        written = []
        for (name, variant), file in self._logos.items():
            raster = file.suffix.lower() != ".svg"
            target = out / f"{name}-{variant}{file.suffix.lower() if raster else '.png'}"
            target.write_bytes(
                file.read_bytes()
                if raster
                else engine.picture(file.read_text(encoding="utf-8"), self.font_files, ppi).png
            )
            written.append(target)
        sheet = out / "logo-sheet.png"
        sheet.write_bytes(engine.picture(_logo_sheet(self), self.font_files, ppi).png)
        return [*written, sheet]

    def icon(self, name: str, variant: str = "on-light") -> Path:
        """The SVG file of icon `name` (a name the kit gives in `[icons]`) for a light (`on-light`) or dark (`on-dark`)
        ground: a diagram draws the one its icon tile needs.

        Returns:
            The path of the file.

        Raises:
            InvalidError: the kit has no icon `name`, or `variant` is neither of those.
        """
        if name not in self.icons:
            raise InvalidError(unknown("icon", name, self.icons))
        if variant not in LOGO_VARIANTS:
            raise InvalidError(unknown(f"variant of icon {name!r}", variant, LOGO_VARIANTS))
        return self._icons[name, variant]

    def asset(self, name: str) -> Path:  # noqa: V105  (public API)
        """The file `name` in the kit's `assets/` folder (a path relative to it, such as `"patterns/wave.svg"`).

        Returns:
            The path of the file.

        Raises:
            InvalidError: the kit has no such asset.
        """
        if name not in self._assets:
            raise InvalidError(
                unknown("asset", name, self._assets) if self._assets else f"brand {self.name!r} has no assets"
            )
        return self._assets[name]


# --- finding and reading a kit ----------------------------------------------------------------------------------------


def _find(name: str) -> Path:
    """The folder of the kit called `name`: an installed one, else a built-in one."""
    installed = metadata.entry_points(group=ENTRY_POINTS)
    found = [point for point in installed if point.name == name]
    if len(found) > 1:
        packages = ", ".join(sorted(point.value for point in found))
        raise BrandError(f"brand {name!r}: more than one installed kit has this name ({packages})")
    if found:
        return Path(str(resources.files(found[0].module)))
    if name in BUILT_IN:
        return BUILT_IN[name]
    raise BrandError(unknown("brand", name, {point.name for point in installed} | set(BUILT_IN)))


T = TypeVar("T")


class _Problem(Exception):  # noqa: N818  (internal: a kit's problem, collected into one BrandError)
    """One problem of a kit, raised to stop checking the item it is about; `_Kit.check` collects it."""


class _Kit:
    """Reads one kit's `tabard.toml`, collecting every problem (each naming the key and the value) to report at once."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.toml = folder / KIT_FILE
        self.problems: list[str] = []
        self.faint: list[tuple[str, str]] = []
        """The graphics below `MIN_MARK_CONTRAST` on their ground, each as its mode and its message: the kit loads."""

    def fail(self, message: str) -> _Problem:
        return _Problem(message)

    def check(self, fallback: T, work: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """`work(*args, **kwargs)`, or `fallback` when it stops at a problem, which is kept for the report."""
        try:
            return work(*args, **kwargs)
        except _Problem as problem:
            self.problems.append(str(problem))
            return fallback

    def report(self) -> None:
        """Raise one `BrandError` naming every problem found so far, if there is one."""
        if len(self.problems) == 1:
            raise BrandError(f"{self.toml}: {self.problems[0]}")
        if self.problems:
            raise BrandError(f"{self.toml}: {len(self.problems)} problems:\n  " + "\n  ".join(self.problems))

    def keys(self, key: str, value: object, allowed: Mapping[str, Any] | Sequence[str] | None) -> Mapping[str, Any]:
        """`value`, the table at `key`, without the keys that are not `allowed` (any key when None), each a problem."""
        if not isinstance(value, dict):
            raise self.fail(f"{key} must be a table, not {value!r}")
        for name in value:
            if allowed is not None and name not in allowed:
                moved = MOVED.get(f"{key}.{name}")
                self.problems.append(unknown(f"{key} key", name, allowed) + (f"; it moved to {moved}" if moved else ""))
        return {name: item for name, item in value.items() if allowed is None or name in allowed}

    def file(self, key: str, value: object, suffixes: tuple[str, ...]) -> Path:
        """The kit file `value` names at `key`: a relative path inside the kit, to a file with one of `suffixes`."""
        if not isinstance(value, str):
            raise self.fail(f"{key} must be a path, not {value!r}")
        path = self.folder / value
        if Path(value).is_absolute() or not self.looked_up(key, value, path.resolve).is_relative_to(
            self.folder.resolve()
        ):
            raise self.fail(f"{key} {value!r} is outside the kit; give a path relative to {self.folder}")
        if not self.looked_up(key, value, path.is_file):
            raise self.fail(f"{key}: no file {value!r} in the kit")
        if path.suffix.lower() not in suffixes:
            raise self.fail(f"{key} {value!r} is not a {' or '.join(suffixes)} file")
        return path

    def folders(self, key: str, values: Sequence[str]) -> list[Path]:
        """The folders the kit's paths `values` at `key` name: relative to the kit, or absolute, `~` the home folder."""
        folders = [self.folder / self.looked_up(key, value, Path(value).expanduser) for value in values]
        for value, folder in zip(values, folders, strict=True):
            if not self.looked_up(key, value, folder.is_dir):
                raise self.fail(f"{key}: no folder {value!r} ({folder})")
        return folders

    def looked_up(self, key: str, value: str, look: Callable[[], T]) -> T:
        """`look()`, which asks the file system about the kit's path `value` at `key`: a name the system cannot look up
        (too long, a NUL, a home folder it cannot find) is a problem of the kit, not an error of the system's.

        Returns:
            What `look()` returns.
        """
        try:
            return look()
        except (OSError, ValueError, RuntimeError) as error:
            raise self.fail(f"{key} {value!r} is not a path this system can look up: {error}") from error

    def color(self, key: str, value: object) -> str:
        if not isinstance(value, str) or not HEX.fullmatch(value):
            raise self.fail(f"{key} {value!r} is not a colour; write it as '#RRGGBB'")
        return value.upper()

    def number(
        self, key: str, value: object, *, least: float | None = None, above: bool = False, most: float | None = None
    ) -> float:
        """`value` at `key`: a number, at least `least` when given (more than it when `above`), at most `most`."""
        bound = "" if least is None else f" {'above' if above else 'of at least'} {least:g}"
        bound += "" if most is None else f" and at most {most:g}"
        if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
            raise self.fail(f"{key} {value!r} must be a number{bound}")
        if least is not None and (value < least or (above and value == least)):
            raise self.fail(f"{key} {value!r} must be a number{bound}")
        if most is not None and value > most:
            raise self.fail(f"{key} {value!r} must be a number{bound}")
        return float(value)

    def choice(self, key: str, value: object, allowed: Sequence[str]) -> str:
        if value not in allowed:
            raise self.fail(unknown(key, value, allowed))
        return str(value)


CHARACTER = (
    "Most people who read a page of text do so in a hurry, and the lines they read should never tire the eye, "
    "so a good page keeps each line short enough to find the start of the next."
)
"""Ordinary English running text, spaces counted: one character of `[page] measure` is the mean advance of its
characters in the body font, the way typographers count characters to a line (Bringhurst, *The Elements of Typographic
Style*, 2.1.2)."""
MAX_TYPE_POINTS = 10_000.0
"""The largest type size in points, a medium's base and minimum included: an A0 poster is 3370 pt tall, so no text is
set larger than three of them."""
MIN_MEASURE = 20.0
"""The least `[page] measure`, in characters: a narrower line is no longer a column of text (a newspaper's narrowest
holds about 25)."""


@functools.cache
def _character(fonts: tuple[Path, ...], family: str, size: float) -> float:
    """The mean advance in millimetres of a character of `CHARACTER` set in `family` (one of `fonts`) at `size` points.

    Returns:
        The width of one character.
    """
    [(width, _)] = engine.measure([(CHARACTER, family, size, 400)], fonts)
    return width / len(CHARACTER) * formats.MM_PER_INCH / formats.POINTS_PER_INCH


def _discover(start: Path) -> Path | None:
    """The nearest folder holding a `tabard.toml`, from `start` up to the repository root (a folder with `.git`)."""
    for folder in (start, *start.parents):
        if (folder / KIT_FILE).is_file():
            return folder
        if (folder / ".git").exists():
            return None
    return None


@functools.cache
def _theme_settings() -> Mapping[str, Any]:
    """The built-in theme's sections that fill what a kit leaves out ([type], [space], [page], styles, [plain])."""
    data = tomllib.loads((THEME / KIT_FILE).read_text(encoding="utf-8"))
    return {section: data[section] for section in (*SETTINGS, "plain")}


@functools.cache
def _theme() -> Brand:
    """The built-in theme, loaded: its fonts fill the roles a kit leaves out."""
    return _load(THEME)


def _settings(kit: _Kit, section: str, given: object) -> Mapping[str, Any]:
    """The kit's `[section]`, unknown keys reported, with every missing value taken from the built-in theme."""

    def merged(key: str, value: object, schema: Mapping[str, Any], defaults: Mapping[str, Any]) -> dict[str, Any]:
        table = kit.check(NOTHING, kit.keys, key, value, schema)
        return {
            name: merged(f"{key}.{name}", table.get(name, {}), schema[name], defaults[name])
            if schema[name] is not None
            else table.get(name, defaults[name])
            for name in schema
        }

    return merged(section, given, SETTINGS[section], _theme_settings()[section])


def _load(folder: Path) -> Brand:
    """Read the kit in `folder`: its `tabard.toml`, then `_build`."""
    toml = folder / KIT_FILE
    if not toml.is_file():
        raise BrandError(f"{folder}: not a brand kit (no {KIT_FILE})")
    try:
        data = tomllib.loads(toml.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, RecursionError) as error:  # tomllib stops a key of 1000 parts
        raise BrandError(f"{toml}: not valid TOML: {error}") from error
    return _build(folder, data)


def _merge(base: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    """`base` with `changes` laid over it, table by table."""
    merged = dict(base)
    for key, value in changes.items():
        both = isinstance(value, Mapping) and isinstance(base.get(key), Mapping)
        merged[key] = _merge(base[key], value) if both else value
    return merged


def _build(folder: Path, given: Mapping[str, Any], *, plain: bool = False) -> Brand:
    """Derive and check the kit `given` (the structure of a `tabard.toml`) whose files are in `folder`, and its plain
    look: the theme's `[plain]` and then its own laid over it, checked as the kit is (not when it is that look).

    Returns:
        The brand, when it and its plain look pass every check.

    Raises:
        BrandError: every problem found, in one error; one of the plain look says so.
    """
    kit = _Kit(folder)
    data = kit.keys(KIT_FILE, given, SECTIONS)
    own = data.get("plain", {})
    if isinstance(own, dict):  # not a table: `keys` says so
        kit.problems += [f"[plain] {key}: {SAME_TITLE}" for key in _title_keys(own)]
        own = {section: keys for section, keys in own.items() if section != "cover"}
    plain_keys = kit.check(NOTHING, kit.keys, "plain", own, PLAIN)
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        kit.problems.append(f"name must be a non-empty string, not {name!r}")
    problems = len(kit.problems)
    rules = _typed(kit, "derive", data.get("derive", {}))
    palettes: dict[str, tuple[dict[str, str], tuple[str, ...]]] = (
        kit.check({}, _palettes, kit, data.get("colors", {}), Derivation(**rules))
        if len(kit.problems) == problems
        else {}
    )
    logo_table = kit.check(NOTHING, kit.keys, "logos", data.get("logos", {}), None)
    logos: dict[tuple[str, str], Path] = kit.check({}, _named, kit, "logos", logo_table, PICTURES)
    icon_table = kit.check(NOTHING, kit.keys, "icons", data.get("icons", {}), None)
    icons: dict[tuple[str, str], Path] = kit.check({}, _icons, kit, icon_table, logos)
    spaces = _settings(kit, "space", data.get("space", {}))
    given_types = data.get("type", {})
    types = _settings(kit, "type", given_types)
    ratio = kit.check(1.0, kit.number, "type.ratio", types["ratio"], least=1)
    styles = {element: _typed(kit, element, data.get(element, {})) for element in STYLES}
    page = kit.check(
        Page("a4", "plain", "quiet", "none", 1.0, 1.0, 0, 1, 0.0, MIN_MEASURE),
        _page,
        kit,
        _settings(kit, "page", data.get("page", {})),
        logos=logos,
        palettes=palettes,
    )
    where = kit.check(NOTHING, kit.keys, "layout", data.get("layout", {}), WHERE)
    art = _settings(kit, "art", data.get("art", {}))
    names = _names(styles, page, kit.check(1.0, kit.number, "art.opacity", art["opacity"], least=0, most=1))
    found = _layouts(kit, where, names, page)
    brand = Brand(
        name=str(name),
        folder=folder,
        modes=tuple(palettes),
        page=page,
        print=Print(**_typed(kit, "print", data.get("print", {}))),
        citations=Citations(**_typed(kit, "citations", data.get("citations", {}))),
        layouts=MappingProxyType({name: one for name, one in found.items() if one.medium == "slide"}),
        pages=MappingProxyType({name: one for name, one in found.items() if one.medium == "page"}),
        art=MappingProxyType({medium: _art(kit, f"art.{medium}", art[medium], names) for medium in (*MEDIA, "cover")}),
        art_under_content=kit.check(0.0, kit.number, "art.under-content", art["under-content"], least=0, most=1),
        _colors=MappingProxyType({mode: MappingProxyType(colors) for mode, (colors, _) in palettes.items()}),
        _series=MappingProxyType({mode: series for mode, (_, series) in palettes.items()}),
        _sizes=MappingProxyType(_sizes(kit, types, ratio, given_types if isinstance(given_types, dict) else {})),
        _ratio=ratio,
        _spaces=MappingProxyType(
            {
                (medium, space): kit.check(0.0, kit.number, f"space.{medium}.{space}", value, least=0)
                for medium, values in spaces.items()
                for space, value in values.items()
            }
        ),
        _fonts=MappingProxyType(_fonts(kit, kit.check(NOTHING, kit.keys, "fonts", data.get("fonts", {}), FONT_ROLES))),
        _logos=MappingProxyType(logos),
        _icons=MappingProxyType(icons),
        _assets=MappingProxyType(_assets(kit)),
        _styles=MappingProxyType(styles),
        _given=MappingProxyType(dict(given)),
        _faint=(),
        _plain=None,
    )
    kit.report()
    for mode in brand.modes:  # the element styles' own text on their grounds, once every value is known
        for element in STYLES:
            _readable(kit, brand, element, mode)
        for element in SEEN:
            _seen(kit, brand, element, mode)
        if brand.style("cover", mode).background == brand.color("background", mode):  # any report may ask for a band
            kit.problems.append(
                f"cover.background is the paper's colour in the {mode} mode, so a report's title band would not show: "
                "give the title block a ground of its own (sunken, text, primary)"
            )
    for layout in (*brand.layouts.values(), *brand.pages.values()):  # readable text, assets, logo variants
        kit.check(None, _fits, kit, brand, layout)
    for layout in brand.pages.values():
        kit.check(None, _pages_fit, kit, brand, layout)
    first, later = (brand.pages[name] for name in page.layouts)
    _flows_agree(kit, brand, first, later, f"[page] title {page.title!r} and running {page.running!r}")
    _kit_art_fits(kit, brand)
    _svg_text(kit, brand, logos, icons)
    kit.report()
    brand = dataclasses.replace(
        brand, layouts=_sized(brand, brand.layouts), pages=_sized(brand, brand.pages), _faint=tuple(kit.faint)
    )
    if plain:
        return brand
    try:
        look = _build(folder, _merge(given, _merge(_theme_settings()["plain"], plain_keys)), plain=True)
    except BrandError as error:
        raise BrandError(f"with its [plain] keys: {error}") from error
    return dataclasses.replace(brand, _plain=look)


def _sized(brand: Brand, layouts: Mapping[str, Layout]) -> Mapping[str, Layout]:
    """Each of `layouts` with `brand`'s type sizes in points on its medium, so its listing gives them.

    Returns:
        The layouts, by name.
    """
    return MappingProxyType(
        {
            name: dataclasses.replace(
                one, sizes=MappingProxyType({size: brand.size(size, one.medium) for size in (*SIZES, "minimum")})
            )
            for name, one in layouts.items()
        }
    )


def _palettes(kit: _Kit, given: object, rules: Derivation) -> dict[str, tuple[dict[str, str], tuple[str, ...]]]:
    """Each mode's colours and series, from `[colors.light]` (required) and `[colors.dark]`."""
    modes = kit.keys("colors", given, MODES)
    if "light" not in modes:
        raise kit.fail("[colors.light] is required: the colours of the light mode, at least its primary")
    palettes = {}
    for mode in MODES:
        if mode in modes:
            table = kit.check(NOTHING, kit.keys, f"colors.{mode}", modes[mode], ROLES)
            palette = kit.check(None, _colors, kit, mode, table, rules)
            if palette is not None:
                palettes[mode] = palette
    return palettes


def _colors(
    kit: _Kit, mode: str, given: Mapping[str, object], rules: Derivation
) -> tuple[dict[str, str], tuple[str, ...]] | None:
    """Every colour role of `mode`: the kit's own, the rest derived by `rules`; then the contrast and series checks.

    Returns:
        The colours by role and the series; None when a colour the kit gives is not one (the problem is noted; nothing
        is derived from it).
    """
    if "primary" not in given:
        raise kit.fail(f"colors.{mode}.primary is required: the colour people recognise the brand by")
    own = {
        role: kit.check("", kit.color, f"colors.{mode}.{role}", value)
        for role, value in given.items()
        if role != "series"
    }
    if not all(own.values()):
        return None
    primary = own["primary"]
    background = own.get("background", rules.background_light if mode == "light" else rules.background_dark)
    dark = contrast(WHITE, background) > contrast(BLACK, background)
    ink = WHITE if dark else BLACK
    # the text every derived ground must keep readable: the kit's own text roles, or the ink the text is derived from
    texts = [own.get("text", ink)] + [own[role] for role in ("text-muted",) if role in own]

    def readable(color: str, *grounds: str) -> bool:
        return all(contrast(color, ground) >= MIN_TEXT_CONTRAST for ground in grounds)

    def shares(start: float, stop: float) -> list[float]:
        return _steps(start, stop, rules.step)

    def ground(role: str, toward: str, share: float) -> str:
        """A ground for text: `background` moved `share` toward `toward`, less if the text would not stay readable."""
        return own.get(role) or _first(
            background, toward, shares(share, 0), lambda c: all(readable(text, c) for text in texts)
        )

    colors = {"background": background, "primary": primary}
    colors["surface"] = ground("surface", WHITE, rules.surface_lift)
    colors["sunken"] = ground("sunken", ink, rules.sunken_share)
    colors["primary-soft"] = ground("primary-soft", primary, rules.soft_share)
    for status in STATUS:
        hue = getattr(rules, f"{status}_hue") / 360
        start = _hex(*colorsys.hls_to_rgb(hue, rules.status_lightness, rules.status_saturation))
        colors[status] = own.get(status) or _first(start, ink, shares(0, 1), lambda c: readable(c, background))
        colors[f"{status}-soft"] = ground(f"{status}-soft", colors[status], rules.soft_share)
    grounds = ("background", "surface", "sunken", "primary-soft", *(f"{status}-soft" for status in STATUS))
    on_grounds = [colors[role] for role in grounds]
    colors["text"] = own.get("text") or _first(
        ink, primary, shares(rules.text_tint, 0), lambda c: readable(c, *on_grounds)
    )
    colors["text-muted"] = own.get("text-muted") or _first(
        colors["text"], background, shares(rules.muted_share, 0), lambda c: readable(c, *on_grounds)
    )
    colors["border"] = own.get("border") or mix(background, colors["text"], rules.border_share)
    colors["border-strong"] = own.get("border-strong") or mix(background, colors["text"], rules.border_strong_share)
    colors["on-primary"] = own.get("on-primary") or max((WHITE, BLACK), key=lambda ink: contrast(ink, primary))
    colors["secondary"] = own.get("secondary", primary)

    pairs = [(text, role, MIN_TEXT_CONTRAST) for text in ("text", "text-muted") for role in grounds]
    pairs += [("on-primary", "primary", MIN_TEXT_CONTRAST)]
    pairs += [(status, "background", MIN_MARK_CONTRAST) for status in STATUS]
    for role, on, least in pairs:
        ratio = contrast(colors[role], colors[on])
        if ratio < least:
            origins = ", ".join(f"{r} {'given' if r in own else 'derived'}" for r in (role, on))
            kit.problems.append(
                f"colors.{mode}.{role} {colors[role]} on {on} {colors[on]} has contrast {ratio:.2f}:1, below "
                f"{least}:1 ({origins})"
            )
    series = _series(kit, mode, given.get("series"), primary, background=background, ink=ink, rules=rules)
    return {role: colors[role] for role in ROLES if role != "series"}, series


def _series(
    kit: _Kit, mode: str, given: object, primary: str, *, background: str, ink: str, rules: Derivation
) -> tuple[str, ...]:
    """The data palette: the kit's own, or `primary` and `series_length - 1` hues evenly spaced from it, each as light
    or dark (toward the `ink`: its lightness, not its saturation) as it needs to reach `MIN_MARK_CONTRAST` on
    `background`; any two at least `series_distance` apart, and each reaching `MIN_MARK_CONTRAST` on `background` (a
    mark a reader tells by its colour).

    Returns:
        The palette's colours.
    """
    key = f"colors.{mode}.series"
    if given is None:
        start = 1 - rules.series_lightness if ink == WHITE else rules.series_lightness

        def derived(step: int) -> str:
            """The colour `step` hues round from `primary`, its lightness moved toward the ink until it holds."""
            turned = [
                _hls(primary, turn=step / rules.series_length, lightness=lightness, saturation=rules.series_saturation)
                for lightness in _steps(start, 1.0 if ink == WHITE else 0.0, rules.step)
            ]
            return next((c for c in turned if contrast(c, background) >= MIN_MARK_CONTRAST), turned[-1])

        series = tuple(derived(step) if step else primary for step in range(rules.series_length))
    elif isinstance(given, list) and given:
        series = tuple(kit.color(f"{key}[{index}]", value) for index, value in enumerate(given))
    else:
        raise kit.fail(f"{key} must be a non-empty list of colours, not {given!r}")
    origin = "given" if given is not None else f"derived, each held at {MIN_MARK_CONTRAST:g}:1 on that background"
    for index, first in enumerate(series):
        ratio = contrast(first, background)
        if ratio < MIN_MARK_CONTRAST:
            kit.faint.append(
                (
                    mode,
                    f"{key}[{index}] {first} on background {background} has contrast {ratio:.2f}:1, below "
                    f"{MIN_MARK_CONTRAST:g}:1 ({'given' if given is not None or not index else origin})",
                )
            )
        for second in series[index + 1 :]:
            if _distance(first, second) < rules.series_distance:
                kit.problems.append(
                    f"{key} {first} and {second} are too alike to tell apart: ΔE {_distance(first, second):.1f}, below "
                    f"{rules.series_distance:g} ({origin})"
                )
    return series


def _sizes(
    kit: _Kit, settings: Mapping[str, Any], ratio: float, given: Mapping[str, Any]
) -> dict[tuple[str, str], float]:
    """Each element's size per medium: the medium's base times `ratio` to the power of the element's steps on it; none
    below the medium's minimum. An element's steps on a medium are its `[type.<medium>.steps]`, else its
    `[type.steps]`, the kit's own (`given`, its `[type]`) before the built-in theme's: a kit's `[type.steps]` holds
    where only the theme sets a medium's.

    Returns:
        The sizes in points by (medium, element), and each medium's minimum by (medium, "minimum").
    """
    shared: Mapping[str, Any] = given["steps"] if isinstance(given.get("steps"), dict) else {}
    sizes = {}
    for medium in MEDIA:
        base = kit.check(
            1.0, kit.number, f"type.{medium}.base", settings[medium]["base"], least=0, above=True, most=MAX_TYPE_POINTS
        )
        minimum = kit.check(
            1.0,
            kit.number,
            f"type.{medium}.minimum",
            settings[medium]["minimum"],
            least=0,
            above=True,
            most=MAX_TYPE_POINTS,
        )
        sizes[medium, "minimum"] = minimum
        own = isinstance(given.get(medium), dict) and "steps" in given[medium]
        steps = kit.check(NOTHING, kit.keys, f"type.{medium}.steps", settings[medium]["steps"], TYPE_ELEMENTS)
        for element in TYPE_ELEMENTS:
            key, step = f"type.steps.{element}", settings["steps"][element]
            if element in steps and (own or element not in shared):
                key, step = f"type.{medium}.steps.{element}", steps[element]
            step = kit.check(0.0, kit.number, key, step)
            if step * math.log(ratio) > math.log(MAX_TYPE_POINTS / base):  # `ratio ** step` may overflow a float
                kit.problems.append(
                    f"{key} {step:g} sets {element} text larger than {MAX_TYPE_POINTS:g} pt on a {medium}"
                )
                step = 0.0
            size = base * ratio**step
            if size < minimum:
                kit.problems.append(
                    f"{key} sets {element} text at {size:.2f} pt on a {medium}, below "
                    f"type.{medium}.minimum {minimum:g} pt"
                )
            sizes[medium, element] = size
    return sizes


def _fonts(kit: _Kit, given: Mapping[str, object]) -> dict[str, Font]:
    """The font of each role: the kit's (a path or a list of paths, each a font Typst reads, all of one family, in the
    kit or `tabard:Name.otf` in tabard's shared fonts; or the name of an installed family, its files found at load), or
    the built-in theme's for a role it leaves out.

    Returns:
        The fonts by role.
    """

    def font(role: str, value: object) -> Font:
        if isinstance(value, str) and "/" not in value and not Path(value).suffix:
            files = _installed(kit, f"fonts.{role}", value)
        else:
            files = tuple(
                _shared_font(kit, f"fonts.{role}", path)
                if isinstance(path, str) and path.startswith(SHARED_FONT_PREFIX)
                else kit.file(f"fonts.{role}", path, FONT_FILES)
                for path in (value if isinstance(value, list) and value else [value])
            )
        families = {}
        for file in files:
            name = file.relative_to(kit.folder).as_posix() if file.is_relative_to(kit.folder) else str(file)
            try:
                facts = engine.font_info(file)
            except FontError as error:
                raise kit.fail(f"fonts.{role}: {name} is not a readable font: {error}") from error
            if "wght" in facts.axes and facts.default_weight != REGULAR:
                raise kit.fail(
                    f"fonts.{role}: {name} is a variable font whose default weight is {facts.default_weight}, not "
                    f"{REGULAR}, and Typst draws regular text in charts and diagrams at that weight; give static "
                    "weights (Regular, Bold, ...) instead"
                )
            if role == "math" and not facts.math:
                raise kit.fail(
                    f"fonts.math: {name} has no OpenType MATH table, which equations need: give a math font "
                    "(STIX Two Math, Libertinus Math, Fira Math, Noto Sans Math, ...)"
                )
            families[name] = facts.family
        if len(set(families.values())) > 1:
            named = ", ".join(f"{name} is {family!r}" for name, family in families.items())
            raise kit.fail(f"fonts.{role} mixes families ({named}); give one family per role")
        return Font(next(iter(families.values())), files)

    return {
        role: kit.check(Font("", ()), font, role, given[role]) if role in given else _theme().font(role)
        for role in FONT_ROLES
    }


def _shared_font(kit: _Kit, key: str, value: str) -> Path:
    """The file of `SHARED_FONTS` that `value` (`tabard:Name.otf`) names.

    Returns:
        The font file.
    """
    name = value.removeprefix(SHARED_FONT_PREFIX)
    available = sorted(file.name for file in SHARED_FONTS.iterdir() if file.suffix.lower() in FONT_FILES)
    if name not in available:
        raise kit.fail(unknown(f"{key} font of tabard's own", name, available))
    return SHARED_FONTS / name


def _installed(kit: _Kit, key: str, family: str) -> tuple[Path, ...]:
    """The font files (`FONT_FILES`) of the installed `family`: in the folders `TABARD_FONT_PATHS` names, else the
    system's.

    Returns:
        The files.
    """
    folders = [Path(folder) for folder in os.environ.get(FONT_PATHS, "").split(os.pathsep) if folder]
    found = engine.installed(family, folders)
    files = tuple(file for file in found if file.suffix.lower() in FONT_FILES)
    if found and not files:
        raise kit.fail(
            f"{key}: {family!r} is installed only in font collections ({', '.join(f.name for f in found)}), which "
            "tabard does not read: copy its .ttf or .otf files into the kit and give their paths"
        )
    if not files:
        raise kit.fail(
            f"{key}: no font family {family!r} is installed; install it, or give font files in the kit "
            "(fonts/Name-Regular.ttf, a list for several)"
        )
    return files


def _named(
    kit: _Kit, section: str, given: Mapping[str, object], suffixes: tuple[str, ...]
) -> dict[tuple[str, str], Path]:
    """Each file of `section` (`[logos]`, `[icons]`) by name and variant: one file for every ground, or a table of
    variants (on-light, on-dark); each a picture (`_picture`) with one of `suffixes`.

    Returns:
        The files, by name and variant.
    """

    def picture(key: str, variant: object, value: object) -> Path:
        kit.choice(key.rsplit(".", 1)[0] + " variant", variant, LOGO_VARIANTS)
        return _picture(kit, key, value, suffixes)

    named = {}
    for name, given_variants in given.items():
        # one file is the picture for every ground
        variants = dict.fromkeys(LOGO_VARIANTS, given_variants) if isinstance(given_variants, str) else given_variants
        if not isinstance(variants, dict) or not variants:
            kit.problems.append(
                f"{section}.{name} must be a file, or a table of variants (on-light, on-dark), not {given_variants!r}"
            )
            continue
        for variant, value in variants.items():
            if path := kit.check(None, picture, f"{section}.{name}.{variant}", variant, value):
                named[name, variant] = path
    return named


def _icons(
    kit: _Kit, given: Mapping[str, object], logos: Mapping[tuple[str, str], Path]
) -> dict[tuple[str, str], Path]:
    """Each icon's SVG files by variant (`_named`), or a logo's of `logos` where the icon names one (`{ logo = "mark"
    }`, one file for a drawing): both variants, as a diagram draws an icon on either ground; SVG; a view box
    (`view_box`), which a diagram fits the icon by; and no `<style>` element, whose rules would reach the whole diagram
    it is drawn in.

    Returns:
        The files, by name and variant, in the order of `given`.
    """
    named = {name for name, _ in logos}
    borrowed = {
        name: value["logo"] for name, value in given.items() if isinstance(value, dict) and set(value) == {"logo"}
    }
    found = _named(kit, "icons", {name: value for name, value in given.items() if name not in borrowed}, ICON_SUFFIXES)
    for name, logo in borrowed.items():
        if logo not in named:
            kit.problems.append(unknown(f"icons.{name}.logo", logo, sorted(named)))
            continue
        for (other, variant), path in logos.items():
            if other != logo:
                continue
            if path.suffix.lower() not in ICON_SUFFIXES:
                relative = path.relative_to(kit.folder).as_posix()
                kit.problems.append(f"icons.{name}.{variant} {relative!r} is not a .svg file: an icon is SVG")
                continue
            found[name, variant] = path
    icons = {
        (name, variant): found[name, variant] for name in given for variant in LOGO_VARIANTS if (name, variant) in found
    }
    for name in dict.fromkeys(name for name, _ in icons):
        if any((name, variant) not in icons for variant in LOGO_VARIANTS):
            kit.problems.append(f"icons.{name}: give both variants (on-light, on-dark), or one file for both")
    for (name, variant), path in icons.items():
        root = ElementTree.parse(path).getroot()  # noqa: S314  (as `_picture`)
        if view_box(root) is None:
            kit.problems.append(
                f"icons.{name}.{variant} {path.name!r} has no view box (viewBox, four numbers, its width and height "
                "above 0): export it with one"
            )
        if any(element.tag == SVG_STYLE for element in root.iter()):
            kit.problems.append(
                f"icons.{name}.{variant} {path.name!r} holds a <style> element, whose rules would reach the whole "
                "diagram: export it with presentation attributes (fill, stroke) instead"
            )
    return icons


def view_box(root: ElementTree.Element) -> tuple[float, float, float, float] | None:
    """The view box of the SVG element `root`: its left, top, width and height (SVG 2, numbers apart by spaces or a
    comma).

    Returns:
        The box, or None when `root` has none, or one with no width or height.
    """
    numbers = re.split(r"[\s,]+", root.get("viewBox", "").strip())
    if len(numbers) != 4 or not all(NUMBER.fullmatch(number) for number in numbers):
        return None
    left, top, wide, tall = map(float, numbers)
    return (left, top, wide, tall) if wide > 0 and tall > 0 else None


def _picture(kit: _Kit, key: str, value: object, suffixes: tuple[str, ...] = PICTURES) -> Path:
    """The picture of the kit `value` names at `key` (a logo, an icon, a piece of art): a path inside the kit, to a file
    with one of `suffixes`: an SVG file that parses with `<svg>` as its root, or a raster picture (`RASTERS`) of the
    format its suffix names.

    Returns:
        Its path.
    """
    path = kit.file(key, value, suffixes)
    if path.suffix.lower() in RASTERS:
        data = path.read_bytes()
        media = RASTERS[path.suffix.lower()]
        if _format(data) != media or pixels(data) is None:
            raise kit.fail(f"{key} {value!r} is not a {media.removeprefix('image/').upper()} picture, as its name says")
        return path
    try:
        # expat (2.4 and later, bundled with CPython 3.12+) caps entity expansion and never fetches external entities,
        # so a hostile kit cannot exhaust memory or read other files through its SVG
        root = ElementTree.parse(path).getroot()  # noqa: S314  (see above)
    except ElementTree.ParseError as error:
        raise kit.fail(f"{key} {value!r} is not valid SVG: {error}") from error
    if root.tag != SVG_ROOT:
        raise kit.fail(f"{key} {value!r} is not SVG: its root element is {root.tag!r}, not <svg>")
    return path


def _format(data: bytes) -> str | None:
    """The raster format of `data` by its signature: PNG (PNG 5.2), JPEG (ITU T.81, the SOI marker), WebP (a RIFF
    file of form WEBP, RFC 9649).

    Returns:
        Its media type (as `RASTERS` names it), or None.
    """
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def pixels(data: bytes) -> tuple[int, int] | None:
    """The width and height in pixels of the raster picture `data`: from a PNG's IHDR (PNG 11.2.2), a JPEG's start of
    frame (ITU T.81, B.2.2), a WebP's VP8, VP8L or VP8X header (RFC 9649, 2.5 to 2.7).

    Returns:
        The size, or None when `data` is none of those.
    """
    found = _format(data)
    if found == "image/png" and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return width, height
    if found == "image/jpeg":
        at = 2
        while at + 9 <= len(data) and data[at] == 0xFF:
            marker = data[at + 1]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):  # a start of frame, not DHT, JPG, DAC
                height, width = struct.unpack(">HH", data[at + 5 : at + 9])
                return width, height
            at += 2 + struct.unpack(">H", data[at + 2 : at + 4])[0]
        return None
    if found == "image/webp" and len(data) >= 30:
        chunk = data[12:16]
        if chunk == b"VP8 ":
            width, height = struct.unpack("<HH", data[26:30])
            return width & 0x3FFF, height & 0x3FFF
        if chunk == b"VP8L":
            bits = int.from_bytes(data[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if chunk == b"VP8X":
            return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    return None


def as_svg(path: Path) -> bytes:
    """A kit's picture (a logo, a piece of art; checked when the kit loaded) as an SVG document, which every writer
    draws: an SVG as it is, a raster picture as an SVG holding it, `PIXELS_PER_PX` of its pixels to a CSS pixel.

    Returns:
        The document.
    """
    data = path.read_bytes()
    if path.suffix.lower() not in RASTERS:
        return data
    size = cast(tuple[int, int], pixels(data))  # checked at load
    width, height = (f"{side / PIXELS_PER_PX:g}" for side in size)
    source = f"data:{RASTERS[path.suffix.lower()]};base64,{base64.b64encode(data).decode()}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f'<image width="{width}" height="{height}" href="{source}"/></svg>'
    ).encode()


def _assets(kit: _Kit) -> dict[str, Path]:
    """The files of the kit's `assets/` folder, by their path in it; each a picture or a PDF (`ASSET_SUFFIXES`)."""
    folder = kit.folder / "assets"
    assets = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            if path.suffix.lower() not in ASSET_SUFFIXES:
                kit.problems.append(f"{path.relative_to(kit.folder).as_posix()!r} is not SVG, PDF, PNG, JPEG or WebP")
            assets[path.relative_to(folder).as_posix()] = path
    return assets


def _page(
    kit: _Kit,
    settings: Mapping[str, Any],
    *,
    logos: Mapping[tuple[str, str], Path],
    palettes: Mapping[str, tuple[Mapping[str, str], tuple[str, ...]]],
) -> Page:
    """The page options, each checked. A placed logo is the kit's first, in the variant each mode's page needs.

    Returns:
        The options.
    """
    page = Page(
        paper=kit.check("a4", _paper, kit, settings["paper"]),
        title=kit.check("plain", kit.choice, "page.title", settings["title"], TITLES),
        running=kit.check("quiet", kit.choice, "page.running", settings["running"], RUNNING),
        logo=kit.check("none", kit.choice, "page.logo", settings["logo"], LOGO_PLACES),
        figure_shrink=kit.check(1.0, kit.number, "page.figure-shrink", settings["figure-shrink"], least=0, most=1),
        empty=kit.check(1.0, kit.number, "page.empty", settings["empty"], least=0, most=1),
        lead_in=kit.check(0, _lines, kit, "page.lead-in", settings["lead-in"]),
        columns=kit.check(1, _count, kit, "page.columns", settings["columns"]),
        gutter=kit.check(0.0, kit.number, "page.gutter", settings["gutter"], least=0),
        measure=kit.check(MIN_MEASURE, kit.number, "page.measure", settings["measure"], least=MIN_MEASURE),
    )
    if page.logo != "none":
        _logo_on(kit, "page.logo", logos, {mode: colors["background"] for mode, (colors, _) in palettes.items()})
    return page


def _paper(kit: _Kit, value: object) -> str:
    """`[page] paper`, a format (`formats.size`).

    Returns:
        The format, as the kit writes it.
    """
    try:
        formats.size(cast(str, value), key="page.paper")
    except (InvalidError, TypeError) as error:
        raise kit.fail(str(error)) from None
    return cast(str, value)


def _lines(kit: _Kit, key: str, value: object) -> int:
    """A count of lines at `key`: a whole number, 0 or more.

    Returns:
        The count.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise kit.fail(f"{key} {value!r} must be a whole number of lines, 0 or more")
    return value


def _count(kit: _Kit, key: str, value: object) -> int:
    """A count at `key`: a whole number, 1 or more.

    Returns:
        The count.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise kit.fail(f"{key} {value!r} must be a whole number, 1 or more")
    return value


def _logo_on(
    kit: _Kit, key: str, logos: Mapping[tuple[str, str], Path], grounds: Mapping[str, str], place: str = ""
) -> None:
    """The kit has a logo, and its first has the variant each of `grounds` (a colour by mode) needs (`variant`); a
    problem names the ground's `place` after its colour."""
    if not logos:
        raise kit.fail(f"{key} places a logo, but the kit has no [logos]")
    first = next(iter(logos))[0]
    for mode, ground in grounds.items():
        needed = variant(ground)
        if (first, needed) not in logos:
            raise kit.fail(
                f"{key} places logo {first!r} (the first in [logos]) on {ground}{place} in the {mode} mode, which "
                f"needs its {needed} variant: give logos.{first}.{needed}, or one file for both"
            )


# --- slide layouts ----------------------------------------------------------------------------------------------------


def _names(styles: Mapping[str, Mapping[str, Any]], page: Page, opacity: float) -> Names:
    """What the kit's layouts and art may name, and what they take from the kit when they give nothing.

    Returns:
        The names.
    """
    text, metric = styles["text"], styles["metric"]
    return Names(
        roles=ROLES[:-1],
        sizes=SIZES,
        spaces=SPACES,
        fonts=FONT_ROLES,
        corners=LOGO_PLACES,
        title=(styles["slide"]["title_size"], text["heading"], "heading"),
        text=(text["size"], text["color"], "body"),
        value=(metric["value_size"], metric["value"], "heading"),
        label=metric["label"],
        number=styles["running"]["text"],
        running=(styles["running"]["size"], styles["running"]["text"]),
        heading_weight=text["heading_weight"],
        logo=page.logo,
        rule_length=styles["slide"]["rule_length"],
        opacity=opacity,
    )


def _art(kit: _Kit, key: str, value: object, names: Names) -> tuple[Art, ...]:
    """The kit's own art at `key` (`[[art.slide]]`, `[[art.page]]`), read as a layout's is, each picture it names
    checked.

    Returns:
        The pieces, in order.
    """
    try:
        pieces = layouts.read_art(key, value, names)
    except Problems as problems:
        kit.problems.extend(problems.problems)
        return ()
    _pictures(kit, key, pieces)
    return pieces


def _pictures(kit: _Kit, key: str, pieces: Sequence[Art]) -> None:
    """Each file the art at `key` names is a picture inside the kit (`_picture`), and one fitted whole (`contain`) has a
    shape to fit: a view box."""
    for index, piece in enumerate(pieces):
        for path in dict.fromkeys(piece.asset.values() if piece.asset is not None else ()):
            found = kit.check(None, _picture, kit, f"{key}[{index}].asset", path)
            shape = None if found is None or piece.fit != "contain" else ElementTree.fromstring(as_svg(found))  # noqa: S314  (checked as SVG)
            if shape is not None and view_box(shape) is None:
                kit.problems.append(
                    f"{key}[{index}].asset {path!r} has no view box (viewBox, four numbers), so it has no shape to "
                    'fit whole: give it one, or leave fit = "cover"'
                )


def _layouts(kit: _Kit, where: Mapping[str, Any], names: Names, page: Page) -> dict[str, Layout]:
    """The kit's slide layouts: tabard's own, then each pack's it names, then each of its folders' (`[layout]`), in
    order; a layout replaces one of the same name from an earlier folder. Those it hides are left out; the rest are
    read against the names the kit allows.

    Returns:
        The layouts by name.
    """
    folders: list[Path] = kit.check([], _places, kit, where)
    files = {file.stem: file for folder in folders for file in sorted(folder.glob("*.toml"))}
    hidden: list[str] = kit.check([], _hidden, kit, where.get("hide", []), files, page)
    for name in hidden:
        del files[name]
    found: dict[str, Layout] = {}
    for name, file in files.items():
        try:
            found[name] = layouts.read(file, names)
        except Problems as problems:
            kit.problems.extend(problems.problems)
    return found


def _hidden(kit: _Kit, hide: object, files: Mapping[str, Path], page: Page) -> list[str]:
    """The layouts `[layout] hide` names: each one the kit has, and not one a deck falls back to (`SLIDE`, `HEADLINE`)
    nor a report's own pages (`Page.layouts`).

    Returns:
        Their names.
    """
    if not isinstance(hide, list) or not all(isinstance(name, str) for name in hide):
        raise kit.fail(f"layout.hide must be a list of layouts' names, not {hide!r}")
    for name in hide:
        if name in (SLIDE, HEADLINE):
            raise kit.fail(f"layout.hide {name!r}: a deck needs it, for a slide that names no layout")
        if name in page.layouts:
            raise kit.fail(f"layout.hide {name!r}: a report needs it, for its pages ([page] title and running)")
        if name not in files:
            raise kit.fail(unknown("layout.hide layout", name, files))
    return list(dict.fromkeys(hide))


def _places(kit: _Kit, where: Mapping[str, Any]) -> list[Path]:
    """The folders the kit takes layouts from, in order: tabard's own, its packs', then its own.

    Returns:
        The folders.
    """
    packs = where.get("packs", [])
    if not isinstance(packs, list) or not all(isinstance(pack, str) for pack in packs):
        raise kit.fail(f"layout.packs must be a list of installed layout packs' names, not {packs!r}")
    installed = {point.name: point for point in metadata.entry_points(group=PACKS)}
    for pack in packs:
        if pack not in installed:
            raise kit.fail(
                unknown("layout.packs pack", pack, installed)
                if installed
                else f"layout.packs names {pack!r}, but no layout pack is installed (entry point group {PACKS!r})"
            )
    paths = where.get("paths")
    if paths is None:
        own = [kit.folder / LAYOUT_FOLDER] if (kit.folder / LAYOUT_FOLDER).is_dir() else []
    elif not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
        raise kit.fail(f"layout.paths must be a list of folders, relative to the kit or absolute, not {paths!r}")
    else:
        own = kit.folders("layout.paths", paths)
    return [layouts.BUILT_IN, *(Path(str(resources.files(installed[pack].module))) for pack in packs), *own]


def _resolve(brand: Brand, color: str, mode: str) -> str:
    """A layout's or art's colour (a role, or `#RRGGBB` of its own) in `mode`."""
    return color if color.startswith("#") else brand.color(cast(ColorRole, color), mode)


def _fits(kit: _Kit, brand: Brand, layout: Layout) -> None:
    """What `layout` needs of the kit, in each mode: its text readable on its grounds (over a photo, on the veil over
    the darkest and the lightest photo), its art's SVGs in the kit and in the variant its background needs, its
    logo."""
    _pictures(kit, f"{layout.file}: art", layout.art)
    paper, margin = layout.paper or formats.size(brand.page.paper), brand.space("margin", "page")
    needs: dict[str, str] = {}
    for mode in brand.modes:
        background = _resolve(brand, layout.background, mode)
        needs.setdefault(variant(background), "its background")
        for pair in layout.reads(paper, margin):
            text, ground = _resolve(brand, pair.text, mode), _resolve(brand, pair.ground, mode)
            # a veil at `veil` opacity over what lies beneath it: a band over the page, else a photo of any colour (the
            # worst photo beneath is black or white)
            beneath = [BLACK, WHITE] if pair.beneath is None else [_resolve(brand, pair.beneath, mode)]
            grounds = [ground] if pair.veil == 1 else [mix(under, ground, pair.veil) for under in beneath]
            ratio = min(contrast(text, on) for on in grounds)
            if ratio < MIN_TEXT_CONTRAST:
                over = "any photo" if pair.beneath is None else beneath[0]
                kit.problems.append(
                    f"{layout.file}: {pair.key} {text} on {pair.on} {ground}"
                    f"{f' at {pair.veil:g} over {over}' if pair.veil < 1 else ''} has contrast {ratio:.2f}:1 in the "
                    f"{mode} mode, below {MIN_TEXT_CONTRAST}:1"
                )
        if layout.logo != "none":
            try:
                _logo_on(kit, f"{layout.file}: logo", brand._logos, {mode: background})  # noqa: SLF001  (its own module)
            except _Problem as problem:
                kit.problems.append(str(problem))
    _variants(kit, f"{layout.file}: art", layout.art, needs)


def _pages_fit(kit: _Kit, brand: Brand, layout: Layout) -> None:
    """What a page layout needs of the kit: the layout its later pages take; every boxed area on its paper (its own,
    else the kit's), and a part of each piece of its art; each size in points at least the kit's minimum for a page;
    each logo an area names one of the kit's; a flow and that of its later pages in agreement (`_flows_agree`). (A
    logo area shows the variant its page's ground needs; `Brand.logo` names a missing one when a document draws it;
    the page's gap round the flow is checked when a report takes the layout, `Layout.crowding`, and a layout's boxes
    on another paper when a document takes it, so a kit loads whatever tabard's own layouts it never uses.)"""
    where = str(layout.file)
    if layout.next is not None and layout.next not in brand.pages:
        kit.problems.append(f"{where}: {unknown('next', layout.next, brand.pages)}")
        return
    paper = layout.paper or formats.size(brand.page.paper)
    kit.problems += [f"{where}: {problem}" for problem in layout.off(paper, brand.space("margin", "page"))]
    least = brand.size("minimum", "page")
    for area in layout.areas.values():
        key = f"{where}: areas.{area.name}"
        if area.points is not None and area.points < least:
            kit.problems.append(
                f"{key}.size {area.points:g} pt is below the kit's minimum for a page, {least:g} pt "
                "([type.page] minimum)"
            )
        if area.logo is not None and area.logo not in brand.logos:
            kit.problems.append(
                f"{key}.{unknown('logo', area.logo, brand.logos)}"
                if brand.logos
                else f"{key}.logo names logo {area.logo!r}, but the kit has no [logos]"
            )
    if layout.flows:
        _flows_agree(kit, brand, layout, brand.pages[layout.next or layout.name], where)
        _under_flow(kit, brand, layout, where)


def _under_flow(kit: _Kit, brand: Brand, layout: Layout, where: str) -> None:
    """Each piece of a page layout's own art in a colour that lies under its flow, on the kit's paper, is a ground the
    report's text and graphics are seen on, in each mode: they keep their contrast on it (`_leaves`: text refuses the
    kit, a graphic is in its `lint`)."""
    left, top, width, height = _flow(brand, layout)
    paper = formats.size(brand.page.paper)
    for index, piece in enumerate(layout.art):
        if piece.color is None:  # an SVG's colours are the kit's choice
            continue
        x, y, across, down = piece.on(paper, layout.scale(paper))
        if x >= left + width or left >= x + across or y >= top + height or top >= y + down:
            continue
        for mode in brand.modes:
            background = brand.color("background", mode)
            ground = mix(background, _resolve(brand, piece.color, mode), piece.opacity)
            _leaves(
                kit, brand, ground, mode, f"{where}: art[{index}] {piece.color} at {piece.opacity:g} under the flow"
            )


def _flow(brand: Brand, layout: Layout) -> tuple[float, float, float, float]:
    """The box of `layout`'s flow on the kit's paper, in millimetres (`Area.on`).

    Returns:
        Its left, top, width and height.
    """
    area = next(area for area in layout.areas.values() if area.takes == FLOW)
    return area.on(formats.size(brand.page.paper), brand.space("margin", "page"))


def _flows_agree(kit: _Kit, brand: Brand, first: Layout, later: Layout, where: str) -> None:
    """The flows of a report's first page (`first`) and its later pages (`later`) share their left, width and foot
    (Word keeps one set of margins), the first's top not above the later's; a problem names `where` they meet. Each
    has a flow: a report's content runs in it."""
    still = [one.name for one in (first, later) if not one.flows]
    if still:
        kit.problems.append(f"{where}: {', '.join(map(repr, still))}, a report's page, has no flow for its content")
        return
    flow, after = _flow(brand, first), _flow(brand, later)
    if (flow[0], flow[2], flow[1] + flow[3]) != (after[0], after[2], after[1] + after[3]) or flow[1] < after[1]:
        kit.problems.append(
            f"{where}: the flow {list(flow)} of {first.name!r} and that of {later.name!r}, its later pages, "
            f"{list(after)} must share their left, width and foot (Word keeps one set of margins), its top not above "
            "theirs"
        )


SVG_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
"""A number of an SVG's `viewBox`."""
VIEW_BOX_PARTS = 4
"""The numbers of an SVG's `viewBox`: its left, top, width and height."""
GENERIC_FAMILIES = ("serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui")
"""CSS Fonts 4's generic font families: a name that is no family of any file."""


def _svg_text(
    kit: _Kit, brand: Brand, logos: Mapping[tuple[str, str], Path], icons: Mapping[tuple[str, str], Path]
) -> None:
    """Each logo and icon's text is set in a family the kit has (its three roles): a page has no other font, so text in
    another would not draw. A `font-family` list is met by any of its families the kit has; a list of generic families
    only names no font, so it is not a problem here."""
    named = ", ".join(sorted({brand.font(role).family for role in FONT_ROLES}))
    keys = {path: f"logos.{name}.{variant}" for (name, variant), path in logos.items()}
    keys |= {path: f"icons.{name}.{variant}" for (name, variant), path in icons.items() if path not in keys}
    for path, key in keys.items():
        if path.suffix.lower() not in ICON_SUFFIXES:
            continue
        relative = path.relative_to(kit.folder).as_posix() if path.is_relative_to(kit.folder) else str(path)
        try:
            drawn = engine.svg_texts(path.read_text(encoding="utf-8"), brand.font_files)
        except InvalidError as error:
            kit.problems.append(f"{key} {relative!r}: {error}")
            continue
        root = ElementTree.parse(path).getroot()  # noqa: S314  (as `_picture`)
        for cut in _text_past_view(drawn, root, brand):
            kit.problems.append(f"{key} {relative!r}: {cut}")
        for family in foreign_families(drawn, brand):
            kit.problems.append(
                f"{key} {relative!r}: its text is set in {family!r}, a family the kit does not have "
                f"(its fonts are {named}): set the text in one of them, or outline it in the logo's editor"
            )


def foreign_families(drawn: engine.SvgTexts, brand: Brand) -> list[str]:
    """The family each `font-family` list of a text of the SVG `drawn` names first, for each list that names a family
    but none the brand has (its three roles): the text is drawn in a fallback font. A list is met by any of its
    families the brand has; a list of generic families only names no font. A text naming no family is set in the
    brand's first font, so it is never one of these.

    Returns:
        The families, each once, in alphabetical order.
    """
    have = {brand.font(role).family.casefold() for role in FONT_ROLES}
    found = set()
    for names in {span.families for text in drawn.texts for span in text.spans}:
        specific = [name for name in names if name.casefold() not in GENERIC_FAMILIES]
        if specific and not any(name.casefold() in have for name in specific):
            found.add(specific[0])
    return sorted(found)


def _logo_sheet(brand: Brand) -> str:
    """One SVG of every logo of `brand` in each variant it has: a row per logo, a tile per variant on the ground that
    variant is made for (the page, and the dark mode's page, or the kit's ink where it has no dark mode), each
    labelled with its name and variant, the logos inlined as data URIs.

    Returns:
        The SVG.
    """
    names = brand.logos
    light = brand.color("background")
    ink = brand.color("text")
    grounds = {"on-light": light, "on-dark": brand.color("background", "dark") if "dark" in brand.modes else ink}
    (tile_w, tile_h), pad = SHEET_TILE, SHEET_PAD
    row_h = tile_h + SHEET_LABEL + pad
    family = escape(brand.font("body").family, {'"': "&quot;"})
    parts = []
    for row, name in enumerate(names):
        for column, ground in enumerate(VARIANTS):
            if (name, ground) not in brand._logos:  # noqa: SLF001  (its own class)
                continue
            x, y = pad + column * (tile_w + pad), pad + row * row_h
            file = brand._logos[name, ground]  # noqa: SLF001  (its own class)
            media = "image/svg+xml" if file.suffix.lower() == ".svg" else RASTER_TYPES[file.suffix.lower()]
            uri = f"data:{media};base64,{base64.b64encode(file.read_bytes()).decode()}"
            parts.append(
                f'<rect x="{x}" y="{y}" width="{tile_w}" height="{tile_h}" fill="{grounds[ground]}" '
                f'stroke="{brand.color("border")}"/>'
                f'<image href="{uri}" x="{x + pad / 2}" y="{y + pad / 2}" '
                f'width="{tile_w - pad}" height="{tile_h - pad}" '
                f'preserveAspectRatio="xMidYMid meet"/>'
                f'<text x="{x}" y="{y + tile_h + SHEET_LABEL}" font-family="{family}" font-size="{SHEET_LABEL}" '
                f'fill="{ink}">{escape(name)} · {ground}</text>'
            )
    width, height = pad + 2 * (tile_w + pad), pad + len(names) * row_h
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" fill="{light}"/>{"".join(parts)}</svg>'
    )


def _text_past_view(drawn: engine.SvgTexts, root: ElementTree.Element, brand: Brand) -> list[str]:
    """What each text of an SVG, set in one of the kit's families, runs out of its box as the SVG draws it (its size,
    family, transforms and place as its CSS gives them: `engine.svg_texts`): the page clips it, so a tag line is cut
    there and nowhere else. The box is the root's `viewBox`, else its width. A text in no family of the kit is not
    measured: its family is a problem of its own (`_svg_text`), and no font of the page draws it.

    Returns:
        A sentence per text that runs out, with where it spans and the box's.
    """
    view = SVG_NUMBER.findall(root.attrib.get("viewBox", ""))
    boxed = len(view) == VIEW_BOX_PARTS
    left, width = (float(view[0]), float(view[2])) if boxed else (0.0, drawn.width)
    units = width / drawn.width  # user units per unit of the drawn SVG
    ours = {brand.font(role).family.casefold() for role in FONT_ROLES}
    cut = []
    for text in drawn.texts:
        said = " ".join(text.text.split())
        if not said or not any(name.casefold() in ours for span in text.spans for name in span.families):
            continue
        if text.left < 0 or text.right > drawn.width:
            cut.append(
                f"its text {said!r} runs past the {'viewBox' if boxed else 'width'} (it spans "
                f"{left + text.left * units:.0f} to {left + text.right * units:.0f}, the box is {left:g} to "
                f"{left + width:g}): widen the viewBox, or outline the text in the logo's editor"
            )
    return cut


def _kit_art_fits(kit: _Kit, brand: Brand) -> None:
    """What the kit's own art needs: the variant of each ground it sits on (under every layout that draws it, behind a
    report's pages or its cover, in each mode), each missing one named once; the text and graphics of the kit's styles
    seen on each coloured shape that may lie under content (a page's, at its opacity over the page; a slide's, and a
    layout's own under its body, at the least of its opacity and `[art] under-content`: lint refuses more under a
    table, a figure or a metric), `_leaves`; and the variant of a placed logo a cover's ground needs."""
    slides: dict[str, str] = {}
    for layout in brand.layouts.values():
        if layout.kit_art:
            for mode in brand.modes:
                background = _resolve(brand, layout.background, mode)
                slides.setdefault(variant(background), f"layout {layout.name!r}'s background in the {mode} mode")
    _variants(kit, "art.slide", brand.art["slide"], slides)
    pages: dict[str, str] = {}
    for mode in brand.modes:
        background = brand.color("background", mode)
        pages.setdefault(variant(background), f"a report's page in the {mode} mode")
        arts = [("art.page", brand.art["page"], 1.0), ("art.slide", brand.art["slide"], brand.art_under_content)]
        arts += [
            (f"{one.file}: art", one.art, brand.art_under_content)
            for one in brand.layouts.values()
            if BODY in one.areas
        ]
        for key, pieces, strongest in arts:
            for index, piece in enumerate(pieces):
                if piece.color is None:  # an SVG's colours are the kit's choice
                    continue
                opacity = min(piece.opacity, strongest)  # a slide's art may lie under content only up to the kit's own
                ground = mix(background, _resolve(brand, piece.color, mode), opacity)
                _leaves(
                    kit,
                    brand,
                    ground,
                    mode,
                    f"{key}[{index}] {piece.color} at {opacity:g} over background {background}",
                )
    _variants(kit, "art.page", brand.art["page"], pages)
    covers = {mode: brand.style("cover", mode).background for mode in brand.modes}  # a cover page's ground
    needs: dict[str, str] = {}
    for mode, ground in covers.items():
        needs.setdefault(variant(ground), f"a report's cover in the {mode} mode")
    _variants(kit, "art.cover", brand.art["cover"], needs)
    if brand.pages[brand.page.layouts[0]].title == "cover" and brand.page.logo != "none":
        try:
            _logo_on(kit, "page.logo", brand._logos, covers, ", a report's cover,")  # noqa: SLF001  (its own module)
        except _Problem as problem:
            kit.problems.append(str(problem))


def _variants(kit: _Kit, key: str, pieces: Sequence[Art], needs: Mapping[str, str]) -> None:
    """Each asset of the art at `key` has every variant `needs` names (a variant: the ground that needs it)."""
    for index, piece in enumerate(pieces):
        for needed, ground in needs.items():
            if piece.asset is not None and needed not in piece.asset:
                kit.problems.append(f"{key}[{index}] has no {needed} asset, which {ground} needs")


NAMES = MappingProxyType(
    {
        "role": ROLES[:-1],
        "ground": (*ROLES[:-1], CLEAR),
        "fill": FILLED,
        "size": SIZES,
        "place": LEGEND_PLACES,
        "font": FONT_ROLES,
        "slant": ("normal", "italic"),
        "citation-form": CITATION_FORMS,
    }
)
"""What a value of each naming kind may name."""


def _typed(kit: _Kit, section: str, given: object) -> dict[str, Any]:
    """`[section]`'s values by field name (`TYPED`), each checked for its kind; the theme's for any left out."""
    settings = _settings(kit, section, given)
    theme = _theme_settings()[section]
    values = {}
    for part in fields(TYPED[section]):
        key = part.name.replace("_", "-")
        # a value that fails is replaced by the theme's, so what is read before the problems are reported never sees it
        values[part.name] = kit.check(theme[key], _value, kit, f"{section}.{key}", settings[key], part.metadata["kind"])
    if section == "text":  # the heading levels are sized from these two, so they name type elements
        for key in ("size", "heading-size"):
            if settings[key] in LEVELS:
                kit.problems.append(
                    f"{unknown(f'text.{key}', settings[key], TYPE_ELEMENTS)}: the heading levels are sized from it"
                )
                values[key.replace("-", "_")] = "body"
    return values


def _value(kit: _Kit, key: str, value: object, kind: str) -> object:
    """`value` at `key`, checked for its `kind` (see the kinds above the style types)."""
    if kind in NAMES:
        return kit.choice(key, value, NAMES[kind])
    if kind == "flag":
        if not isinstance(value, bool):
            raise kit.fail(f"{key} {value!r} must be true or false")
        return value
    if kind == "text":
        if not isinstance(value, str):
            raise kit.fail(f"{key} {value!r} must be text")
        return value
    if kind == "color":
        return kit.color(key, value)
    if kind == "paint":  # a colour written out, else a role
        written = isinstance(value, str) and value.startswith("#")
        return kit.color(key, value) if written else _value(kit, key, value, "role")
    if kind == "count":
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise kit.fail(f"{key} {value!r} must be a whole number, 1 or more")
        return value
    if kind == "weight":  # the weight range of CSS Fonts and of OpenType's usWeightClass names: 100 to 900
        if isinstance(value, bool) or not isinstance(value, int) or not 100 <= value <= 900:
            raise kit.fail(f"{key} {value!r} must be a font weight, a whole number from 100 to 900")
        return value
    if kind == "curve":  # CSS Easing Functions 1, cubic-bezier(): x1 and x2 within 0 to 1, y1 and y2 any number
        numbers = (
            [n for n in value if isinstance(n, int | float) and not isinstance(n, bool)]
            if isinstance(value, list)
            else []
        )
        if len(numbers) != 4 or numbers != value or not (0 <= numbers[0] <= 1 and 0 <= numbers[2] <= 1):
            raise kit.fail(f"{key} {value!r} must be four numbers [x1, y1, x2, y2], x1 and x2 from 0 to 1")
        return tuple(float(n) for n in numbers)
    bounds = {"share": (0, 1), "degrees": (0, 360), "amount": (0, None)}[kind]
    return kit.number(key, value, least=bounds[0], most=bounds[1])


def _ground_of(brand: Brand, style: Style, ground: str, mode: str) -> str:
    """The colour of a ground named in `READABLE` or `SEEN`: one of the style's colours (a fill's fill colour; a clear
    ground is the page's), or `@role`, a colour outside the element.

    Returns:
        The ground, `#RRGGBB`.
    """
    if ground.startswith("@"):
        return brand.color(cast(ColorRole, ground[1:]), mode)
    value = getattr(style, ground)
    return value[1] if isinstance(value, tuple) else brand.color("background", mode) if value is None else value


def _readable(kit: _Kit, brand: Brand, element: str, mode: str) -> None:
    """Each (text, ground) pair of the element's style reaches `MIN_TEXT_CONTRAST` in `mode`."""
    style = brand.style(element, mode)
    for text, ground in style.READABLE:
        on = _ground_of(brand, style, ground, mode)
        ratio = contrast(getattr(style, text), on)
        if ratio < MIN_TEXT_CONTRAST:
            kit.problems.append(
                f"{element}.{text.replace('_', '-')} {getattr(style, text)} on {ground.lstrip('@').replace('_', '-')} "
                f"{on} has contrast {ratio:.2f}:1 in the {mode} mode, below {MIN_TEXT_CONTRAST}:1"
            )


def _seen(kit: _Kit, brand: Brand, element: str, mode: str) -> None:
    """Each (graphic, ground) pair of `SEEN` for the element reaches `MIN_MARK_CONTRAST` in `mode`, else the kit's
    `faint` says so; a graphic the kit sets to none is not drawn, so not checked."""
    style = brand.style(element, mode)
    for graphic, ground in SEEN[element]:
        color = getattr(style, graphic)
        if color is None:
            continue
        on = _ground_of(brand, style, ground, mode)
        ratio = contrast(color, on)
        if ratio < MIN_MARK_CONTRAST:
            kit.faint.append(
                (
                    mode,
                    f"{element}.{graphic.replace('_', '-')} {color} on {ground.lstrip('@').replace('_', '-')} "
                    f"{on} has contrast {ratio:.2f}:1 in the {mode} mode, below {MIN_MARK_CONTRAST:g}:1",
                )
            )


def _leaves(kit: _Kit, brand: Brand, ground: str, mode: str, lead: str) -> None:
    """What a page-ground element cannot be seen on if its ground is `ground` (`#RRGGBB`) in `mode`; art drawn under
    content makes such a ground. Each text colour of the kit's styles that `READABLE` sets on the page itself
    (`@background`, or a clear ground) below `MIN_TEXT_CONTRAST` on it is a problem of the kit; each graphic of `SEEN`
    on the page below `MIN_MARK_CONTRAST`, one of its `faint`. Each is worded `lead` (what makes the ground), then what
    it leaves."""
    for element in STYLES:
        style = brand.style(element, mode)
        for pairs, least in ((style.READABLE, MIN_TEXT_CONTRAST), (SEEN.get(element, ()), MIN_MARK_CONTRAST)):
            for front, on in pairs:
                color = getattr(style, front)
                if color is None or not (
                    on == "@background" or (not on.startswith("@") and getattr(style, on) is None)
                ):
                    continue
                ratio = contrast(color, ground)
                if ratio < least:
                    message = (
                        f"{lead} leaves {element}.{front.replace('_', '-')} {color} at contrast {ratio:.2f}:1 in the "
                        f"{mode} mode, below {least:g}:1"
                    )
                    if least == MIN_TEXT_CONTRAST:
                        kit.problems.append(message)
                    else:
                        kit.faint.append((mode, message))


# --- a new kit's file -------------------------------------------------------------------------------------------------

NOTES: Mapping[str, str] = MappingProxyType(
    {
        "colors": f"[colors.light]: colours as '#RRGGBB' by role: {', '.join(ROLES[:-1])}, and series (a list: the "
        "data palette, each colour 3:1 on the background). A role left out is derived from those given, by the rules "
        "of [derive].",
        "colors.dark": "[colors.dark]: the same roles for a dark mode, primary required; without it the kit has a "
        "light mode only.",
        "fonts": f"[fonts]: {', '.join(FONT_ROLES)}: a font file in this folder or a list of files of one family "
        '(regular, italic, bold ...), such as body = ["fonts/Body-Regular.ttf", "fonts/Body-Bold.ttf"]: static '
        f"weights, or a variable font whose default weight is {REGULAR}. Or the name of an installed family, such as "
        f'mono = "Courier Prime": its files are found at load ({FONT_PATHS} names the folders to look in instead of '
        "the system's), and a kit that names one loads only where it is installed. A role left out uses the built-in "
        "theme's font.",
        "logos": '[logos]: name = "logos/name.svg" (one file for every ground), or name = { on-light = '
        '"logos/name.svg", on-dark = "logos/name-dark.svg" }: SVG (best: sharp at any size), or PNG, JPEG or WebP; '
        "[page] logo places the first, in the variant the ground under it needs. Other files (pictures, PDF) go in "
        "assets/.",
        "icons": '[icons]: name = "icons/name.svg", or name = { on-light = ..., on-dark = ... } as [logos], or name = '
        '{ logo = "mark" } for a logo of [logos] (one file for one drawing): SVG only, '
        'for a diagram\'s nodes (g.add("Hub", icon="name")) beside the Lucide icons; where both have a name, the '
        "kit's is drawn. An icon in currentColor (or with no colour of its own) takes the node's icon colour; one in "
        "colours of its own keeps them. No <style> element: presentation attributes (fill, stroke) only.",
        "art": "[art]: the kit's own art, behind the content. A piece (a table of [[art.slide]] or [[art.page]]) is "
        'asset = "logos/mark.svg" (a picture in this folder, as a logo, or { on-light = ..., on-dark = ... }) or '
        'shape = "rect" or '
        '"circle" with a color (a role or #RRGGBB); box = [left, top, width, height] in shares of the slide or the '
        "paper, reaching past an edge for a bleed (cut at it): [-0.2, 0, 1.4, 1]; opacity.",
        "layout": f'[layout]: where the kit\'s slide layouts are: paths = ["{LAYOUT_FOLDER}"] (folders of layout '
        "files, relative to this folder; the default, read when it exists), packs = [] (installed layout packs, by "
        'name), hide = ["timeline"] (layouts to leave out). Each folder in turn, tabard\'s own first, then each pack, '
        "then each path: a layout replaces one of the same name before it; print(tabard.Brand.load(...).layouts) lists "
        "them.",
        "type": "[type]: the type scale: ratio, each element's steps from the base ([type.steps]), and each medium's "
        "base and minimum size in points ([type.page], [type.slide]); see help(tabard.Brand.size).",
        "space": "[space]: millimetres for each medium ([space.page], [space.slide]); what each is: "
        "help(tabard.Brand.space).",
    }
)
"""What a new kit's file says about each section that is not a style type: its values have no field docstrings, or no
default a kit can write."""
KEY_NOTES: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {
        "art": {
            "opacity": "How strongly art is drawn, 0 (not at all) to 1, where a piece sets no opacity: the kit's and "
            "its layouts' [[art]].",
            "under-content": "The most opacity the kit's slide art may have under a slide's content: lint names "
            "each place it is stronger. 0: clear of content; 1: anywhere.",
            "slide": "Behind every slide, under its layout's art: [[art.slide]] tables. A layout opts out with "
            "kit-art = false.",
            "page": "Behind every page of a report but a cover: [[art.page]] tables, boxed in shares of the paper.",
            "cover": 'Behind a report\'s cover page only (`[page] title = "cover"`): [[art.cover]] tables, as page.',
        }
    }
)
"""What a new kit's file says above each key of a section that is not a type (whose keys have no field docstrings)."""
DOCUMENTED: Mapping[str, type[Any]] = MappingProxyType({"page": Page, **TYPED})
"""The sections whose keys are the fields of a type, each documented by its field docstring."""


def starter_kit(name: str) -> str:
    """The `tabard.toml` of a new kit named `name`: level 1 set (the name and the built-in theme's light primary);
    every other key with a default commented out at the built-in theme's value, under its field docstring; the rest
    described. Deleting the `#` before a key and before its `[section]` sets it.

    Returns:
        The file's text.
    """
    lines = [
        f"# The brand kit {name}, read by tabard: `tabard brand check <this folder>` checks it and draws a specimen.",
        "# Level 1, set below: a name and a primary colour; everything else comes from the built-in theme. To change",
        "# a value, delete the '#' before its key and before its [section].",
        "",
        f"name = {_toml(name)}",
        "",
        "[colors.light]",
        f"primary = {_toml(_theme().color('primary'))}",
        *_comment(NOTES["colors"]),
        "",
        *_comment(NOTES["colors.dark"]),
        "",
        *_comment(NOTES["fonts"]),
        "",
        *_comment(NOTES["logos"]),
        "",
        *_comment(NOTES["icons"]),
        "",
        *_comment(NOTES["layout"]),
    ]
    for section, schema in SETTINGS.items():
        kind = DOCUMENTED.get(section)
        notes = _comment(inspect.getdoc(kind) or "") if kind else _comment(NOTES[section])
        docs = _field_docs(kind) if kind else KEY_NOTES.get(section, {})
        lines += ["", *notes, *_commented(section, schema, _theme_settings()[section], docs)]
    return "\n".join(lines) + "\n"


def _commented(path: str, schema: Mapping[str, Any], values: Mapping[str, Any], docs: Mapping[str, str]) -> list[str]:
    """The table at `path`, commented out: its header, each value (under its doc, if it has one), then its tables."""
    lines = [f"#[{path}]"]
    for key, inner in schema.items():
        if inner is None:
            lines += [*_comment(docs.get(key, "")), f"#{key} = {_toml(values[key])}"]
    for key, inner in schema.items():
        if inner is not None:
            lines += ["", *_commented(f"{path}.{key}", inner, values[key], {})]
    return lines


def _comment(text: str) -> list[str]:
    """`text` as TOML comment lines, wrapped."""
    return [f"# {line}" for line in textwrap.wrap(" ".join(text.split()), 116)]


def _toml(value: object) -> str:
    """A TOML value, written: a JSON string is a TOML basic string, a number or a list is written alike, and a table of
    bare keys (a medium's `steps`) inline.

    Returns:
        The value as TOML.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "[" + ", ".join(_toml(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{key} = {_toml(item)}" for key, item in value.items()) + "}"
    if isinstance(value, str):
        return json.dumps(value)
    return repr(value)


def _field_docs(kind: type[Any]) -> dict[str, str]:
    """Each field's docstring (the string under it in the class body, which Python does not keep), by its key."""
    body = cast(ast.ClassDef, ast.parse(textwrap.dedent(inspect.getsource(kind))).body[0]).body
    return {
        item.target.id.replace("_", "-"): str(after.value.value)
        for item, after in itertools.pairwise(body)
        if isinstance(item, ast.AnnAssign)
        and isinstance(item.target, ast.Name)
        and isinstance(after, ast.Expr)
        and isinstance(after.value, ast.Constant)
    }
