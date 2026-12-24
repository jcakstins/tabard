"""The content model: what a document can hold, as frozen values made by small functions.

A document takes blocks (`note`, `metric`, `metrics`, `card`, `columns`, `table`, `figure`, `image`, `equation`,
`references`) and plain strings,
which are Markdown (`markdown`). Each function checks its arguments when it is called, so a mistake fails there,
naming the argument, the value and what is allowed. Markdown is parsed into tabard's own model (`Paragraph`, `Heading`,
`ListBlock`, `Quote`, `CodeBlock`, `Rule`, made of `Run`s of styled text); writers read these types and nothing else.

Dependency direction: the describe layer. It imports `charts` (a chart given as a figure becomes one), `drawing` (the
`Figure` protocol), `layouts` (a slide's), `engine` (to parse Markdown and to check an equation) and `errors`.
"""

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Literal, Self, cast, get_args

from . import engine
from .charts import Chart, as_figure
from .drawing import Figure
from .errors import InvalidError, MathError, unknown
from .layouts import Layout

__all__ = [
    "ENTRY_HANG",
    "MARKERS",
    "Block",
    "Caption",
    "Card",
    "Citation",
    "CodeBlock",
    "Columns",
    "Equation",
    "FigureBlock",
    "Footnote",
    "Front",
    "Heading",
    "Image",
    "ListBlock",
    "Marker",
    "Metric",
    "Metrics",
    "Note",
    "Paragraph",
    "Prose",
    "Quote",
    "References",
    "Rule",
    "Run",
    "Slide",
    "Table",
    "Text",
    "Xref",
    "as_block",
    "caption_runs",
    "captioned",
    "card",
    "cell",
    "cell_look",
    "cell_runs",
    "columns",
    "equation",
    "figure",
    "front",
    "image",
    "kept",
    "lines",
    "markdown",
    "markdown_parts",
    "marker",
    "math_in",
    "metric",
    "metrics",
    "note",
    "points",
    "prose",
    "references",
    "shown",
    "table",
    "top_level",
    "with_notes",
    "words",
]

NOTE_KINDS = ("info", "success", "warning", "danger")
LABEL = re.compile(r"(eq|fig|tbl):[A-Za-z0-9_-]+(?:[.:][A-Za-z0-9_-]+)*")
"""A label: its kind, a colon, a name of letters, digits, `_` and `-` (with `.` or `:` between parts)."""
KEY = r"[A-Za-z0-9_][A-Za-z0-9_-]*(?:[.:][A-Za-z0-9_-]+)*"
CITATION = re.compile(rf"\[@{KEY}(?:\s*,[^\[\];@]*)?(?:\s*;\s*@{KEY}(?:\s*,[^\[\];@]*)?)*\s*\]")
"""A citation: `[@key]`, `[@key, p. 4]` or several, `[@a; @b, p. 4]`; the part after a comma is printed as written."""
CROSS_REFERENCE = re.compile(r"(?<![\w@])@(?:eq|fig|tbl|sec):[A-Za-z0-9_-]+(?:[.:][A-Za-z0-9_-]+)*")
"""A reference to a labelled equation, figure, table or section (a heading's `{#sec:method}`): `@eq:vm`."""
CITATION_START = re.compile(r"\[@")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".svg")
_CURRENCY = "[$\u00a2-\u00a5\u20a0-\u20cf]"  # Unicode's Currency Symbols block, and the Latin-1 ones
_SIGN = "[+\\-\u2212]"
NUMBER = re.compile(rf"{_SIGN}?{_CURRENCY}?\s?{_SIGN}?\d[\d,.\s]*[kKmM]?%?\s?{_CURRENCY}?")
"""A table cell that is a number (a sign, a currency sign before or after, digits with separators, a k or m, a percent
sign): a column of them aligns right, so its digits line up."""
POINTS_PER_MM = 72 / 25.4
ENTRY_HANG = 2.5
"""The width, in ems of an entry's text, that the lines after the first of a hanging reference-list entry with no number
(an author-date style, with `[references] hanging`) start in. A numbered entry's own column is `Paragraph.column`."""
MARKERS = ("\u2022", "\u2013", "\u00b7")
"""The marker of a bullet at each depth of nesting, cycling: a bullet, an en dash, a middle dot. Every kit's text font
draws them (Latin-1 and Windows-1252 hold all three; Typst's own second marker, \u2023, is in neither). A list's marker
is text it shows (`shown`), so a font without one is a problem like any other missing character."""
"""PostScript points per millimetre: 72 to the inch, 25.4 mm to the inch."""
SVG_UNITS = MappingProxyType(
    {"": 0.75, "px": 0.75, "pt": 1.0, "pc": 12.0, "mm": POINTS_PER_MM, "cm": 10 * POINTS_PER_MM, "in": 72.0}
)
"""Points per SVG length unit (CSS Values 3: 96 px and 72 pt to the inch; a bare number is px)."""
LENGTH = re.compile(r"\s*([0-9]*\.?[0-9]+)\s*(px|pt|pc|mm|cm|in)?\s*")


def points(length: str | None) -> float | None:
    """An SVG length (`"12pt"`, `"16px"`, `"16"`: a bare number is px) in points.

    Returns:
        The points, or None when `length` is none or not a length.
    """
    found = LENGTH.fullmatch(length or "")
    return None if found is None else float(found[1]) * SVG_UNITS[found[2] or ""]


def words(argument: str, value: str) -> str:
    """`value`, checked to be text that holds more than white space; `argument` names it in the error.

    Returns:
        `value` as it is.

    Raises:
        TypeError: `value` is not a string.
        InvalidError: `value` is blank.
    """
    if not isinstance(value, str):
        raise TypeError(f"{argument} is text, shown as written, not {type(value).__name__}: {value!r}")
    if not value.strip():
        raise InvalidError(f"{argument} is blank; give the text to show")
    return value


# --- Markdown, in tabard's own model ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Citation:
    """A citation in the text, `[@a; @b, p. 4]`: each cited `(key, locator)`, the locator (`p. 4`) None when it has
    none. A report sets it in its citation style."""

    items: tuple[tuple[str, str | None], ...]


@dataclass(frozen=True)
class Xref:
    """A reference to a labelled equation, figure or table, `@eq:vm`: a report writes its number."""

    label: str


@dataclass(frozen=True)
class Footnote:
    """A note at the foot of the page: its paragraphs, and its number once a report has counted the notes (None
    until then)."""

    body: tuple["Paragraph", ...]
    number: int | None = None


