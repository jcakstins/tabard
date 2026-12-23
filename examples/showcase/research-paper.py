"""A research paper with made-up data: equations (display, aligned, cases, a matrix), an annotated matplotlib figure
and an Altair chart, a table, citations and the reference list from a BibLaTeX file. The authors, data and
references are illustrative. PDF, PNG pages to look at, one web page and a Word file.

Run it with a folder to write into (default `out`): `python examples/showcase/research-paper.py out`.
It needs the `charts` and `matplotlib` extras: `pip install "tabard[charts,matplotlib]"`.
"""

import sys
from pathlib import Path

import altair as alt

import tabard as tb

here = Path(__file__).resolve().parent
out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

# made-up tests: strain after 1000 h at a constant stress, (stress / 160 MPa) to the power 4
stress = [60, 80, 100, 120, 140, 160]
strain = [round((s / 160) ** 4, 3) for s in stress]

fig, ax = tb.chart()  # matplotlib in the brand
ax.plot(stress, strain, marker="o")
ax.set(xlabel="Stress (MPa)", ylabel="Strain (%)")
ax.annotate(
    "the 1 % limit",
    xy=(160, 1.0),
    xytext=(90, 0.75),
    arrowprops={"arrowstyle": "-|>", "color": "black", "linewidth": 1.2},
)

rows = [{"stress": s, "strain": e, "series": "tests"} for s, e in zip(stress, strain, strict=True)]
chart = (
    alt.Chart(alt.Data(values=rows))
    .mark_line(point=True)
    .encode(
        x=alt.X("stress:Q", title="Stress (MPa)"),
        y=alt.Y("strain:Q", title="Strain (%)", scale=alt.Scale(type="log")),
    )
)

paper = tb.Report(
    "Creep of a tempered steel: a worked example",
    subtitle="Made-up data and references, to show what a paper looks like",
    author="I. Vale and N. Okoro",
    date="December 2026",
    title_block="plain",
    bibliography=here / "research-paper.bib",
    section_numbers=True,
    columns=2,
)
paper.summary(
    "## Abstract",
    "We fit the creep rate of a tempered steel with a power law [@vale2021] and a damage variable "
    "[@harrow2015; @lindqvist2019]. The tests are illustrative.",
)
paper.add(
    "## Introduction",
    "Creep follows a power law [@vale2021], $dot(epsilon) = A sigma^n$, in the stress $sigma$. Damage grows with the "
    "strain rate, as in @eq:damage.",
    tb.equation("dot(omega) = (B sigma^chi) / ((1 - omega)^phi)", label="eq:damage"),
    "## Method",
    "The fit has two regimes, @eq:regimes, and the stresses of the three tests form the matrix in @eq:tests.",
    tb.equation(
        'dot(epsilon) = cases(A sigma^n & "if" sigma <= sigma_0, A sigma_0^n e^(beta (sigma - sigma_0)) & "otherwise")',
        label="eq:regimes",
    ),
    tb.equation(
        "(sigma_1 + sigma_2)^2 &= sigma_1^2 + 2 sigma_1 sigma_2 + sigma_2^2 \\ sigma_(e q) &= sqrt(3 J_2)",
        label="eq:aligned",
    ),
    tb.equation("bold(S) = mat(60, 80, 100; 120, 140, 160)", label="eq:tests"),
    "## Results",
    "@tbl:fit lists the constants, @fig:curve marks the 1 % limit and @fig:log shows the same tests on a log axis.",
    tb.table(
        [
            {"Temperature": "550 °C", "n": 4.0, "Rupture (h)": "12 400"},
            {"Temperature": "600 °C", "n": 4.6, "Rupture (h)": "3 100"},
        ],
        caption="Fitted exponent and time to rupture (illustrative).",
        label="tbl:fit",
    ),
    tb.figure(
        fig, caption="Strain after 1000 h against stress (illustrative data), with the limit marked.", label="fig:curve"
    ),
    tb.figure(chart, caption="The same tests on a log axis.", label="fig:log"),
    tb.references(),
)
problems = paper.save(out / "research-paper.pdf")
problems += paper.save(out / "research-paper.png")  # research-paper-1.png, ...
problems += paper.save(out / "research-paper.html", out / "research-paper.docx")
assert problems == [], problems
