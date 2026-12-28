"""Check tabard's live HTML where the tests cannot: in a browser, by what a reader does.

A report and a deck holding a diagram whose node opens a level (which opens another), with tooltips, drawn wider than
its place so it zooms, are saved as HTML and opened in headless Chromium (Playwright's, `uv run playwright install
chromium-headless-shell`), every request that leaves the file refused and counted. `CHECKS` says what each check
expects; none looks at pixels. Then `tabard check` (`tabard.browser`) must find nothing in them and in a report and a
deck crowded with diagrams (`crowded`), and must find each overlap `PLANTS` plants. Without the browser it says so and
passes, unless `CI` is set: CI must run it.

Run by `poe html-render` (in `full`) and by CI (project.yml), or by hand:
`uv run python tools/check_html.py [--keep FOLDER]`.

Interface:
    documents(folder)  -> this tool's documents saved into `folder`, by name
    crowded()          -> the crowded report and deck, by name (the tests lay them out in PDF: no problems)
    main(argv)         -> exit code: 0 good or nothing to check, 1 problems (listed on stderr)
"""

import argparse
import base64
import contextlib
import csv
import hashlib
import io
import itertools
import json
import math
import os
import re
import shutil
import socket
import struct
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal, get_args

from playwright.sync_api import Error, FloatRect, Locator, Page, Route, sync_playwright
from playwright.sync_api import TimeoutError as Late

import tabard as tb
from tabard import cli, engine
from tabard.brand import ColorRole
from tabard.browser import SCRIPT, check
from tabard.mermaid import PATCH
from tabard.problems import (
    LABEL_ON_LABEL,
    LABEL_ON_NODE,
    LINE_ON_TEXT,
    TEXT_ON_EDGE,
    TEXT_ON_TEXT,
    UNCOVERED,
    shared,
)

TOP = "How an order is paid"
OPENER = "Payment API"
INSIDE = "Gateway"
DEEPEST = "Charge worker"
NARROW = "How a refund is approved"
SUPPLIES = [{"Item": "=SUM(A1)", "Amount": "-5"}, {"Item": "Paper, A4", "Amount": "12"}]
ORDERS = {
    "title": "Orders a month",
    "data": {"values": [{"Month": "January", "Orders": 20}, {"Month": "February", "Orders": 80}]},
    "mark": "bar",
    "encoding": {"x": {"field": "Month", "type": "nominal"}, "y": {"field": "Orders", "type": "quantitative"}},
}
"""A Vega-Lite chart, drawn live in HTML by Vega."""
FULL_SCREEN_WAIT = 2000
"""How long a check waits for the browser to enter or leave full screen, in milliseconds: it answers within a frame."""
PILOTS = (
    ("The winter plan", "Welcome everyone."),
    ("Where we stand", "Thank the launch crew."),
    ("Pilot hours are back to plan", None),
    ("We hire a third pilot", "Ask who can start in January."),
    ("Questions?", None),
)
"""The slides of the slideshow's deck, each with its speaker's notes or none."""
BAR = (
    ("first", "First slide", "Home", "Home"),
    ("previous", "Previous slide", "ArrowLeft", "\u2190"),
    ("next", "Next slide", "ArrowRight", "\u2192"),
    ("overview", "All slides", "o", "O"),
    ("notes", "Speaker notes", "n", "N"),
    ("mode", "Dark mode", "d", "D"),
    ("full", "Full screen", "f", "F"),
)
"""Each button of a deck's control bar as a reader meets it: what it does, its name, the key that does the same (as the
keyboard names it) and the key as its tooltip shows it."""
"""A report's table: a cell a spreadsheet would run as a formula, a negative number, a comma in a cell."""
TOP_NOTE = "Every order is paid through the payment API, which retries a failed charge before it gives up."
INSIDE_NOTE = "The gateway checks the token first."
REVIEW = "A second reader checks it"
"""The tooltip of a node under a labelled link, in a diagram running down."""
PIXEL = 1.0  # the most a point under the pointer may move while the drawing zooms about it, in CSS pixels
FRAMES = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"
"""Wait two rendering updates: what input the page was given before has been handled."""


def diagram(stations: tuple[str, ...] = ("Fraud check", "Ledger", "Bank", "Receipt mail")) -> tb.Diagram:
    """Three levels, the top one a chain through `stations`: with all four, too wide for a report's measure, so it
    zooms (and its text is below the minimum in print); with one, it fits."""
    workers = tb.Diagram("Inside the workers")
    workers.link(workers.add("Queue reader", icon="inbox"), workers.add(DEEPEST, tooltip="Retries three times"))
    api = tb.Diagram("Inside the payment API", note=INSIDE_NOTE)
    gateway = api.add(INSIDE, icon="shield", tooltip="Checks the token")
    with api.box("Service"):
        handlers = api.add("Handlers", icon="code")
        pool = api.add("Workers", icon="cpu", tooltip="Scaled on queue depth", inside=workers)
    api.link(gateway, handlers, "route")
    api.link(handlers, pool, "enqueue", dashed=True)
    g = tb.Diagram(TOP, flow="right", note=TOP_NOTE)
    shop = g.add("Web shop", icon="globe", tooltip="The shopper's browser")
    opener = g.add(OPENER, icon="server", detail="3 replicas", tooltip="Stateless", inside=api)
    g.link(shop, opener, "HTTPS", tooltip="mTLS between services", highlight=True)
    last = opener
    for name in stations:
        node = g.add(name, icon="circle")
        g.link(last, node, "next")
        last = node
    return g


def narrow() -> tb.Diagram:
    """A short chain running down: far narrower than a report's measure.

    Returns:
        The diagram.
    """
    g = tb.Diagram(NARROW, flow="down")
    last = g.add("Request", icon="inbox")
    for name, label in (("Review", "submits"), ("Approve", None)):
        node = g.add(name, icon="check", tooltip=REVIEW if name == "Review" else None)
        g.link(last, node, label)
        last = node
    return g


VARIANTS = [
    (note, caption, levels) for note in (None, "A note on it.") for caption in (None, "A caption") for levels in (0, 1)
]
"""A diagram on a slide with a note or none, a caption or none, a node that opens a level or none: every way its
frame is cut from the slide's place."""


def variant(note: str | None, levels: int) -> tb.Diagram:
    """A short chain running right, with `note`; with `levels`, its middle node opens one.

    Returns:
        The diagram.
    """
    inner = tb.Diagram("Inside")
    inner.link(inner.add("Reader", icon="inbox"), inner.add("Writer", icon="cpu"))
    g = tb.Diagram("Variant", flow="right", note=note)
    start = g.add("Start", icon="inbox")
    middle = g.add("Middle", icon="server", inside=inner if levels else None)
    g.link(start, middle)
    g.link(middle, g.add("End", icon="check"))
    return g


def tower(count: int = 5) -> tb.Diagram:
    """`count` floors, one above another: a level taller than a short chain running right.

    Returns:
        The diagram.
    """
    g = tb.Diagram("Tower", flow="down")
    floors = [g.add(f"Floor {number}", icon="server") for number in range(1, count + 1)]
    for upper, lower in itertools.pairwise(floors):
        g.link(upper, lower)
    return g


def high_rise() -> tb.Diagram:
    """A short chain running right whose middle node opens a tower of sixteen floors: a level taller than a window.

    Returns:
        The diagram.
    """
    g = tb.Diagram("High rise", flow="right")
    lobby = g.add("Lobby", icon="inbox")
    lifts = g.add("Lifts", icon="server", inside=tower(16))
    g.link(lobby, lifts)
    g.link(lifts, g.add("Roof", icon="check"))
    return g


CHAIN = "flowchart LR\n a[Start] --> b[Middle] --> c[End]"
"""A short chain running right, as Mermaid."""
LEVELS = [
    ("a short chain opening a tower", lambda: tb.Diagram.from_mermaid(CHAIN, inside={"b": tower()})),
    ("the chain alone", lambda: tb.Diagram.from_mermaid(CHAIN)),
    ("the tower alone", tower),
]
"""Slides after the variants: a diagram whose level is taller than its top, then each of its levels as a diagram of
its own, in the same place."""


FOOTER = """\
format = 1
medium = "page"
description = "A report's later pages: the kit's mark at the start of the foot, the page number at its end."

[areas.body]
takes = "flow"

[areas.mark]
takes = "logo"
edge = "bottom"

[areas.page]
takes = "report"
show = ["page"]
edge = "bottom"
align = "right"
"""
"""A kit's own later pages: its logo in the footer's line."""
MARK = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="12"><rect width="12" height="12" rx="3" '
    'fill="{}"/><rect x="16" y="3" width="32" height="6" fill="{}"/></svg>'
)
BANDED = """\
format = 1
medium = "page"
description = "A report's first page: the title in on-primary on a primary band, the flow under it."

[[art]]                    # a band a little thin: drawn as a mix with the page's ground, which the check must read
shape = "rect"
color = "primary"
opacity = 0.97
box = [0, 0, 210, 60]

[areas.title]
takes = "report"
show = ["title"]
box = [20, 20, 170, 30]
size = "title"
font = "heading"
color = "on-primary"
align = "bottom-left"

[areas.body]
takes = "flow"
box = [20, 70, -20, -20]
"""

QUAY = """\
name = "Quay"

[colors.light]
primary = "#1F7A8C"

[colors.dark]
primary = "#7FC8D6"

[logos]
mark = { on-light = "on-light.svg", on-dark = "on-dark.svg" }

[page]
logo = "top-left"
"""
"""The kit: light and dark, its logo in each variant, in the title block (`[page] logo`, the first page's corner)."""


def footer_kit(folder: Path) -> Path:
    """A made-up kit in `folder` (`QUAY`): the built-in theme with a logo (`MARK`) for each mode's ground and its own
    later pages (`FOOTER`).

    Returns:
        The folder.
    """
    (folder / ".tabard" / "layouts").mkdir(parents=True, exist_ok=True)  # `documents` runs twice in one folder
    (folder / "tabard.toml").write_text(QUAY, encoding="utf-8")
    for name, ink in (("on-light", "#1F7A8C"), ("on-dark", "#E6F4F7")):
        (folder / f"{name}.svg").write_text(MARK.format(ink, ink), encoding="utf-8")
    (folder / ".tabard" / "layouts" / "report-quiet.toml").write_text(FOOTER, encoding="utf-8")
    (folder / ".tabard" / "layouts" / "banded.toml").write_text(BANDED, encoding="utf-8")
    return folder


def documents(folder: Path) -> dict[str, Path]:
    """The report and the deck, a report with the kit's logo in its footer, embedded diagrams in hosts' pages,
    Mermaid's kinds and a live chart, saved as HTML into `folder`.

    Returns:
        Each file, by name.
    """
    footer = tb.Report("Berth fees", brand=footer_kit(folder / "kit"))
    footer.add("## Proposal", "Hold the inner berths at this year's rates; raise the outer berths from April. " * 120)
    banded = tb.Report(
        "Berth fees", brand=footer_kit(folder / "kit"), layout="banded"
    )  # a title on its band, both modes
    banded.add("## Proposal", "Hold the inner berths at this year's rates; raise the outer berths from April.")
    report = tb.Report("Payments")
    report.add("## How it works", tb.figure(diagram(), caption="Open the API"))
    report.add("## Refunds", tb.figure(narrow(), caption="One reviewer"))
    report.add("## Supplies", tb.table(SUPPLIES, caption="Supplies"))
    tall = tb.Report("Floors")
    tall.add("## The building", tb.figure(high_rise(), caption="Open the lifts"))
    deck = tb.Deck("Payments")
    deck.slide("How an order is paid", diagram())
    deck.slide("Next")
    variants = tb.Deck("Variants")
    for note, caption, levels in VARIANTS:
        title = f"note {note is not None}, caption {caption is not None}, levels {levels}"
        variants.slide(title, tb.figure(variant(note, levels), caption=caption))
    for title, make in LEVELS:
        variants.slide(title, tb.figure(make(), caption="A caption"))
    pilots = tb.Deck("Harbour pilots")
    for number, (title, note) in enumerate(PILOTS, 1):
        pilots.slide(title, f"Slide {number} says so.", notes=note)
    paper = tb.Report("Paper", columns=2)
    paper.summary("## Abstract", "An abstract that spans the page. " * 12)
    paper.add(*(f"Paragraph {n}. " + "Text that runs in a column. " * 8 for n in range(12)))
    paper.add(tb.table(SUPPLIES, caption="Across", wide=True), "More text.")
    paper.save(folder / "columns.html")
    files = {
        "columns": folder / "columns.html",
        "report": folder / "report.html",
        "deck": folder / "deck.html",
        "slideshow": folder / "slideshow.html",
        "variants": folder / "variants.html",
        "footer": folder / "footer.html",
        "banded": folder / "banded.html",
        "tall": folder / "tall.html",
    }
    kinds, slides = tb.Report("Mermaid"), tb.Deck("Mermaid")
    kinds.add(tb.figure(mermaid(), caption="Open the orders API"))
    slides.slide("Orders", mermaid())
    for kind, source in MERMAID_KINDS.items():
        kinds.add(f"## {kind}", tb.figure(tb.Diagram.from_mermaid(source, title=kind), caption=kind))
        slides.slide(kind, tb.Diagram.from_mermaid(source, title=kind))
    files |= {"mermaid": folder / "mermaid.html", "mermaid-deck": folder / "mermaid-deck.html"}
    files["chart"] = folder / "chart.html"
    charted = tb.Report("Orders")
    charted.add(tb.figure(ORDERS, caption="Orders"))
    untitled = {key: value for key, value in ORDERS.items() if key != "title"}
    charted.add(tb.figure(untitled, caption="Orders by month"), tb.figure(untitled))
    charted.save(files["chart"])
    report.save(files["report"])
    # the report with the host's fonts, served from its site, whose template adds its own @font-face rules
    files["report-host-fonts"] = folder / "report-host-fonts.html"
    report.save(files["report-host-fonts"], fonts="host")
    served = files["report-host-fonts"].read_text(encoding="utf-8")
    rules = f"<style>{host_fonts(folder, 'fonts')}</style></head>"
    files["report-host-fonts"].write_text(served.replace("</head>", rules, 1), encoding="utf-8")
    tall.save(files["tall"])
    deck.save(files["deck"])
    pilots.save(files["slideshow"])
    variants.save(files["variants"])
    footer.save(files["footer"])
    banded.save(files["banded"])
    embedded = [
        tb.embed(diagram(), width=COLUMN, view="readable", mode="auto"),
        tb.embed(narrow(), width=COLUMN, mode="auto"),
    ]
    files["host"] = host(folder / "host.html", embedded, theme=None)  # its fragments and itself follow the system
    files["themed"] = host(folder / "themed.html", [tb.embed(diagram(), width=COLUMN, theme=THEME)])
    files["linked"] = host(folder / "linked.html", [tb.embed(diagram(), width=COLUMN)], sheet="h1 { margin: 0; }")
    files["column"] = host(folder / "column.html", [tb.embed(shelved(), width=COLUMN, view="readable")], text=14)
    hosted = [tb.embed(diagram(), width=COLUMN, fonts="host")]
    files["host-fonts"] = host(folder / "host-fonts.html", hosted, fonts=host_fonts(folder, "fonts"))
    files["host-fonts-missing"] = host(folder / "host-fonts-missing.html", hosted, fonts=host_fonts(folder, None))
    kinds.save(files["mermaid"])
    slides.save(files["mermaid-deck"])
    files |= {"scenes": folder / "scenes.html", "scenes-deck": folder / "scenes-deck.html"}
    scened = tb.Report("Returns")
    scened.add("## How a book comes back", tb.figure(told(), caption="Play the scenes"))
    scened.save(files["scenes"])
    scened_deck = tb.Deck("Returns")
    scened_deck.slide("How a book comes back", told())
    scened_deck.slide("Next")
    scened_deck.save(files["scenes-deck"])
    files["scenes-mermaid"] = folder / "scenes-mermaid.html"
    sequence = tb.Report("At the desk")
    sequence.add(tb.figure(tb.Diagram.from_mermaid(DESK, title="A return at the desk"), caption="Play the scenes"))
    sequence.save(files["scenes-mermaid"])
    return files


COLUMN = 540.0
"""A docs site's column, in points: where an embedded diagram is laid out."""
TOLD = (
    "Each book is scanned and sorted by shelf mark",
    "Torn books go to the repair desk first",
    "Every book ends on its shelf",
)
"""The scenes of `told`'s top level, in order."""
INSIDE_TOLD = ("The slot takes the book", "A sensor counts it")
"""The scenes of the level its return box opens."""
SCENE = round(tb.Brand.load("tabard").style("motion").scene)
"""How long a scene shows while the scenes play, in milliseconds."""
DESK_TOLD = ("The reader hands the book in", "The desk scans it", "A receipt goes back")
DESK = f"""sequenceDiagram
    participant Reader
    participant Desk
    participant Catalogue
    %% scene: {DESK_TOLD[0]}
    Reader->>Desk: Return the book
    %% scene: {DESK_TOLD[1]}
    Desk->>+Catalogue: Scan the barcode
    Catalogue-->>-Desk: Shelf mark 823.9
    %% scene: {DESK_TOLD[2]}
    Desk-->>Reader: Receipt
"""
"""A Mermaid sequence told in scenes (`DESK_TOLD`), an activation in its second."""


def told() -> tb.Diagram:
    """The library's returns told in three scenes (`TOLD`), its return box (in every scene) opening a level told in two
    (`INSIDE_TOLD`)."""
    box = tb.Diagram("Inside the return box")
    slot = box.add("Slot", icon="inbox")
    with box.scene(INSIDE_TOLD[0]):
        box.link(slot, box.add("Chute"))
    with box.scene(INSIDE_TOLD[1]):
        box.add("Sensor", icon="scan")
    g = tb.Diagram("How a library book comes back", note="From the return box to the shelf")
    reader = g.add("Reader", icon="user", tooltip="Anyone with a card")
    drop = g.add("Return box", icon="inbox", inside=box)
    g.link(reader, drop, "drops")
    with g.box("Back room"):
        with g.scene(TOLD[0]):
            sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode")
            g.link(drop, sort, "scan")
        with g.scene(TOLD[1]):
            fix = g.add("Repair desk", icon="wrench")
            g.link(sort, fix, "torn", dashed=True)
    with g.scene(TOLD[2]):
        shelves = g.add("Shelves", icon="library")
        g.link(sort, shelves, "sort")
        g.link(fix, shelves)
    return g


THEME = '[data-theme="dark"]'
"""What a host's own dark mode puts on its root (Starlight's)."""


def sha256_source(text: str) -> str:
    """`text`'s hash as a Content Security Policy source.

    Returns:
        The source, quoted.
    """
    return f"'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'"


ORIGIN = "http://host.test/"
"""Where a served host's page is opened: a site of its own, whose files are fetched from its own origin."""
SERVED = ("host-fonts", "host-fonts-missing", "report-host-fonts")
"""The documents opened from `ORIGIN`, not as files: their fonts load from the host's own addresses."""
HOST_RULES = (
    "table { display: block; overflow: auto; } "
    ':root[data-theme="dark"] { color-scheme: dark; background: #16181d; color: #e6e8ec; } '
    "@media (prefers-color-scheme: dark) { :root:not([data-theme]) { color-scheme: dark; background: #16181d; "
    "color: #e6e8ec; } }"
)
"""A docs site's own rules, which reach what it holds: its tables scroll (Starlight's, GitHub's); and its dark
ground, under its dark theme (`THEME`) or, its root naming none, when the reader's system prefers dark."""


