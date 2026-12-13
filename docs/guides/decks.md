# Decks and layouts

A deck is slides. `d.slide(title, *items)` adds one; the title states the slide's point.

```python
import tabard as tb

d = tb.Deck("Opening on Sundays", author="Riverbend Library", date="November 2026")
d.slide("Opening on Sundays", layout="cover", subtitle="A twelve-week pilot")
d.slide(
    "Sunday is when readers are free",
    layout="numbers",
    numbers=tb.metrics(
        tb.metric("1,840", "survey answers"),
        tb.metric("62 %", "asked for Sundays"),
        tb.metric("1 in 3", "visit less than they'd like"),
    ),
    source="Readers' survey, September 2026",
)
d.slide(
    "Three ways to staff a Sunday",
    tb.columns(
        tb.card("Volunteers", "Lowest cost; lending only."),
        tb.card("A rota", "One Sunday in six for each librarian."),
        tb.card("New hours", "Two part-time posts."),
    ),
    notes="We recommend the rota.",  # shown in the HTML presenter
)
d.slide("We decide in June.")  # nothing but a title: it shows large
d.save("sundays.pdf")
d.save("sundays.html")  # one file to present from: arrow keys, N for notes, D for dark
d.save("sundays.png")
d.save("sundays.pptx")  # PowerPoint: editable text, tables and layouts
```

A slide places its items: one fills the body; a figure or an image with only Markdown beside it sits side by side with
the text; anything else stacks. A slide whose content does not fit is a problem `save()` and `lint()` report.

Under a diagram, a caption and a note say different things. The caption (`tb.figure(g, caption=...)`) names the
figure once, in every format, and stays as levels open; the note (`tb.Diagram(..., note=...)`) says what the level
shown holds, changes with it, and shows in HTML only. On a slide, whose title already states the point, a note is
usually enough; give a caption only where the figure needs a name or a source of its own.

Slides are 16:9 unless `format=` says otherwise: `tb.Deck(..., format="4:3")`, `"16:10"`, `"a4 landscape"`, or any
size ([Paper sizes](documents.md#paper-sizes)); every output takes it, the PowerPoint file's slide size too.

A line at the foot of every slide (a notice, an address) is `tb.Deck(..., footer="Harbour Ltd, harbour.example")`: bottom
left, in the running text's look, on every layout, beside the slide number. A kit sets one for all its decks with
`[running] footer = "..."`; the deck's own replaces it. In PowerPoint it is a footer placeholder on the master, each layout
and each slide, so a slide added there has it. The line takes the width the number and the logo leave and wraps in it;
keep it to one line (the foot holds two at most): `lint()` names the slide where it runs into the number, the logo or a
slide's content (a cover's subtitle), or off the slide.

## Layouts

`layout=` picks a layout; left out, tabard picks `slide` (or `headline` for a title alone). Built in: `cover`,
`chapter`, `slide`, `headline`, `numbers`, `photo`, `quote-photo`, `end`.

A layout is a TOML file: a grid of named areas, what each takes and how it looks. Colours name roles and sizes name
type elements, so a layout follows any brand. Put it in a kit's `.tabard/layouts/` (here the Fernhill kit from
[Brands](brands.md)); a kit's layout of the same name replaces tabard's. A kit lists several folders in `[layout] paths`, a later one's
layout replacing an earlier one's of the same name, and leaves tabard's out with `hide = ["timeline", ...]`.

```toml
# kits/fernhill/.tabard/layouts/tally.toml
format = 1
description = "The count first: numbers large across a sunken band, then the point and why it holds."
grid = ["numbers numbers", "title   why"]
rows = [3, 2]
gap = "section"

[areas.numbers]
takes = "metrics"
size = "title"
fill = "sunken"
bleed = true
align = "left"

[areas.title]
rule = "secondary"
align = "left"

[areas.why]
takes = "text"
align = "left"
```

```python
import tabard as tb

d = tb.Deck("Opening on Sundays", brand="kits/fernhill")
d.slide(
    "Sundays pay for the extra hours",
    numbers=tb.metrics(tb.metric("410", "visits at Millbrook"), tb.metric("365", "visits at Eastgate")),
    why="Both branches staff Sundays with a rota: **no new posts**.",
    layout="tally",
)
d.save("tally.png")
print(tb.Brand.load("kits/fernhill").layouts["tally"])  # its description and areas
```

An area takes the slide's title (the default), `text` (Markdown, by keyword), `image`, `metrics` or `deck` (the
author and date). The format in full: [design.md, "Layouts"](../design.md#layouts-slides-anyone-can-design).

A deck saves as an editable PowerPoint file too: [Office output](office.md).
