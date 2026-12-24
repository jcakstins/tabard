"""What a report's text refers to: numbered sections, figures, tables and equations, footnotes, the works it cites,
and the bibliography.

`resolve` takes a report's blocks in order and returns them with every `@eq:vm` and `[@norton1929]` written out as the
reader sees it, every labelled equation, figure and table (and, on request, every section) numbered, every footnote
counted, and `references()` turned into the bibliography. Writers get blocks that need nothing more: they never see a
reference.

Dependency direction: the describe layer, beside `source`. It imports `blocks`, `brand` (to measure a numbered list's
labels), `engine` and `errors`.
"""

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Literal

from . import engine
from .blocks import (
    CITATION,
    CROSS_REFERENCE,
    Block,
    Caption,
    Card,
    Cell,
    Citation,
    Columns,
    Equation,
    FigureBlock,
    Footnote,
    Heading,
    Image,
    ListBlock,
    Note,
    Paragraph,
    Prose,
    Quote,
    References,
    Run,
    Table,
    Text,
    Xref,
    caption_runs,
    top_level,
)
from .brand import Brand
from .errors import CitationError, InvalidError, unknown

__all__ = ["DEFAULT_STYLE", "Bibliography", "bibliography_of", "refuse", "refuse_shared_references", "resolve"]

DEFAULT_STYLE = "ieee"
"""The citation style of a report that names none: numbered, as in IEEE's journals."""
IN_TEXT = {"eq": "Eq.", "fig": "Fig.", "tbl": "Table", "sec": "Section"}
"""How a cross-reference names what it refers to: `@fig:mesh` reads "Fig. 1", `@eq:vm` "Eq. (1)", `@sec:method`
"Section 2"."""
NAMES = {"eq": {"eq", "equation"}, "fig": {"fig", "figure"}, "tbl": {"table", "tab"}, "sec": {"section", "sec"}}
"""The words a text puts before a reference that already starts with one of them: `IN_TEXT`'s, and their long and
short forms."""
CAPTION = {"fig": "Figure", "tbl": "Table"}
"""What a numbered caption starts with: "Figure 1. Mesh"."""
HEADING_LEVEL = 2
"""The level of the bibliography's heading: that of a section of a paper."""
ENTRY_GAP = 0.4
"""The space, in ems of an entry's text, between the widest number of a numbered list and the text beside it."""
MEASURED_SIZE = 100.0
"""The size in points a label is measured at: its width in ems is the width in points over this."""
REGULAR = 400
"""The weight a label is measured at: a style's numbers are plain."""


@dataclass(frozen=True)
class Bibliography:
    """A BibLaTeX file and the citation style a report sets it in."""

    text: str
    keys: tuple[str, ...]
    style: str
    """A bundled style's name, or with `xml` the text of a CSL file."""
    xml: bool
    numbers: str = "style"
    """How a numbered style's in-text numbers are set: the kit's `[citations] form`."""

    @classmethod
    def load(cls, file: str | Path, style: str = DEFAULT_STYLE, numbers: str = "style") -> "Bibliography":
        """The BibLaTeX file `file` and the style `style`: a name of a bundled CSL style (`ieee`, `apa`,
        `chicago-author-date`, `elsevier-harvard`, `elsevier-with-titles`, `vancouver`, `ama`, ...) or the path of a
        `.csl` file. `numbers` is the kit's `[citations] form`.

        Returns:
            The bibliography, checked: the file reads as BibLaTeX and the style exists.

        Raises:
            CitationError: no such file, a file that is not BibLaTeX or is too large, an unknown style (naming the
                close ones), or a CSL file that is not valid.
        """
        path = Path(file)
        if not path.is_file():
            raise CitationError(f"bibliography: no file at {path}")
        text = path.read_text(encoding="utf-8")
        keys = engine.bibliography_keys(text)
        if style.lower().endswith(".csl"):
            sheet = Path(style)
            if not sheet.is_file():
                raise CitationError(f"citation_style: no file at {sheet}")
            xml = sheet.read_text(encoding="utf-8")
            engine.cite(text, xml, [], xml=True)  # reads the style: a style that is not CSL fails here
            return cls(text, keys, xml, xml=True, numbers=numbers)
        names = engine.citation_styles()
        if style not in names:
            raise CitationError(unknown("citation_style", style, names))
        return cls(text, keys, style, xml=False, numbers=numbers)


