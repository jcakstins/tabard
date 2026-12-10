"""Every Office file tabard writes keeps the rules Office readers rely on: one table of rules (`RULES`), each over every
built-in theme in each of its modes (a deck; a report plain and in its full look; a document of fixed pages, `pages`,
as PowerPoint) and a made-up kit with a logo, running text and art (and the built-in letter in it), so a rule a reader
once tripped on holds for every file, not only the one that showed it.

Each rule says what broke when it did not hold. Oracles: ECMA-376 (Part 1: 13.3 the relationships a part needs,
19.3.1.6 and 20.1.6.2 a colour through the master's colour map to the theme; Part 2: content types), and the readers
themselves: LibreOffice, Keynote, Pages, Quick Look.
"""

import hashlib
import itertools
import posixpath
import re
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

import pytest
from PIL import Image as PILImage

import tabard as tb
from tabard.brand import BUILT_IN, ColorRole

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"
SLIDES = re.compile(r"ppt/(slides|slideLayouts|slideMasters|notesSlides|notesMasters)/\w+\.xml")
TEXT = re.compile(r"word/(document|header\d+|footer\d+)\.xml")


@dataclass(frozen=True)
class Saved:
    """An Office file as saved: its format (`pptx`, `docx`), the brand as the document had it, the mode, its parts, and
    how Word shows a run (the `word_look` fixture)."""

    format: str
    brand: tb.Brand
    mode: str
    files: dict[str, bytes]
    word_look: Callable[..., tuple[dict[str, object], dict[str, object]]]


def xml(data: bytes) -> ElementTree.Element:
    """A part's XML."""
    return ElementTree.fromstring(data)  # noqa: S314  (our own output)


def relations(files: dict[str, bytes], part: str) -> dict[str, tuple[str, str]]:
    """The relationships of `part` (the package's own for `""`) by id: each one's kind (the last word of its type) and
    its target, a part's name or, for a link to the web, its address."""
    folder, name = posixpath.split(part)
    path = posixpath.join(folder, "_rels", f"{name}.rels")
    found = {}
    for element in xml(files[path]) if path in files else ():
        target = element.attrib["Target"]
        if element.get("TargetMode") != "External":
            target = posixpath.normpath(posixpath.join(folder, target))
        found[element.attrib["Id"]] = (element.attrib["Type"].rsplit("/", 1)[1], target)
    return found


def related(files: dict[str, bytes], part: str, kind: str) -> list[str]:
    """The parts `part` relates to by a relationship of `kind`."""
    return [target for found, target in relations(files, part).values() if found == kind]


# --- the package ------------------------------------------------------------------------------------------------------


def relationships_reach_their_parts(saved: Saved) -> list[object]:
    """Every relationship reaches a part (or the web), and every id a part's XML names is one of its relationships:
    PowerPoint and Word repair a file that breaks either."""
    files, found = saved.files, list[object]()
    for source in ["", *(name for name in files if not name.endswith(".rels"))]:
        for kind, target in relations(files, source).values():
            if kind != "hyperlink" and target not in files:
                found.append((source, target))
    for name in (name for name in files if name.endswith(".xml")):
        named = {
            value for e in xml(files[name]).iter() for key, value in e.attrib.items() if key in (f"{R}id", f"{R}embed")
        }
        found += [(name, missing) for missing in sorted(named - set(relations(files, name)))]
    return found


def every_part_has_its_content_type(saved: Saved) -> list[object]:
    """Every part has a content type (by its name, else its extension: ECMA-376 Part 2, 10.1.2), the one the
    relationship to it names: a slide's is `...presentationml.slide+xml`, a picture's `image/...`, the main part's
    `...main+xml`. PowerPoint and Word refuse a part of another type."""
    types = xml(saved.files["[Content_Types].xml"])
    defaults = {element.attrib["Extension"]: element.attrib["ContentType"] for element in types.iter(f"{TYPES}Default")}
    overrides = {
        element.attrib["PartName"][1:]: element.attrib["ContentType"] for element in types.iter(f"{TYPES}Override")
    }
    typed = {name: overrides.get(name, defaults.get(name.rsplit(".", 1)[-1])) for name in saved.files}
    found: list[object] = [name for name, kind in typed.items() if kind is None and name != "[Content_Types].xml"]
    for source in ["", *(name for name in saved.files if not name.endswith(".rels"))]:
        for kind, target in relations(saved.files, source).values():
            named = typed.get(target) or ""
            wanted = {"hyperlink": "", "image": "image/", "officeDocument": ".main+xml"}.get(kind, f".{kind}+xml")
            if not (named.startswith(wanted) if kind == "image" else named.endswith(wanted)):
                found.append((target, named, kind))
    return found


