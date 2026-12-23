"""A brand's fonts as a web page carries them: `@font-face` rules whose files are cut down to the characters the page
can show (`engine.web_font`: WOFF2, the same bytes for the same page), and the check that no character it shows lost
its glyph.

A page's characters are every character of its markup but its scripts' (`characters`): its text, the text a live
diagram shows later (other levels, notes, the breadcrumb: SVG in the page; tooltips: attributes), a chart's data, and
`ALWAYS`, what a script may write at run time. A drawing on its own names the weights and styles it sets text in
(`drawn_faces`); only the files a browser would pick for those travel. A page keeps every file of the families it
names: which weight its rules give an element is the browser's to work out, and a missing one would be faked.

Dependency direction: the style layer, under `drawing`, above `brand`. It imports `brand` and `engine`.
"""

import base64
import html
import re
from collections.abc import Collection, Iterable, Mapping
from html.parser import HTMLParser
from pathlib import Path
from typing import Literal

from . import engine
from .brand import Brand
from .errors import InvalidError, unknown
from .problems import UNCOVERED, Problem

__all__ = [
    "ALWAYS",
    "FONTS",
    "Fonts",
    "characters",
    "check_fonts",
    "drawn_faces",
    "fallbacks",
    "font_faces",
    "generic",
    "missing_glyphs",
    "quoted",
    "uncovered_in",
]

Fonts = Literal["embedded", "host"]
FONTS: tuple[Fonts, ...] = ("embedded", "host")
"""Where a page's or a fragment's fonts come from: inside it, as `@font-face` rules (`embedded`); or the host's own
rules, the text naming only the family, then its generic one (`host`)."""

ALWAYS = frozenset(map(chr, range(0x20, 0x7F))) | frozenset(
    map(chr, (0xA0, 0xB5, 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026, 0x2212))
)
"""What a page's scripts may write that its markup does not hold: printable ASCII (a slide's number, a chart's labels
redrawn), the no-break space, d3-format's SI prefix micro (U+00B5) and minus sign (U+2212), the dashes, curly quotes
and ellipsis (Unicode 15, General Punctuation) a formatted value or a cut label uses."""
SCRIPT = re.compile(r"<script\b[^>]*>.*?</script\b[^>]*>", re.IGNORECASE | re.DOTALL)
"""A script element and its text (HTML: it runs to the first `</script` and the `>` after it, whatever stands between),
which no reader sees."""
ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")
"""A `\\uXXXX` escape in JSON a drawing carries (a chart's data)."""
WEIGHT = re.compile(r"""font-weight\s*(?:=\s*["']|:\s*)([\w-]+)""")
"""A weight set by attribute or declaration."""
ITALIC = re.compile(r"""font-style\s*(?:=\s*["']|:\s*)(italic|oblique)""")
"""An italic set by attribute or declaration."""
KEYWORDS = {"normal": 400, "bold": 700}
"""The weights CSS names by keyword (CSS Fonts 4, `font-weight`)."""
FACE = re.compile(r"@font-face\s*\{[^}]*?url\(data:font/[\w+-]+;base64,([A-Za-z0-9+/=]+)\)[^}]*\}", re.IGNORECASE)
"""An `@font-face` rule whose file travels inside, and that file in base64."""
GENERICS = frozenset({"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui"})
"""The generic families a browser always has (CSS Fonts 4, the common ones)."""
DECLARATIONS = re.compile(
    r"(?P<face>@font-face\s*\{[^}]*\}|<script\b[^>]*>.*?</script\b[^>]*>)"
    r"""|font-family=(?P<quote>["'])(?P<attribute>.*?)(?P=quote)"""
    r"|font-family\s*:(?P<declared>[^;}\"<]*(?:\"[^\"]*\"[^;}\"<]*)*)",
    re.IGNORECASE | re.DOTALL,
)
"""An `@font-face` rule or a script (left as they are), a `font-family` attribute, or a `font-family` declaration and
its value."""
UNSEEN = frozenset({"script", "style", "title", "desc", "metadata"})
"""Elements whose text no reader sees drawn in the page's fonts."""


