// A deck: one page per slide, each laid out by its layout (docs/design.md, "Layouts"): a grid of named areas over the
// content box, each drawn by what it takes (the title, Markdown, an image, metrics, the deck's facts, a body of
// blocks); the layout's background and art (the kit's, then its own) under them, the logo and the slide number in the margins. Everything comes
// from `document.json`: colours resolved, sizes in points, the layout's shares and names as data.
//
// Laid out in layers (`doc.layered`), each slide is drawn as its ground (the background, art, number and logo) and
// then once per piece (each area in the layout's order, a body an item at a time), the other pieces hidden in place:
// an HTML slideshow stacks the layers and brings the pieces in one by one. Markers (plain metadata, which takes no
// space) say where each slide starts and ends, and where each area's content landed and whether it fits. Measuring
// (`doc.rooms`), a body holds nothing and says how much room it has.

#import "blocks.typ": art, boxes, brand, doc, figure-block, hairline, headed, located, pt, render, running, setup, space, style, text-block

#let front = doc.front

#set document(title: front.title, author: if front.author == none { () } else { (front.author,) })
#set page(width: pt(brand.paper.at(0)), height: pt(brand.paper.at(1)), margin: pt(space.margin))
#show: setup

#let mark(value, name) = [#metadata(value)#label(name)]

// Piece `n` of a slide: drawn when the whole slide is (`layer` none) or when its own layer is, else hidden in place.
#let shown(layer, n, body) = if layer == none or layer == n { body } else { hide(body) }

#let sides = (left: left, center: center, right: right)

// Text in an area's voice: its size, colour, font, weight and line spacing.
#let voice(a, body) = {
  set text(font: a.font, size: pt(a.size), fill: rgb(a.color), weight: a.weight)
  set par(leading: a.leading * 1em)
  show: headed.with(a.size)
  body
}

// Metrics set large, side by side, no tiles: each value in the area's voice, its label and change under it. Laid out
// whole, a value wider than its column marks what it needs and has: it would run into the next one.
#let numbers(s, a) = {
  let items = a.content.items
  grid(
    columns: (1fr,) * items.len(),
    column-gutter: pt(space.section),
    ..items.map(m => located(m.box, "block", {
      // placed: a measure takes no room, so the value starts at the cell's top (a block would add a gap above it)
      if not (doc.layered or doc.rooms) {
        place(layout(size => {
          let need = measure(voice(a, m.value)).width
          if need > size.width {
            mark((slide: s.number, area: a.name, value: m.value, need: need.pt(), have: size.width.pt()), "tabard-wide")
          }
        }))
      }
      // the cell space under the value's descenders (a comma's tail), not its baseline
      voice(a, text(bottom-edge: "descender", m.value))
      block(above: pt(space.cell), text(size: pt(a.label_size), fill: rgb(a.label), {
        set par(leading: style.text.line_spacing * 1em)
        m.label
        if m.change != none { linebreak(); m.change }
      }))
    })),
  )
}

// A body item; a display equation is the slide's focus, in its own size (`[slide] equation-size`); text is set at the
// area's size, its headings in their share of it.
#let item-block(a, b) = if b.kind == "equation" { set text(size: pt(style.slide.equation_size)); render(b) } else if b.kind == "text" {
  set text(size: pt(a.size))
  show: headed.with(a.size)
  render(b)
} else { render(b) }

// What an area holds, its hairline over it; each piece shown in its own layer.
#let held(s, a, layer) = {
  let rule = if a.rule != none { line(length: a.rule_length * 100%, stroke: hairline(a.rule)); v(pt(space.cell), weak: true) }
  if a.takes == "body" {
    if doc.rooms {
      // the room the body's other items leave its figures, under its hairline, and the height each figure gives its
      // caption
      rule
      for item in a.items {
        if item.block.kind != "room" { item-block(a, item.block) } else {
          block(height: 1fr, width: 100%, layout(size => {
            let captions = s.slots.map(f => {
              measure(block(width: pt(f.width), figure-block((mark: none, box: none, file: none, width: f.width, caption: f.caption)))).height.pt()
            })
            mark((slide: s.number, room: size.height.pt(), captions: captions), "tabard-room")
          }))
        }
      }
    } else {
      shown(layer, a.piece, rule)
      for item in a.items { shown(layer, item.piece, item-block(a, item.block)) }
    }
  } else {
    shown(layer, a.piece, {
      rule
      if a.takes == "title" { located(a.box, "block", voice(a, s.title)) }
      else if a.takes == "metrics" { numbers(s, a) }
      else { located(a.box, "block", voice(a, text-block(a.content))) }
    })
  }
}