def bibliography_of(
    bibliography: str | Path | None, citation_style: str | Path | None, numbers: str = "style"
) -> Bibliography | None:
    """The bibliography a `Report` or a `Deck` is given: `bibliography` read and set in `citation_style` (the default
    style without one), its numbers in the kit's `[citations] form` (`numbers`).

    Returns:
        The bibliography, checked; None when `bibliography` is None.

    Raises:
        InvalidError: `citation_style` without a `bibliography`.
        CitationError: as `Bibliography.load`.
    """
    if bibliography is None:
        if citation_style is not None:
            raise InvalidError("citation_style is given without a bibliography: Report(..., bibliography='refs.bib')")
        return None
    return Bibliography.load(bibliography, str(citation_style or DEFAULT_STYLE), numbers)


def resolve(
    blocks: Sequence[Block],
    bibliography: Bibliography | None,
    brand: Brand,
    *,
    section_numbers: bool = False,
    summary: int = 0,
    titled: bool = False,
) -> tuple[Block, ...]:
    """`blocks` with their references written out: numbers on labelled equations, figures and tables (a caption
    starts "Figure 1."), each `@eq:vm` as "Eq. (1)", each `[@key]` as the style sets it, `references()` as the
    bibliography (a numbered list's label column measured in `brand`'s body font), footnotes counted in the order the
    text reaches them; with `section_numbers`, headings numbered
    ("1", "1.1", counted from the top level) and each `@sec:method` as "Section 2"; the first `summary` blocks (a
    report's summary: its abstract) keep their headings as written; with `titled`, `references()` is the entries
    without its heading (a deck's slide is titled already).

    Returns:
        The blocks, none left with a reference in it.

    Raises:
        InvalidError: a label used twice, a reference to a label no block has (naming the close ones), a section
            reference without `section_numbers`, a numbered heading with no section above it, `references()` when
            nothing is cited.
        CitationError: a citation or `references()` in a report without a bibliography, or a citation of a key the
            bibliography lacks (naming the close ones).
    """
    sections: dict[str, str] | None = None
    if section_numbers:
        numbered, sections = _numbered_sections(blocks[summary:])
        blocks = (*blocks[:summary], *numbered)
    numbers = _numbered(blocks)
    cites: list[Citation] = []
    for block in blocks:
        _each_run(block, partial(_collect, found=cites))
    if cites or any(isinstance(block, References) for block in _flat(blocks)):
        cited = _cite(cites, bibliography, blocks)
    else:
        cited = None
    citations = iter(cited.citations) if cited else iter(())
    rewrite = _Rewrite(numbers, sections, citations, cited, brand, titled=titled)
    return tuple(rewrite.block(block) for block in blocks)


def refuse(blocks: Sequence[Block], where: str, plain: Iterable[str | None] = (), *, numbered: bool = False) -> None:
    """Refuse `blocks` that hold what only a report writes out: a citation, a cross-reference, a footnote, a label,
    `references()`; and the `plain` texts (a title, a footer: shown as written) that read as a citation or a
    cross-reference. With `numbered` (a deck's slides, which number and cite), only a footnote is refused, and
    `plain` is not read.

    Raises:
        InvalidError: naming the first, and that `where` (a deck's notes, a document) does not read it.
    """
    found: list[Run] = []
    for block in blocks:
        _each_run(block, partial(_collect_references, found=found, footnotes_only=numbered))
    if numbered:
        if found:
            raise InvalidError(f"a footnote is not read in {where}: footnotes belong to a Report")
        return
    named = [run.text or "a footnote" for run in found[:1]]
    named += [
        word[0] for text in plain if text and (word := re.search(f"{CITATION.pattern}|{CROSS_REFERENCE.pattern}", text))
    ][:1]
    named += [block.label for block in _labelled(blocks) if block.label][:1]
    named += ["references()" for block in _flat(blocks) if isinstance(block, References)][:1]
    if named:
        raise InvalidError(
            f"{named[0]!r}: not read in {where}: citations, cross-references, footnotes, labels and references() "
            "belong to a Report, which numbers and cites (maths, $x$ and equation(), work in it)"
        )


