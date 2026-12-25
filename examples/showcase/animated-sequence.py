"""An animated sequence diagram: a Mermaid sequence told in scenes, saved as a GIF that loops (for a README or an
email) and as a web page with a player (play, step, scene counter). The story is made up.

Run it with a folder to write into (default `out`): `python examples/showcase/animated-sequence.py out`.
It needs the `mermaid` extra: `pip install "tabard[mermaid]"`.
"""

import sys
from pathlib import Path

import tabard as tb

out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

desk = tb.Diagram.from_mermaid(
    """sequenceDiagram
    participant Reader
    participant Desk
    participant Catalogue
    participant Shelf
    %% scene: The reader hands a book in
    Reader->>Desk: Return the book
    %% scene: The desk scans the barcode
    Desk->>+Catalogue: Scan barcode
    %% scene: The catalogue says where it lives
    Catalogue-->>-Desk: Shelf mark 823.9
    %% scene: A torn spine is mended first
    Note over Desk: Torn spine: mend it
    %% scene: The book goes to its shelf
    Desk->>Shelf: Shelve at 823.9
    %% scene: A receipt goes back
    Desk-->>Reader: Receipt
""",
    title="A return at the desk",
    note="Each scene brings one step of the story",
)

out.mkdir(parents=True, exist_ok=True)  # a GIF is saved into an existing folder
problems = desk.save(out / "desk-return.gif")  # loops; every scene with its halo and note
r = tb.Report("A return at the desk")
r.add("Press play, or step with the arrows.", tb.figure(desk, caption="A return at the desk (made up)."))
problems += r.save(out / "desk-return.html")  # the live form: a player
assert problems == [], problems
