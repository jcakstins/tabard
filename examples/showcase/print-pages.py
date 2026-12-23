"""Print pages: business cards, a badge and a certificate, each a `Document` page filled by area name, saved for the
printer with bleed and crop marks. The names and the event are made up.

Run it with a folder to write into (default `out`): `python examples/showcase/print-pages.py out`.
"""

import sys
from pathlib import Path

import tabard as tb

out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

cards = tb.Document("Business cards")
cards.page(
    layout="card-front", name="Ana Berg", role="Harbour Master", contact="+44 117 496 0123  \nana@fernhill.example"
)
cards.page(layout="card-back", company="Fernhill Harbour", line="fernhill.example")
problems = cards.save(out / "cards.pdf", bleed=3, marks=True)  # 3 mm of bleed and crop marks
problems += cards.save(out / "cards.png")

badge = tb.Document("Badge")
badge.page(
    layout="badge",
    event="Harbour Days",
    name="Joe Hale",
    role="Chief Pilot",
    organisation="Fernhill Harbour",
    ticket="Crew",
)
problems += badge.save(out / "badge.pdf", bleed=3, marks=True)
problems += badge.save(out / "badge.png")

certificate = tb.Document("Certificate of thanks", date="December 2026")
certificate.page(layout="certificate", recipient="Joe Hale", reason="for twelve years at the helm", signer="Ana Berg")
problems += certificate.save(out / "certificate.pdf")
problems += certificate.save(out / "certificate.png")
assert problems == [], problems