def characters(markup: str) -> str:
    """The characters the page or drawing `markup` can show: every character of it but its scripts', with character
    references and `\\uXXXX` escapes read, and `ALWAYS`.

    Returns:
        Them, each once, in code point order.
    """
    text = html.unescape(SCRIPT.sub("", markup))
    found = set(ESCAPE.sub(lambda escape: chr(int(escape[1], 16)), text)) | ALWAYS
    return "".join(sorted(found))


def drawn_faces(markup: str) -> set[tuple[int, bool]]:
    """The faces the drawing `markup` sets text in, as (weight, italic): the weights its `font-weight` attributes and
    declarations name, regular among them (what text with none is set in), and italic when a `font-style` asks for it.
    A relative weight (`bolder`, `lighter`) gives every weight.

    Returns:
        The faces.
    """
    weights = {400}
    for value in WEIGHT.findall(markup):
        if value.isdigit():
            weights.add(int(value))
        elif value in KEYWORDS:
            weights.add(KEYWORDS[value])
        else:
            weights |= set(range(100, 1000, 100))
    styles = (False, True) if ITALIC.search(markup) else (False,)
    return {(weight, italic) for weight in weights for italic in styles}


RADICAL = "\u221a"
"""The square root sign: a `<msqrt>` draws it, and the markup does not hold it, so a math font cut down to the page's
characters keeps it (and, with it, the taller forms its MATH table gives it)."""


def font_faces(
    brand: Brand, markup: str, families: Collection[str], faces: Collection[tuple[int, bool]] | None = None
) -> Iterable[str]:
    """One `@font-face` rule per font file of the brand's `families`, each file once, cut down to the `characters` of
    `markup` as WOFF2, with the weights and the style it holds; with `faces` (`drawn_faces`), only the files a browser
    picks for those.

    Yields:
        Each rule, as CSS.
    """
    files = dict.fromkeys(
        (path, brand.font(role).family)
        for role in ("heading", "body", "mono", "math")
        for path in brand.font(role).files
        if brand.font(role).family in families
    )
    infos = {path: engine.font_info(path) for path, _ in files}
    kept = set(files) if faces is None else _picked(infos, files, faces)
    text = characters(markup) + (RADICAL if "<math" in markup else "")
    for path, family in files:
        if (path, family) not in kept:
            continue
        info = infos[path]
        source = base64.b64encode(engine.web_font(path, text)).decode("ascii")
        yield (
            f'@font-face {{ font-family: {quoted(family)}; src: url(data:font/woff2;base64,{source}) format("woff2"); '
            f"font-weight: {min(info.weights)} {max(info.weights)}; "
            f"font-style: {'italic' if info.italic else 'normal'}; font-display: block; }}"
        )


def check_fonts(fonts: str) -> None:
    """Refuse `fonts` unless it is one of `FONTS`.

    Raises:
        InvalidError: it is not.
    """
    if fonts not in FONTS:
        raise InvalidError(unknown("fonts", fonts, FONTS))


def missing_glyphs(page: str) -> str:
    """The characters the page `page` shows (its text, and its tooltips) that none of the fonts it carries draws, when
    it carries any: each shows in the reader's fallback font.

    Returns:
        Them, each once, in code point order; empty when every one is drawn, or the page carries no font.
    """
    files = [base64.b64decode(source) for source in FACE.findall(page)]
    if not files:
        return ""
    drawn = set().union(*(engine.font_characters(file) for file in files))
    shown = _Shown(page).characters
    return "".join(sorted(char for char in shown if char not in drawn and not char.isspace() and char.isprintable()))


def uncovered_in(page: str, where: str, brand: Brand | None = None) -> list[Problem]:
    """What a saved page `page` (named `where`) says of the characters its fonts do not draw (`missing_glyphs`): one
    problem naming them, or none. `tabard check` and each writer of a page say it alike. A writer gives its `brand`:
    a character none of the brand's fonts draws is the layout's problem already (`pages`), so only what the brand
    draws and the page does not carry is said here (a PDF falls back to the brand's other fonts, a page does not).

    Returns:
        The problems, at most one.
    """
    missing = missing_glyphs(page)
    if brand is not None:
        missing = "".join(
            char
            for char, lack in zip(missing, engine.uncovered(list(missing), brand.font_files), strict=True)
            if not lack
        )
    return [Problem(UNCOVERED, where, missing)] if missing else []


