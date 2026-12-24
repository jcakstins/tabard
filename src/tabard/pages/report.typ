// A report on its page layouts (`doc.sheets`: its first page's and its later pages'): on each page the areas at their
// boxes behind the content, its art under them, the areas at an edge in the running line in that margin with the kit's
// logo in its corner (`s.corner`), and the blocks in the flow, whose box gives the page's margins. The first page opens
// the flow with the title block its layout names (`title`): on the paper, in a band across it, or on a cover page of
// its own in `[cover]`'s colours, the content from the next.
//
// A document of pages without a flow (`doc.pages` of them) is the same with no blocks: a sheet per page, each its
// areas and art on its own ground.

#import "blocks.typ": (
  art, brand, doc, edge, figure-block, gap, hairline, headed, image-block, mark, prose, pt, render, setup, short, space, style, text-block,
)

#let front = doc.front
// the content in `doc.columns` columns, the title block and the summary across the page above them
#let split = doc.columns > 1
#let (first, later) = (doc.sheets.first(), doc.sheets.last())
// page `n`'s sheet: its own, the last for every page after (a report's later pages)
#let sheet(n) = doc.sheets.at(calc.min(n, doc.sheets.len()) - 1)

#let sides = (left: left, center: center, right: right)
#let downs = (top: top, middle: horizon, bottom: bottom)

// What a page area shows, in its voice: its Markdown, the report's facts a line each (the page's number for none), its
// image filling it, or the logo as large as it fits.
#let area-body(a) = setup({
  set text(font: a.font, size: pt(a.size), fill: rgb(a.color), weight: a.weight)
  set par(leading: a.leading * 1em)
  show: headed.with(a.size)
  if a.takes == "text" { text-block(a.content) }
  else if a.takes == "report" { a.lines.map(line => if line == none { counter(page).display() } else { line }).join(linebreak()) }
  else if a.takes == "image" { image(a.file, width: 100%, height: 100%, fit: "cover") }
  else {
    layout(size => {
      let wide = measure(image(a.file, height: size.height)).width
      if wide > size.width { image(a.file, width: size.width) } else { image(a.file, height: size.height) }
    })
  }
})

// A sheet's areas at their boxes, each where it aligns its content (a filled one on its colour, its content `inset`);
// once (`marked`), what each area's text needs of the height it has.
#let areas(s, marked) = for a in s.areas {
  let (x, y, w, h) = a.box.map(pt)
  let body = area-body(a)
  let inset = pt(a.inset)
  if a.fill != none { place(top + left, dx: x, dy: y, rect(width: w, height: h, fill: rgb(a.fill))) }
  place(top + left, dx: x, dy: y, block(width: w, height: h, inset: inset, align(sides.at(a.h) + downs.at(a.v), body)))
  // an image's mark, for the problems found about it (its page is where this area is drawn)
  if marked and a.takes == "image" {
    [#metadata(a.mark) <tabard-mark>]
  }
  if marked and a.takes in ("text", "report") {
    let need = measure(block(width: w - 2 * inset, body)).height
    [#metadata((area: a.name, page: here().page(), need: need.pt(), have: (h - 2 * inset).pt())) <tabard-area>]
  }
}

#let sheet-margin(s) = {
  let (x, y, w, h) = s.flow.map(pt)
  (left: x, top: y, right: pt(brand.paper.at(0)) - x - w, bottom: pt(brand.paper.at(1)) - y - h)
}

// The running line at one edge (top, bottom) of a page in sheet `s`: its areas there, at the line's start (left),
// middle (center) or end (right), a logo the kit's logo height tall, and the kit's logo where its corner is on that
// edge; none when nothing is. On the first page of each sheet, what each area needs of the height its margin gives it.
#let running-line(s, corner) = {
  let at = s.edges.filter(a => a.edge == corner)
  if at.len() == 0 and not s.corner.starts-with(corner) { return none }
  let body(a) = if a.takes == "logo" { mark(a.file) } else { area-body(a) }
  if here().page() <= doc.sheets.len() {
    for a in at {
      let need = measure(block(width: pt(s.flow.at(2)), body(a))).height
      place([#metadata((area: a.name, page: here().page(), need: need.pt(), have: a.have)) <tabard-area>])
    }
  }
  let side(h) = at.filter(a => a.h == h).map(body)
  edge(side("left"), side("center"), side("right"), corner, s)
}

#set document(title: front.title, author: if front.author == none { () } else { (front.author,) })
#set page(
  width: pt(brand.paper.at(0)),
  height: pt(brand.paper.at(1)),
  margin: sheet-margin(later),
  fill: rgb(brand.background),
  columns: doc.columns,
  header-ascent: doc.ascent * 100%,
  footer-descent: doc.ascent * 100%,
  background: context {
    let n = here().page()
    let s = sheet(n)
    // a layout's own ground (a cover is a page of its own, in its colour)
    if s.ground != brand.background and s.title != "cover" { place(rect(width: 100%, height: 100%, fill: rgb(s.ground))) }
    art(s.art)
    areas(s, n <= doc.sheets.len())
  },
  header: context running-line(sheet(here().page()), "top"),
  footer: context running-line(sheet(here().page()), "bottom"),
  // a preview's line at the safe edge, over everything
  foreground: if doc.guide != none {
    let (x, y, w, h) = doc.guide.box.map(pt)
    place(top + left, dx: x, dy: y, rect(
      width: w,
      height: h,
      stroke: (paint: rgb(doc.guide.color), thickness: pt(space.rule), dash: "dashed"),
    ))
  },
)