def host_fonts(folder: Path, place: str | None) -> str:
    """A host's own `@font-face` rules for the built-in theme's body family, as a docs site serves them: each file at
    a root-relative address under `place` (the files copied there, in `folder`), or, with no place, at addresses that
    reach nothing.

    Returns:
        The rules.
    """
    font = tb.Brand.load("tabard").font("body")
    rules = []
    for file in font.files:
        if place is not None:
            (folder / place).mkdir(exist_ok=True)
            shutil.copyfile(file, folder / place / file.name)
        info = engine.font_info(file)
        style = "italic" if info.italic else "normal"
        rules.append(
            f'@font-face {{ font-family: "{font.family}"; src: url("/{place or "missing"}/{file.name}"); '
            f"font-weight: {min(info.weights)} {max(info.weights)}; font-style: {style}; }}"
        )
    return " ".join(rules)


def host(
    path: Path,
    parts: list[tb.Embed],
    *,
    text: float | None = None,
    fonts: str = "",
    rules: str = "",
    sheet: str | None = None,
    theme: str | None = "light",
) -> Path:
    """Another site's page holding `parts` inline, under its own strict policy: only what each part's `csp` names (and
    the hash of its own style), no `'unsafe-inline'`; its root names its `theme` (`THEME`'s attribute: light by
    default; none, the reader's system decides); its own rules
    (`HOST_RULES` and `rules`), its text `text` CSS pixels, or the browser's own size; `fonts`, its own `@font-face`
    rules, which load from its own origin (`font-src 'self'`) and which a download may fetch (`connect-src 'self'`);
    `sheet`, a stylesheet in a file of its own beside the page, linked (`style-src file:`): opened from disk, a file is
    an origin of its own, so the page cannot read its rules.

    Returns:
        The file.
    """
    style = HOST_RULES + ("" if text is None else f" body {{ font-size: {text}px; }}") + fonts + rules
    sources: dict[str, list[str]] = {"style-src": [sha256_source(style)]}
    if fonts:
        sources |= {"font-src": ["'self'"], "connect-src": ["'self'"]}
    link = ""
    if sheet is not None:
        path.with_suffix(".css").write_text(sheet, encoding="utf-8")
        sources["style-src"].append("file:")
        link = f'<link rel="stylesheet" href="{path.with_suffix(".css").name}">'
    for part in parts:
        for name, value in part.csp.items():
            sources.setdefault(name, []).extend(value.split())
    policy = "; ".join(f"{name} {' '.join(dict.fromkeys(values))}" for name, values in sources.items())
    path.write_text(
        '<!doctype html><html lang="en"' + ("" if theme is None else f' data-theme="{theme}"') + "><head>"
        '<meta charset="utf-8">'
        "<title>A host's page</title>"
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; {policy}">'
        f"{link}<style>{style}</style></head>"
        f"<body><h1>A host's page</h1>{''.join(f'<p>Its own text.</p>{part.html}' for part in parts)}</body></html>",
        encoding="utf-8",
    )
    return path


SHELVED = "How a book is shelved"


def shelved() -> tb.Diagram:
    """A short chain of labels only, drawn at its full size: whole, it reads in a column a good deal narrower than
    the report's.

    Returns:
        The diagram.
    """
    g = tb.Diagram(SHELVED)
    nodes = [g.add(label) for label in ("Returned", "Sorted", "Shelved")]
    for before, after in itertools.pairwise(nodes):
        g.link(before, after)
    return g


MERMAID_TIP = "Keeps every order"
MERMAID_KINDS = {
    "flowchart": "flowchart LR\n  web[Web shop] -->|HTTPS| api[Orders API] --> db[(Orders DB)]",
    "sequence": "sequenceDiagram\n  participant S as Shop\n  participant A as API\n  S->>A: order\n  A-->>S: paid",
    "state": "stateDiagram-v2\n  direction LR\n  [*] --> Open\n  Open --> Paid: pay\n  Paid --> [*]",
    "class": "classDiagram\n  direction LR\n  class Order {\n    +total: int\n  }\n  Order --> Line : holds",
    "er": "erDiagram\n  direction LR\n  ORDER ||--o{ LINE : holds",
    "gantt": "gantt\n  dateFormat YYYY-MM-DD\n  section Build\n  Design :d1, 2026-01-05, 5d\n  Code :d2, after d1, 9d",
    "mindmap": "mindmap\n  root((Orders))\n    Web\n    Shop",
    "architecture": (
        "architecture-beta\n  service api(lucide:server)[Orders API]\n  service db(lucide:database)[Orders DB]\n"
        "  api:R --> L:db"
    ),
    "pie": 'pie title Orders\n  "Web" : 60\n  "Shop" : 40',
    "block": 'block-beta\n  columns 2\n  web["Web"] api["API"]',
    "kanban": "kanban\n  todo[To do]\n    t1[Design]\n  done[Done]\n    t2[Ship]",
    "requirement": "requirementDiagram\n  requirement fast {\n    id: 1\n    text: Under a second\n  }",
    "journey": "journey\n  title Checkout\n  section Pay\n    Enter card: 3: Shopper",
    "timeline": "timeline\n  title Releases\n  2025 : Beta\n  2026 : General",
    "quadrant": "quadrantChart\n  title Reach\n  x-axis Low --> High\n  y-axis Few --> Many\n  Web: [0.3, 0.6]",
    "xychart": 'xychart-beta\n  title "Orders"\n  x-axis [jan, feb]\n  y-axis "Count" 0 --> 100\n  bar [20, 80]',
    "gitGraph": "gitGraph\n  commit\n  branch feature\n  commit\n  checkout main\n  merge feature",
    "sankey": "sankey-beta\n\nWeb,Orders,60\nShop,Orders,40",
    "packet": 'packet-beta\n  0-15: "Source port"\n  16-31: "Target port"',
    "radar": "radar-beta\n  axis speed, cost, reach\n  curve web{1, 2, 3}",
    "treemap": 'treemap-beta\n"Orders"\n    "Web": 60\n    "Shop": 40',
    "c4": 'C4Context\n  Person(shopper, "Shopper")\n  System(shop, "Shop")',
}
"""Every kind Mermaid 12 draws, small: `tabard check` must find each clean in a report and in a deck (a C4 diagram
with relations Mermaid crowds itself: `CROWDED_C4`)."""


def mermaid() -> tb.Diagram:
    """A flowchart Mermaid draws whose node opens a sequence Mermaid draws, and another node with a tooltip.

    Returns:
        The diagram.
    """
    inside = tb.Diagram.from_mermaid(
        "sequenceDiagram\n  participant G as Gateway\n  participant L as Ledger\n  G->>L: post order\n  L-->>G: posted",
        title="Inside the orders API",
    )
    return tb.Diagram.from_mermaid(
        MERMAID_KINDS["flowchart"], title="Orders", inside={"api": inside}, tooltips={"db": MERMAID_TIP}
    )


LONG = (
    "A paragraph long enough to run over several lines beside a figure and across a phone: it says what the "
    "diagram shows, why it matters to the reader, and what to do once it has been read."
)


def boxed() -> tb.Diagram:
    """Boxes, links' labels and tooltips, running down, with a level of its own and a note on each.

    Returns:
        The diagram.
    """
    inside = tb.Diagram("Inside the review", note="Two people sign every refund over the limit.")
    first = inside.add("First reader", icon="user", tooltip="Any clerk")
    inside.link(first, inside.add("Second reader", icon="user", tooltip="A manager"), "signs")
    g = tb.Diagram("Refunds in boxes", flow="down", note="The desk answers within a day.")
    with g.box("Desk"):
        ask = g.add("Request", icon="inbox", tooltip="By mail or at the desk")
        review = g.add("Review", icon="check", detail="two readers", inside=inside)
    with g.box("Bank"):
        pay = g.add("Pay out", icon="landmark")
    g.link(ask, review, "files", tooltip="The same day")
    g.link(review, pay, "approves", dashed=True)
    return g


PAYING = """sequenceDiagram
    participant S as Shop
    participant G as API gateway<br/>at the edge
    participant O as Orders
    participant P as Payments
    participant L as Ledger
    participant M as Mailer
    S->>G: pay
    G->>O: check the card and the basket
    Note over G: checks the token<br/>and its scope
    O->>P: charge it
    P-->>O: paid,<br/>with its reference
    O->>L: write it to the ledger
    L->>M: send the customer a receipt mail
    M-->>S: done
"""
"""A sequence of six participants, its lines broken by Mermaid and by the source (a name, a reply and a note)."""


def crowded() -> dict[str, tb.Report | tb.Deck]:
    """A report and a deck crowded with diagrams that open levels: right after headings, between chapters, before a
    table, at the top of a page and near its foot, beside long paragraphs, with captions, notes and none.

    Returns:
        Each, by the name its file takes.
    """
    report = tb.Report("Crowded")
    report.add("# One", "## Payments", tb.figure(diagram(("Ledger",)), caption="Right after a heading"))
    report.add(LONG, tb.figure(boxed(), caption="After a paragraph, before a table"), tb.table(SUPPLIES))
    report.add(LONG, tb.figure(narrow()), "# Two", tb.figure(diagram(("Ledger",)), caption="First in a chapter"))
    report.add(tb.note("A note right under a figure.", kind="info"))
    report.add(tb.page_break(), tb.figure(boxed(), caption="At the top of a page"), LONG, LONG, LONG)
    report.add(tb.figure(narrow(), caption="Near the foot of a page"), "## Last", LONG)
    report.add(tb.figure(tb.Diagram.from_mermaid(PAYING, title="Paying"), caption="Lines on lines"))
    deck = tb.Deck("Crowded")
    deck.slide("A diagram alone", diagram(("Ledger",)))
    deck.slide("Beside a paragraph", tb.figure(diagram(("Ledger",)), caption="With a caption"), LONG)
    deck.slide("A narrow one beside it", tb.figure(narrow(), caption="Narrow"), LONG)
    deck.slide("Between lines", "A line before it.", tb.figure(narrow(), caption="Between lines"), "A line after it.")
    deck.slide("Before a table", tb.figure(diagram(("Ledger",))), tb.table(SUPPLIES), notes="Speaker notes.")
    for tip in EDGE_TIPS:
        deck.slide("A tooltip at the edge", tb.figure(edge(tip), caption="Pushed against the window's right side"))
    scrolled = tb.Report("Scrolled")
    scrolled.add(tb.figure(stacked()))
    return {"crowded-report": report, "crowded-deck": deck, "crowded-scrolled": scrolled}


def stacked() -> tb.Diagram:
    """Running down, boxes in boxes, a level of its own running down with tooltips, notes on both, no caption: on a
    phone, a node's tooltip shows under the resting pointer before the page scrolls the node into view, and must
    follow the node."""
    room = tb.Diagram("The reading room", flow="down", note="Quiet: what is said here stays here.")
    desk = room.add("Front desk", detail="lends and takes back", highlight=True)
    rules = room.add("House rules", detail="read-only", tooltip="rules/READING.md")
    shelves = room.add("Open shelves", detail="maps, atlases", tooltip="maps/atlases")
    stacks = room.add("Stacks", detail="/east, /west, /attic")
    room.link(desk, rules, "keeps")
    room.link(desk, shelves, "fetches")
    room.link(desk, stacks, "files in")
    g = tb.Diagram("How a library runs", flow="down", note="Its branch fills in what it leaves unset.")
    with g.box("Branch"):
        hours = g.add("Hours", detail="opening, closing, holidays")
        catalogue = g.add("Catalogue", detail="finds the shelf", tooltip="Titles, authors, subjects and shelf marks")
        with g.box("Desk"):
            clerk = g.add("Clerk", detail="their rota", tooltip="Name, hours, languages, the desk they keep")
    reading = g.add("Reading room", detail="quiet", inside=room, highlight=True, tooltip="One per branch")
    vans = g.add("Vans", detail="a route each", tooltip="Or a bicycle, in the old town")
    g.link(hours, clerk, "unset")
    g.link(clerk, catalogue, "looks up")
    g.link(catalogue, reading, "shelf")
    g.link(clerk, reading, "works in")
    g.link(clerk, vans, "sends")
    return g


EDGE_TIPS = (
    "Kept for five seconds, then read again",
    "Allowed hosts only, at every level there is",
    "Reads policy; a change counts within seconds",
    "Writes policy for every box it starts",
    "Every request, with the box's own token",
    "As far as the workspace's level allows",
)
"""Tooltips of several lengths: on a phone, one pushed against the window's right side is left exactly its own
width, to a fraction of a pixel."""


def edge(tip: str) -> tb.Diagram:
    """A chain running right across its place, its last node with the tooltip `tip`.

    Returns:
        The diagram.
    """
    g = tb.Diagram("At the edge", flow="right")
    nodes = [g.add("Start", icon="inbox"), g.add("Middle", icon="server"), g.add("Next", icon="cpu")]
    nodes.append(g.add("End", icon="check", tooltip=tip))
    for one, other in itertools.pairwise(nodes):
        g.link(one, other)
    return g


def wide() -> tb.Report:
    """A report with a display equation of 59 terms, one line far wider than a phone: it scrolls in its own box, which a
    keyboard reaches (axe's `scrollable-region-focusable`).

    Returns:
        The report.
    """
    report = tb.Report("Wide")
    report.add("A line.", tb.equation("y = " + " + ".join(f"a_{n} x^{n}" for n in range(1, 60)), label="eq:wide"))
    return report


def loops() -> tb.Report:
    """A report of diagrams with one and several labelled loops on a node, running right and down: each label clear of
    its node and of the others.

    Returns:
        The report.
    """
    report = tb.Report("Loops")
    for flow in ("right", "down"):
        for labels in (["retry"], ["x", "a long label"], ["retry", "again", "later"]):
            g = tb.Diagram(f"Loops {flow}: {', '.join(labels)}", flow=flow)
            worker = g.add("Worker")
            g.link(worker, g.add("Done"), "next")
            for label in labels:
                g.link(worker, worker, label)
            report.add(tb.figure(g))
    return report


def style(css: str) -> tuple[str, str]:
    """A plant: `css` added to the page's styles.

    Returns:
        What it replaces in the page, and with what.
    """
    return "</head>", f"<style>{css}</style></head>"


GROWN = style('svg[data-live="diagram"] .link > rect { x: -2000px; y: -2000px; width: 4000px; height: 4000px; }')
"""A plant: every link's label grown over the whole level, its nodes and the other labels."""
MERMAID_GROWN = style("[data-mermaid] text { font-size: 90px !important; }")
"""A plant: every text Mermaid drew grown over its neighbours and the shapes round it."""
CROWDED_C4 = (
    'C4Context\n  title Placing an order\n  Person(shopper, "Shopper", "Buys online")\n'
    '  System(shop, "Shop", "Sells")\n  System_Ext(bank, "Bank", "Takes payment")\n'
    '  System_Ext(courier, "Courier", "Delivers")\n  Rel(shopper, shop, "Buys", "HTTPS")\n'
    '  Rel(shop, bank, "Charges", "ISO")\n  Rel(shop, courier, "Ships", "API")'
)
"""A C4 context Mermaid 12 crowds itself (its relations' labels at the middle of straight lines across its grid, over
a neighbour): `tabard check` must say so."""
SELF_MESSAGE = (
    "sequenceDiagram\n  participant D as Desk\n  participant S as Store\n  D->>S: asks for the parcel\n"
    "  S->>S: finds it once\n  S-->>D: hands it over"
)
"""A sequence with a message to itself, its label Mermaid 12 sets across the participant's own lifeline (a line
`<line>` its style sheet fills): on its patch, clean; with the patch clear (`CLEARED`), `tabard check` must say so."""
CLEARED = (f'class="{PATCH}"', f'class="{PATCH}" fill-opacity="0"')
"""A message label's patch made clear in saved HTML: the lifeline under it shows through its letters."""
PLANTS: dict[str, tuple[str, tuple[str, str], str]] = {
    "a node a later scene brings, grown over the rest (seen only where its scene shows)": (
        "scenes",
        style(
            'svg[data-live="diagram"] .node[data-scenes="2 3"] > rect { x: -2000px; y: -2000px; width: 4000px; '
            "height: 4000px; }"
        ),
        "two nodes overlap",
    ),
    "a link's label over a node": ("report", GROWN, LABEL_ON_NODE),
    "a sequence's lines pulled together": (
        "crowded-report",
        style("[data-mermaid] text.messageText + text.messageText { transform: translateY(-3px); }"),
        TEXT_ON_TEXT,
    ),
    "two links' labels over each other": ("report", GROWN, LABEL_ON_LABEL),
    "the toolbar moved over the drawing": (
        "report",
        style('svg[data-live="toolbar"] { transform: translateY(-120px); }'),
        "the drawing and the toolbar overlap",
    ),
    "a figure pulled up over the heading above it": (
        "report",
        style("figure.figure { margin-top: -80px; }"),
        "overlaps the page around it",
    ),
    "a note's lines pushed out of its band": (
        "report",
        style('[data-live="note"] > [data-at] { transform: translateY(40px); }'),
        "a line of the note runs out of its band",
    ),
    "the toolbar pushed out of the window": (
        "report",
        style('svg[data-live="toolbar"] { transform: translateX(1500px); }'),
        "the toolbar runs out of the window",
    ),
    "a button pushed out of the toolbar": (
        "report",
        style('svg[data-live="toolbar"] [data-control="in"] { transform: translateY(60px); }'),
        "a button runs out of the toolbar",
    ),
    "a node grown over its neighbours": (
        "report",
        style(
            '.node[data-node="n1"] > rect { transform: scale(4); transform-box: fill-box; transform-origin: center; }'
        ),
        "two nodes overlap",
    ),
    "a node's text pushed out of it": (
        "report",
        style('.node[data-node="n0"] > text { transform: translateX(300px); }'),
        "a node's text runs out of it",
    ),
    "Mermaid's texts grown over each other": ("mermaid", MERMAID_GROWN, TEXT_ON_TEXT),
    "Mermaid's texts grown over its shapes' edges": ("mermaid", MERMAID_GROWN, TEXT_ON_EDGE),
    "a Mermaid link's label without its patch: its line runs through it": (
        "mermaid",
        style("[data-mermaid] .edgeLabel rect.background { opacity: 0 !important; }"),
        LINE_ON_TEXT,
    ),
    "a node pushed out of the drawing": (
        "report",
        style('.node[data-node="n0"] { transform: translateX(-3000px); }'),
        "the drawing cuts a node fitted whole",
    ),
    "a tooltip pushed onto its node": (
        "report",
        style("#tabard-diagram-tooltip { transform: translateY(30px); }"),
        "the tooltip covers what it describes",
    ),
    "a tooltip pushed out of the window": (
        "report",
        style("#tabard-diagram-tooltip { transform: translateX(3000px); }"),
        "the tooltip runs out of the window",
    ),
    "the download menu pushed out of the window": (
        "report",
        style(".tabard-diagram-menu { transform: translateX(3000px); }"),
        "the download menu runs out of the window",
    ),
    "the download menu pulled over its button": (
        "report",
        style(".tabard-diagram-menu { transform: translateY(-20px); }"),
        "the download menu covers its button",
    ),
    "a heading too wide for a phone": (
        "report",
        style("main h2 { white-space: nowrap; font-size: 90px; }"),
        "text runs out of the window",
    ),
    "a character the page shows that its fonts were cut down without": (
        "report",
        ('<main class="measure">', '<main class="measure"><p>ß</p>'),
        UNCOVERED,
    ),
    "the diagrams' script broken": (
        "report",
        ("const look = JSON.parse(svg.dataset.look);", "const look = JSON.parse('{');"),
        "a script failed",
    ),
    "a slide's toolbar put in the middle of its drawing": (
        "deck",
        ("y + crumbs + middle, tools.wide", "y + crumbs + middle / 2, tools.wide"),
        "the drawing and the toolbar overlap",
    ),
    "a slide's pieces rising though the reader asks for less motion": (
        "deck",
        style(".slide.current .layer:not(.ground) { animation: tabard-rise 5s both; }"),
        "an animation runs although the reader asks for less motion",
    ),
    "a node named without the words it shows": (
        "report",
        ("`${text(node)}, opens a level`", "`Open it`"),
        "axe label-content-name-mismatch",
    ),
    "a picture without words for a reader who cannot see it": (
        "report",
        ("</body>", '<img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" width="40" height="40"></body>'),
        "axe image-alt",
    ),
    "text in the colour of its ground, in every mode (a 1:1 ratio, which axe leaves 'incomplete')": (
        "report",
        style("html, body, body * { background: #fff !important; color: #fff !important; }"),
        "axe color-contrast (serious): Element has a 1:1 contrast ratio",
    ),
    "a control button without a name": (
        "slideshow",
        ('aria-label="First slide" title="First slide (Home)" ', ""),
        "axe button-name",
    ),
    "speaker notes in a colour that does not read on their ground": (
        "slideshow",
        style(":root[data-notes] .notes { background: #ffffff; color: #f0f0f0; }"),
        "axe color-contrast",
    ),
    "a slide's button in the overview without a name": (
        "slideshow",
        ('aria-label="Slide 2: Where we stand"', 'aria-label=""'),
        "axe button-name",
    ),
    "a slide's diagram pushed up onto the slide's title": (
        "deck",
        style(".slide.current .layer:has(svg[data-live]) { transform: translateY(-100px); }"),
        "overlaps the page around it",
    ),
}
"""Each overlap or cut `tabard check` must report, planted in this tool's report or deck: the document, what is replaced
in its page, and what the check must say of it."""


