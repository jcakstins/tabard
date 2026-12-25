"""The only door to the native and JavaScript engines: Typst (typesetting, exports, queries, measuring text), Markdown,
font files, SVG pictures, ELK (graph layout), Vega (charts) and Mermaid.

Internal: no name here is in tabard's public `__all__`, and no other module imports `tabard._native` or runs
JavaScript. An engine failure arrives as a `TabardError`: `TypesetError` (Typst's diagnostics), `FontError` (names the
file), `MarkdownError` (names the construct), `InvalidError` (an SVG that cannot be drawn; a layout or a chart that
fills V8's memory; a Mermaid diagram Mermaid refuses), `ExtraError` (a layout, a chart or a Mermaid diagram without
what the extras `charts`, `diagrams` and `mermaid` install).

    font_info(path)                       -> FontInfo(family, weights, default_weight, italic, axes, legacy_family,
                                             bold, ascender, descender, units_per_em, math)
    installed(family, folders)            -> (path, ...): the installed font files holding the family
    parse_markdown(text)                  -> (MdNode, ...)
    inline_maths(text)                    -> ((is_maths, text), ...)
    picture(svg, fonts, ppi)              -> Picture: .svg (its text as outlines), .png (drawn from it)
    ink(svg)                              -> (left, top, right, bottom): where the SVG's ink is, as shares of its size
    svg_texts(svg, fonts)                 -> SvgTexts: each text the SVG draws, its families, sizes and extent
    gif(frames, delays_ms, fonts, ppi)    -> an animated GIF of SVG frames, looping
    typeset(entry, files, fonts)          -> Typeset: .pages, .warnings, .pdf(), .png(ppi), .svg(), .query(expr)
    measure([(text, family, size_pt, weight), ...], fonts) -> [(width_pt, height_pt), ...]
    uncovered([text, ...], fonts)         -> [the characters of each no font draws, ...]
    check_math(source)                    -> None, or a `MathError` naming what is not an equation
    equations([(source, display), ...], font, size, ink, fonts, pad=) -> [an SVG each]
    mathml([(source, display), ...], fonts) -> Mathml: .style, .equations (a `<math>` element each)
    citation_styles()                     -> the bundled CSL style names
    bibliography_keys(bib)                -> the keys of a BibLaTeX text, in order
    cite(bib, style, groups, xml=False)   -> Cited: .citations (pieces each), .references (key, label, body)
    web_font(path, text)                  -> the face cut down to the glyphs of text, as WOFF2 bytes
    font_characters(data)                 -> the characters a font (OpenType or WOFF2 bytes) maps to a glyph
    has_v8()                              -> whether V8 is installed: layouts and charts need it
    layout_graph(graph)                   -> the graph with positions and routes
    render_chart(spec, fonts)             -> Rendered: .svg, .warnings, .reach (a Vega-Lite chart, its text Typst-wide)
    chart_scripts()                       -> the JavaScript a page runs to draw the same charts live
    render_mermaid(source, config, fonts, icons, boxed) -> Mermaid: .svg, .kind, .smallest, .words, .marks (Mermaid
                                             itself, its text widths from Typst)
"""

import atexit
import functools
import gzip
import hashlib
import json
import lzma
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

from ._native import _core
from .errors import ExtraError, InvalidError, missing

if TYPE_CHECKING:
    from py_mini_racer import MiniRacer

__all__ = [
    "Cited",
    "FontInfo",
    "Mathml",
    "MdNode",
    "Picture",
    "Piece",
    "Rendered",
    "SvgSpan",
    "SvgText",
    "SvgTexts",
    "Typeset",
    "bibliography_keys",
    "chart_scripts",
    "check_math",
    "citation_styles",
    "cite",
    "equations",
    "font_characters",
    "font_info",
    "gif",
    "has_v8",
    "ink",
    "inline_maths",
    "installed",
    "layout_graph",
    "mathml",
    "measure",
    "parse_markdown",
    "picture",
    "render_chart",
    "svg_texts",
    "typeset",
    "uncovered",
    "web_font",
]


@dataclass(frozen=True)
class FontInfo:
    """What a font file holds, as Typst reads it.

    `family` is the name Typst selects it by; `weights` its one weight, or each hundred (100 to 900) a variable font's
    `wght` axis reaches; `default_weight` the weight drawn when none is asked for (a variable font's default instance,
    which Typst also draws for regular-weight text in an SVG image); `italic` is true for an italic or oblique face;
    `axes` are its variation axis tags; `legacy_family` is the family Office selects the face by (name ID 1, which names
    a weight beyond regular and bold apart: "Figtree SemiBold"), and `bold` whether the face is that family's bold;
    `ascender` and `descender` how far a line reaches above and (negative) below its baseline (`hhea`: the box a
    browser gives a line of text), in font units, `units_per_em` of them in an em; `math` whether it has an OpenType
    MATH table, which equations are set in.
    """

    family: str
    weights: tuple[int, ...]
    default_weight: int
    italic: bool
    axes: tuple[str, ...]
    legacy_family: str
    bold: bool
    ascender: int
    descender: int
    units_per_em: int
    math: bool


