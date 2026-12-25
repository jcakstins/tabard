# Pages: text anywhere on a page

A page layout puts text where it must sit on the paper (an address where an envelope's window shows it, a routing box,
the fields of a form) and runs the report's content in a flow around it, onto as many pages as it needs, the later
pages in a layout of their own; without a flow it is a page of its own, a card or a poster
([Documents and print](documents.md)). It is a TOML file, as a slide layout is: areas
named, areas and art boxed in millimetres, colours by role, sizes by type element (or in points), so it takes the
brand's look in every kit.

## Ready-made layouts

Built in, in every kit: fill them, do not write a layout. Each reads in every built-in kit and both modes; its bands are
the kit's `primary`, its logo is drawn in the variant a band needs ([Bands and panels](#bands-and-panels)).

| Layout | Made with | What it holds |
|---|---|---|
| `flyer` | `tb.Document(...).page(layout="flyer", ...)` | A5: logo and `title` on a band, `picture`, `body`, `cta` and `contact` on a foot band, an optional `footer` line (a legal line, a web address) |
| `price-list` | `tb.Report(title, layout="price-list")` | the title in a band, the logo, a table that runs over pages, a `note` |
| `invoice` | `tb.Report(title, layout="invoice")` | A4, a quote or an invoice: `sender`, `recipient`, `reference`, the line items (a table with a totals row), `terms`, `payment`; `invoice-next` for later pages |
| `social-square`, `social-portrait`, `social-story` | `tb.Document(title, format="social-square")` | 1080 px wide posts: logo, `headline`, `picture`, an optional `footer` line under it |

```python
import tabard as tb

flyer = tb.Document("Beginners' course")
flyer.page(
    layout="flyer",
    title="Never tried it? Start here.",
    body="Six weeks from scratch.",
    cta="First class free.",
    contact="Book at fernhill.example",
)
print(flyer.save("flyer.pdf") or "no problems")

post = tb.Document("Open mat", format="social-square")
post.page(layout="social-square", headline="Open mat every Friday")
print(post.save("post.png") or "no problems")  # post-1.png, exactly 1080 by 1080 px

invoice = tb.Report("Invoice INV-0231", layout="invoice")
invoice.place(recipient="Ms Whitlock  \n17 Ashton Vale Road", terms="Please pay within 14 days.")
invoice.add(
    tb.table(
        [["Day pass", "12.00"], [tb.cell("Total", strong=True), tb.cell("12.00", strong=True)]],
        columns=["Item", "Amount"],
    )
)
print(invoice.save("invoice.pdf") or "no problems")
```

`tabard help flyer`, `invoice` and `social` give each as a full script. Print a layout (`print(tb.Brand.load().pages["flyer"])`) to
see its areas.

### Change a built-in layout

Copy it and edit the copy. `tabard brand init kits/acme --from tabard` writes the built-in theme into a new folder with
tabard's page layouts beside its slide layouts (`kits/acme/layouts/flyer.toml`, `social-square.toml`, `card-front.toml`,
...); a layout file of the same name in a kit replaces the built-in one in that kit. Change a box, a size or a colour
role in the copy, delete the files you do not change, and `tabard brand check kits/acme` draws each page layout.
Which logo a page draws is the layout's choice: a logo area draws the kit's first logo, and `logo = "mark"` in
its `[areas.logo]` (a name from the kit's `[logos]`) draws that one, as a business card's front wants the mark where the
full logo's tag line would be unreadably small.
A headline set in the heading font keeps its lines as close as a heading's (the kit's `[text] heading-line-spacing`),
whatever its size.

## A letter

`letter` is built in: the letterhead, the address in a DL window envelope's place, the date and references beside it,
the subject, the text, the sender's details across the foot, fold and punch marks in the margin (DIN 5008 form B's
geometry). The report's title is the subject; its date the letter's.

