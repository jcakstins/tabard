# A deck

**When:** the user wants slides: a talk, a pitch, an update, a presentation. For pages to read, `report.md`.

## Steps

1. Plan the story before the code: one line per slide, each a sentence that makes the slide's point. A deck of N
   slides is a cover, N-2 points and an end (or a chapter slide where a new part starts). Show the plan to the user
   when the request is vague.
2. Write the script: `d.slide(title, *items, layout=..., notes=...)` per slide. The title is the point; the items
   prove it. One idea per slide: two cards or three metrics, not a wall of text.
3. Save `.pdf` (to share), `.png` (to look at), `.html` (to present from: arrow keys, N for notes) and, if asked,
   `.pptx` (`office.md`).

```python
# /// script
# requires-python = ">=3.12"
# ///
import tabard as tb

d = tb.Deck("Moving to four-day sprints", author="Platform team", date="November 2026")
d.slide("Moving to four-day sprints", layout="cover", subtitle="A proposal for the first quarter")
d.slide(
    "Shorter sprints shipped more in the trial",
    layout="numbers",
    numbers=tb.metrics(tb.metric("+18 %", "changes shipped"), tb.metric("-1 day", "from merge to release")),
    source="Six-week trial, two teams, September 2026",
)
d.slide(
    "Two things change for everyone",
    tb.columns(
        tb.card("Planning", "Monday, 30 minutes, every sprint."),
        tb.card("Review", "Thursday afternoon, with the demo."),
    ),
    notes="Stress that nothing else in the week moves.",
)
d.slide("We start on 5 January.", layout="end", subtitle="Questions to the platform team")
print(d.save("sprints.pdf") or "no problems")
d.save("sprints.png")
d.save("sprints.html")
```

A line on every slide (a notice, an address): `tb.Deck(..., footer="...")`, or the kit's `[running] footer`.

## Layouts

`layout=` arranges a slide; left out, `slide` (title and body), or `headline` for a title alone. A layout's areas
other than the title and body are keywords of `d.slide`. Built in:

| Layout | Use it for | Keywords |
|---|---|---|
| `cover` | the first slide | `subtitle` |
| `chapter` | where a new part starts (its number is shown) | |
| `slide` | a point and what proves it | the items |
| `headline` | a claim, a decision or a question, large | |
| `numbers` | a point carried by two to four numbers | `numbers` (`tb.metrics`), `source` |
| `photo` | a picture across the slide | `photo` (`tb.image`) |
| `quote-photo` | a quote beside a picture | `quote`, `who`, `photo` |
| `end` | the last slide | `subtitle` |

A brand kit may add or replace layouts: list a kit's with
`uv run --with TABARD python -c "import tabard as tb; print(tb.Brand.load('kits/acme').layouts)"`. Items are the blocks
of `report.md`, a chart (`charts.md`) or a diagram (`diagrams.md`); a figure with Markdown beside it sits side by side.

## Checks

- `save()` printed "no problems"; else `check-and-fix.md` (an overflowing area is the usual one: cut words, split the
  slide).
- Every slide PNG: the titles alone tell the story; no slide crowded or half empty; the cover and end look intended.
