"""A paper in the page of an IEEE Transactions article: US Letter, ten-point Times-like text, two columns of 3.5 in, the
title block and abstract across the page, numbered sections, numbered `[1]` citations. The built-in theme `journal-ieee`
sets the page, the Report's default citation style `ieee` the references. The authors, data and references are made up.

Run it with a folder to write into (default `out`): `python examples/showcase/journal-paper.py out`.
"""

import sys
from pathlib import Path

import tabard as tb

here = Path(__file__).resolve().parent
out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

paper = tb.Report(
    "Creep of a Tempered Steel: A Worked Example",
    author="I. Vale and N. Okoro",
    brand="journal-ieee",
    bibliography=here / "research-paper.bib",
    section_numbers=True,
)
paper.summary(
    "## Abstract",
    "We fit the creep rate of a tempered steel with a power law [@vale2021] and a damage variable "
    "[@harrow2015; @lindqvist2019]. The tests are illustrative.",
)
paper.add(
    "## Introduction",
    "Creep follows a power law [@vale2021], $dot(epsilon) = A sigma^n$, in the stress $sigma$. Damage grows with the "
    "strain rate, as in @eq:damage. " + "Each specimen was held at a constant stress until it ruptured. " * 12,
    tb.equation("dot(omega) = (B sigma^chi) / ((1 - omega)^phi)", label="eq:damage"),
    "## Method",
    "The fit has two regimes [@lindqvist2019]. " + "The stresses came from the rupture times of earlier runs. " * 14,
    "## Results",
    "@tbl:fit lists the constants. " + "The exponent rises with the temperature, as the damage law predicts. " * 14,
    tb.table(
        [
            {"Temperature": "550 °C", "n": 4.0, "Rupture (h)": "12 400"},
            {"Temperature": "600 °C", "n": 4.6, "Rupture (h)": "3 100"},
        ],
        caption="Fitted exponent and time to rupture (illustrative).",
        label="tbl:fit",
    ),
    "## Conclusion",
    "A power law with one damage variable fits all six tests. " * 10,
    tb.references(),
)
problems = paper.save(out / "journal-paper.pdf")
problems += paper.save(out / "journal-paper.png")  # journal-paper-1.png, ...
assert problems == [], problems
