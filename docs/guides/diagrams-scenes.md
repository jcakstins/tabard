# Scenes

A diagram is told in the order it is written. Each `with g.scene(note):` block is one step: what the block adds comes
in at that scene and stays. What no scene adds is in every scene. A link shows once both its ends do, a box with its
first node; a box and a scene nest either way.

```python
import tabard as tb

g = tb.Diagram("How a library book comes back", note="From the return box to the shelf")
reader = g.add("Reader", icon="user")
drop = g.add("Return box", icon="inbox")
g.link(reader, drop, "drops")
with g.box("Back room"):
    with g.scene("Each book is scanned and sorted by shelf mark"):
        sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode")
        g.link(drop, sort, "scan")
    with g.scene("Torn books go to the repair desk first"):
        fix = g.add("Repair desk", icon="wrench")
        g.link(sort, fix, "torn", dashed=True)
with g.scene("Every book ends on its shelf"):
    shelves = g.add("Shelves", icon="library")
    g.link(sort, shelves, "sort")
    g.link(fix, shelves)

r = tb.Report("Returns")
r.add("Press play, or step with the arrows.")
r.add(tb.figure(g, caption="How a book comes back"))
r.save("scenes.html")
```

- **The player.** A diagram with scenes has a player at the toolbar's left: play and pause (one button), Stop (back to
  scene 1), the previous and the next scene, and the counter ("2 / 3"). A level opens at scene 1, the view fitted to
  the whole level, so each part shows where it will stay. Play shows each scene for `[motion] scene` milliseconds and
  stops on the last; play there starts again from the first. While playing, previous and next stay in place, disabled.
- **The halo.** What a scene brings carries a halo while the scene shows: a thin ring in the highlight colour, its
  outline traced `[diagram] halo` ems wider; a link is drawn again in the highlight colour. Every text keeps its colour.
- **Motion.** What a scene brings comes in as it shows: a link draws itself from its source to its target
  (`[diagram] draw` ms), a node fades and grows in (`[diagram] enter`). While the scenes play, the shown scene's links
  carry dashes moving towards their target (`[diagram] flow-dash`, `flow-speed`); pause holds them still. A reader
  whose system asks for less motion sees each scene at once, and nothing flows.
- **The note.** The note band under the drawing shows the scene's note. The diagram's table (a screen reader's, and
  the CSV the download button gives) has a row for each scene, and each node says the scene it comes in.
- **Keys**, in a report, on a level with scenes: Space plays or pauses (on a node that opens a level, Space or Enter
  still opens it), Home stops, ← and → show the previous and the next scene, and ↑ ↓ or Shift with an arrow pan a
  level zoomed in. A screen reader hears "Scene 2 of 3: …" after a step, Stop or a pause, never while playing.
- **On a slide** every key is the slide's until a click in the drawing: then Space, Home and the arrows go to its
  player, a ring round it, until Escape, a click outside it or another slide.
- **Levels.** Each level has scenes of its own. Opening a level pauses the one playing; going back up finds it as it
  was left.
- **A mistake** raises `InvalidError` at once: a scene inside another, a scene that adds nothing, a blank note.

Nothing plays on its own: a reader scrolling past sees a still diagram until they press play.

## As a GIF

`g.save("returns.gif")` writes the top level's scenes as an animated GIF that loops, played as the page plays them:
the whole diagram first (a mail program that plays nothing shows it), held twice `[motion] scene` milliseconds, then
each scene for `[motion] scene`, its halo and its note, what it brings drawing and fading in and its links flowing at
`[diagram] frame-rate` frames a second. It is drawn on the diagram's ground at 144 pixels to the inch, and the same
diagram saves the same bytes.

```python
import tabard as tb

g = tb.Diagram("How a library book comes back", note="From the return box to the shelf")
drop = g.add("Return box", icon="inbox")
with g.scene("Each book is scanned and sorted by shelf mark"):
    sort = g.add("Sorting", icon="scan-barcode")
    g.link(drop, sort, "scan")
with g.scene("Every book ends on its shelf"):
    g.link(sort, g.add("Shelves", icon="library"))
g.save("returns.gif")
```

A diagram without scenes saves a GIF of one frame.

## Mermaid

A [Mermaid](diagrams-mermaid.md) flowchart or sequence is cut by markers, comments to Mermaid: what follows
`%% scene: <note>` comes in at that scene. In a flowchart a scene brings the nodes, links and subgraphs its part of the
source names first. A sequence is drawn top to bottom: its participants are there from the start, and each message,
note, frame or activation comes in the scene its source is written in. A marker in another kind raises
`InvalidError`, naming its line; a sequence without markers is a still.

```python
import tabard as tb

desk = tb.Diagram.from_mermaid(
    """sequenceDiagram
    participant Reader
    participant Desk
    participant Catalogue
    %% scene: The reader hands the book in
    Reader->>Desk: Return the book
    %% scene: The desk scans it and the catalogue answers
    Desk->>+Catalogue: Scan the barcode
    Catalogue-->>-Desk: Shelf mark 823.9
    %% scene: A receipt goes back
    Desk-->>Reader: Receipt
""",
    title="A return at the desk",
)

r = tb.Report("At the desk")
r.add(tb.figure(desk, caption="A return at the desk"))
r.save("desk.html")
```

## Everywhere else

A [PDF, PNG, SVG or Office file](diagrams-static.md) shows each level whole, with no halo, player or scene note:
byte for byte as the same diagram without scenes. A page prints the whole level too, and the download button gives it
whole.
