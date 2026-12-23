"""An animated diagram: a diagram told in scenes, saved as a GIF that loops (for a README or an email) and as a web
page with a player (play, step, scene counter). The story is made up.

Run it with a folder to write into (default `out`): `python examples/showcase/animated-diagram.py out`.
It needs the `diagrams` extra: `pip install "tabard[diagrams]"`.
"""

import sys
from pathlib import Path

import tabard as tb

out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

g = tb.Diagram("How a library book comes back", note="From the return box to the shelf")
reader = g.add("Reader", icon="user")
drop = g.add("Return box", icon="inbox")
g.link(reader, drop, "drops")
with g.box("Back room"):
    with g.scene("Each book is scanned and sorted by shelf mark"):
        sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode")
        g.link(drop, sort, "scan")
    with g.scene("Torn books go to the repair desk first"):
        fix = g.add("Repair desk", icon="wrench")
        g.link(sort, fix, "torn", dashed=True)
with g.scene("Every book ends on its shelf"):
    shelves = g.add("Shelves", icon="library")
    g.link(sort, shelves, "sort")
    g.link(fix, shelves)

out.mkdir(parents=True, exist_ok=True)  # a GIF is saved into an existing folder
problems = g.save(out / "book-returns.gif")  # loops; every scene with its halo and note
r = tb.Report("Returns")
r.add("Press play, or step with the arrows.", tb.figure(g, caption="How a book comes back (made up)."))
problems += r.save(out / "book-returns.html")  # the live form: a player
assert problems == [], problems
