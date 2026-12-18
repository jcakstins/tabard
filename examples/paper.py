"""A short research paper: an abstract, numbered equations, a table, a figure, citations and the reference list, from a
BibLaTeX file. PDF, PNG pages to look at, one web page and a Word file.

Run it with a folder to write into (default `out`): `python examples/paper.py out`.
"""

import sys
from pathlib import Path

import altair as alt

import tabard as tb

here = Path(__file__).resolve().parent
out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

# strain after 1000 h under a constant stress, by Norton's law: (stress / 160 MPa) to the power n
tests = [{"stress": s, "strain": round((s / 160) ** 4.0, 3)} for s in (60, 80, 100, 120, 140)]
curve = (
    alt.Chart(alt.Data(values=tests))
    .mark_line(point=True)
    .encode(x=alt.X("stress:Q", title="Stress (MPa)"), y=alt.Y("strain:Q", title="Creep strain after 1000 h (%)"))
)

paper = tb.Report(
    "Creep of a ferritic steel",
    author="A. Researcher",
    date="December 2026",
    title_block="plain",
    bibliography=here / "refs.bib",
)
paper.summary("We fit the creep rate of a ferritic steel with Norton's power law [@norton1929] and a damage variable.")
paper.add(
    "## 1 Introduction",
    "Creep follows Norton's law [@norton1929], $dot(epsilon) = A sigma^n$, in the stress $sigma$. Damage grows with "
    "the strain rate [@kachanov1958; @rabotnov1969], as in @eq:damage.",
    tb.equation("dot(omega) = (B sigma^chi) / ((1 - omega)^phi)", label="eq:damage"),
    "## 2 Results",
    "@tbl:fit lists the constants we fitted, and @fig:curve shows the strain they give.",
    tb.table(
        [{"Temperature": "550 °C", "n": 4.0, "Rupture (h)": "12 400"}],
        caption="Fitted exponent and time to rupture",
        label="tbl:fit",
    ),
    tb.figure(curve, caption="Creep strain after 1000 h against stress", label="fig:curve"),
    tb.references(),
)
problems = paper.save(out / "paper.pdf")
problems += paper.save(out / "paper.png")  # paper-1.png, ...
problems += paper.save(out / "paper.html", out / "paper.docx")
assert problems == [], problems
