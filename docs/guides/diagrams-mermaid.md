# Mermaid

!!! warning "Experimental"
    Mermaid 12 needs a browser's DOM. tabard gives it a DOM of its own in V8: linkedom, and a shim that measures text
    with the brand's fonts. A drawing can therefore differ a little from mermaid.live. Mermaid 13 needs no DOM and will
    replace both.

`tb.Diagram.from_mermaid(source)` draws a Mermaid diagram of any kind with Mermaid itself, in the brand. It reaches
every output a diagram reaches: PDF, PNG, SVG, live HTML (toolbar, levels, tooltips), PowerPoint and Word. It needs the
extra: `pip install "tabard[mermaid]"`.

```python
import tabard as tb

source = """
flowchart LR
  app[Booking app] -->|HTTPS| api[Booking API]
  subgraph dc [Harbour data centre]
    api ==> db[(Tickets)]
    api -.-> mail[Email]
  end
"""
d = tb.Deck("Harbour operations")
d.slide("A booking, as the team drew it", tb.Diagram.from_mermaid(source))
d.save("mermaid.png")
```

Diagrams you build in Python (`tb.Diagram()`, `add`, `link`) are tabard's own: ELK lays them out and the brand draws
every node ([Diagrams](diagrams.md)).

## Every kind

Mermaid 12 draws them all: flowchart, sequence, state, class, ER, gantt, mindmap, architecture, pie, block, kanban,
requirement, journey, timeline, quadrant, XY chart, git graph, sankey, packet, radar, treemap, C4. ZenUML is a plugin
outside Mermaid and is not supported: `from_mermaid` raises `InvalidError` ("ZenUML is not supported: write it as a
sequenceDiagram"). Its plugin draws an own look (its
fonts, colours and 12 px text) that the brand's theme does not reach, and needs 3.3 MB more.

```python
import tabard as tb

kinds = {
    "Sequence": "sequenceDiagram\n  participant S as Shopper\n  participant A as Booking API\n"
    "  S->>A: hold seat\n  A-->>S: held for ten minutes",
    "State": "stateDiagram-v2\n  [*] --> Held\n  Held --> Paid: pay\n  Held --> Released: timeout\n  Paid --> [*]",
    "Class": "classDiagram\n  class Ticket {\n    +seat: str\n    +price: int\n  }\n  Ticket --> Sailing : for",
    "ER": "erDiagram\n  SAILING ||--o{ TICKET : sells\n  TICKET {\n    string seat\n    int price\n  }",
    "Gantt": "gantt\n  dateFormat YYYY-MM-DD\n  section Spring\n  Refit :r1, 2026-03-02, 12d\n"
    "  Sea trials :after r1, 5d",
    "Mindmap": "mindmap\n  root((Harbour))\n    Ferries\n      Morning\n      Evening\n    Berths",
    "Architecture": "architecture-beta\n  service web(lucide:globe)[Booking site]\n"
    "  service api(lucide:server)[Booking API]\n  web:R --> L:api",
    "Pie": 'pie title Tickets sold\n  "Online" : 70\n  "Harbour office" : 30',
}
r = tb.Report("Every kind")
for name, source in kinds.items():
    r.add(f"## {name}", tb.figure(tb.Diagram.from_mermaid(source, title=name), caption=name))
r.save("kinds.png")
```

## The brand draws it

One function maps the brand's `[diagram]` and `[chart]` styles to Mermaid's config, in each mode. Mermaid's units are
scaled so its type size (16) is the diagram's `size`; the lengths of `[diagram]`, in ems, follow.

| Mermaid draws | from the brand |
|---|---|
| nodes, a sequence's participants, states, classes, entities, a gantt's tasks, a journey's tasks, C4 elements, a packet's fields | `node`, `node-border`, `text`, `weight` |
| subgraphs, composite states, a sequence's frames and notes, a gantt's sections, external C4 elements | `box`, `box-border`, `box-label` |
| links and their labels, C4 relations | `link`, `link-label`, `link-size`, `link-line` |
| the highlighted link (`==>`), a gantt's active task | `highlight`, `highlight-fill`, `highlight-line` |
| a gantt's axis, a sequence's notes, a git graph's commit labels and tags, a packet's bit numbers, a C4 element's type and description, a treemap's values | `detail`, `detail-size` |
| the sections of a mindmap, journey, timeline and treemap; a pie's slices; a journey's people; a git graph's branches; an XY chart's series; a sankey's nodes; a radar's curves; a quadrant's points | the brand's `series` colours |
| an XY chart, a quadrant chart, a sankey, a radar, a treemap: their labels, axes, grid and title; the title of a journey, a timeline, a packet and a C4 diagram | `[chart]`: `text`, `label`, `axis`, `grid`, `size`, `title-size`, `title-weight` |
| a gantt's critical task | the brand's `negative` colours |
| icons (`lucide:`, `kit:`) | `icon` |
| corners, lines, spacing, where labels wrap | `radius`, `box-radius`, `line`, `node-gap`, `layer-gap`, `padding`, `margin`, `node-width` |

A source's theme, `%%{init}%%` or front matter cannot change any of these, nor loosen Mermaid's strict security: a
`click` runs nothing. A `classDef` or `style` line still colours what it names.

