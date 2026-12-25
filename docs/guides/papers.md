# Papers: equations and citations

A paper is a [report](reports.md) with a bibliography: equations in Typst's math syntax, citations from a BibTeX or
BibLaTeX file in a [CSL](https://citationstyles.org) style, and numbered cross-references. No LaTeX.

```python
from pathlib import Path

import tabard as tb

Path("refs.bib").write_text(
    "@book{norton1929, author = {Norton, F. H.}, title = {The Creep of Steel at High Temperatures},"
    " publisher = {McGraw-Hill}, address = {New York}, date = {1929}}\n"
    "@article{kachanov1958, author = {Kachanov, L. M.}, title = {On the time to rupture under creep conditions},"
    " journaltitle = {Izvestiya Akademii Nauk SSSR}, number = {8}, pages = {26--31}, date = {1958}}\n",
    encoding="utf-8",
)
paper = tb.Report("Creep under stress", author="A. Researcher", bibliography="refs.bib", citation_style="ieee")
paper.add(
    "## Introduction",
    "Creep follows Norton's law [@norton1929], $dot(epsilon) = A sigma^n$, with the von Mises stress, @eq:vm.",
    tb.equation("sigma_(e q) = sqrt(3/2 s_(i j) s_(i j))", label="eq:vm"),
    "Damage grows with the strain rate [@kachanov1958, p. 28]; @tbl:fit lists the constants.",
    tb.table([{"T (°C)": 550, "n": 4.0}, {"T (°C)": 600, "n": 4.6}], caption="Fitted exponent", label="tbl:fit"),
    tb.references(),
)
print(paper.save("paper.pdf", "paper.png", "paper.html", "paper.docx") or "no problems")
```

`examples/showcase/research-paper.py` is a two-column paper with equations, two figures, a table and three references. Two more starters to copy:
`tabard example two-column-paper` (a journal paper in two columns, a wide table across both) and
`tabard example equations` (inline, display, matrix, cases and aligned maths, with `@eq:` references).

## The look of the reference list

`tb.references()` is set at the body size with the text colour unless the kit's `[references]` says otherwise. An academic
kit sets it a step smaller with a number in its colour:

```toml
# references-section.toml  (a section of the kit's tabard.toml)
[references]
size = "caption"     # a type element: body, caption, ...
number = "primary"   # the colour of the [1] (a colour role); the entry's text keeps the text colour
hanging = true       # an entry with no number (author-date): its lines after the first start indented
```

The values are checked when the kit loads, and a key a kit leaves out keeps the built-in theme's. PDF, PNG, SVG and HTML (of a report or a deck) and PowerPoint set
the entries so; Word gets a `Bibliography` paragraph style with the same size and the number in its colour.

A numbered style (IEEE, Vancouver, AMA, Elsevier with titles) sets every number in a column as wide as the widest number of
its list, `[12]` or `12.`, and a gap, as Word's bibliography and LaTeX's `thebibliography` do: every entry's text starts at
one place, and its later lines start there too (`hanging` does not apply). It is measured in the body font when the
references are written out, so a list of nine is narrower than a list of twelve, and every writer uses the one width (a tab
stop in Word and PowerPoint). An entry with no number (author-date) starts at the margin, and hangs its later lines by 2.5
ems of the entry's text (`blocks.ENTRY_HANG`) when `hanging` is true.

## A journal's page: IEEE Transactions

`brand="journal-ieee"` is the page of an IEEE Transactions article: no look of its own, the layout the publisher's LaTeX
class and instructions fix. A script: `examples/showcase/journal-paper.py`.

```python
from pathlib import Path

import tabard as tb

Path("refs.bib").write_text(
    "@article{vale2021, author = {Vale, I.}, title = {A power law for creep},"
    " journaltitle = {Journal of Examples}, volume = {12}, pages = {101--118}, date = {2021}}\n",
    encoding="utf-8",
)
paper = tb.Report(
    "A Journal Paper", author="I. Vale", brand="journal-ieee", bibliography="refs.bib", section_numbers=True
)
paper.summary("## Abstract", "A power law fits the tests [@vale2021].")
paper.add("## Introduction", "Creep follows a power law [@vale2021].", tb.references())
print(paper.save("journal.pdf") or "no problems")
```

The kit sets US Letter, ten-point text in STIX Two (the Times-like faces of IEEE's own journals), two columns, black on
white, and the title on the paper with the abstract across the page. Citations are the Report's default style, `ieee`
(`[1]`). `tests/test_journals.py` builds a paper and checks each rule on the PDF, against IEEE's numbers in picas (1 pc =
12 pt):

| Rule | Source | Checked |
|---|---|---|
| US Letter, 8.5 x 11 in | IEEEtran.cls: `\DeclareOption{letterpaper}{\setlength{\paperwidth}{8.5in}...{11in}}`, the default of `\ExecuteOptions{letterpaper,10pt,twocolumn,oneside,final,journal}` | every page is 612 x 792 pt |
| 10 pt text | the same `\ExecuteOptions` line | the commonest glyph size of a body page is 10 pt |
| two columns, each "3.5 inches / 88 mm / 21 picas" wide | "Most charts, graphs, and tables are one column wide (3.5 inches / 88 mm / 21 picas) or page wide (7.16 inches / 181 millimeters / 43 picas)" (the template's instructions) | no word crosses the page's middle; each column's edges sit at 21 pc |
| text 43 pc wide, centred, columns 1 pc apart | IEEEtran.cls: `\columnsep 1pc`, `\textwidth 43pc   % 2 x 21pc + 1pc`, `\IEEEsetsidemargin{c}{0pt}` | the left edge is at (612 - 516) / 2 pt, the right column starts 264 pt from it and ends at 564 pt |
| "The reference numbers are on the line, enclosed in square brackets." | the template's instructions, References | the text cites `[1]`, no author-year; the list is numbered `[1]`, `[2]` |

Sources: IEEEtran.cls V1.8b, <https://ctan.org/pkg/ieeetran> (the class IEEE's authors use for Transactions); "Preparation of
Articles for IEEE TRANSACTIONS and JOURNALS", the template's instructions (a society's copy of the Word template:
<https://sscs.ieee.org/images/files/Transactions-template-and-instructions-on-how-to-create-your-article-formatted_4.pdf>).
Checked on 2026-12-24. IEEE publishes no page margins or body size outside its template files, so the kit takes them from
IEEEtran.

The title and the abstract run across the page above the columns (`Report.summary`); no IEEE source here fixes that, and
the test checks that a line of the abstract is wider than a column.

Not matched: IEEE's roman-numeral, small-capital headings (headings are numbered "1", "2.1" in bold), its bold abstract
and index terms, the journal's running head, and the IEEE logo and name marks (none is used). A submission is checked by
the journal, not by this page: confirm its current requirements before you send one.

## Equations

The syntax is [Typst's math](https://typst.app/docs/reference/math): `sigma_(e q)` (a subscript of two letters is
grouped and spelled `e q`, since a run of letters is a name), `sqrt(3/2 s)`, `integral_0^1 f(x) dif x`, `mat(1, 2; 3, 4)`,
`arrow.r`, `hat(x)`.

- `$..$` in a string is inline maths. `lives $10^5$ h` and `$2x$` are maths, starting with a digit or not. A price stays text: `costs $5 and $10`,
  `US$5 or US$6`; so does a `$..$` that opens on a digit and is not maths (`$5.50 and US$ 5`), and a dollar sign with a
  space after it is no delimiter. `$$..$$` is refused: use `tb.equation`.
- A fraction takes the one term before `/` and the one after it, so a numerator or denominator of more than one term
  needs its own brackets: `(sigma_i (0)) / E_i` is σ_i(0) over E_i. `sigma_i (0) / E_i` divides only the `(0)`
  (σ_i times 0 over E_i), and `sigma_i(0) / E_i` reads `(0)` as part of the subscript (σ with subscript i(0)).
- A caption reads `$..$` and `@fig:name` too (`tb.figure(fig, caption="Stops at $10^(-4)$, as in @fig:x.")`), for a figure, an
  image and a table, in every output; nothing else of Markdown, so `*stars*` and `[brackets]` stay as typed. In PowerPoint the
  maths shows its source and is reported, as inline maths does there.
- `tb.equation(source, label=None)` is a display equation, centred, with its number at the right margin when it has a
  label.
- Only maths is read: `#`, a function Typst's math does not define (`read`, `image`, `text`), a source over 4096 bytes
  or nested over 32 levels raises `MathError`, naming the part.
- The font is the kit's `math` role (`[fonts]`; STIX Two Math in the built-in theme). A font without an OpenType MATH
  table is a `BrandError`; there is no silent fallback.

## Citations

`[@key]` cites one entry, `[@a; @b]` a group, `[@key, p. 4]` adds a locator. The file is BibTeX or BibLaTeX. The style is
`ieee` (the default), `apa`, `chicago-author-date`, `elsevier-harvard`, `elsevier-with-titles`, `vancouver` (NLM's Citing
Medicine, numbers in parentheses), `vancouver-superscript`, `ama` (the American Medical Association's, raised numbers; also
`american-medical-association`), or the path of a `.csl` file; the in-text form and the reference list both follow it.
`tb.references(heading="References")` lists the cited entries, in the style's order.
A kit sets how a numbered style's numbers look with `[citations] form` (`style`, the default, keeps the style's own: `[1]`
in IEEE, `(1)` in `vancouver`, raised in `ama`; `superscript` raises them without brackets; `brackets` sets them in
line); an author-date style ignores it. An unknown key or style is a `CitationError` naming the allowed values, as is a `.csl` file with a tag of more than 64 attributes.

Known limits of the citation engine (hayagriva 0.10.1), not tabard's to fix:

- `elsevier-harvard` joins single citations in a group with a comma, not a semicolon: "(Lemaitre and Chaboche, 1990,
  Rabotnov, 1969)" (hayagriva issue #379).
