# Icons

A node's `icon` is the name of a [Lucide](https://lucide.dev/icons) icon (`user`, `server`, `database`,
`credit-card`, ...), every one of them built in, or the name of an icon the brand kit brings. The node draws it on a
small tile, in the brand's icon colour (`[diagram] icon`), or the highlight's on a highlighted node.

## A kit's own icons

A kit names its icons in `[icons]`, SVG files beside its `tabard.toml`, one file for every ground or a pair as
`[logos]` takes them:

```toml
# kits/lantern/tabard.toml
name = "Lantern Ferries"

[colors.light]
primary = "#0E5E6F"
secondary = "#C4622D"

[icons]
ticket = "icons/ticket.svg"              # Lucide has a ticket too: the kit's wins
lantern-mark = "icons/mark.svg"          # colours of its own
lantern-wordmark = "icons/wordmark.svg"  # wide
# one file per ground:
# lantern-mark = { on-light = "icons/mark.svg", on-dark = "icons/mark-dark.svg" }
```

The three files, made up for this page:

```python
from pathlib import Path

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="{}">{}</svg>'
TEAL, AMBER = "#0E5E6F", "#F2A541"
BODY = f'<path d="M3 5h12l-1.5 14h-9z" fill="{TEAL}"/>'
FLAME = f'<path d="M9 8c2.5 3 2.5 6 0 8c-2.5-2-2.5-5 0-8z" fill="{AMBER}"/>'
WAVE = '<path d="M22 {}q6-5 12 0t12 0t12 0t12 0" fill="none" stroke="{}" stroke-width="3"/>'
WAVES = WAVE.format(9, TEAL) + WAVE.format(17, AMBER)
files = {
    # a glyph: drawn in currentColor, so it takes the node's icon colour
    "ticket.svg": SVG.format(
        "0 0 24 24",
        '<g fill="none" stroke="currentColor" stroke-width="2">'
        '<path d="M3 7h18v3a2 2 0 0 0 0 4v3H3v-3a2 2 0 0 0 0-4z"/>'
        '<path d="M15 7v10" stroke-dasharray="2 2"/></g>',
    ),
    # a logo: colours of its own, kept
    "mark.svg": SVG.format("-3 0 24 24", BODY + FLAME),
    # a wide logo: the lantern and two waves, three times as wide as it is tall
    "wordmark.svg": SVG.format("0 0 72 24", BODY + FLAME + WAVES),
}
folder = Path("kits/lantern/icons")
folder.mkdir(parents=True, exist_ok=True)
for name, svg in files.items():
    (folder / name).write_text(svg, encoding="utf-8")
```

A node takes a kit's icon by name, as it takes a Lucide one:

```python
import tabard as tb

g = tb.Diagram("How a crossing is booked")
ticket = g.add("Ticket", detail="the kit's own glyph", icon="ticket", highlight=True)
office = g.add("Harbour office", icon="lantern-mark")
fleet = g.add("Fleet", detail="a wordmark keeps its shape", icon="lantern-wordmark")
g.link(ticket, office, "checked", highlight=True)
g.link(office, fleet, "boards")

d = tb.Deck("Lantern Ferries", brand="kits/lantern")
d.slide("One ticket, checked once at the office", g)
d.save("crossing.png")

r = tb.Report("Lantern Ferries", brand="kits/lantern")
r.add(tb.figure(g, caption="The same diagram in a report page"))
r.save("crossing.html")
```

- **Glyph or logo.** An icon that names no colour of its own (every fill and stroke `currentColor`, `none` or left
  out) is a glyph: it takes the node's icon colour, the highlight's on a highlighted node, like the ticket. An icon with
  colours of its own keeps them, like the lantern; give it an `on-dark` file where its colours need another ground.
- **Wide icons.** An icon is as tall as a Lucide one; a wider one (a wordmark) keeps its proportions, and its tile and
  node grow as much wider.
- **Name clashes.** Where the kit and Lucide both have a name, the kit's is drawn: the brand decides the look.
- **The files.** Each needs a `viewBox` and no `<style>` element (export with presentation attributes); the kit fails
  to load otherwise, naming the file. A kit's icon reaches every output a Lucide icon does, PDF and Office included.

A name in neither set fails when the diagram is drawn, once the brand is known, naming the diagram, the node and the
closest name:

```python
import tabard as tb

typo = tb.Diagram("A typo")
typo.add("Harbour office", icon="lantern-mrak")
try:
    typo.save("typo.svg", brand="kits/lantern")
except tb.InvalidError as error:
    print(error)
```

`tb.Brand.load("kits/lantern").icons` lists a kit's icon names. A [Mermaid](diagrams-mermaid.md) source names
either kind in Mermaid's own syntax: `lucide:<name>` or `kit:<name>`.