```python
import tabard as tb

r = tb.Report("Berth fees for 2027", date="4 December 2026", layout="letter")
r.place(  # Markdown by area; two spaces at a line's end, or a backslash, break the line
    sender="**Fernhill Harbour Office**  \n4 Quay Street  \nBristol BS1 4XX",
    return_address="Fernhill Harbour Office · 4 Quay Street · Bristol BS1 4XX",
    address="Ms A Reed  \nHarbour Ltd  \n12 Dock Road  \nBristol BS2 0AB",
    reference="Our ref: HB/27  \nYour ref: AR-114",
    company="Fernhill Harbour Office Ltd  \n4 Quay Street, Bristol BS1 4XX",
    registration="Registered in England, no. 01234567  \nVAT GB 123 4567 89",
    bank="Quay Bank  \nIBAN GB00 QUAY 0000 0000 0000 00",
)
r.add(
    "Dear Ms Reed,",
    "Thank you for your letter about next year's berth fees. We will hold the fees for the inner berths at this "
    "year's rates; the outer berths rise by 3 % from April, as the dredging of the channel is finished.",
    "Yours sincerely,\\\n\\\n\\\nAna Berg  \nHarbour Master",  # the empty lines: room to sign
)
r.save("letter.pdf")
r.save("letter.png")
r.save("letter.docx")
print(tb.Brand.load().pages["letter"])  # its areas and what each takes
```

A longer letter runs on in `letter-next`: the logo, the address's first line, the date and the page number over the
text. A kit restyles either by a file of the same name in its layouts (`[layout]`, [Brands](brands.md)), its own
company lines as each area's `text`.

## A memo with a routing box

A layout of your own, in the kit's layouts folder: the routing box is a shape of the kit's colour under a text area.

```toml
# kits/fernhill/.tabard/layouts/memo.toml
format = 1
medium = "page"
description = "A memo: who it is for and what it asks in a box at the top, its title, the text."
next = "memo-next"

[[art]]                    # the routing box's ground, in millimetres as the areas
shape = "rect"
color = "sunken"
box = [20, 20, 110, 22]

[areas.routing]
takes = "text"
box = [25, 24, 100, 15]
size = "caption"

[areas.date]
takes = "report"
show = ["date"]
box = [-60, 24, 40, 6]
align = "top-right"

[areas.title]
takes = "report"
show = ["title"]
box = [20, 50, -20, 8]
size = "heading"
font = "heading"
weight = 600

[areas.body]
takes = "flow"
box = [20, 64, -20, -25]
```

```toml
# kits/fernhill/.tabard/layouts/memo-next.toml
format = 1
medium = "page"
description = "A memo's later pages: its title and the page number over the text."

[areas.title]
takes = "report"
show = ["title"]
box = [20, 12, 120, 6]
size = "caption"
color = "text-muted"

[areas.page]
takes = "report"
show = ["page"]
box = [-40, 12, 20, 6]
align = "top-right"
size = "caption"
color = "text-muted"

[areas.body]
takes = "flow"
box = [20, 25, -20, -25]
```

```python
import tabard as tb

memo = tb.Report("Lighting the north quay", date="4 December 2026", brand="kits/fernhill", layout="memo")
memo.place(routing="**To:** the harbour board  \n**From:** operations  \n**Asks:** a decision by 12 December")
memo.add(
    "## The proposal",
    "Replace the twelve sodium lamps on the north quay with LED lamps on the same poles.",
    tb.table([["Lamps", "12"], ["Cost", "£18,400"], ["Saving a year", "£3,100"]], columns=["Item", "Value"]),
)
memo.save("memo.png")
```

## A cover sheet

Fixed labels are areas with text of their own (`text`); the values are placed.

```toml
# kits/fernhill/.tabard/layouts/cover-sheet.toml
format = 1
medium = "page"
description = "A transmittal cover sheet: the project's facts in labelled fields, then a note."

[areas.title]
takes = "report"
show = ["title"]
box = [20, 25, -20, 16]
size = "title"
font = "heading"

[areas.project_label]
takes = "text"
text = "Project"
box = [20, 50, 35, 7]
color = "text-muted"

[areas.project]
takes = "text"
box = [55, 50, -20, 7]

[areas.issued_label]
takes = "text"
text = "Issued"
box = [20, 58, 35, 7]
color = "text-muted"

[areas.issued]
takes = "report"
show = ["date"]
box = [55, 58, -20, 7]

[areas.body]
takes = "flow"
box = [20, 75, -20, -20]
```

```python
import tabard as tb

sheet = tb.Report("Drawings for review", date="4 December 2026", brand="kits/fernhill", layout="cover-sheet")
sheet.place(project="North quay lighting")
sheet.add("Six drawings for the board's review, with the lamp schedule.")
sheet.save("cover-sheet.pdf")
sheet.save("cover-sheet.png")
```

## The format