NEEDS = {
    "pptx": {
        r"": {"officeDocument", "core-properties", "extended-properties"},
        r"ppt/presentation\.xml": {"slideMaster", "slide", "theme"},
        r"ppt/slideMasters/\w+\.xml": {"slideLayout", "theme"},
        r"ppt/slideLayouts/\w+\.xml": {"slideMaster"},  # LibreOffice: no colour map, no theme (dark slides) without it
        r"ppt/slides/\w+\.xml": {"slideLayout"},
        r"ppt/notesMasters/\w+\.xml": {"theme"},
        r"ppt/notesSlides/\w+\.xml": {"notesMaster", "slide"},
    },
    "docx": {
        r"": {"officeDocument", "core-properties", "extended-properties"},
        r"word/document\.xml": {"styles", "settings", "theme", "numbering"},
    },
}
"""What each part relates to, whether or not its XML names it (ECMA-376 Part 1, 13.3 and 11.3): readers follow these."""
NEEDS["pages"] = {pattern: needed for pattern, needed in NEEDS["pptx"].items() if "notes" not in pattern}  # no notes


def each_part_relates_to_what_it_needs(saved: Saved) -> list[object]:
    """Each part relates to the parts `NEEDS` names for it."""
    found: list[object] = []
    for pattern, needed in NEEDS[saved.format].items():
        names = [name for name in ["", *saved.files] if re.fullmatch(pattern, name)]
        assert names, pattern  # a rule that checks nothing is no rule
        found += [(name, sorted(missing)) for name in names if (missing := needed - set(kinds(saved.files, name)))]
    return found


def kinds(files: dict[str, bytes], part: str) -> set[str]:
    """The kinds of relationship `part` has."""
    return {kind for kind, _ in relations(files, part).values()}


def no_crop_of_an_svg(saved: Saved) -> list[object]:
    """No SVG picture is cropped by `a:srcRect`: LibreOffice ignores the crop on an SVG and squeezed Sunmoth's sun into
    an ellipse; an SVG is cropped in itself."""
    return [
        name
        for name, data in saved.files.items()
        if name.endswith(".xml")
        for fill in xml(data).iter()
        if fill.tag.endswith("}blipFill")
        and any(blip.tag.endswith("}svgBlip") for blip in fill.iter())
        and any(crop.attrib for crop in fill.iter(f"{A}srcRect"))
    ]


def no_opacity_setting(saved: Saved) -> list[object]:
    """No picture is faded by `a:alphaModFix`: LibreOffice (in a Word header) and Quick Look ignore it and drew art at
    full strength; art is faded in its own SVG and PNG."""
    return [name for name, data in saved.files.items() if b"alphaModFix" in data]


# --- PowerPoint -------------------------------------------------------------------------------------------------------


def no_picture_past_the_slide(saved: Saved) -> list[object]:
    """No picture reaches past the slide's edges: PowerPoint's edit view showed art that bleeds off a slide whole,
    hanging off it (a slideshow and LibreOffice cut it at the edge); a picture is cut to the slide."""
    size = cast(ElementTree.Element, xml(saved.files["ppt/presentation.xml"]).find(f"{P}sldSz"))
    width, height = int(cast(str, size.get("cx"))), int(cast(str, size.get("cy")))
    found: list[object] = []
    for name, data in saved.files.items():
        if not SLIDES.fullmatch(name):
            continue
        for picture in xml(data).iter(f"{P}pic"):
            at, extent = picture.find(f"{P}spPr/{A}xfrm/{A}off"), picture.find(f"{P}spPr/{A}xfrm/{A}ext")
            if at is None or extent is None:  # a placeholder's picture where its layout puts it
                continue
            x, y = int(cast(str, at.get("x"))), int(cast(str, at.get("y")))
            cx, cy = int(cast(str, extent.get("cx"))), int(cast(str, extent.get("cy")))
            if x < 0 or y < 0 or x + cx > width or y + cy > height:
                found.append((name, cast(ElementTree.Element, picture.find(f"{P}nvPicPr/{P}cNvPr")).get("name")))
    return found


