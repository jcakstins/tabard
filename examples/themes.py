"""The same short deck and report in each of tabard's built-in themes (`brand="larchmere"`, ...): the calls never
change, the look is the theme's. Ashgrove, a made-up maker of route-planning software, reviews its quarter for the
board. The report is plain, for print: a one-page summary, then the report proper.

Run it with a folder to write into (default `out`): `python examples/themes.py out`. It writes each theme's deck and
report as PDF, PNG and HTML into `out/<theme>/`, and the gallery's pictures into `out/gallery/`. It needs Altair
(`pip install altair`). To redraw the gallery: `python examples/themes.py out && cp out/gallery/*.png
docs/images/gallery/`. Each gallery picture gets a frame of faint white (Pillow): invisible on a light page, an
edge on a dark one, where an ink cover would otherwise melt into GitHub's dark ground. To start a kit of your own from a
theme: `tabard brand init my-kit --from larchmere`.
"""

import sys
from pathlib import Path

import altair as alt
from PIL import Image, ImageOps

import tabard as tb

out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")
THEMES = ["tabard", "larchmere", "altmatt", "moraine", "sunmoth"]
EDGE = (255, 255, 255, 64)  # faint white: a frame only a dark page shows
SHOWN = 160  # the README shows a gallery picture about this many pixels wide: its frame is one of them
GALLERY = {"cover": 1, "slide-2": 2, "slide-3": 3, "slide-4": 4}  # the gallery's name for each slide it shows

months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep"]
revenue = [1.12, 1.18, 1.21, 1.30, 1.36, 1.41, 1.52, 1.58, 1.70]
plan = [1.10, 1.15, 1.20, 1.25, 1.30, 1.35, 1.40, 1.45, 1.50]
rows = [
    {"month": month, "series": series, "value": value}
    for series, values in (("Revenue", revenue), ("Plan", plan))
    for month, value in zip(months, values, strict=True)
]
by_month = (
    alt.Chart(alt.Data(values=rows))
    .mark_line(point=True)
    .encode(
        x=alt.X("month:O", title=None, sort=months, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("value:Q", title="€ million a month", scale=alt.Scale(zero=False)),
        color=alt.Color("series:N", title=None, sort=["Revenue", "Plan"]),
        strokeDash=alt.StrokeDash("series:N", sort=["Revenue", "Plan"], legend=None),
        tooltip=["series:N", "month:O", "value:Q"],
    )
)
numbers = tb.metrics(
    tb.metric("€4.6M", "revenue in the quarter", change="+21 % on Q3 2025"),
    tb.metric("96 %", "of revenue renewed", change="+2 pt"),
    tb.metric("212", "new couriers", change="+38 on Q2"),
)
words = "We used to plan the day at five in the morning. Now the routes are ready when the drivers walk in."
who = "Mira Okafor, head of operations, Tallis Couriers"

problems: list[tb.Problem] = []
(out / "gallery").mkdir(parents=True, exist_ok=True)
for theme in THEMES:
    d = tb.Deck("Third quarter 2026", author="Ashgrove", date="October 2026", brand=theme)
    d.slide("Third quarter 2026", layout="cover", subtitle="Business review for the board")
    d.slide("Revenue ran ahead of plan", layout="numbers", numbers=numbers, source="Finance close, 30 September")
    d.slide(
        "September closed 13 % above plan",
        by_month,
        layout="figure",
        aside="Every month since April beat the plan; September was the networks' first full month.",
    )
    d.slide("What couriers tell us", layout="quote", quote=f"“{words}”", who=who)

    r = tb.Report(
        "Third quarter 2026",
        subtitle="Business review for the board",
        author="Ashgrove, finance and operations",
        date="October 2026",
        brand=theme,
        title_block="band",
    )
    r.summary(
        "The third quarter for the board: revenue against the plan, renewals, the courier network, and one decision.",
        "## Executive summary",
        "- Revenue ran ahead of plan in every month since April and closed the quarter at **€4.6 million**.\n"
        "- 96 % of revenue renewed; the two accounts lost left over price, not service.\n"
        "- The network added 212 couriers; the north hub now runs at capacity on Fridays.",
        "## Key results",
        numbers,
        tb.note("Open a third courier hub before the winter peak.", kind="info", title="Decision"),
    )
    r.add(
        tb.page_break(),  # the summary a page of its own, as each gallery picture shows it
        "## Introduction",
        "Ashgrove plans delivery routes for courier networks. This review sets the quarter against the plan the board "
        "approved in January, and asks for one decision.",
        "## Revenue",
        tb.figure(by_month, caption="Revenue each month against the plan, in € million"),
        f"> {words}\n>\n> {who}",
        tb.table(
            [["July", "1.52", "1.40"], ["August", "1.58", "1.45"], ["September", "1.70", "1.50"]],
            columns=["Month", "Revenue, € million", "Plan, € million"],
            caption="The quarter by month",
        ),
    )
    folder = out / theme
    for document, name in ((d, "deck"), (r, "report")):
        problems += document.save(folder / f"{name}.pdf")
        problems += document.save(folder / f"{name}.png")  # deck-1.png, deck-2.png, ...
        problems += document.save(folder / f"{name}.html")
    pictures = {f"deck-{number}": picture for picture, number in GALLERY.items()} | {
        "report-1": "report",
        "report-2": "report-2",
    }
    for made, picture in pictures.items():
        with Image.open(folder / f"{made}.png") as page:
            framed = ImageOps.expand(page.convert("RGBA"), border=round(page.width / SHOWN), fill=EDGE)
            framed.save(out / "gallery" / f"{theme}-{picture}.png", optimize=True)
assert problems == [], problems