// `body` where the area sets it in its box: at its top, its bottom, or the theme's optical middle (`[slide]
// body-position`) of the room it leaves; an area as tall as its content has no room to share. The box keeps its
// height whatever it holds, so content too tall for it runs past it (and is a problem) instead of growing its row.
#let placed(a, body) = {
  if not a.fills { body } else {
    let at = if a.v == "top" { 0 } else if a.v == "bottom" { 1 } else { style.slide.body_position }
    block(width: 100%, height: 100%, breakable: false, { v(at * 1fr); body; v((1 - at) * 1fr) })
  }
}

// An area other than an image: its fill (to the slide's edge where it bleeds; as tall as its rows when they all have a
// height, `fixed`), its content where it sits, and (laid out whole) a marker of where that content landed, what it
// needs and what it has. `natural`: as tall as its content, unmarked, to measure a content-tall row by.
#let framed(s, a, layer, fixed: false, natural: false) = {
  set align(sides.at(a.h))
  let body = held(s, a, layer)
  let content = if natural { placed(a, body) } else if doc.rooms and a.takes == "body" { block(width: 100%, height: 100%, body) } else if doc.layered or doc.rooms { placed(a, body) } else {
    layout(size => {
      let need = measure(block(width: size.width, body)).height
      let at = if not a.fills or a.v == "top" { 0 } else if a.v == "bottom" { 1 } else { style.slide.body_position }
      place(top + left, context {
        let here = here().position()
        mark((
          slide: s.number, area: a.name, x: here.x.pt(), y: (here.y + calc.max(0pt, size.height - need) * at).pt(),
          page: here.page, top: here.y.pt(), width: size.width.pt(), need: need.pt(), have: size.height.pt(),
          fills: a.fills,
        ), "tabard-area")
      })
      placed(a, body)
    })
  }
  if a.fill == none { content } else {
    let (l, t, r, b) = a.bleed.map(pt)
    shown(layer, a.piece, block(
      width: 100%, height: if fixed and not natural { 100% } else { auto }, fill: rgb(a.fill), inset: pt(space.band),
      outset: (left: l, top: t, right: r, bottom: b), content,
    ))
  }
}

// An image area: the image filling its box, cropped (to the slide's edge where it bleeds; a circle the largest its box
// holds), its veil over it; then the areas set over it.
#let photo(s, a, layer) = {
  shown(layer, a.piece, layout(size => {
    let (l, t, r, b) = a.bleed.map(pt)
    let picture = image(a.file, width: 100%, height: 100%, fit: "cover", alt: a.alt)
    // with boxes: where the picture landed, cropped and bled
    let photo-mark(x, y, width, height) = if boxes {
      place(top + left, context {
        let at = here().position()
        [#metadata((box: a.box, part: "block", page: at.page, x: (at.x + x).pt(), y: (at.y + y).pt(), width: width.pt(), height: height.pt())) <tabard-box>]
      })
    }
    if a.crop == "circle" {
      let side = calc.min(size.width, size.height)
      let x = (size.width - side) * (if a.h == "left" { 0 } else if a.h == "right" { 1 } else { 0.5 })
      let y = (size.height - side) * (if a.v == "top" { 0 } else if a.v == "bottom" { 1 } else { 0.5 })
      photo-mark(x, y, side, side)
      place(top + left, dx: x, dy: y, box(width: side, height: side, radius: 50%, clip: true, picture))
    } else {
      photo-mark(-l, -t, size.width + l + r, size.height + t + b)
      place(top + left, dx: -l, dy: -t, box(
        width: size.width + l + r, height: size.height + t + b, clip: true,
        radius: if a.crop == "rounded" { pt(space.radius) } else { 0pt },
        {
          picture
          if a.overlay != none {
            place(top + left, rect(width: 100%, height: 100%, fill: rgb(a.overlay).transparentize((1 - a.opacity) * 100%)))
          }
        },
      ))
    }
  }))
  for o in a.over { place(top + left, block(width: 100%, height: 100%, framed(s, o, layer, fixed: true))) }
}

#let area(s, a, layer, fixed) = grid.cell(
  x: a.cells.at(1), y: a.cells.at(0), rowspan: a.cells.at(2), colspan: a.cells.at(3),
  if a.takes == "image" { photo(s, a, layer) } else { framed(s, a, layer, fixed: fixed) },
)

