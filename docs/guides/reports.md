# Reports

A report is pages: a title block, a one-page summary, then Markdown and blocks, flowing from page to page.

```python
import tabard as tb

r = tb.Report(
    "Q3 reliability review",
    subtitle="Availability, incidents and what changes next",
    author="SRE team",
    date="October 2026",
)
r.summary(  # page 1, under the title: what the report covers, what it found, the numbers
    "This review covers July to September: availability, the incidents users saw, and what changes next.",
    "## Executive summary",
    "Every month met the **99.9 %** objective; August used 90 % of its error budget.",  # a string is Markdown
    tb.metrics(
        tb.metric("99.96 %", "availability", change="+0.03 pt"),
        tb.metric("4", "incidents", change="-2"),
        tb.metric("25 min", "to restore", change="-13 min"),
    ),
)
r.add(  # the report proper, under the summary (after a cover: from the next page)
    "## Incidents",
    "Four incidents reached users, two fewer than in Q2. Each has a written review.",
    tb.table(
        [
            ["12 Jul", "18 min", "A cold cache after a deploy"],
            ["4 Aug", "51 min", "A retry storm"],
            ["19 Aug", "22 min", "An expired certificate"],
            ["27 Sep", "9 min", "A key rotated early"],
        ],
        columns=["Date", "Duration", "Cause"],
        caption="Incidents that reached users",
    ),
    tb.note("Clients retried at once and without limit.", kind="warning", title="August: retries made it worse"),
    "## Next quarter",
    tb.columns(
        tb.card("Limit retries", "Backoff and a budget."),
        tb.card("Rotate keys", "From one calendar."),
        tb.card("Warm caches", "Before traffic moves."),
    ),
)
r.save("review.pdf")  # the suffix picks the format: .pdf .png .svg .html
r.save("review.png")  # pages to look at: review-1.png, ... (review-01.png from 10 pages)
r.save("review.docx")  # Word: editable text, tables and styles
r.save("review.pdf", "review.html")  # several files from one layout: each problem once
```

A site that serves the brand's fonts itself saves the page with `fonts="host"`, as for an embedded diagram
([Embedding](diagrams-embed.md)): no `@font-face`, the text names the brand's family then its generic one, and the
page's policy loads fonts from the site's own origin, where a diagram's download fetches them to carry them inside.
`Deck.save` and `Document.save` take it too; other formats ignore it.

## Plain for print, or the theme's full look

A report is plain by default: white paper, no page art, no ink-filled boxes. Each theme sets its plain look in its
`[plain]` keys ([Brands](brands.md)). `tb.Report(..., plain=False)` gives the theme's full look instead, for a screen:
its paper's colour and its page art. The look changes the pages only, never the title block: that is the next
choice. A plain report lays `[plain]` over the brand, so `brand.replace(...)` of a key `[plain]` also sets (page art,
the light paper) needs `plain=False` or the same change under `"plain"`.

## The line length: the kit's measure

