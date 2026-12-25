"""`tabard.refs.resolve`: the numbers, cross-references and citations a report writes out, through the blocks a
user makes. The oracles are the reference guides of the styles (see crates/core/tests/it/citations.rs) and counting."""

import itertools
import re
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest
from pypdf import PdfReader

import tabard as tb
from tabard.blocks import (
    Block,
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
from tabard.errors import CitationError, InvalidError, MarkdownError, MathError
from tabard.refs import Bibliography, resolve

BRAND = tb.Brand.load()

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


def items(blocks: Sequence[Block]) -> list[Prose]:
    """The paragraphs, headings and the rest that the text blocks hold, in order."""
    return [item for block in blocks if isinstance(block, Text) for item in block.content]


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
        BRAND,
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
        BRAND,
    )
    assert read(blocks[:1]) == "Using Eq. (2) in every element, see Fig. 1 and Table 1. Mail a@eq.example."


def test_a_reference_to_no_label_names_it_and_the_close_ones():
    with pytest.raises(InvalidError, match=r"eq:vn.*eq:vm"):
        resolve([markdown("See @eq:vn."), equation("a", label="eq:vm")], None, BRAND)


def test_a_reference_in_a_document_with_no_labels_says_there_are_none_to_choose_from():
    with pytest.raises(InvalidError, match=r"fig:typo.*no label to choose from"):
        resolve([markdown("See @fig:typo.")], None, BRAND)


def test_a_label_on_two_blocks_is_refused():
    with pytest.raises(InvalidError, match="eq:a"):
        resolve([equation("a", label="eq:a"), equation("b", label="eq:a")], None, BRAND)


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
        pytest.param("vancouver", "A (1) and B (1,2).", id="numbers in parentheses (Citing Medicine)"),
        pytest.param("ama", "A 1 and B 1,2.", id="raised numbers (AMA Manual), read without the raising"),
    ],
)
def test_a_citation_in_text_reads_as_its_style_sets_it(bib, style, read_as):
    blocks = resolve([markdown("A [@smith2010] and B [@adams2005; @smith2010].")], Bibliography.load(bib, style), BRAND)
    assert read(blocks) == read_as


def test_a_locator_is_printed_as_written(bib):
    blocks = resolve([markdown("See [@smith2010, p. 4].")], Bibliography.load(bib, "apa"), BRAND)
    assert read(blocks) == "See (Smith et al., 2010, p. 4)."


def test_references_lists_what_is_cited_in_the_style_order_under_a_heading(bib):
    blocks = resolve([markdown("A [@smith2010], B [@adams2005]."), references()], Bibliography.load(bib, "ieee"), BRAND)
    assert isinstance(blocks[1], Text)
    listed = blocks[1].content
    assert [type(item).__name__ for item in listed] == ["Heading", "Paragraph", "Paragraph"]
    assert runs(listed[0]) == (Run("References"),)
    entries = [item for item in listed[1:] if isinstance(item, Paragraph)]
    numbers = ["".join(run.text for run in item.entry or ()) for item in entries]
    texts = ["".join(run.text for run in item.runs) for item in entries]
    assert numbers == ["[1]", "[2]"], "the number is the entry's own, apart from its text"
    assert texts[0].startswith("J. A. J. Smith, J. Doe, and R. A. Lupton")
    assert texts[1].startswith("A. Adams")
    # the journal is italic, as the guide shows
    assert any(run.emphasis and run.text.startswith("J. Sci. Commun.") for run in runs(listed[1]))


def test_an_unknown_key_style_or_missing_bibliography_is_a_citation_error_naming_it(bib):
    with pytest.raises(CitationError, match=r"smyth2010.*smith2010"):
        resolve([markdown("[@smyth2010]")], Bibliography.load(bib), BRAND)
    with pytest.raises(CitationError, match=r"iee.*ieee"):
        Bibliography.load(bib, "iee")
    with pytest.raises(CitationError, match="bibliography"):
        resolve([markdown("[@smith2010]")], None, BRAND)
    with pytest.raises(CitationError, match="bibliography"):
        resolve([references()], None, BRAND)


def test_references_with_nothing_cited_is_refused(bib):
    with pytest.raises(InvalidError, match="cited"):
        resolve([references()], Bibliography.load(bib), BRAND)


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
    crowded = '<style xmlns="http://purl.org/net/xbiblio/csl" ' + " ".join(f'a{i}=""' for i in range(5_000)) + ">"
    sheet.write_text(crowded, encoding="utf-8")
    with pytest.raises(CitationError, match="attributes"):
        Bibliography.load(good, str(sheet))


