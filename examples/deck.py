"""A proposal for a made-up library, as a deck: PDF in light and dark, PNG slides to look at, and one HTML file to
present from (arrow keys move, N shows the notes, D switches light and dark).

Run it with a folder to write into (default `out`): `python examples/deck.py out`.
"""

import sys
from pathlib import Path

import tabard as tb

out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

branches = [
    {"Branch": "Millbrook", "Sunday visits": 410, "Share of the week": "14 %", "Staff hours": 22},
    {"Branch": "Eastgate", "Sunday visits": 365, "Share of the week": "12 %", "Staff hours": 20},
    {"Branch": "Riverbend (forecast)", "Sunday visits": 380, "Share of the week": "13 %", "Staff hours": 21},
]

d = tb.Deck("Opening on Sundays", author="Riverbend Library", date="November 2026")
d.slide(  # each slide is in one of the brand's layouts: print(tb.Brand.load().layouts) lists them and their areas
    "Opening on Sundays",
    layout="cover",
    subtitle="A twelve-week pilot at the Riverbend branch",
    notes="Thank the readers' panel: the idea came from their survey.",
)
d.slide("What readers asked for", layout="chapter")  # numbered: 01
d.slide(
    "Sunday is when most of our readers are free",
    layout="numbers",
    numbers=tb.metrics(
        tb.metric("1,840", "survey answers"),
        tb.metric("62 %", "asked for Sundays", change="+18 pt since 2024"),
        tb.metric("1 in 3", "visit less than they would like"),
    ),
    source="Readers' survey, September 2026: working parents and students named Sunday first.",
    notes="The survey ran in September, in the branch and online.",
)
d.slide(
    "Two branches already open on Sundays, and it works",
    tb.table(branches, caption="Sunday visits per week, autumn 2026"),
)
d.slide(
    "Three ways to staff a Sunday",
    tb.columns(
        tb.card("Volunteers", "Lowest cost; **lending only**, no events or help desk."),
        tb.card("A rota", "Every librarian works one Sunday in six, with a weekday off."),
        tb.card("New hours", "Two part-time posts; the full service, and no rota."),
    ),
    notes="We recommend the rota for the pilot: it needs no new posts.",
)
request = tb.Diagram("Where a Sunday request goes")  # no flow: it runs down only where right would not read
desk = request.add("Help desk", detail="the rota", icon="book-open", highlight=True)
request.link(request.add("Reader", icon="user"), desk)
for place, icon in (("Shelves", "library"), ("Study rooms", "lamp-desk"), ("Computers", "monitor")):
    request.link(desk, request.add(place, icon=icon))
d.slide(
    "Every Sunday request starts at the help desk",
    request,
    "- one librarian from the rota answers every question\n- the desk sends readers on to the room they need",
)
d.slide(
    "The pilot runs from March to May",
    "- open 11:00 to 17:00, lending, study rooms and the help desk\n"
    "- staffed by the rota, one librarian in six each Sunday\n"
    "- visits counted at the door, compared with Millbrook and Eastgate",
    tb.note("The children's room stays closed during the pilot.", kind="warning", title="One limit"),
)
d.slide("We decide in June, on the visits we count.")  # nothing but a title: it shows large
d.slide("Questions?", layout="end", subtitle="pilot@riverbend.example")

problems = d.save(out / "sundays.pdf")
problems += d.save(out / "sundays-dark.pdf", mode="dark")
problems += d.save(out / "sundays.png")  # one file per slide: sundays-1.png, sundays-2.png, ...
problems += d.save(out / "sundays.html")  # opens in the reader's own light or dark setting
problems += d.save(out / "sundays.pptx")  # PowerPoint: editable text, tables and the brand's layouts
assert problems == [], problems
