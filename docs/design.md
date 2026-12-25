# tabard: design

Stage: product. The source of truth for what tabard is and how it is built. Reasons for single choices:
[design-decisions.md](design-decisions.md).

## What it is

A Python library that puts your brand on every page, slide, chart and diagram, from a few lines of Python. Written for
AI agents first (they write the scripts), people second. A brand is a portable folder anyone can make (colours, fonts,
logos, assets); every output follows it.

**The end goal is visually stunning output.** Every rule below serves it. A stock-looking chart, a blurry figure or
text set too small is a defect.

## Goals

- One script gives PDF, PNG or SVG pages, a standalone HTML file, editable PowerPoint and Word, each in a light or a
  dark mode.
- `pip install tabard` and nothing else: wheels only, no browser, Node, JVM or system packages. The core has no
  dependency; charts and diagrams (V8), matplotlib and the browser check are extras.
- A small API an agent learns from `help()` and one reference page. A wrong argument raises at once, naming the
  allowed values and the closest one.
- Brand kits anyone can make and share. A kit that fails a check cannot be used, and the error says why.
- Charts and diagrams drawn in the brand, vector, with real text. Diagrams laid out automatically (nested boxes,
  labelled orthogonal links, left-to-right or top-down); Mermaid diagrams of every kind drawn by Mermaid in the brand.
