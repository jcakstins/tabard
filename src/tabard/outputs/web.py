"""A report as one HTML page: semantic, reflowing and accessible, offline.

The page is the report's PDF set for a screen: the same type scale, spaces and measure (the page's width between its
margins), with the reader's own text size as the body's, every other size in proportion. Figures are drawn inline, as
SVG with real text, once per mode; the mode asked for, or every mode the brand has with a switch. The stylesheet and the
script are files in this folder.

Dependency direction: the write layer, beside `paged` and `slideshow`. It imports `html`, `blocks` and `brand`.
"""

import html
import itertools
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

from .. import markers
from ..blocks import POINTS_PER_MM, Block, FigureBlock, Front, Image, top_level
from ..brand import Brand, ColorRole, as_svg, variant
from ..layouts import LINE, Art
from ..pages import Layer, Sheet, Spot, measure_applies
from ..problems import Problem
from ..webfonts import Fonts, fallbacks, uncovered_in
from .html import (
    MEDIA_TYPES,
    Markup,
    asset,
    data_table,
    data_uri,
    head,
    inline_svg,
    mathml,
    scripts,
    standalone_svg,
    stylesheet,
)

__all__ = ["write"]


def write(
    front: Front,
    summary: Sequence[Block],
    blocks: Sequence[Block],
    brand: Brand,
    path: Path,
    *,
    mode: str | None,
    sheets: Sequence[Sheet],
    paper: tuple[float, float],
    fonts: Fonts,
    columns: int = 1,
) -> list[Problem]:
    """Write the report, on `paper` (its width and height in points), to `path` as one HTML page, its fonts inside it
    or the host's (`fonts`): the title block
    showing `front` where the first of its page layouts (`sheets`) opens with one, then `summary` in a section of its
    own (printed, a page), then `blocks`, in `mode` only, or without one in each of the brand's modes, with a switch,
    opening in the reader's own setting. The first page's areas above its flow come before the title block and the
    text, in reading order, those under it after; the text and logos in a margin's line on any page once, as a row at
    its start, middle and end: a header's first and a footer's last, the page's footer. A later page's other areas,
    and the report's facts in a margin (a page's number), are for paper.

    In `columns` columns (a gutter of `[page] gutter` between them) the content runs in them on a screen as wide as the
    paper, one column on a narrower one; the summary and each `wide` block span the page, a figure drawn for the width
    it spans or its column's.

    Returns:
        The problems of the page written (`webfonts.uncovered_in`).
    """
    modes = brand.modes if mode is None else (mode,)
    margin = brand.space("margin", "page") * POINTS_PER_MM
    measure = paper[0] - 2 * margin
    gutter = brand.page.gutter * POINTS_PER_MM
    column = (measure - (columns - 1) * gutter) / columns
    figures = itertools.count(1)
    live: list[str] = []  # the scripts the figures' drawings ask the page to run
    maths = mathml(brand, (*summary, *blocks))
    markup = Markup(
        maths=maths,
        top=top_level((*summary, *blocks)),
        first=2,
        figure=lambda block, caption: _figure(
            block,
            brand,
            modes,
            measure if block.wide or any(block is part for part in summary) else column,
            next(figures),
            live,
            caption,
        ),
        image=lambda block, caption: _image(
            block, brand, modes[0], measure if block.wide else column, next(figures), live, caption
        ),
        downloads=True,
        spanning=columns > 1,
        narrowing=measure_applies(sheets[0], columns),
    )
    content = f'<section class="summary">{markup.blocks(summary)}</section>' if summary else ""
    content += markup.blocks(blocks)
    content += markup.notes()
    narrow = (measure + 2 * margin) / brand.size("body", "page")
    rules = [
        f":root {{ --measure: {measure:g}; --prose: {brand.measure_width() * POINTS_PER_MM:g}; }}",
        f"@media (max-width: {narrow:.2f}rem) {{ .measure {{ padding-inline: calc(var(--space-gap) * var(--rem)); }} "
        ".row { grid-template-columns: minmax(0, 1fr); } }",
    ]
    if columns > 1:  # as the pages' columns: on a screen as wide as the paper; the summary spans them
        rules.append(
            f":root {{ --columns: {columns}; --gutter: {gutter:g}; }} @media (min-width: {narrow:.2f}rem) {{ main {{ "
            "column-count: var(--columns); column-gap: calc(var(--gutter) * var(--rem)); } "
            "main > :is(.summary, [data-wide], .footnotes) { column-span: all; } "
            "main :is(figure, .table, .equation, .note, .card, .metric) { break-inside: avoid; } "
            "main :is(h2, h3, h4, h5, h6) { break-after: avoid; } }"
        )
    if maths.style:
        rules.append(maths.style)
    if brand.style("table").stripes:
        rules.append("tbody tr:nth-child(even) > * { background: var(--table-stripe); }")
    above: list[Spot] = []
    below: list[Spot] = []
    first = sheets[0]
    for spot in sorted((spot for spot in first.spots if spot.edge is None), key=lambda spot: (spot.box.y, spot.box.x)):
        (below if spot.box.y >= first.flow.y + first.flow.height else above).append(spot)
    # each text and logo in a margin's line once, from whichever page has it: a header's row before the rest, a
    # footer's after
    lines: dict[str, Spot] = {}
    for sheet in sheets:
        for spot in sheet.spots:
            if spot.edge is not None and spot.takes in ("text", "logo"):
                lines.setdefault(spot.name, spot)
    header, footer = ([spot for spot in lines.values() if spot.edge == edge] for edge in ("top", "bottom"))
    if above or below:
        rules.append(
            ".areas > .area > * { margin-block: 0; } .areas > .area > * + * { margin-top: calc(var(--space-gap) * "
            "var(--rem)); } .areas { display: grid; gap: calc(var(--space-gap) * var(--rem)); padding-block: "
            "calc(var(--space-section) * var(--rem)); }"
        )
    switch = (
        '<button type="button" class="mode-switch" data-action="mode" aria-pressed="false">Dark mode</button>'
        if len(modes) > 1
        else ""
    )
    grounds = {mode: brand.color("background", mode) for mode in modes}
    art = _art(brand.art["page"] if first.kit_art else (), brand, grounds, paper)  # a layout may take none
    held = {
        spot.band for spot in first.spots
    }  # a band travels with the areas it holds (`_areas`), not scaled with the page
    art += _layout_art([layer for index, layer in enumerate(first.layers) if index not in held], brand, grounds, paper)
    title = "" if first.title is None else _title_block(front, brand, modes, first, paper)
    over, under = (_areas(spots, first.layers, brand, modes, markup) for spots in (above, below))
    body = (
        f"<body>{art}{switch}{_line(header, 'div', brand, modes, markup)}{over}{title}"
        f'<main class="measure">{content}</main>{under}'
        f"{_line(footer, 'footer', brand, modes, markup)}"
        f"<script>{asset('mode.js')}</script>{scripts(live)}</body>"
    )
    body = fallbacks(body, brand)  # a drawing's text in the brand's kind of type where its font is missing
    page = (
        "<!doctype html>\n"
        f'<html lang="en"{"" if mode is None else f' data-mode="{mode}"'}>'
        f"<head>{head(fonts)}"
        f"<title>{_escape(front.title)}</title>"
        f"<style>{stylesheet(brand, body, modes=modes, fonts=fonts)}\n{asset('web.css')}\n{chr(10).join(rules)}"
        "</style></head>"
        f"{body}</html>\n"
    )
    path.write_text(page, encoding="utf-8", newline="\n")  # the same bytes on every system
    return uncovered_in(page, path.name, brand)


