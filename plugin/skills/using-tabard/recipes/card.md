# Business cards: a Document, a front and a back per person

A `tb.Document` holds pages without a flow; `page(layout=..., **areas)` fills one, each area by name (Markdown; two spaces
at a line's end break it). `card-front` and `card-back` are drawn for 85 x 55 mm (`format="us-business-card"` for 3.5 x 2
in: the layout scales). In the kit's full look: the `background` role is the kit's paper colour (`plain=True` for white).

```python
import tabard as tb

cards = tb.Document("Business cards")
for name, role, email in [("Ana Berg", "Harbour Master", "ana@fernhill.example")]:
    cards.page(layout="card-front", name=name, role=role, contact=f"+44 117 496 0123  \n{email}")
    cards.page(layout="card-back", company="Fernhill Harbour", line="fernhill.example")
print(cards.save("business-cards.pdf", bleed=3, marks=True) or "no problems")  # for the print shop
cards.save("business-cards-sheet.pdf", sheet="a4", duplex=True)  # 10 to an A4 sheet, backs behind fronts
cards.save("business-cards.png")  # business-cards-1.png (front), -2.png (back)
```

- `print(tb.Brand.load().pages["card-front"])`: each area's box (mm), size (pt), align and whether it is optional.
- The logo area draws the kit's first logo (a kit's own card may name another: `logo = "stacked"`), in the variant made
  for its ground; it is filled for you, never passed.
- Too long a name or line is a problem naming the page and area: shorten it; type never shrinks below the kit's minimum.
- Print: `tabard help print`. To edit: `cards.save("business-cards.pptx")`.