def test_a_bibliography_whose_strings_name_themselves_is_a_citation_error_not_a_crash(tmp_path):
    looping = tmp_path / "looping.bib"
    looping.write_text("@string{a = a # {x}}\n@article{k, title = a}", encoding="utf-8")
    with pytest.raises(CitationError, match="nest"):
        Bibliography.load(looping)


@pytest.mark.parametrize(
    "entries",
    [
        pytest.param("@article{k, title = {T}, crossref = {k}}", id="an entry that names itself"),
        pytest.param(
            "@article{a, title = {T}, crossref = {b}}\n@article{b, title = {U}, xdata = {a}}",
            id="two entries that name each other",
        ),
    ],
)
def test_a_bibliography_whose_links_loop_is_a_citation_error_not_a_crash(tmp_path, entries):
    looping = tmp_path / "looping.bib"
    looping.write_text(entries, encoding="utf-8")
    with pytest.raises(CitationError, match="loop"):
        Bibliography.load(looping)


def test_a_csl_file_with_a_document_type_declaration_is_a_citation_error(tmp_path):
    good = tmp_path / "good.bib"
    good.write_text(BIB, encoding="utf-8")
    sheet = tmp_path / "x.csl"
    sheet.write_text(
        '<style xmlns="http://purl.org/net/xbiblio/csl" class="in-text" version="1.0"><info><id>x<!DOCTYPE y>z</id>'
        "</info></style>",
        encoding="utf-8",
    )
    with pytest.raises(CitationError, match="DOCTYPE"):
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
    blocks = resolve([cells], Bibliography.load(bib, "apa"), BRAND)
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
    blocks = resolve(
        [table([["a"]], columns=["x"], caption="see [@smith2010]"), references()], Bibliography.load(bib), BRAND
    )
    assert "J. A. J. Smith, J. Doe" in "".join(run.text for item in blocks[1].content for run in item.runs)  # type: ignore[union-attr]


def test_a_caption_with_a_label_nobody_has_is_refused_naming_it(bib):
    with pytest.raises(InvalidError, match="eq:nope"):
        resolve([table([["a"]], columns=["x"], caption="see @eq:nope")], Bibliography.load(bib), BRAND)


# --- footnotes ------------------------------------------------------------------------------------------------------

NOTE = "The note says that creep is slow."


@pytest.fixture(params=[1, 2], ids=["one column", "two columns"])
def noted(request, bib, tmp_path):
    """A report with a footnote that cites a work, a long body after it, a figure and a table, saved as PDF, HTML and
    Word, in one column and in two."""
    report = tb.Report("Creep", columns=request.param, bibliography=bib, title_block="plain")
    report.add(
        f"First paragraph[^1] ends here [@adams2005].\n\n[^1]: {NOTE} See [@smith2010].",
        tb.figure(Square(), caption="A square"),
        tb.table([["a", "b"]], columns=["x", "y"], caption="Fits"),
        *(["Filler words that run on and on. " * 12] * 14),
        "Last paragraph.",
        tb.references(),
    )
    for kind in ("pdf", "html", "docx"):
        report.save(tmp_path / f"noted.{kind}")
    return tmp_path


def test_a_footnote_is_set_at_the_foot_of_the_page_in_a_pdf(noted, pdf_text):
    pages = pdf_text(noted / "noted.pdf", pages=True)
    first = pages[0]
    assert NOTE in first
    assert first.rindex(NOTE) > first.index("First paragraph")  # after the text it belongs to: the page's foot
    assert "[^1]" not in " ".join(pages)


def test_a_footnote_in_html_links_to_its_note_and_back(noted):
    html = (noted / "noted.html").read_text(encoding="utf-8")
    mark = re.search(r'<sup[^>]*><a [^>]*href="#([^"]+)"[^>]*>1</a></sup>', html)
    assert mark, "a superscript link numbered 1"
    note = re.search(rf'<li[^>]*id="{re.escape(mark[1])}"[^>]*>(.*?)</li>', html, re.DOTALL)
    assert note, "the note the link points at"
    assert NOTE in re.sub(r"<[^>]+>", "", note[1])
    back = re.search(r'<a [^>]*href="#([^"]+)"', note[1])
    assert back
    assert f'id="{back[1]}"' in html, "the note links back to its mark"
    assert "[^1]" not in html


