"""PDF, PNG and SVG files from laid-out pages, and pages set on sheets for a print shop.

Dependency direction: the write layer. It imports `pages`, `brand`, `formats`, `engine` and `html` (an SVG page
standing on its own).
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .. import engine
from ..blocks import POINTS_PER_MM
from ..brand import Brand
from ..errors import InvalidError
from ..formats import POINTS_PER_INCH, size
from ..pages import Pages
from .html import standalone_svg

__all__ = ["MARK_GAP", "MARK_LENGTH", "MARK_STROKE", "PNG_PPI", "Press", "press", "resolution", "write"]

PNG_PPI = 144.0
"""The resolution of PNG pages unless `save` names one, in pixels per inch: twice the 72 points of an inch, sharp on a
high-density screen."""
MARK_GAP = 3.0
"""Millimetres from the trim to where a crop mark starts, at least: past a 3 mm bleed, where print shops draw them."""
MARK_LENGTH = 5.0
"""A crop mark's length, in millimetres."""
MARK_STROKE = 0.25
"""A crop mark's width, in points: a hairline."""
PRESS = Path(__file__).with_name("press.typ")
"""The template that sets pages on sheets."""
BLEEDS = (".pdf", ".png", ".svg")
"""The suffixes a page with a bleed is written as."""
GUIDES = (".pdf", ".png")
"""The suffixes a page with a line at its safe edge is written as."""


@dataclass(frozen=True)
class Press:
    """How pages go to print: a `bleed` in millimetres on every side, crop `marks`, the `sheet` (its width and height
    in millimetres) they are set on side by side, and whether they are fronts and backs to print on both sides
    (`duplex`). None of them: the pages as they are. `guide` is a preview, not print: a line at each page's safe
    edge. `copies` is how many times each page (each front and back pair, `duplex`) goes on the sheets."""

    bleed: float = 0.0
    marks: bool = False
    sheet: tuple[float, float] | None = None
    duplex: bool = False
    guide: bool = False
    copies: int = 1


def resolution(ppi: float | None, *, pixels: bool) -> float:
    """The resolution of a PNG page, checked before anything is laid out: `ppi` as the caller gives it; without one, 72
    for paper in pixels (`formats.in_pixels`: a pixel to each point, so the page has exactly its pixels), else
    `PNG_PPI`.

    Returns:
        The pixels per inch.

    Raises:
        InvalidError: `ppi` is not above 0.
    """
    if ppi is None:
        return float(POINTS_PER_INCH) if pixels else PNG_PPI
    if not ppi > 0:
        raise InvalidError(f"ppi {ppi!r} is not above 0: give the pixels per inch, such as {PNG_PPI:g}")
    return ppi


def press(
    suffix: str,
    *,
    bleed: float,
    marks: bool,
    sheet: str | None,
    duplex: bool,
    show_safe: bool = False,
    copies: int = 1,
) -> Press:
    """The print options a caller gives for a file of `suffix`, checked before anything is laid out.

    Returns:
        The options.

    Raises:
        InvalidError: `bleed` is not a number of at least 0, or is asked of a file that is not a PDF, PNG or SVG;
            marks, a sheet or duplex are asked of a file that is not a PDF; `sheet` is not a format; `duplex` is asked
            without a sheet; `show_safe` is asked of a file that is not a PDF or PNG, or with marks or a sheet; `copies`
            is not a whole number of at least 1, or is more than 1 without a sheet.
    """
    if isinstance(copies, bool) or not isinstance(copies, int) or copies < 1:
        raise InvalidError(
            f"copies {copies!r} must be a whole number, 1 or more: how many of each page go on the sheets"
        )
    if isinstance(bleed, bool) or not isinstance(bleed, int | float) or not bleed >= 0:
        raise InvalidError(f"bleed {bleed!r} must be millimetres, 0 or more: 3 is a print shop's usual")
    if bleed and suffix not in BLEEDS:
        raise InvalidError(f"bleed is for a page to print, a .pdf, .png or .svg, not a {suffix} file")
    asked = [
        name
        for name, value in (("marks", marks), ("sheet", sheet is not None), ("duplex", duplex), ("copies", copies > 1))
        if value
    ]
    if asked and suffix != ".pdf":
        raise InvalidError(f"{' and '.join(asked)} are for a PDF to print, not a {suffix} file")
    if duplex and sheet is None:
        raise InvalidError("duplex sets fronts and backs on sheets: give the sheet, such as sheet='a4'")
    if copies > 1 and sheet is None:
        raise InvalidError("copies repeats each page on sheets: give the sheet, such as sheet='a4'")
    if show_safe and suffix not in GUIDES:
        raise InvalidError(f"show_safe is for a .pdf or .png to look at, not a {suffix} file")
    if show_safe and (marks or sheet is not None):
        raise InvalidError("show_safe is a preview: it would print with marks or a sheet")
    return Press(float(bleed), marks, None if sheet is None else size(sheet, key="sheet"), duplex, show_safe, copies)


def write(pages: Pages, path: Path, brand: Brand, *, ppi: float, press: Press) -> None:
    """Write `pages` to `path` by its suffix: `.pdf` one file; `.png` and `.svg` one file per page, numbered from 1
    with as many digits as the last page number has (`report.png` gives `report-1.png`, `report-2.png`, ...), a PNG
    page at `ppi` pixels per inch. An SVG page carries its figures inline and the `brand`'s fonts their text is set
    in. A PDF with crop marks or a sheet is set for the press (`impose`)."""
    document = pages.document
    if path.suffix.lower() == ".pdf":
        pdf = document.pdf()
        path.write_bytes(impose(pdf, document.pages, pages.paper, press) if press.marks or press.sheet else pdf)
        return
    images = (
        document.png(ppi)
        if path.suffix.lower() == ".png"
        else [standalone_svg(page, brand).encode() for page in document.svg()]
    )
    digits = len(str(len(images)))
    for number, image in enumerate(images, start=1):
        path.with_name(f"{path.stem}-{number:0{digits}}{path.suffix}").write_bytes(image)