def _title_block(front: Front, brand: Brand, modes: Sequence[str], first: Sheet, paper: tuple[float, float]) -> str:
    """The title block: title, subtitle, author, date as the first page's layout (`first`) sets them; the kit's logo
    where its pages place it; a cover's art. The logo and the art come in the variant the block's ground needs: the
    paper's, or in `[cover]`'s colours, the cover's.

    Returns:
        The block, as markup.
    """
    shaded = first.title in ("band", "cover")
    grounds = {
        mode: brand.style("cover", mode).background if shaded else brand.color("background", mode) for mode in modes
    }
    logo = ""
    if first.corner != "none":
        logo = _logo(brand.logos[0], brand, grounds, kind="logo ", more=f' data-place="{first.corner}"')
    art = _art(brand.art["cover"], brand, grounds, paper) if first.title == "cover" and first.kit_art else ""
    subtitle = "" if front.subtitle is None else f'<p class="subtitle">{_escape(front.subtitle)}</p>'
    meta = "".join(
        f'<span class="line">{"".join(f"<span>{_escape(part)}</span>" for part in line)}</span>'
        for line in front.byline
    )
    ruled = "" if brand.style("cover").rule is None else " data-rule"  # a role or none in every mode
    return (
        f'<header class="title-block" data-title="{first.title}"{ruled}>{art}<div class="measure">{logo}'
        f"<h1>{_escape(front.title)}</h1>{subtitle}{f'<p class="meta">{meta}</p>' if meta else ''}</div></header>"
    )