- `apa` prints a year-only date of a web page or `@misc` entry as "(2019,)" (fixed in hayagriva after 0.10.1).
- `elsevier-harvard` can print a double full stop before a DOI or URL; `ieee` keeps a comma outside the closing quote of
  a title that ends in maths.

## Cross-references

`label=` on `tb.equation`, `tb.table`, `tb.figure` and `tb.image` numbers the block; its prefix says the kind: `eq:`, `fig:`,
`tbl:`. Numbers count per kind in document order; `@sec:` is for sections (below). `@eq:vm` reads "Eq. (1)", `@fig:mesh` "Fig. 1", `@tbl:results` "Table 1";
a caption reads "Figure 1. ..." and "Table 1. ...": a table's stands over it, a figure's under it (a table that breaks
across a column or page keeps its caption with the first rows). A reference carries its own word, so write `@sec:method`
alone, never "Section @sec:method" (an `InvalidError`: it would read "Section Section 2"). An unknown label is an `InvalidError`. Other `@words` (an email
address, a handle) stay text.

## Footnotes

`text[^1]` marks a footnote and `[^1]: the note` defines it, in the same string; the label is any word and is not shown.
A note is one or more paragraphs with the usual styling, maths, citations and `@` references; the numbers follow the
marks in document order, in a note too.