def _picked(
    infos: Mapping[Path, engine.FontInfo], files: Iterable[tuple[Path, str]], faces: Collection[tuple[int, bool]]
) -> set[tuple[Path, str]]:
    """The files of each family a browser picks for each of `faces` (CSS Fonts 4, "Font matching": the italic files
    when italic is asked and there are any, else the upright ones; then the file holding the weight, else the nearest
    one in the order CSS tries them).

    Returns:
        The (file, family) pairs picked.
    """
    kept: set[tuple[Path, str]] = set()
    by_family: dict[str, list[tuple[Path, str]]] = {}
    for path, family in files:
        by_family.setdefault(family, []).append((path, family))
    for own in by_family.values():
        for weight, italic in faces:
            styled = [key for key in own if infos[key[0]].italic == italic] or own
            nearest = sorted(styled, key=lambda key: _distance(weight, infos[key[0]].weights))
            kept.add(nearest[0])
    return kept


def _distance(weight: int, held: Collection[int]) -> tuple[int, int]:
    """How far a file holding the weights `held` is from `weight` in the order CSS Fonts 4 tries them: 0 when it holds
    it; for 400 to 500, the weights up to 500 first, then lighter, then heavier; below 400, lighter first; above 500,
    heavier first.

    Returns:
        A key that sorts the nearer file first.
    """
    low, high = min(held), max(held)
    if low <= weight <= high:
        return (0, 0)
    if 400 <= weight <= 500:
        if weight < low <= 500:
            return (1, low - weight)
        return (2, weight - high) if high < weight else (3, low - weight)
    if weight < 400:
        return (1, weight - high) if high < weight else (2, low - weight)
    return (1, low - weight) if low > weight else (2, weight - high)


def generic(brand: Brand, family: str) -> str:
    """The generic family (CSS Fonts 4) a reader's browser stands in with for the brand's `family`: `monospace` for
    the mono role's own family, else `sans-serif`.

    Returns:
        Its name.
    """
    mono = brand.font("mono").family
    return (
        "monospace"
        if family == mono and mono not in (brand.font("body").family, brand.font("heading").family)
        else "sans-serif"
    )


def fallbacks(markup: str, brand: Brand) -> str:
    """`markup` with a generic family (`generic`) after each `font-family` (an attribute or a declaration, not an
    `@font-face`'s) that names one of the brand's families and ends with none: so text whose font is missing (a
    download, a host that serves no font) is drawn in the same kind of type, not the browser's serif.

    Returns:
        The markup.
    """
    families = {brand.font(role).family for role in ("heading", "body", "mono")}

    def extended(value: str) -> str:
        names = [name.strip().strip("'\"") for name in html.unescape(value).split(",")]
        if names[-1] in GENERICS:
            return value
        named = next((name for name in names if name in families), None)
        return value if named is None else f"{value.rstrip()}, {generic(brand, named)}"

    def replaced(found: re.Match[str]) -> str:
        if found["face"] is not None:
            return found[0]
        if found["attribute"] is not None:
            return f"font-family={found['quote']}{extended(found['attribute'])}{found['quote']}"
        return f"font-family:{extended(found['declared'])}"

    return DECLARATIONS.sub(replaced, markup)


def quoted(name: str) -> str:
    """`name` (a font's family, as its file names it) as a CSS string: a quote, a backslash, a `<` and a control
    character written as escapes (CSS Syntax 4.3.7), so no name can end its string or the stylesheet (HTML: a style's
    text runs to the first `</style`).

    Returns:
        The string, quoted.
    """
    return '"' + "".join(f"\\{ord(char):x} " if char in '"\\<' or char < " " else char for char in name) + '"'


class _Shown(HTMLParser):
    """The characters of a page a reader sees: its text (not that of `UNSEEN`) and its tooltips (`data-tooltip`)."""

    def __init__(self, page: str) -> None:
        super().__init__()
        self.characters: set[str] = set()
        self.unseen = 0
        self.feed(page)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.unseen += tag in UNSEEN
        self.characters.update(dict(attrs).get("data-tooltip") or "")

    def handle_endtag(self, tag: str) -> None:
        self.unseen -= tag in UNSEEN

    def handle_data(self, data: str) -> None:
        if not self.unseen:
            self.characters.update(data)
