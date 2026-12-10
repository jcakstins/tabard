# Boxes

A box groups the nodes added inside its `with` block, under a title. Boxes nest; links cross them freely.

```python
import tabard as tb

g = tb.Diagram("Where a ferry booking lives")
app = g.add("Booking app", icon="smartphone")
with g.box("Harbour data centre"):
    api = g.add("Booking API", icon="server", highlight=True)
    with g.box("Storage"):
        seats = g.add("Seat map", icon="armchair")
        tickets = g.add("Tickets", icon="database")
g.link(app, api, "HTTPS", highlight=True)
g.link(api, seats, "hold")
g.link(api, tickets, "issue", highlight=True)

d = tb.Deck("Harbour operations")
d.slide("Bookings never leave the harbour's data centre", g)
d.save("storage.png")
```

A box needs at least one node: an empty one raises `InvalidError` naming it when its block ends. A box that no link
enters lays its nodes out in rows, in the order they were added, whatever the flow. In a diagram with no links, rows
too wide to read in the place it has wrap into fewer columns, and its boxes into fewer side by side: the diagram grows
taller rather than its text smaller. A
[Mermaid](diagrams-mermaid.md) `subgraph` is Mermaid's own box, drawn by Mermaid in the brand's box colours.

## Links into a box

Links run with the flow, and a box takes its place in it whole: a node outside the box comes before it or after it.
A node that a link reaches from above, and that a node inside the box links out to, has to come after the box, and
the link from above runs round it:

```python
import tabard as tb

g = tb.Diagram("Who talks to the harbour office", flow="down")
crews = g.add("Ferry crews", icon="users")
radio = g.add("Harbour radio", icon="radio")
with g.box("Harbour office"):
    desk = g.add("Front desk", icon="app-window")
    master = g.add("Harbour master", icon="anchor")
    log = g.add("Berth log", icon="database")
g.link(crews, desk, "walk in")
g.link(crews, radio, "call")
g.link(desk, master)
g.link(master, log, "books a berth")
g.link(master, radio, "answers on")  # out of the box: the radio comes after it

r = tb.Report("Harbour operations")
r.add(tb.figure(g, caption="The radio comes after the box"))
r.save("radio-round.png")
```

Link the outside node into the box instead, and it sits between the crews and the box, no link running round it. A
link's direction says who starts the talk, so choose the one that reads true; where both do, the one that enters the
box places the node before it:

```python
import tabard as tb

g = tb.Diagram("Who talks to the harbour office", flow="down")
crews = g.add("Ferry crews", icon="users")
radio = g.add("Harbour radio", icon="radio")
with g.box("Harbour office"):
    desk = g.add("Front desk", icon="app-window")
    master = g.add("Harbour master", icon="anchor")
    log = g.add("Berth log", icon="database")
g.link(crews, desk, "walk in")
g.link(crews, radio, "call")
g.link(desk, master)
g.link(master, log, "books a berth")
g.link(radio, master, "puts calls through")  # into the box: the radio sits above it

r = tb.Report("Harbour operations")
r.add(tb.figure(g, caption="The radio comes before the box"))
r.save("radio-through.png")
```