def test_a_footnote_in_word_is_a_real_footnote(noted):
    with zipfile.ZipFile(noted / "noted.docx") as package:
        body = package.read("word/document.xml").decode("utf-8")
        notes = package.read("word/footnotes.xml").decode("utf-8")
    ids = re.findall(r'<w:footnoteReference w:id="(\d+)"', body)
    assert len(ids) == 1
    note = re.search(rf'<w:footnote [^>]*w:id="{ids[0]}"[^>]*>(.*?)</w:footnote>', notes, re.DOTALL)
    assert note
    assert NOTE in re.sub(r"<[^>]+>", "", note[1])
    assert "[^1]" not in body


def test_a_citation_in_a_footnote_is_numbered_where_the_mark_stands(noted):
    text = re.sub(r"<[^>]+>", "", (noted / "noted.html").read_text(encoding="utf-8"))
    # the note's citation comes at its mark, before the paragraph's own: IEEE numbers by first mention
    assert re.search(r"See \[1\]\.", text)
    assert re.search(r"ends here \[2\]\.", text)


def test_footnotes_are_numbered_in_the_order_the_text_reaches_them():
    first, second = (markdown(f"Paragraph {n}.[^1]\n\n[^1]: Note {n}.") for n in ("one", "two"))
    for order in ((first, second), (second, first)):
        numbers = [
            run.footnote.number for item in items(resolve(order, None, BRAND)) for run in runs(item) if run.footnote
        ]
        assert numbers == [1, 2]


@pytest.mark.parametrize(
    ("source", "word"),
    [
        pytest.param("No mark.\n\n[^lost]: Nobody points here.", "lost", id="a note nobody points to"),
        pytest.param("a[^twice] b[^twice]\n\n[^twice]: One note.", "twice", id="a note used twice"),
        pytest.param("a[^outer]\n\n[^outer]: in[^inner]\n\n[^inner]: deeper", "inner", id="a note in a note"),
        pytest.param("a[^bullets]\n\n[^bullets]: - one\n    - two", "bullets", id="a note that is a list"),
    ],
)
def test_a_footnote_that_cannot_be_set_is_refused_naming_it(source, word):
    with pytest.raises(MarkdownError, match=word):
        markdown(source)


def test_a_mark_without_a_note_stays_text():
    assert read([markdown("A pattern [^abc] stays.")]) == "A pattern [^abc] stays."


# --- numbered sections ----------------------------------------------------------------------------------------------


def sections(order: str) -> list[Text]:
    """One section per letter of `order`, each labelled `sec:<letter>` and ending in a reference to the next letter."""
    return [
        markdown(f"## Section {name} {{#sec:{name}}}\n\nSee @sec:{order[(i + 1) % len(order)]}.")
        for i, name in enumerate(order)
    ]


@pytest.mark.parametrize("order", ["".join(p) for p in itertools.permutations("abc")])
def test_sections_are_numbered_by_position_and_references_follow_a_reordering(order):
    blocks = resolve(sections(order), None, BRAND, section_numbers=True)
    headings = [runs(item) for item in items(blocks) if isinstance(item, Heading)]
    assert ["".join(run.text for run in heading) for heading in headings] == [
        f"{position} Section {name}" for position, name in enumerate(order, start=1)
    ]
    assert read(blocks).splitlines() == [f"See Section {(i + 1) % 3 + 1}." for i in range(3)]


def test_subsections_are_numbered_within_their_section_and_the_bibliography_is_not_numbered(bib):
    text = markdown(
        "## One\n\n### Part {#sec:part}\n\n### Second part\n\n## Two\n\n### Part again\n\nSee @sec:part [@smith2010]."
    )
    blocks = resolve([text, references()], Bibliography.load(bib), BRAND, section_numbers=True)
    titles = ["".join(run.text for run in runs(item)) for item in items(blocks) if isinstance(item, Heading)]
    assert titles == ["1 One", "1.1 Part", "1.2 Second part", "2 Two", "2.1 Part again", "References"]
    assert "See Section 1.1" in read(blocks)


