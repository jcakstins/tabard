# Tooltips

`tooltip=` on a node or a link is plain text shown beside it while a reader points at it, or while it has the focus:
centred above it (below where the window has no room above), a small gap between, never over it. Escape hides it. Its
ground is the brand's `[diagram] tooltip`.

```python
import tabard as tb

g = tb.Diagram("The evening crossing")
port = g.add("Northport", icon="anchor", tooltip="Check-in closes 30 min before sailing")
isle = g.add("Gull Isle", icon="tree-palm", tooltip="Last bus back leaves at 22:10")
g.link(port, isle, "75 min", tooltip="Calmer after 18:00", highlight=True)

r = tb.Report("Timetable notes")
r.add("Point at a harbour or at the crossing.", tb.figure(g))
r.save("tooltips.html")
```

Tooltips are HTML's: a PDF, PNG or Office file leaves them out. Each node's tooltip is also a column of the
diagram's table, which screen readers read and the [CSV download](diagrams-export.md) holds. In
[Mermaid](diagrams-mermaid.md) input, `tooltips=` gives them by node id.
