"""`tabard.refs.resolve`: the numbers, cross-references and citations a report writes out, through the blocks a
user makes. The oracles are the reference guides of the styles (see crates/core/tests/it/citations.rs) and counting."""

import re
import zipfile
from pathlib import Path

import pytest

import tabard as tb
from tabard.blocks import (
    Equation,
    FigureBlock,
    Heading,
    Paragraph,
    Prose,
    Run,
    Table,
    Text,
    cell_runs,
    equation,
    markdown,
    references,
    table,
)
from tabard.drawing import Drawing
from tabard.errors import CitationError, InvalidError, MathError
from tabard.refs import Bibliography, resolve

BIB = """
@article{smith2010,
  author = {Smith, John A. J. and Doe, Jane and Lupton, Rob A.},
  title = {The art of writing a scientific article},
  journaltitle = {J. Sci. Commun.},
  volume = {163}, number = {2}, pages = {51--59}, date = {2010},
}
@article{adams2005,
  author = {Adams, Ann},
  title = {On the shape of creep curves},
  journaltitle = {J. Mat.}, volume = {7}, pages = {1--9}, date = {2005},
}
"""


class Square:
    """A figure that draws a square (the content model only holds it)."""

    def draw(self, brand, mode, medium, width_pt, height_pt=None):
        return Drawing('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>', (), ())