def a_placed_shape_has_its_geometry(saved: Saved) -> list[object]:
    """A shape placed by its own box has its own geometry: Keynote dropped such a shape (every title, subtitle,
    author, date and slide number), though ECMA-376 lets a placeholder inherit its layout's."""
    return [
        (name, cast(ElementTree.Element, shape.find(f"{P}nvSpPr/{P}cNvPr")).get("name"))
        for name, data in saved.files.items()
        if SLIDES.fullmatch(name)
        for shape in xml(data).iter(f"{P}sp")
        if shape.find(f"{P}spPr/{A}xfrm") is not None
        and shape.find(f"{P}spPr/{A}prstGeom") is None
        and shape.find(f"{P}spPr/{A}custGeom") is None
    ]


def ids_and_values_are_in_range(saved: Saved) -> list[object]:
    """The ids and values PowerPoint repairs a file for: the master's id from 2^31 (19.7.17), its layouts' above it,
    slides' from 256 (19.7.13), each unique; shape ids unique in a part; a text body with a paragraph; a space of 0 to
    1584 pt and a size of 1 to 4000 pt (20.1.10.72 and 21.1.2.3.7)."""
    files, found = saved.files, list[object]()
    presentation = xml(files["ppt/presentation.xml"])
    [master] = [int(element.attrib["id"]) for element in presentation.iter(f"{P}sldMasterId")]
    [master_part] = related(files, "ppt/presentation.xml", "slideMaster")
    layouts = [int(element.attrib["id"]) for element in xml(files[master_part]).iter(f"{P}sldLayoutId")]
    slides = [int(element.attrib["id"]) for element in presentation.iter(f"{P}sldId")]
    if not (master >= 2**31 and min(layouts) > master and min(slides) >= 256):
        found.append(("ids", master, min(layouts), min(slides)))
    found += [("repeated", ids) for ids in (layouts, slides) if len(set(ids)) != len(ids)]
    for name in (name for name in files if SLIDES.fullmatch(name)):
        tree = xml(files[name])
        ids = [element.attrib["id"] for element in tree.iter(f"{P}cNvPr")]
        found += [(name, "shape ids") for _ in range(len(ids) != len(set(ids)))]
        found += [(name, "empty text") for body in tree.iter(f"{P}txBody") if not list(body.iter(f"{A}p"))]
        found += [
            (name, "space", e.attrib["val"]) for e in tree.iter(f"{A}spcPts") if not 0 <= int(e.attrib["val"]) <= 158400
        ]
        found += [
            (name, "size", e.attrib["sz"])
            for e in tree.iter()
            if e.tag in (f"{A}rPr", f"{A}defRPr") and e.get("sz") and not 100 <= int(e.attrib["sz"]) <= 400000
        ]
    return found


def placeholders(tree: ElementTree.Element) -> set[tuple[str, str]]:
    """The placeholders of a slide or layout, by type and index (ECMA-376's defaults: an object, index 0)."""
    return {(ph.get("type", "obj"), ph.get("idx", "0")) for ph in tree.iter(f"{P}ph")}


def a_slides_placeholders_are_its_layouts(saved: Saved) -> list[object]:
    """Each placeholder on a slide is one its layout has (19.3.1.36): PowerPoint repairs a file whose slide names one
    its layout lacks."""
    files = saved.files
    return [
        (slide, sorted(placeholders(xml(files[slide])) - placeholders(xml(files[layout]))))
        for slide in files
        if re.fullmatch(r"ppt/slides/slide\d+\.xml", slide)
        for layout in related(files, slide, "slideLayout")
        if placeholders(xml(files[slide])) - placeholders(xml(files[layout]))
    ]


def a_placeholder_is_as_tall_as_its_lines(saved: Saved) -> list[object]:
    """A placeholder on a slide is as tall as its lines at Office's exact spacing (each line takes its whole pitch, the
    space before a paragraph more): Keynote shrank a title to 0.65 of its size in a box as tall as Typst's text."""
    found: list[object] = []
    for name in (name for name in saved.files if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)):
        for shape in xml(saved.files[name]).iter(f"{P}sp"):
            extent = shape.find(f"{P}spPr/{A}xfrm/{A}ext")
            if shape.find(f"{P}nvSpPr/{P}nvPr/{P}ph") is None or extent is None:
                continue
            lines = sum(
                int(spacing.attrib["val"]) / 100
                for paragraph in shape.iterfind(f"{P}txBody/{A}p")
                for spacing in paragraph.iterfind(f"{A}pPr/*/{A}spcPts")  # lnSpc, then spcBef
            )
            if int(extent.attrib["cy"]) / 12700 < lines - 0.5:  # a code block's fill makes Typst's box taller
                found.append((name, cast(ElementTree.Element, shape.find(f"{P}nvSpPr/{P}cNvPr")).get("name")))
    return found


