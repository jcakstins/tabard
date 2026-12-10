# Zoom and pan

Every level of a live diagram starts whole: an overview first. It zooms and pans inside the drawing's band only, from
the whole level in to four times that, or to the level's natural size when that is larger. The view keeps the
drawing's proportions.

| To | With the pointer | By touch | With the keyboard (the drawing focused) |
|---|---|---|---|
| zoom in or out | a trackpad's pinch; Ctrl or ⌘ with the wheel; the toolbar's + and − | a pinch; the + and − buttons | + and − |
| fit the level again | the toolbar's fit button; a double click | the fit button | 0 |
| pan, zoomed in | drag | one finger | the arrow keys |

A **plain wheel** (a trackpad's two fingers) always scrolls a page, over a diagram too, clicked or not; the first time
it passes over a drawing, a small hint says how to zoom. On a slide, which has no page to scroll, it zooms. Zooming is
always about the pointer. A pan selects no text, and fit keeps the level (going up is the
[breadcrumb](diagrams-levels.md)'s job). Zoom is instant, so reduced motion changes nothing.

In a deck the frame answers the pointer only: the slide's keys stay the slide's, until a click arms a diagram told in
[scenes](diagrams-scenes.md). On a level with scenes, ← and → step through them; Shift with an arrow, or ↑ ↓, pans.
Try both below: the page first, then the slide.

```python
import tabard as tb

g = tb.Diagram("A day of crossings")
stops = [
    ("Northport", "anchor"),
    ("Gull Isle", "tree-palm"),
    ("Saltmarsh", "bird"),
    ("Eastholm", "lighthouse"),
]
nodes = [g.add(name, detail="4 sailings", icon=icon) for name, icon in stops]
for a, b in zip(nodes, nodes[1:], strict=False):
    g.link(a, b, "40 min", highlight=True)

r = tb.Report("Timetable")
r.add("Pinch, or hold Ctrl or Cmd and scroll, to zoom; drag to pan.", tb.figure(g))
r.save("zoom-page.html")

d = tb.Deck("Timetable")
d.slide("Four harbours, one ferry", g)
d.save("zoom-slide.html")
```

**On a page** the drawing's band has a ground and a hairline of its own on screen, so a reader sees where it is
(`[diagram] live-ground` and `live-edge`, roles of the theme; `"none"` leaves either out). Print, PDF, PNG and Office
show the drawing as before.

**On a page** the frame is as tall as the top level needs, never taller than the window, so nothing blank sits under
the overview; a taller level the reader opens shows whole and smaller. **On a phone** too, every level starts whole;
where its text then reads smaller than the page's own, a hint says to zoom in. A diagram [embedded](diagrams-embed.md) with `view="readable"`
starts zoomed in to readable text instead, centred on its nodes, to pan. A slide is one picture scaled whole, so its
diagram's text scales with the slide's own.
