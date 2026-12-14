"""A deck as one HTML file to present from, offline.

Each slide is drawn as vector SVG from the same layout as its PDF page, in layers: its ground, then one per piece (the
title, then each item), which come in one by one when the slide opens (`[motion]`; nothing moves for a reader who asks
for reduced motion). A visually hidden text copy of each slide serves screen readers and search; the speaker's notes
show on demand. The mode asked for is in the file, or every mode the brand has with a switch. The stylesheet and the
scripts are files in this folder.

Dependency direction: the write layer, beside `paged` and `web`. It imports `html`, `pages`, `blocks` and `brand`.
"""

import html
import xml.etree.ElementTree as ElementTree
from collections.abc import Sequence
from pathlib import Path

from ..blocks import POINTS_PER_MM, FigureBlock, Front, Image, Slide, top_level
from ..brand import Brand
from ..pages import lay_out_deck
from ..problems import Problem
from ..webfonts import Fonts, fallbacks, uncovered_in
from .html import Markup, asset, data_table, head, inline_svg, scripts, shared_svg, stylesheet, svg_text

__all__ = ["write"]


def write(
    front: Front,
    slides: Sequence[Slide],
    brand: Brand,
    paper: tuple[float, float],
    path: Path,
    *,
    mode: str | None,
    fonts: Fonts,
) -> list[Problem]:
    """Write the deck to `path` as one HTML page: `slides` laid out on `paper` (a slide's width and height in points)
    in each of the brand's modes, opening in `mode`, or without one in the reader's own setting; its fonts inside it,
    or the host's (`fonts`).

    Returns:
        The problems of the page written (`webfonts.uncovered_in`).
    """
    width, height = paper
    modes = brand.modes if mode is None else (mode,)
    layers = {name: lay_out_deck(front, slides, brand, name, paper, layered=True) for name in modes}
    images = {name: pages.document.svg() for name, pages in layers.items()}
    content = width - 2 * brand.space("margin", "slide") * POINTS_PER_MM
    markup = Markup(
        top=top_level(block for entry in slides for block in entry.blocks),
        first=3,
        figure=lambda block: _figure_words(block, brand, content),
        image=_image_words,
    )
    sections = []
    shared: dict[str, ElementTree.Element] = {}  # the glyph outlines of every slide, once
    for index, entry in enumerate(slides):
        number = index + 1
        frames = "".join(
            f'<div class="for-{name}">'
            + "".join(
                inline_svg(
                    images[name][page],
                    f"s{number}-{name}-{layer}-",
                    {"class": "layer ground" if layer == 0 else "layer", "style": f"--piece: {layer}"},
                    shared=shared,
                )
                for layer, page in enumerate(pages.slides[index])
            )
            + "</div>"
            for name, pages in layers.items()
        )
        notes = (
            ""
            if entry.notes is None
            else f'<aside class="notes" aria-label="Notes">{markup.block(entry.notes)}</aside>'
        )
        sections.append(
            f'<section class="slide" aria-roledescription="slide" aria-label="{number} of {len(slides)}">'
            f'<div class="stage"><div class="frame" aria-hidden="true">{frames}</div></div>'
            f'<div class="copy">{_copy(entry, markup)}</div>{notes}</section>'
        )
    rise = brand.style("motion").rise * POINTS_PER_MM / height * 100
    switch = (
        '<button type="button" data-action="mode" aria-pressed="false">Dark mode</button>' if len(modes) > 1 else ""
    )
    body = (
        f"<body>{shared_svg(shared)}"
        f'<main class="deck"><h1 class="copy">{_escape(front.title)}</h1>{"".join(sections)}</main>'
        '<nav class="controls" aria-label="Slides">'
        '<button type="button" data-action="previous">Previous</button>'
        f'<span data-count aria-live="polite">1 / {len(slides)}</span>'
        '<button type="button" data-action="next">Next</button>'
        '<button type="button" data-action="notes" aria-pressed="false">Notes</button>'
        f"{switch}"
        '<button type="button" data-action="full">Full screen</button>'
        f"</nav><script>{asset('mode.js')}</script><script>{asset('slideshow.js')}</script>"
        f"{scripts(script for pages in layers.values() for script in pages.scripts)}</body>"
    )
    body = fallbacks(body, brand)  # a drawing's text in the brand's kind of type where its font is missing
    page = (
        "<!doctype html>\n"
        f'<html lang="en"{"" if mode is None else f' data-mode="{mode}"'}>'
        f"<head>{head(fonts)}"
        f"<title>{_escape(front.title)}</title><style>{stylesheet(brand, body, modes=modes, fonts=fonts)}\n"
        f":root {{ --slide-width: {width:g}; --slide-height: {height:g}; --rise: {rise:.3f}%; }}\n"
        f"{asset('slideshow.css')}</style></head>{body}</html>\n"
    )
    path.write_text(page, encoding="utf-8", newline="\n")  # the same bytes on every system
    return uncovered_in(page, path.name, brand)


def _copy(entry: Slide, markup: Markup) -> str:
    """What slide `entry` says, as text: its title as a heading, then what fills each of its layout's areas."""
    return f"<h2>{_escape(entry.title)}</h2>{markup.blocks(entry.blocks)}"


def _figure_words(block: FigureBlock, brand: Brand, width: float) -> str:
    """A figure in words: the values it shows as a table when it gives them, else the text it draws; its caption."""
    drawing = block.source.draw(brand, "light", "slide", width, None)
    words = (
        "".join(f"<p>{_escape(text)}</p>" for text in svg_text(drawing.svg))
        if drawing.data is None
        else data_table(drawing.data)
    )
    caption = "" if block.caption is None else f"<figcaption>{_escape(block.caption)}</figcaption>"
    return f"<figure>{words}{caption}</figure>"


def _image_words(block: Image) -> str:
    """An image in words: what it shows, and its caption."""
    caption = "" if block.caption is None else f"<figcaption>{_escape(block.caption)}</figcaption>"
    return f"<figure><p>{_escape(block.alt)}</p>{caption}</figure>"


def _escape(text: str) -> str:
    return html.escape(text, quote=True)
