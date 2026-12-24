// What each block of tabard's content model looks like. Everything comes from `document.json`: the brand's resolved
// styles (colours, sizes in points, weights), its spaces in points, and the content. User text is only ever placed as
// text (`text(s)`, `raw(s)`), never evaluated, but a math string: `maths` evaluates it in math mode, and tabard has
// checked it (`check_math`) to be Typst math syntax and nothing else before it is data here.

#let doc = json("document.json")
#let brand = doc.brand
#let style = brand.styles
#let space = brand.space
#let pt(x) = x * 1pt
#let hairline(color) = pt(space.rule) + rgb(color)
#let gap = pt(space.gap)

// A block that marks where it lands, for the problems found about it before the layout.
#let marked(mark, body) = block(width: 100%, {
  [#metadata(mark) <tabard-mark>]
  body
})

// Where `body` landed, for a writer that places each block again (`doc.boxes`: a deck for PowerPoint): a mark of its
// top-left corner and its size in points, under its block's `id` and the `part` of it (the block, its caption). The
// layout is the same with marks or without.
#let boxes = doc.at("boxes", default: false)
#let located(id, part, body) = if not boxes or id == none { body } else {
  layout(size => {
    let height = measure(block(width: size.width, body)).height
    place(top + left, context {
      let at = here().position()
      [#metadata((
        box: id, part: part, page: at.page, x: at.x.pt(), y: at.y.pt(), width: size.width.pt(), height: height.pt(),
      )) <tabard-box>]
    })
    body
  })
}

// Art behind the content (a slide's or a page's): SVGs cropped to their boxes (drawn at their opacity already),
// shapes in their colours at theirs.
#let art(pieces) = for piece in pieces {
  let (x, y, w, h) = piece.box.map(pt)
  let fill = if piece.color != none { rgb(piece.color).transparentize((1 - piece.opacity) * 100%) }
  place(top + left, dx: x, dy: y, {
    if piece.file != none { box(width: w, height: h, clip: true, image(piece.file, width: 100%, height: 100%, fit: "cover")) }
    else if piece.shape == "rect" { rect(width: w, height: h, fill: fill) }
    else {
      let side = calc.min(w, h)
      place(top + left, dx: (w - side) / 2, dy: (h - side) / 2, circle(radius: side / 2, fill: fill))
    }
  })
}

// --- prose -------------------------------------------------------------------------------------------------------------

#let maths(source, display: false) = math.equation(eval(source, mode: "math"), block: display)

#let run(r) = {
  let body = if r.code { raw(r.text) } else if r.math { maths(r.text) } else if r.text == "\n" { linebreak() } else { text(r.text) }
  if r.small_caps { body = smallcaps(body) }
  if r.script == "super" { body = super(body) } else if r.script == "sub" { body = sub(body) }
  if r.strong { body = strong(body) }
  if r.emphasis { body = emph(body) }
  if r.link != none { body = link(r.link, body) }
  if r.label != none { body = link(label(r.label), body) }
  body
}

// a footnote's mark is a run with the paragraphs of its note; Typst numbers the notes and sets them at the foot
#let runs(items) = items.map(r => if r.footnote != none {
  footnote(r.footnote.map(words => runs(words)).join(parbreak()))
} else { run(r) }).join()

// A caption under what it names (a figure, an image); `over`: above it (a table), kept with what follows it. `words`: its
// runs, text and inline maths.
#let caption(words, id: none, over: false) = if words != none {
  let said = located(id, "caption", text(size: pt(style.text.caption_size), fill: rgb(style.text.muted), runs(words)))
  if over { block(below: pt(space.cell), sticky: true, said) } else { block(above: pt(space.cell), said) }
}