def dark_only(folder: Path, report: Path) -> list[str]:
    """`tabard check` finds a fault only the dark mode shows, in that mode alone, and says so: in `report` (a page with
    a switch) and in a fragment that follows its host's theme, each drawn over the text above it in the dark; and a
    host that whitens the dark ground of a fragment that follows the reader's system: faint text in the dark mode
    alone. A white host holding that fragment unchanged is clean: the fragment's frame has its own ground.

    Returns:
        The problems, each naming what it checked.
    """
    dark = {"report": folder / "dark-report.html", "themed host": folder / "dark-themed.html"}
    old, new = style(".for-dark { margin-top: -80px; }")
    dark["report"].write_text(report.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    lifted = '.tabard-embed [data-mode="dark"] { margin-top: -120px; }'
    host(dark["themed host"], [tb.embed(diagram(), width=COLUMN, theme=THEME)], rules=lifted)
    problems = []
    # a host that stays white holding a fragment that follows the system: the fragment's own ground keeps it readable
    white = host(folder / "white.html", [tb.embed(diagram(), width=COLUMN, mode="auto")])
    if unread := [str(problem) for problem in check(white) if "color-contrast" in problem.what]:
        problems.append(f"a fragment that follows the system is faint on a white host: {unread}")
    # the same host whitening the fragment's dark ground: its dark bands' text is faint on white
    whitened = 'body .tabard-embed [data-mode="dark"] { background: #fff; }'
    faded = host(folder / "whitened.html", [tb.embed(diagram(), width=COLUMN, mode="auto")], rules=whitened)
    faint = [problem for problem in check(faded) if "color-contrast" in problem.what]
    if not faint or not all(" in dark mode" in problem.where for problem in faint):
        problems.append(f"tabard check missed the whitened host's faint dark text: it found {[str(p) for p in faint]}")
    for name, path in dark.items():
        found = [problem for problem in check(path) if "overlaps the page around it" in problem.what]
        if not found or not all(" in dark mode" in problem.where for problem in found):
            problems.append(
                f"tabard check missed the {name}'s fault in its dark mode alone: it found {[str(p) for p in found]}"
            )
    return problems


CALLS_OUT = (
    '<!doctype html><html lang="en"><meta charset="utf-8"><title>Calls out</title><p>A page that calls out.</p>'
    '<script>new WebSocket("ws://127.0.0.1:{port}/"); fetch("http://127.0.0.1:{port}/").catch(() => {{}});</script>'
)
"""A page whose script opens a WebSocket and fetches, both to `port` on this machine."""


def offline(folder: Path) -> list[str]:
    """`tabard check` lets a page reach nothing beyond its file: a server the page calls (a WebSocket, a fetch) sees no
    connection.

    Returns:
        The problems: one when a connection came.
    """
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.setblocking(False)
        page = folder / "calls-out.html"
        page.write_text(CALLS_OUT.format(port=server.getsockname()[1]), encoding="utf-8")
        check(page)
        try:
            server.accept()[0].close()
        except BlockingIOError:  # nothing came: the page reached nothing
            return []
    return ["tabard check let a page's script reach a server on this machine (CALLS_OUT)"]


WORKERS = 4
"""How many `tabard check` runs `checked` makes at once, each in a browser of its own (about half a GB): a CI runner's
cores. One after another, they took 23 minutes on a laptop, longer than CI's job allows."""


def checked(folder: Path) -> list[str]:
    """`tabard check` (`browser.check`) finds nothing wrong in this tool's documents, nor in a report and a deck crowded
    with diagrams (`crowded`), nor in labelled loops (`loops`), nor in an equation wider than a phone (`wide`); it
    finds each of `PLANTS`, and what only the dark mode shows there alone (`dark_only`); a page reaches no server
    through it (`offline`); the same file gives the same problems; the command exits with 1 on problems, else 0. The
    files are written first, here, then checked `WORKERS` at a time.

    Returns:
        The problems, each naming what it checked.
    """
    files = documents(folder)
    for name, document in {**crowded(), "loops": loops(), "wide": wide()}.items():
        files[name] = folder / f"{name}.html"
        document.save(files[name])
    problems: list[str] = []
    planted: dict[str, tuple[Path, str]] = {}  # each plant in a file of its own, to be checked at once
    for number, (name, (target, (old, new), expected)) in enumerate(PLANTS.items()):
        page = files[target].read_text(encoding="utf-8")
        if old not in page:
            problems.append(f"{name}: the {target} holds no {old!r} to plant it in")
            continue
        planted[name] = (folder / f"planted-{number}.html", expected)
        planted[name][0].write_text(page.replace(old, new, 1), encoding="utf-8")
    crowded_c4 = tb.Report("Placing an order")
    crowded_c4.add(tb.figure(tb.Diagram.from_mermaid(CROWDED_C4, title="Placing an order")))
    crowded_c4.save(folder / "c4.html")
    self_message = tb.Report("At the desk")
    self_message.add(tb.figure(tb.Diagram.from_mermaid(SELF_MESSAGE, title="At the desk")))
    self_message.save(folder / "self.html")
    cleared = folder / "cleared.html"
    cleared.write_text((folder / "self.html").read_text(encoding="utf-8").replace(*CLEARED), encoding="utf-8")
    grown = folder / "grown.html"
    grown.write_text(files["report"].read_text(encoding="utf-8").replace(*GROWN, 1), encoding="utf-8")
    with ThreadPoolExecutor(WORKERS) as pool:  # each `check` starts a Playwright of its own, as each thread needs
        on_files = {name: pool.submit(check, path) for name, path in files.items()}
        on_plants = {name: pool.submit(check, path) for name, (path, _) in planted.items()}
        on_c4 = pool.submit(check, folder / "c4.html")
        on_self = pool.submit(check, folder / "self.html")
        on_cleared = pool.submit(check, cleared)
        twice = pool.submit(check, grown), pool.submit(check, grown)
    problems += [f"tabard check on the {name}: {problem}" for name, on in on_files.items() for problem in on.result()]
    for name, (_, expected) in planted.items():
        found = on_plants[name].result()
        if not any(expected in problem.what for problem in found):
            problems.append(f"tabard check missed {name}: it found {[str(problem) for problem in found]}")
    if not {TEXT_ON_TEXT, TEXT_ON_EDGE} & {problem.what for problem in on_c4.result()}:
        problems.append("tabard check missed the texts Mermaid crowds in a C4 context (CROWDED_C4)")
    if LINE_ON_TEXT in {problem.what for problem in on_self.result()}:
        problems.append("a lifeline runs through a message's label (SELF_MESSAGE): its patch does not hide it")
    if LINE_ON_TEXT not in {problem.what for problem in on_cleared.result()}:
        problems.append("tabard check missed the lifeline through a message's label (SELF_MESSAGE, CLEARED)")
    if twice[0].result() != twice[1].result():
        problems.append("tabard check found other problems in the same file the second time")
    problems += dark_only(folder, files["report"])
    problems += offline(folder)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        codes = cli.main(["check", str(files["deck"])]), cli.main(["check", str(files["deck"]), str(grown)])
    if codes != (0, 1):
        problems.append(f"tabard check exits with {codes}, not 0 without problems and 1 with")
    with contextlib.chdir(folder), contextlib.redirect_stdout(io.StringIO()):
        relative = files["deck"].name
        if check(Path(relative)) != check(files["deck"]):
            problems.append(
                f"tabard check of the relative path {relative!r} finds other problems than of its full path"
            )
    return problems


# --- the checks: each takes a page opened on its document and returns its problems ------------------------------------


def live(page: Page) -> Locator:
    """The diagram the reader sees (the page holds one per mode).

    Returns:
        Its `<svg>`.
    """
    return page.locator('svg[data-live="diagram"]').filter(visible=True).first


def shown(page: Page) -> list[str]:
    """The levels of the diagram the reader sees that are not hidden.

    Returns:
        Their numbers.
    """
    return live(page).evaluate(
        "(svg) => [...svg.querySelectorAll('g[data-level]:not([display])')].map((g) => g.dataset.level)"
    )


def opener(page: Page, level: str = "0") -> Locator:
    """The first node of `level` that opens another.

    Returns:
        The node.
    """
    return live(page).locator(f'g[data-level="{level}"] [data-opens]').first


def view(page: Page) -> list[float]:
    """The part of the drawing the reader sees: its view box, left, top, width and height.

    Returns:
        The four numbers.
    """
    return [float(number) for number in (live(page).get_attribute("viewBox") or "").split()]


def fitted(page: Page, level: str) -> list[float]:
    """The view box `level` is shown in when it fits its place.

    Returns:
        The four numbers.
    """
    view = live(page).locator(f'g[data-level="{level}"]').get_attribute("data-view") or ""
    return [float(number) for number in view.split()]


def whole(shown: list[float], level: list[float]) -> bool:
    """Whether the view `shown` holds a level's view (`level`) whole, at its top and centred across, as wide or as tall
    as it: the drawing's box, of fixed proportions, adds room under it or on either side.

    Returns:
        Whether it does.
    """
    placed = abs(shown[0] + shown[2] / 2 - level[0] - level[2] / 2) < 0.01 and abs(shown[1] - level[1]) < 0.01
    covers = shown[2] >= level[2] - 0.01 and shown[3] >= level[3] - 0.01
    return placed and covers and (abs(shown[2] - level[2]) < 0.01 or abs(shown[3] - level[3]) < 0.01)


def control(page: Page, name: str) -> Locator:
    """The toolbar's button `name` (in, out, fit; play, stop, previous, next: the player's) the reader sees, in its
    band under the drawing.

    Returns:
        The button.
    """
    return page.locator(f'[data-live="toolbar"] [data-control="{name}"]').filter(visible=True).first


def click_opens_a_level(page: Page) -> list[str]:
    """A click on a node shows its level alone, with its nodes, and its breadcrumb the way to it; a click on the way
    goes back."""
    opener(page).click()
    problems = [] if shown(page) == ["1"] else [f"a click on the node shows levels {shown(page)}, not ['1']"]
    words = live(page).locator('g[data-level="1"]').evaluate("(g) => g.textContent")
    if INSIDE not in words:
        problems.append(f"the opened level holds {words!r}: not its nodes")
    way = page.locator('[data-live="breadcrumb"] [data-at="1"]').filter(visible=True).first
    if not way.is_visible() or TOP not in way.evaluate("(g) => g.textContent"):
        problems.append("the opened level's breadcrumb does not show the way to it")
    way.locator(".crumb").first.click()
    if shown(page) != ["0"]:
        problems.append(f"the way back shows levels {shown(page)}, not ['0']")
    return problems


def keys_open_and_close_levels(page: Page) -> list[str]:
    """Enter on a focused node opens its level, twice down; Escape goes up, twice (each node on the way has a
    tooltip); the focus is back on the node, its tooltip hidden: only the reader's own pointing or focus shows it."""
    opener(page).focus()
    page.keyboard.press("Enter")
    problems = [] if shown(page) == ["1"] else [f"Enter on the node shows levels {shown(page)}"]
    opener(page, "1").focus()
    page.keyboard.press("Enter")
    if shown(page) != ["2"]:
        problems.append(f"Enter on the level's node shows levels {shown(page)}")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    if shown(page) != ["0"]:
        problems.append(f"Escape twice shows levels {shown(page)}, not ['0']")
    focused = page.evaluate("() => document.activeElement?.getAttribute('aria-label')")
    if focused != f"{OPENER}, 3 replicas, opens a level":
        problems.append(f"after Escape the focus is on {focused!r}, not the node that opened the level")
    if page.locator("#tabard-diagram-tooltip").is_visible():
        problems.append("going back up showed the tooltip of the node it focused")
    return problems


def escape_goes_up_after_a_click(page: Page) -> list[str]:
    """Two levels opened by clicks, Escape twice goes back to the top: the drawing keeps the focus a click gave it. The
    pointer then leaves the drawing: a node of the opened level under it would show its tooltip, which an Escape hides
    first (`a_tooltip_shows_and_escape_hides_it`)."""
    opener(page).click()
    opener(page, "1").click()
    page.mouse.move(0, 0)
    page.evaluate(FRAMES)  # a rendering update: the browser moves the focus off a node that is hidden now
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    problems = [] if shown(page) == ["0"] else [f"Escape twice after two clicks shows levels {shown(page)}, not ['0']"]
    if not live(page).evaluate("(svg) => svg.contains(document.activeElement)"):
        tag = page.evaluate("() => document.activeElement?.tagName")
        problems.append(f"after a click opened a level the focus is on {tag!r}, outside the drawing")
    return problems


def buttons_zoom_and_fit(page: Page) -> list[str]:
    """Each button has a name, takes the focus and sits under the drawing, not over it; zoom in narrows the view, zoom
    out widens it, fit shows the whole level again, on top and in an opened level."""
    problems: list[str] = []
    for name in ("in", "out", "fit"):
        button = control(page, name)
        if not button.is_visible():
            return [*problems, f"no {name!r} button shown"]
        if not button.get_attribute("aria-label") or button.get_attribute("tabindex") != "0":
            problems.append(f"the {name!r} button has no name or takes no focus")
    drawing, place = live(page).bounding_box(), control(page, "in").bounding_box()
    if drawing and place and place["y"] < drawing["y"] + drawing["height"]:
        problems.append("on a page the buttons cover the drawing")
    first = view(page)
    if not whole(first, fitted(page, "0")):
        problems.append(f"on a wide screen the level starts at {first}, not whole: {fitted(page, '0')}")
    control(page, "in").click()
    once = view(page)
    if not once[2] < first[2]:
        problems.append(f"zoom in left the view {once[2]:.1f} wide, was {first[2]:.1f}")
    control(page, "in").click()
    narrow = view(page)
    control(page, "out").click()
    if not view(page)[2] > narrow[2]:
        problems.append(f"zoom out left the view {view(page)[2]:.1f} wide, was {narrow[2]:.1f}")
    control(page, "fit").click()
    if not whole(view(page), fitted(page, "0")):
        problems.append(f"fit shows {view(page)}, not the level's {fitted(page, '0')} whole")
    opener(page).click()
    control(page, "in").click()
    control(page, "fit").click()
    if not whole(view(page), fitted(page, "1")):
        problems.append(f"fit in an opened level shows {view(page)}, not its {fitted(page, '1')} whole")
    return problems


def a_drag_and_the_arrows_pan(page: Page) -> list[str]:
    """Zoomed in, a drag moves the view with the pointer (within `PIXEL`) and an arrow key moves it too."""
    svg = live(page)
    svg.scroll_into_view_if_needed()
    if not control(page, "in").is_visible():
        return ["no zoom button shown"]
    control(page, "in").click()
    control(page, "in").click()
    before = view(page)
    rect = svg.bounding_box()
    if rect is None:
        return ["the drawing is not on the page"]
    per_unit = rect["width"] / before[2]
    x, y = round(rect["x"] + rect["width"] / 3), round(rect["y"] + rect["height"] / 2)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - 100, y, steps=5)
    page.mouse.up()
    after = view(page)
    moved = (after[0] - before[0]) * per_unit, (after[1] - before[1]) * per_unit
    problems = []
    if abs(moved[0] - 100) > PIXEL or abs(moved[1]) > PIXEL:
        problems.append(f"a drag of 100 px across moved the view {moved[0]:.1f} across and {moved[1]:.1f} down (px)")
    svg.focus()
    page.keyboard.press("ArrowRight")
    if not view(page)[0] > after[0]:
        problems.append("the right arrow did not pan the zoomed view")
    return problems


def a_pan_selects_and_focuses_nothing(page: Page) -> list[str]:
    """Zoomed in about a node with a tooltip, a drag that starts on it pans: it selects no text, leaves the focus off
    the node and shows no tooltip while it pans (once it ends, the node under the pointer is pointed at again)."""
    svg = live(page)
    svg.scroll_into_view_if_needed()
    node = opener(page).locator("rect").first
    box = node.bounding_box()
    if box is None:
        return ["the node to pan from is not on the page"]
    x, y = round(box["x"] + box["width"] / 2), round(box["y"] + box["height"] / 2)
    page.mouse.move(x, y)
    for _ in range(3):
        page.keyboard.down("Control")
        page.mouse.wheel(0, -100)
        page.keyboard.up("Control")
    box = node.bounding_box()
    if box is None:
        return ["the node to pan from left the page while zooming"]
    x, y = round(box["x"] + box["width"] / 2), round(box["y"] + box["height"] / 2)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - 120, y, steps=6)
    problems = []
    if page.locator("#tabard-diagram-tooltip").is_visible():
        problems.append("a pan shows the tooltip of the node it started on")
    page.mouse.up()
    selected = page.evaluate("() => getSelection().toString()")
    if selected:
        problems.append(f"a pan selected {selected!r}")
    if page.evaluate("() => !!document.activeElement?.closest?.('[data-opens], [data-tooltip]')"):
        problems.append("a pan focused the node it started on")
    return problems


def a_phone_starts_on_the_drawing(page: Page) -> list[str]:
    """On a phone a fragment embedded with `view="readable"`, which starts zoomed in, starts centred on its nodes: none
    is cut off while the nodes fit across the view (from their left edge when they do not)."""
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload()
    svg = live(page)
    svg.scroll_into_view_if_needed()
    level = [float(number) for number in (svg.locator('g[data-level="0"]').get_attribute("data-view") or "").split()]
    x, _, wide, _ = [float(number) for number in (svg.get_attribute("viewBox") or "").split()]
    if wide >= level[2]:
        return ["the readable fragment starts fitted on a phone: this check needs it zoomed in"]
    content = 2 * level[0] + level[2]  # the level is centred in its view: its nodes run from 0 across this
    if content <= wide and abs(x + wide / 2 - content / 2) > PIXEL:
        return [f"it starts at {x:.1f} across, {wide:.1f} wide: not centred on its nodes (0 to {content:.1f})"]
    if content > wide and abs(x) > PIXEL:
        return [f"it starts at {x:.1f} across: not at its nodes' left edge (0)"]
    return []