@pytest.fixture(scope="module")
def bib(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("bib") / "refs.bib"
    path.write_text(BIB, encoding="utf-8")
    return path


def runs(item: Prose) -> tuple[Run, ...]:
    """The runs of a paragraph or a heading."""
    assert isinstance(item, Paragraph | Heading)
    return item.runs


def read(blocks) -> str:
    """The text the blocks show, paragraph by paragraph."""
    return "\n".join(
        "".join(run.text for run in item.runs)
        for block in blocks
        for item in (block.content if isinstance(block, Text) else ())
        if isinstance(item, Paragraph)
    )


def test_a_labelled_equation_figure_and_table_are_numbered_apart_in_the_order_they_come():
    blocks = resolve(
        [
            equation("a = b", label="eq:one"),
            equation("c = d"),
            equation("e = f", label="eq:two"),
            table([{"x": 1}], caption="Results", label="tbl:results"),
            FigureBlock(Square(), "Mesh", "fig:mesh"),
        ],
        None,
    )
    equations = [block for block in blocks if isinstance(block, Equation)]
    assert [block.number for block in equations] == [1, None, 2]
    assert [block.tag for block in equations] == ["(1)", None, "(2)"]
    assert [block.caption for block in blocks if isinstance(block, Table | FigureBlock)] == [
        "Table 1. Results",
        "Figure 1. Mesh",
    ]


def test_a_cross_reference_reads_as_the_number_of_what_it_names():
    text = markdown("Using @eq:b in every element, see @fig:mesh and @tbl:results. Mail a@eq.example.")
    blocks = resolve(
        [
            text,
            equation("a = b", label="eq:a"),
            equation("c", label="eq:b"),
            FigureBlock(Square(), None, "fig:mesh"),
            table([{"x": 1}], label="tbl:results"),
        ],
        None,
    )
    assert read(blocks[:1]) == "Using Eq. (2) in every element, see Fig. 1 and Table 1. Mail a@eq.example."


def test_a_reference_to_no_label_names_it_and_the_close_ones():
    with pytest.raises(InvalidError, match=r"eq:vn.*eq:vm"):
        resolve([markdown("See @eq:vn."), equation("a", label="eq:vm")], None)


def test_a_label_on_two_blocks_is_refused():
    with pytest.raises(InvalidError, match="eq:a"):
        resolve([equation("a", label="eq:a"), equation("b", label="eq:a")], None)


@pytest.mark.parametrize(
    ("make", "label"),
    [
        pytest.param(lambda label: equation("a", label=label), "fig:a", id="an equation takes eq:"),
        pytest.param(lambda label: table([{"x": 1}], label=label), "eq:a", id="a table takes tbl:"),
        pytest.param(lambda label: equation("a", label=label), "eq:", id="a label has a name"),
        pytest.param(lambda label: equation("a", label=label), "eq:a b", id="a label has no spaces"),
    ],
)
def test_a_label_says_what_it_names(make, label):
    with pytest.raises(InvalidError, match="label"):
        make(label)


@pytest.mark.parametrize(
    ("style", "read_as"),
    [
        pytest.param("ieee", "A [1] and B [1], [2].", id="numbered by first citation, a group sorted by number"),
        pytest.param("apa", "A (Smith et al., 2010) and B (Adams, 2005; Smith et al., 2010).", id="author-date"),
    ],
)
def test_a_citation_in_text_reads_as_its_style_sets_it(bib, style, read_as):
    blocks = resolve([markdown("A [@smith2010] and B [@adams2005; @smith2010].")], Bibliography.load(bib, style))
    assert read(blocks) == read_as


def test_a_locator_is_printed_as_written(bib):
    blocks = resolve([markdown("See [@smith2010, p. 4].")], Bibliography.load(bib, "apa"))
    assert read(blocks) == "See (Smith et al., 2010, p. 4)."


def test_references_lists_what_is_cited_in_the_style_order_under_a_heading(bib):
    blocks = resolve([markdown("A [@smith2010], B [@adams2005]."), references()], Bibliography.load(bib, "ieee"))
    assert isinstance(blocks[1], Text)
    listed = blocks[1].content
    assert [type(item).__name__ for item in listed] == ["Heading", "Paragraph", "Paragraph"]
    assert runs(listed[0]) == (Run("References"),)
    texts = ["".join(run.text for run in runs(item)) for item in listed[1:]]
    assert texts[0].startswith("[1] J. A. J. Smith, J. Doe, and R. A. Lupton")
    assert texts[1].startswith("[2] A. Adams")
    # the journal is italic, as the guide shows
    assert any(run.emphasis and run.text.startswith("J. Sci. Commun.") for run in runs(listed[1]))


def test_an_unknown_key_style_or_missing_bibliography_is_a_citation_error_naming_it(bib):
    with pytest.raises(CitationError, match=r"smyth2010.*smith2010"):
        resolve([markdown("[@smyth2010]")], Bibliography.load(bib))
    with pytest.raises(CitationError, match=r"iee.*ieee"):
        Bibliography.load(bib, "iee")
    with pytest.raises(CitationError, match="bibliography"):
        resolve([markdown("[@smith2010]")], None)
    with pytest.raises(CitationError, match="bibliography"):
        resolve([references()], None)


def test_references_with_nothing_cited_is_refused(bib):
    with pytest.raises(InvalidError, match="cited"):
        resolve([references()], Bibliography.load(bib))


def test_a_malformed_bibliography_or_style_file_is_a_citation_error(tmp_path):
    broken = tmp_path / "broken.bib"
    broken.write_text("@article{x, title = {", encoding="utf-8")
    with pytest.raises(CitationError, match="BibLaTeX"):
        Bibliography.load(broken)
    with pytest.raises(CitationError, match="no file"):
        Bibliography.load(tmp_path / "missing.bib")
    good = tmp_path / "good.bib"
    good.write_text(BIB, encoding="utf-8")
    sheet = tmp_path / "x.csl"
    sheet.write_text("<style>", encoding="utf-8")
    with pytest.raises(CitationError, match="CSL"):
        Bibliography.load(good, str(sheet))


def test_a_huge_or_hostile_equation_is_a_math_error_naming_the_problem():
    for source, named in [("a" * 10_000, "bytes"), ('#read("x")', "#"), ('read("document.json")', "read")]:
        with pytest.raises(MathError, match=named):
            equation(source)


def test_a_citation_inside_a_code_span_and_a_price_stay_text():
    assert [run.ref for run in runs(markdown("`[@a]` costs $5 and $10").content[0])] == [None, None]


def test_a_citation_that_is_not_one_is_refused():
    with pytest.raises(InvalidError, match="citation"):
        markdown("see [@ nothing]")


def test_a_table_cell_with_a_citation_is_resolved(bib):
    cells = table([{"w": "[@smith2010]"}], markdown=True)
    blocks = resolve([cells], Bibliography.load(bib, "apa"))
    assert isinstance(blocks[0], Table)
    assert "".join(run.text for run in cell_runs(blocks[0].rows[0][0])) == "(Smith et al., 2010)"
    assert isinstance(equation("a"), Equation)


@pytest.fixture
def paper(bib, tmp_path):
    """A report with an equation, a citation, a cross-reference and the bibliography, saved as a PDF."""
    report = tb.Report("Creep", bibliography=bib, citation_style="apa")
    report.add("Creep follows Norton's law [@smith2010], $dot(epsilon) = A sigma^n$.")
    report.add(tb.equation("sigma_(e q) = sqrt(3/2 s_(i j) s_(i j))", label="eq:vm"), "Using @eq:vm everywhere.")
    report.add(tb.references())
    report.save(tmp_path / "paper.pdf")
    return tmp_path / "paper.pdf"


def test_a_pdf_carries_the_numbers_the_citations_and_the_bibliography_as_text(paper, pdf_text):
    text = pdf_text(paper)
    assert "(Smith et al., 2010)" in text
    assert "Using Eq. (1) everywhere." in text
    assert "(1)" in text  # the number beside the equation
    assert "References Smith, J. A. J., Doe, J., & Lupton, R. A. (2010)" in text


def test_equations_are_set_in_the_kits_math_font(paper, font_runs):
    drawn = "".join(text for name, text in font_runs(paper) if name.startswith("STIXTwoMath"))
    assert drawn.count("\U0001d70e") == 2  # U+1D70E, italic sigma: once in the inline and once in the display equation


@pytest.mark.parametrize(
    "source",
    [
        pytest.param('#read("x")', id="code"),
        pytest.param('read("document.json")', id="a name that is not maths"),
        pytest.param("a" * 5000, id="a huge string"),
    ],
)
def test_an_equation_made_without_the_checking_function_is_refused_before_typst_sees_it(source, tmp_path):
    report = tb.Report("Hostile")
    report.add(Equation(source))
    with pytest.raises(MathError):
        report.save(tmp_path / "x.pdf")


def test_a_report_names_a_missing_bibliography_a_style_given_alone_and_an_unknown_style(bib):
    with pytest.raises(InvalidError, match="bibliography"):
        tb.Report("x", citation_style="apa")
    with pytest.raises(CitationError, match=r"ieeee.*ieee"):
        tb.Report("x", bibliography=bib, citation_style="ieeee")


@pytest.mark.parametrize(
    "add",
    [
        pytest.param(lambda deck: deck.slide("Point", "Law [@smith2010]."), id="a deck's citation"),
        pytest.param(lambda deck: deck.slide("Point", "See @fig:mesh."), id="a deck's cross-reference"),
        pytest.param(lambda deck: deck.slide("Point", tb.equation("a", label="eq:a")), id="a deck's label"),
        pytest.param(lambda deck: deck.slide("Point", tb.references()), id="a deck's references()"),
    ],
)
def test_a_deck_refuses_what_only_a_report_writes_out(add):
    with pytest.raises(InvalidError, match="belong to a Report"):
        add(tb.Deck("Talk"))


def test_a_deck_takes_inline_maths_and_an_unnumbered_equation(tmp_path):
    deck = tb.Deck("Talk")
    deck.slide("Norton's law", "Strain rate is $dot(epsilon) = A sigma^n$.", tb.equation("a^2 + b^2 = c^2"))
    deck.save(tmp_path / "talk.pdf")
    deck.save(tmp_path / "talk.pptx")
    assert (tmp_path / "talk.pdf").stat().st_size > 0


def test_a_document_refuses_a_citation(tmp_path):
    document = tb.Document("Cards")
    with pytest.raises(InvalidError, match="belong to a Report"):
        document.page(layout="card-front", name="[@smith2010]", role="Chair")


@pytest.fixture
def captioned(bib, tmp_path):
    """A report whose figure and table captions refer to an equation and cite a work: the journal's repro, saved as PDF,
    HTML and Word."""
    report = tb.Report("Creep", bibliography=bib, citation_style="apa")
    report.add(
        tb.equation("a = b", label="eq:a"),
        tb.table([["a", "b"]], columns=["x", "y"], caption="fits as @eq:a [@smith2010]", label="tbl:t"),
        tb.table([["c", "d"]], columns=["x", "y"], caption="plain", label="tbl:u"),
        tb.references(),
    )
    for kind in ("pdf", "html", "docx"):
        report.save(tmp_path / f"captioned.{kind}")
    return tmp_path


def test_a_caption_resolves_a_cross_reference_and_a_citation_in_every_writer(captioned, pdf_text):
    expected = "Table 1. fits as Eq. (1) (Smith et al., 2010)"
    assert expected in pdf_text(captioned / "captioned.pdf")
    assert expected in re.sub(r"<[^>]+>", "", (captioned / "captioned.html").read_text(encoding="utf-8"))
    with zipfile.ZipFile(captioned / "captioned.docx") as package:
        words = re.sub(r"<[^>]+>", "", package.read("word/document.xml").decode("utf-8"))
    assert expected in words
    for kind in ("pdf", "html", "docx"):
        assert "@eq:a" not in (captioned / f"captioned.{kind}").read_bytes().decode("utf-8", "ignore")


def test_a_work_cited_only_in_a_caption_is_cited(bib):
    blocks = resolve([table([["a"]], columns=["x"], caption="see [@smith2010]"), references()], Bibliography.load(bib))
    assert "J. A. J. Smith, J. Doe" in "".join(run.text for item in blocks[1].content for run in item.runs)  # type: ignore[union-attr]


def test_a_caption_with_a_label_nobody_has_is_refused_naming_it(bib):
    with pytest.raises(InvalidError, match="eq:nope"):
        resolve([table([["a"]], columns=["x"], caption="see @eq:nope")], Bibliography.load(bib))
