# Paper: equations, citations, footnotes, numbered sections

A research paper is a `tb.Report` with a bibliography. Equations are Typst math syntax (no LaTeX: `sigma_(e q)`,
`sqrt(3/2 s)`, `integral_0^1 f(x) dif x`; multi-letter names are words, so write `e q` for a subscript of two letters;
https://typst.app/docs/reference/math). `$..$` in a string is inline maths (`costs $5 and $10` stays text); a display
equation is `tb.equation(...)`. Citations are `[@key]` and `[@a; @b, p. 4]` in a string, keys from a BibTeX or BibLaTeX
file. `label=` numbers a block; `@eq:name`, `@fig:name` and `@tbl:name` in a string become "Eq. (1)", "Fig. 1", "Table 1".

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
r = tb.Report("Creep under multi-axial stress", author="A. Researcher", bibliography="refs.bib", citation_style="ieee")
r.add(
    "## Introduction",
    "Creep follows Norton's law [@norton1929], $dot(epsilon) = A sigma^n$, with the von Mises stress, @eq:vm.",
    tb.equation("sigma_(e q) = sqrt(3/2 s_(i j) s_(i j))", label="eq:vm"),
    "Damage grows with the strain rate [@kachanov1958, p. 28]; @tbl:fit lists the constants.",
    tb.table([{"T (°C)": 550, "n": 4.0}, {"T (°C)": 600, "n": 4.6}], caption="Fitted exponent", label="tbl:fit"),
    tb.references(),  # the cited entries, in the style's order
)
print(r.save("paper.pdf", "paper.png", "paper.html", "paper.docx") or "no problems")
```

- `citation_style=` is `ieee` (the default), `apa`, `chicago-author-date`, `elsevier-harvard`, `elsevier-with-titles`, or the
  path of a `.csl` file. An unknown key, label or style raises at once and names the allowed values.
- A label starts with its kind: `eq:` (`tb.equation`), `fig:` (`tb.figure`, `tb.image`), `tbl:` (`tb.table`). No label, no
  number. Numbers count per kind in document order; a captioned figure or table reads "Figure 1. ..." and "Table 1. ...".
- Equations are pictures in Word and PowerPoint (the source is the alt text), MathML in HTML. Inline maths in a `.pptx` is shown
  as its source and reported as a problem. The font is the kit's `math` role (STIX Two Math in the built-in theme).
- Citations and references only work in a `tb.Report`; a `tb.Deck` or `tb.Document` raises `InvalidError`.
- Two columns, as a journal: `tb.Report(..., title_block="plain", columns=2)`. The title block and `r.summary(...)` (the
  abstract) span the page; a figure, table, image or equation fits its column, and `wide=True` on `tb.figure`, `tb.image`,
  `tb.table` or `tb.equation` spans both (a journal's "figure*"), placed at the top or foot of a page. A table too wide
  for a column, or an equation too long for one, is a problem: make it `wide`. In Word the columns are sections, in HTML CSS
  columns on a wide screen and one on a phone; a deck has none.
- Footnotes: `Text.[^1]` in a string and `[^1]: the note` in the same string (a mark with no definition stays text; a note is
  paragraphs only, with maths, citations and `@` references in it). PDF sets it at the page foot, Word has real footnotes, HTML
  a list at the end with links back; a deck or document raises `InvalidError`.
- Numbered sections: `tb.Report(..., section_numbers=True)` numbers the headings 1, 1.1 (not the summary or the references);
  `## Method {#sec:method}` names one and `@sec:method` reads "Section 2". An unknown label raises, and "Section @sec:method" does (the reference already says "Section"): write `@sec:method` alone. A table's caption stands over it, a figure's under it. A heading starting "Appendix" (and those after it) is not numbered: write its letter, "Appendix A".
