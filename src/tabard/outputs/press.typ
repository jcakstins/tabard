// Pages set on sheets for a print shop (`outputs/paged.py`, `press`): each sheet its size, each page of `pages.pdf`
// (drawn with its bleed) placed and cut to the part of it that shows there, and the crop marks as hairlines. Every
// number comes from `press.json`, in points.

#let job = json("press.json")

#set page(margin: 0pt)
#for (n, sheet) in job.sheets.enumerate() {
  if n > 0 { pagebreak() }
  set page(width: sheet.size.at(0) * 1pt, height: sheet.size.at(1) * 1pt)
  for cell in sheet.cells {
    let (x, y, w, h) = cell.shown.map(v => v * 1pt)
    place(top + left, dx: x, dy: y, box(width: w, height: h, clip: true, {
      place(top + left, dx: cell.at.at(0) * 1pt - x, dy: cell.at.at(1) * 1pt - y,
        image("pages.pdf", page: cell.page, width: job.page.at(0) * 1pt, height: job.page.at(1) * 1pt))
    }))
  }
  for (x1, y1, x2, y2) in sheet.marks {
    place(top + left, line(start: (x1 * 1pt, y1 * 1pt), end: (x2 * 1pt, y2 * 1pt), stroke: job.stroke * 1pt))
  }
}
