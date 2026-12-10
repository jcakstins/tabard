# /// script
# requires-python = ">=3.12"
# dependencies = ["defusedxml>=0.7.1", "pillow>=12", "pypdf>=7.2", "pypdfium2>=5.15.2"]
# ///
"""Inspect a company's existing material for a tabard kit: what its files say about colours, fonts, sizes and layouts.

Usage: `uv run inspect_material.py <files or folders...> --out <folder>`. Writes to `<folder>`:
- `<file>-<n>.png`: every page of a PDF, to look at;
- `<file>-media/`: the pictures inside a PowerPoint or Word file (logos are often there);
- `summary.json` (also printed): per file, what it states exactly. PowerPoint and Word: the theme's 12 colour slots
  and its heading and body fonts; PowerPoint: the slide size, and each layout's placeholders as shares of the slide
  and how many slides use it; Word: the paragraph styles' fonts, sizes and colours, the page size and margins. PDF: the
  page size and the fonts. Every page and picture: its most used colours, with their share of the area.
"""

import argparse
import json
import re
import shutil
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree.ElementTree import Element

import pypdf
import pypdfium2
from defusedxml import ElementTree
from PIL import Image

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
}
EMU_PER_MM = 36000  # ECMA-376: 914400 EMU to the inch
TWIPS_PER_MM = 1440 / 25.4  # ECMA-376: a twip is a twentieth of a point, 1440 to the inch
PT_PER_MM = 72 / 25.4  # PDF user space: 72 units to the inch
PAGE_WIDTH = 1600  # pixels a rendered page is wide: enough to read its text
COLOURS = 8  # the most used colours reported per page or picture
SHARE = 0.001  # a colour covering less of a page is an edge's anti-aliasing, not a colour of the design
PICTURES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp"}
OFFICE = {".pptx", ".potx", ".docx", ".dotx"}
PARTS = 10_000  # the most parts an Office file may hold: a long deck has a few hundred
UNPACKED = (
    1 << 30
)  # the most its parts may unpack to, together (1 GiB): a deck's pictures stay far under, a zip bomb not


def main(argv: list[str] | None = None) -> int:
    """Inspect every file given (a folder: every file in it) and write the pages, pictures and summary to `--out`."""
    parser = argparse.ArgumentParser(description="Inspect a company's material for a tabard kit.")
    parser.add_argument("paths", nargs="+", type=Path, help="files, or folders of them")
    parser.add_argument("--out", type=Path, required=True, help="where the pages, pictures and summary.json go")
    args = parser.parse_args(argv)
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    files = [f for p in args.paths for f in (sorted(p.rglob("*")) if p.is_dir() else [p]) if f.is_file()]
    summary = {f.as_posix(): inspect(f, out) for f in files}
    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (out / "summary.json").write_text(text, encoding="utf-8")
    print(text)  # noqa: T201  the summary is what an agent reads
    return 0


def inspect(path: Path, out: Path) -> dict[str, object]:
    """What one file says, by its kind; a kind this script cannot read says so."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return pdf(path, out)
    if suffix in OFFICE:
        return office(path, out)
    if suffix in PICTURES:
        with Image.open(path) as image:
            return {"colours": colours(image)}
    return {"skipped": "not a PDF, PowerPoint, Word file or picture: export it as one of them"}


def pdf(path: Path, out: Path) -> dict[str, object]:
    """Render every page of a PDF to PNG; its page sizes and the fonts it uses."""
    fonts = set()
    for page in pypdf.PdfReader(path).pages:
        resources = page.get("/Resources", {})
        for font in resources.get_object().get("/Font", {}).values():
            name = str(font.get_object().get("/BaseFont", "")).lstrip("/")
            fonts.add(re.sub(r"^[A-Z]{6}\+", "", name))  # a subset's tag, such as ABCDEF+
    pages = []
    for number, page in enumerate(pypdfium2.PdfDocument(path), start=1):
        width, height = page.get_size()
        image = page.render(scale=PAGE_WIDTH / width).to_pil()
        name = f"{path.stem}-{number}.png"
        image.save(out / name)
        size = [round(width / PT_PER_MM), round(height / PT_PER_MM)]
        pages.append({"png": name, "size_mm": size, "colours": colours(image)})
    return {"fonts": sorted(fonts - {""}), "pages": pages}


def office(path: Path, out: Path) -> dict[str, object]:
    """A PowerPoint or Word file's theme, its layouts or styles, and the pictures inside it.

    Returns:
        What the file says.

    Raises:
        ValueError: it holds more than `PARTS` parts, or they unpack to more than `UNPACKED` bytes (a zip bomb); refused
            before any part is read.
    """
    found: dict[str, object] = {}
    with zipfile.ZipFile(path) as package:
        parts = package.infolist()
        unpacked = sum(part.file_size for part in parts)  # what each part says it unpacks to: reading stops there
        if len(parts) > PARTS or unpacked > UNPACKED:
            raise ValueError(
                f"{path} holds {len(parts):,} parts unpacking to {unpacked:,} bytes; an Office file may hold "
                f"{PARTS:,} parts and {UNPACKED:,} bytes: export it as a PDF, or without its videos"
            )
        names = package.namelist()
        themes = sorted(n for n in names if re.fullmatch(r"(ppt|word)/theme/theme\d+\.xml", n))
        if themes:
            found["theme"] = theme(xml(package, themes[0]))
        if "ppt/presentation.xml" in names:
            found |= slides(package, names)
        if "word/styles.xml" in names:
            found |= styles(package, names)
        media = [n for n in names if re.match(r"(ppt|word)/media/", n)]
        if media:
            folder = out / f"{path.stem}-media"
            folder.mkdir(exist_ok=True)
            for name in media:
                with package.open(name) as part, (folder / Path(name).name).open("wb") as file:
                    shutil.copyfileobj(part, file)  # a part at a time, never the whole of it in memory
            found["media"] = [f"{folder.name}/{Path(n).name}" for n in media]
    return found


def theme(root: Element) -> dict[str, object]:
    """The theme's colour slots (dk1, lt1, dk2, lt2, accent1-6, hlink, folHlink) and its heading and body fonts."""
    slots = {}
    scheme = root.find(".//a:clrScheme", NS)
    for slot in [] if scheme is None else list(scheme):
        value = attr(slot, "a:srgbClr", "val") or attr(slot, "a:sysClr", "lastClr")
        slots[slot.tag.split("}")[1]] = f"#{value}" if value else None
    fonts = {
        "heading": attr(root, ".//a:fontScheme/a:majorFont/a:latin", "typeface"),
        "body": attr(root, ".//a:fontScheme/a:minorFont/a:latin", "typeface"),
    }
    return {"colours": slots, "fonts": fonts}


