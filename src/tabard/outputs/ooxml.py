"""What the Office writers share: the package (parts with their content types and relationships, zipped with fixed
dates), the theme made from the brand, the names Office selects the brand's fonts by, pictures that need no font, and
Typst's line spacing in Office's terms.

Dependency direction: the write layer, below `pptx` and `docx`. It imports `engine` (font names, pictures, measuring)
and `brand`.
"""

import functools
import posixpath
import re
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast
from xml.sax.saxutils import escape

from .. import engine
from ..blocks import SVG_UNITS, Block, math_in, points
from ..brand import RASTERS, Brand, pixels

__all__ = [
    "EMU_PER_POINT",
    "RECTANGLE",
    "Blip",
    "MathPicture",
    "Package",
    "Typeface",
    "attribute",
    "blip",
    "emu",
    "fitted",
    "pictures_of_maths",
    "pitch",
    "reach",
    "share",
    "slots",
    "text",
    "theme",
    "typeface",
]

EMU_PER_POINT = 12700
"""English Metric Units per point: 914400 to the inch (ECMA-376 Part 1, 20.1.2.1), 72 points to the inch."""
PNG_PPI = 192.0
"""The resolution of a picture's PNG fallback: twice the 96 px of a CSS inch, sharp on a high-density screen."""
ZIP_DATE = (1980, 1, 1, 0, 0, 0)
"""The date of every file in the zip: the earliest a zip holds, so the same document gives the same bytes."""
ZIP_UNIX = 3
"""The system every file in the zip says it was made on: Unix, 3 in the zip format (APPNOTE 4.4.2.2); Python's zipfile
writes the one it runs on, so a file made on Windows would differ."""
REGULAR, BOLD = 400, 700
"""The weights OpenType names regular and bold (`usWeightClass`): the two Office selects without a family of their
own."""
XML_DECLARATION = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'

RECTANGLE = '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
"""DrawingML's rectangle: a shape's or picture's geometry."""
RELATIONSHIPS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
"""The namespace of relationship types, and of `r:id` attributes."""
KINDS = {
    "core-properties": "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties",
    **{
        kind: f"{RELATIONSHIPS}/{kind}"
        for kind in (
            "officeDocument",
            "extended-properties",
            "theme",
            "image",
            "hyperlink",
            "slide",
            "slideLayout",
            "slideMaster",
            "notesSlide",
            "notesMaster",
            "presProps",
            "viewProps",
            "tableStyles",
            "styles",
            "numbering",
            "settings",
            "fontTable",
            "header",
            "footer",
            "footnotes",
        )
    },
}
"""The type of each kind of relationship (ECMA-376 Part 2, Annex E; Part 1, 15)."""
MEDIA_TYPES = {**RASTERS, ".svg": "image/svg+xml"}
"""Each picture's media type, by suffix: a kit's rasters' and SVG."""
SVG_EXTENSION = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"
"""The `a:ext` URI under which Office 2019 and later read a picture's SVG ([MS-ODRAWXML] 2.3.5)."""
SVG_NAMESPACE = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"
SVG = "http://www.w3.org/2000/svg"
CONTROL = dict.fromkeys(code for code in range(0x20) if chr(code) not in "\t\n\r")
"""The characters XML 1.0 cannot hold (2.2, `Char`: C0 controls but tab, line feed and carriage return), as a
`str.translate` table that drops them; invisible, so they are left out."""

type Slot = Literal[
    "dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"
]


def emu(points: float) -> int:
    """`points` in English Metric Units, the unit of every Office length."""
    return round(points * EMU_PER_POINT)


def text(value: str) -> str:
    """`value` as XML character data."""
    return escape(value.translate(CONTROL))


def attribute(value: str) -> str:
    """`value` as an XML attribute's value, quoted."""
    return '"' + escape(value.translate(CONTROL), {'"': "&quot;", "\n": "&#10;"}) + '"'


# --- the package ------------------------------------------------------------------------------------------------------


TEMPLATES = {
    ".dotx": ("wordprocessingml.document.main+xml", "wordprocessingml.template.main+xml"),
    ".potx": ("presentationml.presentation.main+xml", "presentationml.template.main+xml"),
}
"""The suffixes of an Office template, each with the content type of its main part as a document or a presentation has
it, and as a template has it (ECMA-376 Part 2, 10.1.2: the package is the same)."""