// `depth`: how many lists enclose `item`, which picks a bullet list's marker (`blocks.MARKERS`, the one every writer draws:
// Typst's own default second marker is a glyph the kits' fonts lack, and its own depth skips numbered lists)
// `item.inset`: running text set in from each side so its lines are no wider than the brand's measure (`pages.inset`)
#let prose(item, depth: 0) = {
  let side = pt(item.inset)
  let narrow(body) = if side == 0pt { body } else { block(inset: (x: side), body) }
  if item.kind == "paragraph" and item.entry != none {
    // a reference-list entry (`[references]`): its number in its colour, the text after it; hanging, the lines after
    // the first start under the text
    let r = style.references
    let number = text(fill: rgb(r.number), runs(item.entry))
    let head = if item.entry.len() > 0 { [#number#h(0.4em, weak: true)] } else { [] }
    narrow(text(size: pt(r.size), if r.hanging {
      // the number in a column `entry_hang` ems wide (of the entry's own size), the text beside it
      // (an entry with no number, as in author-date styles, starts at the margin and hangs its other lines)
      let front = if item.entry.len() > 0 { box(width: brand.entry_hang * 1em, head) } else { [] }
      par(hanging-indent: brand.entry_hang * 1em, [#front#runs(item.runs)])
    } else { par([#head#runs(item.runs)]) }))
  } else if item.kind == "paragraph" {
    narrow(par(runs(item.runs)))
  } else if item.kind == "heading" {
    show heading: set block(inset: (x: side))
    if item.label == none {
      heading(level: item.depth + 1, runs(item.runs))
    } else {
      [#heading(level: item.depth + 1, runs(item.runs)) #label(item.label)]
    }
  } else if item.kind == "list" {
    // a block, so a list keeps the space between blocks from the text around it
    let entries = item.items.map(entry => entry.map(part => prose(part, depth: depth + 1)).join())
    block(inset: (x: side), if item.ordered { enum(start: item.start, ..entries) } else { list(marker: [#brand.markers.at(calc.rem(depth, brand.markers.len()))], ..entries) })
  } else if item.kind == "quote" {
    // `[quote]`: quiet by default; a kit sets it large, in its heading font, ruled down the left: a pull quote
    let q = style.quote
    block(
      breakable: false,  // a quote and who said it stay on one page
      inset: (left: pt(space.pad) + side, right: side),
      stroke: if q.rule != none { (left: hairline(q.rule)) },
      text(
        font: brand.fonts.at(q.font),
        size: pt(q.size),
        weight: q.weight,
        fill: rgb(q.color),
        style: q.style,
        item.content.map(prose).join(),
      ),
    )
  } else if item.kind == "code" {
    raw(item.code, block: true)
  } else if item.kind == "rule" {
    line(length: 100%, stroke: hairline(style.text.rule))
  }
}

// Whether paragraph `item`, `width` points wide, is short enough to move with what it leads into: at most `[page]
// lead-in` lines (a longer one stays: moving it would leave its page half empty). Needs context.
#let short(item, width) = brand.lead_in > 0 and {
  let most = par(range(brand.lead_in).map(_ => [x]).join(linebreak()))
  measure(block(width: pt(width), prose(item))).height <= measure(block(width: pt(width), most)).height
}

// an item `keep` marks (a paragraph leading into what follows it) stays on that one's page when short, as a heading does
#let text-block(t) = t.content.enumerate().map(((i, item)) => {
  if t.at("keep", default: ()).at(i, default: false) {
    context if short(item, t.width) { block(sticky: true, prose(item)) } else { prose(item) }
  } else { prose(item) }
}).join()

// --- boxes: notes, cards, metric tiles ----------------------------------------------------------------------------------

#let box-of(fill: none, stroke: none, height: auto, body) = block(
  width: 100%,
  height: height,
  fill: rgb(fill),
  stroke: stroke,
  radius: pt(space.radius),
  inset: pt(space.pad),
  breakable: false,
  body,
)

// A box's title over its text (`size` the text's): further from it than the text's lines from each other.
#let box-title(size, title) = block(below: style.text.title_gap * pt(size), title)

#let note(n, height: auto) = {
  let s = style.note
  let (color, fill) = s.at(n.note)
  box-of(fill: fill, stroke: hairline(color), height: height, {
    set text(fill: rgb(s.text), size: pt(s.size))
    // a danger note names its kind in a word: its red may sit close to the brand's own
    if n.note == "danger" {
      box-title(s.size, text(size: pt(s.title_size), weight: s.title_weight, upper(n.note.first()) + n.note.slice(1)))
    }
    if n.title != none {
      box-title(s.size, text(size: pt(s.title_size), weight: s.title_weight, n.title))
    }
    text-block(n.body)
  })
}

#let card(c, height: auto) = {
  let s = style.card
  box-of(fill: s.background, stroke: hairline(s.border), height: height, {
    box-title(s.size, text(
      font: brand.fonts.heading,
      size: pt(s.title_size),
      weight: s.title_weight,
      fill: rgb(s.title),
      c.title,
    ))
    set text(fill: rgb(s.text), size: pt(s.size))
    text-block(c.body)
  })
}

#let tile(m, height: auto) = {
  let s = style.metric
  box-of(fill: s.background, stroke: hairline(s.border), height: height, {
    set par(leading: style.text.heading_line_spacing * 1em)
    // the cell space under the value's descenders (a comma's tail), not its baseline
    text(font: brand.fonts.heading, size: pt(s.value_size), weight: s.value_weight, fill: rgb(s.value), bottom-edge: "descender", m.value)
    block(above: pt(space.cell), text(size: pt(s.label_size), {
      set par(leading: style.text.line_spacing * 1em)
      text(fill: rgb(s.label), m.label)
      if m.change != none {
        linebreak()
        text(fill: rgb(s.change), m.change)
      }
    }))
  })
}

// Items side by side, in columns `widths` wide (lengths; without them, equal); the boxes among them all as tall as the
// tallest, which grows with its content, so no text is ever cut at a box's edge; anything shorter sits at `position` in
// the row's height (0 top, 1 bottom).
#let row(items, widths: none, position: 0) = layout(size => {
  let n = items.len()
  let widths = if widths == none { ((size.width - gap * (n - 1)) / n,) * n } else { widths }
  let height = calc.max(..items.zip(widths).map(((item, width)) => measure(block(width: width, item(auto))).height))
  // at the top (a page's columns), a cell is as tall as its content: one that splits across pages (a long table,
  // its header repeated) takes the room it needs there, more than measured whole
  let cell(item) = if position == 0 { item(height) } else {
    block(height: height, { v(position * 1fr); item(height); v((1 - position) * 1fr) })
  }
  grid(columns: widths, column-gutter: gap, ..items.map(cell))
})

// --- tables, figures, images ---------------------------------------------------------------------------------------------

// Content kept on one page when it fits on one (a table, a code block), else left to split across pages.
#let whole(body) = context {
  let margin = pt(space.margin)
  let tall = measure(block(width: page.width - 2 * margin, body)).height
  block(breakable: tall > page.height - 2 * margin, body)
}

// A table: whole on one page when it fits, unless `t.flow` (the layout sets it when moving whole would leave much of
// a page empty: `[page] empty`); split before each row of `t.breaks` (0: start on a new page), which the layout sets
// when a split by itself leaves a page too few rows (`[table] split-rows`). Each part repeats the header.
// `nested` (in columns, where a page break cannot sit): a part after the first is kept whole, with the caption, so it
// starts the next page; the columns start on a new page for a break before row 0.
#let table-block(t, nested: false) = {
  let s = style.table
  // with boxes, the first cell of each row marks where the row starts; each data row says on which page it lands
  let row-start(y, body) = if boxes { [#metadata((box: t.box, row: y)) <tabard-row>] + body } else { body }
  let styled(body) = {
    set text(size: pt(s.size), fill: rgb(s.text))
    set par(leading: style.text.line_spacing * 1em)
    body
  }
  // a cell's own tone (a colour of `[table]`) and strength; plain cells are as the table's text
  let cell(value, look) = {
    let shown = if look.tone != none { text(fill: rgb(s.at(look.tone)), runs(look.runs)) } else { runs(look.runs) }
    if look.strong { text(weight: style.text.strong_weight, shown) } else { shown }
  }
  let rows(from, to) = table(
    columns: t.widths.map(pt),
    align: (x, _) => if t.numeric.at(x) { right } else { left },
    inset: pt(space.cell),
    stroke: (_, y) => if y > 0 { (top: hairline(s.border)) },
    fill: (_, y) => if y == 0 { rgb(s.header) } else if s.stripes and calc.even(from + y) { rgb(s.stripe) },
    table.header(..t.columns.enumerate().map(((x, name)) => {
      let cell = text(weight: s.header_weight, fill: rgb(s.header_text), name)
      if x == 0 { row-start(0, cell) } else { cell }
    })),
    ..t.rows.slice(from, to).enumerate(start: from).map(((y, cells)) => (
      row-start(y + 1, [#metadata((table: t.mark, row: y)) <tabard-split>] + cell(cells.first(), t.looks.at(y).first())),
      ..cells.slice(1).enumerate(start: 1).map(((x, value)) => cell(value, t.looks.at(y).at(x))),
    )).flatten(),
  )
  // the caption is over the table, kept with its first rows
  if t.breaks.len() == 0 {
    let kept = if t.flow { block } else { whole }
    marked(t.mark, styled(kept({ caption(t.caption, id: t.box, over: true); located(t.box, "block", rows(0, t.rows.len())) })))
  } else {
    if t.breaks.first() == 0 and not nested { colbreak(weak: true) }
    caption(t.caption, id: t.box, over: true)
    let edges = (0, ..t.breaks.filter(row => row > 0), t.rows.len())
    for part in range(edges.len() - 1) {
      let drawn = styled(rows(edges.at(part), edges.at(part + 1)))
      if part == 0 { marked(t.mark, located(t.box, "block", drawn)) }
      else if nested { block(breakable: false, drawn) }
      else { colbreak(); drawn }
    }
  }
}

// A figure and its caption; without a file (`file` none), the caption alone under an empty place: what the caption
// takes from a figure's room.
#let figure-block(f) = marked(f.mark, whole({
  if f.file == none { block(height: 0pt) } else { located(f.box, "block", image(f.file, width: pt(f.width))) }
  caption(f.caption, id: f.box)
}))

// The legend of an image's markers, under its caption: each marker's badge (as the image draws it) and its note.
#let legend(items, id: none) = if items.len() > 0 {
  let s = style.marker
  let badge(label) = box(
    width: pt(s.diameter * s.size), height: pt(s.diameter * s.size), radius: 50%, fill: rgb(s.fill),
    align(center + horizon, text(size: pt(s.size), weight: s.weight, fill: rgb(s.text), label)),
  )
  block(above: pt(space.cell), located(id, "legend", grid(
    columns: (auto, 1fr), column-gutter: pt(space.cell), row-gutter: pt(space.cell) / 2, align: horizon,
    ..items.map(item => (badge(item.label), text(size: pt(style.text.caption_size), fill: rgb(style.text.color), item.note))).flatten(),
  )))
}

// An image and its caption, the image `i.scale` of the place's width, centred (the layout scales one that misses a page's
// foot: `[page] figure-shrink`); without a file, the caption alone: what the caption takes from an image's room.
#let image-block(i) = marked(i.mark, whole({
  if i.file == none { block(height: 0pt) } else {
    align(center, located(i.box, "block", image(i.file, width: i.scale * 100%, alt: i.alt)))
  }
  caption(i.caption, id: i.box)
  legend(i.legend, id: i.box)
}))