def refuse_shared_references(blocks: Sequence[Block]) -> None:
    """Refuse `references()` among other blocks, or inside columns: a list that may run over onto more slides fills its
    slide.

    Raises:
        InvalidError: `blocks` hold `references()` and anything else.
    """
    if any(isinstance(block, References) for block in _flat(blocks)) and not (
        len(blocks) == 1 and isinstance(blocks[0], References)
    ):
        raise InvalidError(
            "references() fills a slide: give the list a slide of its own, which runs over onto more slides when "
            "it is long"
        )


def _cite(cites: Sequence[Citation], bibliography: Bibliography | None, blocks: Sequence[Block]) -> engine.Cited:
    wanted = any(isinstance(block, References) for block in _flat(blocks))
    if bibliography is None:
        what = "a citation" if cites else "references()"
        raise CitationError(f"{what} needs a bibliography: Report(..., bibliography='refs.bib')")
    for cite in cites:
        for key, _ in cite.items:
            if key not in bibliography.keys:
                raise CitationError(unknown("citation key", key, bibliography.keys))
    if wanted and not cites:
        raise InvalidError("references() lists what the text cites, and nothing is cited: cite a work, [@key]")
    groups = [list(cite.items) for cite in cites]
    return engine.cite(
        bibliography.text, bibliography.style, groups, xml=bibliography.xml, numbers=bibliography.numbers
    )


def _flat(blocks: Sequence[Block]) -> Iterator[Block]:
    """Every block, those in columns after the columns."""
    for block in blocks:
        yield block
        if isinstance(block, Columns):
            yield from _flat(block.items)


def _labelled(blocks: Sequence[Block]) -> Iterator[Equation | FigureBlock | Image | Table]:
    for block in _flat(blocks):
        if isinstance(block, Equation | FigureBlock | Image | Table) and block.label is not None:
            yield block


def _numbered(blocks: Sequence[Block]) -> dict[str, int]:
    """The number of each label, counting equations, figures (and images) and tables apart, in document order.

    Returns:
        The number of each label.

    Raises:
        InvalidError: a label is on two blocks.
    """
    count = {"eq": 0, "fig": 0, "tbl": 0}
    numbers: dict[str, int] = {}
    for block in _labelled(blocks):
        label = block.label
        assert label is not None  # noqa: S101  (_labelled yields blocks with one)
        if label in numbers:
            raise InvalidError(f"label {label!r} is on two blocks: a label names one equation, figure or table")
        kind = label.partition(":")[0]
        count[kind] += 1
        numbers[label] = count[kind]
    return numbers


def _numbered_sections(blocks: Sequence[Block]) -> tuple[tuple[Block, ...], dict[str, str]]:
    """`blocks` with each heading of their text numbered ("1", "1.1", counted from the top level), and the number of
    each heading that has a `sec:` id. A heading that starts "Appendix", and every heading after it, is left as written.

    Returns:
        The blocks, and the number of each `sec:` id.

    Raises:
        InvalidError: a `sec:` id on two headings or on an appendix heading, or a heading with no heading above it to
            count within.
    """
    top = top_level(blocks)
    count = [0] * 6
    ids: dict[str, str] = {}
    in_appendix = False

    def number(item: Prose) -> Prose:
        nonlocal in_appendix
        if not isinstance(item, Heading):
            return item
        # an appendix is lettered by its author ("Appendix A", "A.1"), and what follows it is part of it
        in_appendix = in_appendix or re.match(r"Appendix\b", _plain(item.runs)) is not None
        if in_appendix:
            if item.id is not None and item.id.startswith("sec:"):
                raise InvalidError(
                    f"{item.id!r} is on an appendix heading, which is not numbered: write its letter in the heading"
                )
            return item
        depth = item.level - top
        if depth and not count[depth - 1]:
            raise InvalidError(
                f"the heading {_plain(item.runs)!r} has no level {item.level - 1} heading above it to count in"
            )
        count[depth] += 1
        count[depth + 1 :] = [0] * (5 - depth)
        label = ".".join(map(str, count[: depth + 1]))
        if item.id is not None and item.id.startswith("sec:"):
            if item.id in ids:
                raise InvalidError(f"label {item.id!r} is on two headings: a label names one section")
            ids[item.id] = label
        return replace(item, runs=(Run(f"{label} "), *item.runs))

    def block(item: Block) -> Block:
        match item:
            case Text():
                return replace(item, content=tuple(number(one) for one in item.content))
            case Columns():
                return replace(item, items=tuple(block(one) for one in item.items))
        return item

    return tuple(block(item) for item in blocks), ids