@dataclass(frozen=True)
class Run:
    """A stretch of inline text in one style: plain, strong, emphasised, code, a link (`link` its URL), or any mix.
    A line break is a run whose text is a newline. `math` makes `text` an equation in Typst math syntax, set inline;
    `small_caps` and `script` (`"super"` or `"sub"`, else `""`) come from citation styles. `ref` marks the text of a
    citation or a cross-reference, which a report replaces by what it reads as. A run with a `footnote` is its mark
    in the text, with no text of its own."""

    text: str
    strong: bool = False  # noqa: V107  (public: writers read the model's fields; so below)
    emphasis: bool = False  # noqa: V107
    code: bool = False  # noqa: V107
    link: str | None = None  # noqa: V107
    math: bool = False  # noqa: V107
    small_caps: bool = False  # noqa: V107
    script: Literal["", "super", "sub"] = ""  # noqa: V107
    ref: Citation | Xref | None = None  # noqa: V107
    footnote: Footnote | None = None  # noqa: V107


@dataclass(frozen=True)
class Paragraph:
    """A paragraph of runs. `entry` marks an entry of the reference list: its number or label (`[1]`; empty when the
    style has none), which the writers set in `[references]`'s look, `runs` being the entry's text; None for any other
    paragraph. `column` is a numbered entry's label column, in ems of the entry's text: as wide as the widest number of
    its list and a gap, so every entry's text starts at one place and its later lines start there too; 0 for an entry
    with no number and for any other paragraph."""

    runs: tuple[Run, ...]
    entry: tuple[Run, ...] | None = None  # noqa: V107
    column: float = 0.0  # noqa: V107


@dataclass(frozen=True)
class Heading:
    """A heading, level 1 to 6; `id` is the name links use (`## Method {#method}`), None when it has none."""

    level: int  # noqa: V107
    runs: tuple[Run, ...]
    id: str | None = None  # noqa: V107


@dataclass(frozen=True)
class ListBlock:
    """A bulleted or numbered list; each item is a sequence of prose (paragraphs, nested lists, ...). A numbered list
    counts from `start` (`7. a` gives 7, 8, ...); a bulleted one has no use for it."""

    ordered: bool  # noqa: V107
    items: "tuple[tuple[Prose, ...], ...]"
    start: int = 1  # noqa: V107


@dataclass(frozen=True)
class Quote:
    """A block quote."""

    content: "tuple[Prose, ...]"  # noqa: V107


@dataclass(frozen=True)
class CodeBlock:
    """A block of code, shown as written (without the line break that ends it); `language` is the fence's label, None
    when it has none."""

    code: str  # noqa: V107
    language: str | None = None  # noqa: V107


@dataclass(frozen=True)
class Rule:
    """A horizontal rule (`---`)."""


Prose = Paragraph | Heading | ListBlock | Quote | CodeBlock | Rule

RUNNING = (Paragraph, Heading, ListBlock, Quote)
"""The prose a `[page] measure` narrows when it stands in a report's text: running text. Code and rules, like every
other block, keep the text's whole width. Every writer asks this one question."""


@dataclass(frozen=True)
class Text:
    """Markdown text, parsed: a sequence of prose."""

    content: tuple[Prose, ...]  # noqa: V107


def markdown(source: str) -> Text:
    """Parse Markdown: headings (`{#id}` at the end of one names it), emphasis, lists, links, code, quotes, rules. Raw
    HTML and any other braces stay literal text.

    Returns:
        The text, parsed.

    Raises:
        MarkdownError: the text holds a Markdown image; use `image()`, which needs alt text.
    """
    return Text(_content(engine.parse_markdown(source)))


def markdown_parts(source: str) -> "tuple[Text | Table | CodeBlock, ...]":
    """Markdown text cut at its pipe tables and its ```mermaid fences: the prose between them as `Text`, each pipe
    table as a `Table` whose cells are inline Markdown (`table(..., markdown=True)`), each Mermaid fence as a
    `CodeBlock` whose language is `mermaid` (drawing it is the caller's: `source.as_blocks`). A table inside a list,
    quote, note or card is refused.

    Returns:
        The parts, in order.

    Raises:
        MarkdownError: the text holds a Markdown image.
        InvalidError: a table inside a list or a quote.
    """
    parts: list[Text | Table | CodeBlock] = []
    pending: list[engine.MdNode] = []

    def flush() -> None:
        if pending:
            parts.append(Text(_content(pending)))
            pending.clear()

    for node in engine.parse_markdown(source):
        if node.kind == "table":
            flush()
            parts.append(_pipe_table(node))
        elif node.kind == "code_block" and node.attrs.get("lang") == "mermaid":
            flush()
            parts.append(CodeBlock(node.text, "mermaid"))
        else:
            pending.append(node)
    flush()
    return tuple(parts)


def _pipe_table(node: engine.MdNode) -> "Table":
    head, *body = node.children
    columns = tuple(_plain(_runs(cell.children)) for cell in head.children)
    # the parser gives every row the header's cells: a short row padded, a long one cut (GFM)
    rows = tuple(
        tuple(_markdown_cell(_runs(cell.children), None, strong=False) for cell in row.children) for row in body
    )
    return Table(columns, rows)


def _plain(runs: Iterable[Run]) -> str:
    return "".join(run.text for run in runs)


INLINE = frozenset({"text", "code", "math", "line_break", "strong", "emphasis", "link", "footnote"})


def _content(nodes: Sequence[engine.MdNode]) -> tuple[Prose, ...]:
    """Block nodes as prose; inline nodes standing directly in a block (an item of a tight list) as one paragraph."""
    prose: list[Prose] = []
    inline: list[engine.MdNode] = []
    for node in nodes:
        if node.kind in INLINE:
            inline.append(node)
            continue
        if inline:
            prose.append(Paragraph(_runs(inline)))
            inline = []
        prose.append(_prose(node))
    if inline:
        prose.append(Paragraph(_runs(inline)))
    return tuple(prose)


