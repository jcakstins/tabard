# PDF, PNG and Office

A PDF, a PNG, an SVG page, a PowerPoint or a Word file shows a diagram still: its top level and the figure's
caption, as the [frame](diagrams-live.md) leaves them. No breadcrumb, toolbar or note; no tooltips; no badge on a
node that opens a level. The levels are in the drawing, hidden, and these outputs drop them. A diagram told in
[scenes](diagrams-scenes.md) shows whole, byte for byte as without them; `g.save("x.gif")` plays them.

To print a level, put its diagram in the document too:

```python
import tabard as tb

checks = tb.Diagram("Checks at the gate")
ticket = checks.add("Ticket", icon="ticket")
vehicle = checks.add("Vehicle size", icon="car")
checks.link(ticket, vehicle, highlight=True)

g = tb.Diagram("Boarding", note="HTML only: this note is not in the PNG.")
gate = g.add("Gate", icon="scan-qr-code", inside=checks, tooltip="HTML only")
g.link(g.add("Queue", icon="users"), gate)
g.link(gate, g.add("Car deck", icon="ship"), highlight=True)

d = tb.Deck("Harbour operations")
d.slide("Boarding takes one stop", tb.figure(g, caption="Boarding at Northport"))
d.slide("The gate checks two things", tb.figure(checks, caption="Inside the gate"))
d.save("printed.png")
d.save("printed.pptx")
```

In PowerPoint and Word a diagram is a picture, its text drawn as outlines, so it looks the same everywhere
([Office output](office.md)).
