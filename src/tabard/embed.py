"""A figure as one piece of HTML for another site's page: its drawing in each of the brand's modes, inline, its fonts,
the few rules that show it, and the scripts that bring it to life; nothing loaded from anywhere.

Dependency direction: the assemble layer, beside `report`. It imports `outputs.html` (inline SVG, scripts, the
table), `webfonts` (the fonts), `blocks` (its units), `brand`, `drawing`, `errors` and `problems`.
"""

import base64
import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from .blocks import POINTS_PER_MM
from .brand import Brand
from .drawing import Figure
from .errors import InvalidError, unknown
from .outputs.html import data_table, inline_svg, named_families, scripts
from .problems import Problem
from .webfonts import Fonts, check_fonts, drawn_faces, fallbacks, font_faces, generic

__all__ = ["Embed", "embed"]

View = Literal["readable", "fit"]
VIEWS: tuple[View, ...] = ("readable", "fit")
"""How a live diagram first shows each level: whole where its text stays readable, else zoomed in to where it does
(`readable`); or always whole (`fit`)."""
Mode = Literal["light", "dark", "auto"]
MODES: tuple[Mode, ...] = ("light", "dark", "auto")
"""Which drawing a fragment without a theme shows: always the light one, always the dark one, or the one the reader's
system prefers (`auto`)."""
NONCE = re.compile(r"[A-Za-z0-9+/=_-]+")
"""What a nonce may hold: base64 or base64url (Content Security Policy 3, `nonce-source`)."""
SELECTOR = re.compile(r"[^{}<>;\\]+")
"""What a theme selector may hold: anything but what would end the rule or the style element it goes into."""
ELEMENT = re.compile(r"<(script|style)\b[^>]*>(.*?)</\1>", re.DOTALL)
"""An inline script or style element of the fragment and its text, the text a CSP hash is taken over."""


@dataclass(frozen=True)
class Embed:
    """A figure as HTML to put inline in another site's page, as it is (a hash covers each script's and style's text
    to the character): `Path("containers.html").write_text(part.html, encoding="utf-8")`."""

    html: str
    """The fragment: a `<div class="tabard-embed">` holding the drawing in each mode, its style and its scripts."""
    problems: tuple[Problem, ...]
    """What is wrong with the drawing at that width, in every mode: none when it reads well."""
    csp: Mapping[str, str]  # noqa: V107  (public: the host reads it)
    """The sources a host's Content Security Policy adds for the fragment, by directive: `script-src` and
    `style-src`, each the `'sha256-...'` of the fragment's elements (or its `'nonce-...'`), `font-src` (when its fonts
    travel inside) and `img-src` `data:` (a PNG download is drawn from a `data:` picture), and with the host's fonts
    `connect-src 'self'` (a download fetches the host's font files, to carry them inside)."""


