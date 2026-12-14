"""What a report's text refers to: numbered figures, tables and equations, the works it cites, and the bibliography.

`resolve` takes a report's blocks in order and returns them with every `@eq:vm` and `[@norton1929]` written out as the
reader sees it, every labelled equation, figure and table numbered, and `references()` turned into the bibliography.
Writers get blocks that need nothing more: they never see a reference.

Dependency direction: the describe layer, beside `source`. It imports `blocks`, `engine` and `errors`.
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
    Card,
    Cell,
    Citation,
    Columns,
    Equation,
    FigureBlock,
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
)
from .errors import CitationError, InvalidError, unknown

__all__ = ["DEFAULT_STYLE", "Bibliography", "refuse", "resolve"]

DEFAULT_STYLE = "ieee"
"""The citation style of a report that names none: numbered, as in IEEE's journals."""
IN_TEXT = {"eq": "Eq.", "fig": "Fig.", "tbl": "Table"}
"""How a cross-reference names what it refers to: `@fig:mesh` reads "Fig. 1", `@eq:vm` "Eq. (1)"."""
CAPTION = {"fig": "Figure", "tbl": "Table"}
"""What a numbered caption starts with: "Figure 1. Mesh"."""
HEADING_LEVEL = 2
"""The level of the bibliography's heading: that of a section of a paper."""


@dataclass(frozen=True)
class Bibliography:
    """A BibLaTeX file and the citation style a report sets it in."""

    text: str
    keys: tuple[str, ...]
    style: str
    """A bundled style's name, or with `xml` the text of a CSL file."""
    xml: bool

    @classmethod
    def load(cls, file: str | Path, style: str = DEFAULT_STYLE) -> "Bibliography":
        """The BibLaTeX file `file` and the style `style`: a name of a bundled CSL style (`ieee`, `apa`,
        `chicago-author-date`, `elsevier-harvard`, `elsevier-with-titles`, ...) or the path of a `.csl` file.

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
            return cls(text, keys, xml, xml=True)
        names = engine.citation_styles()
        if style not in names:
            raise CitationError(unknown("citation_style", style, names))
        return cls(text, keys, style, xml=False)


def resolve(blocks: Sequence[Block], bibliography: Bibliography | None) -> tuple[Block, ...]:
    """`blocks` with their references written out: numbers on labelled equations, figures and tables (a caption
    starts "Figure 1."), each `@eq:vm` as "Eq. (1)", each `[@key]` as the style sets it, `references()` as the
    bibliography.

    Returns:
        The blocks, none left with a reference in it.

    Raises:
        InvalidError: a label used twice, a reference to a label no block has (naming the close ones), `references()`
            when nothing is cited.
        CitationError: a citation or `references()` in a report without a bibliography, or a citation of a key the
            bibliography lacks (naming the close ones).
    """
    numbers = _numbered(blocks)
    cites: list[Citation] = []
    for block in blocks:
        _each_run(block, partial(_collect, found=cites))
    if cites or any(isinstance(block, References) for block in _flat(blocks)):
        cited = _cite(cites, bibliography, blocks)
    else:
        cited = None
    citations = iter(cited.citations) if cited else iter(())
    rewrite = _Rewrite(numbers, citations, cited)
    return tuple(rewrite.block(block) for block in blocks)


def refuse(blocks: Sequence[Block], where: str, plain: Iterable[str | None] = ()) -> None:
    """Refuse `blocks` that hold what only a report writes out: a citation, a cross-reference, a label, `references()`;
    and the `plain` texts (a title, a footer: shown as written) that read as a citation or a cross-reference.

    Raises:
        InvalidError: naming the first, and that `where` (a deck, a document) has no numbers or bibliography.
    """
    found: list[Run] = []
    for block in blocks:
        _each_run(block, partial(_collect_references, found=found))
    named = [run.text for run in found[:1]]
    named += [
        word[0] for text in plain if text and (word := re.search(f"{CITATION.pattern}|{CROSS_REFERENCE.pattern}", text))
    ][:1]
    named += [block.label for block in _labelled(blocks) if block.label][:1]
    named += ["references()" for block in _flat(blocks) if isinstance(block, References)][:1]
    if named:
        raise InvalidError(
            f"{named[0]!r}: citations, cross-references, labels and references() belong to a Report, which numbers "
            f"and cites; {where} has neither (maths, $x$ and equation(), work in it)"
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
    return engine.cite(bibliography.text, bibliography.style, groups, xml=bibliography.xml)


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


def _collect(runs: tuple[Run, ...], found: list[Citation]) -> tuple[Run, ...]:
    found.extend(run.ref for run in runs if isinstance(run.ref, Citation))
    return runs


def _collect_references(runs: tuple[Run, ...], found: list[Run]) -> tuple[Run, ...]:
    found.extend(run for run in runs if run.ref is not None)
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


def _caption(caption: str | None, change: Callable[[tuple[Run, ...]], tuple[Run, ...]]) -> str | None:
    """A caption with `change` applied to its runs, read back as text: a caption is one plain line."""
    if caption is None:
        return None
    return "".join(run.text for run in change(caption_runs(caption)))


def _cell(cell: str, change: Callable[[tuple[Run, ...]], tuple[Run, ...]]) -> str:
    if isinstance(cell, Cell) and cell.runs is not None:
        return Cell(cell, cell.tone, strong=cell.strong, runs=change(cell.runs))
    return cell


class _Rewrite:
    """Writes the references of blocks out, taking the rendered citations in the order the blocks list them."""

    def __init__(
        self, numbers: dict[str, int], citations: Iterator[tuple[engine.Piece, ...]], cited: engine.Cited | None
    ) -> None:
        self.numbers = numbers
        self.citations = citations
        self.cited = cited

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
            caption = f"{CAPTION[kind]} {number}." + (f" {changed.caption}" if changed.caption else "")
            return replace(changed, caption=caption)
        return changed

    def runs(self, runs: tuple[Run, ...]) -> tuple[Run, ...]:
        written: list[Run] = []
        for run in runs:
            match run.ref:
                case Citation():
                    written.extend(self.cite(run, next(self.citations)))
                case Xref():
                    written.append(replace(run, text=self.xref(run.ref.label), ref=None))
                case _:
                    written.append(run)
        return tuple(written)

    def xref(self, label: str) -> str:
        if label not in self.numbers:
            raise InvalidError(unknown("label", label, self.numbers))
        kind = label.partition(":")[0]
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
        entries = tuple(
            Paragraph((*(_run(piece) for piece in label), *((Run(" "),) if label else ()), *(_run(p) for p in body)))
            for _, label, body in self.cited.references
        )
        heading = () if block.heading is None else (Heading(HEADING_LEVEL, (Run(block.heading),)),)
        return Text((*heading, *entries))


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
