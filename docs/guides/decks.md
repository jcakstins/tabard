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
d.save("sundays.html")  # one file to present from: arrow keys, O for all slides, N for notes, D for dark
d.save("sundays.png")
d.save("sundays.pptx")  # PowerPoint: editable text, tables and layouts
```

An image takes numbered callout markers (`tb.image(..., markers=[tb.marker(...)])`, [Reports](reports.md#numbered-markers-on-an-image)): in the body, the legend sits under the caption on the slide and in PowerPoint; in an image area the markers cover the cropped picture, with no legend. Markers that crowd each other are drawn smaller, down to the brand's `minimum` type size, and reported past that.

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

## Presenting the HTML file

The file shows one slide at a time, with a small bar of icon buttons under it (hover one for its name and key):

| Button | Key | Does |
|---|---|---|
| First slide | `Home` | goes to the first slide |
| Previous / next slide | `←` / `→` | also `↑` `Backspace` `PageUp` / `↓` `Space` `Enter` `PageDown` |
| All slides | `O` | shows every slide small; click one, or move with the arrows and press `Enter`, to go there; `Escape` closes |
| Speaker notes | `N` | shows the current slide's `notes=` under it |
| Dark mode | `D` | switches light and dark (only where the kit has both) |
| Full screen | `F` | enters and leaves full screen |

`End` goes to the last slide. The number in the bar ("3 / 9") is the slide's; `#3` at the end of the address opens
slide 3.

## Citations and numbered figures

A deck takes a bibliography as a report does, and the rest follows the [papers guide](papers.md): `[@key]` in a slide's
Markdown cites, `label=` on `tb.figure`, `tb.image`, `tb.table` and `tb.equation` numbers the block through the whole
deck ("Figure 1.", "Table 1."), `@fig:mesh` reads "Fig. 1".

```python
from pathlib import Path

import tabard as tb

Path("creep.bib").write_text(
    "@article{vale2021, author = {Vale, Ines}, title = {Creep of steel under stress},"
    " journaltitle = {Journal of Materials}, volume = {7}, pages = {1--9}, date = {2021}}\n",
    encoding="utf-8",
)
flow = tb.Diagram("Stress drives the creep rate")
flow.link(flow.add("Stress"), flow.add("Creep rate"), "power law")

d = tb.Deck("Creep under stress", bibliography="creep.bib", citation_style="ieee")
d.slide("Creep follows a power law", "Rates grow with stress [@vale2021], as in @fig:rate.")
d.slide("The rate rises with stress", tb.figure(flow, caption="Creep rate", label="fig:rate"))
d.slide("References", tb.references())
print(d.save("creep.pdf") or "no problems")
```

`tb.references()` lists the works the deck cites, in the style's order; the slide's title is its heading, so give it
a slide of its own (with other items it raises `InvalidError`). A list too long for one slide runs over onto more,
each as many entries as fit, titled "References (1 of 2)", "References (2 of 2)"; the numbers of a numbered style
continue.

Where the text is shown as written, a citation or reference is refused: a slide's title, its speaker notes, the
deck's title and footer. A deck has no footnotes and no section numbers (`@sec:` is an `InvalidError`). A citation
without a bibliography, a key the bibliography lacks, a label used twice or a reference to no label raises when
the deck is laid out (`save` or `lint`), as in a report. PDF, PNG, SVG, HTML and PowerPoint all carry the numbers
and the list.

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