def smallest_label(page: Page) -> tuple[float, float]:
    """The smallest text of the level the reader sees, as drawn on screen, and the least it may be: the body text's
    size times the brand's minimum over its body size (`[type.page]`), both in CSS pixels.

    Returns:
        The two sizes.
    """
    brand = tb.Brand.load("tabard")
    share = brand.size("minimum", "page") / brand.size("body", "page")
    drawn = live(page).evaluate(
        "(svg) => { const per = svg.getBoundingClientRect().width / svg.viewBox.baseVal.width; "
        "const texts = svg.querySelectorAll('g[data-level]:not([display]) text'); "
        "return Math.min(...[...texts].map((t) => parseFloat(getComputedStyle(t).fontSize) * per)); }"
    )
    return drawn, share * page.evaluate("() => parseFloat(getComputedStyle(document.body).fontSize)")


def a_phone_keeps_labels_readable(page: Page) -> list[str]:
    """On a phone's narrow screen a fragment embedded with `view="readable"` starts no smaller than the readable floor
    (`smallest_label`), an opened level too; fit still shows the whole level."""
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload()
    problems = []
    for where in ("on top", "in an opened level"):
        if where != "on top":
            opener(page).click()
        drawn, floor = smallest_label(page)
        if drawn < floor - 0.01:
            problems.append(f"{where} the smallest label is {drawn:.1f} px, under the floor of {floor:.1f} px")
    if control(page, "fit").is_visible():
        control(page, "fit").click()
        if not whole(view(page), fitted(page, "1")):
            problems.append(f"fit on a phone shows {view(page)}, not the level's {fitted(page, '1')} whole")
    return problems


BAND_TEXT = (
    "(svg) => [...svg.parentNode.children].filter((e) => ['breadcrumb', 'note'].includes(e.dataset?.live))"
    ".flatMap((band) => [...band.querySelectorAll('[data-at]:not([display]) :is(text, span)')]"
    ".map((t) => [band.dataset.live, t.textContent, "
    "parseFloat(getComputedStyle(t).fontSize) * (t.getScreenCTM ? t.getScreenCTM().a : 1)]))"
)
"""Each line of the breadcrumb and the note the reader sees: its band, its words and its size on screen, in CSS
pixels (an SVG's text scaled with its band, an HTML line as set)."""


CAPTION_ON_A_SLIDE = tb.Brand.load("tabard").style("text", "light", "slide").caption_size
"""A caption's size on a slide of the built-in theme, in points."""


def bands_read_at_the_caption_size(page: Page) -> list[str]:
    """The breadcrumb and the note, the lines that say what a level shows, are never smaller on screen than a caption:
    on a wide screen and a phone in a report (its figure's caption), on a slide (the brand's caption size, scaled with
    the slide). An opened level shows its breadcrumb."""
    problems = []
    for width in (900, 390):
        page.set_viewport_size({"width": width, "height": 844})
        page.reload()
        live(page).scroll_into_view_if_needed()
        opener(page).click()
        caption = page.evaluate(
            "() => { const c = document.querySelector('figcaption'); "
            "if (c) return parseFloat(getComputedStyle(c).fontSize); "
            "const slide = document.querySelector('svg[data-live=\"diagram\"]').parentElement.closest('svg'); "
            f"return {CAPTION_ON_A_SLIDE} * slide.getScreenCTM().a; }}"
        )
        lines = live(page).evaluate(BAND_TEXT)
        if {band for band, _, _ in lines} != {"breadcrumb", "note"}:
            problems.append(f"at {width} px the bands show {sorted({band for band, _, _ in lines})}, not both")
        problems += [
            f"at {width} px the {band}'s {words!r} is {size:.1f} px, under the caption's {caption:.1f} px"
            for band, words, size in lines
            if words.strip() and size < caption - 0.01
        ]
    return problems


UNDER = (
    "(svg, foot) => { const slide = svg.closest('.slide') ?? document; const tops = [...slide.querySelectorAll('use')]"
    ".filter((u) => !u.closest('svg[data-live]')).map((u) => u.getBoundingClientRect())"
    ".filter((r) => r.height > 0 && r.top + scrollY >= foot - 1).map((r) => r.top + scrollY); "
    "const per = svg.parentElement.closest('svg').getScreenCTM().a; return [Math.min(...tops), per]; }"
)
"""The top, on the page, of the first line of the slide's own text under `foot` (its caption, Typst's glyphs), and the
slide's CSS pixels per point."""
SLIDE_GAP = tb.Brand.load("tabard").space("cell", "slide") * 72 / 25.4 + tb.Brand.load("tabard").size(
    "caption", "slide"
)
"""How far under the frame a caption's first glyphs may start on a slide, in points: the space above a caption and a
line of it."""


def every_slide_frame_shows_its_drawing(page: Page) -> list[str]:
    """On every slide of the variants (`VARIANTS`) the drawing keeps a place of its own between the bands, its nodes in
    it, the browser finds nothing wrong with any part of the frame (a negative height, say), and a caption sits just
    under the frame."""
    said: list[str] = []
    page.on("console", lambda message: said.append(message.text) if message.type in ("error", "warning") else None)
    still(page)
    problems = []
    for number, (note, caption, levels) in enumerate(VARIANTS, start=1):
        where = f"slide {number} (note {note is not None}, caption {caption is not None}, levels {levels})"
        boxes, shapes = framed(page)
        tall = boxes["drawing"][3] - boxes["drawing"][1]
        if tall < 50:  # pixels: a place a level can be seen in, not a sliver
            problems.append(f"{where}: the drawing is {tall:.1f} px tall")
        if not shapes:
            problems.append(f"{where}: the drawing shows no node")
        if caption is not None and shapes:
            foot = max(box[3] for box in boxes.values())
            top, per = live(page).evaluate(UNDER, foot)
            if not 0 <= top - foot <= SLIDE_GAP * per:
                problems.append(f"{where}: the caption starts {top - foot:.1f} px under the frame")
        page.keyboard.press("ArrowRight")
    return problems + [f"the browser said: {text}" for text in dict.fromkeys(said)]


SMALLEST = (
    "(svg) => Math.min(...[...svg.querySelectorAll('g[data-level]:not([display]) text')]"
    ".map((t) => parseFloat(t.getAttribute('font-size')) * t.getScreenCTM().a))"
)
"""The smallest text of the level shown, in CSS pixels."""


def every_level_reads_as_on_its_own(page: Page) -> list[str]:
    """On a slide each level of a diagram is fitted to the drawing's box on its own (`LEVELS`): its smallest text is
    as large as when it is the top of a diagram of its own in the same place, less only what the taller bands of the
    whole diagram (its breadcrumb) take from the drawing's box."""
    still(page)
    for _ in VARIANTS:
        page.keyboard.press("ArrowRight")
    seen = []  # each level's smallest text in pixels and the drawing's height: on top, opened, then each alone
    seen.append((live(page).evaluate(SMALLEST), framed(page)[0]["drawing"]))
    opener(page).click()
    page.wait_for_function("() => document.querySelectorAll('g[data-level=\"1\"]:not([display])').length > 0")
    seen.append((live(page).evaluate(SMALLEST), framed(page)[0]["drawing"]))
    for _ in range(2):
        page.keyboard.press("ArrowRight")
        seen.append((live(page).evaluate(SMALLEST), framed(page)[0]["drawing"]))
    problems = []
    for name, (size, box), (alone, own) in zip(("top", "opened"), seen[:2], seen[2:], strict=True):
        least = alone * min(1.0, (box[3] - box[1]) / (own[3] - own[1]))  # tolerance: the drawing's box it lost
        if size < least - 0.01:
            problems.append(f"the {name} level's smallest text is {size:.1f} px, {alone:.1f} px on its own")
    return problems


def two_fingers_pinch_to_zoom(page: Page) -> list[str]:
    """On a touch screen two fingers moving apart over a page's drawing zoom it in about them, and moving together zoom
    it back out (Chromium's own touch events, through its DevTools protocol)."""
    session = page.context.new_cdp_session(page)
    session.send("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 2})
    page.reload()
    live(page).scroll_into_view_if_needed()
    box = live(page).bounding_box() or {"x": 0, "y": 0, "width": 0, "height": 0}
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def fingers(kind: str, apart: float) -> None:
        points = [{"x": x - apart, "y": y, "id": 0}, {"x": x + apart, "y": y, "id": 1}]
        session.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else points})

    whole = view(page)
    fingers("touchStart", 20)
    for apart in (40, 60, 80):
        fingers("touchMove", apart)
    fingers("touchEnd", 80)
    closer = view(page)
    problems = [] if closer[2] < whole[2] - 0.01 else [f"fingers moving apart left the view {closer}, was {whole}"]
    fingers("touchStart", 80)
    for apart in (60, 40, 20):
        fingers("touchMove", apart)
    fingers("touchEnd", 20)
    if not view(page)[2] > closer[2] + 0.01:
        problems.append(f"fingers moving together left the view {view(page)}, was {closer}")
    return problems


def a_tooltip_leaves_the_link_labels_clear(page: Page) -> list[str]:
    """A tooltip shows where it covers no other text of the drawing: under a node whose incoming link's label sits
    above it (a diagram running down), beside or below the node, not over the label."""
    svg = page.locator(f'svg[data-live="diagram"][aria-label="{NARROW}"]').filter(visible=True).first
    svg.scroll_into_view_if_needed()
    node = svg.locator(f'g[data-level="0"] [data-tooltip="{REVIEW}"]')
    node.hover()
    tip = page.locator("#tabard-diagram-tooltip")
    if not tip.is_visible():
        return ["pointing at the node shows no tooltip"]
    box = frame_box(tip)
    texts = svg.evaluate(
        "(svg, node) => [...svg.querySelectorAll('g[data-level=\"0\"] text')]"
        '.filter((t) => !t.closest(`[data-tooltip="${node}"]`)).map((t) => { const r = t.getBoundingClientRect(); '
        "return [t.textContent, [r.left + scrollX, r.top + scrollY, r.right + scrollX, r.bottom + scrollY]]; })",
        REVIEW,
    )
    return [f"the tooltip covers {words!r}" for words, shape in texts if shared(box, shape) is not None]


def the_kits_logo_shows_once_in_the_title_block_and_the_footer(page: Page) -> list[str]:
    """In the page's mode, the kit's logo shows once in the title block and once in the footer's line, a row under the
    text: there at the left edge of the text's whole width, the margin (running text is narrowed and centred inside it
    by the kit's measure, so a paragraph's own edge is not it; PDF puts the logo at the margin too), as tall as the
    kit's logo height. The other mode's variant shows nowhere."""
    shown = {
        place: [logo for logo in page.locator(f"{place} img").all() if logo.is_visible()]
        for place in ("header.title-block", "footer.running")
    }
    problems = [f"{len(logos)} logos show in {place}, not 1" for place, logos in shown.items() if len(logos) != 1]
    text = page.locator("main").bounding_box()
    box = shown["footer.running"][0].bounding_box() if shown["footer.running"] else None
    if box is None or text is None:
        return [*problems, "no logo shows in the footer"]
    # the logo's height in points, at the reader's text size: the root's font size for the page's body size (`--base`)
    tall = float(
        page.evaluate(
            "() => { const root = getComputedStyle(document.documentElement); return parseFloat(root.getPropertyValue("
            "'--space-logo')) * parseFloat(root.fontSize) / parseFloat(root.getPropertyValue('--base')); }"
        )
    )
    left = float(
        page.evaluate(
            "() => { const main = document.querySelector('main'); "
            "return main.getBoundingClientRect().left + parseFloat(getComputedStyle(main).paddingLeft); }"
        )
    )
    if abs(box["x"] - left) > PIXEL:
        problems.append(f"the footer's logo starts at {box['x']} px, the text at {left} px")
    if box["y"] < text["y"] + text["height"]:
        problems.append("the logo is not under the text")
    if abs(box["height"] - tall) > PIXEL:
        problems.append(f"the logo is {box['height']} px tall, not {tall} px")
    return problems


def columns_run_on_a_wide_screen_and_one_column_on_a_phone(page: Page) -> list[str]:
    """In a report in two columns the text runs in two on a wide screen, the summary and a wide table span them, and a
    phone shows one column."""

    def seen(selector: str) -> list[FloatRect]:
        return [box for found in page.locator(selector).all() if (box := found.bounding_box()) is not None]

    page.set_viewport_size({"width": 1280, "height": 900})
    starts = {round(box["x"]) for box in seen("main > p")}
    column = max(box["width"] for box in seen("main > p"))
    problems = [] if len(starts) == 2 else [f"on a wide screen the text starts at {sorted(starts)}, not in two columns"]
    for what, selector in (("summary", ".summary"), ("wide table", "main > [data-wide]")):
        width = seen(selector)[0]["width"]
        if width < 1.9 * column:
            problems.append(f"the {what} is {width:.0f} px wide, not across both {column:.0f} px columns")
    page.set_viewport_size({"width": 390, "height": 900})
    starts = {round(box["x"]) for box in seen("main > p")}
    if len(starts) != 1:
        problems.append(f"on a phone the text starts at {sorted(starts)}, not in one column")
    return problems


def print_hides_the_buttons(page: Page) -> list[str]:
    """The buttons, the download menu and a table's download link show on screen and not in print."""
    control(page, "export").click()
    shown = [
        control(page, "in"),
        page.get_by_role("menu").first,
        supplies(page),
    ]
    problems = [] if all(each.is_visible() for each in shown) else ["no buttons, menu or download link on screen"]
    page.emulate_media(media="print")
    if any(each.is_visible() for each in shown):
        problems.append("a button, the menu or a download link prints")
    return problems


def a_slide_keeps_its_keys(page: Page) -> list[str]:
    """In a deck nothing behind the slide's hidden frame takes the focus; a click opens a level; the slide stays; the
    zoom button zooms (a double click twice, never fitting it) and the arrows still turn the slide."""
    problems = []
    focusable = page.evaluate("() => document.querySelectorAll('[aria-hidden=\"true\"] [tabindex]').length")
    if focusable:
        problems.append(f"{focusable} focusable elements inside the slide's hidden frame")
    opener(page).click()
    if shown(page) != ["1"]:
        problems.append(f"a click on the slide's node shows levels {shown(page)}")
    count = page.locator("[data-count]").inner_text()
    if not count.startswith("1 "):
        problems.append(f"opening a level moved the deck to {count!r}")
    if not control(page, "in").is_visible():
        return [*problems, "no zoom button on the slide"]
    whole = view(page)
    control(page, "in").click()
    once = view(page)
    if not once[2] < whole[2]:
        problems.append("the slide's zoom button did not zoom")
    control(page, "in").dblclick()  # two quick presses of a button are two presses, never the drawing's fit
    if not view(page)[2] < once[2]:
        problems.append("a double click on the slide's zoom button did not zoom twice")
    if not page.locator("[data-count]").inner_text().startswith("1 "):
        problems.append("the zoom button moved the deck")
    page.keyboard.press("ArrowRight")
    if not page.locator("[data-count]").inner_text().startswith("2 "):
        problems.append("after the zoom button the right arrow did not turn the slide")
    return problems


BANDS = ("breadcrumb", "toolbar", "note")
"""The frame's bands around the drawing an HTML page shows: each an element of its own (`data-live`), an `<svg>` or,
on a page, the breadcrumb and the note a `<div>` of text."""


def frame(page: Page) -> dict[str, list[float]]:
    """Where the frame's parts are on the page, at one moment (a deck's own buttons move the whole slide a little
    after a click): the drawing's box, each band's and the caption's (where the figure has one), left, top, right,
    bottom (`check.js`'s `frame`, which `tabard check` measures with).

    Returns:
        Each box, by name.
    """
    return live(page).evaluate("(svg) => tabardCheck.frame(svg)")


def framed(page: Page) -> tuple[dict[str, list[float]], list[list[float]]]:
    """Where the frame's parts are (`frame`), and each node, text and link's label of the level shown, as much of each
    as the drawing's box shows, at one moment.

    Returns:
        The boxes by name, and the shapes.
    """
    return live(page).evaluate("(svg) => [tabardCheck.frame(svg), tabardCheck.measure(svg).seen.map((s) => s.box)]")


def still(page: Page) -> None:
    """Open the page again with reduced motion (a slide's pieces rise as it shows) and its fonts loaded (a font that
    arrives late moves the text, and a slide centred on its page with it): what it shows then stays put."""
    page.emulate_media(reduced_motion="reduce")
    page.reload()
    page.evaluate("() => document.fonts.ready.then(() => true)")


def relative(boxes: dict[str, list[float]]) -> dict[str, list[float]]:
    """The frame's boxes (`frame`) measured from the drawing's top left corner, to a hundredth of a pixel.

    Returns:
        Each box, by name.
    """
    left, top = boxes["drawing"][:2]
    return {name: [round(value - (left, top)[i % 2], 2) for i, value in enumerate(box)] for name, box in boxes.items()}


def the_frame_keeps_its_bands_in_order_and_in_place(page: Page) -> list[str]:
    """The breadcrumb, the drawing, the toolbar, the note and the caption are bands in that order, and at every level,
    zoomed in or whole, none of them moves. That none crosses another or cuts its lines is `tabard check`'s
    (`browser.check`, run on these documents too)."""
    still(page)
    live(page).scroll_into_view_if_needed()
    before = frame(page)
    if not {"drawing", *BANDS} <= set(before):
        return [f"the frame shows {sorted(before)}, not every band"]
    problems: list[str] = []
    order = ("breadcrumb", "drawing", "toolbar", "note", "caption")
    for upper, lower in itertools.pairwise(name for name in order if name in before):
        if before[upper][3] > before[lower][1] + 0.5:
            problems.append(f"the {lower} is not under the {upper}")

    def into_a_level() -> None:
        control(page, "fit").click()
        opener(page).click()

    steps = (
        ("on top", lambda: None),
        ("zoomed in", control(page, "in").click),
        ("in a level", into_a_level),
        ("two levels down", opener(page, "1").click),
    )
    for where, step in steps:
        step()
        now = frame(page)
        if relative(now) != relative(before):  # a deck's own buttons may move the whole slide: not the frame's doing
            problems.append(f"{where} the frame changed: {relative(now)}, was {relative(before)}")
    return problems


def frame_box(locator: Locator) -> list[float]:
    """`locator`'s box on the page: left, top, right, bottom.

    Returns:
        The four numbers.
    """
    return locator.evaluate(
        "(e) => { const r = e.getBoundingClientRect(); "
        "return [r.left + scrollX, r.top + scrollY, r.right + scrollX, r.bottom + scrollY]; }"
    )


def a_level_s_note_shows_under_it(page: Page) -> list[str]:
    """The note band shows the note of the level shown, every line inside the band: the top's, an opened level's,
    nothing for a level without one; the band keeps its place and height throughout (`the_frame_keeps_its_bands_clear`).
    """
    band = page.locator('[data-live="note"]').first
    words = (
        "(band) => [...band.querySelectorAll('[data-at]:not([display]) :is(text, span)')]"
        ".map((t) => t.textContent).join(' ')"
    )
    problems = []
    for where, expected in (("on top", TOP_NOTE), ("in a level", INSIDE_NOTE), ("two levels down", "")):
        if where == "in a level":
            opener(page).click()
        elif where == "two levels down":
            opener(page, "1").click()
        if (shown := band.evaluate(words)) != expected:
            problems.append(f"{where} the note band shows {shown!r}, not {expected!r}")
    return problems