def _plain(runs: Iterable[Run]) -> str:
    return "".join(run.text for run in runs)


def _collect(runs: tuple[Run, ...], found: list[Citation]) -> tuple[Run, ...]:
    """Adds the citations of `runs` to `found`, those in a footnote where its mark stands."""
    for run in runs:
        if isinstance(run.ref, Citation):
            found.append(run.ref)
        if run.footnote is not None:
            for item in run.footnote.body:
                _each_run(item, partial(_collect, found=found))
    return runs


def _collect_references(runs: tuple[Run, ...], found: list[Run], *, footnotes_only: bool) -> tuple[Run, ...]:
    found.extend(run for run in runs if run.footnote is not None or (run.ref is not None and not footnotes_only))
    return runs


def _each_run[B: (Block | Prose)](block: B, change: Callable[[tuple[Run, ...]], tuple[Run, ...]]) -> B:
    """`block` with `change` applied to every tuple of runs in it (a paragraph's, a heading's, a Markdown cell's), in
    the order of the page.

    Returns:
        The block, changed.
    """
    match block:
        case Paragraph() | Heading():
            return replace(block, runs=change(block.runs))
        case Text() | Quote():
            return replace(block, content=tuple(_each_run(item, change) for item in block.content))
        case ListBlock():
            return replace(block, items=tuple(tuple(_each_run(item, change) for item in one) for one in block.items))
        case Note() | Card():
            return replace(block, body=_each_run(block.body, change))
        case Columns():
            return replace(block, items=tuple(_each_run(item, change) for item in block.items))
        case Table():
            rows = tuple(tuple(_cell(item, change) for item in row) for row in block.rows)
            return replace(block, rows=rows, caption=_caption(block.caption, change))
        case FigureBlock() | Image():
            return replace(block, caption=_caption(block.caption, change))
    return block


def _caption(caption: str | None, change: Callable[[tuple[Run, ...]], tuple[Run, ...]]) -> Caption | None:
    """A caption with `change` applied to its runs: plain text, as a caption always was, and its inline maths."""
    if caption is None:
        return None
    return _joined(change(caption_runs(caption)))


def _joined(runs: tuple[Run, ...]) -> Caption:
    """`runs` as a caption: each run plain text or maths (a citation's style marks are left off), its text as it was
    typed, `$..$` round each equation.

    Returns:
        The caption.
    """
    plain = tuple(Run(run.text, math=run.math) for run in runs)
    return Caption("".join(f"${run.text}$" if run.math else run.text for run in plain), plain)


def _cell(cell: str, change: Callable[[tuple[Run, ...]], tuple[Run, ...]]) -> str:
    if isinstance(cell, Cell) and cell.runs is not None:
        return Cell(cell, cell.tone, strong=cell.strong, runs=change(cell.runs))
    return cell