// A display equation, centred, its number (`e.tag`, "(1)") at the right edge; kept whole. One wider than its column (with
// room for the number on both sides, so the maths stays centred) is marked, for a problem.
#let equation-block(e) = block(width: 100%, breakable: false, above: gap, below: gap, marked(e.mark, located(e.box, "block", {
  place(layout(size => {
    let tag = if e.tag != none { measure(e.tag).width } else { 0pt }
    let need = measure(maths(e.source, display: true)).width + 2 * tag
    if need > size.width [#metadata((mark: e.mark, need: need.pt(), have: size.width.pt())) <tabard-wide-maths>]
  }))
  grid(
    columns: (1fr, auto, 1fr),
    align: (left + horizon, center + horizon, right + horizon),
    [],
    maths(e.source, display: true),
    if e.tag != none { e.tag } else { [] },
  )
})))

// --- page chrome: the running text, the logo in its `[page] logo` corner ------------------------------------------------

#let running(words) = text(size: pt(style.running.size), fill: rgb(style.running.text), words)

// A logo in a running line: the file `file`, the kit's logo height tall.
#let mark(file) = image(file, height: pt(space.logo))

// One edge of a page in sheet `s`: what sits at its start, its middle and its end, the kit's logo (the file in the
// variant the page's ground needs) in its corner (`s.corner`). Without a middle, the end takes the room it needs and
// the start the rest.
#let edge(start, middle, end, corner, s) = {
  if s.corner == corner + "-left" { start.insert(0, mark(s.logo)) }
  if s.corner == corner + "-right" { end.push(mark(s.logo)) }
  let slot(items) = stack(dir: ltr, spacing: gap, ..items)
  if middle.len() == 0 {
    grid(columns: (1fr, auto), align: (left + horizon, right + horizon), slot(start), slot(end))
  } else {
    grid(
      columns: (1fr, auto, 1fr),
      align: (left + horizon, center + horizon, right + horizon),
      slot(start),
      slot(middle),
      slot(end),
    )
  }
}