def font_info(path: Path) -> FontInfo:
    """The facts of the font file at `path` (a collection: its first face); a `FontError` names one that is not."""
    family, weights, default_weight, italic, axes, legacy_family, bold, ascender, descender, em, math = _core.font_info(
        path
    )
    return FontInfo(
        family, tuple(weights), default_weight, italic, tuple(axes), legacy_family, bold, ascender, descender, em, math
    )


def installed(family: str, folders: Sequence[Path]) -> tuple[Path, ...]:
    """The installed font files holding a face of `family` (any case), sorted: in `folders` and their subfolders when
    it names any, else in the system's font folders. Only their name tables are read.

    Returns:
        The files; none when no installed font is of that family.
    """
    return tuple(_core.installed(family, list(folders)))


@dataclass(frozen=True)
class Picture:
    """An SVG drawn for a file that carries no fonts: `svg` with every text as outlines, and `png` drawn from it."""

    svg: str
    png: bytes = field(repr=False)


def ink(svg: str) -> tuple[float, float, float, float]:
    """Where the ink of `svg` is, as shares (0 to 1) of its width and height: (left, top, right, bottom) of everything
    it fills. An `InvalidError` says why an SVG cannot be read.

    Returns:
        The box.
    """
    left, top, right, bottom = _core.ink(svg)
    return left, top, right, bottom


@dataclass(frozen=True)
class SvgSpan:
    """A run of one look in a text of an SVG."""

    families: tuple[str, ...]
    """The `font-family` list, each name as written (a generic family by its CSS name)."""
    size: float
    """The size it is drawn at, in the units of the SVG's size: its font size scaled by every transform above it and
    by the view box."""


@dataclass(frozen=True)
class SvgText:
    """A text of an SVG as it is drawn."""

    text: str
    spans: tuple[SvgSpan, ...]
    left: float
    """Where its ink starts, from the left of the SVG's size."""
    right: float
    """Where its ink ends."""


@dataclass(frozen=True)
class SvgTexts:
    """The texts of an SVG as it is drawn."""

    width: float
    """The SVG's width, in the units the texts' sizes and extents are in."""
    texts: tuple[SvgText, ...]


def svg_texts(svg: str, fonts: Sequence[Path]) -> SvgTexts:
    """The texts `svg` draws, with the size, the font family and the place of each as the SVG's CSS and transforms give
    them (an attribute, a `style` attribute, a `<style>` rule, inherited from a group; 12 user units where nothing
    sets a size), laid out in `fonts` only (a family not among them falls back to the first). An `InvalidError` says
    why an SVG cannot be read; a `FontError` names a font file that cannot be read.

    Returns:
        The SVG's width and its texts.
    """
    width, texts = _core.svg_texts(svg, list(fonts))
    return SvgTexts(
        width,
        tuple(
            SvgText(text, tuple(SvgSpan(tuple(families), size) for families, size in spans), left, right)
            for text, spans, left, right in texts
        ),
    )


def picture(svg: str, fonts: Sequence[Path], ppi: float) -> Picture:
    """`svg` with its text set in `fonts` only (a family not among them falls back to the first) and turned to
    outlines, and drawn as a PNG at `ppi` pixels per inch of its own size (above 0, at most 1200); nothing outside `svg`
    is read. An `InvalidError` says why an SVG cannot be drawn; a `FontError` names a font file that cannot be read.

    Returns:
        The picture.
    """
    outlined, png = _core.picture(svg, list(fonts), ppi)
    return Picture(outlined, png)


def gif(frames: Sequence[str], delays_ms: Sequence[int], fonts: Sequence[Path], ppi: float) -> bytes:
    """`frames` (SVG documents of one size, each painting its whole area) as an animated GIF that loops: each drawn as
    `picture` draws it, at `ppi`, and held `delays_ms` (one a frame, at most 655350, to the hundredth of a second); the
    first whole, each next only the rectangle that changed. The same frames give the same bytes. An `InvalidError` says
    why frames cannot be drawn or made a GIF; a `FontError` names a font file that cannot be read.

    Returns:
        The GIF.
    """
    return _core.gif(list(frames), list(delays_ms), list(fonts), ppi)


