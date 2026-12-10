# Download

The toolbar's last button opens a menu (in the tooltip's look; it never prints) with three files, each made in the
page itself, so nothing is fetched and the page works offline:

- **SVG**: the level shown, whole whatever the zoom, as an SVG of its own: its ground, the brand's fonts, no badges
  or script; named for the level.
- **PNG**: the same level as a picture, at twice its drawn size.
- **CSV**: the diagram's table: every node of every level, with the level's way, the boxes it sits in, its label,
  detail and tooltip, and the nodes its links lead to.

```python
import tabard as tb

g = tb.Diagram("Spare parts for the fleet")
with g.box("Northport depot"):
    store = g.add("Parts store", icon="warehouse", tooltip="Open 06:00 to 20:00")
    bench = g.add("Workbench", icon="wrench")
g.link(g.add("Supplier", icon="truck"), store, "weekly")
g.link(store, bench, highlight=True)
g.link(bench, g.add("Ferry", icon="ship"), "fitted", highlight=True)

r = tb.Report("Fleet maintenance")
r.add("Open the download menu: the last button under the diagram.", tb.figure(g))
r.save("parts.html")
```

The same table is on the page for screen readers, reached by Tab after the diagram. In a report it has a
"Download CSV" link of its own, as every table there has, which works without a script. A
[PDF, PNG or Office file](diagrams-static.md) is the download there: the document itself.