A line of running text holds about 70 characters in the built-in theme, a comfortable length (45 to 75; Bringhurst's is
66; WCAG 1.4.8 AAA asks for at most 80). The kit sets it: `[page] measure`, the characters a line holds. A report's
paragraphs, lists, quotes and headings are at most that wide, centred, in every format: PDF, PNG and SVG, the web page
(its width scales with the reader's text size, as the characters do) and Word (each paragraph set in from both sides).
Figures, images, tables, metrics, cards, columns, equations and code keep the text's whole width, between the margins,
so they are as wide as they ever were. A measure wider than the text leaves it as wide as it is (`measure = 200`
keeps the old line length); a report in several columns is not narrowed (a column is the measure).

```python
import tabard as tb

brand = tb.Brand.load().replace({"page": {"measure": 55}})  # a narrower column for this one report
report = tb.Report("Harbour review", brand=brand)
print(brand.measure_width(), "mm")  # the width the text runs in
```

## The title block: a cover, a band or a title on the paper

The kit chooses how a report opens (`[page] title`: the built-in theme's is `"cover"`); `title_block=` chooses for one
report, over the kit, in the same words, the same in either look:

- `"cover"`: a page of its own in `[cover]`'s colours (the kit's `primary` with `on-primary` text, unless the kit sets
  `[cover] background`), with the kit's cover art; the summary on the next page, the
  report from the one after. A cover whose art keeps it dark (or light) in both modes names its ground, title and
  text as colours, `[cover] background = "#0B1320"`, `title = "#FFFFFF"`, `text = "#EEEEEE"`: a colour is the same in
  both modes, and the logo and the art come in the variant it needs; a role (the default) follows the mode. The polished choice for a report to share.
- `"band"`: the title, subtitle, author and date in a band across the first page in `[cover]`'s colours, then the
  summary and the report on the same page.
- `"plain"`: the same on the paper, in the text's colours, as a paper opens: title, byline, abstract, body. No ink.

```python
import tabard as tb

r = tb.Report("Weekly sync", date="7 December 2026", title_block="band")
r.summary("Two releases shipped; one waits on review.")
r.add("## Releases", "Sync 4.2 and the web app's new sharing page went out on Tuesday.")
assert r.save("weekly.pdf") == []  # one page: the band, the summary, the report
```

`title_block` and `layout=` are not given together: a layout names its own first page.

An office printer leaves the outer few millimetres of a sheet blank, so a plain report's title band stops
`[print] office` millimetres (5 in the built-in theme) from the paper's edges, where the full look runs it edge to
edge. `lint` names a margin narrower than that; `r.save("r.png", show_safe=True)` draws the edge as a dashed line to
look at.

## Amounts and a totals row

A column of numbers aligns right, and so does a column of amounts with a currency sign before or after (`£1,608.00`,
`-€3.50`, `55 €`, `$12k`). A totals row is a last row of `tb.cell(..., strong=True)`:

```python
import tabard as tb

quote = tb.Report("Quote", brand="tabard")
quote.add(
    tb.table(
        [
            ["Gi, adult", "£65.00"],
            ["Term of classes", "£1,608.00"],
            [tb.cell("Total", strong=True), tb.cell("£1,673.00", strong=True)],
        ],
        columns=["Item", "Amount"],
    )
)
quote.save("quote.png")
```

## Letters, memos, forms: text placed on the page

`tb.Report(..., layout="letter")` sets a report in a page layout: areas placed on the paper (an address, a date, a
routing box) and the content running around them. [Pages](pages.md).

## Lines in the margins: a confidential notice, the title in the footer

A report's pages are page layouts too: `report-band` (or `-plain`, `-cover`, as `[page] title` says) for the first,
`report-quiet` (or `-full`, as `[page] running` says) for the rest. A layout of your own that opens with the title
block (`title`) sets lines in the margins of every page: an area with an `edge` instead of a box sits in the top or
bottom margin, at the start of the line or (`align = "right"`) its end, in the running text's look.

```toml
# kits/fernhill/.tabard/layouts/confidential.toml
format = 1
medium = "page"
description = "A report that says on every page that it is confidential, its title and page number at the foot."
title = "band"             # the title block in a band, as a plain report's

[areas.body]               # no box: the kit's margins
takes = "flow"

[areas.notice]
takes = "text"
text = "**Confidential**: for the harbour board"
edge = "top"

[areas.title]
takes = "report"
show = ["title"]
edge = "bottom"

[areas.page]
takes = "report"
show = ["page"]
edge = "bottom"
align = "right"
```

```python
import tabard as tb

board = tb.Report("Berth fees for 2027", subtitle="For the harbour board", brand="kits/fernhill", layout="confidential")
board.add("## Proposal", "Hold the inner berths at this year's rates; raise the outer berths by 3 % from April. " * 40)
board.save("board.png")
```

For every report of a kit, name the file `report-quiet.toml` (or `report-full.toml`) instead: it takes the place of
tabard's own later pages, so every report has the line from page 2 (a `report-band.toml` puts it on the first page
too). HTML shows each text and logo in a margin's line once, in a row at its start, middle and end: a header's before
the title block, a footer's after the text, as the page's footer; the report's facts there (the page number, the
title) are for paper. A margin's line holds lines: a list, a quote or a code block in one is refused, as Word's header
cannot hold it.

