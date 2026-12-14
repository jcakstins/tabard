"""A short research paper: an abstract, numbered equations, a figure, a table, citations and the reference list, set in
two citation styles (IEEE and Elsevier Harvard) from the one BibLaTeX file. PDF, PNG pages to look at, one web page
(equations as MathML) and a Word file (equations as pictures) of each.

Run it with a folder to write into (default `out`): `python examples/paper.py out`.
"""

import sys
from pathlib import Path

import altair as alt

import tabard as tb

here = Path(__file__).resolve().parent
out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

# strain after 1000 h under a constant stress at each temperature, by Norton's law: (stress / 160 MPa) to the power n
tests = [
    {"stress": stress, "strain": round((stress / 160) ** n, 3), "temperature": f"{temp} °C"}
    for temp, n in (("550", 4.0), ("600", 4.6))
    for stress in (60, 80, 100, 120, 140)
]
curve = (
    alt.Chart(alt.Data(values=tests))
    .mark_line(point=True)
    .encode(
        x=alt.X("stress:Q", title="Stress (MPa)"),
        y=alt.Y("strain:Q", title="Creep strain after 1000 h (%)"),
        color=alt.Color("temperature:N", title=None),
    )
)

for style in ("ieee", "elsevier-harvard"):
    paper = tb.Report(
        "Creep of a ferritic steel under multi-axial stress",
        subtitle="A two-parameter damage law",
        author="A. Researcher",
        date="December 2026",
        title_block="plain",
        bibliography=here / "refs.bib",
        citation_style=style,
    )
    paper.summary(
        "We fit the creep rate of a ferritic steel at two temperatures with Norton's power law [@norton1929] and "
        "couple it to a damage variable [@kachanov1958; @rabotnov1969], so that one law covers the primary and the "
        "tertiary stage."
    )
    paper.add(
        "## 1 Introduction",
        "Creep follows Norton's law [@norton1929], with the strain rate $dot(epsilon) = A sigma^n$ in the stress "
        "$sigma$ and two fitted constants, $A$ and $n$. The multi-axial extension [@hayhurst1972; @lemaitre1990] "
        "replaces $sigma$ by the von Mises stress, @eq:vm.",
        tb.equation("sigma_(e q) = sqrt(3/2 s_(i j) s_(i j))", label="eq:vm"),
        "where $s_(i j)$ is the deviatoric stress. Damage grows with the strain rate as in @eq:damage "
        "[@kachanov1958, p. 28].",
        tb.equation("dot(omega) = (B sigma_(e q)^chi) / ((1 - omega)^phi)", label="eq:damage"),
        "## 2 Method",
        "Specimens of the steel were loaded in uniaxial tension at 550 °C and 600 °C, at five stresses from 60 to "
        "140 MPa each. The strain was read after 1000 h, and the constants $A$ and $n$ of Norton's law come from "
        "a straight line through the logarithms of the strain and the stress. The damage constants $B$, $chi$ and "
        "$phi$ come from the time to rupture of the same specimens, by integrating @eq:damage from $omega = 0$ "
        "to $omega = 1$.",
        "## 3 Results",
        "@tbl:fit lists the constants we fitted, and @fig:curve shows the strain they give. The exponent is higher at "
        "the higher temperature, as @eq:vm predicts for a larger stress share.",
        tb.table(
            [
                {"Temperature": "550 °C", "n": 4.0, "Rupture (h)": "12 400"},
                {"Temperature": "600 °C", "n": 4.6, "Rupture (h)": "3 100"},
            ],
            caption="Fitted exponent and time to rupture",
            label="tbl:fit",
        ),
        tb.figure(curve, caption="Creep strain after 1000 h against stress", label="fig:curve"),
        "## 4 Conclusion",
        "One damage law describes all three stages of creep with $n = 4.0$ to $4.6$ [@rabotnov1969; @lemaitre1990].",
        tb.references(),
    )
    problems = paper.save(out / f"paper-{style}.pdf")
    problems += paper.save(out / f"paper-{style}.png")  # paper-ieee-1.png, ...
    problems += paper.save(out / f"paper-{style}.html")
    problems += paper.save(out / f"paper-{style}.docx")
    assert problems == [], problems