def preview(pdf: bytes, ppi: float) -> list[bytes]:
    """Each page of the PDF `pdf` (any program's) drawn as a PNG at `ppi` pixels per inch (above 0, at most 1200), on
    white, in order. An `InvalidError` says why it cannot be read or drawn.

    Returns:
        The PNGs.
    """
    return _core.preview(pdf, ppi)


@dataclass(frozen=True)
class MdNode:
    """One node of parsed Markdown.

    Kinds, with their `attrs`: `paragraph`, `heading` (`level`; `id` when written `{#id}`), `list` (`ordered`; `start`,
    the number of its first item, when ordered), `item`, `strong`, `emphasis`, `code`, `math` (Typst math source),
    `code_block` (`lang` when the fence names one), `link` (`url`), `text`, `line_break`, `quote`, `rule`. `text` holds
    the literal text of `text`, `code`, `math` and `code_block`; containers have `children`.
    """

    kind: str
    text: str
    attrs: Mapping[str, str | int | bool]
    children: tuple["MdNode", ...]


def parse_markdown(text: str) -> tuple[MdNode, ...]:
    """The blocks of the Markdown `text`. Everything that is not Markdown syntax is literal text, raw HTML, Typst
    syntax and braces ending a heading other than exactly `{#id}` included; a Markdown image is a `MarkdownError`
    naming it.

    Returns:
        The block nodes, in order.
    """
    return tuple(_tree(node) for node in _core.parse_markdown(text))


def inline_maths(text: str) -> tuple[tuple[bool, str], ...]:
    """The parts of the line of text `text`: each inline `$..$` (its Typst math source, checked) and the text between,
    as written (no other Markdown is read; a price such as `$5 and $10` stays text).

    Returns:
        Each part as (is maths, text), in order.

    Raises:
        MathError: a `$..$` that is not maths tabard draws.
        MarkdownError: a display equation `$$..$$`.
    """
    return tuple(_core.inline_maths(text))


def _tree(node: tuple[str, str, dict[str, str | int | bool], list[Any]]) -> MdNode:
    kind, text, attrs, children = node
    return MdNode(kind, text, MappingProxyType(attrs), tuple(_tree(child) for child in children))


def check_math(source: str) -> None:
    """Check that `source` is an equation in Typst math syntax that tabard draws.

    Raises:
        MathError: it holds `#` (code), is not maths, uses a name Typst math does not define, or is too large.
    """
    _core.check_math(source)


def equations(
    items: Sequence[tuple[str, bool]],
    font: str,
    size: float,
    ink: str,
    fonts: Sequence[Path],
    *,
    pad: tuple[float, float] = (0.0, 0.0),
) -> list[str]:
    """Each `(source, display)` equation drawn by Typst as an SVG, as large as it is: `display` for one set on its own
    line, in the family `font` (among `fonts`, one with a MATH table) at `size` points, in the colour `ink`
    (`#rrggbb`); an inline one with `pad` (across, down) ems of room round it, which a picture set in text needs to
    keep a subscript or an accent.

    Returns:
        One SVG document per item.
    """
    return _core.equations(list(items), font, size, ink, pad, list(fonts))


@dataclass(frozen=True)
class Mathml:
    """Equations as MathML: `style` is the CSS Typst gives it, once for the page; `equations` one `<math>` each, None
    for an equation Typst cannot export as MathML (an overline, an underline, a cancelled term, a skewed fraction: it
    leaves them out), which `equations` draws instead."""

    style: str
    equations: tuple[str | None, ...]


def mathml(items: Sequence[tuple[str, bool]], fonts: Sequence[Path]) -> Mathml:
    """Each `(source, display)` equation as MathML, drawn by Typst's HTML target.

    Returns:
        The equations in order, with their style sheet.
    """
    style, equations_ = _core.mathml(list(items), list(fonts))
    return Mathml(style, tuple(equations_))


@dataclass(frozen=True)
class Piece:
    """A run of citation text: `script` is `""`, `"super"` or `"sub"`; `link` the URL of a link."""

    text: str
    strong: bool
    emphasis: bool
    small_caps: bool
    script: str
    link: str | None


@dataclass(frozen=True)
class Cited:
    """Citations as they read in the text, in the order given, and the references of what they cite as `(key, label,
    body)` in the style's order (`label` is what precedes an entry apart from it, `[1]`; empty when none)."""

    citations: tuple[tuple[Piece, ...], ...]
    references: tuple[tuple[str, tuple[Piece, ...], tuple[Piece, ...]], ...]