// --- any block ----------------------------------------------------------------------------------------------------------

#let render(b, height: auto, nested: false) = {
  if b.kind == "text" {
    // a text that opens with a heading keeps the heading's space above it, which its box would take inside
    let body = located(b.box, "block", text-block(b))
    if boxes and b.box != none and b.content.first().kind == "heading" { block(above: pt(space.section), body) } else { body }
  }
  else if b.kind == "note" { located(b.box, "block", note(b, height: height)) }
  else if b.kind == "metrics" { marked(b.mark, row(b.items.map(m => h => located(m.box, "block", tile(m, height: h))))) }
  else if b.kind == "card" { located(b.box, "block", card(b, height: height)) }
  else if b.kind == "columns" {
    if b.items.any(item => item.kind == "table" and item.breaks.contains(0)) { colbreak(weak: true) }
    row(b.items.map(item => h => render(item, height: h, nested: true)), widths: b.widths.map(pt), position: b.position)
  }
  else if b.kind == "table" { table-block(b, nested: nested) }
  else if b.kind == "figure" { figure-block(b) }
  else if b.kind == "image" { image-block(b) }
  else if b.kind == "equation" { equation-block(b) }
  // weak: two in a row, or one at the end, leave no empty page
  else if b.kind == "break" { pagebreak(weak: true) }
}