class Package:
    """An Office file being made: its parts, each with its content type, and the relationships between them. Parts and
    relationships keep the order they were added in, so the same document gives the same file."""

    def __init__(self) -> None:
        """Start an empty package."""
        self._parts: dict[str, tuple[str, bytes]] = {}
        self._relationships: dict[str, list[str]] = {}
        self._media: dict[tuple[bytes, str], str] = {}

    def add(self, name: str, content_type: str, content: str | bytes) -> None:
        """Add part `name` (a path in the zip, `ppt/slides/slide1.xml`); XML text gets its declaration."""
        data = (XML_DECLARATION + content).encode() if isinstance(content, str) else content
        self._parts[name] = (content_type, data)

    def relate(self, source: str, target: str, kind: str) -> str:
        """Relate part `source` (or the package, `""`) to part `target`, a relationship of `kind` (a key of `KINDS`).

        Returns:
            The relationship's id in `source`, as its XML names it (`r:id`, `r:embed`).
        """
        folder = posixpath.dirname(source)
        return self._add(source, f'Type="{KINDS[kind]}" Target={attribute(posixpath.relpath(target, folder or "."))}')

    def link(self, source: str, url: str) -> str:
        """Relate part `source` to the web address `url`, a hyperlink.

        Returns:
            The relationship's id in `source`.
        """
        return self._add(source, f'Type="{KINDS["hyperlink"]}" Target={attribute(url)} TargetMode="External"')

    def media(self, folder: str, data: bytes, suffix: str) -> str:
        """A part in `folder` holding `data`, a picture of `suffix` (`.png`, `.svg`, ...): added once per content.

        Returns:
            The part's name.
        """
        key = (data, suffix)
        if key not in self._media:
            self._media[key] = name = f"{folder}/image{len(self._media) + 1}{suffix}"
            self.add(name, MEDIA_TYPES[suffix], data)
        return self._media[key]

    def write(self, path: Path) -> None:
        """Write the package to `path` as a zip: its content types first, then each part and its relationships. A
        template's suffix (`TEMPLATES`) gives the main part a template's content type: the same package otherwise."""
        template = TEMPLATES.get(path.suffix.lower())
        if template is not None:
            document, made = template
            self._parts = {name: (kind.replace(document, made), data) for name, (kind, data) in self._parts.items()}
        defaults = {"rels": "application/vnd.openxmlformats-package.relationships+xml", "xml": "application/xml"}
        defaults |= {suffix[1:]: kind for suffix, kind in MEDIA_TYPES.items()}
        types = "".join(f'<Default Extension="{suffix}" ContentType="{kind}"/>' for suffix, kind in defaults.items())
        types += "".join(
            f'<Override PartName="/{name}" ContentType="{kind}"/>'
            for name, (kind, _) in self._parts.items()
            if posixpath.splitext(name)[1][1:] not in defaults or kind != defaults[posixpath.splitext(name)[1][1:]]
        )
        files = {
            "[Content_Types].xml": XML_DECLARATION
            + f'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">{types}</Types>'
        }
        for source, relationships in self._relationships.items():
            folder, name = posixpath.split(source)
            files[posixpath.join(folder, "_rels", f"{name}.rels")] = (
                XML_DECLARATION
                + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                + "".join(relationships)
                + "</Relationships>"
            )
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in files.items():
                archive.writestr(_entry(name), content, zipfile.ZIP_DEFLATED)
            for name, (_, data) in self._parts.items():
                archive.writestr(_entry(name), data, zipfile.ZIP_DEFLATED)

    def _add(self, source: str, relationship: str) -> str:
        found = self._relationships.setdefault(source, [])
        rid = f"rId{len(found) + 1}"
        found.append(f'<Relationship Id="{rid}" {relationship}/>')
        return rid


def _entry(name: str) -> zipfile.ZipInfo:
    """The zip's entry for the file `name`, the same on every system: dated `ZIP_DATE`, made on `ZIP_UNIX`.

    Returns:
        The entry.
    """
    entry = zipfile.ZipInfo(name, ZIP_DATE)
    entry.create_system = ZIP_UNIX
    return entry


# --- the theme --------------------------------------------------------------------------------------------------------


def slots(brand: Brand, mode: str) -> dict[Slot, str]:
    """The theme's 12 colour slots in `mode`: text, background, text-muted and sunken as the dark and light pairs, the
    first five series colours (repeated when there are fewer) and the secondary as accents, the link colour and
    text-muted as the hyperlink pair.

    Returns:
        Each slot's colour, `#RRGGBB`, in the theme's order.
    """
    series = brand.color("series", mode)
    muted = brand.color("text-muted", mode)
    accents: dict[Slot, str] = {
        "accent1": series[0 % len(series)],
        "accent2": series[1 % len(series)],
        "accent3": series[2 % len(series)],
        "accent4": series[3 % len(series)],
        "accent5": series[4 % len(series)],
    }
    return {
        "dk1": brand.color("text", mode),
        "lt1": brand.color("background", mode),
        "dk2": muted,
        "lt2": brand.color("sunken", mode),
        **accents,
        "accent6": brand.color("secondary", mode),
        "hlink": brand.style("text", mode).link,
        "folHlink": muted,
    }