def citation_styles() -> tuple[str, ...]:
    """The names of the bundled CSL styles, sorted."""
    return tuple(_core.citation_styles())


def bibliography_keys(bibliography: str) -> tuple[str, ...]:
    """The keys of the entries of the BibLaTeX text `bibliography`, in order.

    Returns:
        The keys.

    Raises:
        CitationError: the text is not BibLaTeX or is too large.
    """
    return tuple(_core.bibliography_keys(bibliography))


def cite(
    bibliography: str,
    style: str,
    groups: Sequence[Sequence[tuple[str, str | None]]],
    *,
    xml: bool = False,
    numbers: str = "style",
) -> Cited:
    """`groups` (each a citation: the `(key, locator)` of what it cites) set in the CSL style `style` (a bundled name,
    or with `xml` the text of a `.csl` file, a dependent one resolving to its bundled parent), with the bibliography of
    what they cite, over the BibLaTeX text `bibliography`. `numbers` (`style`, `superscript` or `brackets`) sets the
    in-text numbers of a numbered style. A `CitationError` names a key, a style or a text that is not valid or is
    too large.

    Returns:
        The citations and the references.
    """
    citations, references = _core.cite(bibliography, style, xml, numbers, [list(group) for group in groups])
    return Cited(
        tuple(tuple(Piece(*piece) for piece in citation) for citation in citations),
        tuple(
            (key, tuple(Piece(*piece) for piece in label), tuple(Piece(*piece) for piece in body))
            for key, label, body in references
        ),
    )


@dataclass(frozen=True)
class Typeset:
    """One compiled document: its page count, every warning Typst gave, and its exports."""

    pages: int
    warnings: tuple[str, ...]
    _document: _core.Document = field(repr=False)

    def pdf(self) -> bytes:
        """The document as a tagged PDF without a creation date: the same document gives the same bytes."""
        return self._document.pdf()

    def png(self, ppi: float) -> list[bytes]:
        """Each page as a PNG image at `ppi` pixels per inch (above 0, at most 1200)."""
        return self._document.png(ppi)

    def svg(self) -> list[bytes]:
        """Each page as an SVG document."""
        return [page.encode() for page in self._document.svg()]

    def query(self, expr: str) -> object:
        """Evaluate the Typst code expression `expr` against the laid-out document: for example
        `query(<mark>).map(m => m.location().page())`.

        Returns:
            Its value, decoded from JSON.
        """
        return json.loads(self._document.query(expr))


def typeset(entry: str, files: Mapping[str, bytes], fonts: Sequence[Path]) -> Typeset:
    """Compile the Typst file `entry` of `files` (virtual path: content) with the fonts in the files `fonts` only: no
    system or built-in font, no file outside `files`, no clock. A `TypesetError` carries Typst's diagnostics.

    Returns:
        The compiled document.
    """
    document = _core.typeset(entry, dict(files), list(fonts))
    return Typeset(document.pages, tuple(document.warnings), document)


def measure(texts: Sequence[tuple[str, str, float, int]], fonts: Sequence[Path]) -> list[tuple[float, float]]:
    """Measure each (text, family, size in points, weight) on one line, shaped as Typst shapes it with `fonts`. A
    family not among them, or a size that is not above 0, is a `TypesetError`.

    Returns:
        The (width, height) in points of each, in order.
    """
    return _core.measure(list(texts), list(fonts))


def uncovered(texts: Sequence[str], fonts: Sequence[Path]) -> list[str]:
    """The characters of each of `texts` that no font in `fonts` draws, each once, in the order they first appear (white
    space and control characters not counted): Typst falls back to no other font, so each shows as an empty box.

    Returns:
        One string of such characters per text, in order; empty where every character is drawn.
    """
    return _core.uncovered(list(texts), list(fonts))


def web_font(path: Path, text: str) -> bytes:
    """The face in the font file at `path` cut down for a web page: the glyphs the characters of `text` need (and what
    its ligatures and alternates reach from them), its variation axes kept, its hinting dropped, as WOFF2; the same
    bytes for the same inputs.

    Returns:
        The WOFF2 file.
    """
    return _core.web_font(path, text)


def font_characters(data: bytes) -> str:
    """The characters the font `data` (OpenType, or WOFF2 as `web_font` writes it) maps to a glyph, in code point order.

    Returns:
        Them, each once.
    """
    return _core.font_characters(data)


