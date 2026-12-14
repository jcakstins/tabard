# The stub of the Rust extension `tabard._native._core` (crates/python). The documentation is the
# extension's own (`help(typeset)`); `tabard.engine` is its one caller.

from collections.abc import Mapping, Sequence
from os import PathLike
from pathlib import Path
from typing import final

__all__ = [
    "Document",
    "bibliography_keys",
    "check_math",
    "citation_styles",
    "cite",
    "equations",
    "font_characters",
    "font_info",
    "gif",
    "installed",
    "mathml",
    "measure",
    "parse_markdown",
    "picture",
    "preview",
    "typeset",
    "uncovered",
    "web_font",
]

# a Markdown node: (kind, text, attrs, children)
type _Node = tuple[str, str, dict[str, str | int | bool], list[_Node]]

@final
class Document:
    @property
    def pages(self) -> int: ...
    @property
    def warnings(self) -> list[str]: ...
    def pdf(self) -> bytes: ...
    def png(self, ppi: float) -> list[bytes]: ...
    def svg(self) -> list[str]: ...
    def query(self, expression: str) -> str: ...

def typeset(entry: str, files: Mapping[str, bytes], fonts: Sequence[str | PathLike[str]]) -> Document: ...
def measure(
    texts: Sequence[tuple[str, str, float, int]], fonts: Sequence[str | PathLike[str]]
) -> list[tuple[float, float]]: ...
def font_info(
    path: str | PathLike[str],
) -> tuple[str, list[int], int, bool, list[str], str, bool, int, int, int, bool]: ...
def installed(family: str, folders: Sequence[str | PathLike[str]]) -> list[Path]: ...
def parse_markdown(text: str) -> list[_Node]: ...
def uncovered(texts: Sequence[str], fonts: Sequence[str | PathLike[str]]) -> list[str]: ...
def web_font(path: str | PathLike[str], text: str) -> bytes: ...
def font_characters(data: bytes) -> str: ...
def picture(svg: str, fonts: Sequence[str | PathLike[str]], ppi: float) -> tuple[str, bytes]: ...
def preview(pdf: bytes, ppi: float) -> list[bytes]: ...
def gif(frames: Sequence[str], delays_ms: Sequence[int], fonts: Sequence[str | PathLike[str]], ppi: float) -> bytes: ...
def check_math(source: str) -> None: ...
def equations(
    items: Sequence[tuple[str, bool]],
    font: str,
    size: float,
    ink: str,
    pad: tuple[float, float],
    fonts: Sequence[str | PathLike[str]],
) -> list[str]: ...
def mathml(items: Sequence[tuple[str, bool]], fonts: Sequence[str | PathLike[str]]) -> tuple[str, list[str | None]]: ...
def citation_styles() -> list[str]: ...
def bibliography_keys(bibliography: str) -> list[str]: ...

# a piece of citation text: (text, strong, emphasis, small caps, script "" | "super" | "sub", link)
type _Piece = tuple[str, bool, bool, bool, str, str | None]

def cite(
    bibliography: str, style: str, xml: bool, citations: Sequence[Sequence[tuple[str, str | None]]]
) -> tuple[list[list[_Piece]], list[tuple[str, list[_Piece], list[_Piece]]]]: ...