class _Rewrite:
    """Writes the references of blocks out, taking the rendered citations in the order the blocks list them."""

    def __init__(
        self,
        numbers: dict[str, int],
        sections: dict[str, str] | None,
        citations: Iterator[tuple[engine.Piece, ...]],
        cited: engine.Cited | None,
        brand: Brand,
        *,
        titled: bool,
    ) -> None:
        self.titled = titled
        self.brand = brand
        self.numbers = numbers
        self.sections = sections
        self.citations = citations
        self.cited = cited
        self.notes = 0

    def block(self, block: Block) -> Block:
        match block:
            case Equation() if block.label is not None:
                return replace(block, number=self.numbers[block.label])
            case References():
                return self.bibliography(block)
            case Columns():
                return replace(block, items=tuple(self.block(item) for item in block.items))
        changed = _each_run(block, self.runs)
        assert isinstance(changed, Block)  # noqa: S101  (a block stays one)
        if isinstance(changed, FigureBlock | Image | Table) and changed.label is not None:
            kind, number = changed.label.partition(":")[0], self.numbers[changed.label]
            prefix = (Run(f"{CAPTION[kind]} {number}."),)
            rest = (Run(" "), *caption_runs(changed.caption)) if changed.caption else ()
            return replace(changed, caption=_joined(prefix + rest))
        return changed

    def runs(self, runs: tuple[Run, ...]) -> tuple[Run, ...]:
        written: list[Run] = []
        for run in runs:
            match run.ref:
                case Citation():
                    written.extend(self.cite(run, next(self.citations)))
                case Xref():
                    self.doubled(written, run.ref.label)
                    written.append(replace(run, text=self.xref(run.ref.label), ref=None))
                case _ if run.footnote is not None:
                    self.notes += 1
                    body = tuple(_each_run(item, self.runs) for item in run.footnote.body)
                    written.append(replace(run, footnote=Footnote(body, self.notes)))
                case _:
                    written.append(run)
        return tuple(written)

    @staticmethod
    def doubled(before: Sequence[Run], label: str) -> None:
        """Refuse a reference the text already names the kind of (`Table @tbl:fit`), which would read "Table Table 1".

        Raises:
            InvalidError: the word before the reference is what the reference starts with.
        """
        kind = label.partition(":")[0]
        word = re.search(r"(\w+)\W*$", before[-1].text) if before else None
        if word and word[1].casefold() in NAMES[kind]:
            raise InvalidError(
                f"{word[1]} @{label}: a reference already starts with {IN_TEXT[kind]!r} (it reads "
                f"{IN_TEXT[kind]!r} and its number), so {word[1]!r} before it says it twice: write @{label} alone"
            )

    def xref(self, label: str) -> str:
        kind = label.partition(":")[0]
        if kind == "sec":
            if self.sections is None:
                raise InvalidError(
                    f"{label!r}: sections are numbered when a report says so, Report(..., section_numbers=True); "
                    "a deck numbers none"
                )
            if label not in self.sections:
                raise InvalidError(unknown("label", label, self.sections))
            return f"{IN_TEXT[kind]} {self.sections[label]}"
        if label not in self.numbers:
            raise InvalidError(unknown("label", label, self.numbers))
        number = self.numbers[label]
        return f"{IN_TEXT[kind]} ({number})" if kind == "eq" else f"{IN_TEXT[kind]} {number}"

    @staticmethod
    def cite(run: Run, pieces: Sequence[engine.Piece]) -> Iterator[Run]:
        """The pieces of a citation as runs, set in the style of the text around it (a citation in a strong word)."""
        for piece in pieces:
            yield replace(
                _run(piece),
                strong=run.strong or piece.strong,
                emphasis=run.emphasis or piece.emphasis,
                link=piece.link or run.link,
            )

    def bibliography(self, block: References) -> Text:
        assert self.cited is not None  # noqa: S101  (resolve cites before it rewrites a References)
        labels = [tuple(_run(piece) for piece in label) for _, label, _ in self.cited.references]
        column = _column(self.brand, labels)
        entries = tuple(
            Paragraph(tuple(_run(p) for p in body), entry=label, column=column if label else 0.0)
            for label, (_, _, body) in zip(labels, self.cited.references, strict=True)
        )
        heading = () if block.heading is None or self.titled else (Heading(HEADING_LEVEL, (Run(block.heading),)),)
        return Text((*heading, *entries))


def _column(brand: Brand, labels: Sequence[tuple[Run, ...]]) -> float:
    """The label column of a numbered list: the widest of `labels` as Typst sets it in `brand`'s body font, and a gap.

    Returns:
        The width in ems of the entries' text; 0 when no entry has a number.
    """
    texts = [text for text in ("".join(run.text for run in label) for label in labels) if text]
    if not texts:
        return 0.0
    family = brand.font("body").family
    widths = engine.measure([(text, family, MEASURED_SIZE, REGULAR) for text in texts], brand.font_files)
    return max(width for width, _ in widths) / MEASURED_SIZE + ENTRY_GAP


def _run(piece: engine.Piece) -> Run:
    """A piece of citation text as a run."""
    script: Literal["", "super", "sub"] = "super" if piece.script == "super" else "sub" if piece.script == "sub" else ""
    return Run(
        piece.text,
        strong=piece.strong,
        emphasis=piece.emphasis,
        link=piece.link,
        small_caps=piece.small_caps,
        script=script,
    )
