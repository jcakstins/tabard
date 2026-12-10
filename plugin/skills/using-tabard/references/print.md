# Cards, badges, certificates, posters: pages to print

**When:** the user wants business cards, postcards, name badges, a certificate or a poster, or a print shop's file
(bleed, crop marks, many to a sheet). For a report or a letter, `report.md`.

## Steps

1. Pick the layout: `card-front` and `card-back`, `postcard` and `postcard-back`, `badge`, `certificate`, `poster`.
   `print(tb.Brand.load().pages["badge"])` lists its areas and which are optional.
2. One `page(layout=..., **areas)` per page, a front then its back for each card. The paper is the one the first
   layout is drawn for (85 by 55 mm cards, A6 badges, A4 across certificates); `format=` changes it (`"us-business-card"`,
   `"a2"` for a poster: the layout scales).
3. Save `.png` to look at, `.pdf` for the print shop with `bleed=3` and, if they ask, `marks=True`; to print at home,
   `sheet="a4"` (and `duplex=True` for fronts and backs); `.pptx` if the user wants to edit it.

```python
# /// script
# requires-python = ">=3.12"
# ///
import tabard as tb

people = [("Ana Berg", "Harbour Master", "ana@fernhill.example"), ("Joe Hale", "Chief Pilot", "joe@fernhill.example")]
cards = tb.Document("Business cards")
for name, role, email in people:
    cards.page(layout="card-front", name=name, role=role, contact=f"+44 117 496 0123  \n{email}")
    cards.page(layout="card-back", company="Fernhill Harbour", line="fernhill.example")
print(cards.save("business-cards.pdf", bleed=3, marks=True) or "no problems")
cards.save("business-cards-sheet.pdf", bleed=3, marks=True, sheet="a4", duplex=True)
cards.save("business-cards.png")
```

## Rules

- A contact or address is a line each: end a line with two spaces, or write `\n` after two spaces as above.
- A text too long for its area is a problem naming the page and the area: shorten it, never shrink the type.
- A document is in the kit's full look (its paper colour, its art); `plain=True` only when the user asks for white paper.
- Bleed, marks and sheets are PDF's (bleed also PNG and SVG); a `.pptx` has none: say so when handing it over.
- Text or a logo nearer the trim than the kit's safe edge (`[print] trim`, 3 mm in the built-in theme) is a problem
  naming the page and the area: move it in. `save("cards.png", show_safe=True)` draws that edge to look at; never
  hand the print shop a file saved with it.
- A kit's own card: a file named like the built-in one in the kit's layouts folder. Every box in it, `[[art]]` too, is
  millimetres on the card; a size is a type element or points (`size = 12`, at least the kit's minimum); a logo area
  takes `logo = "<name>"` from `[logos]`. Pictures keep their shape: a logo fits inside its box, art and images cover
  theirs, centred.