FOLLOWS = {"slides": "slideLayout", "slideLayouts": "slideMaster"}
"""The part a slide or a layout takes what it does not set from (ECMA-376 Part 1, 13.3.8 and 13.3.9)."""


def chain(files: dict[str, bytes], part: str) -> list[str]:
    """`part` and the parts it takes what it does not set from, nearest first, as a reader follows its relationships:
    a slide's layout, then the layout's master."""
    found = [part]
    while (kind := FOLLOWS.get(part.split("/")[1])) is not None:
        [part] = related(files, part, kind)
        found.append(part)
    return found


def shown(files: dict[str, bytes], part: str, color: ElementTree.Element) -> str | None:
    """The colour a scheme or literal colour of `part` shows (19.3.1.6, 19.3.1.7, 20.1.6.2): a literal as it is; a
    scheme colour through the part's own colour map, else its master's, to that slot of its master's theme. None when
    a reader finds no colour (no master, map, theme or slot)."""
    if color.tag == f"{A}srgbClr":
        return "#" + color.attrib["val"].upper()
    master = chain(files, part)[-1]
    if not master.startswith("ppt/slideMasters/"):
        return None
    own = xml(files[part]).iterfind(f"{P}clrMapOvr/{A}overrideClrMapping")
    mapping = next(itertools.chain(own, xml(files[master]).iterfind(f"{P}clrMap")), None)
    themes = related(files, master, "theme")
    if mapping is None or not themes:
        return None
    name = color.attrib["val"]
    slot = mapping.attrib.get(name, name)
    found = list(xml(files[themes[0]]).iterfind(f"{A}themeElements/{A}clrScheme/{A}{slot}/{A}srgbClr"))
    return "#" + found[0].attrib["val"].upper() if found else None


def every_scheme_colour_resolves(saved: Saved) -> list[object]:
    """Every scheme colour of a slide, layout or master resolves through the master's colour map to its theme:
    LibreOffice drew dark grounds and black titles when a layout had no way to its master."""
    files = saved.files
    return [
        (name, color.attrib["val"])
        for name in files
        if re.fullmatch(r"ppt/(slides|slideLayouts|slideMasters)/\w+\.xml", name)
        for color in xml(files[name]).iter(f"{A}schemeClr")
        if color.attrib["val"] != "phClr" and shown(files, name, color) is None
    ]


def paint(brand: tb.Brand, color: str, mode: str) -> str:
    """A layout's colour: a literal as it is, a role the brand's in `mode`."""
    return (color if color.startswith("#") else brand.color(cast(ColorRole, color), mode)).upper()


def each_ground_and_title_is_the_layouts(saved: Saved) -> list[object]:
    """Each slide's and layout's ground and title show its layout's colours, and the master's the brand's background
    and text (what a slide added in PowerPoint starts from), as a reader resolves them."""
    files, brand, mode, found = saved.files, saved.brand, saved.mode, list[object]()

    def ground(part: str) -> str | None:
        fills = [
            fill
            for each in chain(files, part)
            for fill in xml(files[each]).iterfind(f"{P}cSld/{P}bg/{P}bgPr/{A}solidFill")
        ]
        return shown(files, part, fills[0][0]) if fills else None

    def title(part: str) -> str | None:
        fills = [
            fill
            for shape in xml(files[part]).iter(f"{P}sp")
            if any(ph.get("type") == "title" for ph in shape.iterfind(f"{P}nvSpPr/{P}nvPr/{P}ph"))
            for fill in shape.iterfind(f"{P}txBody/{A}p/{A}r/{A}rPr/{A}solidFill")
        ]
        return shown(files, part, fills[0][0]) if fills else None

    for part in sorted(name for name in files if re.fullmatch(r"ppt/(slides|slideLayouts)/\w+\.xml", name)):
        name = next(xml(files[chain(files, part)[-2]]).iterfind(f"{P}cSld")).attrib["name"]
        layout = brand.layouts[name] if saved.format == "pptx" else brand.pages[name]  # a document's: a page's
        words = layout.areas["title"].color if layout.medium == "slide" and "title" in layout.areas else None
        expected = (paint(brand, layout.background, mode), None if words is None else paint(brand, words, mode))
        if (shows := (ground(part), None if words is None else title(part))) != expected:
            found.append((part, shows, expected))
    [master] = related(files, "ppt/presentation.xml", "slideMaster")
    style = next(xml(files[master]).iterfind(f"{P}txStyles/{P}titleStyle/{A}lvl1pPr/{A}defRPr/{A}solidFill"))
    expected = (paint(brand, "background", mode), paint(brand, "text", mode))
    if (shows := (ground(master), shown(files, master, style[0]))) != expected:
        found.append((master, shows, expected))
    return found


