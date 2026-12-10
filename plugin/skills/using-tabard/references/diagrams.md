# Diagrams

**When:** how something is built or how work flows: services and data stores, a process, a decision path.

## Steps

1. List the nodes and the links first; keep it to what the slide's point needs (about 3 to 9 nodes). Group with
   `g.box(...)`, mark the main path with `highlight=True`.
2. Name nodes and links; tabard lays them out. Icons are [Lucide](https://lucide.dev/icons) names (`user`, `server`,
   `database`, `cloud`, `credit-card`, `mail`, `file-text`, ...), or a name of the kit's `[icons]` (its own SVG
   files, such as its logo: `[icons] mark = "icons/mark.svg"`, then `icon="mark"`; the kit's wins a shared name); a
   wrong name fails when the diagram is drawn, naming the closest.
3. Put the diagram on a slide or in a report (`tb.figure(g, caption=...)`), or save it alone as SVG.

```python
# /// script
# requires-python = ">=3.12"
# ///
import tabard as tb

g = tb.Diagram("How a refund is paid")
customer = g.add("Customer", icon="user")
with g.box("Shop"):
    desk = g.add("Refund desk", detail="checks the order", icon="clipboard-check", highlight=True)
    ledger = g.add("Ledger", icon="database")
g.link(customer, desk, highlight=True)  # a label ("asks") goes on a link only when its meaning is not obvious
g.link(desk, ledger)
g.link(desk, g.add("Bank", icon="landmark"))

d = tb.Deck("Refunds")
d.slide("Every refund goes through one desk, and is paid within 3 days", g)
print(d.save("refunds.pdf") or "no problems")
d.save("refunds.png")
```

For HTML: `tooltip="..."` on a node or a link shows text on hover; `inside=other_diagram` on a node opens that diagram
in its place (a click; the breadcrumb above it leads back). Every diagram in HTML is a frame that never overlaps:
breadcrumb, drawing (zooms and pans), a toolbar under it (zoom in, zoom out, fit, download as SVG, PNG or the
table as CSV), the level's note
(`tb.Diagram(title, note="...")`, HTML only), then the caption (`tb.figure(g, caption=...)`, the whole figure's, in
every output); on a phone a diagram starts zoomed so its text stays
readable (fit shows it whole); nothing to set. PDF, PNG and Office show the top level and the caption only: a level
that matters in print goes in as a figure of its own.

A Mermaid diagram the user already has, of any kind, works too (experimental, the extra `tabard[mermaid]`): Mermaid
draws it in the brand, `tb.Diagram.from_mermaid("flowchart LR\n  a[Web] --> b[(DB)]")`; its nodes take a level and a
tooltip by their Mermaid id: `from_mermaid(source, inside={"a": web_diagram}, tooltips={"b": "Nightly backup"})`;
icons are Mermaid's own syntax, `lucide:<name>` or `kit:<name>`.

## Checks

- The PNG reads in the direction of the flow, the highlighted path is the one the slide talks about, and no label is
  cut. Text below the brand's minimum size (`save()` says so): fewer link labels and details, fewer nodes, or the
  diagram alone on its slide.