def _prose(node: engine.MdNode) -> Prose:
    match node.kind:
        case "paragraph":
            return Paragraph(_runs(node.children))
        case "heading":
            return Heading(int(node.attrs["level"]), _runs(node.children), _optional(node, "id"))
        case "list":
            ordered = bool(node.attrs["ordered"])
            items = tuple(_content(item.children) for item in node.children)
            return ListBlock(ordered, items, int(node.attrs["start"]) if ordered else 1)
        case "quote":
            return Quote(_content(node.children))
        case "code_block":
            return CodeBlock(node.text, _optional(node, "lang"))
        case "rule":
            return Rule()
        case "table":
            raise InvalidError(
                "a Markdown table stands in a document of its own, not in a list, quote, note or card: "
                "add it with report.add(text), or build it with table(rows, columns=..., markdown=True)"
            )
    raise ValueError(f"the Markdown parser returned a node tabard does not know: {node.kind!r}")


def _optional(node: engine.MdNode, attribute: str) -> str | None:
    """An attribute the parser sets only when the source writes it (a heading's `{#id}`, a fence's language)."""
    return str(node.attrs[attribute]) if attribute in node.attrs else None


def _runs(nodes: Iterable[engine.MdNode]) -> tuple[Run, ...]:
    """Inline nodes as runs, neighbours in the same style joined into one; a line break stays a run of its own."""
    runs: list[Run] = []
    for run in _styled(nodes, Run("")):
        mergeable = run.ref is None and run.footnote is None and not run.math
        if (
            runs
            and mergeable
            and "\n" not in (runs[-1].text, run.text)
            and replace(runs[-1], text="") == replace(run, text="")
        ):
            runs[-1] = replace(run, text=runs[-1].text + run.text)
        else:
            runs.append(run)
    return tuple(runs)


def _styled(nodes: Iterable[engine.MdNode], style: Run) -> Iterator[Run]:
    for node in nodes:
        match node.kind:
            case "text":
                yield from _refs(node.text, style)
            case "math":
                yield replace(style, text=node.text, math=True)
            case "code":
                yield replace(style, text=node.text, code=True)
            case "line_break":
                yield replace(style, text="\n")
            case "footnote":
                yield replace(
                    style, text="", footnote=Footnote(tuple(Paragraph(_runs(note.children)) for note in node.children))
                )
            case "strong":
                yield from _styled(node.children, replace(style, strong=True))
            case "emphasis":
                yield from _styled(node.children, replace(style, emphasis=True))
            case "link":
                yield from _styled(node.children, replace(style, link=str(node.attrs["url"])))
            case _:
                raise ValueError(f"the Markdown parser returned an inline node tabard does not know: {node.kind!r}")


def _refs(text: str, style: Run) -> Iterator[Run]:
    """`text` as runs in `style`, a citation (`[@a; @b, p. 4]`) and a cross-reference (`@eq:vm`) each a run of its own
    that marks it.

    Yields:
        The runs, in order.

    Raises:
        InvalidError: a `[@` that starts no citation.
    """
    at = 0
    for found in re.finditer(f"{CITATION.pattern}|{CROSS_REFERENCE.pattern}|{CITATION_START.pattern}", text):
        if found.start() > at:
            yield replace(style, text=text[at : found.start()])
        at = found.end()
        word = found[0]
        if word.startswith("[@"):
            if CITATION.fullmatch(word) is None:
                raise InvalidError(
                    f"{text[found.start() :][:40]!r} is not a citation: write [@key], [@key, p. 4] or [@a; @b], "
                    "keys of letters, digits, _ and -"
                )
            items = tuple(_cited(part) for part in word[1:-1].split(";"))
            yield replace(style, text=word, ref=Citation(items))
        else:
            yield replace(style, text=word, ref=Xref(word[1:]))
    if at < len(text):
        yield replace(style, text=text[at:])


class Caption(str):
    """A caption's text with its runs, as `caption_runs` reads them: a `str`, so it names, keys and compares as the
    text its writer gave (`$..$` included), and the runs are what every writer sets."""

    runs: tuple[Run, ...]

    def __new__(cls, text: str, runs: tuple[Run, ...]) -> Self:
        """A caption of `text` whose runs are `runs`."""
        made = super().__new__(cls, text)
        made.runs = runs
        return made


def caption_runs(caption: str) -> tuple[Run, ...]:
    """The runs of a caption: its text, each inline equation `$..$` a run of maths, each citation and
    cross-reference a run of its own that marks it, as in a paragraph. No other Markdown is read: `*stars*` and
    `[brackets]` stay as typed, as in a table's cells.

    Returns:
        The runs, in order.

    Raises:
        InvalidError: a `[@` that starts no citation.
        MathError: a `$..$` that is not maths tabard draws.
    """
    if isinstance(caption, Caption):
        return caption.runs
    return tuple(
        run
        for is_maths, part in engine.inline_maths(caption)
        for run in ((Run(part, math=True),) if is_maths else _refs(part, Run("")))
    )


def captioned(caption: str | None) -> Caption | None:
    """`caption` read (`caption_runs`), now, so a caption that cannot be read is refused where it is given.

    Returns:
        The caption with its runs; None for None.
    """
    return None if caption is None else Caption(caption, caption_runs(caption))


def _cited(part: str) -> tuple[str, str | None]:
    """The key and the locator of one `@key, p. 4` of a citation."""
    key, _, locator = part.strip().removeprefix("@").partition(",")
    return key.strip(), locator.strip() or None


# --- blocks -----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Note:
    """A note set apart from the text: `kind` says what it is (info, success, warning, danger). Make one with
    `tb.note`; this type is for annotations."""

    body: Text  # noqa: V107
    kind: str = "info"
    title: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in NOTE_KINDS:
            raise InvalidError(unknown("kind", self.kind, NOTE_KINDS))


def note(text: str, kind: str = "info", title: str | None = None) -> Note:
    """A note set apart from the text, such as a decision, a risk to watch or the next step.

    `text` is Markdown; `kind` is info, success, warning or danger; `title` is an optional heading.

    >>> coat = note("Bring a coat: rain after four.", kind="info", title="Forecast")

    Returns:
        The note, to add to a document.

    Raises:
        InvalidError: `kind` is not one of those, or `text` or `title` is blank.
    """
    return Note(markdown(words("text", text)), kind, None if title is None else words("title", title))


@dataclass(frozen=True)
class Metric:
    """One number worth seeing at a glance: its `value` as shown, what it measures, and how it changed. Make one with
    `tb.metric`; this type is for annotations."""

    value: str
    label: str
    change: str | None = None