def the_themes_light_and_dark_are_the_brands(saved: Saved) -> list[object]:
    """Each theme's first light and dark slots are the brand's background and text in the look the file was saved in
    (ECMA-376 Part 1, 20.1.6.2: bg1 and tx1 map to lt1 and dk1): an app fills a new shape and sets its text from them,
    and a theme in white on a kit's tinted paper drew white boxes a client's brand forbids."""
    expected = {"lt1": paint(saved.brand, "background", saved.mode), "dk1": paint(saved.brand, "text", saved.mode)}
    found: list[object] = []
    for part in (name for name in saved.files if re.fullmatch(r"(ppt|word)/theme/theme\d+\.xml", name)):
        scheme = xml(saved.files[part]).iter(f"{A}clrScheme")
        slots = {slot.tag.removeprefix(A): f"#{slot[0].attrib['val']}" for slot in next(scheme)}
        if (shows := {slot: slots[slot] for slot in expected}) != expected:
            found.append((part, shows, expected))
    return found


# --- Word -------------------------------------------------------------------------------------------------------------


def own(paragraph: ElementTree.Element, tag: str) -> list[ElementTree.Element]:
    """The elements named `tag` in `paragraph`, not in the paragraphs of a text box anchored in it (each a paragraph of
    its own)."""
    boxed = {id(element) for box in paragraph.iter(f"{W}txbxContent") for element in box.iter()}
    return [element for element in paragraph.iter(tag) if id(element) not in boxed]


def no_picture_on_a_shorter_line(saved: Saved) -> list[object]:
    """No picture in the text sits in a paragraph whose exact line is shorter than it: Word and LibreOffice cut it to
    the line (LibreOffice drew a chart's strip of axis labels)."""
    found: list[object] = []
    pictures = 0
    for name in (name for name in saved.files if TEXT.fullmatch(name)):
        for paragraph in xml(saved.files[name]).iter(f"{W}p"):
            for inline in own(paragraph, f"{WP}inline"):
                pictures += 1
                spacing = paragraph.find(f"{W}pPr/{W}spacing")
                tall = int(next(inline.iterfind(f"{WP}extent")).attrib["cy"]) / 635  # EMU to twips (20.1.2.1)
                exact = spacing is not None and spacing.get(f"{W}lineRule") == "exact"
                if exact and int(cast(ElementTree.Element, spacing).attrib[f"{W}line"]) < tall:
                    found.append(name)
    assert pictures, "every case has pictures in its text: a figure, an image, a logo"
    return found


def drawing_and_bookmark_ids_are_unique(saved: Saved) -> list[object]:
    """Each drawing's and bookmark's id is the document's only one: Word repairs a file that repeats one."""
    trees = [xml(data) for name, data in saved.files.items() if TEXT.fullmatch(name)]
    found: list[object] = []
    for path, key in ((f"{WP}docPr", "id"), (f"{W}bookmarkStart", f"{W}id")):
        ids = [element.attrib[key] for tree in trees for element in tree.iter(path)]
        found += [(path, sorted(ids)) for _ in range(len(ids) != len(set(ids)))]
    return found


def no_contextual_spacing(saved: Saved) -> list[object]:
    """No paragraph relies on contextual spacing (Word drops the space between paragraphs of one style; other readers
    keep it): the space between paragraphs is what Typst gave them."""
    return [name for name, data in saved.files.items() if b"contextualSpacing" in data]


def a_run_says_only_what_differs_from_its_style(saved: Saved) -> list[object]:
    """A run says only what differs from what its styles give it (strong, emphasis, code): a Word file whose runs each
    carried their font, size and colour gave nothing when a user chose a style in Word."""
    styles = xml(saved.files["word/styles.xml"])
    found: list[object] = []
    for name in (name for name in saved.files if TEXT.fullmatch(name)):
        for paragraph in xml(saved.files[name]).iter(f"{W}p"):
            for run in own(paragraph, f"{W}r"):
                given, said = saved.word_look(styles, paragraph, run)
                found += [
                    (name, "".join(t.text or "" for t in run.iter(f"{W}t")), key)
                    for key in said
                    if given.get(key) == said[key]
                ]
    return found