A `logo` area takes an edge too: the kit's first logo, or the one `logo` names from `[logos]`, in the line, as tall as
`[space.page] logo`, in the variant the page's ground needs. Any area in a margin's line sits at its start (`align =
"left"`), its middle (`"center"`) or its end (`"right"`). A kit's mark at the foot of every page from the second:

```toml
# kits/quay/tabard.toml
name = "Quay"

[colors.light]
primary = "#1F7A8C"

[logos]
mark = "mark.svg"
```

```toml
# kits/quay/.tabard/layouts/report-quiet.toml
format = 1
medium = "page"
description = "A report's later pages: the kit's mark at the start of the foot, the page number at its end."

[areas.body]               # no box: the kit's margins
takes = "flow"

[areas.mark]
takes = "logo"
logo = "mark"
edge = "bottom"
align = "left"

[areas.page]
takes = "report"
show = ["page"]
edge = "bottom"
align = "right"
```

```python
from pathlib import Path

import tabard as tb

Path("kits/quay/mark.svg").write_text(  # the kit's mark: a square and a bar
    '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="12"><rect width="12" height="12" rx="3" '
    'fill="#1F7A8C"/><rect x="16" y="3" width="32" height="6" fill="#1F7A8C"/></svg>',
    encoding="utf-8",
)
fees = tb.Report("Berth fees for 2027", brand="kits/quay")
fees.add("## Proposal", "Hold the inner berths at this year's rates; raise the outer berths by 3 % from April. " * 40)
fees.save("fees.png")
fees.save("fees.html")
```

Word sets the logo as a picture in the footer's line.

## The summary page

`r.summary(...)` takes what `add` takes and sets it first, under the title, whenever it is called. After a cover it is a
page of its own and what `add` adds starts on the next; without one, the report runs straight on under it
(`r.add(tb.page_break(), ...)` gives it its page). Say what the report covers, give the executive summary and the key results
(`tb.metrics`, a chart); the introduction, the problem and the sections follow. The summary is one page: `lint()` and
`save()` name it when it runs over (`summary: the summary runs over its page (pages 1 to 2; it is one page)`).

## Blocks