ELK = Path(__file__).parent / "vendor" / "elkjs" / "elk.bundled.js.gz"
"""elkjs 0.12.2's `elk.bundled.js`, unmodified, gzipped (vendor/elkjs/NOTICE: its source, licence and checksum)."""
ELK_OPTIONS = MappingProxyType(
    {
        "elk.algorithm": "layered",  # nodes in layers along the flow
        "elk.edgeRouting": "ORTHOGONAL",  # links run horizontally and vertically only
        "elk.hierarchyHandling": "INCLUDE_CHILDREN",  # one layout across nested nodes, so edges may cross them
        "elk.json.shapeCoords": "ROOT",  # every position relative to the root, not to its parent
        "elk.json.edgeCoords": "ROOT",
        "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",  # straight links over compact columns
        # prefer the order the graph lists them in, where fewer crossings leave a choice: a box a link reaches into may
        # still reorder its unlinked nodes
        "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES",
        "elk.layered.mergeHierarchyEdges": "false",  # links leaving a nested node keep their own way out
    }
)
"""The options every layout runs with, unless the graph's root names its own."""
RESULT_KEYS = frozenset(
    {"id", "x", "y", "width", "height", "children", "edges", "labels", "sections"}
    | {"startPoint", "endPoint", "bendPoints"}
)
"""What `layout_graph` copies from ELK's result; the rest (layout options, ELK's internal fields) stays inside."""
V8_FLAGS = ("--single-threaded", "--stack-size=400")
"""V8's options: mini-racer's default, and a JavaScript stack (in KB) small enough that a runaway recursion is a
`RangeError` V8 reports, not a crash of the Python process (macOS's thread stack is smaller than V8's default)."""
LAYOUT_SECONDS = 60
"""How long one layout may run before it fails; ELK lays out 50 nodes in about 0.2 s."""
HEAP_SHARE = 0.5
"""How much of V8's own heap limit a layout or a chart may fill before it stops with an `InvalidError`. At its own limit
V8 ends the whole process; stopped at half, the script ends and a collection frees what it held (measured: a chart
imputing 4 100 groups by 4 100 keys stopped at 0.9 GB of a 1.57 GB limit, and the next chart drew). The rows a chart
states are counted before it runs (`charts.ROWS`); this stops what they multiply into."""


def has_v8() -> bool:
    """Whether V8 (mini-racer, which the extras `charts` and `diagrams` install) can be imported.

    Returns:
        True when charts and diagrams can be drawn.
    """
    try:
        import py_mini_racer  # noqa: F401  (imported only to see that it can be)
    except ModuleNotFoundError:
        return False
    return True


def _v8(what: str, extra: str) -> "MiniRacer":
    """The V8 runtime, for `what` (a diagram, a chart).

    Returns:
        The runtime (`_runtime`).

    Raises:
        ExtraError: V8 is not installed; the message names the `extra` that installs it.
    """
    if not has_v8():
        raise ExtraError(missing(f"{what} needs V8", extra))
    return _runtime()


@functools.cache
def _runtime() -> "MiniRacer":
    """One V8 runtime per process, made by the first layout or chart; ELK and Vega load into it when first used."""
    return _fresh()


def _fresh() -> "MiniRacer":
    """A new V8 runtime, its heap capped (`HEAP_SHARE`), with what the bundles need of a browser's or Node's globals."""
    from py_mini_racer import MiniRacer, init_mini_racer

    init_mini_racer(flags=V8_FLAGS, ignore_duplicate_init=True)
    runtime = MiniRacer()
    runtime.set_hard_memory_limit(int(runtime.heap_stats()["heap_size_limit"] * HEAP_SHARE))
    atexit.register(runtime.close)  # an open runtime keeps Python 3.13 from exiting
    runtime.eval("globalThis.global = globalThis;")  # the bundles need a global with Map, as in a browser or Node
    # ELK's fake worker defers each message with setTimeout(f, 0), which mini-racer 0.14.1's own fails: run it next
    runtime.eval("globalThis.setTimeout = (f, d, ...a) => { Promise.resolve().then(() => f(...a)); return 0; };")
    return runtime


@functools.cache
def _elk() -> "MiniRacer":
    """The V8 runtime with ELK loaded, by the first layout."""
    runtime = _v8("a diagram", "diagrams")
    runtime.eval(gzip.decompress(ELK.read_bytes()).decode("utf-8"))
    runtime.eval("var elk = new ELK();")
    return runtime