def every_colour_is_a_literal(saved: Saved) -> list[object]:
    """Every colour is a literal, never a theme colour: Word shows a `w:themeColor` instead of the literal beside it,
    and the theme a user picks would recolour the brand."""
    return [
        name
        for name, data in saved.files.items()
        if name.endswith(".xml")
        for element in xml(data).iter()
        if f"{W}themeColor" in element.attrib or f"{W}themeFill" in element.attrib
    ]


def no_frame(saved: Saved) -> list[object]:
    """No paragraph is a frame (`w:framePr`): Pages ignores a frame's place and set a letter's logo, address, date and
    subject in its text. An area on a page is a text box or a picture anchored to the page."""
    return [name for name, data in saved.files.items() if b"framePr" in data]


def no_exact_line_of_text(saved: Saved) -> list[object]:
    """No paragraph holding text, and no style, has an exact line: Word, LibreOffice and Pages cut a line at its exact
    height, so text a user set bigger in Word was clipped (a paragraph typed anew takes its style's). Only an empty
    paragraph that holds a space is exact."""
    found: list[object] = []
    for name in (name for name in saved.files if TEXT.fullmatch(name)):
        for paragraph in xml(saved.files[name]).iter(f"{W}p"):
            words = "".join(t.text or "" for t in own(paragraph, f"{W}t"))
            spacing = paragraph.find(f"{W}pPr/{W}spacing")
            if words and spacing is not None and spacing.get(f"{W}lineRule") == "exact":
                found.append((name, words[:30]))
    styles = xml(saved.files["word/styles.xml"]).iter(f"{W}style")
    found += [
        style.attrib[f"{W}styleId"]
        for style in styles
        if any(spacing.get(f"{W}lineRule") == "exact" for spacing in style.iter(f"{W}spacing"))
    ]
    return found


def no_drawing_under_a_point(saved: Saved) -> list[object]:
    """No drawing is less than a point (12700 EMU) wide or tall: Quick Look leaves it out (a letter's fold marks and
    hairline, 0.7 pt tall, were drawn at 1 pt and not at 0.99), and Pages did too."""
    return [
        (name, extent.attrib["cx"], extent.attrib["cy"])
        for name, data in saved.files.items()
        if TEXT.fullmatch(name)
        for extent in xml(data).iter(f"{WP}extent")
        if min(int(extent.attrib["cx"]), int(extent.attrib["cy"])) < 12700
    ]


WHOLE = {"Title", "Subtitle", "Byline", "Quote", "Code", "Caption"}
"""The paragraph styles of what Typst keeps on one page (`breakable: false` and `whole` in `pages/blocks.typ`): the
title block, a quote, a code block, a figure's or a table's caption."""


def what_typst_keeps_on_a_page_holds_together(saved: Saved) -> list[object]:
    """What Typst keeps on one page holds together: a paragraph of a style in `WHOLE` keeps its lines (itself and in its
    style); a quote's paragraphs but the last, and what is over a caption (a picture; a table's last row and the
    paragraph after the table), keep with the next; a box (a cell outlined all round: a note, a card, a metric tile)
    is in a row that does not split, and so is a row holding one in a table of its own. LibreOffice split a three-line
    quote over two pages, and cards in columns across a page's foot."""
    found: list[object] = []
    styles = {style.attrib[f"{W}styleId"]: style for style in xml(saved.files["word/styles.xml"]).iter(f"{W}style")}
    found += sorted(name for name in WHOLE if styles[name].find(f"{W}pPr/{W}keepLines") is None)

    def style(element: ElementTree.Element) -> str:
        return next((named.attrib[f"{W}val"] for named in element.iterfind(f"{W}pPr/{W}pStyle")), "")

    def kept(paragraph: ElementTree.Element) -> bool:
        return paragraph.find(f"{W}pPr/{W}keepNext") is not None

    for name in (name for name in saved.files if TEXT.fullmatch(name)):
        tree = xml(saved.files[name])
        found += [
            (name, style(p)) for p in tree.iter(f"{W}p") if style(p) in WHOLE and p.find(f"{W}pPr/{W}keepLines") is None
        ]
        for parent in tree.iter():
            children = list(parent)
            for index, (over, under) in enumerate(itertools.pairwise(children)):
                quoted = style(over) == style(under) == "Quote"
                if (quoted or style(under) == "Caption") and over.tag == f"{W}p" and not kept(over):
                    found.append((name, "not with the next", style(over) or "a picture"))
                table = children[index - 1] if index else None
                if style(under) == "Caption" and table is not None and table.tag == f"{W}tbl":
                    last = table.findall(f"{W}tr")[-1]
                    found += [(name, "a table's last row") for p in last.iter(f"{W}p") if not kept(p)]
        for row in tree.iter(f"{W}tr"):
            boxed = any(
                {side.get(f"{W}val") for side in cell.iterfind(f"{W}tcPr/{W}tcBorders/*")} == {"single"}
                for cell in row.iter(f"{W}tc")  # its own cells and those of a table in one (cards in columns)
            )
            if boxed and row.find(f"{W}trPr/{W}cantSplit") is None:
                found.append((name, "a box splits"))
    return found