def test_an_appendix_heading_and_the_headings_after_it_are_left_unnumbered_as_the_guide_says():
    text = markdown(
        "## Method\n\n## Results\n\n## Appendix A: Test records\n\n### A.1 Rows\n\n## Appendix B: Derivation"
    )
    blocks = resolve([text], None, BRAND, section_numbers=True)
    titles = ["".join(run.text for run in runs(item)) for item in items(blocks) if isinstance(item, Heading)]
    assert titles == ["1 Method", "2 Results", "Appendix A: Test records", "A.1 Rows", "Appendix B: Derivation"]


def test_a_section_id_on_an_appendix_heading_is_refused_as_it_has_no_number_to_read():
    with pytest.raises(InvalidError, match=r"sec:app.*appendix"):
        resolve([markdown("## Appendix A {#sec:app}")], None, BRAND, section_numbers=True)


@pytest.mark.parametrize(
    ("text", "named"),
    [
        pytest.param("See Section @sec:method.", "Section @sec:method", id="a section"),
        pytest.param("See section @sec:method.", "section @sec:method", id="in lower case"),
        pytest.param("See Eq. @eq:a.", "Eq @eq:a", id="an equation"),
    ],
)
def test_a_word_that_the_reference_already_reads_before_it_is_refused_naming_the_text(text, named):
    blocks: list[Block] = [markdown("## Method {#sec:method}"), equation("a", label="eq:a"), markdown(text)]
    with pytest.raises(InvalidError, match=rf"{named}.*alone"):
        resolve(blocks, None, BRAND, section_numbers=True)


def test_a_word_before_a_reference_that_is_not_its_kind_stays():
    text = markdown("## Method {#sec:method}\n\nIn the Section list, see @sec:method, the section.")
    assert "see Section 1," in read(resolve([text], None, BRAND, section_numbers=True))


def test_without_section_numbers_headings_stay_as_written_and_a_section_reference_is_refused():
    plain = resolve([markdown("## One {#sec:one}")], None, BRAND)
    assert runs(plain[0].content[0])[0].text == "One"  # type: ignore[union-attr]
    with pytest.raises(InvalidError, match="section_numbers"):
        resolve([markdown("## One {#sec:one}\n\nSee @sec:one.")], None, BRAND)


def test_a_reference_to_no_section_names_it_and_the_close_ones():
    with pytest.raises(InvalidError, match=r"sec:methd.*sec:method"):
        resolve([markdown("## Method {#sec:method}\n\nSee @sec:methd.")], None, BRAND, section_numbers=True)


def test_a_report_numbers_its_sections_in_every_writer(tmp_path, pdf_text):
    report = tb.Report("Paper", section_numbers=True)
    report.summary("## Abstract", "A summary.")
    report.add("## Intro {#sec:intro}", "Text.", "## Method", "Built on @sec:intro.", "### Fits")
    for kind in ("pdf", "html", "docx"):
        report.save(tmp_path / f"paper.{kind}")
    with zipfile.ZipFile(tmp_path / "paper.docx") as package:
        word = re.sub(r"<[^>]+>", "", package.read("word/document.xml").decode("utf-8"))
    html = re.sub(r"<[^>]+>", "", (tmp_path / "paper.html").read_text(encoding="utf-8"))
    for text in (pdf_text(tmp_path / "paper.pdf"), html, word):
        assert "1 Intro" in text
        assert "2 Method" in text
        assert "2.1 Fits" in text
        assert "Abstract" in text
        assert not re.search(r"\d Abstract", text)  # the summary is no section
        assert "Built on Section 1." in text


@pytest.fixture
def raised(bib, tmp_path, light_only_kit):
    """A report in a kit that sets `[citations] form = "superscript"`, citing a work in IEEE's style (square brackets),
    saved as PDF, HTML and Word."""
    kit = light_only_kit(tmp_path / "kit", '\n[citations]\nform = "superscript"\n')
    report = tb.Report("Creep", bibliography=bib, citation_style="ieee", brand=kit)
    report.add("The law [@smith2010] holds, and [@adams2005; @smith2010].", tb.references())
    for kind in ("pdf", "html", "docx"):
        report.save(tmp_path / f"raised.{kind}")
    return tmp_path