def theme(brand: Brand, mode: str) -> str:
    """The theme part: the brand's colours in `mode` in the 12 slots (`slots`), its heading font at the heading weight
    as the major font and its body font as the minor.

    Returns:
        The part, as XML.
    """
    colors = "".join(
        f'<a:{slot}><a:srgbClr val="{color[1:]}"/></a:{slot}>' for slot, color in slots(brand, mode).items()
    )
    major = typeface(brand, "heading", brand.style("text", mode).heading_weight)
    minor = typeface(brand, "body", REGULAR)
    fonts = "".join(
        f'<a:{kind}><a:latin typeface={attribute(face.name)}/><a:ea typeface=""/><a:cs typeface=""/></a:{kind}>'
        for kind, face in (("majorFont", major), ("minorFont", minor))
    )
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    lines = "".join(f'<a:ln w="{width}">{fill}</a:ln>' for width in (6350, 12700, 19050))
    effects = "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3
    name = attribute(brand.name)
    return (
        f'<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name={name}><a:themeElements>'
        f"<a:clrScheme name={name}>{colors}</a:clrScheme><a:fontScheme name={name}>{fonts}</a:fontScheme>"
        f"<a:fmtScheme name={name}><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>{lines}</a:lnStyleLst>"
        f"<a:effectStyleLst>{effects}</a:effectStyleLst><a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme>"
        "</a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>"
    )


# --- fonts ------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Typeface:
    """How Office selects a face: the family it names (a weight beyond regular and bold has a family of its own) and
    whether its bold switch is on."""

    name: str
    bold: bool


@functools.cache
def _faces(files: tuple[Path, ...]) -> tuple[engine.FontInfo, ...]:
    return tuple(engine.font_info(path) for path in files)


def _face(brand: Brand, role: str, weight: int) -> engine.FontInfo:
    # the upright face of `role`'s font nearest `weight`
    faces = _faces(brand.font(role).files)
    upright = [face for face in faces if not face.italic] or list(faces)
    return min(upright, key=lambda face: min(abs(drawn - weight) for drawn in face.weights))


def typeface(brand: Brand, role: str, weight: int) -> Typeface:
    """How Office selects `role`'s font at `weight` (upright; italic is Office's italic switch): the static face nearest
    that weight by its legacy family and bold flag; a variable face by its family, bold from halfway between regular
    and bold (Office selects no other weight of it).

    Returns:
        The family and the bold switch.
    """
    face = _face(brand, role, weight)
    if "wght" in face.axes:
        return Typeface(face.family, bold=weight >= (REGULAR + BOLD) / 2)
    return Typeface(face.legacy_family, bold=face.bold)


def reach(brand: Brand, role: str, size: float, weight: int) -> tuple[float, float]:
    """How far a line of `size` in `role`'s face at `weight` (`typeface`) reaches above its baseline and below it: the
    face's `hhea` ascender and descender, the line LibreOffice sets when a paragraph's spacing asks for less.

    Returns:
        The two distances in points.
    """
    face = _face(brand, role, weight)
    return face.ascender * size / face.units_per_em, -face.descender * size / face.units_per_em


@functools.cache
def _cap_height(files: tuple[Path, ...], family: str, size: float, weight: int) -> float:
    # a line Typst measures is as tall as its text box: cap height to baseline (engine.measure)
    return engine.measure([("H", family, size, weight)], files)[0][1]


def pitch(brand: Brand, family: str, size: float, weight: int, spacing: float) -> float:
    """The distance from one baseline to the next of lines of `size` in `family` at `weight`, set `spacing` (a share of
    the size) apart as Typst sets them: its text box (cap height to baseline) and the leading between two
    (`par(leading:)` in `pages/blocks.typ`). Office's exact line spacing at this pitch puts the lines where Typst does.

    Returns:
        The distance in points.
    """
    return _cap_height(brand.font_files, family, size, weight) + spacing * size


