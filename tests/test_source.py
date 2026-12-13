"""`as_blocks`: Markdown text as the blocks it holds, and the cells and refusals of its pipe tables."""

import pytest

import tabard as tb
from tabard.blocks import FigureBlock, Table, Text
from tabard.errors import InvalidError
from tabard.source import as_blocks

TABLE = "| Branch | Visits |\n|---|--:|\n| Mill | 410 |\n| East | 1,365 |"
MERMAID = "```mermaid\nflowchart LR\n  a --> b\n```"


@pytest.mark.parametrize(
    ("source", "kinds"),
    [
        pytest.param("Just words.", [Text], id="prose alone is one text"),
        pytest.param("", [], id="a blank string holds nothing"),
        pytest.param(f"Intro.\n\n{TABLE}\n\nOutro.", [Text, Table, Text], id="a table splits the prose around it"),
        pytest.param(f"{TABLE}\n\n{MERMAID}", [Table, FigureBlock], id="a table and a fence, no prose"),
        pytest.param("```python\nprint(1)\n```", [Text], id="another fence stays code in the text"),
        pytest.param("| a | b |", [Text], id="a header with no rule is text"),
    ],
)
def test_text_is_cut_at_its_tables_and_its_mermaid_fences(source, kinds):
    assert [type(block) for block in as_blocks(source)] == kinds


def test_a_pipe_table_is_a_table_of_inline_markdown_cells():
    [block] = as_blocks("| Branch | `Visits` |\n|---|--:|\n| **Mill** | 410 |\n| East | 1,365 |")
    assert isinstance(block, Table)
    assert (block.columns, block.rows) == (("Branch", "Visits"), (("Mill", "410"), ("East", "1,365")))
    assert block.numeric == (False, True)


def test_a_row_with_too_few_or_too_many_cells_has_the_headers_cells():
    [block] = as_blocks("| a | b |\n|---|---|\n| 1 |\n| 1 | 2 | 3 |")
    assert isinstance(block, Table)
    assert block.rows == (("1", ""), ("1", "2"))


def test_anything_but_text_is_the_block_it_is():
    note = tb.note("x")
    assert as_blocks(note) == (note,)


@pytest.mark.parametrize(
    ("source", "named"),
    [
        pytest.param("- item\n\n  | a |\n  |---|\n  | 1 |", "stands in a document of its own", id="in a list"),
        pytest.param("> | a |\n> |---|\n> | 1 |", "stands in a document of its own", id="in a quote"),
    ],
)
def test_a_table_that_cannot_stand_is_refused(source, named):
    with pytest.raises(InvalidError, match=named):
        as_blocks(source)


def test_a_markdown_cell_is_one_paragraph_of_inline_text():
    with pytest.raises(InvalidError, match="one paragraph of inline text"):
        tb.table([["- a list"]], columns=["x"], markdown=True)