def _areas(spots: Sequence[Spot], layers: Sequence[Layer], brand: Brand, modes: Sequence[str], markup: Markup) -> str:
    """A page's areas, a block each in the order given (`_area`); those on a band of the layout's art (`layers`, by
    `Spot.band`) together in a full-width block in the band's colour (a role is each mode's own), as they sit on it on
    paper.

    Returns:
        The areas, as markup; nothing when none shows anything here.
    """
    groups = []
    for band, group in itertools.groupby(spots, key=lambda spot: spot.band):
        found = "".join(_area(spot, brand, modes, markup, f"{spot.box.height:g}") for spot in group)
        if found:
            block = f'<div class="areas measure">{found}</div>'
            groups.append(
                block if band is None else f'<div class="band" style="{_band(layers[band].art)}">{block}</div>'
            )
    return "".join(groups)


def _band(art: Art) -> str:
    """The style that colours a band of art: its colour, a role as the page's own variable, at its opacity over the
    page's background.

    Returns:
        The declaration.
    """
    color = cast(str, art.color)
    named = color if color.startswith("#") else f"var(--color-{color})"
    if art.opacity == 1:
        return f"background-color: {named}"
    return f"background-color: color-mix(in srgb, {named} {art.opacity:.0%}, var(--color-background))"


def _line(spots: Sequence[Spot], tag: str, brand: Brand, modes: Sequence[str], markup: Markup) -> str:
    """The areas in a margin's line as a quiet row across the text, element `tag`: each at the row's start, middle or
    end as it sits in the line on paper, a logo the kit's logo height tall (`_area`).

    Returns:
        The row, as markup; nothing when no area is in that line.
    """
    if not spots:
        return ""
    slots = "".join(
        f'<div data-align="{side}">'
        f"{''.join(_area(spot, brand, modes, markup, 'var(--space-logo)') for spot in spots if spot.align[0] == side)}"
        "</div>"
        for side in LINE
    )
    return f'<{tag} class="running measure" data-edge="{spots[0].edge}">{slots}</{tag}>'


def _area(spot: Spot, brand: Brand, modes: Sequence[str], markup: Markup, tall: str) -> str:
    """An area as a block in its voice (a colour role in each mode's own), aligned across as the layout sets it:
    Markdown, the report's facts a line each (not a page's number), an image, or the logo `tall` points tall (a
    number, or a CSS value in points) in each mode's variant for the page's ground.

    Returns:
        The area, as markup; nothing when it shows nothing here.
    """
    voice = spot.voice
    color = spot.color if spot.color.startswith("#") else f"var(--color-{spot.color})"
    style = (
        f"text-align: {spot.align[0]}; color: {color}; font-family: var(--font-{voice.role}); "
        f"font-size: calc({voice.size:g} * var(--rem)); font-weight: {voice.weight}"
    )
    lines = [line for line in spot.lines if line is not None]
    if spot.text is not None or spot.image is not None:
        inner = markup.blocks((cast(Block, spot.text or spot.image),))
    elif lines:
        inner = f"<p>{'<br>'.join(_escape(line) for line in lines)}</p>"
    elif spot.logo is not None:
        grounds = {mode: brand.color("background", mode) for mode in modes}
        inner = _logo(spot.logo, brand, grounds, more=f' style="height: calc({tall} * var(--rem)); max-width: 100%"')
    else:
        return ""
    return f'<div class="area" data-area="{spot.name}" style="{style}">{inner}</div>'


