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
from dataclasses import dataclass
from pathlib import Path

from ..blocks import POINTS_PER_MM, FigureBlock, Front, Image, Slide, top_level
from ..brand import Brand
from ..pages import lay_out_deck
from ..problems import Problem
from ..webfonts import Fonts, fallbacks, uncovered_in
from .html import Markup, asset, data_table, head, icon, inline_svg, scripts, shared_svg, stylesheet, svg_text

__all__ = ["write"]


@dataclass(frozen=True)
class Control:
    """One button of the control bar: what it does (`data-action`, which `slideshow.js` runs), its Lucide icon, its name
    (the button's `aria-label`) and its key, as a tooltip shows it (`key`) and as the page's script and screen readers
    name it (`shortcut`, `aria-keyshortcuts`: the script binds exactly this key). A `toggle` is a button that is
    pressed or not (`aria-pressed`)."""

    action: str
    icon: str
    label: str
    key: str
    shortcut: str
    toggle: bool = False

    def markup(self) -> str:
        """The button: an icon, named for a screen reader and, with its key, in a tooltip.

        Returns:
            The element, as markup.
        """
        label, key = _escape(self.label), _escape(self.key)
        pressed = ' aria-pressed="false"' if self.toggle else ""
        return (
            f'<button type="button" data-action="{self.action}" aria-label="{label}" title="{label} ({key})" '
            f'aria-keyshortcuts="{self.shortcut}"{pressed}>{icon(self.icon)}</button>'
        )


FIRST = Control("first", "skip-back", "First slide", "Home", "Home")
PREVIOUS = Control("previous", "chevron-left", "Previous slide", "\u2190", "ArrowLeft")
NEXT = Control("next", "chevron-right", "Next slide", "\u2192", "ArrowRight")
OVERVIEW = Control("overview", "layout-grid", "All slides", "O", "O", toggle=True)
NOTES = Control("notes", "file-text", "Speaker notes", "N", "N", toggle=True)
MODE = Control("mode", "moon", "Dark mode", "D", "D", toggle=True)
FULL = Control("full", "maximize", "Full screen", "F", "F", toggle=True)
"""The control bar's buttons, left to right as `write` lays them out: to the first slide, back, the slide's number
(text), on, the overview of every slide; then the speaker's notes, the dark mode (where the brand has one)
and full screen."""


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
        figure=lambda block, caption: _figure_words(block, brand, content, caption),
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
            f'<button type="button" class="pick" data-slide="{number}" '
            f'aria-label="Slide {number}: {_escape(entry.title)}"></button>'
            f'<div class="copy">{_copy(entry, markup)}</div>{notes}</section>'
        )
    rise = brand.style("motion").rise * POINTS_PER_MM / height * 100
    switch = MODE.markup() if len(modes) > 1 else ""
    body = (
        f"<body>{shared_svg(shared)}"
        f'<main class="deck"><h1 class="copy">{_escape(front.title)}</h1>{"".join(sections)}</main>'
        '<nav class="controls" aria-label="Slides">'
        f"{FIRST.markup()}{PREVIOUS.markup()}"
        f'<span data-count aria-live="polite">1 / {len(slides)}</span>'
        f"{NEXT.markup()}{OVERVIEW.markup()}"
        f"{NOTES.markup()}{switch}{FULL.markup()}"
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


def _figure_words(block: FigureBlock, brand: Brand, width: float, caption: str) -> str:
    """A figure in words under its `<figcaption>`: the values it shows as a table when it gives them, else its text."""
    drawing = block.source.draw(brand, "light", "slide", width, None)
    words = (
        "".join(f"<p>{_escape(text)}</p>" for text in svg_text(drawing.svg))
        if drawing.data is None
        else data_table(drawing.data)
    )
    return f"<figure>{words}{caption}</figure>"


def _image_words(block: Image, caption: str) -> str:
    """An image in words: what it shows, and its `caption` (a `<figcaption>`, or nothing)."""
    return f"<figure><p>{_escape(block.alt)}</p>{caption}</figure>"


def _escape(text: str) -> str:
    return html.escape(text, quote=True)