def slides(package: zipfile.ZipFile, names: list[str]) -> dict[str, object]:
    """The slide size; each layout and master: its name, placeholders as shares of the slide, and slides using it."""
    size = xml(package, "ppt/presentation.xml").find("p:sldSz", NS)
    if size is None:
        return {}
    width, height = int(size.get("cx", "0")), int(size.get("cy", "0"))
    used = Counter(
        target.decode().rsplit("/", 1)[-1]
        for n in names
        if re.fullmatch(r"ppt/slides/_rels/slide\d+\.xml\.rels", n)
        for target in re.findall(rb'Target="([^"]*slideLayout\d+\.xml)"', package.read(n))
    )
    layouts = []
    parts = r"ppt/(slideLayouts/slideLayout|slideMasters/slideMaster)\d+\.xml"
    for name in sorted(n for n in names if re.fullmatch(parts, n)):
        root = xml(package, name)
        boxes = []
        for shape in root.iterfind(".//p:sp", NS):
            placeholder = shape.find("p:nvSpPr/p:nvPr/p:ph", NS)
            offset, extent = shape.find("p:spPr/a:xfrm/a:off", NS), shape.find("p:spPr/a:xfrm/a:ext", NS)
            if placeholder is None or offset is None or extent is None:
                continue  # not a placeholder, or one placed where its master puts it
            box = [int(offset.get("x", "0")) / width, int(offset.get("y", "0")) / height]
            box += [int(extent.get("cx", "0")) / width, int(extent.get("cy", "0")) / height]
            kind = placeholder.get("type", "body")
            boxes.append({"type": kind, "x y width height": [round(v, 3) for v in box]})
        file = name.rsplit("/", 1)[-1]
        layouts.append(
            {"file": file, "name": attr(root, "p:cSld", "name"), "slides": used[file], "placeholders": boxes}
        )
    return {"slide_mm": [round(width / EMU_PER_MM), round(height / EMU_PER_MM)], "layouts": layouts}


def styles(package: zipfile.ZipFile, names: list[str]) -> dict[str, object]:
    """Word's paragraph styles that set a font, a size or a colour; the first section's page size and margins."""
    w = "{" + NS["w"] + "}"
    found: dict[str, object] = {}
    paragraph = {}
    for style in xml(package, "word/styles.xml").iterfind("w:style", NS):
        size = attr(style, "w:rPr/w:sz", w + "val")
        colour = attr(style, "w:rPr/w:color", w + "val")
        font = attr(style, "w:rPr/w:rFonts", w + "ascii") or attr(style, "w:rPr/w:rFonts", w + "asciiTheme")
        if style.get(w + "type") == "paragraph" and (size or colour or font):
            paragraph[attr(style, "w:name", w + "val")] = {
                "font": font,
                "size_pt": int(size) / 2 if size else None,  # Word gives sizes in half-points
                "colour": f"#{colour}" if colour else None,
            }
    found["styles"] = paragraph
    if "word/document.xml" in names:
        section = xml(package, "word/document.xml").find(".//w:sectPr", NS)
        if section is not None:
            found["page_mm"] = [round(int(attr(section, "w:pgSz", w + k) or 0) / TWIPS_PER_MM) for k in ("w", "h")]
            found["margins_mm"] = {
                k: round(int(attr(section, "w:pgMar", w + k) or 0) / TWIPS_PER_MM)
                for k in ("top", "right", "bottom", "left")
            }
    return found


def colours(image: Image.Image) -> list[dict[str, object]]:
    """The most used colours of a picture, exact (not averaged), with their share of its area."""
    pixels = image.convert("RGB")
    total = pixels.width * pixels.height
    counts = pixels.getcolors(total) or []
    top = [(n, rgb) for n, rgb in sorted(counts, key=lambda c: c[0], reverse=True) if n / total >= SHARE][:COLOURS]
    return [{"colour": "#{:02X}{:02X}{:02X}".format(*rgb), "share": round(n / total, 3)} for n, rgb in top]


def xml(package: zipfile.ZipFile, name: str) -> Element:
    """A part of an Office file, parsed safely (no entity expansion, no external references)."""
    return ElementTree.fromstring(package.read(name))


def attr(root: Element, path: str, name: str) -> str | None:
    """The attribute `name` of the first element at `path` under `root`, or None when either is missing."""
    found = root.find(path, NS) if path else root
    return None if found is None else found.get(name)


if __name__ == "__main__":
    raise SystemExit(main())