#set columns(gutter: pt(doc.gutter))
#show: setup
#show footnote.entry: set text(size: pt(style.text.caption_size))

// The title block: the rule over the title (`[cover] rule`), the title, then the subtitle, then the author and the
// date as quiet meta lines.
#let title-block(title-color, text-color) = {
  let c = style.cover
  let leading = style.text.heading_line_spacing * 1em
  let title = text(font: brand.fonts.heading, size: pt(c.title_size), weight: c.title_weight, fill: rgb(title-color), front.title)
  // how tall the title is (cap height to its last baseline), for Word, which sets its lines further apart
  place(context [#metadata(measure(block(width: pt(first.flow.at(2)), { set par(leading: leading); title })).height.pt()) <tabard-title>])
  if c.rule != none { block(below: pt(space.cell), line(length: c.rule_length * 100%, stroke: hairline(c.rule))) }
  set par(leading: leading)
  title
  if front.subtitle != none {
    block(above: gap, text(size: pt(c.subtitle_size), fill: rgb(text-color), front.subtitle))
  }
  // the author and the date a gap apart on a line, an author with lines of its own (affiliations) as they are, then the
  // date on a line: a long line wraps in its block
  let lines = front.byline.map(line => line.join(h(gap, weak: true)))
  if lines.len() > 0 {
    block(above: pt(space.section), text(size: pt(c.size), fill: rgb(text-color), lines.join(linebreak())))
  }
}

#if first.title == "cover" {
  // a page of its own in the cover's colours, its art (the kit's cover art) and areas behind, the title block at the
  // foot of its flow; the content follows
  page(
    columns: 1,
    margin: sheet-margin(first),
    fill: rgb(first.ground),
    header: context running-line(first, "top"),
    footer: context running-line(first, "bottom"),
    background: context { art(first.art); areas(first, true) },
    align(bottom, title-block(style.cover.title, style.cover.text)),
  )
}

// the first page's opening when it is not a cover: its flow starts where its box does, below the later pages' top
// margin, then the title block
#let opening() = {
  let lower = first.flow.at(1) - later.flow.at(1)
  if lower > 0 { v(pt(lower)) }
  if first.title == "band" {
    // across the paper to `doc.inset` from its edges (0: to the edges), its text where the flow is; never narrower
    // than its text
    let (x, _, w, _) = first.flow
    let side = brand.paper.at(0)
    let edge = calc.min(doc.inset, x, side - x - w)
    block(below: pt(space.section), move(dx: -pt(x - edge), block(
      width: pt(side - 2 * edge),
      fill: rgb(style.cover.background),
      inset: (left: pt(x - edge), right: pt(side - x - w - edge), y: pt(space.section)),
      title-block(style.cover.title, style.cover.text),
    )))
  } else if first.title == "plain" {
    block(below: pt(space.section), title-block(style.text.heading, style.text.muted))
  }
}

// the summary: the first `doc.summary` blocks, marked where they start and end (`lint` checks they share a page); after
// a cover the rest starts on the next page, else it runs on under it
// Where the content before figure or image `f` ends, which stays there when it moves to the next page, its height with
// its caption and its caption's, each with what leads into it (`lead`: headings, a short paragraph), which moves with it
// (the layout draws a figure that misses the page's foot again, and scales an image: `[page] figure-shrink`).
#let room(f, lead: none) = place(context [#metadata((
  mark: f.mark,
  height: measure(block(width: pt(f.width), { lead; render(f) })).height.pt(),
  caption: measure(block(width: pt(f.width), {
    lead
    if f.kind == "image" { image-block(f + (file: none)) } else { figure-block(f + (file: none)) }
  })).height.pt(),
)) <tabard-room>])
// Where the content before table `t` ends, which stays there when the table moves to the next page (the layout lets a
// table that moved whole and left much of its page empty split instead: `[page] empty`).
#let left(t) = place([#metadata(t.mark) <tabard-left>])
#let room-of(b, lead: none) = if b.kind in ("figure", "image") { room(b, lead: lead) } else { left(b) }