def metric(value: str, label: str, change: str | None = None) -> Metric:
    """One number at a glance; `value` and `change` are shown as written. Put a few in `metrics(...)` for a row.

    >>> visits = metric("410", "Sunday visits", change="+45")

    Returns:
        The metric.

    Raises:
        InvalidError: `value`, `label` or `change` is blank.
    """
    return Metric(words("value", value), words("label", label), None if change is None else words("change", change))


@dataclass(frozen=True)
class Metrics:
    """A row of metrics. Make one with `tb.metrics`; this type is for annotations."""

    items: tuple[Metric, ...]


def metrics(*items: Metric) -> Metrics:
    """A row of metrics, side by side.

    >>> row = metrics(metric("5,000", "peak users"), metric("0.02 %", "errors"))

    Returns:
        The row, to add to a document.

    Raises:
        InvalidError: no metrics.
        TypeError: an item is not a `metric(...)`.
    """
    if not items:
        raise InvalidError("metrics needs at least one metric(...)")
    for item in items:
        if not isinstance(item, Metric):
            raise TypeError(f"metrics takes metric(value, label) items, not {type(item).__name__}: {item!r}")
    return Metrics(items)


@dataclass(frozen=True)
class Card:
    """A titled box of text, one of a few side by side. Make one with `tb.card`; this type is for annotations."""

    title: str
    body: Text  # noqa: V107


def card(title: str, text: str) -> Card:
    """A titled box of Markdown text; put a few in `columns(...)` to compare options.

    >>> keep = card("Keep", "Lowest cost; the **queue limit** stays.")

    Returns:
        The card.

    Raises:
        InvalidError: `title` or `text` is blank.
    """
    return Card(words("title", title), markdown(words("text", text)))


@dataclass(frozen=True)
class Table:
    """A table: column names, rows of cell text (each as long as `columns`), and an optional caption. Make one with
    `tb.table`; this type is for annotations."""

    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    caption: str | None = None
    label: str | None = None
    """Its label (`tbl:results`), which numbers it and lets the text refer to it; None: not numbered."""
    wide: bool = False
    """True: it spans every column of a report set in columns."""

    @property
    def numeric(self) -> tuple[bool, ...]:
        """Whether each column holds numbers (every cell that is not empty, at least one): such a column aligns
        right, so its digits line up."""
        body = zip(*self.rows, strict=True)
        return tuple(any(column) and all(NUMBER.fullmatch(cell) for cell in column if cell) for column in body)


Tone = Literal["accent", "muted", "success", "warning", "danger"]
"""A table cell's colour, named by role: the brand's `[table]` section gives each its colour."""


class Cell(str):
    """A table cell's text with a tone, a strength and, for a Markdown cell, its runs: a `str`, so it reads, sorts and
    aligns as its text (a Markdown cell's, without the marks). Make one with `tb.cell`; this type is for
    annotations."""

    tone: Tone | None
    strong: bool
    runs: tuple[Run, ...] | None

    def __new__(cls, text: str, tone: Tone | None, *, strong: bool, runs: tuple[Run, ...] | None = None) -> Self:
        made = super().__new__(cls, text)
        made.tone, made.strong, made.runs = tone, strong, runs
        return made


def cell(text: object, *, tone: Tone | None = None, strong: bool = False) -> Cell:
    """A table cell set apart: `tone` colours its text by role (`accent`, `muted`, `success`, `warning`, `danger`; the
    brand's `[table]` section says which colours), `strong` sets it in the strong weight. Use it as any cell of
    `table`.

    >>> table([[cell("Late", tone="danger", strong=True), 3]], columns=["state", "visits"]).rows[0][0]
    'Late'

    Returns:
        The cell, to put in a row of `table`.

    Raises:
        InvalidError: `tone` is not one of the tones.
    """
    if tone is not None and tone not in get_args(Tone):
        raise InvalidError(unknown("tone", tone, get_args(Tone)))
    return Cell("" if text is None else str(text), tone, strong=strong)


def cell_look(text: str) -> tuple[Tone | None, bool]:
    """The tone and strength of a table cell: those `cell` gave it, none and not strong for any other text."""
    return (text.tone, text.strong) if isinstance(text, Cell) else (None, False)


def cell_runs(text: str) -> tuple[Run, ...]:
    """The runs of a table cell: those of a Markdown cell (`table(..., markdown=True)`), else its text as one run. A
    number's sign is shown as a minus (U+2212), not a hyphen; the cell's text, which a CSV download carries, is not
    changed.

    Returns:
        The runs.
    """
    if isinstance(text, Cell) and text.runs is not None:
        return text.runs
    return (Run(text.replace("-", "\u2212") if NUMBER.fullmatch(text) else text),)


def table(
    rows: object,
    *,
    columns: Sequence[str] | None = None,
    caption: str | None = None,
    markdown: bool = False,
    label: str | None = None,
    wide: bool = False,
) -> Table:
    """A table from `rows`: a list of dicts (columns from the first row's keys; `columns=` picks and orders them), a
    list of lists with `columns=` naming them, or anything with `to_dict("records")` (a pandas DataFrame). Cells are
    shown as `str(cell)` (a `cell(...)` keeps its tone), None as empty: format a number as it should read
    (`f"{units:,}"` gives 18,400). A column of numbers aligns right, an amount with a currency sign
    ("£1,608.00", "-€3.50", "$12k") among them; a totals row is a last row of
    `cell(..., strong=True)`. With `markdown=True` each cell is one paragraph of inline Markdown (`**strong**`,
    `*emphasis*`, `` `code` ``, `[link](https://...)`), drawn as runs; a column of numbers still aligns by the text
    without marks. A caption reads `$..$` as inline maths and `@fig:name` as a reference, as a paragraph does (no other
    Markdown). A `label="tbl:visits"` numbers the table (its caption starts "Table 1.") and lets the text refer to
    it as `@tbl:visits`. `wide=True` makes it span every column of a report set in columns (`Report(columns=2)`); in one
    column it changes nothing.

    >>> branches = table([{"branch": "Millbrook", "visits": 410}, {"branch": "Eastgate", "visits": 365}])
    >>> branches.columns
    ('branch', 'visits')

    Returns:
        The table, to add to a document.

    Raises:
        InvalidError: no rows; rows of mixed shapes or lengths; `columns=` missing for lists, or naming a key the
            rows lack; with `markdown=True`, a cell that is more than one paragraph of inline Markdown (a list, a
            heading, a quote); a `label` that is not `tbl:` and a name.
        MathError: a `$..$` in the caption that is not maths tabard draws.
    """
    to_dict = getattr(rows, "to_dict", None)
    records = to_dict("records") if callable(to_dict) else rows
    if not isinstance(records, Sequence) or isinstance(records, str) or not records:
        raise InvalidError(f"rows must be a non-empty list of dicts or lists, not {rows!r}")
    if isinstance(records[0], Mapping):
        keys = tuple(records[0])
        names = tuple(columns) if columns is not None else keys
        for name in names:
            if name not in keys:
                raise InvalidError(unknown("column", name, keys))
        for index, row in enumerate(records):
            if not isinstance(row, Mapping) or set(row) != set(keys):
                raise InvalidError(f"row {index} has keys {_keys(row)}; row 0 has {sorted(keys)}")
        cells = [[row[name] for name in names] for row in records]
    else:
        if columns is None:
            raise InvalidError("columns= is required when rows are lists: name each column")
        names = tuple(columns)
        for index, row in enumerate(records):
            if isinstance(row, Mapping | str) or not isinstance(row, Sequence) or len(row) != len(names):
                raise InvalidError(f"row {index} must be a list of {len(names)} cells (one per column), not {row!r}")
        cells = [list(row) for row in records]
    return Table(
        names,
        tuple(tuple(_text(value, markdown=markdown) for value in row) for row in cells),
        captioned(caption),
        _label(label, "tbl"),
        wide,
    )