def embed(
    figure: Figure,
    *,
    width: float,
    brand: Brand | Path | str | None = None,
    theme: str | None = None,
    view: View = "fit",
    nonce: str | None = None,
    fonts: Fonts = "embedded",
    mode: Mode = "light",
) -> Embed:
    """`figure` (a `Diagram`, a chart) as live HTML to put inline in another site's page, drawn `width` points wide (the
    column it sits in) with a page's type sizes, in each of the brand's modes. Each mode's frame (the drawing and its
    bands of text) is on that mode's page ground, padded by the brand's `pad` space, its text in the brand's body
    family, so it reads on any host.

    >>> g = Diagram("How a library book comes back")
    >>> g.link(g.add("Return box", icon="inbox"), g.add("Sorting"))
    >>> part = embed(g, width=540, theme='[data-theme="dark"]')
    >>> part.problems
    ()

    A live chart's Vega also needs `'unsafe-eval'` in the host's `script-src`, which `csp` leaves out.

    `brand` is a `Brand`, a kit folder or a kit's name, and without one the brand `Brand.load()` finds. The drawing
    shows in `mode`: `light` (whatever the reader's system prefers: a light host page stays readable), `dark`, or
    `auto` (the dark drawing when the reader's system prefers dark). With `theme`, a CSS selector the host's dark mode
    puts on an element around the fragment (Starlight: `'[data-theme="dark"]'`), the host decides instead. `view` is
    how a diagram first shows each level: `fit` (whole, an overview first) or `readable` (whole where its text stays at
    the brand's minimum next to the page's text, else zoomed in to where it does). `nonce` is put on the fragment's
    script and style elements, for a host that sends a new one with each page.

    `fonts` is where the text's fonts come from: `embedded` (the brand's font files inside the fragment, as `data:`)
    or `host` (no `@font-face`: the text names the brand's family and the host's own rules draw it, and `csp` has no
    `font-src`). The drawing is laid out with the kit's files, so a host must serve the same family name with every
    weight and style the drawing uses; else the browser draws another font, and labels measured for the kit's can run
    out of their boxes. A download fetches the host's files of the drawing's family from its own origin (`csp`:
    `connect-src 'self'`) and carries them inside; where it cannot, its text is in the generic family after the
    brand's (`sans-serif`).

    Returns:
        The fragment, its problems and the sources a host's policy adds for it.

    Raises:
        InvalidError: `width` is not above the frame's padding on both sides, `view`, `fonts` or `mode` is not one
            of those, `mode` is given with `theme`, `theme` holds `{ } < > ; \\` or is blank, or `nonce` is not
            base64.
        BrandError: the brand does not load.
    """
    if view not in VIEWS:
        raise InvalidError(unknown("view", view, VIEWS))
    check_fonts(fonts)
    if mode not in MODES:
        raise InvalidError(unknown("mode", mode, MODES))
    if theme is not None and mode != "light":
        raise InvalidError(f"mode {mode!r} with a theme: the host's theme decides the mode; leave mode out")
    if theme is not None and not SELECTOR.fullmatch(theme.strip()):
        raise InvalidError(f"theme {theme!r} is not a CSS selector; give one such as '[data-theme=\"dark\"]'")
    if nonce is not None and not NONCE.fullmatch(nonce):
        raise InvalidError(f"nonce {nonce!r} is not base64; give the one the host's policy names")
    kit = Brand.load(brand)
    pad = kit.space("pad", "page") * POINTS_PER_MM  # the frame's padding, as inside a note or a card
    if not width > 2 * pad:
        raise InvalidError(f"width must be above the frame's padding, {2 * pad:.1f} points, not {width!r}")
    drawings: list[str] = []
    live: list[str] = []
    problems: list[Problem] = []
    data = ""
    switching = theme is not None or mode == "auto"
    modes = kit.modes if switching else (mode,)
    for each in modes:
        drawing = figure.draw(kit, each, "page", width - 2 * pad, None)
        live.extend(drawing.scripts)
        problems.extend(problem for problem in drawing.problems if problem not in problems)
        prefix = f"e{hashlib.sha256(drawing.svg.encode()).hexdigest()[:8]}-{each}-"  # two fragments on a page: own ids
        shown = {"class": "drawing"} | ({"data-view": "readable"} if view == "readable" else {})
        drawings.append(f'<div data-mode="{each}">{inline_svg(drawing.svg, prefix, shown)}</div>')
        data = "" if drawing.data is None else data_table(drawing.data, downloads=True)  # the same in every mode: once
    text = fallbacks("".join(drawings), kit)
    family = kit.font("body").family
    rules = [
        *(font_faces(kit, text + data, named_families(text), drawn_faces(text)) if fonts == "embedded" else ()),
        ".tabard-embed .drawing { display: block; width: 100%; height: auto; }",
        ".tabard-embed .chart-data:not(:focus-within) { position: absolute; width: 1px; height: 1px; overflow: hidden;"
        " clip-path: inset(50%); white-space: nowrap; }",
        # the table's named region scrolls, never the table: a host's own rule may make tables scroll (Starlight's)
        ".tabard-embed .chart-data { overflow-x: auto; } .tabard-embed .chart-data table { overflow: visible; }",
        # the frame's text in the kit's family, never the host's
        f'.tabard-embed {{ font-family: "{family}", {generic(kit, family)}; }}',
        # each mode's frame on its own page ground, padded, so its bands' text reads on any host
        *(
            f'.tabard-embed [data-mode="{each}"] {{ background: {kit.color("background", each)}; '
            f"color: {kit.color('text', each)}; padding: {pad:g}pt; }}"
            for each in modes
        ),
    ]
    if len(modes) > 1:
        dark = (
            '.tabard-embed [data-mode="light"] { display: none; } .tabard-embed [data-mode="dark"] { display: block; }'
        )
        rules.append('.tabard-embed [data-mode="dark"] { display: none; }')
        if theme is None:
            rules.append(f"@media (prefers-color-scheme: dark) {{ {dark} }}")
        else:
            rules.append(dark.replace(".tabard-embed", f":is({theme.strip()}) .tabard-embed"))
    opening = "<style>" if nonce is None else f'<style nonce="{nonce}">'
    style = f"{opening}{chr(10).join(rules)}</style>"
    html = f'<div class="tabard-embed">{style}{text}{data}{scripts(live, nonce=nonce or "")}</div>'
    found: dict[str, list[str]] = {"script": [], "style": []}
    for kind, body in ELEMENT.findall(html):
        found[kind].append(f"'sha256-{base64.b64encode(hashlib.sha256(body.encode()).digest()).decode('ascii')}'")
    sources = {f"{kind}-src": " ".join(dict.fromkeys(hashes)) for kind, hashes in found.items()}
    if nonce is not None:
        sources = dict.fromkeys(sources, f"'nonce-{nonce}'")
    # the fonts inside, or the host's own fetched by a download (which carries them inside, as data:)
    sources |= {"font-src": "data:"} if fonts == "embedded" else {"connect-src": "'self'"}
    return Embed(html, tuple(problems), MappingProxyType({**sources, "img-src": "data:"}))