def the_top_level_fills_the_width(page: Page) -> list[str]:
    """On a wide screen a report's drawing is as tall as its top level needs, where the window holds it: the top level
    shows across the drawing's full width; a level it opens shows whole, smaller where it is taller."""
    problems = []
    for where in ("on top", "in a level", "two levels down"):
        if where == "in a level":
            opener(page).click()
        elif where == "two levels down":
            opener(page, "1").click()
        [level] = shown(page)
        if where == "on top" and abs(view(page)[2] - fitted(page, level)[2]) > 0.01:
            problems.append(f"{where} the level shows {view(page)[2]:.1f} wide, not its {fitted(page, level)[2]:.1f}")
        if not whole(view(page), fitted(page, level)):
            problems.append(f"{where} the level shows {view(page)}, not {fitted(page, level)} whole")
    return problems


def every_level_starts_whole_inside_the_window(page: Page) -> list[str]:
    """On a desktop, in a docs column and on a phone, a report's diagram whose short top level opens a level taller
    than the window keeps its drawing and its bands within the window, its drawing as tall as the top level needs (no
    blank band under it), and every level starts whole, at the top of the drawing, its smallest text as small as that
    takes (an overview first: zoom in to read). On a desktop the top level reads whole and the tall one it opens does
    not: opening it shows the hint to zoom in."""
    problems = []
    for width, height in ((1280, 900), (614, 900), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        page.reload()
        live(page).scroll_into_view_if_needed()
        parts = {name: box for name, box in frame(page).items() if name != "caption"}
        tall = max(box[3] for box in parts.values()) - min(box[1] for box in parts.values())
        if tall > height + PIXEL:
            problems.append(f"{width} px wide, the drawing and its bands are {tall:.0f} px tall, the window {height}")
        for level in ("0", "1"):
            if level == "1":
                opener(page).dispatch_event("click")
                page.evaluate(FRAMES)
            if not whole(view(page), fitted(page, level)):
                problems.append(f"{width} px wide, level {level} starts on {view(page)}, not {fitted(page, level)}")
            shown_hint = hint(page)
            if (level, width) == ("1", 1280) and not (shown_hint and shown_hint["words"].endswith("to zoom in")):
                problems.append(f"the tall level opened whole, its text too small, with the hint {shown_hint!r}")
            if level == "0" and abs(view(page)[3] - fitted(page, "0")[3]) > 0.01 * fitted(page, "0")[3]:
                problems.append(
                    f"{width} px wide, the top level is {fitted(page, '0')[3]:.1f} units tall in a drawing of "
                    f"{view(page)[3]:.1f}: a blank band under it"
                )
    return problems


def every_level_sits_centred(page: Page) -> list[str]:
    """On a slide each level, opened or on top, sits in the middle of the drawing's box (within `PIXEL`), between the
    slide's title and its toolbar (on a page a level sits at the top: `whole`)."""
    still(page)
    problems = []
    for where in ("on top", "in a level", "two levels down"):
        if where == "in a level":
            opener(page).click()
        elif where == "two levels down":
            opener(page, "1").click()
        [level] = shown(page)
        x, y, wide, tall = fitted(page, level)
        middle, box = live(page).evaluate(  # at one moment: a deck's own buttons may move the slide after a click
            "(svg, [x, y]) => { const p = new DOMPoint(x, y).matrixTransform(svg.getScreenCTM()); "
            "return [[p.x + scrollX, p.y + scrollY], tabardCheck.place(svg)]; }",
            [x + wide / 2, y + tall / 2],
        )
        centre = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
        if max(abs(middle[0] - centre[0]), abs(middle[1] - centre[1])) > PIXEL:
            problems.append(f"{where} the level's middle is at {middle}, the box's at {centre}")
    return problems


def embedded_diagrams_live_under_a_strict_policy(page: Page) -> list[str]:
    """Two fragments on a host's page with a policy of only their hashes: every drawing gets its toolbar once, the page
    one tooltip, and a node opens its level (the policy refusing nothing: `run`)."""
    problems = []
    counts = page.evaluate(
        "() => [document.querySelectorAll('svg[data-live=\"diagram\"]').length,"
        " document.querySelectorAll('svg[data-live=\"toolbar\"]').length,"
        " document.querySelectorAll('#tabard-diagram-tooltip').length]"
    )
    if counts[0] != 4 or counts[1] != counts[0] or counts[2] != 1:
        problems.append(f"drawings, toolbars, tooltips: {counts}; expected 4, 4, 1")
    opener(page).click()
    if shown(page) != ["1"]:
        problems.append(f"a click on the first fragment's node shows levels {shown(page)}, not 1")
    return problems


def mode_shown(page: Page) -> list[str]:
    """The modes of the drawings the reader sees.

    Returns:
        Each visible drawing's mode.
    """
    return page.locator("[data-mode]").filter(visible=True).evaluate_all("(all) => all.map((e) => e.dataset.mode)")


def an_embedded_diagram_follows_the_reader_s_system(page: Page) -> list[str]:
    """Without a theme, the reader's system decides: dark when it prefers dark, light else (both fragments)."""
    problems = []
    schemes: tuple[Literal["dark", "light"], ...] = ("dark", "light", "dark")
    for scheme in schemes:
        page.emulate_media(color_scheme=scheme)
        if mode_shown(page) != [scheme, scheme]:
            problems.append(f"the system prefers {scheme}: the page shows {mode_shown(page)}")
    return problems


def an_embedded_diagram_stays_light(page: Page) -> list[str]:
    """Without a mode or a theme, the light drawing shows, whatever the system prefers: a light host stays readable."""
    problems = []
    schemes: tuple[Literal["dark", "light"], ...] = ("dark", "light")
    for scheme in schemes:
        page.emulate_media(color_scheme=scheme)
        if mode_shown(page) != ["light"]:
            problems.append(f"the system prefers {scheme}: the page shows {mode_shown(page)}")
    return problems


def an_embedded_diagram_s_bands_are_in_the_kit_s_family(page: Page) -> list[str]:
    """An embedded diagram's bands of text (its breadcrumb, its note) are set in the kit's body family, never the host's
    own (a host page with no font rule of its own: the browser's serif)."""
    family = tb.Brand.load("tabard").font("body").family
    found = page.evaluate(
        "() => [...document.querySelectorAll('.tabard-embed div[data-live] span')].filter((s) => s.checkVisibility())"
        ".map((s) => [s.textContent, getComputedStyle(s).fontFamily])"
    )
    if not found:
        return ["no band text shows: this check needs an embedded diagram with a breadcrumb or a note"]
    return [
        f"band text {words!r} is in {shown!r}, not {family!r}"
        for words, shown in found
        if shown.split(",")[0].strip().strip('"') != family
    ]


def an_embedded_diagram_follows_the_host_s_theme(page: Page) -> list[str]:
    """With a theme, the host's attribute decides, whatever the system prefers; a drawing hidden until then is live
    when it shows (its toolbar, a node that opens)."""
    problems = []
    schemes: tuple[tuple[Literal["dark", "light"], str], ...] = (("dark", "light"), ("light", "dark"))
    for scheme, theme in schemes:
        page.emulate_media(color_scheme=scheme)
        page.evaluate("(theme) => { document.documentElement.dataset.theme = theme; }", theme)
        if mode_shown(page) != [theme]:
            problems.append(f"system {scheme}, host {theme}: the page shows {mode_shown(page)}")
    opener(page).click()
    if shown(page) != ["1"]:
        problems.append(f"in the host's dark mode a click shows levels {shown(page)}, not 1")
    return problems


FIT_READS = (
    "(svg) => { const look = JSON.parse(svg.dataset.look); const level = svg.querySelector('g[data-level=\"0\"]');"
    " const across = svg.getBoundingClientRect().width; const wide = Number(level.dataset.view.split(' ')[2]);"
    " const floor = look.readable * parseFloat(getComputedStyle(document.body).fontSize);"
    " const drawn = parseFloat(svg.getAttribute('width')) / 0.75;"
    " return [across, drawn, wide, floor * wide / Number(level.dataset.smallest)];"
    " }"
)
"""A drawing's width on screen, the width it was drawn for, its top level's width in its units, and the narrowest it
may be shown at with that level whole and its smallest text at the readable floor (`smallest_label`), in CSS pixels."""


def a_column_starts_whole_while_whole_reads(page: Page) -> list[str]:
    """With `view="readable"` the first view is measured: in a column narrower than the diagram was drawn for, a level
    starts whole while whole keeps its smallest text at the readable floor or above, and zoomed in once it would not."""
    svg = live(page)
    _, drawn, _, narrowest = svg.evaluate(FIT_READS)
    if narrowest >= drawn - 8:
        return [
            f"whole reads down to {narrowest:.0f} px only, of {drawn:.0f}: this check needs one that reads narrower"
        ]
    problems = []
    for step in (4, -4):  # CSS pixels either side of the narrowest that reads whole
        width = 900
        for _ in range(3):  # the column follows the window: move the window until the drawing shows that wide
            page.set_viewport_size({"width": width, "height": 844})
            page.reload()
            across = svg.evaluate("(svg) => svg.getBoundingClientRect().width")
            width = round(width + narrowest + step - across)
        across, _, wide, narrowest = svg.evaluate(FIT_READS)
        starts = [float(number) for number in (svg.get_attribute("viewBox") or "").split()][2]
        if (across >= narrowest) != (starts >= wide - 0.01):
            reads = "reads" if across >= narrowest else "does not read"
            problems.append(f"{across:.0f} px wide, where whole {reads}, it starts {starts:.1f} of {wide:.1f} wide")
    return problems


def an_embedded_diagram_starts_whole(page: Page) -> list[str]:
    """On a phone, a fragment embedded without a view starts on its whole level, where one with `view="readable"`
    starts zoomed in (`a_phone_keeps_labels_readable`)."""
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload()
    svg = page.locator(f'svg[data-live="diagram"][aria-label="{NARROW}"]').filter(visible=True).first
    svg.scroll_into_view_if_needed()
    shown_box = [float(number) for number in (svg.get_attribute("viewBox") or "").split()]
    level = [float(number) for number in (svg.locator('g[data-level="0"]').get_attribute("data-view") or "").split()]
    if not whole(shown_box, level):
        return [f"it starts on {shown_box}, not its level {level} whole"]
    return []


def wheel(page: Page, x: float, y: float) -> bool:
    """Turn a plain wheel a notch in, over (`x`, `y`).

    Returns:
        Whether the drawing zoomed.
    """
    before = live(page).get_attribute("viewBox")
    page.mouse.move(x, y)
    page.mouse.wheel(0, -100)
    page.evaluate(FRAMES)  # Playwright returns before the page handles the wheel: two rendering updates later it has
    return live(page).get_attribute("viewBox") != before


HINTS = "() => [...document.querySelectorAll('.tabard-diagram-hint')].filter((h) => h.textContent)"
"""The hints a reader is shown (a hint keeps its words only while it shows)."""


def hint(page: Page) -> dict[str, Any] | None:
    """The hint shown, if any: its words, its role, its box, the box of the drawing the reader sees and its toolbar's.

    Returns:
        Each, by name; or None.
    """
    return page.evaluate(
        f"() => {{ const [h] = ({HINTS})(); if (!h) return null; const r = h.getBoundingClientRect(); "
        "const svg = [...document.querySelectorAll('svg[data-live=\"diagram\"]')].find((s) => s.checkVisibility()); "
        "const d = svg.getBoundingClientRect(); const t = svg.nextElementSibling.getBoundingClientRect(); "
        "return {words: h.textContent, role: h.getAttribute('role'), "
        "live: h.getAttribute('aria-live'), box: [r.left, r.top, r.right, r.bottom], "
        "drawing: [d.left, d.top, d.right, d.bottom], tools: [t.left, t.top, t.right, t.bottom]}; }"
    )


def hint_place(shown: dict[str, Any]) -> list[str]:
    """The hint shows in the toolbar's band: under the drawing, never over it (nor a node), and clear of the buttons.

    Returns:
        The problems.
    """
    inner, drawing, tools = shown["box"], shown["drawing"], shown["tools"]
    problems = []
    if inner[1] < drawing[3] and inner[3] > drawing[1] and inner[0] < drawing[2] and inner[2] > drawing[0]:
        problems.append(f"the hint at {inner} lies over the drawing at {drawing}")
    if not tools[1] <= inner[1] < tools[3]:
        problems.append(f"the hint at {inner} is not in the toolbar's band at {tools}")
    if inner[2] > tools[0] and inner[0] < tools[2] and inner[1] < tools[3] and inner[3] > tools[1]:
        problems.append(f"the hint at {inner} covers the toolbar's buttons at {tools}")
    return problems


def a_plain_wheel_scrolls_the_page(page: Page) -> list[str]:
    """On a page a plain wheel over a diagram scrolls the page and leaves the drawing as it is, even after a click in
    it (a trackpad's two fingers); Ctrl and the wheel (a trackpad's pinch) zoom it."""
    svg = live(page)
    svg.scroll_into_view_if_needed()
    box = frame(page)["drawing"]
    page.mouse.click(box[0] + 2 - page.evaluate("() => scrollX"), box[3] - 2 - page.evaluate("() => scrollY"))
    before, top = svg.get_attribute("viewBox"), page.evaluate("() => scrollY")
    rect = svg.bounding_box() or {"x": 0, "y": 0, "width": 0, "height": 0}
    page.mouse.move(rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)
    page.mouse.wheel(0, 100)
    problems = []
    try:
        page.wait_for_function(f"() => scrollY !== {top}", timeout=2000)
    except Late:
        problems.append("a plain wheel over the clicked drawing did not scroll the page")
    if svg.get_attribute("viewBox") != before:
        problems.append("a plain wheel over the clicked drawing zoomed it")
    rect = svg.bounding_box() or {"x": 0, "y": 0, "width": 0, "height": 0}
    page.mouse.move(rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)
    page.keyboard.down("Control")
    page.mouse.wheel(0, -100)
    page.keyboard.up("Control")
    page.evaluate(FRAMES)
    if svg.get_attribute("viewBox") == before:
        problems.append("Ctrl and the wheel did not zoom")
    return problems


def a_hint_says_how_to_zoom_once(page: Page) -> list[str]:
    """The first plain wheel over a page's diagram shows a hint in its toolbar's band (`hint_place`), announced
    politely, that says how to zoom; it goes after a moment and does not come back."""
    page.clock.install()
    page.reload()
    svg = live(page)
    svg.scroll_into_view_if_needed()
    page.evaluate(FRAMES)
    problems = [f"before any wheel a hint shows: {early!r}"] if (early := hint(page)) else []
    box = svg.bounding_box() or {"x": 0, "y": 0, "width": 0, "height": 0}
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, 100)
    page.evaluate(FRAMES)
    shown = hint(page)
    if shown is None:
        return [*problems, "a plain wheel showed no hint"]
    if not re.fullmatch(r"Pinch( or (⌘|Ctrl) \+ scroll)? to zoom", shown["words"]):
        problems.append(f"the hint says {shown['words']!r}")
    if shown["role"] != "status" or shown["live"] != "polite":
        problems.append(f"the hint is role {shown['role']!r}, aria-live {shown['live']!r}: not announced politely")
    problems.extend(hint_place(shown))
    page.clock.run_for(3000)
    page.evaluate(FRAMES)
    if hint(page):
        problems.append("the hint still shows after 3 s")
    page.mouse.wheel(0, 100)
    page.evaluate(FRAMES)
    if hint(page):
        problems.append("a second plain wheel showed the hint again")
    return problems


def a_hint_says_zoom_in_where_whole_does_not_read(page: Page) -> list[str]:
    """On a phone, where the whole level's text reads smaller than the floor (`smallest_label`), a hint says to zoom in
    once the drawing is in view, before any wheel (where whole reads, none does: `a_hint_says_how_to_zoom_once`)."""
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload()
    live(page).scroll_into_view_if_needed()
    page.evaluate(FRAMES)
    drawn, floor = smallest_label(page)
    if drawn >= floor:
        return [f"on a phone the smallest label is {drawn:.1f} px, the floor {floor:.1f}: this check needs it smaller"]
    shown = hint(page)
    if not (shown and re.fullmatch(r"Pinch( or (⌘|Ctrl) \+ scroll)? to zoom in", shown["words"])):
        return [f"on a phone the hint is {shown and shown['words']!r}, not to zoom in"]
    return hint_place(shown)


TINT = (
    "(svg) => { const s = getComputedStyle(svg); const look = JSON.parse(svg.dataset.look);"
    " const patches = [...svg.querySelectorAll('rect.ground')].map((r) => getComputedStyle(r).fill);"
    " return [s.backgroundColor, s.boxShadow, patches, look.ground]; }"
)
"""The drawing's ground and edge as the page paints them, its link labels' patches' fills, and its own ground (a
download's), as `#RRGGBB`."""


def rgb(color: str) -> str:
    """`#RRGGBB` as the browser writes a computed colour.

    Returns:
        The `rgb(r, g, b)` text.
    """
    return f"rgb({int(color[1:3], 16)}, {int(color[3:5], 16)}, {int(color[5:7], 16)})"


def the_drawing_is_tinted_on_screen_only(page: Page) -> list[str]:
    """On screen a page's drawing has a ground of its own (`[diagram] live-ground`), not the page's, a link label's
    patch the same, and an edge (`live-edge`); printed, neither: the patches are the page's again."""
    svg = live(page)
    ground, edge, patches, own = svg.evaluate(TINT)
    problems = []
    if ground in ("", "rgba(0, 0, 0, 0)", rgb(own)):
        problems.append(f"on screen the drawing's ground is {ground}, not one of its own on the page's {rgb(own)}")
    if edge == "none":
        problems.append("on screen the drawing has no edge")
    if not patches or any(patch != ground for patch in patches):
        problems.append(f"the link labels' patches are {patches}, not the drawing's ground {ground}")
    page.emulate_media(media="print")
    ground, edge, patches, _ = svg.evaluate(TINT)
    if ground != "rgba(0, 0, 0, 0)" or edge != "none":
        problems.append(f"printed the drawing keeps ground {ground}, edge {edge}")
    if any(patch != rgb(own) for patch in patches):
        problems.append(f"printed the patches are {patches}, not the page's {rgb(own)}")
    return problems


def a_plain_wheel_zooms_a_slide(page: Page) -> list[str]:
    """On a slide a plain wheel zooms the diagram, and the deck stays on the slide."""
    box = frame(page)["drawing"]
    problems = [] if wheel(page, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2) else ["a plain wheel did not zoom"]
    if not page.locator("[data-count]").inner_text().startswith("1 "):
        problems.append("the wheel moved the deck")
    return problems


def supplies(page: Page) -> Locator:
    """The download link under the report's own table (`SUPPLIES`), not a figure's hidden data table's.

    Returns:
        The link.
    """
    return page.locator(".table", has_text="Supplies").get_by_role("link", name="Download CSV")


def downloaded(page: Page, click: Callable[[], None]) -> bytes:
    """What `click` makes the page download.

    Returns:
        The file's bytes.
    """
    with page.expect_download() as download:
        click()
    return Path(download.value.path()).read_bytes()


def choose(page: Page, words: str) -> bytes:
    """Press the toolbar's download button and choose `words` in its menu.

    Returns:
        The file it downloads.
    """
    control(page, "export").click()
    return downloaded(page, lambda: page.get_by_role("menuitem", name=words).click())


