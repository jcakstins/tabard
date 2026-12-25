"""The journal template `journal-ieee`: what IEEE's own LaTeX class and instructions fix about an IEEE Transactions
article, checked on the built PDF. Expected values are IEEE's, in picas (1 pc = 12 pt), not tabard's configuration.

Sources, each quoted where it is checked:
- IEEEtran.cls V1.8b, <https://ctan.org/pkg/ieeetran>
- "Preparation of Articles for IEEE TRANSACTIONS and JOURNALS" (the template's instructions)
"""

from pathlib import Path

import pdfplumber
import pytest

import tabard as tb

PC = 12  # points in a pica
PAGE = 612, 792  # US Letter: IEEEtran's `\DeclareOption{letterpaper}{\setlength{\paperwidth}{8.5in}...{11in}`
COLUMN = 21 * PC  # "one column wide (3.5 inches / 88 mm / 21 picas)"
GUTTER = 1 * PC  # `\columnsep 1pc`
TEXT = 43 * PC  # `\textwidth 43pc   % 2 x 21pc + 1pc`, "page wide (7.16 inches / 181 millimeters / 43 picas)"
LEFT = (PAGE[0] - TEXT) / 2  # "set the default side margins to center the text": `\IEEEsetsidemargin{c}{0pt}`
TOLERANCE = 1.5  # points: Typst's text boxes and rounding, not a layout choice
BODY = 10  # `\ExecuteOptions{letterpaper,10pt,twocolumn,oneside,final,journal}`

BIB = """\
@article{vale2021, author = {Vale, Imre and Okoro, Nadia}, title = {A power law for creep},
  journaltitle = {Journal of Illustrative Materials}, volume = {12}, pages = {101--118}, date = {2021}}
@book{harrow2015, author = {Harrow, Beatrix}, title = {Damage and Rupture in Metals},
  publisher = {Fernhill Press}, address = {Fernhill}, date = {2015}}
"""


@pytest.fixture(scope="module")
def paper_pdf(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("journal")
    (folder / "refs.bib").write_text(BIB, encoding="utf-8")
    paper = tb.Report(
        "A Journal Paper",
        author="I. Vale and N. Okoro",
        brand="journal-ieee",
        bibliography=folder / "refs.bib",
        section_numbers=True,
    )
    paper.summary(
        "## Abstract",
        "We fit a power law [@vale2021] and a damage law [@harrow2015] to the rupture times of six specimens held at "
        "constant stress, and show that one damage variable describes all of them across two temperatures.",
    )
    paper.add(
        "## Introduction",
        "Creep follows a power law [@vale2021]. " + "Each specimen was held at a constant stress. " * 160,
        "## Method",
        "Damage grows with the strain rate [@harrow2015]. " + "The stresses were set from earlier runs. " * 160,
        tb.references(),
    )
    assert paper.save(folder / "paper.pdf") == []
    return folder / "paper.pdf"


def test_every_page_is_us_letter(paper_pdf: Path):
    with pdfplumber.open(paper_pdf) as pdf:
        assert len(pdf.pages) >= 2
        assert {(page.width, page.height) for page in pdf.pages} == {PAGE}


def test_the_body_text_is_ten_point(paper_pdf: Path):
    with pdfplumber.open(paper_pdf) as pdf:
        sizes = [round(char["size"], 1) for char in pdf.pages[1].chars]
    assert max(set(sizes), key=sizes.count) == BODY


def test_the_text_is_two_columns_of_21_picas_with_a_one_pica_gutter(paper_pdf: Path):
    with pdfplumber.open(paper_pdf) as pdf:
        words = pdf.pages[1].extract_words()  # a page of running text, no title block over it
    centre = PAGE[0] / 2
    left = [word for word in words if word["x1"] < centre]
    right = [word for word in words if word["x0"] > centre]
    assert len(left) + len(right) == len(words), "a word crosses the middle of the page: not two columns"
    assert left
    assert right
    assert min(word["x0"] for word in left) == pytest.approx(LEFT, abs=TOLERANCE)
    assert max(word["x1"] for word in left) <= LEFT + COLUMN + TOLERANCE
    assert min(word["x0"] for word in right) == pytest.approx(LEFT + COLUMN + GUTTER, abs=TOLERANCE)
    assert max(word["x1"] for word in right) == pytest.approx(LEFT + TEXT, abs=TOLERANCE)


def test_the_title_block_is_set_across_the_page_above_the_columns(paper_pdf: Path):
    with pdfplumber.open(paper_pdf) as pdf:
        words = pdf.pages[0].extract_words()
    first_column = next(word for word in words if word["text"] == "1")  # the first heading's number
    title = [word for word in words if word["bottom"] < first_column["top"]]
    assert max(word["x1"] for word in title) > LEFT + COLUMN + GUTTER  # a line of it is wider than one column


def test_citations_are_numbers_in_square_brackets_and_the_list_is_numbered(paper_pdf: Path):
    """ "The reference numbers are on the line, enclosed in square brackets." (the instructions, References)"""
    with pdfplumber.open(paper_pdf) as pdf:
        text = "\n".join(page.extract_text() for page in pdf.pages)
    assert "[1]" in text.split("References")[0]
    listed = text.split("References")[-1]
    assert "[1]" in listed
    assert "[2]" in listed
    assert "Vale" in listed
    assert "(2021)" not in text.split("References")[0]  # no author-year citation in the text


def test_the_abstract_is_set_across_the_page_wide_text_not_in_a_measure(paper_pdf: Path):
    """IEEE's abstract runs the 43 pica text width over both columns (the template's instructions); a kit's measure
    does not narrow a journal's summary: it starts at the text's left edge and its first line fills the width."""
    with pdfplumber.open(paper_pdf) as pdf:
        lines = pdf.pages[0].extract_text_lines()
    abstract = [line for line in lines if line["text"].startswith(("Abstract", "We fit"))]
    assert len(abstract) == 2
    assert all(line["x0"] == pytest.approx(LEFT, abs=TOLERANCE) for line in abstract)
    assert abstract[1]["x1"] - abstract[1]["x0"] > TEXT - 60  # ragged right: a word's slack