def every_line_at_a_margin_has_its_tab(saved: Saved) -> list[object]:
    """Every line of a header's or footer's running line (its Header or Footer paragraph) has a tab for each of the
    paragraph's tab stops (the end's, and the middle's when it has one), which take what follows them to the line's
    middle and end: a right-aligned area's second line, after a break with no tab, sat at the line's start in Word,
    LibreOffice and Pages."""
    found: list[object] = []
    for name in (name for name in saved.files if re.fullmatch(r"word/(header|footer)\d+\.xml", name)):
        for paragraph in xml(saved.files[name]).iter(f"{W}p"):
            if {style.attrib[f"{W}val"] for style in paragraph.iterfind(f"{W}pPr/{W}pStyle")} & {"Header", "Footer"}:
                stops = len(paragraph.findall(f"{W}pPr/{W}tabs/{W}tab"))
                tabs = [0]  # on each line
                for part in (part for run in own(paragraph, f"{W}r") for part in run):
                    if part.tag == f"{W}br":
                        tabs.append(0)
                    tabs[-1] += part.tag == f"{W}tab"
                found += [(name, stops, tabs)] if stops == 0 or set(tabs) != {stops} else []
    return found


type Rule = Callable[[Saved], list[object]]

RULES: list[tuple[str, Rule]] = [
    ("pptx pages docx", relationships_reach_their_parts),
    ("pptx pages docx", every_part_has_its_content_type),
    ("pptx pages docx", each_part_relates_to_what_it_needs),
    ("pptx pages docx", no_opacity_setting),
    ("pptx pages docx", no_crop_of_an_svg),
    ("pptx pages docx", the_themes_light_and_dark_are_the_brands),
    ("pptx pages", no_picture_past_the_slide),
    ("pptx pages", a_placed_shape_has_its_geometry),
    ("pptx pages", ids_and_values_are_in_range),
    ("pptx pages", a_slides_placeholders_are_its_layouts),
    ("pptx pages", a_placeholder_is_as_tall_as_its_lines),
    ("pptx pages", every_scheme_colour_resolves),
    ("pptx pages", each_ground_and_title_is_the_layouts),
    ("docx", no_picture_on_a_shorter_line),
    ("docx", drawing_and_bookmark_ids_are_unique),
    ("docx", no_contextual_spacing),
    ("docx", a_run_says_only_what_differs_from_its_style),
    ("docx", every_colour_is_a_literal),
    ("docx", no_frame),
    ("docx", no_exact_line_of_text),
    ("docx", no_drawing_under_a_point),
    ("docx", what_typst_keeps_on_a_page_holds_together),
    ("docx", every_line_at_a_margin_has_its_tab),
]
"""The rules: the formats each holds for (`pages`: a document's PowerPoint file), and the rule (what breaks it, as a
list: empty when it holds). A new reader's failure is a new row."""

