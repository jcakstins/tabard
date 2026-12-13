# Print: bleed, crop marks, sheets, checks

Options of `save()` on a `Report`, `Deck` or `Document` (PDF; bleed also PNG and SVG):

| Option | What it does |
|---|---|
| `bleed=3` | each page 3 mm larger on every side; the paper colour, art and pictures that reach an edge run out to it |
| `marks=True` | crop marks where to cut, outside the bleed |
| `sheet="a4"` | as many pages as fit side by side on each A4 sheet, cut apart along shared lines |
| `duplex=True` | with a sheet: pages as front and back pairs, each sheet of backs mirrored behind its fronts |
| `copies=10` | with a sheet: each page (each pair, with `duplex`) is set 10 times: one card fills the sheet; fewer than the sheet holds, and the next card's copies share it |
| `format=` | on the document: the paper by name (`FORMATS`) or size, `"85x55 mm"`, `"3.5x2 in"`, `"1080x1920 px"` (a pixel is a point; `social-story`, `social-square`, `social-portrait`, `social-link`; a PNG of one has exactly its pixels); a layout scales to it |

```python
import tabard as tb

cards = tb.Document("Cards")
cards.page(layout="card-front", name="Ana Berg", role="Harbour Master")
cards.page(layout="card-back", company="Fernhill Harbour")
print(cards.save("cards-for-print.pdf", bleed=3, marks=True) or "no problems")
```

What `save()` and `lint()` check, so you need not open the PDF: text taller than its area; text or a logo nearer the
edge than the kit's safe distance (`[print] trim`, 3 mm, for a document; `office`, 5 mm, for a report); text below the
kit's minimum size (`[print] minimum` when it sets one); pure white or black where the kit sets `avoid-white` or
`avoid-black`; characters the fonts lack. Every font a PDF uses is embedded; an Office file only names its fonts.

A report opens with the kit's `[page] title`, in either look; `tb.Report(..., title_block="plain")` for a title on
the paper with no ink, `"band"` or `"cover"` in the kit's `[cover]` colours.

Look at the result: `tabard preview cards-for-print.pdf` (PNG pages); `save("x.png", show_safe=True)` draws the safe edge.