def _logo(name: str, brand: Brand, grounds: Mapping[str, str], *, kind: str = "", more: str = "") -> str:
    """Logo `name` of the kit once for each mode of `grounds` (the colour under it, by mode), in the variant that
    ground needs, shown in its mode only: an image of class `kind` (with its trailing space) and attributes `more`.
    An image cannot reach the page's `@font-face`, so a logo's SVG carries the kit's fonts its text is set in
    (`standalone_svg`).

    Returns:
        The images, as markup.
    """
    pictures = {
        mode: standalone_svg(as_svg(brand.logo(name, variant(ground))), brand).encode()
        for mode, ground in grounds.items()
    }
    return "".join(
        f'<img class="{kind}for-{mode}"{more} alt="{_escape(brand.name)}" '
        f'src="{data_uri(MEDIA_TYPES[".svg"], picture)}">'
        for mode, picture in pictures.items()
    )


def _art(pieces: Sequence[Art], brand: Brand, grounds: Mapping[str, str], paper: tuple[float, float]) -> str:
    """Art as a layer behind what holds it, hidden from assistive technology: for each mode of `grounds` (the colour
    the art sits on, by mode), one sheet the paper's size with each piece in its box at its opacity, as a page draws
    it; an SVG in the variant the ground needs, carrying the kit's fonts its text is set in (a background cannot
    reach the page's `@font-face`), a shape in its colour. The stylesheet repeats the page's sheet down
    the page and fits a cover's to the cover, both scrolling with it.

    Returns:
        The layers, as markup; nothing when there is no art.
    """
    if not pieces:
        return ""
    width, height = paper
    layers = []
    for mode, ground in grounds.items():
        drawn: list[str] = []
        for art in pieces:
            x, y, w, h = (share * side for share, side in zip(art.box, (width, height, width, height), strict=True))
            if art.asset is not None:
                # cropped to cover its box, as a page draws it: Chrome takes the crop from the SVG's own root, the
                # standard from the image showing it; both say it
                crop = {"preserveAspectRatio": "xMidYMid slice"}
                picture = standalone_svg(as_svg(brand.folder / art.asset[variant(ground)]), brand)  # its fonts inside
                svg = inline_svg(picture, f"a{len(drawn)}-", crop)
                drawn.append(
                    f'<image x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" opacity="{art.opacity:g}" '
                    f'preserveAspectRatio="xMidYMid slice" href="{data_uri(MEDIA_TYPES[".svg"], svg.encode())}"/>'
                )
                continue
            fill = _fill(art, brand, mode)
            paint = f'fill="{fill}" opacity="{art.opacity:g}"'
            if art.shape == "circle":
                drawn.append(f'<circle cx="{x + w / 2:g}" cy="{y + h / 2:g}" r="{min(w, h) / 2:g}" {paint}/>')
            else:
                drawn.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" {paint}/>')
        sheet = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}">{"".join(drawn)}</svg>'
        source = data_uri(MEDIA_TYPES[".svg"], sheet.encode())
        layers.append(f'<div class="art for-{mode}" aria-hidden="true" style="background-image: url({source})"></div>')
    return "".join(layers)


def _fill(art: Art, brand: Brand, mode: str) -> str:
    """A shape's colour in `mode`: its own, else a role of the brand's."""
    color = cast(str, art.color)
    return color if color.startswith("#") else brand.color(cast(ColorRole, color), mode)


