# Caption and note

A diagram has two kinds of words of its own, for two jobs:

| | Caption | Note |
|---|---|---|
| Says | what the whole figure shows | what this level shows |
| Given by | `tb.figure(g, caption="...")`: the document's | `tb.Diagram(title, note="...")`: the diagram's |
| Changes | never | as a level opens: each level has its own |
| Sits | under the frame, outside the drawing | in its band under the toolbar |
| Shown in | every output: HTML, PDF, PNG, Office | HTML only |

The same figure on a slide, as a picture, and in a live report page:

```python
import tabard as tb

checks = tb.Diagram("Checks at the gate", note="Two checks, in this order.")
ticket = checks.add("Ticket", icon="ticket")
checks.link(ticket, checks.add("Vehicle size", icon="car"), highlight=True)

g = tb.Diagram("Boarding", note="Click the gate to see what it checks.")
gate = g.add("Gate", icon="scan-qr-code", inside=checks)
g.link(g.add("Queue", icon="users"), gate)
g.link(gate, g.add("Car deck", icon="ship"), highlight=True)

figure = tb.figure(g, caption="Boarding at Northport")

d = tb.Deck("Harbour operations")
d.slide("Boarding takes one stop", figure)
d.save("boarding.png")

r = tb.Report("Boarding")
r.add(figure)
r.save("boarding.html")
```

The picture has the caption and no note; the live page has both, and its note changes as the gate opens. A note is
a few words; a line break starts a new line. The note band is as tall as the diagram's longest note, so it does not
move as levels change. Each level's note is also a row of the diagram's table, so a slide's text copy keeps it.

A diagram's `title` is neither, and is not drawn over it: it is the drawing's accessible name, the first step of the
[breadcrumb](diagrams-levels.md), and it names the diagram in a problem.
