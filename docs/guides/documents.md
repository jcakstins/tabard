# Documents and print

The ready-made page layouts (a flyer, a price list, an invoice, social posts) are listed in [Pages](pages.md#ready-made-layouts).

A page layout without a flow is a page of its own: a business card, a postcard, a badge, a certificate, a poster.
`tb.Document` takes one such page per call, its areas filled by name, as a slide's are. Its layouts are page layouts
([the format](pages.md#the-format)); this page is about the pages and how they go to print.

## Cards, badges, posters

```python
import tabard as tb

cards = tb.Document("Business cards", brand="kits/fernhill")  # on the paper card-front is drawn for: 85 by 55 mm
for name, role in [("Ana Berg", "Harbour Master"), ("Joe Hale", "Chief Pilot")]:
    cards.page(layout="card-front", name=name, role=role, contact="+44 117 496 0123  \nhello@fernhill.example")
    cards.page(layout="card-back", company="Fernhill Harbour", line="fernhill.example")
cards.save("cards.pdf", bleed=3, marks=True)  # each card with 3 mm of bleed and crop marks
# ten of each card, so each person's cards fill an A4 sheet of their own, then its backs
cards.save("sheet.pdf", bleed=3, marks=True, sheet="a4", duplex=True, copies=10)
cards.save("cards.png")
cards.save("cards.pptx")  # to edit: a slide per card, each layout a slide layout
print(tb.Brand.load("kits/fernhill").pages["card-front"])  # its areas and what each takes
```

Built in, in every theme (a kit replaces one by a file of the same name):

| Layout | Drawn for | Areas |
|---|---|---|
| `card-front`, `card-back` | `business-card` (85 by 55 mm; scales to `us-business-card`) | the logo, `name`, `role`, `contact`; the back on the kit's primary colour: the logo, `company`, `line` |
| `postcard`, `postcard-back` | `postcard` (A6 across) | `picture` to the edges, `caption`, the logo; `message`, a rule, the stamp's place, `address` |
| `badge` | `a6` | `event` in a band of the primary colour, `name`, `role`, `organisation`, the logo, `ticket` in a band at the foot |
| `certificate` | `a4 landscape` | the logo, the document's title, `recipient`, `reason`, the document's date and the `signer` over their lines |
| `poster` | `a4`, and grows with its paper | `kicker`, the logo, `headline`, `picture`, `text`, `details` in a band at the foot |

```python
from pathlib import Path

import tabard as tb

harbour = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 20"><rect width="30" height="20" fill="#1F7A8C"/>'
harbour += '<circle cx="21" cy="7" r="3" fill="#F2C14E"/><rect y="13" width="30" height="7" fill="#0B4F5C"/></svg>'
Path("harbour.svg").write_text(harbour, encoding="utf-8")  # a picture of your own: SVG, PNG or JPEG
poster = tb.Document("Open day", format="a2", brand="kits/fernhill")  # drawn on A4: boxes and type twice as large
poster.page(
    layout="poster",
    kicker="Open day",
    headline="The harbour opens its gates",
    picture=tb.image("harbour.svg", alt="The harbour at dusk"),
    text="Boat tours, the pilots' tower and the old crane, all day.",
    details="Saturday 12 June, 10 to 4  \nFernhill Harbour, Quay Street",
)
poster.save("poster.pdf", bleed=3)
poster.save("poster.png", ppi=40)
```

An image area takes `tb.image(..., markers=[...])` too ([Reports](reports.md#numbered-markers-on-an-image)): the picture is cropped to cover the area, the markers keep their places on it, one the crop cuts off is a problem, and there is no legend (an area has no caption). Markers that crowd each other in a small area are drawn smaller, down to the brand's `minimum` type size, and reported past that.

A document is in the kit's full look: its colours, its page art. A layout's `background = "background"` is the
paper role, the kit's `[colors.<mode>] background`; `plain=True` asks for the plain look a report has by default
(`[plain]`: white paper, no page art), so that role draws white. `primary` and the other roles stay the kit's.

A layout drawn for one paper (`paper`) fits another by scaling: its boxes, its art and its text grow or shrink by as
much as both sides of the paper allow, text never below the kit's minimum. One without `paper` is drawn as it is on any.

A kit's own card is a file of the same name in its layouts folder. Its art is boxed in millimetres as its areas are, a
size may be the kit's own number in points, and a logo area may name any logo of `[logos]`. This one replaces tabard's
`card-front`:

```toml
# kits/fernhill/.tabard/layouts/card-front.toml
format = 1
medium = "page"
description = "Fernhill's card: the logo, the name at 12 pt, a short rule, the contact lines."
paper = "business-card"

[[art]]                    # a rule under the role: 6 mm in, 33 mm down, 12 by 0.5 mm
shape = "rect"
color = "secondary"
box = [6, 33, 12, 0.5]

[areas.logo]
takes = "logo"             # the kit's first logo; `logo = "<name>"` picks another of its [logos]
box = [6, 6, 30, 10]

[areas.name]
takes = "text"
box = [6, 18, -6, 7]
size = 12                  # points, at least the kit's [type.page] minimum
font = "heading"

[areas.role]
takes = "text"
box = [6, 26, -6, 5]
size = "caption"
color = "text-muted"
optional = true

[areas.contact]
takes = "text"
box = [6, -18, -6, 13]
size = "label"
align = "bottom-left"
optional = true
```

## Paper sizes

`format=` on `Report`, `Deck` and `Document`, `[page] paper` in a kit and `paper` in a page layout take one string: a
name of `tb.FORMATS`, or a size, `"85x55 mm"`, `"3.5x2 in"` or `"1080x1080 px"`; then `landscape` or `portrait` turns it
(`"a4 landscape"`). Names, each in its usual orientation (paper and envelopes upright; cards, postcards and slides across):

| Names | Standard |
|---|---|
| `a0` to `a8`, `b0` to `b8` | ISO 216 |
| `c4`, `c5`, `c6`, `dl` | ISO 269 envelopes |
| `us-letter`, `us-legal`, `tabloid`, `ledger`; `arch-c`, `arch-d`, `arch-e` (18 by 24, 24 by 36, 36 by 48 in posters) | ANSI/ASME Y14.1 |
| `business-card` (85 by 55 mm), `us-business-card` (3.5 by 2 in), `id-1` (85.60 by 53.98 mm) | custom; ISO/IEC 7810 |
| `postcard` (A6 across), `us-postcard` (6 by 4 in) | ISO 216; custom |
| `16:9`, `16:10`, `4:3` | slides 7.5 in tall: PowerPoint's Widescreen and Standard |
| `social-square` (1080 by 1080 px), `social-portrait` (1080 by 1350), `social-story` (1080 by 1920), `social-link` (1200 by 630) | the usual sizes of a post, a story and a link card |

**Pixels.** A pixel (`px`) is a point, 1/72 in: `"1080x1080 px"` is 15 in square. A PNG of a document in pixels is saved
at 72 pixels per inch when `ppi` is not given, so it has exactly its pixels (`save("post.png")` makes a 1080 by 1920 image
of `social-story`); a PDF of it is 1080 by 1920 points, and text sizes in its layouts are points, which are its pixels.
Any other format's PNG is 144 pixels per inch unless `ppi=` says otherwise.

A deck's slides: `tb.Deck(..., format="4:3")` or `"a4 landscape"`; its layouts are grids, so they fit any shape. A
report on another paper: `tb.Report(..., format="a5")`; its page layouts must fit it (`BrandError` names the box that
does not).

## For print

`save` on a report or a document takes what a print shop asks for:

- `bleed=3`: millimetres added on every side of each page (PDF, PNG, SVG); the page's ground, its art and the pictures
  and filled areas that reach the paper's edge run out to it, so a cut a little off shows no white.
- `marks=True`: crop marks at the trim, outside the bleed (PDF).
- `sheet="a4"`: the pages side by side on sheets of that format, as many as fit, sharing cut lines; the grid keeps its
  bleed at its edge (PDF).
- `duplex=True`, with a sheet: the pages are pairs, a front and its back; each sheet of fronts is followed by a sheet of
  their backs, mirrored, so each back lands behind its front when the sheet turns over its side (PDF).
- `copies=10`, with a sheet: each page (with `duplex`, each front and back pair) is set that many times, so one card fills
  a sheet of ten, with crop marks on every cut (PDF). The copies of a page follow each other, so a `copies` below the
  sheet's places puts the next card's on the same sheet (five of two cards share one sheet); set `copies` to the
  places on a sheet (ten on A4) to give each card a sheet of its own, or a multiple of it for several.

A PDF holds no trim box: tell the print shop the bleed you gave.

**The safe edge.** A print shop's cut may wander, so text and logos stay `[print] trim` millimetres (3 in the built-in
theme) inside the trim; an office printer prints nothing in the outer `[print] office` (5). `lint` names each text or
logo of a document's page nearer the trim than `trim`, and of a report nearer the paper's edge than `office`
(`page 1, area 'name': text is inside the safe edge (1.0 mm from the paper's edge; keep 3 mm clear of it)`); pictures
and filled areas may run to the edge. `save(..., show_safe=True)` draws a dashed line at that edge on every page, in a
PDF or PNG to look at (not with `marks` or `sheet`: it would print).

**A print shop's rules.** A kit may name them in `[print]`, and `lint` checks each page layout: `minimum = 8` names an
area's text set below 8 pt (a layout scaled to a small paper sets its text smaller, never below `[type.page] minimum`);
`avoid-white = true` names pure white (`#FFFFFF`) as the paper, an area's text or fill or a shape of art, for a shop that
prints white as no ink; `avoid-black = true` names pure black, for one that wants a rich black. Every font a PDF uses is
embedded; an Office file names its fonts and does not embed them.
