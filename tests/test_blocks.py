"""The content model: each block function makes a frozen value or raises at once, naming the argument, the value and
what is allowed; Markdown becomes tabard's own model of prose and styled runs.

Expected Markdown models are written by hand from the CommonMark rules, never produced by the code under test.
"""

import dataclasses
from pathlib import Path

import pytest

import tabard as tb
from tabard import InvalidError, MarkdownError
from tabard.blocks import (
    Card,
    CodeBlock,
    Columns,
    FigureBlock,
    Heading,
    ListBlock,
    Metric,
    Note,
    Paragraph,
    Quote,
    Rule,
    Run,
    Table,
    Text,
    as_block,
    caption_runs,
    cell_look,
    markdown,
    shown,
)


class Box:
    """A figure as any caller could write one: it draws itself as an empty SVG."""

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        return tb.Drawing(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="10pt"/>')


def text(*runs: Run) -> Text:
    """One paragraph of `runs`."""
    return Text((Paragraph(runs),))


# --- Markdown ---------------------------------------------------------------------------------------------------------

MARKDOWN = {
    "plain text is one run": ("Hello", text(Run("Hello"))),
    "styles become runs": (
        "**a** *b* `c` [d](https://example.test/d)",
        text(
            Run("a", strong=True),
            Run(" "),
            Run("b", emphasis=True),
            Run(" "),
            Run("c", code=True),
            Run(" "),
            Run("d", link="https://example.test/d"),
        ),
    ),
    "styles nest": ("**bold *both***", text(Run("bold ", strong=True), Run("both", strong=True, emphasis=True))),
    "a hard break is a run of its own, a newline": (
        "one  \ntwo\\\n**x**",
        text(Run("one"), Run("\n"), Run("two"), Run("\n"), Run("x", strong=True)),
    ),
    "a soft break is a space": ("one\ntwo", text(Run("one two"))),
    "raw HTML stays literal text": ("Vec<u8> and <b>x</b>", text(Run("Vec<u8> and <b>x</b>"))),
    "a heading keeps its level and id": (
        "## Method {#method}",
        Text((Heading(2, (Run("Method"),), "method"),)),
    ),
    "a heading without an id has none": ("# Title", Text((Heading(1, (Run("Title"),), None),))),
    "a bulleted list holds its items": (
        "- one\n- two",
        Text((ListBlock(False, ((Paragraph((Run("one"),)),), (Paragraph((Run("two"),)),))),)),
    ),
    "a numbered list is ordered": ("1. first", Text((ListBlock(True, ((Paragraph((Run("first"),)),),)),))),
    "a quote holds prose": ("> said", Text((Quote((Paragraph((Run("said"),)),)),))),
    "a fenced code block keeps its language": ("```python\nx = 1\n```", Text((CodeBlock("x = 1", "python"),))),
    "a code block without a language has none": ("```\nx\n```", Text((CodeBlock("x", None),))),
    "a code block keeps its inner lines": ("```\na\n\nb\n```", Text((CodeBlock("a\n\nb", None),))),
    "a rule": ("---", Text((Rule(),))),
    "paragraphs follow each other": ("a\n\nb", Text((Paragraph((Run("a"),)), Paragraph((Run("b"),))))),
}


@pytest.mark.parametrize(("source", "expected"), MARKDOWN.values(), ids=MARKDOWN.keys())
def test_markdown_becomes_tabards_own_model(source, expected):
    assert markdown(source) == expected


SHOWN_MARKERS = {
    "a flat bullet list": ("- a\n- b", ["a", "b"], ["\u2022"]),
    "each level a marker, in turn": ("- a\n  - b\n    - c", ["a", "b", "c"], ["\u2022", "\u2013", "\u00b7"]),
    "the markers cycle": (
        "- a\n  - b\n    - c\n      - d",
        ["a", "b", "c", "d"],
        ["\u2022", "\u2013", "\u00b7", "\u2022"],
    ),
    "a numbered list has none": ("1. a\n2. b", ["a", "b"], []),
    "a bullet list in a numbered one is a level down": ("1. a\n   - b", ["a", "b"], ["\u2013"]),
}


@pytest.mark.parametrize(("source", "words", "markers"), SHOWN_MARKERS.values(), ids=SHOWN_MARKERS.keys())
def test_a_bullet_lists_markers_are_text_it_shows_a_level_each(source, words, markers):
    """So `lint` and `save` name a marker a kit's fonts lack as they name any other character."""
    found = list(shown(markdown(source)))
    assert [text for text in found if text in words] == words
    assert [text for text in found if text not in words] == markers


NOT_TEXT = {
    "an image, in favour of image()": ("![a chart](chart.png)", "image"),
    "a link a browser would run": ("[x](javascript:alert(1))", "javascript:"),
    "a link to a file": ("[x](file:///etc/passwd)", "file:"),
    "nesting deeper than a document's": ("> " * 100_000 + "deep", "nested"),
}


@pytest.mark.parametrize(("source", "named"), NOT_TEXT.values(), ids=NOT_TEXT.keys())
def test_what_text_cannot_hold_is_refused_naming_it(source, named):
    with pytest.raises(MarkdownError, match=named):
        markdown(source)


# --- blocks -----------------------------------------------------------------------------------------------------------


def test_a_note_holds_parsed_text_its_kind_and_title():
    assert tb.note("**Booked.**", kind="success", title="Decision") == Note(
        text(Run("Booked.", strong=True)), "success", "Decision"
    )
    assert tb.note("Plain").kind == "info"


def test_a_card_holds_a_title_and_parsed_text():
    assert tb.card("Keep", "Cheap *today*") == Card("Keep", text(Run("Cheap "), Run("today", emphasis=True)))


def test_a_metric_keeps_its_text_as_written():
    assert tb.metric("280 ms", "p95", change="-40 ms") == Metric("280 ms", "p95", "-40 ms")
    assert tb.metric("5,000", "users").change is None


def test_metrics_make_a_row():
    row = tb.metrics(tb.metric("1", "a"), tb.metric("2", "b"))
    assert [item.value for item in row.items] == ["1", "2"]


ROWS: list[dict[str, object]] = [{"users": 1000, "p95": 180}, {"users": 5000, "p95": 280}]


class Frame:
    """What a pandas DataFrame offers: its rows as records."""

    def to_dict(self, orient: str) -> list[dict[str, object]]:
        assert orient == "records"
        return ROWS


@pytest.mark.parametrize(
    ("rows", "columns", "expected"),
    [
        pytest.param(ROWS, None, (("users", "p95"), (("1000", "180"), ("5000", "280"))), id="dicts give their keys"),
        pytest.param(ROWS, ["p95"], (("p95",), (("180",), ("280",))), id="columns= picks and orders keys"),
        pytest.param([[1, None]], ["a", "b"], (("a", "b"), (("1", ""),)), id="lists with columns=; None is empty"),
        pytest.param(Frame(), None, (("users", "p95"), (("1000", "180"), ("5000", "280"))), id="a frame's records"),
    ],
)
def test_a_table_takes_dicts_lists_or_a_frame(rows, columns, expected):
    made = tb.table(rows, columns=columns, caption="Latency")
    assert (made.columns, made.rows, made.caption) == (*expected, "Latency")


@pytest.mark.parametrize(
    ("cells", "numeric"),
    [
        pytest.param(["£55", "£1,608.00", "£69.00"], True, id="a leading pound sign"),
        pytest.param(["-€3.50", "€12.00"], True, id="a sign before the euro sign"),
        pytest.param(["€-3.50", "€12.00"], True, id="a sign after the euro sign"),
        pytest.param(["$12k", "$3k"], True, id="a thousands suffix"),
        pytest.param(["55 €", "1 608,00 €"], True, id="a trailing currency sign"),
        pytest.param(["₹4,000", "₹12"], True, id="a rupee sign"),
        pytest.param(["£55", ""], True, id="an empty cell does not matter"),
        pytest.param(["£55", "n/a"], False, id="a word in the column"),
        pytest.param(["£", "£"], False, id="a sign with no amount"),
        pytest.param(["£55", "Total"], False, id="a label in the amount column"),
    ],
)
def test_a_column_of_amounts_with_a_currency_sign_is_numeric(cells, numeric):
    assert tb.table([[cell] for cell in cells], columns=["Amount"]).numeric == (numeric,)


def test_a_cell_keeps_its_tone_and_strength_in_a_table_and_reads_as_its_text():
    late = tb.cell("Late", tone="danger", strong=True)
    made = tb.table([[late, 3], ["Early", 4]], columns=["state", "n"])
    assert made.rows == (("Late", "3"), ("Early", "4"))  # as text it is its text: columns still align by it
    assert (cell_look(made.rows[0][0]), cell_look(made.rows[1][0])) == (("danger", True), (None, False))


def test_a_cell_names_a_tone_the_brand_has():
    with pytest.raises(InvalidError, match="tone 'red' is not one of 'accent'"):
        tb.cell("x", tone="red")  # type: ignore[arg-type]  # the point: a wrong value raises at once


def test_a_figure_takes_anything_that_draws_itself():
    drawing = Box()
    assert tb.figure(drawing, caption="Flow") == FigureBlock(drawing, "Flow")


def test_an_image_needs_a_file_and_alt_text(tmp_path):
    photo = tmp_path / "team.PNG"
    photo.write_bytes(b"\x89PNG")
    made = tb.image(photo, alt="The team at the offsite")
    assert (made.path, made.alt) == (photo, "The team at the offsite")


@pytest.mark.parametrize(
    ("arguments", "error", "message"),
    [
        pytest.param({"x": 1.2}, InvalidError, "marker '1': x is 1.2, outside 0 to 1", id="x past the right edge"),
        pytest.param({"y": -0.1}, InvalidError, "marker '1': y is -0.1, outside 0 to 1", id="y above the top edge"),
        pytest.param(
            {"target": (0.5, 2)}, InvalidError, "marker '1': target y is 2, outside 0 to 1", id="a target off the image"
        ),
        pytest.param({"target": (0.5,)}, TypeError, "marker '1': target is an \\(x, y\\) pair", id="a target of one"),
        pytest.param(
            {"x": "0.5"}, TypeError, "marker '1': x is a share of the image from 0 to 1, not '0.5'", id="text"
        ),
        pytest.param({"label": " "}, InvalidError, "label is blank", id="a blank label"),
        pytest.param(
            {"label": "1234"}, InvalidError, "marker '1234': label '1234' is longer than 3", id="a long label"
        ),
        pytest.param({"note": ""}, InvalidError, "note is blank", id="a blank note"),
    ],
)
def test_a_marker_is_checked_when_it_is_made_and_the_error_names_it(arguments, error, message):
    with pytest.raises(error, match=message):
        tb.marker(**{"x": 0.5, "y": 0.5, "label": "1", "note": "Trachea"} | arguments)


@pytest.mark.parametrize("edge", [0, 1, 0.0, 1.0], ids=str)
def test_a_marker_may_sit_on_the_edge_of_the_image(edge):
    made = tb.marker(x=edge, y=edge, label="A", note="Corner")
    assert (made.x, made.y) == (edge, edge)


def test_an_image_keeps_its_markers_in_order_and_refuses_a_label_twice(tmp_path):
    photo = tmp_path / "scan.png"
    photo.write_bytes(b"\x89PNG")
    first, second = (tb.marker(x=n / 4, y=0.5, label=str(n), note=f"Part {n}") for n in (1, 2))
    assert tb.image(photo, alt="A scan", markers=[second, first]).markers == (second, first)
    with pytest.raises(InvalidError, match="more than one marker is labelled '1'"):
        tb.image(photo, alt="A scan", markers=[first, first])
    with pytest.raises(TypeError, match="markers takes markers made by marker"):
        tb.image(photo, alt="A scan", markers=[(0.5, 0.5)])  # type: ignore[list-item]  # the point: a wrong value


def test_columns_turn_strings_and_figures_into_blocks():
    drawing = Box()
    made = tb.columns("Left *side*", drawing, tb.metric("1", "a"))
    assert made == Columns((text(Run("Left "), Run("side", emphasis=True)), FigureBlock(drawing), Metric("1", "a")))


def annotated_blocks(
    photo: Path,
) -> tuple[
    tb.Note,
    tb.Metric,
    tb.Metrics,
    tb.Card,
    tb.Table,
    tb.Cell,
    tb.FigureBlock,
    tb.Image,
    tb.Columns,
    tb.Equation,
    tb.References,
    tb.PageBreak,
]:
    """A caller's helper, annotated with the exported types: mypy fails this file when `tabard` lacks one or a `tb.*`
    function returns another type."""
    keep = tb.metric("1", "a")
    return (
        tb.note("text"),
        keep,
        tb.metrics(keep),
        tb.card("Keep", "text"),
        tb.table([{"a": "1"}]),
        tb.cell("1"),
        tb.figure(Box()),
        tb.image(photo, alt="The team"),
        tb.columns("one", "two"),
        tb.equation("x^2"),
        tb.references(),
        tb.page_break(),
    )


def test_each_block_function_returns_an_instance_of_the_type_tabard_exports(tmp_path):
    photo = tmp_path / "team.png"
    photo.write_bytes(b"\x89PNG")
    exported = (
        tb.Note,
        tb.Metric,
        tb.Metrics,
        tb.Card,
        tb.Table,
        tb.Cell,
        tb.FigureBlock,
        tb.Image,
        tb.Columns,
        tb.Equation,
        tb.References,
        tb.PageBreak,
    )
    made = annotated_blocks(photo)
    assert [type(block) for block in made] == list(exported)
    assert {kind.__name__ for kind in exported} <= set(tb.__all__)


@pytest.mark.parametrize(
    "item",
    [
        pytest.param(tb.metric("1", "a"), id="a block is kept"),
        pytest.param(Table(("a",), (("1",),)), id="any block type is kept"),
    ],
)
def test_as_block_keeps_a_block_as_it_is(item):
    assert as_block(item) is item


def test_blocks_are_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        tb.metric("1", "a").value = "2"  # type: ignore[misc]  # the point: a frozen field refuses assignment


# --- the error contract: a wrong argument raises at once -------------------------------------------------------------

REFUSED = {
    "a misspelt note kind names the closest": (
        lambda: tb.note("x", kind="warn"),
        InvalidError,
        "kind 'warn' is not one of 'danger', 'info', 'success', 'warning'; did you mean 'warning'",
    ),
    "a blank note": (lambda: tb.note("  "), InvalidError, "text is blank"),
    "a blank note title": (lambda: tb.note("x", title=""), InvalidError, "title is blank"),
    "a blank card title": (lambda: tb.card(" ", "x"), InvalidError, "title is blank"),
    "a blank metric value": (lambda: tb.metric("", "users"), InvalidError, "value is blank"),
    "a blank metric label": (lambda: tb.metric("1", ""), InvalidError, "label is blank"),
    "a blank metric change": (lambda: tb.metric("1", "a", change=" "), InvalidError, "change is blank"),
    "an empty row of metrics": (lambda: tb.metrics(), InvalidError, "at least one metric"),
    "a tuple for a metric": (
        lambda: tb.metrics(("1", "a")),  # type: ignore[arg-type]  # the point: a wrong type raises at once
        TypeError,
        "metric\\(value, label\\) items, not tuple",
    ),
    "a table without rows": (lambda: tb.table([]), InvalidError, "non-empty list"),
    "a misspelt column names the closest": (
        lambda: tb.table(ROWS, columns=["p59"]),
        InvalidError,
        "column 'p59' is not one of .*did you mean 'p95'",
    ),
    "rows with different keys": (
        lambda: tb.table([{"a": 1}, {"b": 2}]),
        InvalidError,
        "row 1 has keys \\['b'\\]; row 0 has \\['a'\\]",
    ),
    "lists without columns": (lambda: tb.table([[1, 2]]), InvalidError, "columns= is required"),
    "a row of the wrong length": (
        lambda: tb.table([[1, 2], [3]], columns=["a", "b"]),
        InvalidError,
        "row 1 must be a list of 2 cells",
    ),
    "a figure that cannot draw itself": (
        lambda: tb.figure("chart.png"),  # type: ignore[arg-type]  # the point: a wrong type raises at once
        TypeError,
        "draw\\(brand, mode, medium, width_pt, height_pt=None\\).*for an image file use image",
    ),
    "one column": (lambda: tb.columns("only"), InvalidError, "two items or more, not 1"),
    "a page break in a column": (
        lambda: tb.columns("a", tb.page_break()),
        InvalidError,
        "a page break cannot sit in a column",
    ),
    "a column that is not a block": (
        lambda: tb.columns("a", 42),  # type: ignore[arg-type]  # the point: a wrong type raises at once
        TypeError,
        "expected a block .*not int",
    ),
}


@pytest.mark.parametrize(("make", "error", "message"), REFUSED.values(), ids=REFUSED.keys())
def test_a_mistake_raises_at_once_naming_it(make, error, message):
    with pytest.raises(error, match=message):
        make()


@pytest.mark.parametrize(
    ("name", "alt", "message"),
    [
        pytest.param("team.png", " ", "alt is blank", id="blank alt text"),
        pytest.param("missing.png", "x", "image: no file at", id="a missing file"),
        pytest.param("team.gif", "x", "image suffix '.gif' is not one of", id="a kind tabard does not take"),
    ],
)
def test_an_image_is_checked_when_it_is_made(name, alt, message, tmp_path):
    for existing in ("team.png", "team.gif"):
        (tmp_path / existing).write_bytes(b"x")
    with pytest.raises(InvalidError, match=message):
        tb.image(tmp_path / name, alt=alt)


@pytest.mark.parametrize(
    ("make", "named"),
    [
        pytest.param(lambda: tb.equation(r"\frac{a}{b}"), ["LaTeX", "frac(a, b)"], id="a LaTeX fraction"),
        pytest.param(lambda: tb.equation(r"\sigma_{eq} = 3"), ["LaTeX", "`sigma`"], id="a LaTeX symbol"),
        pytest.param(lambda: tb.equation(r"a \cdot b"), ["LaTeX", "dot.op"], id="a command Typst would misread"),
        pytest.param(
            lambda: tb.equation(r"\frac{a}{b}", label="eq:ratio"), ["eq:ratio", "frac(a, b)"], id="the label is named"
        ),
        pytest.param(
            lambda: tb.Report("t").add("It lives 10$^4$ h in the test."), ["10$^4$ h", "base"], id="text around"
        ),
        pytest.param(
            lambda: tb.equation("sqrt(x, 3)", label="eq:cube"),
            ["eq:cube", "sqrt(x, 3)", "unexpected argument", "root(3, x)"],
            id="a call Typst cannot evaluate, named at the call, with the cube root",
        ),
        pytest.param(lambda: tb.equation("frac(a)"), ["frac(a)", "missing argument"], id="a missing argument"),
        pytest.param(
            lambda: tb.Report("t").add("The cube root is $sqrt(x, 3)$."), ["sqrt(x, 3)", "root(3, x)"], id="inline"
        ),
        pytest.param(lambda: tb.equation("bar(x)"), ["bar(x)", "macron(x)", "overline(x)"], id="a LaTeX accent"),
    ],
)
def test_maths_that_is_refused_says_where_it_is_and_for_latex_what_typst_writes(make, named):
    with pytest.raises(tb.MathError) as raised:
        make()
    message = str(raised.value)
    assert all(word in message for word in named), message
    assert "is not a math name" not in message


@pytest.mark.parametrize(
    ("caption", "runs"),
    [
        pytest.param("A caption.", [(False, "A caption.")], id="plain words"),
        pytest.param(
            "Figure 1: How a crossing is booked", [(False, "Figure 1: How a crossing is booked")], id="a colon"
        ),
        pytest.param(
            "Wall time (s) vs. n*log(n) [1]", [(False, "Wall time (s) vs. n*log(n) [1]")], id="marks that are not read"
        ),
        pytest.param(
            "*Not* emphasis, `not` code", [(False, "*Not* emphasis, `not` code")], id="Markdown stays as typed"
        ),
        pytest.param(
            "The scale stops at $10^(-4)$ and $Z$ is the factor.",
            [
                (False, "The scale stops at "),
                (True, "10^(-4)"),
                (False, " and "),
                (True, "Z"),
                (False, " is the factor."),
            ],
            id="inline maths, the original case",
        ),
        pytest.param("Costs $5 and $10", [(False, "Costs $5 and $10")], id="prices stay text"),
    ],
)
def test_a_caption_reads_inline_maths_and_nothing_else_of_markdown(caption, runs):
    assert [(run.math, run.text) for run in caption_runs(caption)] == runs


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda caption: tb.table([[1]], columns=["a"], caption=caption), id="a table"),
        pytest.param(lambda caption: tb.figure({"mark": "point"}, caption=caption), id="a figure"),
    ],
)
def test_a_caption_with_maths_that_is_not_maths_is_refused_where_it_is_given(make):
    with pytest.raises(tb.MathError, match="read"):
        make('Rate $read("x")$')