def layout_graph(graph: Mapping[str, Any]) -> dict[str, Any]:
    """`graph` (ELK JSON: nodes with `width` and `height`, nested in `children`; `edges` with `sources`, `targets` and
    `labels`, a label placed only when it has a `text`) laid out with `ELK_OPTIONS` (in layers, with orthogonal routes),
    the options a node of the graph names its own winning: each node and label gains `x` and `y`, a nested node its
    size, each edge its `sections` (`startPoint`, `bendPoints`, `endPoint`), all relative to the root. The same graph
    gives the same layout.

    Returns:
        The graph laid out, with only the keys of `RESULT_KEYS`.

    Raises:
        InvalidError: the layout fills the memory V8 may use (`HEAP_SHARE`).
        ExtraError: V8 is not installed (the extra `diagrams`).
    """
    root = {**graph, "layoutOptions": {**ELK_OPTIONS, **graph.get("layoutOptions", {})}}
    script = f"elk.layout({json.dumps(root)}).then(r => JSON.stringify(r))"
    return cast(dict[str, Any], _known(json.loads(_settled(_elk(), script, LAYOUT_SECONDS, "the diagram's layout"))))


def _settled(runtime: "MiniRacer", script: str, seconds: float, what: str) -> str:
    """The text the promise `script` gives in `runtime`, waited for at most `seconds`.

    Returns:
        The text.

    Raises:
        InvalidError: `what` fills the memory V8 may use (`HEAP_SHARE`; what it held is freed first, for the next), or
            takes longer than `seconds`.
    """
    from py_mini_racer import JSOOMException, JSPromise, JSTimeoutException

    try:
        return cast(str, cast(JSPromise, runtime.eval(script)).get(timeout=seconds))
    except JSTimeoutException:
        raise InvalidError(f"{what} takes longer than {seconds:g} s: give it less to draw") from None
    except JSOOMException:
        runtime.low_memory_notification()  # a collection frees what the stopped script held
        raise InvalidError(
            f"{what} needs more memory than V8 may use ({HEAP_SHARE:.0%} of its heap): give it less to draw"
        ) from None


def _known(value: object) -> object:
    """`value` from ELK's result with only the keys of `RESULT_KEYS`, at every depth."""
    if isinstance(value, dict):
        return {key: _known(item) for key, item in value.items() if key in RESULT_KEYS}
    if isinstance(value, list):
        return [_known(item) for item in value]
    return value


VEGA = Path(__file__).parent / "vendor" / "vega"
"""vega 6.4.0 and vega-lite 6.4.1, unmodified (vendor/vega/NOTICE: their sources, licences and checksums)."""
SCRIPTS = Path(__file__).parent / "js"
"""tabard's own JavaScript: `utc.js` (dates in UTC) and `vega-render.js` (drawing a chart with Typst's text widths)."""
CHART_PASSES = 8
"""How many times one chart may be drawn while its text widths are filled in: each pass measures every text the one
before it missed. A chart with labels to truncate takes the most, as each pass tries shorter ones (five, in the spike's
bar chart); the rest take two."""
CHART_SECONDS = 60
"""How long one pass of one chart may run before it fails; a chart takes well under a second."""


@dataclass(frozen=True)
class Rendered:
    """A chart drawn as SVG, and what Vega-Lite and Vega warned of while drawing it."""

    svg: str
    warnings: tuple[str, ...]
    reach: tuple[float, float]
    """How far right and down Vega drew, in the SVG's units: past its size where a mark is placed in pixels beyond the
    size the spec sets, which the SVG cuts."""


@functools.cache
def chart_scripts() -> tuple[str, ...]:
    """The JavaScript `render_chart` runs before its own, in order (dates in UTC, Vega, Vega-Lite): what an HTML page
    runs to draw the same chart live, so both come from one Vega.

    Returns:
        The scripts' sources.
    """
    files = (SCRIPTS / "utc.js", VEGA / "vega.min.js", VEGA / "vega-lite.min.js")
    return tuple(file.read_text(encoding="utf-8") for file in files)


@functools.cache
def _vega() -> "MiniRacer":
    """The V8 runtime with Vega, Vega-Lite and the renderer loaded, by the first chart."""
    runtime = _v8("a chart", "charts")
    # Vega-Lite copies specs with structuredClone, which bare V8 lacks; a spec is JSON, so a JSON round trip copies it
    runtime.eval("globalThis.structuredClone = (value) => JSON.parse(JSON.stringify(value));")
    for script in (*chart_scripts(), (SCRIPTS / "vega-render.js").read_text(encoding="utf-8")):
        runtime.eval(script)
    return runtime