| Block | What it is |
|---|---|
| a string | Markdown: headings, emphasis, lists, links, code, quotes; a pipe table is a `tb.table`, a ```` ```mermaid ```` fence a diagram (`tb.figure(tb.Diagram.from_mermaid(..))`) |
| `tb.metric(value, label, change=)`, `tb.metrics(*metrics)` | numbers to read at a glance, in a row |
| `tb.note(text, kind=, title=)` | a call-out: `info`, `success`, `warning` or `danger` |
| `tb.table(rows, columns=, caption=, markdown=False)` | rows as lists or dicts; in a report's HTML a "Download CSV" link under it; `markdown=True` reads each cell as inline Markdown (`**strong**`, `*emphasis*`, `` `code` ``, `[link](https://..)`) |
| `tb.cell(text, tone=, strong=)` | a table cell set apart (`tone="danger"`: `accent`, `muted`, `success`, `warning`, `danger`, colours of the brand's `[table]`; `strong=True`) |
| `tb.card(title, text)` | a small box with a title |
| `tb.columns(*items)` | items side by side |
| `tb.figure(source, caption=)` | a chart, a diagram or a matplotlib figure; a caption reads `$..$` as inline maths and `@fig:name` as a reference, no other Markdown |
| `tb.image(path, alt=, caption=, markers=)` | a PNG, JPEG or SVG; `alt` is required; an SVG's text is set in the kit's fonts, and text in another family is a problem; `markers` number parts of it ([below](#numbered-markers-on-an-image)) |
| `tb.page_break()` | what follows starts the next page (PDF, Word, a printed HTML page); two make one, none at the end |

Every value shows as written: format a number as it should read (`f"{units:,}"`). There are no sizes to set: a block
fits its place, and what doesn't fit is reported.

**Where a figure goes.** `tb.figure(..., place="here")`, the default, sets it in the text where it is written. One that
misses the foot of its page is drawn shorter to stay when its text allows (the kit's `[page] figure-shrink`), else moves
whole to the next page, and the text after it moves too. `place="top"`, `"bottom"` or `"auto"` (the edge nearer where it
is written) makes it a float, as in a journal: it sits at that edge of the page it lands on, or of the next when it does
not fit, and the text after it fills the room left. A float is drawn at its natural height, never shorter, and one taller
than a page is a problem (`float taller than a page`). `place` shapes PDF, PNG and SVG pages; HTML and Word keep every
figure in the text. In columns, a float sits in its column; with `wide=True` it spans them at the edge `place` names (`auto`
for `"here"`).

A report saves as an editable Word file too: [Office output](office.md).

A bullet list marks its levels with a bullet, an en dash and a middle dot, in turn, in every output: all three are in
any Latin font. A numbered list counts from the number its first item is written with (`7.` gives 7, 8, ...), in every output.

## Numbered markers on an image

`markers=[tb.marker(...)]` on `tb.image` draws numbered circles on the picture and lists them in a legend under its caption:

```python
from pathlib import Path

import tabard as tb

Path("chest.svg").write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 240" width="400" height="240">'
    '<rect width="400" height="240" fill="#2b3340"/><ellipse cx="200" cy="130" rx="150" ry="95" fill="#8d97a8"/>'
    '<rect x="188" y="40" width="24" height="90" rx="10" fill="#d8dde6"/></svg>',
    encoding="utf-8",
)
scan = tb.image(
    "chest.svg",
    alt="A drawing of a chest X-ray",
    caption="Chest, front view",
    markers=[
        tb.marker(x=0.50, y=0.35, label="1", note="Trachea"),
        tb.marker(x=0.15, y=0.15, label="2", note="Left lung", target=(0.32, 0.55)),
    ],
)
report = tb.Report("Chest", title_block="plain")
report.add(scan)
report.save("chest.png")
```

`x` and `y` are shares of the image (0 is its left or top edge, 1 the right or bottom), whatever its size or the width it
is drawn at. `label` is up to three characters, each label once on an image. `target` gives a marker's circle a leader
line to a point, for a circle set where there is room; a kit's `[marker] leader = "none"` draws none. A share outside 0
to 1 is an `InvalidError` naming the marker by its label.

The look is the kit's `[marker]` section: `fill`, `text` (the label's colour, which must read on the fill), `size` (a type
element), `weight`, `diameter` and `line` (ems of `size`), `ring` (an outline that keeps the circle apart from a busy
picture; `none` for no ring) and `leader`. The legend repeats each circle as a badge beside its note.

Circles are the kit's size in points, but never drawn on one another. Where two would be nearer than a ring's width (`line`)
at the size the picture is drawn, every circle on the image is drawn smaller, label and ring with it, as much as that
needs: the same rule in every output. Below the smallest size, a label at the brand's `minimum` type size, circles that
still touch are drawn there and reported: one problem a pair, naming the two markers. Move them apart on the picture,
or draw it larger (a bigger area, a wider column).

- PDF, PNG, SVG: the circles are drawn over the picture, the legend is text under the caption.
- HTML: the markers take the page's colours in both modes, and pointing at one shows its note as a tooltip in the page's
  look. The legend is a list under the caption, which a keyboard and a screen reader read.
- Word: the picture carries the circles; the legend is one Caption paragraph a marker (its label strong, then the note).
- PowerPoint: the picture carries the circles; the legend is a text box under the caption.
- In an image area of a slide or a page (`Deck.slide(photo=...)`, `Document.page(...)`) the picture is cropped to cover
  its area: the markers keep their places on the picture and are sized by the box it covers, and one the crop cuts off
  is a problem. An area has no caption,
  so it shows no legend. A slideshow and a proof page are drawn like the PDF: no tooltips.

## Emoji and other characters the kit's fonts lack

Emoji (🟢, ⚠️) are in no font tabard ships, and in few that a kit brings: a character none of the kit's fonts draws
shows as an empty box in PDF, PNG and SVG, and in HTML as whatever the reader's system substitutes. `save()` and `lint()`
name each one as a problem ("characters the brand's fonts lack", with the block it is in). tabard bundles no emoji
font (a colour one weighs megabytes and has its own licence), and a kit has no fallback font to name, so write what
the kit's fonts draw (a word, `*`, a letter in a coloured `tb.note`) or put a picture in its place (`tb.image`).

## Columns

`columns=2` sets the content in columns, as a journal does, the title block and the summary across the page above them: [Papers](papers.md#columns).