def test_a_kit_can_raise_the_numbers_of_a_numbered_style_in_every_writer(raised, pdf_text):
    text = pdf_text(raised / "raised.pdf")
    assert re.search(r"The law\s*1\s*holds", text), text
    assert "law [1]" not in text
    assert "[1] J. A. J. Smith" in text  # the reference list keeps the style's label
    html = (raised / "raised.html").read_text(encoding="utf-8")
    assert re.search(r"The law\s*<sup[^>]*>1</sup>\s*holds", html), html
    assert re.search(r"<sup[^>]*>1, 2</sup>", html)  # IEEE's "[1], [2]", raised and without the brackets
    with zipfile.ZipFile(raised / "raised.docx") as package:
        document = package.read("word/document.xml").decode("utf-8")
    assert re.search(r'<w:vertAlign w:val="superscript"/></w:rPr><w:t[^>]*>1</w:t>', document), document


def test_a_kit_that_sets_no_form_leaves_a_styles_numbers_as_it_sets_them(bib, tmp_path):
    report = tb.Report("Creep", bibliography=bib, citation_style="ieee")
    report.add("The law [@smith2010] holds.")
    report.save(tmp_path / "plain.html")
    html = (tmp_path / "plain.html").read_text(encoding="utf-8")
    assert re.search(r"The law\s*\[1\]\s*holds", html)
    assert "<sup" not in html


def test_a_kit_raises_the_numbers_of_a_numbered_style_in_a_deck_too(bib, tmp_path, light_only_kit, pdf_text):
    kit = light_only_kit(tmp_path / "kit", '\n[citations]\nform = "superscript"\n')
    deck = tb.Deck("Creep", bibliography=bib, citation_style="ieee", brand=kit)
    deck.slide("The law", "The law [@smith2010] holds.")
    deck.save(tmp_path / "raised.pdf")
    text = pdf_text(tmp_path / "raised.pdf")
    assert re.search(r"The law\s*1\s*holds", text), text
    assert "law [1]" not in text


# --- the reference list's own look: [references] ---------------------------------------------------------------------

LISTED = '[references]\nsize = "caption"\nnumber = "primary"\nhanging = true\n'
"""A kit's reference list: a step smaller, its number in the brand colour, the lines under it hung."""


def lines_of(path: Path) -> list[tuple[str, float, float]]:
    """Each text of the last page of a PDF (the first holds the title) with its x and its y (from the top), in order."""
    found: list[tuple[str, float, float]] = []
    page = PdfReader(path).pages[-1]

    def visit(text: str, cm: list[float], tm: list[float], *_: object) -> None:
        if text.strip():
            found.append((text, tm[4] * cm[0] + cm[4], float(page.mediabox.height) - (tm[5] * cm[3] + cm[5])))

    page.extract_text(visitor_text=visit)
    return found


def test_a_kit_sets_the_reference_list_a_step_smaller_than_the_text(tmp_path, bib, light_only_kit, size_of):
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit", LISTED))
    report = tb.Report("Creep", brand=kit, bibliography=bib)
    report.add("Creep follows Norton's law [@smith2010].", tb.references())
    report.save(tmp_path / "paper.pdf")
    assert size_of(tmp_path / "paper.pdf", "J. A. J. Smith", 1) == kit.size("caption", "page")
    assert size_of(tmp_path / "paper.pdf", "Creep follows", 1) == kit.size("body", "page")


def test_a_kit_without_a_references_section_sets_the_list_at_the_text_size(tmp_path, bib, light_only_kit, size_of):
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit"))
    report = tb.Report("Creep", brand=kit, bibliography=bib)
    report.add("Creep follows Norton's law [@smith2010].", tb.references())
    report.save(tmp_path / "paper.pdf")
    assert size_of(tmp_path / "paper.pdf", "J. A. J. Smith", 1) == kit.size("body", "page")


@pytest.mark.parametrize(
    "line",
    [
        pytest.param('size = "huge"', id="a size that is no type element"),
        pytest.param('number = "nope"', id="a role that is no colour"),
        pytest.param('hanging = "yes"', id="a flag that is no boolean"),
    ],
)
def test_a_references_section_is_checked_when_the_kit_loads(tmp_path, light_only_kit, line):
    with pytest.raises(tb.errors.BrandError, match=r"references\.(size|number|hanging)"):
        tb.Brand.load(light_only_kit(tmp_path / "kit", f"[references]\n{line}\n"))


LONG = """
@article{long2020,
  author = {Reed, Ann},
  title = {A very long title about the slow deformation of metals held under a steady load at a high temperature for
           many thousands of hours, measured by strain gauges and by the shape of the specimen after the test},
  journaltitle = {J. Mat.}, volume = {7}, pages = {1--9}, date = {2020},
}
"""


