# tabard: start here

tabard makes reports, decks, letters, cards, badges, certificates and posters in a brand kit, from a short Python script:
write it, run it, read what `save()` returns, look at the PNG pages, fix, run again. `save()` and `lint()` return a list of
problems (empty: none); `save("r.pdf", "r.png", "r.html")` writes them all from one layout, each problem
once. A wrong argument raises at once and names the allowed values.

```text
tabard help                  this page, and the kit's page layouts and what each is for
tabard help TOPIC            a recipe: report paper deck letter card postcard badge certificate poster flyer invoice social band office print signature
tabard help sizes            every type size name, in points, for the kit
tabard example KIND          a complete script to run (every recipe but band, office, print and signature, plus two-column-paper and equations; --kit DIR)
tabard preview FILE          PNG pages of a .pdf, .pptx, .docx, .potx or .dotx, to look at
tabard check FILE.html       after saving HTML: what overlaps, is cut or fails axe-core (pip install 'tabard[check]')
print(brand.pages["card-front"])   a layout's areas: box in mm, size in pt, align, paper (brand = tb.Brand.load())
brand.save_logos("logos")         every logo in each variant as a transparent PNG, and logo-sheet.png (tabard help signature)
```

## Facts that are not obvious

- **Colour roles:** `background` is the kit's paper colour (white only in the plain look), `surface` a raised panel, `text`
  the ink, `primary` the accent. Never write a hex colour in a script.
- **Plain or full look:** a `Report` is plain by default (white paper, no page art); `plain=False` gives the theme's look;
  `title_block=` picks its opening, plain, band or cover, in either look.
  A `Deck` and a `Document` are in the kit's full look; `plain=True` makes a Document white.
- **Sizes are names** in a script, never points: display, title, heading, body, caption, label, table (`tabard help
  sizes`). Text never goes below the kit's minimum; too much text is a problem naming the page and area: cut words.
- **`align`** in a layout file: `top-left`, `top` (top, centred across), `top-right`; `left`, `center`, `right` (at the
  optical middle, a little above centre); `bottom-left`, `bottom`, `bottom-right`. `print(layout)` says each area's.
- **Art** in a page layout (`[[art]]`) is boxed in millimetres, as its areas are; in a slide layout, in shares of the
  slide. It may run off an edge and is cut at it. **Pictures** fill their box and are cropped to it (cover), never
  stretched: give a picture of the box's shape, or set `fit = "contain"` on a piece of `[[art]]` to show it whole.
- **A logo area** draws the kit's first logo, or the one its `logo = "<name>"` names from `[logos]`, in the variant made
  for the ground it sits on (the `on-dark` one on a dark ground). A logo is drawn whole, as large as its box holds.
- **A page layout's area** may give its own size in points (`size = 12`), never below the kit's minimum.
- **Files:** `.pdf` to share or print, `.png` to look at (`name-1.png`, ...), `.pptx` for a deck or a document, `.docx` for a
  report, `.html`. The format is the suffix.
- **Extras:** charts need `pip install "tabard[charts]"`, diagrams `"tabard[diagrams]"`, Mermaid diagrams
  (`tb.Diagram.from_mermaid`, any kind, experimental) `"tabard[mermaid]"`, `tb.chart()` `"tabard[matplotlib]"`
  (`"tabard[all]"`: every extra); without one, the first chart or diagram raises `ExtraError` naming it.
- **A kit** is a folder with a `tabard.toml`; `brand="folder"` on any document, or `TABARD_BRAND`, or the nearest
  `tabard.toml`. Change the look in the kit, never in the script.