def _text(value: object, *, markdown: bool) -> str:
    text = value if isinstance(value, Cell) else "" if value is None else str(value)
    if not markdown:
        return text
    tone, strong = cell_look(text)
    return _markdown_cell(_inline(str(text)), tone, strong=strong)


def _inline(text: str) -> tuple[Run, ...]:
    """The runs of `text`, one paragraph of inline Markdown (none for blank text)."""
    nodes = engine.parse_markdown(text)
    if not nodes:
        return ()
    if len(nodes) > 1 or nodes[0].kind != "paragraph":
        raise InvalidError(f"a Markdown cell is one paragraph of inline text, not {text!r}")
    return _runs(nodes[0].children)


def _markdown_cell(runs: tuple[Run, ...], tone: Tone | None, *, strong: bool) -> Cell:
    return Cell(_plain(runs), tone, strong=strong, runs=runs)


def _keys(row: object) -> object:
    return sorted(row) if isinstance(row, Mapping) else row


Place = Literal["here", "auto", "top", "bottom"]
"""Where a paged report puts a figure: `here`, in the text where it is written, moving whole to the next page when it
misses the foot of its page; `top` or `bottom`, a float at that edge of the page it lands on; `auto`, a float at
whichever edge is nearer where it is written. A float that does not fit its page moves to the next, and the text after
it fills the room it left."""


@dataclass(frozen=True)
class FigureBlock:
    """A figure placed in a document, with an optional caption. Make one with `tb.figure`; this type is for
    annotations."""

    source: Figure
    caption: str | None = None
    label: str | None = None
    """Its label (`fig:mesh`), which numbers it and lets the text refer to it; None: not numbered."""
    wide: bool = False
    """True: it spans every column of a report set in columns."""
    place: Place = "here"
    """Where a paged report puts it: in the text (`here`), or as a float (`auto`, `top`, `bottom`)."""


def figure(
    source: "Figure | Chart",
    *,
    caption: str | None = None,
    label: str | None = None,
    wide: bool = False,
    place: Place = "here",
) -> FigureBlock:
    """A figure, with an optional caption: a chart (an Altair chart, a Vega-Lite spec as a dict, a matplotlib or
    seaborn figure), a `Diagram`, or anything with `draw(brand, mode, medium, width_pt, height_pt=None)`, which the
    document calls with the width of the place the figure lands in and, where the place has one, its height.
    A caption reads `$..$` as inline maths and `@fig:name` as a reference, as a paragraph does (no other Markdown). A
    `label="fig:mesh"` numbers the figure (its caption starts "Figure 1.") and lets the text refer to it as
    `@fig:mesh`. `wide=True` makes it span every column of a report set in columns (`Report(columns=2)`), as a
    journal's wide figure; in one column it changes nothing. `place` is where a paged report (PDF, PNG, SVG) puts it:
    `"here"` (the default) in the text where it is written, moved whole to the next page when it misses the foot of
    its page, drawn shorter to stay where its text allows (the brand's `[page] figure-shrink`); `"top"`, `"bottom"` or
    `"auto"` (the nearer edge) as a float at that edge of the page it lands on, like a journal's figure: when it does
    not fit the page it would land on, it moves to the next and the text after it fills the room it left. A float is
    drawn at its natural height, never shorter. A `wide` figure in columns is always a float, at the edge `place`
    names, `auto` for `"here"`. HTML and Word output keep every figure in the text.

    >>> import altair as alt
    >>> rows = [{"region": "North", "orders": 120}, {"region": "South", "orders": 95}]
    >>> bars = figure(alt.Chart(alt.Data(values=rows)).mark_bar().encode(x="orders:Q", y="region:N"),
    ...               caption="Orders by region")

    Returns:
        The figure block, to add to a document.

    Raises:
        TypeError: `source` cannot draw itself.
        InvalidError: a chart reads its data from a URL; a `label` that is not `fig:` and a name; a `place` that is
            none of the four.
        MathError: a `$..$` in the caption that is not maths tabard draws.
    """
    if place not in get_args(Place):
        raise InvalidError(unknown("place", place, get_args(Place)))
    drawn = _figure(source, caption)
    if drawn is None:
        raise TypeError(
            "figure takes an Altair chart, a Vega-Lite spec (a dict with a mark, layer, facet, concat or repeat), a "
            "matplotlib figure, a Diagram or anything with draw(brand, mode, medium, width_pt, height_pt=None), not "
            f"{type(source).__name__}; for rows of values use table(rows), for an image file use image(path, alt=...)"
        )
    return FigureBlock(drawn, captioned(caption), _label(label, "fig"), wide, place)


def _figure(source: object, caption: str | None = None) -> Figure | None:
    """`source` as a figure: a chart through `chart.as_figure` (first: a matplotlib figure has a `draw` of its own),
    else anything with the protocol's `draw`.

    Returns:
        The figure, or None for anything else.
    """
    drawn = as_figure(source, caption=caption)
    return drawn if drawn is not None else source if isinstance(source, Figure) else None