// A float: the block `body` at the top or foot of the page it lands on (`side`: top, bottom or auto, the nearer), or on
// the next when it does not fit there, the text after it filling the room it leaves. It spans the columns (`scope`
// "parent") or sits in one (the column); set from the left as in the flow (a float centres what it holds).
// Its height, measured at `width`, is marked for a problem when it is taller than a page.
#let floated(mark, body, side, scope, width) = place(side, scope: scope, float: true, clearance: gap, block(width: 100%, align(start, {
  place(context [#metadata((mark: mark, height: measure(block(width: pt(width), body)).height.pt())) <tabard-span>])
  body
})))

// A block across the columns: a float, as a journal's wide figure.
#let spanning(mark, body, side) = floated(mark, body, side, "parent", first.flow.at(2))

// Where a figure floats: the edge `place` names, for a wide one `auto` when it says `here`; none: in the text.
#let side-of(b) = if b.kind == "figure" and b.place != "here" {
  if b.place == "auto" { auto } else if b.place == "top" { top } else { bottom }
} else if split and b.wide { auto } else { none }

// In columns, the title block and the summary (the first `doc.summary` blocks, marked where they start and end: `lint`
// checks they share a page) span the page above them: on the first page, or alone on the page after a cover.
#if split {
  let summary = doc.blocks.slice(0, doc.summary)
  let titled = first.title != "cover"
  if titled or summary.len() > 0 {
    let head = {
      if titled { opening() }
      if summary.len() > 0 {
        [#metadata("start") <tabard-summary>]
        summary.map(render).join()
        [#metadata("end") <tabard-summary>]
      }
    }
    // its height, for the layout: the columns below it on its page are that much shorter than a page's
    place(top, scope: "parent", float: true, clearance: gap, block(width: 100%, align(start, {
      place(context [#metadata(measure(block(width: pt(first.flow.at(2)), head)).height.pt()) <tabard-head>])
      head
    })))
  }
  if summary.len() > 0 and first.title == "cover" { pagebreak() }
} else if first.title != "cover" { opening() }

// The headings that end the text before a wide block: they go into its span, so it never floats above the heading that
// introduces it.
#let carried = ()
#for (i, b) in doc.blocks.enumerate() {
  if split and i < doc.summary { continue }
  if not split and i == 0 and doc.summary > 0 [#metadata("start") <tabard-summary>]
  if not split and i == doc.summary and i > 0 {
    [#metadata("end") <tabard-summary>]
    if first.title == "cover" { pagebreak() }
  }
  let before = doc.blocks.at(i - 1, default: none)
  let next = doc.blocks.at(i + 1, default: none)
  let side = side-of(b)
  if split and b.wide {
    let lead = carried.map(prose).join()
    carried = ()
    spanning(b.mark, { lead; render(b) }, side)
  } else if side != none {
    floated(b.mark, render(b), side, "column", b.width)
  } else if split and b.kind == "text" and next != none and next.wide {
    let n = b.content.len()
    while n > 0 and b.content.at(n - 1).kind == "heading" { n -= 1 }
    carried = b.content.slice(n)
    render(b + (content: b.content.slice(0, n), keep: b.keep.slice(0, n)))
  } else if b.kind == "text" and next != none and next.kind in ("figure", "image", "table") and side-of(next) == none {
    // what leads into a figure, image or table moves with it: the text's last paragraph when it leads in (`keep`) and is
    // short, and the headings right above; its room is measured above them
    context {
      let items = b.content
      let kept = b.keep.last(default: false) and short(items.last(), b.width)
      let n = if kept { items.len() - 1 } else { items.len() }
      while n > 0 and items.at(n - 1).kind == "heading" { n -= 1 }
      let lead = items.slice(n).enumerate().map(((k, item)) => {
        if kept and n + k == items.len() - 1 { block(sticky: true, prose(item)) } else { prose(item) }
      }).join()
      render(b + (content: items.slice(0, n), keep: b.keep.slice(0, n)))
      room-of(next, lead: lead)
      lead
    }
  } else {
    if b.kind in ("figure", "image", "table") and (before == none or before.kind != "text") { room-of(b) }
    render(b)
  }
}
#if not split and doc.summary > 0 and doc.summary == doc.blocks.len() [#metadata("end") <tabard-summary>]
// a document's pages: one per sheet
#for _ in range(1, doc.pages) { pagebreak() }
