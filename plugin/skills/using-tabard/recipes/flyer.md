# Flyer and price list

`flyer` is built in: A5 portrait, the logo and a title on a band of the kit's `primary`, a picture, a few lines, a call
to action and the contact details on a band at the foot. `price-list` is a report: the title in a band, the logo in the
margin, a table that runs over as many pages as it needs, a note and the page number at the foot.

```python
import tabard as tb

flyer = tb.Document("Beginners' course", brand="tabard")
flyer.page(  # Markdown by area; two spaces at a line's end break it
    layout="flyer",
    title="Never tried it? Start here.",
    body="Six weeks from scratch: the basics, how to fall safely.  \n**Starts Monday 11 January**",
    cta="£69 for six weeks. First class free.",
    contact="Book at fernhill.example  \nUnit 4, Quay Street, Bristol BS1 4XX",
)  # picture=tb.image("photo.jpg", alt="...") fills the box under the title, cropped to it
print(flyer.save("flyer.pdf") or "no problems")  # also .png to look at; format="a4" on tb.Document for a larger one

prices = tb.Report("Prices 2027", layout="price-list")
prices.place(note="Prices include VAT.")
prices.add(tb.table([[f"Class {n}", f"{n * 5 + 10}.00"] for n in range(1, 60)], columns=["Class", "Price (£)"]))
print(prices.save("prices.pdf") or "no problems")
```

- The logo is drawn in the variant the band needs and the title is checked on it: no colour in the script.
- A flyer's picture area is optional: without one the panel shows. `footer="VAT no. 123 456 789"` is an optional line
  (a legal line, a web address) above the foot band.