def cell_margin(inset: float, leading: float, rule: float = 0) -> float:
    """The top and bottom margin of a table cell whose rows are as tall as Typst's: Typst's row is its `inset` above
    and below the text box (cap height to baseline), an Office row its margins and whole lines, which hold `leading`
    more (at `pitch`, the leading; in Word, at least the face's own line: `docx`'s `room`), and in Word the `rule` over
    the row too. Each margin gives up half of that; a row whose line
    alone is taller than Typst's keeps no margin (Office draws no row shorter than its lines).

    Returns:
        The margin in points.
    """
    return max(0.0, inset - (leading + rule) / 2)


# --- pictures ---------------------------------------------------------------------------------------------------------


type Part = tuple[float, float, float, float]
"""A part of a box: its left and top from the box's, its width and height, in points."""


INLINE_PAD = (0.05, 0.5)
"""The room an inline equation is drawn with round its maths, in ems of the equation's size (across, down): Typst sets
an inline equation's box from the baseline up, so a subscript, a bracket's foot or an accent would be cut off. The
picture is then cut to its ink (`INK_MARGIN`): a line of text grows by what its pictures hold above and below."""
INK_MARGIN = 0.5
"""The room in points an inline equation's picture keeps above and below its ink: more than a pixel of the PNG
(`PNG_PPI`), so no edge row holds ink."""


@dataclass(frozen=True)
class MathPicture:
    """An equation drawn as a picture: its SVG and its size in points; `lower`, how far under the line's baseline the
    picture's bottom should sit (the room it keeps under its maths, which sits on the baseline Typst gave it)."""

    svg: str
    width: float
    height: float
    lower: float = 0.0


def pictures_of_maths(
    brand: Brand, blocks: Sequence[Block], *, size: float, ink: str
) -> Mapping[tuple[str, bool], MathPicture]:
    """Each equation `blocks` hold (`math_in`: (source, display)) drawn once together, in the brand's math font at
    `size` points in the colour `ink` (`#rrggbb`): Office has no maths a picture could stay editable as, so an equation
    is the picture the PDF's maths would be, its source the alternative text.

    Returns:
        The pictures by (source, display); empty when `blocks` hold no maths.
    """
    wanted = tuple(dict.fromkeys(found for block in blocks for found in math_in(block)))
    if not wanted:
        return {}
    drawn = engine.equations(wanted, brand.font("math").family, size, ink, brand.font_files, pad=INLINE_PAD)
    found: dict[tuple[str, bool], MathPicture] = {}
    for item, svg in zip(wanted, drawn, strict=True):
        found[item] = _picture(svg, size) if not item[1] else _sized(svg)
    return found


def _sized(svg: str) -> MathPicture:
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    return MathPicture(svg, cast(float, points(root.get("width"))), cast(float, points(root.get("height"))))


def _picture(svg: str, size: float) -> MathPicture:
    """The inline equation `svg` (drawn with `INLINE_PAD`, at `size` points) cut above and below to its ink and
    `INK_MARGIN`, with how far the cut picture's bottom is under the baseline.

    Returns:
        The picture.
    """
    whole = _sized(svg)
    _, top, _, bottom = engine.ink(svg)
    baseline = whole.height - INLINE_PAD[1] * size  # the equation's box ends at the baseline, then its room
    cut = max(0.0, top * whole.height - INK_MARGIN), min(whole.height, bottom * whole.height + INK_MARGIN)
    height = cut[1] - cut[0]
    fitted = re.sub(
        r'viewBox="[^"]*" width="[^"]*" height="[^"]*"',
        f'viewBox="0 {cut[0]:.4f} {whole.width:.4f} {height:.4f}" width="{whole.width:.4f}pt" height="{height:.4f}pt"',
        svg,
        count=1,
    )
    return MathPicture(fitted, whole.width, height, cut[1] - baseline)


@dataclass(frozen=True)
class Blip:
    """A picture as a part of the package refers to it: its `a:blip`, and its own shape (width over height)."""

    xml: str
    aspect: float

    def cover(self, width: float, height: float, shown: Part | None = None) -> str:
        """The crop that fills a box `width` by `height` with the picture, centred, as Typst's `fit: "cover"` does:
        what does not fit is cut off its sides, or its top and bottom; and, `shown`, all but that part of the box.

        Returns:
            The `a:srcRect`, or nothing when the picture shows whole.
        """
        x, y, wide, tall = shown or (0, 0, width, height)
        across = min(1.0, width / height / self.aspect)  # the share of the picture's width the box shows
        down = min(1.0, self.aspect * height / width)
        sides = {
            "l": (1 - across) / 2 + across * x / width,
            "t": (1 - down) / 2 + down * y / height,
            "r": (1 - across) / 2 + across * (width - x - wide) / width,
            "b": (1 - down) / 2 + down * (height - y - tall) / height,
        }
        crop = " ".join(f'{side}="{share(part)}"' for side, part in sides.items() if share(part))
        return f"<a:srcRect {crop}/>" if crop else ""