LOGO = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="60" height="12">'
    '<text x="0" y="10" font-family="Lexend" font-size="10">Fernmark</text></svg>'
)
ART = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><circle cx="5" cy="5" r="5" fill="#AA0000"/></svg>'
)
KIT = """
[logos]
mark = { on-light = "logos/mark.svg", on-dark = "logos/mark.svg" }

[page]
title = "cover"
logo = "top-right"
running = "full"

[art]
under-content = 1  # its slide art runs under content on purpose: the files must carry it

[[art.page]]
asset = "marks/art.svg"
box = [0.6, 0.7, 0.4, 0.3]
opacity = 0.3

[[art.cover]]
asset = "marks/art.svg"
box = [0.5, 0.5, 0.5, 0.5]

[[art.slide]]
asset = "marks/art.svg"
box = [0.6, 0.7, 0.4, 0.3]
opacity = 0.3

[[art.slide]]
asset = "marks/art.svg"
box = [0.7, 0.36, 0.42, 0.88]

[[art.slide]]
asset = "marks/photo.png"
box = [-0.1, -0.2, 0.3, 0.6]

[[art.page]]
asset = "marks/photo.png"
box = [0.8, -0.1, 0.3, 0.3]
"""
"""A made-up kit with what no built-in theme has: a logo on every page and slide (a picture in the first page's Word
header, in the later pages' footer),
the running title, and faded art on pages, slides and the cover; an SVG and a PNG past the edges."""
RUNNING = """
format = 1
medium = "page"
description = "The later pages: the title and the sender's lines at the right above the content, the page number below."

[areas.title]
takes = "report"
show = ["title"]
edge = "top"

[areas.sender]
takes = "text"
text = "Harbour office  \\nQuay 4"
edge = "top"
align = "right"

[areas.body]
takes = "flow"

[areas.mark]
takes = "logo"
edge = "bottom"
align = "center"

[areas.page]
takes = "report"
show = ["page"]
edge = "bottom"
align = "right"
"""
"""The made-up kit's later pages (its own `report-full`): two lines at the right of the top margin's line; the logo in
the middle of the bottom margin's line, the page number at its end."""
MADE_UP = "a kit with a logo and art"
LETTER = "a letter in that kit"
"""The built-in `letter`: areas at boxes on the first page (the kit's logo among them) and the later ones'."""

CASES = [
    *(
        (form, theme, mode, plain)
        for theme in [*BUILT_IN, MADE_UP]
        for mode in (("light",) if theme == MADE_UP else tb.Brand.load(theme).modes)
        for form, looks in (("pptx", (False,)), ("pages", (False,)), ("docx", (True, False)))
        for plain in looks
    ),
    ("docx", LETTER, "light", True),
]


@pytest.fixture(scope="session")
def made() -> dict[tuple[str, str, str, bool], Saved]:
    """The files saved so far, by case: each is saved once."""
    return {}


@pytest.fixture
def save(made, a_deck, a_report, a_document, a_letter, light_only_kit, word_look, tmp_path_factory):
    """`save(case)`: the file of `case` (format, theme, mode, plain), saved the first time it is asked for."""

    def get(case: tuple[str, str, str, bool]) -> Saved:
        if case not in made:
            form, theme, mode, plain = case
            folder = tmp_path_factory.mktemp("office")
            if theme in (MADE_UP, LETTER):
                marks = {"logos/mark.svg": LOGO, "marks/art.svg": ART, ".tabard/layouts/report-full.toml": RUNNING}
                kit = light_only_kit(folder / "kit", KIT, **marks)
                PILImage.new("RGB", (40, 30), "#2060A0").save(kit / "marks" / "photo.png")
                brand = tb.Brand.load(kit)
            else:
                brand = tb.Brand.load(theme)
            if theme == LETTER:
                document = a_letter(brand)
            elif form == "docx":
                document = a_report(brand, plain=plain)
            else:
                document = {"pptx": a_deck, "pages": a_document}[form](brand)
            suffix = "pptx" if form == "pages" else form
            assert document.save(folder / f"file.{suffix}", mode=mode) == []
            with zipfile.ZipFile(folder / f"file.{suffix}") as archive:
                files = {name: archive.read(name) for name in archive.namelist()}
            made[case] = Saved(form, brand.plain if plain else brand, mode, files, word_look)
        return made[case]

    return get


@pytest.mark.parametrize(
    ("rule", "case"),
    [
        pytest.param(rule, case, id=f"{rule.__name__}-{case[0]}-{case[1]}-{case[2]}{'-plain' if case[3] else ''}")
        for forms, rule in RULES
        for case in CASES
        if case[0] in forms.split()
    ],
)
def test_an_office_file_keeps_the_rule(rule, case, save):
    assert rule(save(case)) == []


@pytest.mark.parametrize("suffix", [".pptx", ".docx", "pages.pptx"])
def test_an_office_file_is_the_same_made_on_any_system(suffix, a_deck, a_report, a_document, tmp_path, monkeypatch):
    # the system is the boundary: Python's zipfile writes the one it runs on into each entry
    document = {".pptx": a_deck, ".docx": a_report, "pages.pptx": a_document}[suffix]()
    document.save(tmp_path / f"here{suffix}")
    monkeypatch.setattr("sys.platform", "win32")
    document.save(tmp_path / f"windows{suffix}")
    here, windows = ((tmp_path / f"{name}{suffix}").read_bytes() for name in ("here", "windows"))
    assert (len(here), hashlib.sha256(here).digest()) == (len(windows), hashlib.sha256(windows).digest())