A chart (XY, quadrant, sankey, radar, treemap) and a packet fill the width of their place, and its height where it has
one (a slide), else `[chart] aspect` of the width. On a slide every kind grows to fill its area, keeping its shape;
on a page it keeps the brand's size, shrinking only to fit. Mermaid fixes some sizes in its own units, whatever the type size
(a journey's faces, a timeline's rows): a drawing that would have to shrink below the brand's minimum to fit is drawn
again with its text larger against them. What Mermaid 12 sets in code, out of its config's reach (a timeline's and a
C4's title, a sankey's labels, a treemap's text, a C4 element's white words), tabard sets with its style sheet or after
drawing.

Every colour a Mermaid drawing paints is one of the brand's, in each mode: a section's shades, a kanban section, a
journey's faces and outlines, a C4 relation included. So is every colour in its markup: the defaults Mermaid writes
and its style sheet overrides, rules for parts the drawing does not use and markers nothing points at are dropped.
Only colours the source names itself stay (`classDef`, `style`, a sequence's `rect rgb(...)` or `box rgb(...)`, a box's colour given as a CSS colour name such as `box Aqua Shop`). Mermaid places some texts itself, and tabard does not move them:
where two texts meet, or a text crosses a box's or a dot's edge, the document reports it (`two texts overlap`, `a text
crosses a shape's edge`), as `tabard check` does in a browser, which also says where a line runs through a text. A
link's label sits on a patch of the ground that hides the lines under it. Some drawings Mermaid crowds whatever the brand: a C4
diagram's relation labels over its boxes, a journey's people on a slide. Those are reported, not fixed. Mermaid marks
C4 experimental, so for a system context prefer a flowchart with boxes: it lays out its boxes and labels as tabard's
own diagrams do, with no crowding. A git graph's commit labels sit on a branch's curve where Mermaid's fixed commit
spacing puts them so; each on a patch of the ground, so the curve stops under it. Top to bottom (`gitGraph TB:`) more
labels and the tags lie across lines; Mermaid's `rotateCommitLabel: false` sets the commit labels straight but crowds
the branch names: keep a git graph left to right.

A sequence's participants share its width: each lane as wide as its longest text (at most `node-width`, where its
messages, notes and names wrap), narrower to fit its place, never narrower than its widest word. A name or a note
with a `<br/>` keeps its lines, in a box as wide as they are; a message keeps them and widens the gap it spans. Let
tabard wrap long texts, and break a long path (`app/src/server`) only where it reads: six lanes fit a 330 pt column at
the built-in theme's sizes when no word is wider than about 45 pt.

A flowchart keeps the direction its source names (`LR`, `TB`), as a diagram keeps a `flow` given. When its text would
fall below the minimum at the width it has, the document says so: write it `TB` to give it room.

## Icons

A node names an icon in Mermaid's own syntax, from two packs:

- `lucide:<name>`: Lucide, as tabard's own diagrams draw it.
- `kit:<name>`: the kit's `[icons]` ([icons](diagrams-icons.md)).

A name neither has fails when the diagram is drawn, naming the closest.

```python
import tabard as tb

source = """
flowchart LR
  shopper@{ icon: "lucide:user", form: "square", label: "Shopper" } --> site@{ icon: "lucide:globe", label: "Site" }
  site --> db@{ icon: "lucide:database", label: "Tickets" }
"""
r = tb.Report("Icons")
r.add(tb.figure(tb.Diagram.from_mermaid(source), caption="Lucide's icons in a flowchart"))
r.save("icons.png")
```

## Levels and tooltips

A level and a tooltip go in by a node's Mermaid id, so the source stays plain Mermaid:

- `inside={"api": api}`: the [level](diagrams-levels.md) the node opens in HTML (a Mermaid diagram or one of
  tabard's own);
- `tooltips={"api": "..."}`: its [tooltip](diagrams-tooltips.md) in HTML.

```python
import tabard as tb

api = tb.Diagram.from_mermaid(
    "sequenceDiagram\n  participant G as Gateway\n  participant H as Seat holds\n"
    "  G->>H: hold(seat)\n  H-->>G: held for ten minutes",
    title="Inside the booking API",
)
booking = tb.Diagram.from_mermaid(
    "flowchart LR\n  app[Booking app] -->|HTTPS| api[Booking API] --> bank[Card network]",
    title="A booking",
    inside={"api": api},
    tooltips={"api": "Holds a seat for ten minutes"},
)
r = tb.Report("Bookings")
r.add("Click **Booking API** to open it.")
r.add(tb.figure(booking, caption="A booking, end to end"))
r.save("bookings.html")
```

What a node is, by kind; an id that is no node fails, naming the closest:

| Kind | Its nodes, by |
|---|---|
| flowchart | each node, by its id |
| sequence | each participant, by its id |
| state | each state, by its name (a composite state is a box, as a subgraph is) |
| class | each class, by its name |
| ER | each entity, by its name |
| gantt | each task, by its id |
| mindmap | each node, by its label |
| architecture | each service, by its id |

Other kinds have no node to give a level or a tooltip. In HTML, their words fill the diagram's table for a screen
reader; a flowchart's table also lists where each link leads.

A flowchart or a sequence can be told in [scenes](diagrams-scenes.md#mermaid): what follows a `%% scene: <note>` line
comes in at that scene.