def fitted(svg: bytes, width: float, height: float, shown: Part | None = None, *, own: bool = False) -> bytes:
    """The SVG document `svg` covering a box `width` by `height` points as Typst's `fit: "cover"` does: centred, what
    does not fit cut off, and, `shown`, all but that part of the box; in the picture itself, as LibreOffice ignores a
    crop (`a:srcRect`) on an SVG. `own`: sized in the picture's own units (a kit raster's CSS pixels: its fallback
    keeps the raster's pixels), else in points.

    Returns:
        The document, its view box the part shown.
    """
    ElementTree.register_namespace("", SVG)
    ElementTree.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    root = ElementTree.fromstring(svg)  # noqa: S314  (a kit's or a report's SVG; expat caps expansion, fetches nothing)
    view = root.get("viewBox")
    if view is None:  # its own size, in user units (px)
        wide, tall = (cast(float, points(root.get(side))) / SVG_UNITS["px"] for side in ("width", "height"))
        left = top = 0.0
    else:
        left, top, wide, tall = (float(number) for number in re.split(r"[\s,]+", view.strip()))
    x, y, part_wide, part_tall = shown or (0, 0, width, height)
    scale = max(width / wide, height / tall)  # points to a unit of the picture's
    left += (wide - width / scale) / 2 + x / scale
    top += (tall - height / scale) / 2 + y / scale
    root.set("viewBox", f"{left:g} {top:g} {part_wide / scale:g} {part_tall / scale:g}")
    root.set("width", f"{part_wide / scale:g}" if own else f"{part_wide:g}pt")
    root.set("height", f"{part_tall / scale:g}" if own else f"{part_tall:g}pt")
    root.set("preserveAspectRatio", "none")  # the view box has the root's shape
    return ElementTree.tostring(root)


def share(part: float) -> int:
    """`part` (0 to 1) in DrawingML's thousandths of a percent (ECMA-376 Part 1, 20.1.10.40)."""
    return round(part * 100000)


def blip(
    package: Package, source: str, folder: str, data: bytes, suffix: str, brand: Brand, *, opacity: float = 1
) -> Blip:
    """A picture in part `source` (its media in `folder`): an SVG (`suffix` `.svg`) with its text outlined in the
    brand's fonts and its PNG fallback, the SVG under the extension Office 2019 and later read, both drawn at
    `opacity`; a PNG or JPEG as it is (an SVG's is the only opacity, the art's).

    Returns:
        Its `a:blip` and its shape.
    """
    if suffix != ".svg":
        raster = package.relate(source, package.media(folder, data, suffix), "image")
        return Blip(f'<a:blip r:embed="{raster}"/>', _aspect(data))
    drawn = _drawn(data.decode(), brand.font_files)
    if opacity != 1:
        # faded in the picture itself: LibreOffice (in a Word header) and Quick Look ignore `a:alphaModFix`
        drawn = _drawn(_faded(drawn.svg, opacity), brand.font_files)
    png = package.relate(source, package.media(folder, drawn.png, ".png"), "image")
    svg = package.relate(source, package.media(folder, drawn.svg.encode(), ".svg"), "image")
    return Blip(
        f'<a:blip r:embed="{png}"><a:extLst><a:ext uri="{SVG_EXTENSION}">'
        f'<asvg:svgBlip xmlns:asvg="{SVG_NAMESPACE}" r:embed="{svg}"/></a:ext></a:extLst></a:blip>',
        _aspect(drawn.png),
    )


@functools.lru_cache(maxsize=64)
def _drawn(svg: str, fonts: tuple[Path, ...]) -> engine.Picture:
    # a logo or a piece of art recurs on every layout: drawn once
    return engine.picture(svg, fonts, PNG_PPI)


def _faded(svg: str, opacity: float) -> str:
    """`svg`, as usvg writes it (its root's start tag first), its content in a group drawn at `opacity`."""
    start, end = svg.index(">") + 1, svg.rindex("</svg>")
    return f'{svg[:start]}<g opacity="{opacity}">{svg[start:end]}</g>{svg[end:]}'


def _aspect(image: bytes) -> float:
    """The width over the height of the raster picture `image` (a PNG, JPEG or WebP, checked where it came in).

    Returns:
        The shape.
    """
    width, height = cast(tuple[int, int], pixels(image))
    return width / height
