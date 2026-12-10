# Diagrams

Name the nodes and the links; tabard lays them out in the brand. You never place a node or set a size: a document
sizes the diagram for the place it lands in. Diagrams need the `tabard[diagrams]` extra.

```python
import tabard as tb

g = tb.Diagram("How a ferry ticket is used")  # or flow="right", flow="down"
book = g.add("Booking", detail="app or kiosk", icon="smartphone")
gate = g.add("Gate", detail="scans the QR code", icon="scan-qr-code", highlight=True)
board = g.add("Boarding", icon="ship")
refund = g.add("Refund", icon="undo-2")
g.link(book, gate, "QR code", highlight=True)  # the main path, in the highlight colour
g.link(gate, board, highlight=True)
g.link(book, refund, "cancelled", dashed=True)  # dashed: optional or asynchronous
g.save("ticket.svg")  # a standalone SVG, its fonts inside

d = tb.Deck("Harbour operations")
d.slide("Every ticket is scanned once, at the gate", g)  # sized for the slide
d.save("ticket.png")
```

- `tb.Diagram(title, flow=)`: without a `flow`, the links run right, or down where only that keeps the text at the
  brand's minimum size. The `title` is the drawing's accessible name, not drawn over it.
- `g.add(label, detail=, icon=, highlight=)` adds a node and returns it. `detail` is a smaller line under the label;
  `icon` is an [icon](diagrams-icons.md) name; a line break in a label or detail starts a new line.
- `g.link(source, target, label, dashed=, highlight=, arrow=)` links two nodes; `arrow=False` draws a link with no
  direction.
- `g.save("x.svg")` writes the diagram alone, at its natural size. In a document it is a figure:
  `report.add(tb.figure(g, caption="..."))`, or an item of `deck.slide(...)`. Too large for its place, it scales down;
  once its smallest text would fall below the brand's minimum size, it still draws and `save` returns a problem naming
  it.

## The rest of this section

| Page | What it covers |
|---|---|
| [Boxes](diagrams-boxes.md) | grouping nodes, boxes inside boxes |
| [Icons](diagrams-icons.md) | Lucide names, a kit's own icons, glyphs and logos |
| [Mermaid](diagrams-mermaid.md) | a Mermaid diagram of any kind, drawn by Mermaid (experimental) |
| [Live in HTML](diagrams-live.md) | the frame every diagram gets in an HTML page |
| [Tooltips](diagrams-tooltips.md) | text shown by a node or a link |
| [Levels](diagrams-levels.md) | a node that opens a diagram of what it holds |
| [Scenes](diagrams-scenes.md) | a diagram told in steps: played in HTML, saved as a GIF |
| [Caption and note](diagrams-captions.md) | the figure's words and a level's words |
| [Zoom and pan](diagrams-zoom.md) | the buttons, the wheel, touch and the keyboard |
| [Download](diagrams-export.md) | a level as SVG or PNG, the table as CSV |
| [PDF, PNG and Office](diagrams-static.md) | what a still output shows |