def impose(pdf: bytes, count: int, page: tuple[float, float], press: Press) -> bytes:
    """The `count` pages of `pdf` (each `page` points, its bleed included) set for the press: each on a sheet of its
    own with room for crop marks, or as many as fit on each `press.sheet` in rows and columns, abutting so one cut
    parts two, the grid centred, each page cut to its trim inside the grid and keeping its bleed at the grid's edge;
    crop marks on every cut line, outside the bleed; each page is set `press.copies` times in a row. With
    `press.duplex`, the pages are pairs of a front and its back (a pair is what is repeated): each sheet of fronts is
    followed by a sheet of their backs, mirrored left to right, so each back lands behind its front when the sheet
    turns over its side.

    Returns:
        The PDF of the sheets.

    Raises:
        InvalidError: a sheet holds no page with its bleed and marks.
    """
    bleed = press.bleed * POINTS_PER_MM
    trim = (page[0] - 2 * bleed, page[1] - 2 * bleed)
    gap = max(press.bleed, MARK_GAP) * POINTS_PER_MM  # trim to a mark's start: outside the bleed
    border = gap + MARK_LENGTH * POINTS_PER_MM if press.marks else bleed
    if press.sheet is None:
        sheet = (trim[0] + 2 * border, trim[1] + 2 * border)
        columns = rows = 1
    else:
        sheet = (press.sheet[0] * POINTS_PER_MM, press.sheet[1] * POINTS_PER_MM)
        columns, rows = (math.floor((side - 2 * border) / cut) for side, cut in zip(sheet, trim, strict=True))
        if columns < 1 or rows < 1:
            raise InvalidError(
                f"a sheet of {press.sheet[0]:g} by {press.sheet[1]:g} mm holds no page of {trim[0] / POINTS_PER_MM:g} "
                f"by {trim[1] / POINTS_PER_MM:g} mm with its bleed{' and marks' if press.marks else ''}"
            )
    left, top = (sheet[0] - columns * trim[0]) / 2, (sheet[1] - rows * trim[1]) / 2
    per = columns * rows
    unit = 2 if press.duplex else 1  # what is repeated: a page, or a front with its back
    order = [
        number
        for start in range(1, count + 1, unit)
        for _ in range(press.copies)
        for number in range(start, min(start + unit, count + 1))
    ]
    sheets = []
    if press.duplex:
        fronts, backs = order[0::2], order[1::2]
        for start in range(0, len(fronts), per):
            sheets += [(fronts[start : start + per], False), (backs[start : start + per], True)]
    else:
        sheets = [(order[start : start + per], False) for start in range(0, len(order), per)]
    marks = _marks(left, top, columns, rows, trim, gap) if press.marks else []
    laid = [
        [_cell(n, number, columns, rows, (left, top), trim, bleed, mirrored=back) for n, number in enumerate(numbers)]
        for numbers, back in sheets
    ]
    job = {
        "page": list(page),
        "stroke": MARK_STROKE,
        "sheets": [{"size": list(sheet), "cells": cells, "marks": marks} for cells in laid],
    }
    files = {"press.typ": PRESS.read_bytes(), "press.json": json.dumps(job).encode(), "pages.pdf": pdf}
    return engine.typeset("press.typ", files, ()).pdf()


def _cell(
    n: int,
    number: int,
    columns: int,
    rows: int,
    origin: tuple[float, float],
    trim: tuple[float, float],
    bleed: float,
    *,
    mirrored: bool,
) -> dict[str, object]:
    """Where page `number` goes as the `n`th of a sheet's grid of `columns` and `rows` from `origin` (its columns
    counted from the right when `mirrored`): the page's own corner (`at`, its bleed's), and the part of it that shows
    (`shown`: its trim, and its bleed on the sides at the grid's edge), in points.

    Returns:
        The cell, as `press.typ` reads it.
    """
    row, column = divmod(n, columns)
    if mirrored:
        column = columns - 1 - column
    x, y = origin[0] + column * trim[0], origin[1] + row * trim[1]
    out = (bleed * (column == 0), bleed * (row == 0), bleed * (column == columns - 1), bleed * (row == rows - 1))
    shown = [x - out[0], y - out[1], trim[0] + out[0] + out[2], trim[1] + out[1] + out[3]]
    return {"page": number, "at": [x - bleed, y - bleed], "shown": shown}


def _marks(
    left: float, top: float, columns: int, rows: int, trim: tuple[float, float], gap: float
) -> list[tuple[float, float, float, float]]:
    """The crop marks of a grid of `columns` and `rows` of `trim`-sized pages from (`left`, `top`): on each cut line,
    a hairline beyond each end of the grid, starting `gap` from it.

    Returns:
        Each mark's start and end, in points.
    """
    length = MARK_LENGTH * POINTS_PER_MM
    right, bottom = left + columns * trim[0], top + rows * trim[1]
    marks = []
    for x in (left + column * trim[0] for column in range(columns + 1)):
        marks += [(x, top - gap - length, x, top - gap), (x, bottom + gap, x, bottom + gap + length)]
    for y in (top + row * trim[1] for row in range(rows + 1)):
        marks += [(left - gap - length, y, left - gap, y), (right + gap, y, right + gap + length, y)]
    return marks
