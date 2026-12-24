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
    "@book{veldt2001, author = {Veldt, Anna}, title = {Cooling of Small Bodies}, publisher = {Example Press},"
    " date = {2001}}\n"
    "@article{aaltonen2015, author = {Aaltonen, Jonas}, title = {A two-parameter cooling law},"
    " journaltitle = {Journal of Examples}, date = {2015}}\n",
    encoding="utf-8",
)
paper = tb.Report(
    "A two-parameter cooling law",
    author="A. Researcher¹ and B. Author²\n¹ Department of Examples, Placeholder University\n² Institute of Samples",
    date="December 2026",
    bibliography="refs.bib",
    citation_style="ieee",
    # citation_style="apa",  # or "elsevier-harvard"
    section_numbers=True,
    title_block="plain",
)
paper.summary("## Abstract", "A sample cools in still air. We fit its temperature with two parameters [@aaltonen2015].")
paper.add(
    "## Introduction {#sec:intro}",
    "Newton's law of cooling [@veldt2001] has one rate. @sec:method describes the readings, @sec:model adds a "
    "second rate, and @sec:results fits both to the readings.[^air]\n\n[^air]: Still air at 20 °C.",
    "## Method {#sec:method}",
    "The temperature of each sample was read every minute for an hour. The readings are made up, and each "
    "sample was left alone in the room from the first reading to the last, so that nothing but the air cooled it.",
    "## Model {#sec:model}",
    "The temperature $T$ of the sample falls towards the air's, $T_0$, at the rate $k$, @eq:cool [@veldt2001, p. 8].",
    tb.equation("dot(T) = -k (T - T_0)", label="eq:cool"),
    "A second parameter $beta$ makes the rate depend on the temperature: after a time $t$ it is @eq:law.",
    tb.equation("T(t) = T_0 + (T_i - T_0) e^(-k t^beta)", label="eq:law"),
    "## Results {#sec:results}",
    "@tbl:fit lists the fitted constants; @eq:law with them follows each reading within 0.5 °C.",
    tb.table(
        [["A", "0.042", "1.10"], ["B", "0.057", "0.95"]],
        columns=["Sample", "k", "β"],
        caption="Fits",
        label="tbl:fit",
    ),
    "## Conclusion",
    "One law with two constants describes both samples. The rate is a little higher for the smaller one.",
    tb.references(),
)
print(paper.save("paper.pdf", "paper.png", "paper.html", "paper.docx") or "no problems")
```

- Starters: `tabard example two-column-paper` (a journal paper in two columns, a wide table) and `tabard example
  equations` (inline, display, matrix, cases and aligned maths, with `@eq:` references).
- A fraction takes one term each side of `/`: a numerator or denominator of more than one term needs brackets,
  `(sigma_i (0)) / E_i`. `sigma_i (0) / E_i` divides only the `(0)`, and `sigma_i(0) / E_i` puts `(0)` in the subscript.
- `citation_style=` is `ieee` (the default), `apa`, `chicago-author-date`, `elsevier-harvard`, `elsevier-with-titles`, `vancouver`, `vancouver-superscript`, `ama`
  (or `american-medical-association`), or the path of a `.csl` file. An unknown key, label or style raises at once and names the allowed values.
- A label starts with its kind: `eq:` (`tb.equation`), `fig:` (`tb.figure`, `tb.image`), `tbl:` (`tb.table`). No label, no
  number. Numbers count per kind in document order; a captioned figure or table reads "Figure 1. ..." and "Table 1. ...".
- Equations are pictures in Word and PowerPoint (the source is the alt text), MathML in HTML. Inline maths in a `.pptx` is shown
  as its source and reported as a problem. The font is the kit's `math` role (STIX Two Math in the built-in theme).
- Citations and references work in a `tb.Report` and a `tb.Deck` (`tb.Deck(..., bibliography=...)`; not in a title or notes); a `tb.Document` raises `InvalidError`.
- Two columns, as a journal: `tb.Report(..., title_block="plain", columns=2)`. The title block and `r.summary(...)` (the
  abstract) span the page; a figure, table, image or equation fits its column, and `wide=True` on `tb.figure`, `tb.image`,
  `tb.table` or `tb.equation` spans both (a journal's "figure*"), placed at the top or foot of a page. A table too wide
  for a column, or an equation too long for one, is a problem: make it `wide`. In Word the columns are sections, in HTML CSS
  columns on a wide screen and one on a phone; a deck has none.
- An IEEE Transactions page: `tb.Report(..., brand="journal-ieee", bibliography=..., section_numbers=True)` (US Letter, 10 pt, two
  columns of 3.5 in, `[1]` citations; `examples/showcase/journal-paper.py`). No other journal is built in.
- Footnotes: `Text.[^1]` in a string and `[^1]: the note` in the same string (a mark with no definition stays text; a note is
  paragraphs only, with maths, citations and `@` references in it). PDF sets it at the page foot, Word has real footnotes, HTML
  a list at the end with links back; a deck or document raises `InvalidError`.
- Numbered sections: `tb.Report(..., section_numbers=True)` numbers the headings 1, 1.1 (not the summary or the references);
  `## Method {#sec:method}` names one and `@sec:method` reads "Section 2". An unknown label raises, and "Section @sec:method" does (the reference already says "Section"): write `@sec:method` alone. A table's caption stands over it, a figure's under it. A heading starting "Appendix" (and those after it) is not numbered: write its letter, "Appendix A".