def render_chart(spec: Mapping[str, Any], fonts: Sequence[Path]) -> Rendered:
    """Draw the Vega-Lite `spec` as SVG, each text's width as Typst shapes it with `fonts` (a family not among them is a
    `TypesetError`). The same spec gives the same bytes, in any time zone: dates are read and shown in UTC.

    Returns:
        The SVG, at the size the spec sets (1 unit per pixel of Vega's), and the warnings.

    Raises:
        InvalidError: Vega-Lite or Vega cannot draw the spec, with their message; or it fills the memory V8 may use
            (`HEAP_SHARE`).
        TypesetError: a text names a font family not among `fonts`.
        ExtraError: V8 is not installed (the extra `charts`).
    """
    runtime = _vega()
    key = json.dumps([str(path) for path in fonts])
    source = json.dumps(spec)
    for _ in range(CHART_PASSES):
        script = f"tabardChart.render({json.dumps(source)}, {json.dumps(key)})"
        result = json.loads(_settled(runtime, script, CHART_SECONDS, "the chart"))
        if result["errors"]:
            raise InvalidError(f"the chart cannot be drawn: {'; '.join(result['errors'])}")
        if not result["missed"]:
            right, down = result["reach"]
            return Rendered(result["svg"], tuple(result["warnings"]), (right, down))
        measured = measure([tuple(text) for text in result["missed"]], fonts)
        runtime.eval(f"tabardChart.learn({json.dumps([width for width, _ in measured])})")
    raise InvalidError(f"the chart still met new text to measure after {CHART_PASSES} passes")


MERMAID_PASSES = 12
"""How many times one Mermaid diagram may be drawn while its text widths are filled in: each pass measures every text
the one before it missed, and a width can change what Mermaid measures next (a label wrapped, a box widened); the spike
drew every kind in two."""
MERMAID_SECONDS = 60
"""How long one pass of one Mermaid diagram may run before it fails; a diagram takes well under a second."""
MERMAID_ID = "mermaid"
"""The id Mermaid gives the drawing's root, which scopes every rule of its style sheet (`#mermaid .node rect`)."""
MEASURED_AT = 100.0
"""The type size, in points, a Mermaid text is measured at; Mermaid scales the width to its own size."""


@dataclass(frozen=True)
class Mermaid:
    """A diagram drawn as SVG by Mermaid: the SVG (its root's id `MERMAID_ID`), Mermaid's kind of diagram
    (`flowchart-v2`, `sequence`, ...), the smallest type size any text is set in, in the SVG's units (None: it has
    no text), and what it shows, in the SVG's units: each text's words and outline (its box's four corners, turned with
    it), and the outline of each outlined rect or polygon (its box's corners) and of each dot (16 sides round it)."""

    svg: str
    kind: str
    smallest: float | None
    words: tuple[tuple[str, tuple[tuple[float, float], ...]], ...]
    marks: tuple[tuple[tuple[float, float], ...], ...]


MERMAID = Path(__file__).parent / "vendor" / "mermaid"
"""mermaid 12.4.1's `mermaid.min.js`, unmodified, and linkedom 0.18.15 bundled into one script, each xz-compressed
(vendor/mermaid/NOTICE: their sources, licences and checksums)."""


@functools.cache
def _mermaid() -> "MiniRacer":
    """A V8 runtime of its own with Mermaid loaded, by the first Mermaid diagram: its DOM's globals never reach ELK and
    Vega.

    Returns:
        The runtime.

    Raises:
        ExtraError: V8 is not installed (the extra `mermaid`).
    """
    if not has_v8():
        raise ExtraError(missing("a Mermaid diagram needs V8", "mermaid"))
    runtime = _fresh()
    for script in (
        (SCRIPTS / "mermaid-dom.js").read_text(encoding="utf-8"),
        (SCRIPTS / "utc.js").read_text(encoding="utf-8"),
        lzma.decompress((MERMAID / "linkedom.js.xz").read_bytes()).decode("utf-8"),
        (SCRIPTS / "mermaid-render.js").read_text(encoding="utf-8"),
        lzma.decompress((MERMAID / "mermaid.min.js.xz").read_bytes()).decode("utf-8"),
    ):
        runtime.eval(script)
    return runtime


_ICONS: dict[str, str] = {}
"""Each icon pack the Mermaid runtime holds, by name, as the JSON it was registered from."""