@pytest.mark.parametrize(
    "more", [pytest.param(LISTED, id="hanging = true"), pytest.param("", id="the theme's default: hanging = false")]
)
def test_a_numbered_reference_list_sets_the_lines_after_the_first_under_the_text_not_the_number(
    tmp_path, light_only_kit, more
):
    long = tmp_path / "long.bib"
    long.write_text(LONG, encoding="utf-8")
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit", more))
    report = tb.Report("Creep", brand=kit, bibliography=long)
    report.add("Creep follows Reed [@long2020].", tb.references())
    report.save(tmp_path / "paper.pdf")
    lines = lines_of(tmp_path / "paper.pdf")
    start = next(i for i, (text, _, _) in enumerate(lines) if text.startswith("[1]"))
    number, top = lines[start][1], lines[start][2]
    starts: dict[float, float] = {}  # each line of the entry (by its y): where it starts
    for _, x, y in lines[start:]:
        if y < top + 60:  # not the page number
            starts[round(y)] = min(x, starts.get(round(y), x))
    later = {round(x, 1) for y, x in starts.items() if y > round(top) + 1}
    assert len(later) == 1, "the entry runs over several lines, each starting at one place"
    assert later.pop() > number + 1


def test_word_gets_a_bibliography_style_with_the_kits_size_hanging_indent_and_number_colour(
    tmp_path, bib, light_only_kit
):
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit", LISTED))
    report = tb.Report("Creep", brand=kit, bibliography=bib)
    report.add("Creep follows Norton's law [@smith2010].", tb.references())
    report.save(tmp_path / "paper.docx")
    with zipfile.ZipFile(tmp_path / "paper.docx") as archive:
        styles = ElementTree.fromstring(archive.read("word/styles.xml"))  # noqa: S314  (our own output)
        body = ElementTree.fromstring(archive.read("word/document.xml"))  # noqa: S314  (our own output)
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def attr(element: ElementTree.Element, path: str, name: str = "val") -> str:
        found = element.find(path.replace("w:", ns))
        assert found is not None, path
        return found.attrib[f"{ns}{name}"]

    style = next(s for s in styles.iter(f"{ns}style") if attr(s, "w:name") == "Bibliography")
    assert int(attr(style, "w:rPr/w:sz")) == round(kit.size("caption", "page") * 2)
    hanging, left = int(attr(style, "w:pPr/w:ind", "hanging")), int(attr(style, "w:pPr/w:ind", "left"))
    assert hanging > 0
    assert left >= hanging
    entry = next(
        p
        for p in body.iter(f"{ns}p")
        if p.find(f"{ns}pPr/{ns}pStyle") is not None and attr(p, "w:pPr/w:pStyle") == "Bibliography"
    )
    label = next(entry.iter(f"{ns}r"))
    assert attr(label, "w:rPr/w:color").upper() == "7B2D8E"


def fills(path: Path) -> list[tuple[int, int, int]]:
    """The colours (0 to 255) the last page of a PDF sets for what it draws, in order, as pypdf reads its content."""
    stream = PdfReader(path).pages[-1].get_contents()
    assert stream is not None
    found = re.findall(rb"([\d.]+) ([\d.]+) ([\d.]+) (?:sc|scn|rg)\b", stream.get_data())
    return [(round(float(r) * 255), round(float(g) * 255), round(float(b) * 255)) for r, g, b in found]


@pytest.mark.parametrize(
    ("more", "colored"),
    [pytest.param(LISTED, True, id="number = primary"), pytest.param("", False, id="the theme's default")],
)
def test_a_kit_sets_the_reference_number_in_its_colour_and_the_text_in_the_text_colour(
    tmp_path, bib, light_only_kit, more, colored
):
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit", more))
    report = tb.Report("Creep", brand=kit, bibliography=bib)
    report.add("Creep follows Norton's law [@smith2010].", tb.references())
    report.save(tmp_path / "paper.pdf")
    primary = (0x7B, 0x2D, 0x8E)  # the made-up kit's primary
    assert (primary in fills(tmp_path / "paper.pdf")) is colored


def test_html_marks_each_entry_and_its_number_for_the_kits_look(tmp_path, bib, light_only_kit):
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit", LISTED))
    report = tb.Report("Creep", brand=kit, bibliography=bib)
    report.add("Creep follows Norton's law [@smith2010].", tb.references())
    report.save(tmp_path / "paper.html")
    page = (tmp_path / "paper.html").read_text(encoding="utf-8")
    entry = r'<p class="entry" style="--hang: [\d.]+em" data-prose>'
    assert re.search(entry + r'<span class="entry-number">\[1\]</span>J\. A\. J\. Smith', page)
    assert "--references-number: #7b2d8e" in page.lower()
    assert "--references-hanging: 1;" in page