def the_level_shown_downloads_as_svg_and_png(page: Page) -> list[str]:
    """The download button saves the level shown, whole: as SVG (its nodes and no other level's, its fonts inside,
    no script) and as PNG, the drawing's `export` pixels (its data-look) to each CSS pixel of the level at its drawn
    size."""
    opener(page).click()
    svg = choose(page, "SVG picture").decode()
    problems = []
    root = ElementTree.fromstring(svg)  # noqa: S314  (the page's own download)
    words = "".join(root.itertext())
    if INSIDE not in words or "Web shop" in words:
        problems.append("the SVG does not hold the opened level alone")
    if "@font-face" not in svg or "<script" in svg:
        problems.append("the SVG lacks its fonts, or holds a script")
    picture = choose(page, "PNG picture")
    level = fitted(page, "1")
    export = json.loads(live(page).get_attribute("data-look") or "{}")["export"]
    pixels = float(live(page).locator('g[data-level="1"]').get_attribute("data-scale") or 0) * export / 0.75
    size = struct.unpack(">II", picture[16:24]) if picture.startswith(b"\x89PNG\r\n\x1a\n") else None  # PNG 11.2.2
    if size != (round(level[2] * pixels), round(level[3] * pixels)):
        problems.append(f"the PNG is {size}, not the level at {export} pixels a CSS pixel")
    return problems


def a_host_s_font_travels_in_a_download(page: Page) -> list[str]:
    """With the host's fonts (`fonts="host"`), a download fetches the host's files its text needs and carries them
    inside, so it looks like the page: none of the host's addresses is left in it."""
    problems = []
    svg = choose(page, "SVG picture").decode()
    if "data:font/" not in svg:
        problems.append("the SVG does not carry the host's font inside")
    if "/fonts/" in svg:
        problems.append("the SVG still points at the host's font files")
    if not choose(page, "PNG picture").startswith(b"\x89PNG\r\n\x1a\n"):
        problems.append("the PNG download failed")
    return problems


def a_download_without_the_host_s_font_still_works(page: Page) -> list[str]:
    """Where the host's font files cannot be fetched, a download still comes, its text in the generic family after the
    brand's (`sans-serif`), with no address that reaches nothing."""
    problems = []
    svg = choose(page, "SVG picture").decode()
    root = ElementTree.fromstring(svg)  # noqa: S314  (the page's own download)
    families = {text.get("font-family") for text in root.iter("{http://www.w3.org/2000/svg}text")}
    if not families or not all((family or "").endswith("sans-serif") for family in families):
        problems.append(f"the SVG's text names {families}, not the brand's family then sans-serif")
    if "/missing/" in svg:
        problems.append("the SVG points at font files that do not load")
    if not choose(page, "PNG picture").startswith(b"\x89PNG\r\n\x1a\n"):
        problems.append("the PNG download failed")
    return problems


def a_mermaid_node_opens_its_level(page: Page) -> list[str]:
    """A click on a node Mermaid drew shows the level it opens (Mermaid's too); its way back closes it."""
    live(page).locator('g[data-level="0"] [data-node="api"]').click()
    problems = [] if shown(page) == ["1"] else [f"a click on the Mermaid node shows levels {shown(page)}, not ['1']"]
    if "post order" not in live(page).locator('g[data-level="1"]').evaluate("(g) => g.textContent"):
        problems.append("the opened Mermaid level does not hold its messages")
    page.locator('[data-live="breadcrumb"] [data-at="1"] .crumb').filter(visible=True).first.click()
    if shown(page) != ["0"]:
        problems.append(f"the way back shows levels {shown(page)}, not ['0']")
    return problems


PAINTS = """() => {
  const hex = (paint) => {
    const [r, g, b, a = 1] = (paint.match(/[\\d.]+/g) || []).map(Number);
    const two = (v) => Math.round(v).toString(16).padStart(2, "0");
    return /^rgba?\\(/.test(paint) && a > 0 ? "#" + [r, g, b].map(two).join("") : null;
  };
  const found = [];
  const PAINTED = "rect, circle, ellipse, polygon, polyline, path, line, text, tspan, stop";
  for (const group of document.querySelectorAll("[data-mermaid]")) {
    if (!group.checkVisibility()) continue; // the other mode's drawing, its gradients' stops among them
    const kind = group.dataset.mermaid;
    for (const element of group.querySelectorAll(PAINTED)) {
      const stop = element.tagName === "stop";
      if (!stop && !element.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue;
      if (element.closest(".opens") || (!stop && element.closest("defs, marker, clipPath, mask, symbol"))) continue;
      const style = getComputedStyle(element);
      // a filter changes the colours it paints (a timeline brightens its events)
      for (let at = element; at && at !== group; at = at.parentElement) {
        const filter = getComputedStyle(at).filter;
        const what = `${at.tagName}.${at.getAttribute("class") || ""}`;
        if (filter !== "none") found.push([kind, what, `filter ${filter}`]);
      }
      const paints = stop ? [style.stopColor] : [style.fill, style.stroke];
      for (const paint of paints) {
        const colour = hex(paint);
        if (colour) found.push([kind, `${element.tagName}.${element.getAttribute("class") || ""}`, colour]);
      }
    }
  }
  return found;
}"""
"""Each colour a Mermaid drawing paints as the browser shows it: its kind, what paints it, the colour as #rrggbb."""


def mermaid_paints_only_the_brands_colours(page: Page) -> list[str]:
    """Every colour a Mermaid drawing paints (a fill, a stroke, a gradient's stop, in the browser's cascade) is one of
    the brand's, in each mode: none of Mermaid's own, nor one it mixes from the brand's."""
    brand = tb.Brand.load("tabard")
    problems: list[str] = []
    schemes: tuple[Literal["light", "dark"], ...] = ("light", "dark")
    for mode in schemes:
        page.emulate_media(color_scheme=mode)
        allowed = {brand.color(role, mode).lower() for role in get_args(ColorRole)}
        allowed |= {colour.lower() for colour in brand.color("series", mode)}
        stray = {(kind, colour): what for kind, what, colour in page.evaluate(PAINTS) if colour not in allowed}
        problems += [
            f"{mode}: {kind} paints {what} {colour}, not a colour of the brand"
            for (kind, colour), what in stray.items()
        ]
    return problems


TEXTS = """(ground) => {
  const channels = (css) => {
    const [r, g, b, a = 1] = (css.match(/[\\d.]+/g) || []).map(Number);
    return { rgb: [r, g, b], a };
  };
  const over = (top, below) => top.rgb.map((v, i) => v * top.a + below[i] * (1 - top.a));
  const lum = (rgb) => {
    const [r, g, b] = rgb.map((v) => {
      const c = v / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const inside = (box, x, y) => x >= box.left && x <= box.right && y >= box.top && y <= box.bottom;
  const painted = "rect, circle, ellipse, polygon, path";
  const UNDRAWN = "defs, symbol, marker, clipPath, mask, pattern, linearGradient, radialGradient";
  const found = [];
  for (const group of document.querySelectorAll("[data-mermaid]")) {
    if (!group.checkVisibility()) continue; // the other mode's drawing
    const kind = group.dataset.mermaid;
    const marks = [...group.querySelectorAll(painted)].filter((mark) => {
      const shown = mark.checkVisibility({ visibilityProperty: true, opacityProperty: true });
      if (mark.closest(".opens") || mark.closest(UNDRAWN) || !shown) return false;
      const at = mark.getBoundingClientRect();
      if (at.width === 0 || at.height === 0) return false;
      const fill = getComputedStyle(mark).fill;
      return fill !== "none" && channels(fill).a > 0;
    });
    for (const text of group.querySelectorAll("text")) {
      const words = text.textContent.replace(/\\s+/g, " ").trim();
      const shown = text.checkVisibility({ visibilityProperty: true, opacityProperty: true });
      if (!words || text.closest(".opens") || text.closest(UNDRAWN) || !shown) continue;
      const box = text.getBoundingClientRect();
      if (box.width === 0 || box.height === 0) continue; // not drawn (a copy kept in a template)
      const x = (box.left + box.right) / 2;
      const y = (box.top + box.bottom) / 2;
      // what shows under the text's centre: every painted mark that holds it, bottom to top, each at its fill's opacity
      // (its fill alpha times fill-opacity, and its ancestors' opacity), over the page's white
      // its fill itself, not its box: a pie's slices share boxes
      const filled = (mark) => mark.isPointInFill(new DOMPoint(x, y).matrixTransform(mark.getScreenCTM().inverse()));
      const holding = marks.filter((mark) => inside(mark.getBoundingClientRect(), x, y) && filled(mark));
      if (!holding.length) continue;
      let under = ground;
      for (const mark of holding) {
        const paint = channels(getComputedStyle(mark).fill);
        let alpha = paint.a * parseFloat(getComputedStyle(mark).fillOpacity || "1");
        for (let up = mark; up && up !== group; up = up.parentElement) {
          alpha *= parseFloat(getComputedStyle(up).opacity || "1");
        }
        under = over({ rgb: paint.rgb, a: alpha }, under);
      }
      // the words' own colour: a tspan Mermaid styles paints them, while its text element carries the box's fill
      const runs = [...text.querySelectorAll("tspan")].filter((run) => run.textContent.trim());
      const ink = channels(getComputedStyle(runs.length ? runs[0] : text).fill);
      if (ink.a === 0) continue;
      const fg = over(ink, under);
      const [light, dark] = [lum(fg), lum(under)].sort((p, q) => q - p);
      found.push({
        kind,
        words,
        ratio: (light + 0.05) / (dark + 0.05),
        ink: ink.rgb.map((v) => Math.round(v)).join(","),
        ground: under.map((v) => Math.round(v)).join(","),
      });
    }
  }
  return found;
}"""
"""Each Mermaid text over a fill, as the browser shows it: its words, its contrast ratio against the topmost fill under
its centre (a fill of partial opacity mixed with white), and the ink and ground colours."""
CONTRAST = 4.5
"""WCAG 2.x AA for text under 18.66 px bold (Understanding SC 1.4.3): the least a label over a fill may have."""


def _rgb(hex_colour: str) -> list[int]:
    """A `#RRGGBB` colour as its red, green and blue, 0 to 255."""
    return [int(hex_colour[at : at + 2], 16) for at in (1, 3, 5)]


def mermaid_text_over_a_fill_meets_contrast(page: Page) -> list[str]:
    """Every text Mermaid draws over a fill meets 4.5:1 against the fill under it, in each mode: the label colour is
    chosen per fill, not one colour for all."""
    problems: list[str] = []
    brand = tb.Brand.load("tabard")
    for mode in ("light", "dark"):
        page.emulate_media(color_scheme=mode)
        problems.extend(
            f"{mode}: {text['kind']} text {text['words']!r} is {text['ink']} on {text['ground']}, "
            f"{text['ratio']:.2f}:1 (needs {CONTRAST:g}:1)"
            for text in page.evaluate(TEXTS, _rgb(brand.color("background", mode)))
            if text["ratio"] < CONTRAST
        )
    return problems


def a_mermaid_tooltip_shows_beside_its_node(page: Page) -> list[str]:
    """Pointing at a node Mermaid drew shows its tooltip's text, never over the node."""
    node = live(page).locator(f'g[data-level="0"] [data-tooltip="{MERMAID_TIP}"]')
    node.scroll_into_view_if_needed()
    node.hover()
    tip = page.locator("#tabard-diagram-tooltip")
    if not (tip.is_visible() and tip.inner_text() == MERMAID_TIP):
        return ["pointing at the Mermaid node shows no tooltip with its text"]
    return ["the tooltip covers its Mermaid node"] if shared(frame_box(tip), frame_box(node)) is not None else []


def a_mermaid_level_downloads_whole(page: Page) -> list[str]:
    """The download button saves an opened level Mermaid drew as SVG: its words and no other level's, and its style
    sheet, each rule of which selects inside the picture (or it would draw black)."""
    live(page).locator('g[data-level="0"] [data-node="api"]').click()
    root = ElementTree.fromstring(choose(page, "SVG picture").decode())  # noqa: S314  (the page's own download)
    words = " ".join("".join(text.itertext()) for text in root.iter("{http://www.w3.org/2000/svg}text"))
    problems = [] if "post order" in words and "Web shop" not in words else ["the SVG is not the opened level alone"]
    ids = {element.get("id") for element in root.iter() if element.get("id")}
    sheets = "".join(style.text or "" for style in root.iter("{http://www.w3.org/2000/svg}style"))
    selected = set(re.findall(r"#([\w-]+)\s*[.{ >]", sheets))
    if not selected or not selected <= ids:
        problems.append(f"the SVG's style sheet selects ids it lacks: {sorted(selected - ids)[:3]}")
    return problems


def a_download_releases_its_blob(page: Page) -> list[str]:
    """Each download's object URL is revoked once the download has started, and the file still arrives."""
    page.evaluate(
        """() => {
            window.made = [];
            window.revoked = [];
            const make = URL.createObjectURL.bind(URL);
            const revoke = URL.revokeObjectURL.bind(URL);
            URL.createObjectURL = (blob) => (window.made.push(1), make(blob));
            URL.revokeObjectURL = (url) => (window.revoked.push(1), revoke(url));
        }"""
    )
    opener(page).click()
    saved = choose(page, "SVG picture")
    page.evaluate("() => new Promise((done) => setTimeout(done, 0))")  # queued after the page's own timer
    made, revoked = page.evaluate("() => [window.made.length, window.revoked.length]")
    problems = [] if made and made == revoked else [f"{made} object URLs made, {revoked} revoked"]
    if not saved.startswith(b"<svg") and b"<svg" not in saved[:200]:
        problems.append("the download did not arrive")
    return problems


def the_table_downloads_as_csv(page: Page) -> list[str]:
    """The download button saves the diagram's table as CSV, the same rows a screen reader is given; a report's table
    has a link under it that saves it, a formula's cell made text and a negative number kept."""
    data = diagram().draw(tb.Brand.load("tabard"), "light", "page", 400).data
    expected = [] if data is None else [list(data.columns), *map(list, data.rows)]
    rows = list(csv.reader(io.StringIO(choose(page, "CSV table").decode())))
    problems = [] if rows == expected else [f"the diagram's CSV holds {rows[:2]}..., not its table"]
    rows = list(csv.reader(io.StringIO(downloaded(page, supplies(page).click).decode())))
    if rows != [["Item", "Amount"], ["'=SUM(A1)", "-5"], ["Paper, A4", "12"]]:
        problems.append(f"the report table's CSV holds {rows}")
    return problems


def zoom_holds_the_point_under_the_pointer(page: Page) -> list[str]:
    """Ctrl and the wheel zoom about the pointer (the point under it stays within `PIXEL` across), as far in as the
    drawing allows; a plain wheel leaves the drawing as it is."""
    svg = live(page)
    svg.scroll_into_view_if_needed()
    box = opener(page).locator("rect").first.bounding_box()
    if box is None:
        return ["the node to zoom about is not on the page"]
    # whole pixels: a pointer event's position is a whole pixel, and the zoom doubles the error of a fraction
    x, y = round(box["x"] + box["width"] / 2), round(box["y"] + box["height"] / 2)
    under = svg.evaluate(
        "(svg, [x, y]) => { const p = new DOMPoint(x, y).matrixTransform(svg.getScreenCTM().inverse()); "
        "return [p.x, p.y]; }",
        [x, y],
    )
    before = svg.get_attribute("viewBox")
    page.mouse.move(x, y)
    page.keyboard.down("Control")
    page.mouse.wheel(0, -100)
    page.keyboard.up("Control")
    problems = [] if svg.get_attribute("viewBox") != before else ["Ctrl and the wheel did not zoom"]
    moved = svg.evaluate(
        "(svg, [ux, uy, x, y]) => { const p = new DOMPoint(ux, uy).matrixTransform(svg.getScreenCTM()); "
        "return Math.abs(p.x - x); }",  # across only: the drawing grows downward as it zooms
        [*under, x, y],
    )
    if moved > PIXEL:
        problems.append(f"the point under the pointer moved {moved:.1f} px while zooming")
    for _ in range(20):
        page.keyboard.down("Control")
        page.mouse.wheel(0, -100)
        page.keyboard.up("Control")
    width = view(page)[2]
    scale = float(svg.locator('g[data-level="0"]').get_attribute("data-scale") or 0)
    most = fitted(page, "0")[2] * min(1 / json.loads(svg.get_attribute("data-look") or "{}")["zoom"], scale)
    if abs(width - most) > 0.01:
        problems.append(f"zoomed all the way in the view is {width:.2f} wide, not {most:.2f}")
    zoomed = svg.get_attribute("viewBox")
    page.mouse.wheel(0, 100)
    if svg.get_attribute("viewBox") != zoomed:
        problems.append("a plain wheel zoomed")
    return problems


def a_tooltip_shows_and_escape_hides_it(page: Page) -> list[str]:
    """Pointing at a node shows its tooltip's text beside it, above it where there is room (below where not), inside
    the window and never over the node it describes; Escape hides it."""
    node = live(page).locator('g[data-level="0"] [data-tooltip="The shopper\'s browser"]')
    node.scroll_into_view_if_needed()
    problems = []
    for where, scroll in (("with room above", 0), ("at the window's top", None)):
        if scroll is None:  # the node at the window's top edge: no room above it
            page.evaluate("(y) => scrollBy(0, y)", (node.bounding_box() or {"y": 0})["y"])
        node.hover()
        tip = page.locator("#tabard-diagram-tooltip")
        if not (tip.is_visible() and tip.inner_text() == "The shopper's browser"):
            problems.append(f"{where} pointing at the node shows no tooltip with its text")
            continue
        box, shape = frame_box(tip), frame_box(node.locator("rect").first)
        window = page.evaluate("() => [scrollX, scrollY, scrollX + innerWidth, scrollY + innerHeight]")
        if shared(box, shape) is not None:  # at the window's top too, where `tabard check` never points
            problems.append(f"{where} the tooltip covers its node")
        if box[0] < window[0] or box[1] < window[1] - 0.5 or box[2] > window[2] or box[3] > window[3] + 0.5:
            problems.append(f"{where} the tooltip leaves the window")
        if scroll == 0 and box[3] > shape[1]:
            problems.append(f"{where} the tooltip is not above its node")
        page.mouse.move(0, 0)
    node.hover()
    page.keyboard.press("Escape")
    if page.locator("#tabard-diagram-tooltip").is_visible():
        problems.append("Escape left the tooltip shown")
    return problems


def reduced_motion_moves_nothing(page: Page) -> list[str]:
    """With reduced motion set, a level opens with no animation (a hint that began to fade in before is not the
    level's)."""
    page.emulate_media(reduced_motion="reduce")
    opener(page).click()
    running = page.evaluate(
        "() => document.getAnimations().filter((a) => !a.effect?.target?.closest('.tabard-diagram-hint')).length"
    )
    return [f"{running} animations run with reduced motion"] if running else []


def each_live_chart_is_named_for_a_screen_reader(page: Page) -> list[str]:
    """A live chart's name is its title, else its caption, else what kind of chart it is: never Vega's own."""
    page.wait_for_function(
        "() => [...document.querySelectorAll('svg[data-live=\"vega-lite\"]')]"
        ".every((svg) => svg.getAttribute('role') === 'graphics-document')",
        timeout=10_000,
    )
    charts = page.locator('svg[data-live="vega-lite"]').filter(visible=True)
    names = [charts.nth(index).get_attribute("aria-label") for index in range(charts.count())]
    expected = ["Orders a month", "Orders by month", "Bar chart"]
    return [] if names == expected else [f"the live charts are named {names}, not {expected}"]


def a_slide_shows_still_with_reduced_motion(page: Page) -> list[str]:
    """With reduced motion set, a slide's pieces are in place as it opens: none fades in or rises."""
    still(page)
    running = page.evaluate("() => document.getAnimations().map((each) => each.animationName)")
    return [f"with reduced motion the slide runs {running}"] if running else []


# --- the slideshow's control bar --------------------------------------------------------------------------------------


def where(page: Page) -> str:
    """The slide the counter says the deck is on ("2 / 5").

    Returns:
        The counter's words.
    """
    return page.locator("[data-count]").inner_text()


def pressed(page: Page, action: str) -> str | None:
    """Whether the toggle `action` of the control bar is pressed.

    Returns:
        "true" or "false".
    """
    return page.locator(f'[data-action="{action}"]').get_attribute("aria-pressed")


