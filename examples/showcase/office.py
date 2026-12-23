"""One brand, Word and PowerPoint: a report and a deck saved as .docx and .pptx, and as templates (.dotx, .potx) that
Office's "New from template" starts from. The brand is tabard's built-in theme; swap `brand=` for your own kit. The
text is made up.

Run it with a folder to write into (default `out`): `python examples/showcase/office.py out`.
"""

import sys
from pathlib import Path

import tabard as tb

out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

r = tb.Report("Quarterly update", author="Operations", date="December 2026", title_block="band")
r.add(
    "## Deliveries",
    "Orders shipped on time rose to **97 %**.",
    tb.metrics(tb.metric("97 %", "on time", change="+4 pt")),
)
problems = r.save(out / "update.docx", out / "report.png")  # styles named after the brand, text Word can edit
problems += tb.Report("Brand").save(out / "brand.dotx")  # an empty report: a blank Word template

d = tb.Deck("Quarterly update", author="Operations")
d.slide("Quarterly update", layout="cover", subtitle="October to December")
d.slide("Orders shipped on time rose to 97 %", tb.metrics(tb.metric("97 %", "on time", change="+4 pt")))
problems += d.save(out / "update.pptx")  # the brand's layouts are slide layouts
problems += tb.Deck("Brand").save(out / "brand.potx")  # a deck with no slides: a blank PowerPoint template
problems += d.save(out / "deck.png")  # to look at: PNG slides
assert problems == [], problems