@dataclass(frozen=True)
class Marker:
    """A numbered callout on an image: where it sits (`x` across and `y` down, each a share of the image from 0 to 1),
    the short `label` in its circle and the `note` that says what it points at. With a `target`, the circle sits at
    (`x`, `y`) and a leader line runs from it to that point of the image."""

    x: float
    y: float
    label: str
    note: str
    target: tuple[float, float] | None = None


MARKER_LABEL = 3
"""The most characters a marker's label holds: it sits in a circle a little taller than the text."""


def marker(*, x: float, y: float, label: str, note: str, target: tuple[float, float] | None = None) -> Marker:
    """A numbered callout for `image(..., markers=[...])`: a circle holding `label` (up to three characters, usually its
    number) at (`x`, `y`), shares of the image's width and height (0 is its left or top edge, 1 the right or bottom).
    `note` says what it points at: the legend under the image lists it, and an HTML page shows it as a tooltip. With
    `target=(x, y)` the circle sits where there is room and a leader line, as the kit's `[marker]` says, runs from it
    to the point it names.

    >>> trachea = marker(x=0.42, y=0.30, label="1", note="Trachea")
    >>> carina = marker(x=0.10, y=0.10, label="2", note="Carina", target=(0.48, 0.42))

    Returns:
        The marker, to give to `image`.

    Raises:
        TypeError: a position is not a number, or `label` or `note` is not text.
        InvalidError: a position outside 0 to 1, or a blank or longer than three characters `label`, or a blank `note`;
            the error names the marker by its label.
    """
    name = f"marker {label!r}" if isinstance(label, str) and label.strip() else "marker"
    if target is not None and len(target) != 2:
        raise TypeError(f"{name}: target is an (x, y) pair of shares of the image, not {target!r}")
    shares = (("x", x), ("y", y), *((f"target {side}", at) for side, at in zip("xy", target or (), strict=False)))
    for argument, value in shares:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise TypeError(f"{name}: {argument} is a share of the image from 0 to 1, not {value!r}")
        if not 0 <= value <= 1:
            raise InvalidError(f"{name}: {argument} is {value}, outside 0 to 1 (a share of the image)")
    if len(words("label", label).strip()) > MARKER_LABEL:
        raise InvalidError(f"{name}: label {label!r} is longer than {MARKER_LABEL} characters; it sits in a circle")
    return Marker(
        float(x),
        float(y),
        label.strip(),
        words("note", note),
        None if target is None else (float(target[0]), float(target[1])),
    )


@dataclass(frozen=True)
class Image:
    """An image file with the text that stands in for it. Make one with `tb.image`; this type is for annotations."""

    path: Path
    alt: str
    caption: str | None = None
    label: str | None = None
    """Its label (`fig:quay`), which numbers it and lets the text refer to it; None: not numbered."""
    wide: bool = False
    """True: it spans every column of a report set in columns."""
    markers: "tuple[Marker, ...]" = ()
    """Its numbered callouts, in the order of its legend."""


def image(
    path: str | Path,
    *,
    alt: str,
    caption: str | None = None,
    label: str | None = None,
    wide: bool = False,
    markers: "Iterable[Marker]" = (),
) -> Image:
    """An image file (PNG, JPEG or SVG), drawn as wide as the place it lands in. `alt` says what it shows, for
    readers who cannot see it; it is required. A `label="fig:quay"` numbers it as `figure` does; `wide=True`
    spans every column of a report set in columns. `markers` (from `marker`) draw numbered circles on it in the kit's
    `[marker]` look, with a legend of their labels and notes under the caption; an HTML page shows each note as a
    tooltip. In an image area of a slide or a page the markers show without a legend (an area has no caption). Markers
    that would overlap at the size the picture is drawn are drawn smaller, down to the brand's `minimum` type size;
    markers that still touch there are a problem `lint()` and `save()` report, naming them. Text in
    an SVG is set in the brand's fonts (a browser shows it in them too); text in another family is a problem `lint()`
    and `save()` report.

    >>> photo = image("photos/quay.jpg", alt="The north quay at low tide", caption="North quay")  # doctest: +SKIP
    >>> pins = [marker(x=0.42, y=0.3, label="1", note="Trachea")]
    >>> scan = image("scan.png", alt="A chest X-ray", markers=pins)  # doctest: +SKIP

    Returns:
        The image block, to add to a document.

    Raises:
        TypeError: an item of `markers` is not a marker.
        InvalidError: no such file, a kind of file other than those, blank `alt`, or a `label` that is not `fig:` and
            a name; two markers with one label.
        MathError: a `$..$` in the caption that is not maths tabard draws.
    """
    file = Path(path)
    if file.suffix.lower() not in IMAGE_SUFFIXES:
        raise InvalidError(unknown("image suffix", file.suffix, IMAGE_SUFFIXES))
    if not file.is_file():
        raise InvalidError(f"image: no file at {file}")
    placed = tuple(markers)
    for item in placed:
        if not isinstance(item, Marker):
            raise TypeError(f"markers takes markers made by marker(), not {type(item).__name__}: {item!r}")
    labels = [item.label for item in placed]
    for each in dict.fromkeys(labels):
        if labels.count(each) > 1:
            raise InvalidError(f"markers: more than one marker is labelled {each!r}; the legend needs each its own")
    return Image(file, words("alt", alt), captioned(caption), _label(label, "fig"), wide, placed)


@dataclass(frozen=True)
class Columns:
    """Blocks side by side, one per column. Make one with `tb.columns`; this type is for annotations."""

    items: "tuple[Block, ...]"
    shares: tuple[float, ...] | None = None
    """Each column's share of the width the gaps leave; None: equal. A deck sets them for a figure beside its text."""


def columns(*items: "Block | Figure | Chart | str") -> Columns:
    """Blocks side by side in columns of equal width, one per item (the text of a report runs in columns with
    `Report(columns=2)`, a journal's). A string is Markdown; a figure or a chart becomes
    `figure(item)`.

    >>> options = columns(card("Keep", "No work."), card("Replace", "Two sprints."))

    Returns:
        The columns, to add to a document.

    Raises:
        InvalidError: fewer than two items.
        TypeError: an item is not a block, a figure, a chart or a string.
    """
    if len(items) < 2:
        raise InvalidError(f"columns needs two items or more, not {len(items)}")
    blocks = tuple(as_block(item) for item in items)
    if any(isinstance(block, PageBreak) for block in blocks):
        raise InvalidError("a page break cannot sit in a column; add it to the report, before or after the columns")
    return Columns(blocks)