def render_mermaid(
    source: str,
    config: Mapping[str, Any],
    fonts: Sequence[Path] | None,
    icons: Mapping[str, Mapping[str, Any]],
    boxed: str,
    *,
    seconds: float = MERMAID_SECONDS,
) -> Mermaid:
    """Draw the Mermaid `source` as SVG with Mermaid's `config`, each text's width as Typst shapes it with `fonts` (a
    family not among them is a `TypesetError`; None: estimated, in one pass, for a diagram's kind, ids and labels only).
    `icons` are Iconify packs by name, which a node names `<pack>:<icon>`; each element the CSS selector `boxed`
    selects carries its box as `data-box` ("x y width height", as getBBox gives it: in the element's own units, where a
    mark drawn inside it goes); each rect carries its style sheet's corners as `rx` and
    `ry` (usvg reads only attributes). The same source, config and fonts give the same drawing, in any process; only
    ids Mermaid numbers (a sequence's participants, a class) count on from one render to the next in a process.

    Returns:
        The SVG, Mermaid's kind of diagram, and its smallest type size.

    Raises:
        InvalidError: Mermaid cannot draw the source, with its message; or it fills the memory V8 may use
            (`HEAP_SHARE`), takes longer than `seconds` for one pass, or still meets new text after `MERMAID_PASSES`
            passes.
        TypesetError: a text names a font family not among `fonts`.
        ExtraError: Mermaid or V8 is not installed (the extra `mermaid`).
    """
    runtime = _mermaid()
    texts = {name: json.dumps(pack) for name, pack in icons.items()}
    changed = {name: text for name, text in texts.items() if _ICONS.get(name) != text}
    if changed:
        packs = ", ".join(f"{{name: {json.dumps(name)}, icons: {text}}}" for name, text in changed.items())
        runtime.eval(f"tabardMermaid.icons([{packs}])")
        _ICONS.update(changed)
    families: dict[str, dict[str, float]] = {}
    for path in fonts or ():
        facts = font_info(path)
        em = facts.units_per_em
        families.setdefault(facts.family, {"ascent": facts.ascender / em, "descent": -facts.descender / em})
    key = "" if fonts is None else json.dumps([str(path) for path in fonts])
    arguments = ", ".join(json.dumps(value) for value in (MERMAID_ID, source, config, key, families, boxed))
    digests = tuple((name, hashlib.sha256(text.encode()).hexdigest()) for name, text in texts.items())
    return _drawn(arguments, digests, None if fonts is None else tuple(fonts), seconds)


MERMAID_KEPT = 64
"""How many Mermaid drawings a process keeps, so a figure drawn for each output (PDF, HTML light and dark, Office) is
drawn by Mermaid once: the same arguments give the same drawing."""


@functools.lru_cache(maxsize=MERMAID_KEPT)
def _drawn(
    arguments: str, icons: tuple[tuple[str, str], ...], fonts: tuple[Path, ...] | None, seconds: float
) -> Mermaid:
    """`tabardMermaid.render(arguments)` measured with `fonts`; `icons` are the packs' names and digests, already
    registered (`render_mermaid`), so a key holds no pack's text.

    Returns:
        The drawing (`render_mermaid`).

    Raises:
        InvalidError: as `render_mermaid`.
    """
    runtime = _mermaid()
    for _ in range(MERMAID_PASSES):
        result = json.loads(_settled(runtime, f"tabardMermaid.render({arguments})", seconds, "the diagram"))
        if "error" in result:
            raise InvalidError(f"Mermaid cannot draw it: {result['error']}")
        if not result["missed"]:
            words = tuple((text, tuple(zip(at[0::2], at[1::2], strict=True))) for text, at in result["words"])
            marks = tuple(tuple(zip(at[0::2], at[1::2], strict=True)) for at in result["marks"])
            return Mermaid(result["svg"], result["kind"], result["smallest"], words, marks)
        texts = [(text, family, MEASURED_AT, weight) for _, (text, family, weight) in result["missed"]]
        widths = [width / MEASURED_AT for width, _ in measure(texts, fonts or ())]
        _WIDTHS.update(zip((key for key, _ in result["missed"]), widths, strict=True))
        runtime = _remeasured()
    raise InvalidError(f"the Mermaid diagram still met new text to measure after {MERMAID_PASSES} passes")


_WIDTHS: dict[str, float] = {}
"""Each width Mermaid's shim asked for in this process, at size 1, by the shim's key (its fonts and the text)."""


def _remeasured() -> "MiniRacer":
    """The Mermaid runtime afresh, holding every icon pack and every width measured so far. Mermaid keeps what it
    measures (12.4.1's `calculateTextDimensions`, by text and font), so a size it took from an estimate would outlive
    the pass that estimated it: where a label wraps would depend on what the process drew before.

    Returns:
        The runtime.
    """
    old = _mermaid()
    atexit.unregister(old.close)
    old.close()
    _mermaid.cache_clear()
    runtime = _mermaid()
    if _ICONS:
        packs = ", ".join(f"{{name: {json.dumps(name)}, icons: {text}}}" for name, text in _ICONS.items())
        runtime.eval(f"tabardMermaid.icons([{packs}])")
    runtime.eval(f"tabardMermaid.know({json.dumps(list(_WIDTHS.items()))})")
    return runtime
