# Postcard: a picture front and a message back

`postcard` (a picture filling the front, an optional caption, the logo) and `postcard-back` (the message, a word in the
stamp's place, the address), drawn for a 148 x 105 mm postcard. A `tb.Document`, in the kit's full look.

```python
from pathlib import Path

import tabard as tb

picture = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 20"><rect width="30" height="20" fill="#1F7A8C"/>'
Path("photo.svg").write_text(picture + '<rect y="13" width="30" height="7" fill="#0B4F5C"/></svg>', encoding="utf-8")

card = tb.Document("Harbour open day postcard")
card.page(layout="postcard", picture=tb.image("photo.svg", alt="The harbour at dawn"), caption="Fernhill Harbour")
card.page(
    layout="postcard-back",
    message="Come and see the pilot boats on 14 June.  \nThe harbour team",
    stamp="Stamp",
    address="Ms A Reed  \n12 Dock Road  \nBristol BS2 0AB",
)
print(card.save("postcard.pdf", bleed=3) or "no problems")
card.save("postcard.png")
```

- `photo.svg` stands for your picture (PNG, JPEG, WebP or SVG; the script writes a stand-in). It fills the area and is cropped to it, never stretched:
  give one of about the area's shape (`print(tb.Brand.load().pages["postcard"])` gives the box in mm).
- Print: `tabard help print`.
