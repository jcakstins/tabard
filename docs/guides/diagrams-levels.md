# Levels

`inside=` gives a node a diagram of what it holds. In HTML a click on the node opens that diagram in the drawing's
place, growing a little out of the node (at once, with reduced motion); the node shows a small badge that says it
opens. Levels nest.

```python
import tabard as tb

engine = tb.Diagram("Inside the engine room")
engine.link(engine.add("Fuel tanks", icon="fuel"), engine.add("Diesel engines", icon="cog"))

ship = tb.Diagram("Inside the ferry")
bridge = ship.add("Bridge", icon="compass")
room = ship.add("Engine room", icon="factory", inside=engine)
ship.link(bridge, room, "telegraph")

g = tb.Diagram("The harbour")
port = g.add("Northport", icon="anchor")
ferry = g.add("Ferry", icon="ship", inside=ship, highlight=True)
g.link(port, ferry, "boards", highlight=True)

r = tb.Report("The fleet")
r.add("Open **Ferry**, then **Engine room**; the breadcrumb leads back.")
r.add(tb.figure(g))
r.save("levels.html")
```

- **The breadcrumb** above the drawing shows the way to the level shown: the diagram's title, then each opened node's
  label ("The harbour › Ferry › Engine room"). A click on a step goes back to it.
- **The keyboard**, in a report: a node that opens a level is a button. Enter or Space opens it; Escape goes back up
  one level, the focus returning to the node. The breadcrumb's steps are buttons too.
- **Layout.** Each level is laid out at build time for the same place, less the breadcrumb's room, and sits centred
  in the drawing. A level without a `flow` chooses its own, as a diagram on its own does: right, or
  down where only that keeps its text at the minimum. A problem in a level names the way
  to it (`diagram 'The harbour' › 'Ferry': ...`).
- **Loops are refused.** A diagram that is the node's own, or that opens it, raises `InvalidError`:

```python
import tabard as tb

g = tb.Diagram("The harbour")
try:
    g.add("Harbour", inside=g)
except tb.InvalidError as error:
    print(error)
```

In a slideshow a level opens with a click, and every key stays the slide's (a click arms a diagram told in
[scenes](diagrams-scenes.md)). Each level has scenes of its own. A
[PDF, PNG or Office file](diagrams-static.md) shows the top level only. A [Mermaid](diagrams-mermaid.md) diagram
takes levels by node id (`inside=`), and is a level of its own.