@dataclass(frozen=True)
class Equation:
    """A display equation, on a line of its own: `source` in Typst math syntax, `label` its label (`eq:vm`) when it is
    numbered, `number` which one it is (set when a report numbers its equations). Make one with `tb.equation`; this
    type is for annotations."""

    source: str
    label: str | None = None
    number: int | None = None
    wide: bool = False
    """True: it spans every column of a report set in columns."""

    @property
    def tag(self) -> str | None:
        """What stands beside it, `(1)`; None for an equation without a number."""
        return None if self.number is None else f"({self.number})"


def equation(source: str, *, label: str | None = None, wide: bool = False) -> Equation:
    """A display equation in Typst's own math syntax (https://typst.app/docs/reference/math/): `sigma_(e q) =
    sqrt(3/2 s_(i j) s_(i j))`, `dot(epsilon) = A sigma^n`, `sum_(i=1)^n i = (n(n+1))/2`. A letter is a variable; a
    word is a name Typst defines (`sigma`, `sqrt`, `arrow.r`) or a string (`"speed"`). A `label="eq:vm"` numbers it,
    `(1)` at the margin, and lets the text refer to it as `@eq:vm`. `wide=True` spans every column of a report set in
    columns (an equation too long for a column). Only maths is read: `#` (code) and names that are
    not maths are refused.

    A fraction takes the one term before `/` and the one after it: a numerator or denominator of more than one term
    needs its own brackets. `(sigma_i (0)) / E_i` is sigma_i(0) over E_i; `sigma_i (0) / E_i` divides only the `(0)`
    (sigma_i times 0 over E_i), and `sigma_i(0) / E_i` puts `(0)` in the subscript.

    >>> stress = equation("sigma_(e q) = sqrt(3/2 s_(i j) s_(i j))", label="eq:vm")
    >>> ratio = equation("x <= (sigma_i (0)) / E_i")

    Returns:
        The equation, to add to a document.

    Raises:
        MathError: `source` is not maths tabard draws, or is too large; the message names the `label`, says when it is
            LaTeX (and what Typst writes), and names the text around maths in a string.
        InvalidError: a `label` that is not `eq:` and a name.
    """
    words("source", source)
    try:
        engine.check_math(source)
    except MathError as error:
        if label is None:
            raise
        raise MathError(f"equation {label!r}: {error}") from None
    return Equation(source, _label(label, "eq"), None, wide)


@dataclass(frozen=True)
class References:
    """The bibliography of what a report cites, as its citation style sets it, under `heading`. Make one with
    `tb.references`; this type is for annotations."""

    heading: str | None


def references(*, heading: str | None = "References") -> References:
    """The bibliography of what the report cites, in its citation style (`Report(..., bibliography=...,
    citation_style=...)`): add it where the list belongs, after the text. Only what is cited appears. A kit's
    `[references]` sets the entries' size, the colour of their number and a hanging indent.

    >>> bibliography = references()

    Returns:
        The bibliography, to add to a report.

    Raises:
        InvalidError: `heading` is blank.
    """
    return References(None if heading is None else words("heading", heading))


def _label(label: str | None, kind: str) -> str | None:
    """`label` checked to be a name of `kind` (`eq`, `fig`, `tbl`): its prefix says what it names."""
    if label is None:
        return None
    if LABEL.fullmatch(label) is None or not label.startswith(f"{kind}:"):
        raise InvalidError(
            f"label {label!r}: write {kind}: and a name of letters, digits, _ and -, such as {kind}:mesh"
        )
    return label


@dataclass(frozen=True)
class PageBreak:
    """The end of a report's page: what follows starts the next. Make one with `tb.page_break`; this type is for
    annotations."""


def page_break() -> PageBreak:
    """The end of a page: what a report adds after it starts the next page (in a PDF, in Word, and when an HTML page is
    printed). Two in a row, or one at the end, leave no empty page. A summary is one page: a break in it is a problem.

    >>> glossary = (page_break(), "## Glossary", "**Berth**: a ship's place at the quay.")  # r.add(*glossary)

    Returns:
        The page break, to add to a report.
    """
    return PageBreak()


Block = (
    Text | Note | Metric | Metrics | Card | Columns | Table | FigureBlock | Image | Equation | References | PageBreak
)
"""Everything a document holds."""


@dataclass(frozen=True)
class Front:
    """What a document's title block shows: its title and, when given, a subtitle, an author and a date."""

    title: str
    subtitle: str | None = None
    author: str | None = None
    date: str | None = None
    footer: str | None = None
    """A deck's line at the foot of every slide (a report has none)."""

    @property
    def byline(self) -> tuple[tuple[str, ...], ...]:
        """The lines under the title that say who and when, each the parts it holds, to be set a gap apart. The author
        and the date share a line, unless the author has lines of its own (a byline with its affiliations): then each
        stays a line and the date is a line after them."""
        if self.author is not None and "\n" in self.author:
            lines = [(line,) for line in self.author.split("\n")]
            return (*lines, (self.date,)) if self.date is not None else tuple(lines)
        shared = tuple(part for part in (self.author, self.date) if part is not None)
        return (shared,) if shared else ()


def front(
    title: str,
    *,
    subtitle: str | None = None,
    author: str | None = None,
    date: str | None = None,
    footer: str | None = None,
) -> Front:
    """A title block's content, each part shown as written (a date too: no clock is read).

    Returns:
        The title block's content.

    Raises:
        InvalidError: a part is blank.
        TypeError: a part is not text (a `datetime.date`: write it as it should read, such as "October 2026").
    """
    return Front(
        words("title", title),
        subtitle=None if subtitle is None else words("subtitle", subtitle),
        author=None if author is None else words("author", author),
        date=None if date is None else words("date", date),
        footer=None if footer is None else words("footer", footer),
    )


def prose(block: "Block | Prose") -> Iterator[Paragraph | Heading]:
    """Every paragraph and heading in `block`, nested ones included (in lists, quotes, notes, cards, columns).

    Yields:
        Each paragraph and heading, in order.
    """
    parts: Sequence[Block | Prose]
    match block:
        case Paragraph() | Heading():
            yield block
            return
        case Text() | Quote():
            parts = block.content
        case Note() | Card():
            parts = (block.body,)
        case Columns():
            parts = block.items
        case ListBlock():
            parts = [part for item in block.items for part in item]
        case _:
            parts = ()
    for part in parts:
        yield from prose(part)