| Key | What it is |
|---|---|
| `medium = "page"` | a page layout; without it, a slide layout ([Decks](decks.md)) |
| `next` | the layout of the pages after the first; default: itself |
| `title` | `plain`, `band` or `cover`: the first page opens its flow with the report's title block, as a report's own pages do ([Reports](reports.md)); default: none |
| `paper`, `background` | a layout without a flow (a document's page): the format it is drawn for, scaled to another; its ground, a role (`background`: the paper, white in the plain look) or `#RRGGBB` |
| `[[art]]`, `kit-art` | shapes (`shape`, `color`) and pictures (`asset`: a file of the kit, or `{ on-light = ..., on-dark = ... }`, the one the page's ground needs) under the areas, each boxed as an area is (`box`, below), at an `opacity`, a picture with a `fit` (`cover`, the default, or `contain`); it may run off the edge, into a bleed, but not lie wholly off; the kit's `[art] page` under them unless `kit-art = false` |
| `[areas.<name>]` | `takes`: `text` (Markdown, by keyword to `place` or `page`), `image` (`tb.image`), `logo` (the kit's first, or the one `logo = "<name>"` names from `[logos]`; in the variant its ground needs, as large as its box holds), `report` (`show` the document's `title`, `subtitle`, `author`, `date`, `page`: its number), `flow` (one area at most: where a report's content runs; none: a document's page) |
| `box = [left, top, width, height]` | millimetres from the paper's top-left; a negative left or top counts from the right or bottom edge, a negative width or height reaches that far from it, so one file fits A4 and US Letter; a flow without one runs in the kit's margins |
| `edge = "top"` or `"bottom"` | a `text`, `report` or `logo` area with no box: in the line in that margin, at its start, its middle (`align = "center"`) or its end (`"right"`); text in `[running]`'s size and colour, a logo `[space.page] logo` tall |
| `align`, `size`, `color`, `font`, `weight` | where the text sits in its box, its type element or a size in points (`size = 12`; at least the kit's `[type.page] minimum`), role (or `#RRGGBB`), font role, weight (default: the kit's heading weight in the heading font, else 400) |
| `fill` | a document's page: a role or colour behind the area, its text inset by `[space.page] band` (5 mm in the built-in theme; a kit sets its own); see "Bands and panels" |
| `optional`, `text`, `lines` | a text area the report may leave empty; its own text (a label, a kit's address; then optional); how many of its text's first lines it shows (`letter-next`'s address) |

Checked when the kit loads: at most one flow; every box on the layout's paper (its own, else the kit's), and each piece
of its art with a part on it and not in shares (every value from -1 to 2, as art was boxed before millimetres: the
message gives the box in millimetres on that paper); each size in points at least the kit's minimum for a page; each
logo an area names one of
`[logos]`; text readable on the ground or the fill it sits on; the flow's left, width and foot the same on the
first and the later pages (Word keeps one set of margins), its top not above theirs; `next` names a page layout. Checked
when a report takes the layout (so a kit loads whatever tabard's own layouts it never uses): every other area with a
box, and every shape of the layout's own beside the flow (not under it), at least the page's gap (`[space.page] gap`)
from the flow's box; a text in a margin's line holds lines (paragraphs, headings), not a list, a quote or a code block,
which Word's header cannot hold (`place` refuses one). A text that does not fit its area, or its margin's line, is a
`lint()` problem naming the page and the area.

`print(brand.pages["card-front"])` lists a layout as tabard reads it: each area with what it takes, its box in
millimetres, its size by name and in points in that kit (or its own points), and where `align` sets it; the paper it is drawn for; its art.

**`align`**, where an area's content sits in its box (measured on the rendered page):

| `align` | Down | Across |
|---|---|---|
| `top-left`, `top`, `top-right` | at the top | left, centred, right |
| `left`, `center`, `right` | at the optical middle, a little above the centre | left, centred, right |
| `bottom-left`, `bottom`, `bottom-right` | at the foot | left, centred, right |

An area in a margin's line (`edge`) takes `left`, `center` or `right`: its start, middle or end.

**Pictures and art.** A picture keeps its shape, never stretched. An image area's picture, and a piece of art's,
covers its box, centred, what reaches past it cut off: give a picture of about the box's shape. Nothing reports the cut, so a figure (a chart, a table drawn as a picture) is made at the box's own ratio (`figsize` of the box's width and height). A piece of art with
`fit = "contain"` is drawn whole instead, at its own shape, centred in its box (its SVG needs a `viewBox`): for a logo or
a mark in a box of another shape. It is a choice of each piece of a layout's `[[art]]`, not a rule for every SVG: a kit's
own art (`contours.svg`, a pattern) covers a large box on purpose. A logo is drawn whole,
as large as its box holds, where `align` puts it (`center` centres it); a logo area draws the kit's first logo, or the
one its `logo` names from `[logos]` (`logo = "stacked"`), in the variant made for the ground under it (`on-dark` on a
dark one). So in PDF, PNG, SVG, a document's HTML pages, Word and PowerPoint; a report's web page sets an image area's
picture in its text, at its own shape, and LibreOffice shows a kit's PNG or JPEG art whole, squeezed into its box.

A page layout has one unit: a piece of `[[art]]` is boxed in millimetres as an area is (a negative left or top from
the far edge), scales with the layout, and may run off an edge, cut at it. A slide layout's art, and the kit's own
`[art]` in `tabard.toml`, are boxed in shares of the slide or the paper; a layout file's `medium` says which. With
`save(..., bleed=3)`, art and pictures that reach an edge run out into the bleed.

## Bands and panels

A band is a rectangle of `[[art]]` under the areas that sit on it (it may run off the edge into a bleed). Name its colour
and its text's by role (`primary` under `on-primary`): they follow the kit's modes, so a kit whose dark mode sets
another `primary` changes the band and its text together.

```toml
# kits/fernhill/.tabard/layouts/notice.toml
format = 1
medium = "page"
description = "A notice: the logo and a headline on a band, the details under it."
paper = "a5"

[[art]]                    # the band, from the top edge
shape = "rect"
color = "primary"
box = [0, 0, 148, 50]

[areas.logo]               # on the band: drawn in the variant the band needs (on-dark on a dark one)
takes = "logo"
box = [10, 10, 60, 14]

[areas.headline]           # on the band: checked on it, not on the paper
takes = "text"
box = [10, 28, 128, 14]
color = "on-primary"
size = "heading"
font = "heading"

[areas.details]            # on the paper
takes = "text"
box = [10, 60, 128, 60]
```

- **A logo** is drawn in the variant the ground under it needs: the topmost rectangle of art, or filled area drawn
  before it, that holds the logo's whole box; else the page's `background`. A picture under it is not read for colour.
- **Text** is checked (4.5:1, in each of the kit's modes) on its own `fill`, else the topmost rectangle of art that
  holds its whole box, at that art's `opacity` over the page's `background`, else the `background`. A band that holds
  only part of a text's box is not under it: the text is read on the paper.
- **`fill`** is the other way to make a band, on a text area of a document's page: it colours the area's own box, and
  the text sits in from its edge by `[space.page] band` (5 mm in the built-in theme; a kit sets another, so a 10 mm
  strip can hold a line of small text with `band = 2`). A band of art has no inset: the area's box is the text's.
- A report's layout (one with a flow) has bands of art only: its content is set on the paper.

## In each format

- **PDF, PNG, SVG**: each area at its box on each page, those at an edge in the line in that margin; the flow in its
  box. A document: a page per `page` call. The kit's corner logo (`[page] logo`) sits on a layout in the kit's margins (a flow without a box) that has no
  logo area of its own.
- **Word**: the content is the document's text, in the brand's styles. Each area is a text box (its text aligned
  across and down as the area sets it) or a picture, anchored to the page at its box: the first page's in the text,
  the later pages' in their header. The areas at an edge are the header's or the footer's line, each of an area's
  lines at its start, middle or end, a logo a picture in it.
- **HTML**: no pages: the first page's areas over the flow come before the title block and the text, in reading
  order, those under it after; a margin's line, on any page, once, its texts and logos in a row at its start, middle
  and end: a header's first, a footer's last, as the page's footer. The later pages' other areas, and the report's
  facts in a margin (a page number, a running title), are for paper. The first page's `[[art]]`: a band that holds an area
  is a full-width block behind that area, in each mode's colour; the rest is drawn once, from the top, at the page's width.
- **A document**: PDF, PNG, SVG; HTML (each page drawn as it prints, in every mode, its text for screen readers); and
  PowerPoint (a slide per page at its size, each layout a slide layout, each area's text in a placeholder; no bleed,
  marks or sheets: those are the PDF's).
