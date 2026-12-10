# Poster: one page, any size

`poster` is drawn for A4 and scales to any paper (`format="a2"`, `"a3"`, `"18x24 in"`): a kicker, the logo, a headline, an
optional picture, a few lines of text, the details on the kit's colour at the foot.

```python
from pathlib import Path

import tabard as tb

picture = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 20"><rect width="30" height="20" fill="#1F7A8C"/>'
Path("photo.svg").write_text(picture + '<rect y="13" width="30" height="7" fill="#0B4F5C"/></svg>', encoding="utf-8")

poster = tb.Document("Open day poster", format="a3")
poster.page(
    layout="poster",
    kicker="Open day",
    headline="See the harbour from the pilot boats",
    picture=tb.image("photo.svg", alt="Pilot boats at the quay"),
    text="Tours every hour, the lock in action at noon, tea on the quay.",
    details="**Saturday 14 June, 10:00 to 16:00**  \nFernhill Harbour, 4 Quay Street",
)
print(poster.save("open-day.pdf", bleed=3) or "no problems")
poster.save("open-day.png")
```

- `photo.svg` stands for your picture (the script writes a stand-in); it fills its area, cropped to it, never stretched. Leave `picture` out for text only.
- Sizes scale with the paper and never go below the kit's minimum. Print: `tabard help print`.