def shown(block: "Block | Prose", *, depth: int = 0) -> Iterator[str]:
    """Every text `block` shows, nested ones included: its prose, code, titles, captions, cells, metrics, a bullet
    list's markers (`MARKERS`, by `depth`: how many lists enclose `block`). Not an image's alt text (read, not drawn)
    nor what a figure draws (the figure says that itself).

    Yields:
        Each text, in order.
    """
    own: Sequence[str | None] = ()
    parts: Sequence[Block | Prose] = ()
    match block:
        case Paragraph() | Heading():
            label = block.entry or () if isinstance(block, Paragraph) else ()
            own = ("".join(run.text for run in (*label, *block.runs)),)
            parts = [paragraph for run in block.runs if run.footnote for paragraph in run.footnote.body]
        case CodeBlock():
            own = (block.code,)
        case Text() | Quote():
            parts = block.content
        case ListBlock():
            own = () if block.ordered else (MARKERS[depth % len(MARKERS)],)
            parts = [part for item in block.items for part in item]
        case Note() | Card():
            own, parts = (block.title,), (block.body,)
        case Metric():
            own = (block.value, block.label, block.change)
        case Metrics() | Columns():
            parts = block.items
        case Table():
            own = (*block.columns, *(cell for row in block.rows for cell in row), block.caption)
        case FigureBlock() | Image():
            own = (block.caption,)
        case References():
            own = (block.heading,)
    yield from (text for text in own if text is not None)
    for part in parts:
        yield from shown(part, depth=depth + isinstance(block, ListBlock))


def with_notes(runs: Iterable[Run]) -> Iterator[Run]:
    """`runs`, each footnote mark followed by the runs of its note.

    Yields:
        Each run, in reading order.
    """
    for run in runs:
        yield run
        if run.footnote is not None:
            for paragraph in run.footnote.body:
                yield from with_notes(paragraph.runs)


def math_in(block: "Block | Prose") -> Iterator[tuple[str, bool]]:
    """Every equation `block` holds, nested ones included, as (source, display): its display equations, and the inline
    maths of its prose, its Markdown cells and its captions.

    Yields:
        Each, in order.
    """
    match block:
        case Equation():
            yield block.source, True
        case Table():
            yield from (
                (run.text, False)
                for row in block.rows
                for cell in row
                for run in with_notes(cell_runs(cell))
                if run.math
            )
            yield from _caption_maths(block.caption)
        case FigureBlock() | Image():
            yield from _caption_maths(block.caption)
        case Columns():
            for item in block.items:
                yield from math_in(item)
        case _:
            yield from ((run.text, False) for item in prose(block) for run in with_notes(item.runs) if run.math)


def _caption_maths(caption: str | None) -> Iterator[tuple[str, bool]]:
    """The inline maths of a caption, as `math_in` gives it."""
    if caption is not None:
        yield from ((run.text, False) for run in caption_runs(caption) if run.math)


LEADS_INTO = (Table, FigureBlock, Image, Equation)
"""What the paragraph just before it introduces, and so stays with (`kept`)."""


def kept(text: Text, after: "Block | None") -> tuple[bool, ...]:
    """Which items of `text` stay on the page of what follows them (`after`: the next block, None at the end): a
    paragraph that leads into it, ending with a colon or followed by a table, figure or image, as a heading does.

    Returns:
        A flag per item of `text.content`, in order.
    """
    followers = (*text.content[1:], after)
    return tuple(
        isinstance(item, Paragraph)
        and following is not None
        and ("".join(run.text for run in item.runs).rstrip().endswith(":") or isinstance(following, LEADS_INTO))
        for item, following in zip(text.content, followers, strict=True)
    )


def top_level(blocks: Iterable[Block]) -> int:
    """The level of the top heading among `blocks` (1 when they have none): headings below it step down from there.

    Returns:
        The level, 1 to 6.
    """
    return min((item.level for block in blocks for item in prose(block) if isinstance(item, Heading)), default=1)


type Filling = Text | Image | Metrics | tuple[Block, ...]
"""What fills a layout's area: Markdown for a text area and the deck's facts, an image, metrics, a body's items."""


@dataclass(frozen=True)
class Slide:
    """One slide of a deck: the layout that arranges it, its title (which names it, and shows where the layout has a
    `title` area), what fills each of the layout's other areas, and the speaker's notes."""

    layout: Layout
    title: str
    areas: Mapping[str, Filling]
    """The filled areas by name, in the layout's order; an optional area left empty is absent."""
    notes: Text | None = None

    @property
    def blocks(self) -> tuple[Block, ...]:
        """Every block on the slide, in its areas' order: the text of text areas and deck facts, images, metrics, a
        body's items."""
        return tuple(block for filling in self.areas.values() for block in _blocks(filling))

    def rewritten(self, blocks: Iterable[Block]) -> "Slide":
        """The slide with `blocks` in place of its own, taken in the order `blocks` lists them (one for each).

        Returns:
            The slide, its title, layout and notes as they were.
        """
        later = iter(blocks)
        areas: dict[str, Filling] = {}
        for name, filling in self.areas.items():
            areas[name] = (
                tuple(next(later) for _ in filling) if isinstance(filling, tuple) else cast(Filling, next(later))
            )
        return replace(self, areas=MappingProxyType(areas))


def _blocks(filling: Filling) -> tuple[Block, ...]:
    return filling if isinstance(filling, tuple) else (filling,)


def lines(*parts: str) -> Text:
    """Text that is `parts`, a paragraph each, shown as written (no Markdown).

    Returns:
        The text.
    """
    return Text(tuple(Paragraph((Run(part),)) for part in parts))


def as_block(item: object) -> Block:
    """`item` as a block: a block as it is, a string as `markdown(item)`, a chart or a `Figure` as `figure(item)`.

    Returns:
        The block.

    Raises:
        TypeError: anything else.
        InvalidError: a chart reads its data from a URL.
    """
    if isinstance(item, Block):
        return item
    if isinstance(item, str):
        return markdown(item)
    drawn = _figure(item)
    if drawn is None:
        raise TypeError(
            "expected a block (note, metric, metrics, card, columns, table, figure, image), Markdown text, a chart "
            f"or a figure, not {type(item).__name__}: {item!r}"
        )
    return FigureBlock(drawn)