// The layout's rows, each content-tall one (`auto`) holding a filled area given the height of the tallest area lying in
// it alone, so the fill can reach its bottom: Typst resolves a height of 100% in an `auto` row against the page. Other
// `auto` rows stay so, and still run onto the next page when too tall (an overflow, then a problem).
#let rows(s, width) = {
  let l = s.layout
  let gap = pt(l.gap)
  let unit = (width - gap * (l.columns.len() - 1)) / l.columns.sum()
  let wide(a) = l.columns.slice(a.cells.at(1), a.cells.at(1) + a.cells.at(3)).sum() * unit + gap * (a.cells.at(3) - 1)
  l.rows.enumerate().map(((row, share)) => {
    let alone = s.areas.filter(a => a.cells.at(0) == row and a.cells.at(2) == 1 and a.takes != "image")
    let filled = s.areas.any(a => a.fill != none and row >= a.cells.at(0) and row < a.cells.at(0) + a.cells.at(2))
    if share != none { share * 1fr } else if alone.len() == 0 or not filled { auto } else {
      calc.max(..alone.map(a => measure(block(width: wide(a), framed(s, a, none, natural: true))).height))
    }
  })
}

// The slide's number, its footer and its logo, each in its corner of the margins, centred in the margin's height; in one
// corner, the number nearer the content. The footer takes the width between the margins that the number and the logo
// leave at the foot, and wraps in it.
#let chrome(s) = {
  let l = s.layout
  let corners = (:)
  let (margin, tall) = (pt(space.margin), pt(space.logo))
  if l.number { corners.insert("bottom-right", (("number", running(str(s.number))),)) }
  if l.logo != none {
    corners.insert(l.logo.at, corners.at(l.logo.at, default: ()) + (("logo", image(l.logo.file, height: pt(space.logo))),))
  }
  if s.footer != none {
    let beside = corners
    let words = running(s.footer)
    let footer = context {
      let taken = beside.pairs().filter(((at, _)) => at.starts-with("bottom")).map(((_, items)) => items).flatten()
        .filter(item => type(item) != str).map(item => measure(item).width + pt(space.gap)).sum(default: 0pt)
      box(width: calc.min(page.width - 2 * margin - taken, measure(words).width), words)
    }
    corners.insert("bottom-left", (("footer", footer),) + corners.at("bottom-left", default: ()))
  }
  // with boxes, each item marks where it landed (centred in its place's height): the number, the logo
  let marked(part, item) = if boxes {
    place(top + left, context {
      let (at, size) = (here().position(), measure(item))
      let y = at.y + (tall - size.height) / 2
      [#metadata((slide: s.number, part: part, page: at.page, x: at.x.pt(), y: y.pt(), width: size.width.pt(), height: size.height.pt())) <tabard-chrome>]
    })
  }
  for (at, items) in corners {
    let (v, h) = at.split("-")
    place(
      (if v == "top" { top } else { bottom }) + (if h == "left" { left } else { right }),
      dx: if h == "left" { margin } else { -margin },
      dy: (if v == "top" { 1 } else { -1 }) * (margin - tall) / 2,
      stack(dir: ltr, spacing: pt(space.gap), ..items.map(((part, item)) => box(height: tall, {
        marked(part, item)
        align(horizon, item)
      }))),
    )
  }
}

// One page of slide `s`: the whole slide (`layer` none), its ground (0) or one piece (1, 2, ...).
#let slide-page(s, layer) = {
  let ground = layer == none or layer == 0
  let l = s.layout
  let (ml, mt, mr, mb) = l.margins.map(pt)
  page(
    margin: (left: ml, top: mt, right: mr, bottom: mb),
    fill: if ground { rgb(l.background) } else { none },
    background: if ground { art(l.art) },
    foreground: if ground { chrome(s) },
    {
      mark((slide: s.number, layer: if layer == none { 0 } else { layer }), "tabard-slide")
      context {
        let rows = rows(s, page.width - ml - mr)
        let fixed(a) = rows.slice(a.cells.at(0), a.cells.at(0) + a.cells.at(2)).all(row => row != auto)
        grid(
          columns: l.columns.map(share => share * 1fr),
          rows: rows,
          gutter: pt(l.gap),
          ..s.areas.map(a => area(s, a, layer, fixed(a))),
        )
      }
      if layer == none { mark(s.number, "tabard-end") }
    },
  )
}

#for s in doc.slides {
  if doc.layered {
    for layer in range(s.pieces + 1) { slide-page(s, layer) }
  } else {
    slide-page(s, none)
  }
}
