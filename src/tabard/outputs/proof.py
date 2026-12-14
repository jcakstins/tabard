"""A document's pages as one HTML page to look at on a screen, offline: each page drawn as vector SVG from the same
layout as its PDF page, in each of the brand's modes with a switch (or the mode asked for), and a visually hidden text
copy of each for screen readers and search. The stylesheet and the script are files in this folder.

Dependency direction: the write layer, beside `paged`, `web` and `slideshow`. It imports `html`, `pages` and `blocks`.
"""

import html
import xml.etree.ElementTree as ElementTree
from collections.abc import Mapping
from pathlib import Path

from ..blocks import Front, Image
from ..brand import Brand
from ..pages import Pages, Spot
from ..problems import Problem
from ..webfonts import Fonts, fallbacks, uncovered_in
from .html import Markup, asset, head, inline_svg, shared_svg, stylesheet

__all__ = ["write"]


def write(
    front: Front, laid: Mapping[str, Pages], brand: Brand, path: Path, *, mode: str | None, fonts: Fonts
) -> list[Problem]:
    """Write the document, laid out in each of the modes of `laid`, to `path` as one HTML page: its pages one under
    another, each a drawing with what it says beside it for screen readers; opening in `mode`, or without one in the
    reader's own setting; its fonts inside it, or the host's (`fonts`).

    Returns:
        The problems of the page written (`webfonts.uncovered_in`).
    """
    images = {name: pages.document.svg() for name, pages in laid.items()}
    first = next(iter(laid.values()))
    markup = Markup(top=1, first=3, figure=lambda block: "", image=_image_words)  # a page's areas hold no figure
    shared: dict[str, ElementTree.Element] = {}  # the glyph outlines of every page, once
    sections = []
    for index, sheet in enumerate(first.sheets):
        number = index + 1
        frames = "".join(
            f'<div class="for-{name}">'
            + inline_svg(images[name][index], f"p{number}-{name}-", {"role": "presentation"}, shared=shared)
            + "</div>"
            for name in laid
        )
        copy = "".join(_spot(spot, markup) for spot in sheet.spots)
        sections.append(
            f'<section class="page" aria-label="Page {number} of {len(first.sheets)}">'
            f'<div aria-hidden="true">{frames}</div><div class="copy">{copy}</div></section>'
        )
    switch = (
        '<button type="button" class="mode-switch" data-action="mode" aria-pressed="false">Dark mode</button>'
        if len(laid) > 1
        else ""
    )
    body = (
        f'<body>{shared_svg(shared)}{switch}<main class="proof"><h1 class="copy">{_escape(front.title)}</h1>'
        f"{''.join(sections)}</main><script>{asset('mode.js')}</script></body>"
    )
    body = fallbacks(body, brand)  # a drawing's text in the brand's kind of type where its font is missing
    page = (
        "<!doctype html>\n"
        f'<html lang="en"{"" if mode is None else f' data-mode="{mode}"'}>'
        f"<head>{head(fonts)}"
        f"<title>{_escape(front.title)}</title><style>{stylesheet(brand, body, modes=tuple(laid), fonts=fonts)}\n"
        f":root {{ --page-width: {first.paper[0]:g}; }}\n{asset('proof.css')}</style></head>{body}</html>\n"
    )
    path.write_text(page, encoding="utf-8", newline="\n")  # the same bytes on every system
    return uncovered_in(page, path.name, brand)


def _spot(spot: Spot, markup: Markup) -> str:
    """What an area of a page shows, as text: its Markdown, its facts a line each, its image's description; a logo
    says nothing.

    Returns:
        The markup.
    """
    if spot.text is not None:
        return markup.block(spot.text)
    if spot.image is not None:
        return _image_words(spot.image)
    return "".join(f"<p>{_escape(line)}</p>" for line in spot.lines if line is not None)


def _image_words(block: Image) -> str:
    """An image in words: what it shows, and its caption."""
    caption = "" if block.caption is None else f"<figcaption>{_escape(block.caption)}</figcaption>"
    return f"<figure><p>{_escape(block.alt)}</p>{caption}</figure>"


def _escape(text: str) -> str:
    return html.escape(text, quote=True)