// Headings in text whose body size is `base` points: each level's share of the brand's body size, times `base`. In a
// flow `base` is the body size, so a heading is the brand's own size; in a text area of its own size it keeps its share.
#let headed(base, body) = {
  let t = style.text
  show heading: it => block(above: pt(space.section), below: gap, sticky: true, {
    set par(leading: t.heading_line_spacing * 1em)
    text(
      font: brand.fonts.heading,
      size: pt(brand.headings.at(it.level - 1) / t.size * base),
      weight: t.heading_weight,
      fill: rgb(t.heading),
      it.body,
    )
  })
  body
}

// The look of everything the blocks hold: text, headings, links, code.
#let setup(body) = {
  let t = style.text
  let code = style.code
  set text(font: brand.fonts.body, size: pt(t.size), fill: rgb(t.color), lang: "en")
  set par(leading: t.line_spacing * 1em, spacing: gap)
  set block(spacing: gap)
  set list(spacing: t.line_spacing * 1em)
  set enum(spacing: t.line_spacing * 1em)
  // strong text at the brand's weight: Typst's `strong` adds `delta` to the weight around it, so none is added
  set strong(delta: 0)
  show strong: set text(weight: t.strong_weight)
  show link: it => underline(text(fill: rgb(t.link), it))
  show: headed.with(t.size)
  // a range of numbers (550–650) is not broken after its dash, which Typst's line breaking allows
  show regex("[0-9]+–[0-9]+"): box
  show raw: set text(font: brand.fonts.mono, size: pt(code.size), fill: rgb(code.color))
  // Typst sets maths in its own default font unless told: the kit's math font
  show math.equation: set text(font: brand.fonts.math)
  show raw.where(block: true): it => whole(block(
    width: 100%,
    fill: rgb(code.background),
    radius: pt(space.radius),
    inset: pt(space.pad),
    it,
  ))
  body
}
