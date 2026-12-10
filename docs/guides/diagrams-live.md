# Live in HTML

Every diagram in an HTML report or deck is live: there is nothing to switch on. It sits in a frame of fixed bands,
top to bottom:

| Band | What it shows | Page |
|---|---|---|
| breadcrumb | the way back, "Title › Node", when a node opens a level | [Levels](diagrams-levels.md) |
| drawing | the diagram: the only part that zooms, pans and opens levels; every level sits centred in it | [Zoom and pan](diagrams-zoom.md) |
| toolbar | zoom in, zoom out, fit, download; at its left, for a diagram told in scenes, the player | [Download](diagrams-export.md), [Scenes](diagrams-scenes.md) |
| note | a few words on the level shown | [Caption and note](diagrams-captions.md) |
| caption | the figure's caption, for the whole diagram | [Caption and note](diagrams-captions.md) |

The page below is the file this code saves, as a reader gets it: point at a node, open "Booking API", zoom.

```python
import tabard as tb

api = tb.Diagram("Inside the booking API", note="Each request meets the gateway first.")
gate = api.add("Gateway", icon="shield", tooltip="Checks the app's token")
holds = api.add("Seat holds", icon="armchair")
api.link(gate, holds)
api.link(holds, api.add("Tickets", icon="database"), "issues")

g = tb.Diagram("How a crossing is booked", note="Open the booking API to look inside.")
app = g.add("Booking app", icon="smartphone")
pay = g.add("Booking API", icon="server", inside=api, tooltip="Holds a seat for 10 min")
g.link(app, pay, "HTTPS", highlight=True)
g.link(pay, g.add("Card network", icon="landmark"), "authorise", highlight=True)

r = tb.Report("Bookings")
r.add(tb.figure(g, caption="Figure 1: How a crossing is booked"))
r.save("frame.html")
```

The bands never overlap and never move. Their heights and the drawing's box are set once, when the page first lays
the diagram out, and do not change with the level or the zoom: on a page the drawing is as tall as its tallest level
needs, but no taller than the window less the bands, unless the top level needs more (a level taller starts zoomed
in to a readable size, at its top, to pan); on a slide, whose place is fixed, the frame takes room for the bands over its tallest level (at most the
slide's room for the figure, the caption under it), and the drawing keeps the middle. Each level is fitted to the
drawing on its own, centred in it. Opening a level swaps what the drawing, the breadcrumb and the note show, never
their places.

The toolbar's buttons are the brand's: their icons are `[diagram] control`, on the `node` colour. Print hides the
toolbar. The frame is HTML's alone: a [PDF, PNG or Office file](diagrams-static.md) shows the top level and the
caption.

To put a live diagram in another site's page, without a report around it: [Embed in your site](diagrams-embed.md).
