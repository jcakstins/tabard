# Band: a logo and text on a colour

A band is a rectangle of the kit's colour, drawn under areas of a page layout: a flyer's header, a card's foot. Draw it
as `[[art]]` in a layout file of the kit's `.tabard/layouts/`; a logo area on it is drawn in the variant its colour needs
(`on-dark` on a dark band) and its text is checked on it. Colours are roles (`primary`, `on-primary`), never hex.

```python
from pathlib import Path

import tabard as tb

layout = """\
format = 1
medium = "page"
description = "A notice: the logo and a headline on a band, the details under it."
paper = "a5"

[[art]]
shape = "rect"
color = "primary"
box = [0, 0, 148, 50]

[areas.logo]
takes = "logo"
box = [10, 10, 60, 14]

[areas.headline]
takes = "text"
box = [10, 28, 128, 14]
color = "on-primary"
size = "heading"
font = "heading"

[areas.details]
takes = "text"
box = [10, 60, 128, 60]
"""
kit = Path("kit")
(kit / ".tabard" / "layouts").mkdir(parents=True, exist_ok=True)
(kit / "tabard.toml").write_text('name = "Fernhill"\n\n[colors.light]\nprimary = "#1F5C73"\n', encoding="utf-8")
(kit / ".tabard" / "layouts" / "notice.toml").write_text(layout, encoding="utf-8")

notice = tb.Document("Notice", brand="kit")
notice.page(layout="notice", headline="Harbour closed on Sunday", details="The lock reopens on Monday at 06:00.")
print(notice.save("notice.pdf") or "no problems")
notice.save("notice.png")
```

- A logo and text are read on the topmost rectangle of art that holds their whole box; a box only partly on it is read on
  the paper. A picture of art is not read for colour.
- `fill = "primary"` on a text area is a band of that area's own box, its text in by `[space.page] band` (a kit's, 5 mm
  built in); a 10 mm strip of small text wants `band = 2`.
- A kit whose dark mode sets another `primary` changes the band and its `on-primary` text together.
- Art in a page layout is boxed in millimetres and may run off an edge, into a bleed (`save(..., bleed=3)`).
