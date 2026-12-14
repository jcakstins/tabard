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

`examples/paper.py` is a two-page paper with a figure, a table, five references and two styles.

## Equations

The syntax is [Typst's math](https://typst.app/docs/reference/math): `sigma_(e q)` (a subscript of two letters is
grouped and spelled `e q`, since a run of letters is a name), `sqrt(3/2 s)`, `integral_0^1 f(x) dif x`, `mat(1, 2; 3, 4)`,
`arrow.r`, `hat(x)`.

- `$..$` in a string is inline maths. `costs $5 and $10` stays text: a dollar sign with a space or a digit after it is
  not a maths delimiter. `$$..$$` is refused: use `tb.equation`.
- `tb.equation(source, label=None)` is a display equation, centred, with its number at the right margin when it has a
  label.
- Only maths is read: `#`, a function Typst's math does not define (`read`, `image`, `text`), a source over 4096 bytes
  or nested over 32 levels raises `MathError`, naming the part.
- The font is the kit's `math` role (`[fonts]`; STIX Two Math in the built-in theme). A font without an OpenType MATH
  table is a `BrandError`; there is no silent fallback.

## Citations

`[@key]` cites one entry, `[@a; @b]` a group, `[@key, p. 4]` adds a locator. The file is BibTeX or BibLaTeX. The style is
`ieee` (the default), `apa`, `chicago-author-date`, `elsevier-harvard`, `elsevier-with-titles`, or the path of a `.csl` file;
the in-text form and the reference list both follow it. `tb.references(heading="References")` lists the cited entries, in
the style's order. An unknown key or style is a `CitationError` naming the allowed values.

## Cross-references

`label=` on `tb.equation`, `tb.table`, `tb.figure` and `tb.image` numbers the block; its prefix says the kind: `eq:`, `fig:`,
`tbl:`. Numbers count per kind in document order. `@eq:vm` reads "Eq. (1)", `@fig:mesh` "Fig. 1", `@tbl:results` "Table 1";
a caption reads "Figure 1. ..." and "Table 1. ...". An unknown label is an `InvalidError`. Other `@words` (an email
address, a handle) stay text.

## What each file does

| Output | Equations | Citations and references |
|---|---|---|
| PDF, PNG, SVG | Typst's own layout | text |
| HTML | MathML, drawn by the browser in the kit's math font | text |
| Word | a picture of the equation, its source the alt text; the number at a right tab | text |
| PowerPoint | a display equation is a picture; inline maths shows its source and is reported | text |

Limits: an inline equation in Word sits on the line's baseline by approximation; Office equations you can edit are not
written; HTML falls back to the equation's SVG for an `overline`, `underline`, `cancel` or skewed fraction, which MathML
export leaves out. Citations, equations with labels and `tb.references()` work in a `tb.Report` only.