- Agents check their own output: `lint()` returns problems (a slide that overflows, a table wider than the page,
  overlapping diagram nodes and labels, text that would fall below the brand's minimum size) with the page, slide or
  node; PNG pages to look at; `tabard check` names what overlaps, is cut or fails axe-core in saved HTML, in every state of
  its live diagrams and, in a deck, with the notes and with the overview of all slides shown.

## Non-goals (first version)

Reading Office files back in: tabard writes PowerPoint and Word, it does not edit them.

## Anti-goals (a failure even if it works)

- A heavy install.
- Many one-off layout methods an agent has to memorise.
- A brand value (a colour, a font, a size, a name) anywhere outside a brand kit.
- A size the caller has to set.
- A silent layout fix: a problem is reported, never hidden.
- The engine showing through: no Typst, ELK or JavaScript type or string in the public API.

## Usage: these scripts are the API

They live in `examples/`, run in CI as acceptance tests, and must report no problems.

### Report

```python
import tabard as tb

r = tb.Report("Wrenfield Sync: Q3 2026 reliability review",       # examples/report.py, shortened
              subtitle="Availability, incidents and what changes next quarter",
              author="Site Reliability Engineering", date="October 2026",   # a date shows only when given: no clock
              brand="fernhill")          # a kit folder or name; omitted: TABARD_BRAND, a tabard.toml above, else tabard
                                         # plain (default): the kit's [plain] look, for print; plain=False its full one
                                         # title_block="plain"|"band"|"cover": the opening, over the kit's [page] title
r.summary(                               # first, under the title, whenever called; a page of its own after a cover,
                                         # else the report runs on under it; lint names one that runs over
    "Every month kept the objective; August spent **90 %** of its error budget.",   # a string is Markdown
    tb.metrics(tb.metric("99.96 %", "availability", change="+0.03 pt"), tb.metric("4", "incidents", change="-2")),
    tb.note("Cap client retries before the December release.", kind="warning", title="Watch"),
)
r.add(                                   # the report proper, from the next page
    "## Availability by month",
    "Minutes in which 99 % of requests succeeded. See [the method](#method).",
    tb.table(months, caption="Availability and error budget"),   # list of dicts, lists with columns=, or a DataFrame
    tb.columns(tb.card("Limit retries", "..."), tb.card("Rotate keys", "..."), tb.card("Warm caches", "...")),
    "## Method {#method}",
    "...",
)
problems = r.save("out/review.pdf")                     # the suffix picks the format: .pdf .png .svg .html
r.save("out/review-dark.pdf", mode="dark")              # fixed outputs take a mode; light by default
r.save("out/review.png")                                # pages to look at: review-1.png, review-2.png, ...
r.save("out/review.html")                               # one web page: both modes, the reader's setting first
r.save("out/review.docx")                               # Word: native text and tables, Word's own pages
assert r.lint() == []                                   # save() returns the same problems
```

### Deck

```python
d = tb.Deck("Q3 platform review", author="Platform team", date="October 2026", brand="fernhill")   # format="16:9"
d.slide("Q3 platform review", layout="cover", subtitle="What we shipped and what is next",
        notes="Welcome; thank the storage team.")   # a layout of the brand ("Layouts"); the cover shows the author, date
d.slide("Reliability", layout="chapter")                # its number and title, large
d.slide("Error budget is back in the green",            # the title states the takeaway; layout "slide": items below
        tb.metrics(tb.metric("99.95 %", "availability"), tb.metric("-62 %", "pages")),
        "Most of the gain came from the retry fix.")
d.slide("How an alert reaches on-call", diagram, "One rota sees every page first.", notes="Speaker notes")
d.slide("Three options", tb.columns(tb.card("Keep", "..."), tb.card("Replace", "..."), tb.card("Wrap", "...")))
d.slide("We retire the legacy queue by March.")        # nothing but a title: layout "headline", large
d.slide("Questions?", layout="end", subtitle="platform@example.com")
d.save("out/deck.pdf"); d.save("out/deck.png"); d.save("out/deck.html"); d.save("out/deck.pptx")
assert d.lint() == []                                   # an area whose content does not fit is one problem naming it
```

A deck's `format` is any (`"4:3"`, `"a4 landscape"`; "Formats", below): a slide layout is a grid, so it fits any shape.
Every slide takes `notes=` (Markdown; the HTML file and PowerPoint show them). `lint()` names an area that overflows
once, with what it needs and has (`slide 3 'Error budget...', area body: content overflows its area (needs 714 pt, has
400 pt)`); content that runs onto another page is `content overflows the slide`.

Blocks are functions (the types they return, `tb.Note`, `tb.Metrics`, `tb.FigureBlock` and so on, are exported for annotations only): `tb.note(text, kind="info"|"success"|"warning"|"danger", title=)`, `tb.metric(value, label,
change=)`, `tb.metrics(*metrics)`, `tb.card(title, text)`, `tb.columns(*items)`, `tb.table(rows, columns=, caption=)` (a cell set apart: `tb.cell(text, tone=, strong=)`; the tones are `[table]`'s colours),
`tb.figure(source, caption=)`, `tb.image(path, alt=, caption=)` (alt required), `tb.page_break()` (a report's: what
follows starts the next page, weak as Typst's; refused in columns and on a slide, and a summary it runs over is a
problem). A Markdown hard break (two spaces or `\` at a line's end) is a line break in every output. Every value is shown as written (a
table cell is `str(cell)`): format a number as it should read, `f"{units:,}"` for 18,400. Documents take them:
`r.add(*items)`, `d.slide(title, *items)`. A plain string is Markdown (headings, emphasis, lists, links, code, quotes, rules; `{#id}`
at the end of a heading names it for links, other braces stay text; raw HTML stays literal text), so headings and
lists are not blocks. In a row (`tb.columns`, `tb.metrics`) every box is as tall as the tallest, which grows with its
content: text is never cut at a box's edge. A slide places its items: one fills the body; exactly one figure or image
with only Markdown beside it sits side by side with the text, in the order given, the figure taking `[slide]
figure-share` of the width; anything else is stacked; `tb.columns` sets columns explicitly. A body shorter than the
room under its title sits at `[slide] body-position` in it (the theme sets it a little above the middle, its optical
centre), and on a slide the shorter column of a row sits at the same place in the row; a figure that fills the room
(alone, or in columns that are the slide's one item) is drawn for the room's height as well as its width, less its
caption. A display equation is the slide's focus: set at `[slide] equation-size` (the theme: the heading size), not the
body's.

**Citations and numbering are shared, by composition.** `Deck(..., bibliography=, citation_style=)` takes them as `Report`
does, and `[@key]`, `label=`, `@fig:name` and `tb.references()` mean the same. No document type owns the logic and none
inherits it: `refs` works on any sequence of blocks (`bibliography_of` reads the two arguments, `resolve` numbers,
cites and lists), and a document type calls it. A `Report` hands it its flow; a `Deck` hands it every slide's blocks in
order and puts the result back (`Slide.rewritten`) when it is laid out, so a slide is numbered in the deck. What a type
adds is its own: a deck splits a `references()` slide into as many as its list needs (the slide's title is the heading;
`resolve(titled=True)`), and refuses the footnote, `@sec:` and a citation in a title, notes or footer. A `Document`
refuses all of it today (pages without a flow); giving it the same is a call to `resolve` and no new code in `refs`.

### Document: pages of their own

```python
cards = tb.Document("Business cards", brand="fernhill")           # format: the first page layout's paper, else the kit's
cards.page(layout="card-front", name="Ana Berg", role="Harbour Master", contact="ana@fernhill.example")
cards.page(layout="card-back", company="Fernhill Harbour")       # a page layout without a flow, filled by name
cards.save("out/cards.pdf", bleed=3, marks=True)                 # print: 3 mm bleed, crop marks
cards.save("out/sheet.pdf", bleed=3, sheet="a4", duplex=True)    # ten to an A4 sheet, each back behind its front
cards.save("out/cards.html"); cards.save("out/cards.pptx")       # to look at; to edit
```

A page layout without a flow is a document's page: a card, a badge, a certificate, a poster ("Page layouts", below).
`Document.page(layout=, **areas)` checks its areas at once, as `Deck.slide` does; `report` areas show the document's
facts. Saved as PDF, PNG, SVG (`bleed`), PDF only for the press (`marks`, `sheet`, `duplex`), HTML (each page drawn as
it prints, every mode, its text for screen readers) and PowerPoint (a slide per page, at its size).

**Formats.** A paper or a slide is one string everywhere (`format=` of `Report`, `Deck`, `Document`; `[page] paper`; a
page layout's `paper`): a name of `tb.FORMATS` (ISO 216 A and B, ISO 269 envelopes, ANSI/ASME letter, legal, tabloid,
ledger and the ARCH posters, business cards, ID-1, postcards, 16:9, 16:10 and 4:3 slides 7.5 in tall) or `"W x H mm"`
or `"in"`, then `landscape` or `portrait` to turn it. `formats` reads it.

**For print.** `bleed` grows every page by that many millimetres on each side, the ground, the art and the pictures and
filled areas at the paper's edge running into it (Python moves every box; the templates know nothing of it). `marks`
and `sheet` set the PDF's pages for the press in a second Typst pass (`outputs/press.typ`), the first PDF's pages placed
as PDF images (vector, their text and fonts kept): one page a sheet with room for marks, or as many as fit on the sheet
in a centred grid, abutting so one cut parts two, the grid's edge keeping its bleed; marks on every cut line outside
the bleed; `duplex` mirrors each sheet of backs left to right. A report takes `bleed`, `marks` and `sheet`; a deck none.

**The safe edge** (`[print]`, millimetres): `office`, how far in from the paper's edge an office printer prints, and
`trim`, how far inside the trim a print shop wants text. `lint` names each text or logo nearer the edge than its
document's distance (`office` for a report: its areas at a box, and its flow's margins, where its running lines and
corner logo sit; `trim` for a document's page: its areas at a box, a filled one's text by its inset), naming the page or
layout and the area; pictures and grounds may run to the edge. A plain report's title band stops at `office` from the
paper's edges (the full look runs it edge to edge). `save(..., show_safe=True)` draws a dashed line at the edge in
`[print] guide`'s colour on every page of a PDF or PNG, over everything (`report.typ`'s foreground); refused with
`marks` or `sheet`.

**A print shop's rules** (`[print]`, each off in the built-in theme): `minimum`, the smallest size in points an area of a
page layout may print at; `avoid-white` and `avoid-black`, pure `#FFFFFF` or `#000000` as a page layout's paper, an area's
text or fill, or a shape of art. `lint` names each, by page or layout and what. Embedded fonts need no rule: Typst embeds
every font a PDF uses (a test reads each built-in theme's PDF).

### HTML

- **A report** is one web page: semantic HTML that reflows, the PDF's type scale, spaces and measure set in the
  reader's own text size (the body at their default, every other size in proportion), figures inline as SVG with real
  text, images as data URIs with their alt text. Nothing loads from the network. Every table, a figure's hidden data
  table too, has a quiet "Download CSV" link under it: the file in the link (a `data:` address, no script), a cell a
  spreadsheet would run as a formula made text (`drawing.as_csv`), never printed. A deck's tables are part of its
  slides' pictures: no link.
- **A deck** is one file to present from: each slide drawn as vector SVG from the same layout as its PDF page, in
  layers (its ground, then each area of its layout, a body item by item) that fade in and rise a little, one after
  another, when it opens (`[motion]`; with `prefers-reduced-motion` set, nothing moves). A visually hidden text copy of each slide serves screen
  readers and search. A quiet bar of icon buttons (Lucide, inline; each has an `aria-label` and a tooltip with its key)
  sits under the slide: first slide, previous, "3 / 9", next, all slides; then speaker notes, light or dark, full
  screen. Keys: → ↓ Space Enter PageDown next, ← ↑ Backspace PageUp back, Home first, End last, O all slides (an
  overview of every slide, small: click one, or move with the arrows and press Enter, to go there; Escape closes), N
  notes, F full screen, D light or dark; `#3` in the address opens slide 3.
- **Modes:** `save(path)` carries every mode the brand has and a switch, opening in the reader's
  `prefers-color-scheme`; `save(path, mode="dark")` carries the dark mode only, with no switch.
- Scripts and stylesheets ship as package files (`outputs/*.css`, `*.js`) and are inlined when a page is written;
  every colour, size and space in them is a custom property generated from the resolved styles.

### Office: PowerPoint and Word

`d.save("deck.pptx")` and `r.save("report.docx")`, in one mode each (`mode=`, light by default), editable in
PowerPoint, Word, Keynote and Pages. A deck has no `.docx` and a report no `.pptx`. The file is built from what the
PDF is built from: the brand becomes the Office theme, the deck's layouts its slide layouts, text and tables native
objects, figures pictures. A file is written, never read back.

**The theme** (both formats). Colour slots: `dk1` text, `lt1` background, `dk2` text-muted, `lt2` sunken,
`accent1`–`accent5` the first five `series` colours (repeated when there are fewer), `accent6` secondary, `hlink` the
`[text]` link colour, `folHlink` text-muted, in the saved mode. A colour equal to a slot's is written as that slot, so
re-theming the file reaches it; any other is written as it is. The major font is the heading font, the minor the body
font. A weight is named by its face's legacy family (name ID 1, "Figtree SemiBold") with the bold flag where that face
is its family's bold; italic is the italic flag. Fonts are named, not embedded: a reader without the kit's fonts sees
the app's substitute, after a warning. Keynote 14.2 sets Helvetica; Pages 14.2 Helvetica for the body family and
Times-Roman for a semibold or mono face, and ignores a font table's family, pitch and panose (tried), so the file
gives no fallback hints.

**PowerPoint.** Boxes are the ones Typst measured for the PDF (pt × 12700 = EMU), text set with zero insets and no
autofit, line and paragraph spacing in points from the brand's. A placeholder at a box of its own carries its geometry
(a rectangle): Keynote drops one with a place and no geometry, though PowerPoint inherits its layout's. A slide's
placeholder is a leading taller than Typst's text (cap height to the last baseline), as Office's lines at an exact
spacing take their whole pitch: Keynote shrinks a placeholder's text to fit its box. An area's text box is at least as
wide as its widest word and a digit more: a reader breaks a word its box cannot hold, where Typst lets it run past.

| tabard | PowerPoint |
|---|---|
| the deck | one master: the background, the title and body text styles |
| every layout of the brand | a slide layout (`deck.sample` fills each with sample content, as `brand check` does, so a slide added in PowerPoint has the kit's layouts): its background, the kit's and its own art (shapes, pictures, at their opacity), the logo (a picture), the number (a slide-number placeholder, right-aligned, as wide as the deck's widest number and a digit more), and a placeholder per area at the sample's box: `title` title, `text` and `deck` body, `body` object, `image` picture |
| a slide | the layout's placeholders at this slide's boxes (`auto` rows differ per slide); fills, rules and veils as shapes |
| a `metrics` area | each number's value and its label two text boxes where Typst set them (one placeholder cannot hold them side by side; readers place lines of two sizes in one box differently) |
| an `image` area | its picture placeholder filled and cropped to its box (to the slide's edge where it bleeds; rounded or circle geometry) |
| a body | its first text item in the body placeholder; every other item a shape at its box |
| text | paragraphs and runs: headings, bullets and numbers by level, quotes, code (mono), links (a `#id` jumps to its slide), strong and emphasis |
| a table | `a:tbl` with the column widths and row heights Typst set; header fill, stripes and rules on its cells; top and bottom margins each half a leading short of the inset (`ooxml.cell_margin`), as an Office row holds whole lines |
| a note, card, metric tile | a rounded rectangle with its text; columns: each item at its box |
| a figure, an image | a picture; its caption a text box |
| notes | the slide's notes page |
| a document's page | a slide at its size; its page layout a slide layout (its ground, art, the logo; a placeholder per text and image area where the first such page put it), each area's text in its placeholder, a filled area's colour a shape behind it; a box a leading taller on the side away from where its text sits (Office sets each line in its whole pitch); no bleed, marks or sheets |

**Word.** Word lays the report out itself: the flow and the styles are tabard's, the pages Word's.

| tabard | Word |
|---|---|
| the element styles | a paragraph style per look, each naming its fonts and holding the space above it: Normal, Title, Subtitle, Byline, Heading 1–6, List Bullet and List Number (with their numbering), Quote (`[quote]`, its rule and indent), Bibliography (`[references]`: the size; a numbered entry has its own indent and tab stop, as wide as its list's widest number, the number's own colour on its run; an author-date entry a hanging indent when the kit says), Code, Caption, Table Text, Table Heading, Note Title and Text, Card Title and Text, Metric Value and Label, Header, Footer; character styles Hyperlink and Code Char; the table style Brand Table (header row, rules, stripes, cell margins). Every paragraph names its style; a run carries only what differs from it (strong, emphasis); a paragraph keeps its spacing too (a reader may ignore a style's); lines at least Typst's pitch apart, never exactly (an exact line cut text a user set bigger). LibreOffice sets a line no shorter than its face's own (`hhea` ascender to descender: a heading's tight spacing gives a shorter pitch), its baseline the descender above its foot, where Typst's line is cap height to baseline: each space runs from what reaches under the baseline over it, and a box's, a row's and a band's margins take up the rest, so the lines fall where Typst's do; no `contextualSpacing` (Pages and Quick Look ignore it). What Typst keeps on one page holds together: the title block, a quote, a code block and a caption keep their lines (in the paragraph and its style), a quote's paragraphs and a picture or a table's last row over its caption keep with the next, a box's row (a note, a card, a metric tile, on its own or among columns) does not split. A drawing is at least a point a side (Quick Look leaves out a thinner one: art's hairlines are padded). A list is Word's own numbering (bullets, and a decimal list per numbered list, counting from its start number) |
| `[page]` | the paper and margins; the background colour (none for white paper, a plain report's); each page layout's areas at an edge (the running text, from page 2 on the brand's own pages) as the header's and footer's line; the logo in its corner; the kit's page art behind the text, anchored to the page |
| the title block | Title, Subtitle, a line for the author and date; `band` shades them in `[cover]`'s colours, margin to margin, its margins taking back Word's lower first baseline and taller lines (the rule over the title sits higher where the cell's space cannot hold the difference: 6 pt in the `tabard` theme); on the paper, the space under the block takes it back as far as it can; `cover` is a section of its own, the title block at its foot (a line of body text above it: Pages sets the section's last paragraph taller than its exact line), its first-page header holding its ground over the whole page, its art and the logo in the variant that ground needs |
| a table | the column widths `pages` set, a header row repeated on each page, header fill, stripes and rules on its cells; margins that set each row's baseline where Typst's is, less the rule over a row |
| a note, card, metrics, columns | a one-row table: a shaded, bordered cell per note, card or tile, among columns too (LibreOffice moved or split a box in a table of its own); a borderless cell per other column, at its width |
| a figure, an image | an inline picture at its drawn size, its caption in Caption |
| a page layout's areas | drawings anchored to the page at their boxes, in front of the text: a text box (aligned across and down as the area is; its text in a style of its own, "Letter Address") or a picture (a logo, an image); the first page's, and its art, in the text's first paragraph, the later pages' in their header; not frames (`w:framePr`: Pages ignores their place). The section's margins are the later pages' flow; the first page's lower start is the space before an empty paragraph after that one (Quick Look sets an empty line of any height as a line of text; Pages drops the space before the document's first paragraph). The first block of a flow with no title block over it has no space above, as in Typst. Each line of a running line holds its tab, so an area's every line at the end sits there |
| links | external links; a `#id` link to a bookmark on its heading |

**Pictures.** A figure is the SVG drawn for the PDF, its text turned to outlines with the brand's fonts only, so it
needs no font, and a PNG fallback rendered from that SVG (`engine.picture`): Office 2019 and later show the SVG, older
Office and Apple's renderer the PNG. An SVG image, a logo and SVG art go the same way, art faded to its opacity and
cropped to its box in the SVG and the PNG themselves (LibreOffice ignores `alphaModFix` and a crop on an SVG); a PNG
or JPEG image goes in as it is.

**Lost**, documented on `save`; not problems, since a script can do nothing about them:
- Line places are measured in LibreOffice, which reads a face's `hhea` ascender and descender; a reader that reads other
  metrics (`usWin` is taller than `hhea` in some kits' faces) sets taller lines. What follows a plain title block
  sits lower than Typst's where the space under the block cannot take all of the difference back (up to 10 pt:
  moraine).
- Exact line breaks: Office sets the text itself in the same boxes (lines may move a few points), and with a font
  missing, in another face.
- The PDF's pages in Word, which paginates itself.
- What a figure holds: it is a picture, its data and text not editable (no native charts); live charts and a
  diagram's tooltips and levels are HTML's.
- In slide text, a code block's fill and a rule.
- Re-theming beyond the 12 slots; the other mode (one per file).
- Contrast and fit, once someone edits the file.

**Checked.** Every file keeps the rules a reader once tripped on: one table, `RULES` in `tests/outputs/test_ooxml.py`,
over every built-in theme, mode and look, a document's pages too (a reader's new failure is a new row).
`tools/check_office.py render` (`poe full`, CI) has LibreOffice draw each theme's deck, report (one opening with a
band, its summary running on into the body) and documents (cards, a badge, a certificate) and holds the result to
tabard's PDF: the same pages,
grounds and colours, every word on its page, drawings where tabard draws them; a slide's words also within their own
height of the PDF's place and size, its drawings within a line. A Word page flows (its lines fall where the reader sets
them), so its words are held to their page, not their place. `check_office.py unchanged BASE`, when a change touches an
Office writer, runs the examples with the tree and with the tree whose changed writers are BASE's (BASE needs no build: a change to the Rust core or to a layout is on both sides, so
only the writers' own effect shows) and holds the PDF, PNG and HTML to what a reader sees: a PDF to the render check's
rules for a slide, a PNG page to 0.05 % of its pixels, an HTML page to its visible text and its elements' nesting (bytes
may differ between two versions; one version gives the same bytes for the same input).

**Where it lives.** `outputs.pptx` and `outputs.docx`, side by side, over `outputs.ooxml` (the package: parts, content
types, relationships, a zip with fixed dates and system; the theme; font names; pictures). `pages` says where everything landed
(`Pages.placed`, a report's blocks; `Pages.laid`, a deck's slides as their areas, with the number's and logo's boxes),
with each figure's drawing and each table's widths, so a writer neither runs Typst nor draws a figure again.

### Diagram

```python
g = tb.Diagram("How a library book comes back", flow="right")     # or flow="down"; without, right unless only down reads
drop = g.add("Return box", icon="inbox")                            # icons: plain Lucide names, or the kit's [icons]
with g.box("Back room"):
    sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode", highlight=True)
    fix = g.add("Repair desk", detail="glue and tape", icon="wrench")
shelves = g.add("Shelves", icon="library")
g.link(drop, sort, "scan", highlight=True)                          # the main path, in the brand's highlight colour
g.link(sort, shelves, "sort", highlight=True)
g.link(sort, fix, "torn", dashed=True)                              # arrow=False: a link with no direction
g.link(fix, shelves)
g.save("out/returns.svg", mode="dark")     # standalone SVG, its font inside; PDF/PNG through a document: tb.figure(g)

flow = tb.Diagram.from_mermaid("flowchart LR\n  web[Web app] --> db[(Orders DB)]")   # Mermaid draws it: tabard[mermaid]
flow = tb.Diagram.from_mermaid(source, title="Orders", inside={"api": api}, tooltips={"db": "Nightly backup"})
```

A diagram is a `Figure`: a document draws it for its slot with `draw(brand, mode, medium, width_pt, height_pt)` (the
height where the slot has one, else None; a report's figure taller than a page, a page's room). Too wide or too tall,
it scales down; once its smallest text would fall below the brand's minimum for that medium, it still draws and reports
one problem naming it. Without a `flow`, it runs right,
or down where only that keeps its text at the minimum or above (where neither does, the way that keeps it larger); a
flow given is kept. A diagram with no links has its rows in the order added (ELK's rectpacking); where ELK's own rows
would fall below the minimum, they wrap to the slot's width instead, so it grows taller.

**Mermaid (experimental).** `from_mermaid` hands the source to Mermaid 12.4.1 (`mermaid`, through `engine.render_mermaid`:
the `[mermaid]` extra) and draws what Mermaid draws, of any kind, in the brand: `mermaid.config` maps `[diagram]` and
`[chart]` to Mermaid's config, every key it sets secure against the source; every kind's text takes the brand's sizes. The result is a `Diagram` whose one level Mermaid draws:
documents, levels, the frame and the table work as for tabard's own; `add`, `box` and `link` refuse it. Its `inside`
and `tooltips` give nodes, by Mermaid id, a level to open and a tooltip, with `add`'s checks; the nodes of eight kinds
are found (`mermaid.NODES`), an id that is none is refused, naming the closest. Icons are Mermaid's syntax, `lucide:`
and `kit:`, checked when drawn. A direction the source names is kept; text below the minimum is reported.

**A kit's own icons.** A node's `icon` is a Lucide name or a name of the kit's `[icons]` (`hub = "icons/hub.svg"`, or
`{ on-light = ..., on-dark = ... }` as `[logos]`); where both have a name, the kit's is drawn, the brand deciding the
look. The name is checked when the diagram is drawn, the brand known: a name in neither set raises, naming the
diagram, the node and the closest name of both. A kit's icon is SVG with a view box and no `<style>` (checked at load);
drawn into the diagram's own SVG, so it reaches every output a Lucide icon does, as a still drawing (the filter every
SVG in a page passes, `drawing.still`), its ids its own, with no class, data or title. One that names no colour of its
own (each fill and stroke `currentColor`, none or left out) is a glyph in the node's icon colour (the highlight's on a
highlighted node); one with colours of its own keeps them, in the variant the icon tile's ground needs. It is as tall
as a Lucide icon; a wider one (a wordmark) keeps its proportions, its tile and node as much wider.

**Live in HTML.** Every diagram in an HTML page is live; there is nothing to switch on.

```python
api = tb.Diagram("Inside the payment API", note="Each request is checked at the gateway first")   # note: HTML only
...
pay = g.add("Payment API", icon="server", tooltip="Stateless; scaled on queue depth.", inside=api)
g.link(shop, pay, "HTTPS", tooltip="mTLS between services")
```

- `tooltip=` (a node, a link): plain text shown by it while a reader points at it or focuses it, centred above it
  (below where the window has no room), a small gap between, never over it; Escape hides it. Its ground is
  `[diagram] tooltip`.
- **The frame (a rule).** A live diagram is a frame of fixed bands, top to bottom: the **breadcrumb** (the way back,
  "Title › Node", when nodes open levels), the **drawing** (the only part that zooms, pans, opens levels and shows
  scenes; an `<svg>` of its own, so it is clipped to its box), the **toolbar** (the player, then the view's buttons, a
  row that takes more), the **note** (`Diagram(title, note=...)`: a few words on the level shown, swapped as a level
  opens; a scene's while the level has scenes) and the **caption** (the whole figure: `tb.figure(g, caption=...)`, the document's own, under the
  frame, in every output). Each is a band the drawing can never reach, by construction: Python draws the breadcrumb,
  the toolbar and the notes hidden in the SVG, in points (a band's first baseline a type size down, as it clips),
  never in a level;
  the script puts each in an `<svg>` of its own. Their heights, and the drawing's box, are set once, when the page
  first lays the diagram out, and never change with the level, the zoom or a scene: on a page the bands sit in the
  flow and the drawing's box is as tall as its tallest level needs where it starts, no taller than the window less
  the bands unless the top level needs more (a level taller starts zoomed in to the readable size, from its top);
  on a slide, whose place is fixed,
  the drawing asks for room for the bands over its tallest level, at most its place (`data-frame`, which only the
  slideshow's layout reads), the bands are cut from that and the drawing keeps the middle; each level is fitted to it
  on its own. The bands are HTML's alone: PDF, PNG, SVG pages and Office files show the top level, laid out for its
  place, and the caption just under it, with no room kept for a level or a band only HTML shows. The note band is as tall as the
  longest note, each wrapped to the drawing's width in the diagram's detail look; a level's note is also a row of the
  diagram's table (`Drawing.data`), so a slide's text copy keeps it.
- `inside=` (a node): a diagram of what the node holds, opened in the drawing's place by a click, growing a little out
  of it (`[motion]`; with reduced motion, at once). The breadcrumb shows the way to the level shown (the diagram's
  title, then each node's label); a step back is a click. Levels nest; a diagram that is the node's own diagram or
  opens it is refused (`InvalidError`). A level without a `flow` chooses its own, as a diagram alone does. Each level is
  laid out at build time for the same place, less its breadcrumb's room, and a problem in it names the way to it
  (`diagram 'X' › 'Payment API': ...`). Every level sits centred in the drawing's box.
- Zoom and pan on every level: from its whole view in to `ZOOM` (4) times it, or its natural size when larger
  (`diagram.py`); the view always has the box's proportions. The toolbar's buttons (zoom in, zoom out, fit, download:
  `TOOLBAR`, each step `ZOOM_STEP`) are drawn by Python like a node's badge, their icons `[diagram] control` on a
  `node` tile, at the toolbar's right.
- Download (a menu by the button, in the tooltip's look; never printed): the level shown, whole, as an SVG of its own
  (its ground `look.ground`, the page's `@font-face` rules for its family, no badge, no script's attribute) or a PNG of
  it (`EXPORT_SCALE` pixels to each CSS pixel at its drawn size, drawn from that SVG as a `data:` picture on a canvas),
  named for the level; and the diagram's table as CSV (`data-table` on the drawing, `drawing.as_csv`). Each file is a
  blob the page makes and saves through a link: nothing is fetched, so `default-src 'none'` holds (the browser check
  fails on any refusal).
- An overview first: every level starts whole, fitted to the drawing's box in width and height, on a page at its top
  (on a slide in its middle); on a page the box is as tall as the top level needs, never taller than the window less
  the bands, so a taller level it opens shows narrower. Where the level's smallest text then shows below
  `[type.page] minimum` over `body` times the page's body text (`look.readable`), a hint in the toolbar's band (never over the drawing) says to zoom
  in once it comes into view, or once such a level opens. An embed with `view="readable"` instead starts such a level at that
  scale where the column shrinks it below its drawn size, centred across on its nodes (from their left edge when they
  are wider), at its top, and the reader pans (a drag or one finger across; the page still scrolls up and down) or
  presses fit. A slide is one picture scaled whole, so its diagram text scales with the slide's own. Pinch (a
  trackpad's arrives as Ctrl and the wheel), Ctrl or ⌘ with the wheel zoom about the pointer; so does a plain wheel on
  a slide. On a page a plain wheel always scrolls the page, and the first one over a drawing shows a hint saying how to
  zoom (`HINT` ms, a polite live region). On screen a page's drawing band has the ground and hairline of `[diagram]
  live-ground` and `live-edge`. Zoomed in, a drag or one finger pans (`touch-action: none` only then); a pan
  selects no text and focuses nothing. A double click fits the level again; fit keeps the level (going up is the
  breadcrumb's job). Print hides the toolbar and fits the view first; PDF, PNG and Office never show it. Zoom is
  instant, so reduced motion changes nothing there.
- Keyboard, in a report: a node that opens a level is a button (Enter or Space opens it, Escape goes back up, the focus
  returning to the node without its tooltip, so each Escape goes up one level; a level opened by a click keeps the
  focus on the drawing, so Escape still works), the breadcrumb's steps and the toolbar's buttons too; the focused
  drawing zooms with + - 0 and pans with the arrows. In a
  slideshow the frame is hidden from assistive technology (the slide's text copy speaks for it), so nothing in it takes
  the focus: a level opens and the buttons work with a click, and every key stays the slide's.
- Every diagram gives its nodes as a table (`Drawing.data`), every level's: the level's way, the boxes a node is in, its
  label and detail, its tooltip, the nodes its links lead to (a column nothing fills is left out). The HTML writers
  show it as they show a chart's: read by screen readers, reached by Tab.
- Every other output (PDF, PNG, SVG, PowerPoint, Word) shows the top level, without tooltips: the levels are drawn
  hidden (`display="none"`, which Typst and the Office pictures drop). To print a level, put its diagram in the document
  too: `tb.figure(api)`.

### Steps and animation: a diagram told in scenes

A diagram is told in the order it is written. Each `with g.scene(note):` block is one step: what the block adds comes
in at that scene and stays.

```python
g = tb.Diagram("How a library book comes back", note="From the return box to the shelf")
reader = g.add("Reader", icon="user")                     # outside every scene: in every scene
drop = g.add("Return box", icon="inbox")
g.link(reader, drop, "drops")
with g.box("Back room"):                                   # a box and a scene nest either way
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
g.save("out/returns.gif")                                 # the scenes as a GIF; HTML plays them; print shows the whole
```

A Mermaid source is cut by markers, comments to Mermaid: what follows `%% scene: <note>` comes in at that scene.

```python
desk = tb.Diagram.from_mermaid("""sequenceDiagram
    participant Reader
    participant Desk
    participant Catalogue
    %% scene: The reader hands the book in
    Reader->>Desk: Return the book
    %% scene: The desk scans it and the catalogue answers
    Desk->>Catalogue: Scan the barcode
    Catalogue-->>Desk: Shelf mark 823.9
    %% scene: A receipt goes back
    Desk-->>Reader: Receipt
""", title="A return at the desk")
```

- **What a scene holds.** A node, link or box shows from the scene that adds it; what no scene adds is in every scene.
  A link shows once both its ends do, a box with its first node. The note is required; a scene in a scene, an empty
  scene and a blank note are refused (`InvalidError`), and so is `scene` on a diagram Mermaid draws (its source holds
  its markers). Each level has its own scenes (a level is a diagram).
- **Laid out once.** Every scene is drawn in the one layout of the whole level: each part stays where it first shows,
  and the view fits the whole.
- **The halo.** While a scene shows, what it added carries a halo at the theme's own weights: a node's, a box's or any
  other part's outline traced `[diagram] halo` ems wider, in the diagram's highlight colour, under it (a thin ring); a
  link (a Mermaid link or message too) drawn again over itself in the highlight colour at its own width, under its
  label. Every text keeps its own colour and its ground: a text has no halo.
- **Motion** (owner, 2026-12-07). What a scene brings comes in as it shows, one link after another: each link draws
  itself from its source to its target over `[diagram] draw` ms (slow in and out, `[diagram] draw-easing`), starting
  `[diagram] draw-stagger` ms after the link before it; a node or a box fades and grows in over `[diagram] enter` ms
  (out, `[motion] easing`), a node as the line into it reaches it. While the scenes play, the links of the scene shown carry dashes (`[diagram] flow-dash`) moving towards
  their target at `[diagram] flow-speed` ems a second; the links of earlier scenes stay still, and nothing travels
  along a link but its own dashes. Paused or stopped, nothing flows; with reduced motion, nothing moves at all.
- **Mermaid.** Flowcharts and sequences; a marker in another kind is refused, naming it. tabard reads the source up to
  each marker with Mermaid, closing the blocks still open with `end` (and, in a sequence, deactivating the participants
  still active). In a flowchart a scene brings the nodes, links and subgraphs its part names first. A sequence is
  drawn top to bottom in source order: its participants and lifelines are there from the start, and each other part
  drawn at its root comes in the first scene whose part of the source, drawn on its own as the whole is, draws a part
  of its kind starting where it starts (`mermaid.NEAR`: half an em; found by place, as only a message's line carries
  Mermaid's mark). Tests pin a note, an activation and a frame at a scene's edge to Mermaid 12.4.1.

**In HTML.** Python draws each level whole: each part a scene brings carries `data-scenes` (the scenes it shows in),
and the halos and the counter's texts are drawn hidden. The script only shows and hides them, so the rule lives in
Python once; without the script, and in print, a level shows whole.

- **The player** is drawn only for a diagram with scenes in some level, at the toolbar band's left, before the view's
  buttons and as they are (`PLAYER`): play and pause (one button), stop, the previous scene, the
  next scene, and the counter ("3 / 7", as wide as its widest count). A level without scenes leaves its place empty,
  so nothing shifts. Where the drawing is too narrow for the player and the view's buttons in one row, the view's
  buttons take a second; the band's height is set once, with the other bands'.
- **Playing.** A level with scenes opens at its first scene, and plays when the reader presses play: each scene for
  `[motion] scene` ms once what it brings is in, stopping once the last has held its dwell (play again starts from the first). Pause holds the scene shown; the
  stop button (labelled Stop) stops playing and goes back to scene 1. While playing, previous and next stay in place, drawn in
  `[diagram] control-off` with `aria-disabled`, still focusable. Opening a level pauses its parent; going back up finds
  it as it was left. Download gives the level whole.
- **Notes.** The note band shows the scene's note; its height counts every scene's note. Each scene is a row of the
  diagram's table (`Drawing.data`: its number and note), and each node's row says the scene it comes in.
- **Keys in a report**, on a level with scenes: Space plays or pauses (Enter or Space on a node that opens a level
  still opens it; on a button, presses it), Home stops (as Stop), ← and → show the previous and next
  scene, and ↑ ↓ and Shift with ← → pan. A level without scenes keeps the keys above.
- **Keys on a slide.** A click in the drawing arms it: Space, Home and the arrows then go to its player until Escape, a
  click outside it or another slide; otherwise every key is the slide's. The focus never moves into the frame (it is
  `aria-hidden`); an armed drawing shows a ring.
- **Screen readers** hear "Scene 3 of 7: <note>" (a polite live region) after previous, next or Stop
  and on pause, not on each scene while playing. The buttons are named Play, Pause, Stop, Previous scene, Next
  scene.
- **Reduced motion**: a scene shows at once, nothing draws, grows or flows, and the scenes follow each other only when
  the reader plays them.
- **Checks.** `tabard check` walks each level with scenes at its first, a middle and its last scene, and while playing
  (axe sees the disabled buttons), in each colour mode; a node a later scene brings, planted over the rest, is found
  there only. The live checks (`tools/check_html.py`) prove that play moves on (Playwright's
  clock, no sleeps), pause holds, Stop goes back to 1, the toolbar's and the note's boxes are the
  same in every scene, previous and next are there and disabled while playing, what a scene brings moves in, its
  links flow only while playing, and nothing moves with reduced motion.

**Every other output** (PDF, PNG, SVG, PowerPoint, Word) shows each level whole, with no halo, player or scene note:
PDF, PNG and Office byte for byte as the diagram without scenes, an SVG the same once its hidden parts are dropped. The
diagram's table gains the scenes' rows.

**GIF.** `g.save("out/returns.gif", mode="dark")` writes the top level's scenes as an animated GIF, played as HTML
plays them: the whole level first, held `WHOLE_HOLD` times `[motion] scene` ms, then each scene for `[motion] scene`
ms, `[diagram] frame-rate` frames a second while what it brings comes in and its links flow (a scene whose links do
not flow holds its last frame), looping. A frame is the drawing with that scene's halo and the note band under it
(the level's note under the whole), opaque on the diagram's ground, at `GIF_PPI` (144, as PNG pages). Python makes each frame's SVG from the same `data-scenes`; the
core draws it with resvg and encodes it with the `gif` crate (`engine.gif`): after the first, each frame is only the
rectangle that changed, its unchanged pixels transparent over the frame kept. The same diagram gives the same bytes. A
diagram without scenes saves a GIF of one frame. No extra: the `gif` crate is already in the core (Typst's image
support).

### Charts: Vega-Lite, in the brand; no stock charts, ever

```python
import altair as alt                        # Altair is the agent's own install; tabard takes its charts as they are
bars = alt.Chart(alt.Data(values=rows)).mark_bar().encode(x="orders:Q", y="region:N", tooltip=["orders:Q"])
#                ^ rows as a list of dicts; Altair takes a pandas DataFrame as it is
r.add(tb.figure(bars, caption="Orders by region"))      # or r.add(bars), d.slide("...", bars), tb.columns(bars, "...")
r.add({"data": {"values": rows}, "mark": "line", "encoding": {...}})   # a Vega-Lite spec as a dict works the same

fig, ax = tb.chart()                        # the escape hatch: matplotlib (or seaborn) in the brand's style
sns.lineplot(data=frame, x="week", y="visits", hue="branch", ax=ax)  # seaborn takes a DataFrame or a dict of columns
r.add(tb.figure(fig, caption="Visits a week by branch"))
```

- **Charts are Vega-Lite.** A document takes an Altair chart (anything whose `to_dict()` gives a Vega-Lite spec) or a
  spec as a dict wherever it takes a figure. The brand's `[chart]` style becomes the chart's Vega-Lite config, laid
  under the chart's own (what the chart sets itself wins); the chart's size, its background (transparent) and its
  cell sizes are tabard's. A chart that reads a `url` is refused when it is given: a document carries its data.
- **Sized to its place.** A chart is drawn as wide as its place, and as tall as a slide's room when it fills one; on a
  page it keeps its own height, else takes `[chart] aspect` of its width (categories down the chart take `step`
  each). Vega-Lite fits a single or layered chart itself; a grid of charts (facets, concatenations, repeats) is fitted
  by its cells, found from two drawings. Text set below the brand's minimum is a problem naming the chart, and so is
  what Vega-Lite warns of.
- **Static:** Vega 6.4.0 and Vega-Lite 6.4.1 (vendored, `vendor/vega`) run in the V8 that lays out diagrams
  (`engine.render_chart`); every text's width is Typst's (`engine.measure`), so labels are placed and cut at the widths
  they are drawn at. Dates read and show in UTC, so a chart draws the same in every time zone. The SVG's text is text
  in the brand's fonts, 1 unit to the point.
- **Live in HTML:** the drawing carries its spec; the page carries the same Vega, Vega-Lite and date scripts once and
  draws each chart again in its place: tooltips, legends that pick, zoom, where the chart asks for them. Pointer
  positions are moved into the chart's units (charts are shown scaled). Without scripts the static drawing stays.
- **The escape hatch**: matplotlib or seaborn after `tb.chart()`, which sets matplotlib's style from the same
  `[chart]` section (as `seaborn.set_theme` does) and gives a figure and its axes. A document takes the figure, its
  axes or a seaborn grid's `figure`; it is drawn as SVG with its text as text, as wide as its place, laid out smaller on
  a slide so its text has the slide's sizes, in the colours of the mode drawn (each light role colour becomes that
  role's colour in the mode). Static in HTML too. matplotlib is the `tabard[matplotlib]` extra, imported when used.

### Every element is vector, text stays text

- Charts and diagrams are vector with real, selectable text in PDF, SVG and HTML (matplotlib SVG with
  `svg.fonttype: none`, the brand's fonts only); heatmaps draw as vector cells.
- **Brand kits prefer vector:** logos, marks, cover art and patterns are best SVG, sharp at any size; a kit may hold PNG,
  JPEG or WebP pictures too (a textured mark, a photo behind a cover), checked by their signature at load.
- **Templates draw with shapes, not pictures:** backgrounds, bands, rules and decorations are vector shapes in the
  brand's colours; text is real text in the brand's fonts.
- **Each output keeps it vector:** PDF and SVG embed vectors and real text; HTML inlines SVG; PowerPoint and Word use
  native shapes, text and tables, and SVG (with the fallback picture those formats require) for the rest ("Office:
  PowerPoint and Word").
- **PNG is only a preview format** (`save("x.png")`, pages to look at), never how a figure travels inside a document.
- Vector by construction: tabard never draws a bitmap, so there is no scanner for one; each writer's tests cover its
  output.

### Sizing is automatic; the opinions come from the brand

- The caller never sets a size. A document gives every block a slot (full width, a column, a slide body) and the block
  fits it: figures are drawn at the slot's width (charts re-laid out, not scaled), diagrams laid out for the slot,
  tables fit their columns.
- The brand owns the type scale and spacing (`[type]`, `[space]`, below).
- What cannot fit at the brand's minimum text size is never shrunk further: it is a lint problem naming the block.

### Interactive HTML

- The `Figure` protocol is one method, `draw(brand, mode, medium, width_pt, height_pt=None) -> Drawing`: a `Drawing`
  is the SVG, the problems found drawing it for that place, and the `scripts` (JavaScript sources) an HTML page runs
  once to bring such drawings to life. A live drawing carries what its scripts need in its own SVG (a chart: its
  spec, in `<metadata>`), so it reaches a slideshow through Typst's pages unchanged; the writers inline each distinct
  script once and know nothing of charts. Adding interactivity to a figure kind never touches a writer.
- Charts and diagrams are live in HTML (above). A diagram's drawing holds every level, the badge on a node that opens
  one, its tooltips' texts and look; its script (`js/diagram-live.js`) only shows, hides and moves what is drawn.
- Scripts ship as package files and are inlined into the HTML, so a page works offline and loads nothing from the
  network. With reduced motion set, nothing moves; anything done with a pointer can be done from the keyboard. A live
  chart's keyboard route is its data: tooltips, legend picks and zoom stay pointer extras, and each live
  chart carries its values as a table (`Drawing.data`) that screen readers read and Tab reaches, out of sight until
  focused (see `design-decisions.md`, "Live charts").

## Brand kits: one theme file styles everything

A kit is a folder whose `tabard.toml` is the only place a look is decided; every visual element reads it (text,
tables, notes, metrics, cards, code, covers, headers and footers, charts and diagrams). Nothing has a
colour, font or size of its own, and no formatting value lives in code: the built-in theme's `tabard.toml` gives every
key, and fills every key a kit leaves out.

```text
fernhill/
  tabard.toml
  fonts/     the font files, licences beside them
  logos/     logos and their variants: SVG, or PNG, JPEG, WebP
  icons/     a diagram's own icons, named in [icons]: SVG (`g.add("Hub", icon="fernhill-mark")`)
  assets/    other pictures the templates use (cover art, patterns): SVG, PNG, JPEG, WebP or PDF (Brand.asset("patterns/wave.svg"))
```

**Three levels**, each optional beyond the first:

```toml
# Level 1: enough for a complete kit; everything else comes from the built-in theme.
name = "Fernhill"
[colors.light]
primary = "#7B2D8E"
[fonts]                  # a file or a list of files (regular, italic, ...) per role, or an installed family's name
                         # (mono = "Courier Prime": its .ttf/.otf files found at load, in TABARD_FONT_PATHS's folders
                         # or the system's; not installed: the kit fails, naming it); "tabard:STIXTwoMath-Regular.otf" is
                         # a file of src/tabard/fonts, the fonts tabard ships once for every kit (STIX Two);
                         # a role left out: the theme's
heading = "fonts/Fraunces.ttf"
body = ["fonts/PublicSans.ttf", "fonts/PublicSans-Italic.ttf"]
```

```toml
# Level 2: the system: more roles, a dark mode, the type scale, spacing, layout, and how colours are derived.
[colors.dark]            # without it the kit has a light mode only
primary = "#C9A8FF"
background = "#16131A"
[type]
ratio = 1.25             # each step of the scale is this many times the one below
[type.steps]             # each element's size in steps from the base (body = 0): title, heading, body, caption,
caption = -1             # label, table
[type.page]              # points on a report page; [type.slide] on a 16:9 slide
base = 10.5
minimum = 7.5            # nothing is set smaller
[type.slide.steps]       # where a medium's steps differ from [type.steps]
table = 0
[space.page]             # millimetres, one rhythm: margin, gap, section (above a heading), pad (inside a box),
margin = 22              # band (inside a layout's filled area), cell (small space: in a table cell, under a title, above a caption), radius (every corner),
gap = 4                  # rule (every line), logo (its height); [space.slide] likewise
[page]                   # named arrangements, sized by the rest of the file: paper (a format), title (a
title = "band"           # report's title block: plain, band, cover), running (quiet: the page number; full: title above,
logo = "top-right"       # author and page below), logo (the first logo's corner on every page and slide: ..., none),
figure-shrink = 0.75     # figure-shrink (a figure or image missing a page's foot is redrawn or scaled there when the room is this share)
empty = 0.25             # empty (moving whole would leave more of its page empty: a table splits, a figure or image is a problem)
lead-in = 3              # lead-in (a paragraph of at most these lines leading into a table, figure or image moves with it)
columns = 1              # columns (a report's content runs in this many under its title block; wide=True blocks span them)
gutter = 6               # gutter (the space between columns, mm)
measure = 70             # measure (characters a line of running text holds: paragraphs, lists, quotes and headings are at most this wide, centred; blocks keep the text's width)
[art]                    # the kit's own art, behind the content: opacity (0 to 1) where a piece sets none;
opacity = 0.08           # [[art.slide]] behind every slide, under its layout's (a layout opts out: kit-art = false);
under-content = 0.1      # under-content: the most a slide art piece may show under a table, figure or number (lint);
[[art.slide]]            # [[art.page]] behind a report's pages, [[art.cover]] behind its cover, box in shares of the
asset = "logos/mark.svg" # paper. A piece is a layout's [[art]] ("Layouts", below): a picture or a shape, a box, an opacity
box = [0.55, 0.2, 0.45, 0.8]
[layout]                 # where slide layouts come from: "Layouts", below
paths = ["designs"]
[derive]                 # the shares, hues and distances that derive the colours a mode leaves out
soft-share = 0.12
[citations]              # form: how a numbered citation style's numbers are set: style, superscript or brackets
[print]                  # millimetres from a printed page's edge: office (an office printer prints no nearer), trim
office = 5               # (text this far inside a print shop's cut), guide (the role show_safe draws its line in),
                         # minimum (smallest text, pt), avoid-white and avoid-black (lint names pure white or black)
[plain]                  # a report's plain look, for print (its default): keys of this file laid over the kit, the
table.header = "sunken"  # built-in theme's first (white paper, no page art); never the title block (no page.title,
                         # no cover.*): a report opens the same in both looks
```

```toml
# Level 3: one element at a time. Values name roles and type elements, never a hex or a size (but [cover]'s colours).
[table]
header = "primary"
header-text = "on-primary"
stripes = true
[note]
warning = "caution"      # each kind's colour; its fill is that role's -soft
```

Element sections now: `[text]`, `[references]` (the reference list: its size, the colour of its number, a hanging indent for an entry with no number), `[code]`, `[table]`, `[note]`, `[metric]`, `[card]`, `[cover]` (a report's title
block), `[running]` (the running text, a slide's number), `[diagram]` (its `background` is `none`, clear, unless a kit
names a role), `[slide]` (what every slide layout shares: the title's size, where a body sits, a figure's share beside
text, a rule's length), `[motion]` (how an HTML slide opens: durations, easing,
rise), `[chart]` (Vega-Lite charts and `tb.chart()`: colours of text, labels, axes, grid, tooltip and the colour
ramp, sizes, weights, the aspect, lengths in ems), `[marker]` (a numbered callout on an image: fill, label colour, size
and weight, the circle's diameter, the ring, and the leader line to a target). Every key of every section, with what
it does, is in `src/tabard/kits/tabard/tabard.toml` and in the docstrings of `brand`'s style types (`TextStyle`,
`TableStyle`, ..., `Derivation`).

**Interface.** `Brand.load(source)`; `.modes`; `.color(role, mode="light")` (`#RRGGBB`; `"series"` gives a tuple);
`.style(element, mode="light", medium="page")` (the element's style, resolved: colours for that mode, sizes in points
for that medium); `.size(element, medium)`; `.heading_size(depth, medium)` (one type step smaller per level below a
document's top heading level, never below body text); `.space(name, medium)` (millimetres); `.font(role)`; `.logos`
(names; pages and slides place the first, `on-light` or `on-dark` by the luminance of what it sits on);
`.logo(name, variant="on-light")` (`[logos] mark = "logos/mark.svg"` gives one file for both variants); `.icons` and
`.icon(name, variant="on-light")` (`[icons]`, the same form, SVG only, both variants: a diagram's own icons); `.asset(name)`;
`.page` (the `[page]` options); `.print` (`[print]`: the safe edges and a print shop's rules); `.citations` (`[citations]`: the form of a numbered citation style's numbers); `.layouts` (slide layouts by name); `.art`
(the kit's own art by medium, `slide` and `page`); `.plain` (the plain look: `[plain]` laid over the kit, built and
checked when it loads; a failure says `with its [plain] keys`);
`.replace(changes)`, a new brand with `changes` (the structure of a
`tabard.toml`) laid over the kit and checked like a kit. `blocks`, `diagram` and `charts` own what an element says;
`brand` owns how it looks: writers and figures read resolved styles only, so a new output or chart engine gets the
theme by reading the same styles.

**Modes.** Fixed outputs (PDF, PNG, SVG, PowerPoint, Word) take `save(path, mode="light"|"dark")`, light by default;
HTML carries both modes and a switch, and opens in the reader's system setting, or in the mode `save` names. A dark mode is never guessed from a
light one: a kit without `[colors.dark]` has light only, and asking for dark raises at once, naming the kit.

**Roles**, per mode: `background` (the page), `surface` (cards), `sunken` (code, table stripes), `border`,
`border-strong`, `text`, `text-muted`, `primary` (the colour people recognise), `on-primary` (text on it),
`primary-soft` (a fill behind text), `secondary` (the primary when the kit gives none), `positive`, `caution`, `info`,
`negative`, each with a `-soft` fill, and `series` (the data palette). A colour the kit gives is kept exactly; the rest
are derived by `[derive]`:

| Role | Derived as |
|---|---|
| `background` | `background-light` / `background-dark` |
| `surface` | `background` moved `surface-lift` toward white |
| `sunken` | `background` moved `sunken-share` toward the ink (black or white, whichever reads better on `background`) |
| `primary-soft`, `*-soft` | `background` moved `soft-share` toward the colour |
| `text` | the ink moved `text-tint` toward `primary` |
| `text-muted` | `text` moved `muted-share` toward `background` |
| `border`, `border-strong` | `background` moved `border-share`, `border-strong-share` toward `text` |
| `on-primary` | black or white, whichever contrasts more with `primary` |
| `positive`, `caution`, `info`, `negative` | the `*-hue` at `status-lightness` and `status-saturation`, moved toward the ink until it reaches 4.5:1 on `background` |
| `series` | `primary`, then `series-length - 1` hues evenly spaced from it at `series-lightness` (mirrored on dark) and `series-saturation` |

A share that would leave text unreadable is lowered, `step` at a time, until the text reads, so a kit that gives only
a primary and a background always loads. No inheritance between kits, no build step.

**Type and space.** A size is the medium's base times the ratio to the power of the element's steps on that medium:
its `[type.<medium>.steps]`, else its `[type.steps]`, the kit's own before the theme's (a kit's `[type.steps]` holds
where only the theme sets a medium's). The theme sets a slide's tables at body size. Headings below the top level step
down the scale, never below body text. Wherever a size names a type element it may name a heading level instead, `h1`
(the top) to `h6`; `[text] size` and `heading-size` may not, as the levels are sized from them.

**Checks on load.** The loader reads the whole kit and reports every problem in one `BrandError` naming the file and,
for each problem, the key, the value, the allowed values and the closest one:
- Unknown sections and keys, values of the wrong type, roles and type elements that do not exist.
- `[colors.light]` with a `primary`; colours are `#RRGGBB`; paths are relative, inside the kit, naming an existing file
  of the right kind.
- Fonts readable, one family per role; logos and art are SVG that parses, or PNG, JPEG or WebP whose signature matches
  its suffix; every file of `assets/` is one of those or a PDF.
- Per mode: `text` and `text-muted` reach WCAG 2.x contrast 4.5:1 on `background`, `surface`, `sunken` and every soft
  fill; `on-primary` 4.5:1 on `primary`; the status colours 3:1 on `background` (non-text contrast, WCAG 1.4.11: they mark
  things); any two `series` colours at least `series-distance` apart (CIE76 ΔE). Each element style's text reaches 4.5:1
  on its own ground. These refuse the kit. Each `series` colour on `background`, and each graphic a reader needs on its
  own ground (`SEEN` in `brand.py`: a diagram's links, icons, highlight and focus ring, a chart ramp's strongest colour,
  a marker's ring against its circle), 3:1: a kit below that loads, and `Brand.lint` names each pair (a document's
  `save` and `lint`, and `tabard brand check`, report them); decoration is exempt. A coloured art shape that may lie
  under content is one more ground they are seen on (a page's, a slide's up to `[art] under-content`, a page layout's
  under its flow). The message says which colours of a failing pair the kit gave and which were derived.
- Every type element on every medium is at least that medium's `minimum`; spaces are not negative.
- `[page]` options are known values; a placed logo needs a logo, in the variant of each ground it sits on.
- `[art]`: each piece as a layout's (below), in the variant of each ground it sits on (named once); a page's shape, at
  its opacity over `background`, keeps every element's text on the page at 4.5:1.
- The kit's slide layouts ("Layouts", below).

**The built-in themes**, in every install, each a kit folder in `src/tabard/kits/<name>` (`tabard.toml`, fonts with
their licences, `layouts/`, `assets/`; STIX Two, which two of them use, is in `src/tabard/fonts` once, named `tabard:`): `tabard` (the default), `altmatt`, `larchmere`, `moraine`, `sunmoth` and `journal-ieee`. Chosen by
name (`brand="larchmere"`); `tabard brand init <dir> --from <name>` copies one to start a kit. All are made up, with
OFL fonts and no logo, but `journal-ieee`: a page, not a look (US Letter, ten-point STIX Two, two columns of 21 pc, black on white), set as
IEEE's own LaTeX class sets an IEEE Transactions article, each rule quoted and tested in `docs/guides/papers.md`; it uses no IEEE logo or mark. `tabard` is cool paper, ink text and an ink primary, a red secondary kept small (thin accents,
links, rules, highlighted diagram paths; never a fill: it sits close to the status red, so a danger note also names its
kind in a word), standard status colours and a five-colour data palette; Figtree and IBM Plex Mono. Its file holds every
default a kit leaves out, so changing one of its values restyles each kit that leaves that value out. Light only:
`altmatt`, `larchmere` and `journal-ieee`; light and dark: `moraine`, `sunmoth` and `tabard`.

**Where a kit comes from.** tabard is open source; another company's or product's brand is not, so none lives in this
repository or the package. A kit is chosen in this order:

1. `brand=` on the call: a `Brand`, a kit folder (a `Path`, or a string naming an existing folder), or the name of an
   installed kit or a built-in theme.
2. `TABARD_BRAND` in the environment: a folder or a name, so a team or an agent sets it once.
3. The nearest `tabard.toml` from the working directory up, stopping at the repository root (a folder with `.git`).
4. The built-in `tabard` theme, the default.

An installed kit is a package registering its folder under the `tabard.brands` entry point, so a company keeps its
kit in a private repository and installs it next to tabard. A `tabard.toml` is always a complete kit; no key points at
another kit. Tests and examples use made-up kits with other OFL fonts.

`tabard brand init <dir>` writes a level-1 kit with every other key commented out at its default, so the file itself
is the reference (a key's description is its field's docstring); `tabard brand check <kit>` runs the same loader and
writes a specimen PDF, a page per mode, laid out per mode and joined (`pages.join`).

## Layouts: slides anyone can design

A **layout** is a TOML file that arranges one kind of slide: a grid of named areas, what each area takes and how it
looks, and what sits behind (a background, shapes, the kit's art). tabard's own slides are layouts made the same way; a
kit adds its own or replaces tabard's, and layout packs share them. **The language is declarative only:** a grid,
areas, shapes, colours and names; no expressions, loops, conditions or templating. What needs logic (placing a slide's
items, choosing a layout when none is named, counting chapters) is Python, in `deck`.

**A layout follows the brand by default.** Colours name roles (`primary`, `text-muted`, ...), sizes name type
elements, spaces name `[space]` keys, fonts name font roles: a layout with nothing else works with any kit, in every
mode, and picks up its colours, fonts and spacing. A layout may opt in to colours of its own: any colour key also takes
`#RRGGBB`, the same in every mode (per-mode colours are what roles are for). Either way, text is checked against what
it sits on, in each mode of the kit that loads the layout.

### The file

A kit's own layouts are files in `.tabard/layouts/` beside its `tabard.toml` (a level-1 kit is enough: "Brand kits"),
each named for its layout; `tb.Brand.load("<kit folder>")` reads them with the kit, and `print(brand.layouts[name])`
lists what a layout's areas take.

```toml
# quote-photo.toml: a reader's words beside their photo, which runs off the slide's right edge
format = 1                    # the layout format; another fails, naming the formats this tabard reads
description = "A quote and who said it, beside a photo that runs off the right edge."
grid = [                      # the content box (the slide inside its margins) as rows of area names; "." is empty
  "quote photo",              # each name is one rectangle of cells, as in CSS grid-template-areas
  "who   photo",
]
columns = [3, 2]              # shares of the width; default: equal
rows = [1, "auto"]            # shares of the height the "auto" rows (as tall as their content) leave
gap = "section"               # a [space] name, between rows and columns; default "gap"
number = false                # the slide number in the footer; default true

[areas.quote]
takes = "text"                # Markdown, by keyword: d.slide(..., quote="...")
size = "heading"              # a type element or a heading level (h1 to h6); default body
align = "bottom-left"         # top-left, top, top-right, left, center, right, bottom-left, bottom, bottom-right

[areas.who]
takes = "text"
size = "caption"
color = "text-muted"          # a role or #RRGGBB; default text
rule = "secondary"            # a hairline just above the area's content, in this colour
rule-length = 0.2             # its share of the area's width, from the content's start; default [slide] rule-length
optional = true               # the call may leave it out; every other area is required

[areas.photo]
takes = "image"               # tb.image(...): fills the area, cropped to it
crop = "rounded"              # rect (default), rounded ([space] radius), circle
bleed = true                  # runs to the slide's edge on each side where it meets the grid's edge
```

```toml
# numbers.toml: a takeaway over a row of numbers, set large
format = 1
description = "The slide's point over a row of numbers, set large, and where they come from."
grid = ["title", "numbers", "source"]
rows = ["auto", 1, "auto"]
gap = "section"

[areas.title]                 # the slide's title: [slide] title-size, the heading font, unless set here

[areas.numbers]
takes = "metrics"             # tb.metric(...) or tb.metrics(...): side by side, no tiles, each value at `size`
size = "title"
align = "left"

[areas.source]
takes = "text"
size = "caption"
color = "text-muted"
optional = true
```

```toml
# chapter-art.toml: a dark opener in a light deck, in a colour of its own, the kit's art behind
format = 1
description = "A new part of the talk: its number and title on midnight blue, the kit's arcs behind."
background = "#0E1A2B"        # opted in: this colour in every mode; default "background"
logo = "bottom-right"         # a corner or none; default [page] logo. The variant follows the background:
                              # on-dark here, as white contrasts more with #0E1A2B than black does
number = false
grid = [
  "chapter .",
  "title   .",
]
columns = [3, 2]
rows = [1, "auto"]

[[art]]                       # under every area, over the kit's [art] slide, in order; box: [left, top, width, height]
asset = "assets/arcs.svg"     # in shares of the slide, past an edge for a bleed (cut at it; at most a slide beyond).
                              # A picture by its path in the kit (as [logos]), cropped to its box;
box = [0.55, 0, 0.45, 1]      # or { on-light = ..., on-dark = ... }
opacity = 0.5                 # 0 to 1; default [art] opacity
[[art]]
shape = "circle"              # rect, or circle (the largest circle in its box)
color = "secondary"
box = [0.06, 0.12, 0.02, 0.0356]

[areas.chapter]
takes = "deck"                # what the deck knows, a line each: title, author, date, chapter (its number, "02")
show = ["chapter"]            # a slide that shows `chapter` starts a new chapter
font = "heading"              # a font role; default body (heading for the title)
size = "heading"
color = "#8FA3BF"
align = "bottom-left"

[areas.title]
size = "title"
color = "#FFFFFF"
```

**Areas.** `title` shows the slide's title; `body` takes the slide's items. Every other area takes, by keyword, `text`
(Markdown), `image` (`tb.image`, filling the area), `metrics` (`tb.metric` or `tb.metrics`), or shows `deck` facts (the
deck fills them, not the call). Area keys: `size`, `color`, `font`, `weight` (text; `weight` is a number from 100 to 900, default the kit's `[text] heading-weight` in
the heading font, else 400, as in a page layout's areas; a `body` takes `size` alone, the size of its text items, headings
in their share of it); `align` (every area; its vertical middle is
the theme's optical middle, `[slide] body-position`); `fill` (a role or colour behind the area, its content inset by
`band`); `rule` and `rule-length`; `bleed` (images and filled areas); `crop`, `overlay` and `overlay-opacity` (images: a veil over the photo
for text set on it); `over = "<image area>"` (an area outside the grid, drawn in an image area's box, on top);
`optional`; `prompt` (what a sample slide, the specimen's and a PowerPoint layout's, shows in the area; default its
name as a word). A `body` places its items as a slide always has: one fills it; one figure or image beside Markdown sits side
by side, the figure at `[slide] figure-share`; anything else is stacked; a figure alone is drawn for the area's width
and height.

**The slide's own keys:** `background` (a role or colour); `[[art]]` (a picture of the kit, or a `rect` or `circle` shape
in a colour, boxed in shares of the slide, at an `opacity`, under every area); `kit-art` (default true: the kit's
`[art] slide` under the layout's own; tabard's `photo` and `quote-photo` set false); `logo` (a corner or `none`, default `[page] logo`; `on-light`
or `on-dark` by the background's luminance, not the deck's mode); `number`.

### Using one

```python
d = tb.Deck("Opening on Sundays", author="Riverbend Library", date="November 2026")
d.slide("Opening on Sundays", layout="cover", subtitle="A twelve-week pilot at the Riverbend branch")
d.slide("What readers asked for", layout="chapter")                     # shows its number: 01
d.slide("Sunday is when readers are free", layout="numbers",
        numbers=tb.metrics(tb.metric("1,840", "answers"), tb.metric("62 %", "asked for Sundays")),
        source="Readers' survey, September 2026")
d.slide("Readers want Sundays", layout="quote-photo", quote="“I'd come every week.”",
        who="Amira, student", photo=tb.image("amira.jpg", alt="Amira at a study table"))
d.slide("Two branches already open on Sundays", tb.table(branches))     # layout "slide": the items fill `body`
d.slide("We decide in June, on the visits we count.")                   # nothing but a title: "headline", large
d.slide("Questions?", layout="end", subtitle="pilot@riverbend.example")
print(tb.Brand.load().layouts["quote-photo"])                           # its description and its areas
```

`Deck.slide(title, *items, layout=None, notes=None, **areas)` is the one way to add a slide. `title` names the slide (in
problems, the HTML text copy) and shows where the layout has a `title` area (a layout without one hides it, as
`quote-photo` does); `items` fill `body`; keywords fill areas by
name. Without `layout`: `slide`, or `headline` when nothing but a title is given. An unknown layout or area (did you
mean), a missing required area, an area the deck fills, or items for a layout without a `body` raise an
`InvalidError` at once, naming the layout and listing its areas; a value of the wrong kind is a `TypeError` (`area 'photo' of
layout 'photo' takes image(path, alt=...), not str`). `Brand.layouts` maps each name to its `Layout`; `str(layout)`
lists its description and areas, what each takes, which are optional.

### Built in, replaced by name

tabard's layouts ship in the package (`src/tabard/layouts/*.toml`): the slides every deck had (`cover`, `chapter`,
`slide`, `headline`, `end`) and three more (`numbers`, `quote-photo`, and `photo`: a photo across the slide, its point
under it). `cover`, `chapter` and `end` are no longer methods: each is a layout plus deck facts. A kit restyles one by
giving a layout of the same name. tabard's own layouts read in every kit, which a property test proves for any colours,
so none sets text on a veiled photo: only a veil too dark to show the photo reads on any photo in any kit. A kit's own
layout may (as in its kit, the check knows its colours).

### Where layouts come from

```toml
[layout]
paths = [".tabard/layouts"]   # folders of layout files, relative to the kit (~ and absolute paths allowed); the default
packs = ["editorial"]         # installed layout packs, by name (entry point group `tabard.layouts`)
hide = ["timeline"]           # layouts the kit leaves out (not slide or headline, which a deck falls back to)
```

Each folder is a place, read in order: the built-in layouts, each of `packs`, each of `paths`; a layout replaces one
of the same name from an earlier place (so a kit or a pack restyles `cover`, and a kit's folder overrides one layout
of a shared folder named before it). `hide` then drops layouts by name, each one the kit has; a hidden layout is not
read. Only the packs a kit names load, so a script gives the same result on any machine. A
folder the kit names must exist; the default `.tabard/layouts` is read when it exists. A path outside the kit is
allowed, but such a kit is no longer self-contained: copied alone, it fails to load. From Python:
`brand.replace({"layout": {"paths": [...]}})`, no other parameter. A pack is a folder of layout files in a package
registered under `tabard.layouts`; like any layout, it carries no fonts, and no colours unless it opts in.

### Checks on load

A kit's layouts load and are checked with the kit: a broken layout is a `BrandError` naming the file and the key, the
allowed values and the closest, with the kit's other problems. Each fails: a missing or unknown `format`; unknown keys;
`grid` rows of unequal length, or `columns`/`rows` of another count; a name that is not one rectangle; a grid name
without `[areas.<name>]`, or an area neither in the grid nor `over` an image area; an area name that is not a lowercase
identifier, or is `layout` or `notes`; a key that does not fit its area's kind; a colour that is neither a role nor
`#RRGGBB`; a type element, space, font role or alignment that does not exist; an art box with no part on the slide, or reaching more than a slide past its edge, or art
that is not a picture inside the kit (`..`, an absolute path, a link out of it); `rule-length` without `rule`; `bleed` with nothing to bleed; a picture in rows all as tall as their content (it needs one that
shares the slide's height); a body on a background other than the page's (its elements are the page's own); a
placed logo without the variant its background needs.

`layouts` owns the format and the checks a file can fail alone; it hands `brand` each (text colour, ground) pair a
layout sets, as a style's `READABLE` does, and `brand` checks them in each mode, with what else needs the kit (assets,
logo variants). Contrast, per mode: each text colour reaches 4.5:1 on its ground (its area's fill, else the slide's background); text
over a photo is checked on the overlay mixed with black and with white (the worst photo at the overlay's opacity), and
fails without an overlay; the slide number on the background. Text over a shape (the layout's or the kit's) is checked
by `lint()`, once the areas' boxes are known, on the shape at its opacity over the background. A kit's SVG art is not
checked: its colours are the kit's choice.

`tabard brand check` draws a sample slide of every layout, per mode, into the specimen (sample content by area kind);
a sample's problems fail the check.

### Laying out and lint

`pages` reads a layout as data: its grid becomes a Typst grid in the content box (shares as fractions, `auto` rows as
tall as their content, the gap from `[space]`), each area is drawn by its kind, the background, the kit's art, the
layout's art and fills under the areas, the logo and the number over them. Columns are shares, so each area's width is known before Typst runs (tables
and figures need it); heights come from a first, measuring pass. `lint()` gives one problem per area whose content does
not fit (`slide 4 'Readers want Sundays', area quote: content overflows its area (needs 212 pt, has 180 pt)`) and one per text
area over a shape it does not read on. In HTML a slide comes in as its ground, then each area in the file's order (a
body an item at a time).

### In PowerPoint

A layout becomes a PowerPoint slide layout ("Office: PowerPoint and Word"); nothing in the format needs drawing
PowerPoint cannot hold.

### Page layouts: text anywhere on a page

`medium = "page"` makes a file a page layout (`Brand.pages`, from the same places as slide layouts): areas boxed on the
paper in millimetres (a negative left or top from the right or bottom edge, a negative width or height reaching that
far from it), or set in the running line of the top or bottom margin (`edge`: at its start, middle or end, text in
`[running]`'s look, a logo `[space.page] logo` tall), each taking `text` or `image` by keyword (`Report.place`), the report's facts (`report`: title, subtitle,
author, date, page), a `logo` (the kit's first, or one of `[logos]` by name), or the `flow` (at most one area: where a
report's content runs; without a box, the kit's margins); an area's `size` a type element or the kit's own number in
points; its `[[art]]` boxed as its areas are, in millimetres (a slide layout's and the kit's own art in shares); `title`
opens the first page's flow with the title block (plain, band, cover); `next` names the later pages' layout. Every report is on page layouts: `Report(..., layout=name)` takes one, else the brand's own, `report-<[page]
title>` (`report-plain`, `report-band`, `report-cover`: the title block, no areas) then `report-<[page] running>`
(`report-quiet`: the page number; `report-full`: the title above, the author and the page number below). A kit
restyles every report's pages by a file of one of those names (a confidential line at each page's foot); `[layout]
hide` cannot hide the two its `[page]` names. The kit's corner logo (`[page] logo`) is on a layout in its margins (a
flow without a box) with no logo area. Built in too: `letter` and `letter-next` (DIN 5008 form B's geometry).
A page layout without a flow is a document's page (`Document.page`; a report refuses one, a document one with a
flow): it may name the `paper` it is drawn for (on another, its boxes and text scale by as much as both sides allow,
text never below the kit's minimum) and a `background`; an area may `fill` its box (its text inset by `band`); an
area in the heading font takes the kit's heading weight. Built in: `card-front`, `card-back`, `postcard`,
`postcard-back`, `badge`, `certificate`, `poster`; `tabard brand check` draws a sample page of each. Checked on load:
at most one flow, boxes on the layout's paper (its own, else the kit's) and a part of each piece of art on it, sizes in
points at least the kit's page minimum, named logos the kit's, text readable on its ground or fill, the flow's left, width and foot those of the later pages' (Word keeps
one set of margins), its top not above theirs. Checked when a report takes the layout (a kit loads whatever built-in
layouts it never uses): every other area and the layout's own shapes beside the flow a page gap (`[space.page] gap`)
clear of it; a text at an edge lines only (no list, quote or code: Word's header line cannot hold them). `lint` names
an area whose text overflows it, at a box or in its margin's line. Typst draws each page's areas in its background, those at an edge in its header or footer, and the flow
in the page's margins (the later pages', the first page's top by a space); Word takes each area as a text box or a
picture anchored to the page at its box (the first page's in the text, the later pages' in their header), those at an
edge as the header's or footer's line, and the flow as the document's text; HTML sets the first
page's areas in reading order around the title block and the text, and each text and logo at an edge once, a row per
edge at its start, middle and end (a header's first, a footer's last, the page's footer; the report's facts there are
for paper) (`docs/guides/pages.md`).

### Not now

Per-mode hex colours, a pack's own art (a pack names kit assets or draws shapes), a layout that extends another.

## Structure: deep modules with one job each

Every row is also an import-linter contract in `pyproject.toml` (layers; modules on one row independent), so "deleting
X touches only Y" is checked by the gate. Each module answers one question, hides one decision, and talks to the
others only through its interface. Imports point down the table only. A module not in the public `__all__` is
internal.

**Prefer composition over inheritance.** A capability that more than one document type needs (citations, labels,
numbering, references, a table of contents, a running chapter head) lives in one shared module, and each type that
needs it calls that module; `Report`, `Deck` and `Document` do not share a base class to get it. This is guidance,
not a ban: inheritance is fine where it is the clearer model, such as the error hierarchy under `TabardError`. Say why
in the change when you reach for it.

| Layer | Module | Its job, in one sentence | Interface | Hides |
|---|---|---|---|---|
| entry | `tabard` | The names an agent uses | `__all__`: `Report`, `Deck`, `Document`, `Diagram`, `Brand`, `FORMATS`, `chart`, the block functions, `Figure`, `Drawing`, `Problem`, the errors | Where everything lives |
| entry | `cli` | Commands: a starter kit, a kit's check and specimen, help, examples, previews, checks of saved HTML | `tabard brand init <dir>`, `tabard brand check <kit> --out`, `tabard help [topic]`, `tabard example <kind> --kit`, `tabard preview <file> --out`, `tabard check <file.html>...` | — |
| entry | `guide`, `preview`, `browser` (below `cli`) | What an agent new to tabard reads first; PNG pages of a PDF or an Office file, without Office; what a browser shows of saved HTML that overlaps, is cut or fails axe-core | `recipe(topic)`, `sizes(brand)`, `example(kind, kit)`; `preview(file, out, ppi=) -> (pngs, note)`, `IMAGE`; `check(file) -> [Problem]`, `VIEWPORTS`, `STATES`, `IMPACTS` | The recipes (`recipes/*.md`, copied in the plugin's skill), scripts built from a kit's layouts; which Office reader is found and how it is run; Playwright and Chromium (the `tabard[check]` extra), how a diagram is walked, what `js/check.js` measures, axe-core (the extra's pinned `axe-playwright-python`) |
| assemble | `report`, `deck`, `document`, `embed` | Take content in order, turn agent input into blocks, save and lint; a figure as live HTML for another site's page | `Report(...)`, `.add(*items)`, `Deck(...)`, `.slide(title, *items, layout=, **areas)`, `Document(...)`, `.page(layout=, **areas)`, `.save(path, mode=, ...)`, `.lint()`, `embed(figure, width=, theme=, mode=, view=, nonce=, fonts=)` | The suffix table, slide placement, filling a layout's areas, deck facts, a document's paper |
| write | `outputs.paged` | PDF, PNG and SVG files from laid-out pages; an SVG page carries its figures inline, their text as text in the brand's fonts; pages set for the press | `write(pages, path, brand, ppi=, press=)`, `press(suffix, bleed=, marks=, sheet=, duplex=, show_safe=)` | Export options (PNG resolution, page file names), crop marks and sheets (`press.typ`: a second pass over the PDF's pages) |
| write | `outputs.proof` | A document's pages as one HTML page to look at | `write(front, laid, brand, path, mode=)` | The drawings per mode, the hidden text copy of each page |
| write | `outputs.slideshow` | A deck as one HTML file to present from | `write(front, slides, brand, size, path, mode=)` | The layered layout, navigation script, the hidden text copy of each slide |
| write | `outputs.web` | A report as reflowing, accessible HTML | `write(front, blocks, brand, path, mode=)` | Its HTML and CSS |
| write | `outputs.html` | What the HTML writers share (below them) | `Markup` (blocks as HTML), `stylesheet(brand)`, `inline_svg(svg, prefix)`, `scripts(sources)` (drawings' scripts, each once) | Escaping, the brand as CSS custom properties, fonts as data URIs, id prefixes |
| write | `outputs.pptx`, `outputs.docx` | A deck or a document as PowerPoint, a report as Word, editable | `pptx.write(front, slides, pages, samples, brand, path, mode=, paper=)`, `pptx.write_pages(front, pages, layouts, brand, path, mode=)`, `docx.write(front, pages, brand, path, mode=)`; `check_paper(paper)` (the app's largest and smallest page) | PresentationML, WordprocessingML, which block becomes which object |
| write | `outputs.ooxml` | What the Office writers share (below them) | `Package` (parts to a zip), `theme(brand, mode)`, `typeface(brand, role, weight)`, `blip(...)` (a picture's SVG and PNG), `pitch(...)` (Typst's line pitch in Office's terms) | Packaging, relationships, content types, fixed zip dates, DrawingML pictures with their fallback, legacy font names |
| paginate | `pages` | Lay a document out as fixed pages, with facts about where everything landed | `lay_out(front, blocks, brand, mode, sheets=, paper=, safe=, inset=, bleed=, guide=) -> Pages` (a report's or a document's); `lay_out_deck(front, slides, brand, mode, paper, layered=)` (page exports, each slide's pages, problems, the drawings' scripts, where every block and area landed: `Pages.placed`, `Pages.laid`); `join(documents)` (one PDF of several) | The Typst templates, the JSON they read, slot widths, table column widths, block markers and overflow measuring |
| describe | `diagram` | Diagrams as graphs, laid out and drawn in the brand | `Diagram`, `.add/.box/.link`, `.save`, `Diagram.from_mermaid`; is a `Figure` (imports `drawing`) | Node vocabulary, sizing, drawing, the levels a node opens, the live script, a Mermaid level's marks and icon packs |
| describe | `markers` (beside `diagram`) | An image with its numbered markers, drawn in the brand's `[marker]` look | `draw(image, brand, mode, medium, width, height=None, *, live=False) -> Drawing`, `natural_size(image)` | The picture as one SVG (the file inside it, the markers over it in the picture's own units), where a cover's crop puts them, the size the circles are drawn at for the box the picture covers (the kit's, smaller where they would touch), the page's custom properties and the tooltip attributes of a live drawing |
| describe | `mermaid` (below `diagram`) | Mermaid diagrams drawn by Mermaid in the brand | `config(source, brand, mode, medium, width_pt, height_pt, unit)`, `read(source) -> Read` (nodes, links), `render(source, brand, mode, medium, place, packs) -> Rendered`, `icons(source)`, `NODES` | The brand as Mermaid's config, the nodes per kind, ids numbered afresh, the drawing as one group in points |
| describe | `source` (above `diagram`) | What `add` takes as blocks: Markdown cut at its pipe tables and ```` ```mermaid ```` fences | `as_blocks(item)` | Drawing a fence as a Mermaid diagram |
| describe | `refs` (beside `source`) | What a report's or a deck's text refers to: numbers on labelled equations, figures and tables, cross-references, citations and the bibliography, written out before any writer sees the blocks | `resolve(blocks, bibliography, brand, titled=) -> blocks`, `bibliography_of(file, style)`, `Bibliography.load(file, style)`, `refuse`, `DEFAULT_STYLE` | Reading `[@key]` and `@eq:name`, numbering per kind, hayagriva through `engine.cite`, the style's runs as `Run`s, a numbered list's label column measured in the brand's body font (`Paragraph.column`) |
| describe | `blocks` | The content model: what a document can hold; input conversion (a string is Markdown, a chart a figure) | frozen block types and their functions; `as_block(item)`, `markdown_parts(text)` | Markdown parsing, validation |
| describe | `charts` (below `blocks`) | Charts in the brand: Vega-Lite (Altair) and, the escape hatch, matplotlib | `chart(brand=None) -> (fig, ax)`; `as_figure(source) -> Figure \| None`; `VegaLite`, `Plot` (the figures) | The brand as Vega-Lite config and rcParams, the spec checks, sizing to the slot, the live script |
| describe | `drawing` (below `charts`) | What a document draws | the `Figure` protocol (`draw(brand, mode, medium, width_pt, height_pt=None) -> Drawing`), `Drawing(svg, problems, scripts)` | — |
| style | `webfonts` (below `drawing`) | A brand's fonts as a web page carries them | `font_faces(brand, markup, families, faces=None)`, `drawn_faces(markup)`, `characters(markup)`, `missing_glyphs(page)`, `quoted(name)` | Which files a drawing needs (CSS font matching), what a page can show, the files cut down as WOFF2 |
| style | `brand` | A brand kit, loaded and checked | see "Brand kits" | TOML layout, colour derivation, contrast rules, the theme's defaults, how kits and layouts are found |
| style | `layouts` (below `brand`) | Slide and page layouts: the file format, read and checked alone | `Layout`, `Area`; reading a folder's files against the names a kit allows; each layout's (text, ground) pairs; a page layout's boxes on a paper (`Area.on`, `Layout.scale`, `.off`, `.crowding`) | The TOML format and its versions, grid areas as rectangles, the built-in layout files |
| native | `engine` | The only door to the native and JavaScript engines | see "The engine interface" | The `_native` binding, the Typst compiler, mini-racer, elkjs, Vega, Mermaid and its DOM, pulldown-cmark |
| shared | `formats` | Paper and slide sizes by name, and how a size is written | `FORMATS`, `size(value)` (millimetres), `points(value)` | The catalogue and its sources, the string a format is written as |
| shared | `icons` | The Lucide icons by name | `lucide()` (each icon's SVG shapes), `GRID`, `STROKE` | The vendored set, how it is read |
| shared | `tomlfile` | A user's TOML, read with one limit on nesting | `loads(text) -> dict`, `MAX_DEPTH` | Which depth `tomllib` stops at on this Python, how a `RecursionError` becomes the one refusal |
| shared | `problems`, `errors` | Values every layer passes up: what went wrong where | `Problem(what, where, why)`, `shared(box, box)` (the one overlap rule, print and browser); `TabardError` and its subclasses; `unknown()`, the one did-you-mean message | — |

Writers dispatch with `functools.singledispatch` on the block type, one function per block per output module.

Two rules keep parts replaceable:
- **Writers know content only through `blocks`.** A figure is anything with `draw(brand, mode, medium, width_pt,
  height_pt=None)`; no
  writer imports `diagram` or `charts`.
- **Only `engine` imports the native module.** Swapping ELK changes `engine` only; swapping Typst changes `engine`,
  the crate and the templates in `pages`.

What deleting a part touches (besides its own files, tests, contract lines and its dependency's reason in
`design-decisions.md`):

| Delete | Edit elsewhere |
|---|---|
| Word or PowerPoint output | one row in the suffix table in `assemble` |
| Report HTML (`outputs.web`) | one row in the suffix table |
| Deck HTML (`outputs.slideshow`) | one row in the suffix table |
| Charts (`charts`, `vendor/vega`, `js/`) | the `as_figure` call in `blocks`; `chart` in `__all__`; `engine.render_chart`, `chart_scripts` |
| Mermaid (`mermaid`, `vendor/mermaid`, `js/mermaid-*.js`) | `Diagram.from_mermaid` and its `_Mermaid` plan; `engine.render_mermaid`; the `[mermaid]` extra |
| Diagrams (`diagram`, mini-racer, elkjs) | one name in `__all__`; `engine.layout_graph` |
| Equations and citations (`refs`, `math.rs`, `citations.rs`, hayagriva) | `equation`, `references` in `__all__`; `Run.math`, `Run.footnote`, `Footnote`, `Citation`, `Xref` in `blocks`; footnotes and `section_numbers` in `refs`; `Report(bibliography=, citation_style=)`; the math font role in `brand`; the `Equation` arms of each writer |

### Errors and problems

Callers catch `TabardError`. `InvalidError` (a caller's argument breaks a rule), `BrandError` (a kit fails a check),
and the engine's `TypesetError`, `FontError`, `MarkdownError` each also inherit `ValueError`. Every check of a choice
words its message with `errors.unknown`: the argument, the value, the allowed values and the closest. Engine errors
become tabard errors naming the block, slide or node. A `Problem` is a frozen `(what, where, why)`; `str()` reads
`slide 3: text overflows (needs 714 pt, has 406 pt)`. `lint()` returns them; `save()` writes the file and returns them
too.

### User text never becomes Typst code

`pages` is data-driven: fixed `.typ` templates ship in the package, and the content model goes in as JSON (a virtual
file). Markdown is parsed into structured runs (strong, emphasis, code, link) before Typst sees it; templates place
text as content, never evaluate it. Brand values and layout options go in as data the same way. Known-bad proof: text
holding `#read("x")`, `Vec<u8>`, `<a>` and `]` renders literally, and so does a price (`costs $5 and $10`).

**The one exception is maths**, and it is narrow: a `$..$` run or a `tb.equation` source is evaluated by Typst in math
mode, from a fixed template that takes the source as data. Before Typst sees it the core (`math.rs`) refuses a source over
4096 bytes or nested over 32 levels, any `#`, anything `parse_math` does not read as maths (a SyntaxKind allowlist), and
any name the math library does not define (`read`, `image`, `text`), so no file, no function call outside maths and no
scripting is reachable. Parsers (Typst's, hayagriva's) run inside `catch_unwind`: a panic is an `InternalError`.
Known-bad proof: `#read("x")`, `read("document.json")`, `image("a.png")`, `#while true {}`, a 10 000-deep `(((`, a 1 MB
source, each refused with `MathError` naming the part (`crates/core/tests/it/math.rs`, `tests/test_refs.py`).

### The engine interface

`tabard/engine.py` is internal (not in `__all__`) and the only module importing `tabard._native`.

```python
class FontInfo:      # frozen; legacy_family: name ID 1 ("Figtree SemiBold"), bold: the face is its legacy family's bold
    family: str; weights: tuple[int, ...]; default_weight: int; italic: bool; axes: tuple[str, ...]
    legacy_family: str; bold: bool; ascender: int; descender: int; units_per_em: int   # hhea and head
def font_info(path: Path) -> FontInfo                     # FontError on an unreadable font
class MdNode:        # frozen; kinds: paragraph, heading(level, id), list(ordered, start), item, strong, emphasis, code,
                     # code_block(lang), link(url), text, line_break, quote, rule
    kind: str; text: str; attrs: Mapping[str, str | int | bool]; children: tuple[MdNode, ...]
def parse_markdown(text: str) -> tuple[MdNode, ...]       # raw HTML comes back as literal text (agents write Vec<u8>);
                                                          # Markdown images: MarkdownError (use tb.image, alt required)
class Typeset:       # one compiled document
    pages: int
    warnings: tuple[str, ...]
    def pdf(self) -> bytes
    def png(self, ppi: float) -> list[bytes]
    def svg(self) -> list[bytes]
    def query(self, expr: str) -> object                    # a Typst expression against the laid-out document, as JSON
def typeset(entry: str, files: Mapping[str, bytes], fonts: Sequence[Path]) -> Typeset    # TypesetError with the message
def measure(texts: Sequence[tuple[str, str, float, int]], fonts: Sequence[Path]) -> list[tuple[float, float]]
    # (text, family, size_pt, weight) -> (width_pt, height_pt), shaped as Typst shapes it
def layout_graph(graph: Mapping[str, object]) -> Mapping[str, object]    # ELK JSON in, positions and routes out
class Rendered:      # frozen
    svg: str; warnings: tuple[str, ...]
def render_chart(spec: Mapping[str, Any], fonts: Sequence[Path]) -> Rendered
    # a Vega-Lite spec as SVG, each text's width Typst's, dates in UTC; InvalidError when Vega cannot draw it
def chart_scripts() -> tuple[str, ...]                    # the scripts render_chart runs (UTC dates, Vega, Vega-Lite),
                                                          # for an HTML page to draw the same charts live
class Mermaid:       # frozen
    svg: str; kind: str; smallest: float | None
def render_mermaid(source: str, config: Mapping[str, Any], fonts: Sequence[Path] | None,
                   icons: Mapping[str, Mapping[str, Any]], boxed: str) -> Mermaid
    # Mermaid 12.4.1 in a V8 runtime of its own on linkedom's DOM, each text's width Typst's; rects' CSS corners as
    # attributes, `boxed` elements' boxes as data-box; InvalidError with Mermaid's message; ExtraError without [mermaid]
class Picture:       # frozen
    svg: str; png: bytes
def picture(svg: str, fonts: Sequence[Path], ppi: float) -> Picture
    # the SVG with its text as outlines (only `fonts`), and a PNG drawn from it; InvalidError when it does not parse
```

### Rust where it removes a dependency or a workaround, not for speed

typst-py recompiles a deck in about 2 ms and ELK lays out 50 nodes in about 0.2 s warm: no speed need. The Rust core
crate, called only through the bindings and `engine`:

- **`typeset`**: Typst embedded as the `typst` crate. An in-memory world (no temp files), fonts from the brand only (an
  unknown font in an SVG otherwise falls back silently to a built-in serif), no clock (same input, same bytes), every
  Typst warning returned. Text is measured by the same shaping that draws it (fontTools widths ignore kerning: up to
  8 % off).
- **`markdown`**: `pulldown-cmark` parses agent text into a tree of plain nodes; no Python Markdown dependency.
- **`fonts`**: family, weights, default weight, italic and variable axes read natively, for the brand check, and
  the legacy family names Office selects a weight by; no fontTools.
- **`picture`**: an SVG's text outlined and the SVG drawn as PNG (`usvg`, `resvg`: Typst's own, no new crate), so an
  Office picture needs no font and its fallback matches it.

Condition: the `typst` crate fits the gate (under the 8 GB memory cap, cargo-deny passing, cold and warm gate times
reported). If not, typst-py stays behind the same `engine` interface and nothing above it changes.

Stays in Python: ELK runs as a vendored `elk.bundled.js` (elkjs 0.12.2, EPL-2.0, its licence and a NOTICE pointing to
the source beside it) in `mini-racer` (V8), with two one-line shims (`globalThis.global`, a microtask `setTimeout`);
layered, orthogonal routing, `hierarchyHandling=INCLUDE_CHILDREN`, ROOT coordinates, only known keys copied from the
result. Also Python: the public API, the block model, brand loading and checks, the writers, charts, the diagram
vocabulary (node kinds, icons, highlight), drawing and geometry checks: Rust measures and places, Python decides and
draws.

Install weight: about 50 MB of wheels (typst, mini-racer) and 0.75 MB of vendored Vega; matplotlib (the
`tabard[matplotlib]` extra, about 190 MB installed with numpy) only for `tb.chart()`. Light in
friction (pip only), not tiny. Each runtime dependency has its reason in `design-decisions.md`.

## Testing visual output without golden files

Properties and known-good / known-bad pairs, with oracles independent of the code:
- Same script, same bytes (a fixed document date; no clock).
- A deck renders one page per slide; a slide made to overflow gives exactly one problem naming that slide, a fitting
  one none.
- Every word of every text block can be extracted from the PDF (pypdf, in tests only); the PDF embeds exactly the
  brand's fonts.
- Metamorphic: the same document in two brands, or two modes, has the same pages and text, and every colour in the
  output belongs to the brand and mode that rendered it.
- Diagrams: no two nodes overlap and every box contains its children, by a brute-force rectangle oracle in the test;
  every link ends on the boundary of its nodes.
- Live HTML (`tools/check_html.py`, `poe html-render`, in `full` and CI): a report and a deck in headless Chromium,
  every request leaving the file refused and counted; a click and Enter open a level and the way back and Escape close
  it, the focus returning, after a click too; nothing focusable behind a slide's frame; Ctrl and the wheel zoom about
  the pointer (the point under it stays within a pixel) as far in as the drawing's `zoom` allows; the buttons zoom in
  and out (a double click twice) and fit the level, an opened one too; zoomed in, a drag moves the view with the
  pointer and the arrows pan; every level starts whole in a frame inside the window, on a desktop, a docs column and a
  phone (an embed with `view="readable"` at the readable floor); a plain wheel scrolls the page, a clicked drawing's
  too, and shows a hint once; the band is tinted on screen, not in print; print hides the buttons; in a deck a button zooms and the arrows still turn the slide; a
  tooltip shows and Escape hides it; reduced motion runs no animation, in a report's level or a deck's slide. No
  pixels.
- Overlaps: a diagram's link label over a node or another label is a problem of every output's `lint()` (a brute-force
  oracle over the SVG counts the same ones); `tabard check` (`browser`) must find nothing in a report and a deck crowded
  with diagrams that open levels, at a desktop's and a phone's width, and must name each overlap `tools/check_html.py`
  plants (`PLANTS`: a toolbar over the drawing, on a page and on a slide, a figure over a heading, a cut line, a tooltip
  on its node, motion that should rest, a broken script, ...); the crowded documents lint clean in PDF too.
- Brands: contrast against published WCAG pairs; colour distances against colour-science; any primary on any
  background gives a readable kit; a failing pair always holds a colour the kit gave; loading twice gives equal brands.
- Office: the file reopens with python-pptx / python-docx (tests only): the slide count, layouts and placeholder
  types, the theme's colours and fonts, all text, table cells, pictures with an SVG and a PNG; every placeholder and
  shape at its `pages` box to 0.01 pt; every relationship's target exists and every part has a content type. HTML:
  parses, ids unique, every image has alt text, all text present.
- Error contract: a misspelt option raises at once with the allowed values and the closest.
- Mutation-check the core (overflow detection, contrast and colour derivation, diagram checks).

PNG pages are for agents and people to look at, never asserted.

## Phases

0. Spike (throwaway): ELK in mini-racer, Typst, text widths. Scaffold, this document, the name guard.
1. Errors, problems, brand kits and the built-in theme, the block model, the engine (Rust core: typeset, markdown,
   fonts); then `Report` to PDF and PNG in both modes, the CLI: one vertical slice.
2. `Report` to HTML; `Deck` to PDF, PNG and HTML.
3. Diagrams: ELK layout, brand drawing, Lucide icons (ISC); Mermaid of every kind, drawn by Mermaid (experimental).
4. Charts: Vega-Lite (Altair) in the brand, static (Vega in V8) and live in HTML; matplotlib in the brand's style.
5. Office: PowerPoint and Word (native text, tables, metrics, shapes; figures as SVG with a fallback picture).
6. Agent polish: examples, README, the agent skill (`plugin/skills/using-tabard`, a Claude Code plugin).

Then a security audit before the first release.

v2: live diagrams in HTML (levels, tooltips, zoom, the frame), in; then scenes and their player in HTML, then a GIF of
a diagram's scenes ("Steps and animation", under Diagram).

## Keep it small

Dev tools and checks are welcome where they catch a real failure (slide overflow, brand contrast, input errors, the
gate); over-building them is an anti-pattern. Each phase builds the smallest thing that meets the goals above.
Deferred until evidence asks for them: a Google-specific export, EMF fallbacks, per-element width checks, restyling
foreign figures, CLI commands beyond `brand init` and `brand check`.

## Name guard

`tools/check_names.py` (in the gate) fails on any tracked file holding a word from a private list, stored only as
SHA-256 hashes.