def test_an_author_date_list_with_no_number_starts_each_entry_at_the_margin_and_hangs_the_rest(
    tmp_path, light_only_kit
):
    long = tmp_path / "long.bib"
    long.write_text(LONG, encoding="utf-8")
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit", LISTED))
    report = tb.Report("Creep", brand=kit, bibliography=long, citation_style="apa")
    report.add("Creep follows Reed [@long2020].", tb.references())
    report.save(tmp_path / "paper.pdf")
    lines = lines_of(tmp_path / "paper.pdf")
    heading = next(y for text, _, y in lines if text.startswith("References"))
    starts: dict[int, float] = {}
    for _, x, y in lines:
        if heading < y < heading + 60:
            starts[round(y)] = min(x, starts.get(round(y), x))
    first, *rest = (x for _, x in sorted(starts.items()))
    margin = next(x for text, x, _ in lines if text.startswith("References"))
    assert first == pytest.approx(margin, abs=1)
    assert rest
    assert all(x > margin + 1 for x in rest)


def test_a_deck_lists_its_references_in_the_kits_look_in_slides_and_in_powerpoint(tmp_path, bib, light_only_kit):
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit", LISTED))
    deck = tb.Deck("Creep", brand=kit, bibliography=bib)
    deck.slide("Norton", "Creep follows Norton's law [@smith2010].")
    deck.slide("References", tb.references())
    deck.save(tmp_path / "deck.pptx", tmp_path / "deck.pdf")
    with zipfile.ZipFile(tmp_path / "deck.pptx") as archive:
        slide = archive.read("ppt/slides/slide2.xml").decode("utf-8")
    entry = next(p for p in re.findall(r"<a:p>.*?</a:p>", slide, flags=re.DOTALL) if "[1]" in p)
    number, text = entry.split("[1]")[0], entry.split("[1]")[1]
    assert 'schemeClr val="accent1"' in number, "the number is in the primary colour (Office's accent 1)"
    assert 'schemeClr val="accent1"' not in text.split("</a:p>")[0], "the entry's text is not"
    assert f'sz="{round(kit.size("caption", "slide") * 100)}"' in entry
    assert re.search(r'marL="\d+" indent="-\d+"', entry), "hanging"


# --- a numbered list's text starts at one place ----------------------------------------------------------------------

SURNAMES = (
    "Abbott",
    "Baxter",
    "Carver",
    "Dalton",
    "Eastman",
    "Farley",
    "Garrick",
    "Haworth",
    "Ingram",
    "Jessop",
    "Kemble",
    "Lowell",
)
"""One surname for each of twelve entries, each starting a different letter: the text of an entry is found by it."""


def numbered_list(folder: Path, count: int, style: str) -> tuple[Path, str]:
    """A bibliography of `count` articles, and the text that cites every one of them (so the list holds `count`)."""
    entries = "\n".join(
        f"@article{{k{n},\n  author = {{{SURNAMES[n]}, Ann}},\n  title = {{Study number {n}}},\n"
        f"  journaltitle = {{J. Mat.}}, volume = {{{n + 1}}}, pages = {{1--9}}, date = {{20{10 + n}}},\n}}"
        for n in range(count)
    )
    file = folder / f"{style}-{count}.bib"
    file.write_text(entries, encoding="utf-8")
    return file, "Creep: " + " ".join(f"[@k{n}]" for n in range(count)) + "."


def saved(tmp_path: Path, count: int, suffix: str, style: str = "vancouver", **options: Any) -> Path:
    """A report citing `count` references in `style`, saved as `suffix`."""
    file, text = numbered_list(tmp_path, count, style)
    report = tb.Report("Creep", bibliography=file, citation_style=style, **options)
    report.add(text, tb.references())
    path = tmp_path / f"{style}-{count}{suffix}"
    report.save(path)
    return path