```python
import tabard as tb

paper = tb.Report("Creep under stress", section_numbers=True)
paper.add(
    "## Method {#sec:method}",
    "Specimens came from one heat.[^heat]\n\n[^heat]: A tube of 9Cr steel, normalised and tempered.",
    "## Results",
    "The method is in @sec:method.",
)
print(paper.save("paper-notes.pdf", "paper-notes.docx", "paper-notes.html") or "no problems")
```

- PDF, PNG and SVG set the note at the foot of its page (its column, in two columns), in the caption size; Word has real
  footnotes (`w:footnoteReference`); HTML links the mark to a list of notes at the end of the document, each with a link
  back.
- The definition must be in the same string as its mark: each string given to `add` is read alone. A mark with no
  definition stays text, as in any Markdown.
- A note nobody points to, a note pointed to twice, a note inside a note, an empty note, a note with a list, a quote, code or
  a heading in it, and a definition inside a list or a quote raise `MarkdownError` naming the label.
- A `tb.Deck` or `tb.Document` has no footnotes: it raises `InvalidError`. A deck does cite and number ([Decks](decks.md#citations-and-numbered-figures)).

## Numbered sections

`tb.Report(section_numbers=True)` numbers the headings "1", "1.1", "1.1.1" from the shallowest heading level in the content;
the summary (the abstract) and the reference list are not numbered. Authors do not type the numbers, so moving a section
renumbers it. A heading's id, `## Method {#sec:method}`, is its label, and `@sec:method` reads "Section 2" (or "Section 2.1").
An unknown label is an `InvalidError` naming the close ones; so is `@sec:` in a report that does not number its sections.
A heading that starts "Appendix", and every heading after it, is left unnumbered, as are its letters ("A", "A.1"): write "Appendix A" in the heading, and no `{#sec:}` id on it (it has no number to read).

## Columns

A journal sets the text in columns, the title block and the abstract across the page above them. `columns=2`:

```python
import tabard as tb

paper = tb.Report("Creep under stress", author="A. Researcher", title_block="plain", columns=2)
paper.summary("## Abstract", "Creep life of a 9Cr steel at three temperatures, fitted by one coupled law.")
paper.add(
    "## Introduction",
    "Creep follows Norton's law. " * 40,
    tb.table([{"T (°C)": 550, "n": 4.0}, {"T (°C)": 600, "n": 4.6}], caption="Fitted exponent", label="tbl:fit"),
    tb.table([{"Test": f"C{n:02d}", "Rate": f"{n}e-5"} for n in range(1, 9)], caption="All tests", wide=True),
    tb.equation("y = " + " + ".join(f"a_{n} x^{n}" for n in range(1, 10)), label="eq:poly", wide=True),
)
print(paper.save("paper-columns.pdf", "paper-columns.docx", "paper-columns.html") or "no problems")
```

- `columns=` is the number of columns (the kit's `[page] columns` is the default, 1; `[page] gutter`, 6 mm, is the space
  between them; `[page] measure` does not apply: a column is the measure). The title block and `summary(...)` span the page; everything else runs in the columns.
- A figure, image, table or equation fits its column, drawn for its width. `wide=True` on `tb.figure`, `tb.image`,
  `tb.table` or `tb.equation` makes it span all of them (a journal's "figure\*"): it is placed at the top or foot of the
  page it reaches, so a block that follows may be read before it, a wide equation before a lower-numbered one. The headings that end the text before it go with it.
  In one column `wide` changes nothing, so a script switches `columns=` freely. `place="top"` or `"bottom"` on a wide
  figure picks the edge it floats to (`auto` otherwise).
- A table that is longer than a column runs into the next, its header repeated. One too wide for its column is a
  problem (`table wider than its place`): make it `wide`. A wide block taller than a page cannot run on, so it is a
  problem too (`float taller than a page`): leave `wide` out.
- Captions, numbering, `@fig:` references and citations work as in one column. A display equation too wide for its
  column is reported (`equation wider than its column`): break it at a `\`, or make it `wide`; one too wide for the
  text is `equation wider than the text`: break it.
- `tb.columns(...)` is something else: a row of cards or figures in the flow.

## What each file does

| Output | Equations | Citations and references |
|---|---|---|
| PDF, PNG, SVG | Typst's own layout | text |
| HTML | MathML, drawn by the browser in the kit's math font | text |
| Word | a picture of the equation, its source the alt text; the number at a right tab | text |
| PowerPoint | a display equation is a picture; inline maths shows its source and is reported | text |

| Output | Columns |
|---|---|
| PDF, PNG, SVG | real columns; a `wide` block floats to the top or foot of a page |
| HTML | CSS columns on a screen as wide as the paper, one column on a narrower one; the summary and `wide` blocks span them |
| Word | sections of `columns` columns; the title block, the summary and each `wide` block in a one-column section |
| PowerPoint | none: a deck has no flow |

Limits: Word balances the columns above a `wide` block and sets the block where it falls, not at a page's top or foot. In
the PDF, a block that moves to the next column of the same page is not drawn again to fill the room it left, nor
reported. An inline equation in Word sits on the line's baseline by approximation; Office equations you can edit are not
written; HTML falls back to the equation's SVG for an `overline`, `underline`, `cancel` or skewed fraction, which MathML
export leaves out. Citations, equations with labels and `tb.references()` work in a `tb.Report` only.