def _layout_art(pieces: Sequence[Layer], brand: Brand, grounds: Mapping[str, str], paper: tuple[float, float]) -> str:
    """A page layout's own art as one layer behind the first page's areas, hidden from assistive technology: for each
    mode of `grounds` (the colour the art sits on, by mode), a box the paper's shape, at the page's width, from the
    top, a piece in each of its boxes (shares of the paper) at its opacity: a shape an element in its colour, an SVG in
    the variant the ground needs a picture, cropped or whole as the piece's `fit` says. A band under areas is not here:
    it goes with them (`_areas`), as the page's flow does not follow the paper's.

    Returns:
        The layers, as markup; nothing when there is no art.
    """
    if not pieces:
        return ""
    width, height = paper
    layers = []
    for mode, ground in grounds.items():
        drawn: list[str] = []
        for layer in pieces:
            art = layer.art
            x, y, w, h = layer.box
            if art.shape == "circle":  # the largest circle in the box
                x, y, w, h = x + (w - min(w, h)) / 2, y + (h - min(w, h)) / 2, min(w, h), min(w, h)
            place = f"left: {x / width:.4%}; top: {y / height:.4%}; width: {w / width:.4%}; height: {h / height:.4%}"
            if art.asset is not None:
                fit = "xMidYMid slice" if art.fit == "cover" else "xMidYMid meet"
                svg = inline_svg(
                    as_svg(brand.folder / art.asset[variant(ground)]), f"a{len(drawn)}-", {"preserveAspectRatio": fit}
                )
                source = data_uri(MEDIA_TYPES[".svg"], svg.encode())
                sheet = (
                    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}"><image width="{w:g}" '
                    f'height="{h:g}" preserveAspectRatio="{fit}" href="{source}"/></svg>'
                )
                paint = f"background-image: url({data_uri(MEDIA_TYPES['.svg'], sheet.encode())})"
            else:
                paint = f"background-color: {_fill(art, brand, mode)}" + (
                    "; border-radius: 50%" if art.shape == "circle" else ""
                )
            drawn.append(f'<div style="{place}; {paint}; opacity: {art.opacity:g}"></div>')
        layers.append(
            f'<div class="art once for-{mode}" aria-hidden="true" style="aspect-ratio: {width:g} / {height:g}">'
            f"{''.join(drawn)}</div>"
        )
    return "".join(layers)


def _figure(
    block: FigureBlock, brand: Brand, modes: Sequence[str], width: float, number: int, live: list[str], caption: str
) -> str:
    """A figure drawn `width` points wide in each of the brand's modes, inline, its ids its own, under `caption` (a
    `<figcaption>`, or nothing). The scripts its drawings ask the page to run go into `live`.

    Returns:
        The figure, as markup.
    """
    drawings, data = "", ""
    for mode in modes:
        drawing = block.source.draw(brand, mode, "page", width, None)
        live.extend(drawing.scripts)
        svg = inline_svg(drawing.svg, f"f{number}-{mode}-", {"class": "drawing"})
        drawings += f'<div class="for-{mode}">{svg}</div>'
        data = "" if drawing.data is None else data_table(drawing.data, downloads=True)  # the same in every mode: once
    return f'<figure class="figure">{drawings}{data}{caption}</figure>'


def _image(block: Image, brand: Brand, mode: str, width: float, number: int, live: list[str], caption: str) -> str:
    """An image inside the page, with the text that stands in for it, under `caption` (a `<figcaption>`, or nothing).
    With markers it is one SVG `width` points wide, the markers in the page's own colours (both modes), and their
    tooltips' script goes into `live`.

    Returns:
        The figure, as markup.
    """
    if block.markers:
        drawing = markers.draw(block, brand, mode, "page", width, live=True)
        live.extend(drawing.scripts)
        svg = inline_svg(drawing.svg, f"f{number}-", {"class": "drawing", "role": "img", "aria-label": block.alt})
        return f'<figure class="image">{svg}{caption}</figure>'
    data = block.path.read_bytes()
    if block.path.suffix.lower() == ".svg":
        data = standalone_svg(data, brand).encode()  # an <img> cannot reach the page's @font-face
    source = data_uri(MEDIA_TYPES[block.path.suffix.lower()], data)
    return f'<figure class="image"><img src="{source}" alt="{_escape(block.alt)}">{caption}</figure>'


def _escape(text: str) -> str:
    return html.escape(text, quote=True)