def text_starts(path: Path) -> list[float]:
    """Where the text of each of the twelve entries of a PDF starts, in points from the left edge: the x of the run that
    holds its surname, apart from the number."""
    found: dict[str, float] = {}

    def visit(text: str, cm: list[float], tm: list[float], *_: object) -> None:
        if re.match(r"\s*(\[\d+\]|\d+\.)", text):  # the number, or the number with the text after it in one run
            return
        for name in SURNAMES:
            if name in text:
                found[name] = tm[4] * cm[0] + cm[4]

    for page in PdfReader(path).pages:
        page.extract_text(visitor_text=visit)
    assert len(found) == len(SURNAMES), "each entry's text is a run of its own, apart from its number"
    return [found[name] for name in SURNAMES]


@pytest.mark.parametrize("style", ["vancouver", "ieee"])
def test_a_numbered_list_starts_every_entrys_text_at_one_place_whatever_the_width_of_its_number(tmp_path, style):
    starts = text_starts(saved(tmp_path, 12, ".pdf", style))
    assert max(starts) - min(starts) == pytest.approx(0, abs=0.01), starts


@pytest.fixture
def word_list():
    """`word_list(path)` is, for each entry of the Word file at `path`, the left indent, the hanging indent and the tab
    stop of its paragraph, in twentieths of a point."""

    def read(path: Path) -> list[tuple[int, int, int]]:
        with zipfile.ZipFile(path) as archive:
            body = ElementTree.fromstring(archive.read("word/document.xml"))  # noqa: S314  (our own output)
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        found = []
        for paragraph in body.iter(f"{ns}p"):
            style = paragraph.find(f"{ns}pPr/{ns}pStyle")
            if style is None or style.attrib[f"{ns}val"] != "Bibliography":
                continue
            indent = paragraph.find(f"{ns}pPr/{ns}ind")
            stop = paragraph.find(f"{ns}pPr/{ns}tabs/{ns}tab")
            assert indent is not None, "each entry sets its own indent"
            assert stop is not None, "each entry sets its own tab stop"
            assert paragraph.find(f"{ns}r/{ns}tab") is not None, "a tab follows the number"
            found.append(
                (int(indent.attrib[f"{ns}left"]), int(indent.attrib[f"{ns}hanging"]), int(stop.attrib[f"{ns}pos"]))
            )
        return found

    return read


def test_word_starts_every_numbered_entrys_text_at_one_tab_stop_as_wide_as_its_widest_number(tmp_path, word_list):
    twelve = word_list(saved(tmp_path, 12, ".docx"))
    nine = word_list(saved(tmp_path, 9, ".docx"))
    assert len(set(twelve)) == 1, "the twelve entries share one indent and tab stop"
    left, hanging, stop = twelve[0]
    assert left == stop, (
        "the lines after the first start where the first line's text does (the tab stop, from the margin)"
    )
    assert hanging > nine[0][1], "'10.' is wider than '9.', so the column is"


def test_html_sets_every_numbered_entrys_number_in_a_column_as_wide_as_the_widest(tmp_path):
    def columns(count: int) -> list[float]:
        page = saved(tmp_path, count, ".html").read_text(encoding="utf-8")
        entries = re.findall(r'<p class="entry"([^>]*)>', page)
        assert len(entries) == count
        return [float(re.search(r"--hang:\s*([\d.]+)em", attrs)[1]) for attrs in entries]  # type: ignore[index]

    twelve, nine = columns(12), columns(9)
    assert len(set(twelve)) == 1, "the twelve entries share one column"
    assert twelve[0] > nine[0], "'10.' is wider than '9.', so the column is"


def test_powerpoint_starts_every_numbered_entrys_text_at_one_indent_as_wide_as_the_widest_number(tmp_path):
    def indents(count: int) -> list[int]:
        file, text = numbered_list(tmp_path, count, "vancouver")
        deck = tb.Deck("Creep", bibliography=file, citation_style="vancouver")
        deck.slide("Creep", text)
        deck.slide("References", tb.references())
        path = tmp_path / f"deck-{count}.pptx"
        deck.save(path)
        with zipfile.ZipFile(path) as archive:
            slides = [
                archive.read(name).decode("utf-8")
                for name in archive.namelist()
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
            ]
        return [int(m[1]) for slide in slides for m in re.finditer(r'<a:pPr[^>]* indent="-(\d+)"', slide)]

    twelve, nine = indents(12), indents(9)
    assert len(twelve) == 12
    assert len(set(twelve)) == 1, "the twelve entries share one indent"
    assert twelve[0] > nine[0], "'10.' is wider than '9.', so the column is"