def notes_shown(page: Page) -> list[str]:
    """The speaker's notes the reader sees.

    Returns:
        Their words, one entry for each note shown.
    """
    return [words.strip() for words in page.locator(".notes").filter(visible=True).all_inner_texts()]


def the_bar_is_icons_named_with_their_keys(page: Page) -> list[str]:
    """Each control is an icon (an inline drawing, no words), takes the focus, has its name for a screen reader and, in
    its tooltip, the name and its key; the slide's number is text."""
    problems = []
    names = page.locator(".controls button")
    if names.count() != len(BAR):
        problems.append(f"the bar has {names.count()} buttons, not {len(BAR)}")
    for action, label, key, shown in BAR:
        button = page.locator(f'.controls [data-action="{action}"]')
        if button.count() != 1:
            problems.append(f"the bar has {button.count()} buttons for {action!r}, not 1")
            continue
        facts = {
            "aria-label": (button.get_attribute("aria-label"), label),
            "title": (button.get_attribute("title"), f"{label} ({shown})"),
            "aria-keyshortcuts": (button.get_attribute("aria-keyshortcuts"), key if len(key) > 1 else key.upper()),
        }
        problems += [f"{action}: {name} is {got!r}, not {want!r}" for name, (got, want) in facts.items() if got != want]
        if button.locator("svg").count() != 1 or button.inner_text().strip():
            problems.append(f"{action}: the button is not one drawing without words")
        button.focus()
        if page.evaluate("() => document.activeElement.dataset.action") != action:
            problems.append(f"{action}: the button does not take the focus")
        box = button.bounding_box()
        if box is None or min(box["width"], box["height"]) < 24:  # WCAG 2.2, 2.5.8: a target is 24 CSS pixels
            problems.append(f"{action}: the button is smaller than 24 pixels: {box}")
    if where(page) != f"1 / {len(PILOTS)}":
        problems.append(f"the counter says {where(page)!r}")
    return problems


def the_controls_turn_the_slide_by_click_and_by_key(page: Page) -> list[str]:
    """Next, previous, first (and the last, End) take the deck to the slide they name, by a click and by the key the
    button names; the number says where it is."""
    problems = []
    last = f"{len(PILOTS)} / {len(PILOTS)}"
    steps = (
        ("next", "2 / 5"), ("next", "3 / 5"), ("previous", "2 / 5"), ("first", "1 / 5"), ("previous", "1 / 5"),
    )  # fmt: skip
    for how in ("click", "key"):
        for action, expected in steps:
            if how == "click":
                page.locator(f'.controls [data-action="{action}"]').click()
            else:
                page.keyboard.press(next(key for name, _, key, _ in BAR if name == action))
            if where(page) != expected:
                problems.append(f"{action} by {how} gives {where(page)!r}, not {expected!r}")
        page.keyboard.press("End")
        if where(page) != last:
            problems.append(f"End gives {where(page)!r}, not {last!r}")
        if how == "click":
            page.locator('.controls [data-action="first"]').click()
        else:
            page.keyboard.press("Home")
        if where(page) != "1 / 5":
            problems.append(f"first by {how} from the last slide gives {where(page)!r}")
    if page.evaluate("() => location.hash") != "#1":
        problems.append(f"the address ends in {page.evaluate('() => location.hash')!r} on the first slide")
    return problems


def notes_show_for_the_slide_the_deck_is_on(page: Page) -> list[str]:
    """The Notes button (and N) shows the notes of the slide on view, under it, and only its; they follow the deck to
    the next slide, none shows where a slide has none, and the button or N hides them."""
    problems = []
    page.locator('.controls [data-action="notes"]').click()
    if pressed(page, "notes") != "true":
        problems.append("the Notes button is not pressed once the notes show")
    expected = [note for _, note in PILOTS]
    for index, note in enumerate(expected):
        want = [note] if note else []
        if notes_shown(page) != want:
            problems.append(f"slide {index + 1}: the notes shown are {notes_shown(page)}, not {want}")
        if index + 1 < len(expected):
            page.keyboard.press("ArrowRight")
    page.keyboard.press("Home")
    if notes_shown(page) != [expected[0]]:
        problems.append(f"back on the first slide the notes shown are {notes_shown(page)}")
    notes = page.locator(".notes").filter(visible=True)
    slide = page.locator(".slide.current")
    if notes.count() and notes.first.evaluate("(n, s) => !s.contains(n)", slide.element_handle()):
        problems.append("the notes shown are not the current slide's")
    page.keyboard.press("n")
    if notes_shown(page) or pressed(page, "notes") != "false":
        problems.append("N did not hide the notes")
    page.keyboard.press("n")
    if notes_shown(page) != [expected[0]]:
        problems.append("N did not show the notes again")
    return problems


def the_overview_shows_every_slide_and_opens_the_one_picked(page: Page) -> list[str]:
    """All slides (and O) shows every slide small, the one on view marked; a click on one opens it, with the overview
    shut and the focus back on its button; Escape shuts it where it was; the arrows move between the slides and Enter
    opens the one they stop at."""
    problems = []
    stages = page.locator(".stage")

    def seen() -> int:
        return stages.filter(visible=True).count()

    if seen() != 1:
        problems.append(f"{seen()} slides show before the overview is open")
    page.locator('.controls [data-action="overview"]').click()
    if seen() != len(PILOTS) or pressed(page, "overview") != "true":
        problems.append(f"the overview shows {seen()} slides, not {len(PILOTS)}, or its button is not pressed")
    names = page.locator(".pick").filter(visible=True).evaluate_all("(all) => all.map((b) => b.ariaLabel)")
    if names != [f"Slide {n}: {title}" for n, (title, _) in enumerate(PILOTS, 1)]:
        problems.append(f"the overview's buttons are named {names}")
    page.locator(".pick").nth(2).click()
    if where(page) != "3 / 5" or seen() != 1 or pressed(page, "overview") != "false":
        problems.append(f"a click on the third slide gives {where(page)!r}, {seen()} slides showing")
    if page.evaluate("() => document.activeElement.dataset.action") != "overview":
        problems.append("after a pick the focus is not on the overview button")
    page.keyboard.press("o")
    marked = page.locator(".pick[aria-current]").evaluate_all("(all) => all.map((b) => b.dataset.slide)")
    if seen() != len(PILOTS) or marked != ["3"]:
        problems.append(f"O: {seen()} slides show, {marked} marked as the one on view")
    if page.evaluate("() => document.activeElement.dataset.slide") != "3":
        problems.append("the overview does not open with the focus on the slide on view")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    if where(page) != "4 / 5" or seen() != 1:
        problems.append(f"ArrowRight, Enter in the overview gives {where(page)!r}, {seen()} slides showing")
    page.keyboard.press("o")
    page.keyboard.press("Home")
    page.keyboard.press("Escape")
    if seen() != 1 or where(page) != "4 / 5" or pressed(page, "overview") != "false":
        problems.append(f"Escape leaves {seen()} slides showing, at {where(page)!r}")
    return problems


def the_mode_and_full_screen_buttons_work_by_click_and_by_key(page: Page) -> list[str]:
    """The dark mode button (and D) flips the page between light and dark, pressed in dark; the full screen button (and
    F) enters and leaves full screen."""
    problems = []
    for how in ("click", "key"):
        for want in ("dark", "light"):
            if how == "click":
                page.locator('.controls [data-action="mode"]').click()
            else:
                page.keyboard.press("d")
            got = page.evaluate("() => document.documentElement.dataset.mode")
            if got != want or pressed(page, "mode") != str(want == "dark").lower():
                problems.append(f"the mode by {how} is {got!r}, not {want!r}, or the button is not pressed with it")
        for on in ("true", "false"):  # in full screen, then out
            if how == "click":
                page.locator('.controls [data-action="full"]').click()
            else:
                page.keyboard.press("f")
            # the browser says it a moment after the page asked: a check that times out fails loudly
            page.wait_for_function(
                f"() => (document.fullscreenElement !== null) === {on}"
                f" && document.querySelector('[data-action=full]').ariaPressed === '{on}'",
                timeout=FULL_SCREEN_WAIT,
            )
    return problems


# --- scenes ---------------------------------------------------------------------------------------------------------


SEEN = (
    "const seen = (e) => { for (let n = e; n instanceof Element; n = n.parentElement) {"
    " const s = getComputedStyle(n); if (s.display === 'none' || s.visibility === 'hidden') return false; }"
    " return true; };"
)
"""A script's function `seen`: whether an element shows, nothing around it hidden (`checkVisibility` takes an SVG
element inside a hidden group for shown)."""


def counter(page: Page) -> str:
    """The player's counter as the reader sees it ("2 / 3"); empty where the level shown has no scenes.

    Returns:
        Its words.
    """
    return page.evaluate(
        f"() => {{ {SEEN} return [...document.querySelectorAll('[data-live=\"toolbar\"] .counter text')]"
        ".filter(seen).map((t) => t.textContent).join(' '); }"
    )


def nodes_shown(page: Page) -> list[str]:
    """The first line of each node of the level shown that the reader sees.

    Returns:
        The lines, in drawing order.
    """
    return live(page).evaluate(
        f"(svg) => {{ {SEEN} return [...svg.querySelectorAll('g[data-level]:not([display]) .node')]"
        ".filter(seen).map((n) => n.querySelector('text').textContent); }"
    )


def note_shown(page: Page) -> str:
    """The words of the note band the reader sees.

    Returns:
        Its words, white space single.
    """
    return page.evaluate(
        f"() => {{ {SEEN} return [...document.querySelectorAll('[data-live=\"note\"] [data-at]')]"
        ".filter((p) => seen(p) && !p.hasAttribute('display')).map((p) => p.textContent).join(' ')"
        ".replace(/\\s+/g, ' ').trim(); }"
    )


def playing(page: Page) -> bool:
    """Whether the player plays: its play button says Pause.

    Returns:
        Whether it does.
    """
    return control(page, "play").get_attribute("aria-label") == "Pause"


def clocked(page: Page) -> None:
    """Give the page Playwright's clock, stopped, which the test moves on by hand (no sleeps), and open it afresh with
    it."""
    page.clock.install()
    page.reload()
    page.clock.pause_at(page.evaluate("() => Date.now()") + 1000)  # from now on, time moves only when told to


def a_level_told_in_scenes_opens_at_its_first_scene_whole(page: Page) -> list[str]:
    """A level told in scenes opens at scene 1: its nodes and what scene 1 brings, its note the scene's, the counter
    "1 / 3", nothing playing, the view fitted to the whole level."""
    problems = []
    if nodes_shown(page) != ["Reader", "Return box", "Sorting"]:
        problems.append(f"at scene 1 the nodes shown are {nodes_shown(page)}")
    if note_shown(page) != TOLD[0]:
        problems.append(f"at scene 1 the note says {note_shown(page)!r}")
    if counter(page) != "1 / 3":
        problems.append(f"the counter says {counter(page)!r}, not '1 / 3'")
    if playing(page):
        problems.append("the scenes play before the reader presses play")
    shown, level = view(page), fitted(page, "0")
    holds = shown[0] <= level[0] + 0.01 and shown[1] <= level[1] + 0.01
    holds = (
        holds
        and shown[0] + shown[2] >= level[0] + level[2] - 0.01
        and shown[1] + shown[3] >= level[1] + level[3] - 0.01
    )
    if not holds or min(abs(shown[2] - level[2]), abs(shown[3] - level[3])) > 0.01:  # whole, fitted one way
        problems.append(f"the view {shown} is not the whole level {level}")
    return problems


def reaches(page: Page, text: str) -> bool:
    """Whether the clock moves on until the counter says `text` (see `advance`)."""
    return advance(page, lambda: counter(page) == text)


def advance(page: Page, done: Callable[[], bool], limit: int = 20000) -> bool:
    """Move the page's clock on a quarter second at a time (no sleeps) until `done` holds, at most `limit` ms."""
    for _ in range(limit // 250):
        if done():
            return True
        page.clock.run_for(250)
    return done()


def play_moves_on_and_stops_on_the_last_pause_holds(page: Page) -> list[str]:
    """Play shows each next scene once what it brings is in and its dwell has passed; playing stops after the last
    scene's dwell; play at the last starts from the first; pause holds the scene shown."""
    clocked(page)
    problems = []
    control(page, "play").click()
    problems += [
        f"playing never showed {text!r}: {counter(page)!r}" for text in ("2 / 3", "3 / 3") if not reaches(page, text)
    ]
    if not advance(page, lambda: not playing(page)):
        problems.append("playing did not stop after the last scene's time")
    if counter(page) != "3 / 3":
        problems.append(f"after the last scene the counter says {counter(page)!r}")
    control(page, "play").click()  # at the last: play starts again from the first
    if counter(page) != "1 / 3" or not playing(page):
        problems.append(f"play at the last scene shows {counter(page)!r}, playing {playing(page)}")
    if not advance(page, lambda: counter(page) == "2 / 3"):
        problems.append("playing from the first did not reach scene 2")
    control(page, "play").click()  # pause
    page.clock.run_for(5 * SCENE)
    if counter(page) != "2 / 3" or playing(page):
        problems.append(f"pause did not hold scene 2: {counter(page)!r}, playing {playing(page)}")
    return problems


def focus_is_a_ring_for_the_keyboard_and_none_after_a_click(page: Page) -> list[str]:
    """A drawing with the keyboard's focus shows the kit's tint and ring; a click on it shows neither (no outline at
    all, from any focus)."""
    problems = []
    drawing = live(page)
    look = (
        "(svg) => [svg.matches(':focus-visible'), getComputedStyle(svg).boxShadow, getComputedStyle(svg).outlineStyle]"
    )
    drawing.focus()
    keyboard = drawing.evaluate(look)
    if not keyboard[0] or keyboard[1] == "none":
        problems.append(f"with the keyboard's focus the drawing shows no ring: {keyboard}")
    if keyboard[2] != "none":
        problems.append(f"the drawing draws an outline with the keyboard's focus: {keyboard[2]}")
    drawing.evaluate("(svg) => svg.blur()")  # a reader's click comes without the keyboard's focus before it
    drawing.click(position={"x": 4, "y": 4})
    clicked = drawing.evaluate(look)
    if clicked[0] or clicked[2] != "none":  # the page's own hairline (live-edge) may remain; the focus ring must not
        problems.append(f"after a click the drawing shows the keyboard's focus or an outline: {clicked}")
    return problems


MOTION = (
    "() => document.getAnimations().map((a) => [a.effect.target.closest('[data-scenes]')?.dataset.scenes ?? '',"
    " Object.keys(a.effect.getKeyframes()[0]).filter((k) => !['offset', 'easing', 'composite', 'computedOffset']"
    ".includes(k)).sort().join(' '), a.effect.getTiming().iterations, !!a.effect.target.closest('.halo')])"
)
"""Every animation running on the page: the scenes of the part it moves, the properties it moves, how many times it
runs (Infinity: for as long as it is let), and whether it moves a halo."""


def a_scene_s_parts_move_in_and_its_links_flow_only_while_playing(page: Page) -> list[str]:
    """What a scene brings moves in as it shows (a link drawn on, by its dashes' offset; a node faded and grown in);
    while the scenes play, the scene's links flow without end (their halo's dashes); paused, nothing flows; with less
    motion asked for, nothing moves at all."""
    clocked(page)
    problems = []
    control(page, "next").click()
    moving = page.evaluate(MOTION)
    drawn = {scenes for scenes, keys, _, _ in moving if "strokeDashoffset" in keys}
    grown = {scenes for scenes, keys, _, _ in moving if keys == "opacity transform"}
    if "2 3" not in drawn or "2 3" not in grown:
        problems.append(f"scene 2's link and node do not move in: {moving}")
    if any(scenes.split()[:1] != ["2"] and not (scenes == "" and halo) for scenes, _, _, halo in moving):
        problems.append(f"a part scene 2 does not bring moves: {moving}")
    control(page, "play").click()
    flows = [scenes for scenes, _, times, halo in page.evaluate(MOTION) if halo and times == math.inf]
    if "2 3" not in flows:
        problems.append("while playing, scene 2's links do not flow")
    control(page, "play").click()  # pause
    if any(times == math.inf for *_, times, _ in page.evaluate(MOTION)):
        problems.append("paused, a link still flows")
    page.emulate_media(reduced_motion="reduce")
    page.reload()
    control(page, "next").click()
    control(page, "play").click()
    if page.evaluate(MOTION):
        problems.append(f"with less motion asked for, something moves: {page.evaluate(MOTION)}")
    return problems


def stop_goes_back_to_the_first_scene(page: Page) -> list[str]:
    """Stop, while playing, stops it and shows scene 1."""
    clocked(page)
    control(page, "play").click()
    page.clock.run_for(SCENE)
    control(page, "stop").click()
    page.clock.run_for(2 * SCENE)
    return [] if counter(page) == "1 / 3" and not playing(page) else [f"after stop: {counter(page)!r}, {playing(page)}"]


def previous_and_next_stay_disabled_while_playing(page: Page) -> list[str]:
    """Previous and next are there in every state; while playing they say they are disabled, stay focusable and do
    nothing; paused, they step, never past the first or the last scene."""
    clocked(page)
    problems = []
    control(page, "play").click()
    for name in ("previous", "next"):
        button = control(page, name)
        if not button.is_visible():
            problems.append(f"while playing {name} is hidden")
        if button.get_attribute("aria-disabled") != "true":
            problems.append(f"while playing {name} is not aria-disabled")
        if button.get_attribute("tabindex") != "0":
            problems.append(f"while playing {name} is not focusable")
    control(page, "next").click(force=True)  # a reader can still press it: Playwright waits for an enabled one
    if counter(page) != "1 / 3":
        problems.append(f"next while playing moved to {counter(page)!r}")
    control(page, "play").click()  # pause
    if control(page, "next").get_attribute("aria-disabled") is not None:
        problems.append("paused, next still says it is disabled")
    steps = []
    for name in ("next", "next", "next", "previous", "previous", "previous"):
        control(page, name).click()
        steps.append(counter(page))
    if steps != ["2 / 3", "3 / 3", "3 / 3", "2 / 3", "1 / 3", "1 / 3"]:
        problems.append(f"previous and next showed {steps}")
    return problems


def the_toolbar_and_the_note_keep_their_boxes_in_every_scene(page: Page) -> list[str]:
    """The frame (the drawing, the toolbar, the note and the caption) does not move or change size from scene to
    scene, and the note shows each scene's own."""
    still(page)
    problems = []
    first = relative(frame(page))  # a deck's own buttons move the whole slide a little after a click
    for scene, note in enumerate(TOLD, 1):
        if scene > 1:
            control(page, "next").click()
        if note_shown(page) != note:
            problems.append(f"scene {scene}'s note says {note_shown(page)!r}")
        now = relative(frame(page))
        moved = [
            name for name, box in now.items() if max(abs(a - b) for a, b in zip(box, first[name], strict=True)) > 0.5
        ]
        if moved:
            problems.append(f"at scene {scene} these moved: {moved}")
    return problems


def keys_play_stop_step_and_pan(page: Page) -> list[str]:
    """On a level told in scenes: → and ← step, Space plays and pauses, Home stops, Shift with an arrow and ↑ ↓ pan a
    level zoomed in, never changing the scene."""
    problems = []
    live(page).focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowLeft")
    if counter(page) != "2 / 3":
        problems.append(f"→ → ← showed {counter(page)!r}")
    page.keyboard.press(" ")
    if not playing(page):
        problems.append("Space did not play")
    page.keyboard.press(" ")
    if playing(page):
        problems.append("Space again did not pause")
    page.keyboard.press("Home")
    if counter(page) != "1 / 3":
        problems.append(f"Home showed {counter(page)!r}")
    page.keyboard.press("+")
    before = view(page)
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("ArrowDown")
    after = view(page)
    if counter(page) != "1 / 3":
        problems.append(f"Shift+→ and ↓ changed the scene to {counter(page)!r}")
    if not (after[0] > before[0] and after[1] > before[1]):
        problems.append(f"Shift+→ and ↓ did not pan the zoomed level: {before} then {after}")
    return problems


def voice(page: Page) -> str:
    """What the live regions a screen reader hears say now (one a diagram; the page holds one diagram per mode).

    Returns:
        Their words.
    """
    return page.evaluate(
        "() => [...document.querySelectorAll('.tabard-diagram-voice')].map((v) => v.textContent).join('')"
    )


def a_screen_reader_hears_the_scene_after_a_step_a_stop_and_a_pause(page: Page) -> list[str]:
    """A polite live region says "Scene 2 of 3: <its note>" after next, previous and stop and on pause; not on each
    scene while playing."""
    clocked(page)
    problems = []
    region = page.locator(".tabard-diagram-voice").first
    if region.get_attribute("aria-live") != "polite":
        problems.append("the scene is not said in a polite live region")
    control(page, "next").click()
    if voice(page) != f"Scene 2 of 3: {TOLD[1]}":
        problems.append(f"after next it says {voice(page)!r}")
    control(page, "stop").click()
    if voice(page) != f"Scene 1 of 3: {TOLD[0]}":
        problems.append(f"after stop it says {voice(page)!r}")
    control(page, "play").click()
    said = voice(page)
    page.clock.run_for(SCENE)
    if voice(page) != said:
        problems.append(f"while playing it says {voice(page)!r}")
    control(page, "play").click()  # pause on scene 2
    if voice(page) != f"Scene 2 of 3: {TOLD[1]}":
        problems.append(f"on pause it says {voice(page)!r}")
    return problems


def opening_a_level_pauses_its_scenes_and_going_back_finds_them(page: Page) -> list[str]:
    """Opening a level pauses the one playing; the level opened starts at its own first scene; going back finds the
    level as it was left (its scene, paused)."""
    clocked(page)
    problems = []
    control(page, "next").click()
    control(page, "play").click()
    opener(page).click()
    if counter(page) != "1 / 2" or playing(page):
        problems.append(f"the opened level shows {counter(page)!r}, playing {playing(page)}")
    if note_shown(page) != INSIDE_TOLD[0]:
        problems.append(f"the opened level's note says {note_shown(page)!r}")
    page.clock.run_for(2 * SCENE)
    page.locator('[data-live="breadcrumb"] .crumb').filter(visible=True).first.click()
    if counter(page) != "2 / 3" or playing(page):
        problems.append(f"back up, the level shows {counter(page)!r}, playing {playing(page)}")
    return problems


def a_download_and_print_show_the_level_whole(page: Page) -> list[str]:
    """At scene 1, a download holds every node and no halo; print shows every node, no halo and the level's own note,
    and afterwards the scene again."""
    problems = []
    svg = choose(page, "SVG picture").decode()
    root = ElementTree.fromstring(svg)  # noqa: S314  (the page's own download)
    words = "".join(root.itertext())
    if not all(name in words for name in ("Repair desk", "Shelves")):
        problems.append("the download does not hold the level whole")
    hidden = [element.tag for element in root.iter() if element.get("display") == "none" and element.get("data-scenes")]
    if hidden or any(element.get("class") == "halo" for element in root.iter()):
        problems.append("the download holds a hidden part or a halo")
    page.evaluate("() => dispatchEvent(new Event('beforeprint'))")
    halos = live(page).evaluate(f"(svg) => {{ {SEEN} return [...svg.querySelectorAll('.halo')].filter(seen).length; }}")
    if len(nodes_shown(page)) != 5 or halos or note_shown(page) != "From the return box to the shelf":
        problems.append(f"print shows {nodes_shown(page)}, {halos} halos, the note {note_shown(page)!r}")
    page.evaluate("() => dispatchEvent(new Event('afterprint'))")
    if nodes_shown(page) != ["Reader", "Return box", "Sorting"]:
        problems.append(f"after print the nodes shown are {nodes_shown(page)}")
    return problems


def a_mermaid_sequence_steps_through_its_messages(page: Page) -> list[str]:
    """A Mermaid sequence told in scenes opens at scene 1 with its first message alone, and each next scene brings its
    own, its note under the drawing."""
    problems = []
    messages = (
        "(svg) => [...svg.querySelectorAll('g[data-level]:not([display]) text.messageText')]"
        ".filter((t) => !t.closest('[display=\"none\"]')).map((t) => t.textContent)"
    )
    seen = [live(page).evaluate(messages)]
    notes = [note_shown(page)]
    for _ in DESK_TOLD[1:]:
        control(page, "next").click()
        seen.append(live(page).evaluate(messages))
        notes.append(note_shown(page))
    expected = [
        ["Return the book"],
        ["Return the book", "Scan the barcode", "Shelf mark 823.9"],
        ["Return the book", "Scan the barcode", "Shelf mark 823.9", "Receipt"],
    ]
    if seen != expected:
        problems.append(f"the scenes showed the messages {seen}")
    if notes != list(DESK_TOLD):
        problems.append(f"the scenes' notes said {notes}")
    return problems


def a_click_arms_a_slide_s_drawing_and_escape_gives_the_keys_back(page: Page) -> list[str]:
    """On a slide, keys are the slide's until a click in the drawing arms it (a ring shows): then → steps the scene and
    Space plays, the slide stays; Escape gives the keys back and → turns the slide."""
    problems = []
    armed = page.locator('svg[data-live="diagram"].tabard-armed')
    if armed.count():
        problems.append("the drawing is armed before a click")
    box = live(page).bounding_box() or {"x": 0, "y": 0, "width": 0, "height": 0}
    page.mouse.click(box["x"] + 4, box["y"] + 4)  # the drawing's corner: no node
    if not armed.count():
        return [*problems, "a click in the drawing does not arm it"]
    if (
        page.evaluate(
            "() => getComputedStyle(document.querySelector('svg[data-live=\"diagram\"].tabard-armed')).outlineStyle"
        )
        != "none"
    ):
        problems.append("an armed drawing draws an outline")
    page.keyboard.press("ArrowRight")
    if counter(page) != "2 / 3":
        problems.append(f"armed, → showed {counter(page)!r}")
    page.keyboard.press(" ")
    if not playing(page):
        problems.append("armed, Space did not play")
    page.keyboard.press(" ")
    if not page.locator("[data-count]").inner_text().startswith("1 "):
        problems.append("armed, a key turned the slide")
    page.keyboard.press("Escape")
    if armed.count():
        problems.append("Escape left the drawing armed")
    page.keyboard.press("ArrowRight")
    if not page.locator("[data-count]").inner_text().startswith("2 "):
        problems.append("after Escape → did not turn the slide")
    return problems


CHECKS: dict[str, tuple[str, Callable[[Page], list[str]]]] = {
    "in columns the text runs in two on a wide screen, the summary and a wide block span them, a phone has one": (
        "columns",
        columns_run_on_a_wide_screen_and_one_column_on_a_phone,
    ),
    "click opens a level and the way back closes it": ("report", click_opens_a_level),
    "Enter opens, Escape closes, the focus returns to the node": ("report", keys_open_and_close_levels),
    "in a deck: nothing focusable behind the frame, a click opens, the slide stays": ("deck", a_slide_keeps_its_keys),
    "Ctrl and the wheel zoom about the pointer, as far in as the drawing allows": (
        "report",
        zoom_holds_the_point_under_the_pointer,
    ),
    "after levels opened by clicks, Escape goes back up": ("report", escape_goes_up_after_a_click),
    "the kit's logo shows once in the title block and once in the footer, at the margin, its height": (
        "footer",
        the_kits_logo_shows_once_in_the_title_block_and_the_footer,
    ),
    "the buttons zoom in and out and fit the level": ("report", buttons_zoom_and_fit),
    "zoomed in, a drag and the arrows pan": ("report", a_drag_and_the_arrows_pan),
    "a pan selects, focuses and points at nothing": ("report", a_pan_selects_and_focuses_nothing),
    "in a report the frame's bands keep their order and place": (
        "report",
        the_frame_keeps_its_bands_in_order_and_in_place,
    ),
    "on a slide the frame's bands keep their order and place": (
        "deck",
        the_frame_keeps_its_bands_in_order_and_in_place,
    ),
    "on a slide every level sits centred": ("deck", every_level_sits_centred),
    "in a report the top level fills the drawing's width, the others show whole": (
        "report",
        the_top_level_fills_the_width,
    ),
    "every level starts whole in a frame inside the window": ("tall", every_level_starts_whole_inside_the_window),
    "in a report a level's note shows under it, and only its": ("report", a_level_s_note_shows_under_it),
    "on a slide a level's note shows under it, and only its": ("deck", a_level_s_note_shows_under_it),
    "a plain wheel scrolls the page, clicked or not; Ctrl zooms": ("report", a_plain_wheel_scrolls_the_page),
    "in a report the first plain wheel shows how to zoom, once": ("tall", a_hint_says_how_to_zoom_once),
    "where whole does not read, a hint says to zoom in": ("report", a_hint_says_zoom_in_where_whole_does_not_read),
    "the drawing is tinted on screen, not in print": ("report", the_drawing_is_tinted_on_screen_only),
    "on a slide a plain wheel zooms": ("deck", a_plain_wheel_zooms_a_slide),
    "embedded readable: on a phone it starts centred on its nodes": ("host", a_phone_starts_on_the_drawing),
    "on every slide the frame keeps a drawing with its nodes": ("variants", every_slide_frame_shows_its_drawing),
    "on a slide every level reads as large as on its own": ("variants", every_level_reads_as_on_its_own),
    "in a report two fingers pinch the drawing to zoom": ("report", two_fingers_pinch_to_zoom),
    "a tooltip leaves the link labels clear": ("report", a_tooltip_leaves_the_link_labels_clear),
    "print hides the buttons": ("report", print_hides_the_buttons),
    "in a report the level shown downloads as SVG and PNG": ("report", the_level_shown_downloads_as_svg_and_png),
    "on a slide the level shown downloads as SVG and PNG": ("deck", the_level_shown_downloads_as_svg_and_png),
    "the diagram's table and a report's table download as CSV": ("report", the_table_downloads_as_csv),
    "a download releases its object URL once it has started": ("report", a_download_releases_its_blob),
    "embedded readable: on a phone a level starts with readable labels": ("host", a_phone_keeps_labels_readable),
    "in a report the breadcrumb and the note read at a caption's size": ("report", bands_read_at_the_caption_size),
    "on a slide the breadcrumb and the note read at a caption's size": ("deck", bands_read_at_the_caption_size),
    "a tooltip shows on hover and Escape hides it": ("report", a_tooltip_shows_and_escape_hides_it),
    "reduced motion: a level opens without moving": ("report", reduced_motion_moves_nothing),
    "reduced motion: a slide's pieces do not rise": ("deck", a_slide_shows_still_with_reduced_motion),
    "a live chart is named by its title, else its caption, else its kind": (
        "chart",
        each_live_chart_is_named_for_a_screen_reader,
    ),
    "embedded: two fragments live under a host's strict policy": ("host", embedded_diagrams_live_under_a_strict_policy),
    "embedded with mode auto: the reader's system decides the mode": (
        "host",
        an_embedded_diagram_follows_the_reader_s_system,
    ),
    "embedded without a mode: light whatever the system prefers": ("column", an_embedded_diagram_stays_light),
    "embedded: the bands are in the kit's family, not the host's": (
        "host",
        an_embedded_diagram_s_bands_are_in_the_kit_s_family,
    ),
    "embedded with a theme: the host's attribute decides": ("themed", an_embedded_diagram_follows_the_host_s_theme),
    "embedded by default: a phone starts whole": ("host", an_embedded_diagram_starts_whole),
    "embedded readable: a column starts whole while whole reads, else zoomed": (
        "column",
        a_column_starts_whole_while_whole_reads,
    ),
    "a node Mermaid drew opens its level, and the way back closes it": ("mermaid", a_mermaid_node_opens_its_level),
    "on a slide a node Mermaid drew opens its level": ("mermaid-deck", a_mermaid_node_opens_its_level),
    "a node Mermaid drew shows its tooltip beside it": ("mermaid", a_mermaid_tooltip_shows_beside_its_node),
    "every kind Mermaid draws paints only the brand's colours, in each mode": (
        "mermaid",
        mermaid_paints_only_the_brands_colours,
    ),
    "every text Mermaid draws over a fill meets 4.5:1, in each mode": (
        "mermaid",
        mermaid_text_over_a_fill_meets_contrast,
    ),
    "a level Mermaid drew downloads as SVG with its style sheet": ("mermaid", a_mermaid_level_downloads_whole),
    "embedded with the host's fonts: a download carries them inside": (
        "host-fonts",
        a_host_s_font_travels_in_a_download,
    ),
    "embedded beside a stylesheet the page cannot read: the level still downloads": (
        "linked",
        the_level_shown_downloads_as_svg_and_png,
    ),
    "a report with the host's fonts: they load, and a download carries them inside": (
        "report-host-fonts",
        a_host_s_font_travels_in_a_download,
    ),
    "embedded with the host's fonts unreachable: a download still comes, in sans-serif": (
        "host-fonts-missing",
        a_download_without_the_host_s_font_still_works,
    ),
    "a level told in scenes opens at its first, the view whole": (
        "scenes",
        a_level_told_in_scenes_opens_at_its_first_scene_whole,
    ),
    "on a slide a level told in scenes opens at its first, the view whole": (
        "scenes-deck",
        a_level_told_in_scenes_opens_at_its_first_scene_whole,
    ),
    "play moves on and stops on the last; pause holds": ("scenes", play_moves_on_and_stops_on_the_last_pause_holds),
    "on a slide play moves on and stops on the last; pause holds": (
        "scenes-deck",
        play_moves_on_and_stops_on_the_last_pause_holds,
    ),
    "stop goes back to the first scene": ("scenes", stop_goes_back_to_the_first_scene),
    "the keyboard's focus shows the kit's ring and tint on a drawing; a click shows none": (
        "report",
        focus_is_a_ring_for_the_keyboard_and_none_after_a_click,
    ),
    "a scene's parts move in; its links flow only while playing; less motion, nothing moves": (
        "scenes",
        a_scene_s_parts_move_in_and_its_links_flow_only_while_playing,
    ),
    "previous and next stay, disabled while playing": ("scenes", previous_and_next_stay_disabled_while_playing),
    "in a report the toolbar and the note keep their boxes in every scene": (
        "scenes",
        the_toolbar_and_the_note_keep_their_boxes_in_every_scene,
    ),
    "on a slide the toolbar and the note keep their boxes in every scene": (
        "scenes-deck",
        the_toolbar_and_the_note_keep_their_boxes_in_every_scene,
    ),
    "→ ← step, Space plays and pauses, Home stops, Shift and ↑ ↓ pan": ("scenes", keys_play_stop_step_and_pan),
    "a screen reader hears the scene after a step, a stop and a pause": (
        "scenes",
        a_screen_reader_hears_the_scene_after_a_step_a_stop_and_a_pause,
    ),
    "opening a level pauses its scenes; going back finds them as left": (
        "scenes",
        opening_a_level_pauses_its_scenes_and_going_back_finds_them,
    ),
    "a download and print show a level told in scenes whole": ("scenes", a_download_and_print_show_the_level_whole),
    "a Mermaid sequence told in scenes steps through its messages": (
        "scenes-mermaid",
        a_mermaid_sequence_steps_through_its_messages,
    ),
    "on a slide the bar's buttons are icons, each named, with its key in its tooltip": (
        "slideshow",
        the_bar_is_icons_named_with_their_keys,
    ),
    "on a slide first, previous and next turn the slide by click and by key": (
        "slideshow",
        the_controls_turn_the_slide_by_click_and_by_key,
    ),
    "on a slide the notes shown are the slide on view's, and follow the deck": (
        "slideshow",
        notes_show_for_the_slide_the_deck_is_on,
    ),
    "on a slide the overview shows every slide, opens the one picked and shuts on Escape": (
        "slideshow",
        the_overview_shows_every_slide_and_opens_the_one_picked,
    ),
    "on a slide the mode and full screen buttons work by click and by key": (
        "slideshow",
        the_mode_and_full_screen_buttons_work_by_click_and_by_key,
    ),
    "on a slide a click arms the drawing's keys; Escape gives them back": (
        "scenes-deck",
        a_click_arms_a_slide_s_drawing_and_escape_gives_the_keys_back,
    ),
}
"""Each check by what it expects: the document it opens, and the check."""
POLICY_WATCH = (
    "document.addEventListener('securitypolicyviolation', "
    "(event) => window.tabardRefused(`${event.violatedDirective} ${event.blockedURI}`));"
)
"""Run before a page's own scripts: report every load its Content Security Policy refuses (none may be refused)."""


def run(folder: Path) -> list[str]:
    """Save the documents into `folder` and run every check on a fresh page of its document.

    Returns:
        The problems, each naming its check.
    """
    files = documents(folder)
    problems: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for name, (document, expect) in CHECKS.items():
            page = browser.new_page(viewport={"width": 900, "height": 900})
            left: list[str] = []
            errors: list[str] = []
            refused: list[str] = []

            def local(route: Route, left: list[str] = left) -> None:
                # a blob: is a file the page made itself (a download): never the network
                if route.request.url.startswith(("file:", "data:", "blob:")):
                    route.continue_()
                elif route.request.url.startswith(ORIGIN):  # a served host's page and its files, from the folder
                    served = folder / route.request.url.removeprefix(ORIGIN)
                    if served.is_file():
                        route.fulfill(path=served)
                    else:
                        route.fulfill(status=404)
                else:
                    left.append(route.request.url)
                    route.abort()

            def failed(error: Error, errors: list[str] = errors) -> None:
                errors.append(str(error))

            def refuse(what: str, refused: list[str] = refused) -> None:
                refused.append(what)

            page.route("**/*", local)
            page.on("pageerror", failed)
            page.expose_function("tabardRefused", refuse)  # kept across a check's reloads
            page.add_init_script(POLICY_WATCH)
            page.add_init_script(path=SCRIPT)  # what `tabard check` measures with: the frame's boxes
            page.goto(f"{ORIGIN}{files[document].name}" if document in SERVED else files[document].as_uri())
            problems += [f"{name}: {problem}" for problem in expect(page)]
            problems += [f"{name}: a request left the file: {url}" for url in left]
            problems += [f"{name}: a script failed: {error}" for error in errors]
            problems += [f"{name}: the page's policy refused {what}" for what in refused]
            page.close()
        browser.close()
    return problems


def main(argv: list[str] | None = None) -> int:
    """Run the checks (the module's docstring).

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description="Check tabard's live HTML in a headless browser")
    parser.add_argument("--keep", type=Path, help="a folder to keep the HTML files in")
    arguments = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="html-render-") as scratch:
        folder = (arguments.keep or Path(scratch)).resolve()  # the browser opens file URIs, which need a full path
        folder.mkdir(parents=True, exist_ok=True)
        try:
            problems = run(folder)
            problems += checked(folder)  # after `run`: `tabard check` starts a browser of its own
        except Error as error:
            if "Executable doesn't exist" not in str(error):
                raise
            print(
                "check_html: no headless Chromium (uv run playwright install chromium-headless-shell): not checked",
                file=sys.stderr,
            )
            return 1 if os.environ.get("CI") else 0
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"check_html: {len(CHECKS)} checks, {len(problems)} problems", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
