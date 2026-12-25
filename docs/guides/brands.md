# Brands

A brand is a kit: a folder with a `tabard.toml` and its fonts (and, if it likes, logos, art and slide layouts). A name
and a primary colour make a complete kit; every other value comes from the built-in theme. `tabard brand init` writes
them all out, commented, to change; `tabard brand init DIR --from tabard` copies a built-in theme instead, its slide and
page layouts included ([Change a built-in layout](pages.md#change-a-built-in-layout)).

Two made-up kits:

```toml
# kits/fernhill/tabard.toml
name = "Fernhill"

[colors.light]
primary = "#7B2D8E"
secondary = "#1F7A8C"

[fonts]
heading = "fonts/Lexend.ttf"
body = "fonts/Lexend.ttf"

[table]
header = "primary"
header-text = "on-primary"
```

```toml
# kits/tidewater/tabard.toml
name = "Tidewater"

[colors.light]
primary = "#1D3557"
background = "#EEF2F6"

[fonts]
heading = "fonts/CourierPrime.ttf"

[table]
header = "primary"
header-text = "on-primary"
stripes = true
```

The same slide in each:

```python
import tabard as tb

branches = [
    {"Branch": "Millbrook", "Sunday visits": 410, "Staff hours": 22},
    {"Branch": "Eastgate", "Sunday visits": 365, "Staff hours": 20},
    {"Branch": "Riverbend (forecast)", "Sunday visits": 380, "Staff hours": 21},
]
for kit in ("fernhill", "tidewater"):
    d = tb.Deck("Opening on Sundays", brand=f"kits/{kit}")  # or TABARD_BRAND, or the nearest tabard.toml
    d.slide("Two branches already open on Sundays", tb.table(branches, caption="Visits per Sunday, autumn 2026"))
    assert d.save(f"{kit}.png") == []  # save() returns the problems it found
```

## What a kit sets

- **Colours** by role (`primary`, `secondary`, `background`, `text`, the status colours, a chart series), for a light
  mode and, if it has one, a dark mode; what it leaves out is derived and checked.
- **Fonts** as files in the kit: one for headings, one for body text, one for code. A role may name an installed family
  instead (`body = "Courier Prime"`): its files are found when the kit loads, which fails naming the family where it is
  not installed (`TABARD_FONT_PATHS`: folders to look in instead of the system's). Files in the kit travel with it.
  `tabard:Name.otf` names a font tabard ships outside any kit (STIX Two, `STIXTwoMath-Regular.otf` among them) instead of a copy of it.
  A condensed cut is a family of its own (`Barlow Condensed` next to `Barlow`): name it as its files do. Text in a
  logo or icon SVG is set in these fonts, and so is text in a piece of `[art]`: `brand check` names an SVG whose `font-family` is none of them, so outline
  that text in the logo's editor or give the kit the font, and an SVG whose text, measured in the kit's font, runs past
  the `viewBox` (the page clips it there: a tag line cut short), naming the file and the variant.
  A system font you name is embedded in the output like a kit's own: check its licence before publishing HTML or PDFs publicly.
- **Type, space and page:** the type scale, margins and gaps, a report's title block, where the logo sits; the
  **measure** (`[page] measure`, the characters a line of running text holds: 70 in the built-in theme, where 45 to
  75 reads comfortably and WCAG 1.4.8 AAA asks for at most 80): a report's paragraphs, lists, quotes and headings run
  at most that wide, centred, while figures, tables, metrics, cards and diagrams keep the text's whole width; a
  measure wider than the text leaves it as wide as it is, so `measure = 200` keeps the old line length; a report in columns is not narrowed; how far
  in from a printed page's edge text is safe (`[print]`: `office` for a printer at home or work, `trim` for a print
  shop's cut, `guide` the colour of the line `show_safe` draws), and a print shop's rules `lint` checks (`minimum`,
  the smallest text in points; `avoid-white` and `avoid-black`, no pure white or black).
- **Citation numbers:** `[citations] form` sets the in-text numbers of a numbered citation style (IEEE, Vancouver, AMA,
  Elsevier): `style` (the default) leaves each style's own, `superscript` raises them without brackets, `brackets` sets them
  in line. An author-date style ignores it.
- **Each element's look** (tables, notes, cards, charts, diagrams), by role and type element, never a hex or a size (but a report's `[cover]` ground, title and text, which may be a colour that stays the same in both modes).
- **Logos and art** behind every slide or page, its boxes free to bleed off the edge (`box = [-0.2, 0, 1.4, 1]`): SVG
  is best, sharp at any size; PNG, JPEG and WebP work too. And **layouts** of its own ([Decks and layouts](decks.md)).
  `[logos]` usually wants a square `mark` beside the full lockup, for small places (`[icons] mark = { logo = "mark" }`
  puts it on a diagram's node). `[art] opacity` is how strongly a piece is drawn when it sets none; a piece's own
  `opacity = 1` keeps a small accent (a rule, a dot) at full strength under a faint kit default. `[[art.slide]]` sits behind every layout at once, so `lint` names each slide where it lies under a table, a figure or
  a number at more than `[art] under-content` opacity (0: none); raise it for a deliberate watermark, or give a layout
  `kit-art = false`.
- **Its plain look** for print (`[plain]`): keys of the file itself, laid over the kit when a report is plain, its
  default; `table.header = "sunken"` under `[plain]` keeps ink-filled table heads off paper. The built-in theme's
  fill what a kit leaves out: white paper, no page art. The plain look changes the pages only: `[plain]` holds no
  `page.title` and no `cover.*` (the kit refuses them), as a report's title block is the same in both looks
  ([Reports](reports.md)).

A kit that fails a check (text below WCAG contrast, an unknown key, a missing font) doesn't load, and the error names
every problem at once. Contrast is checked in each mode. Text must reach 4.5:1 on what it sits on, and a status colour
3:1 on the background: below that the kit does not load. What a reader needs to follow a drawing, at 3:1 (WCAG 1.4.11)
on its ground, is reported, not refused: each series colour, a diagram's links, icons, highlight and focus ring, a
chart ramp's strongest colour, a marker's ring against its circle, and each of those on a ground the kit's art makes
under content. A kit with faint graphics loads, and a faint graphic makes a drawing harder to follow without making
text unreadable. `Brand.lint()` lists them, each `save()` and `lint()` of a report, deck or document returns them (once
per document, for the mode it draws), and `tabard brand check` prints them and exits 1. Outlines, grid lines and
decoration are left out. `tabard brand check` draws a specimen of it.

A kit's `tabard.toml` and its layout files nest tables, inline tables and arrays at most 32 levels deep (a dotted key
counts a level for each part; the built-in kits reach 4). A deeper file does not load: `not valid TOML: tables and keys
nest at most 32 levels`, the same on every Python.

## The logos as images

`brand.logo(name, variant)` is the path of one logo file. `brand.save_logos(folder)` writes all of them as PNG files to
hand out (a web page, an email signature, a social profile), each variant of each logo, and `logo-sheet.png`, one
picture of them all, each on the ground it is made for. An SVG is drawn at three pixels to its own unit (`ppi=` changes
that), its text in the kit's fonts; a PNG, JPEG or WebP logo is copied as it is.

```python
from pathlib import Path

import tabard as tb

kit = Path("kits/lochside")
(kit / "logos").mkdir(parents=True, exist_ok=True)
(kit / "tabard.toml").write_text(
    'name = "Lochside"\n\n[colors.light]\nprimary = "#1D3557"\n\n[logos]\nmark = "logos/mark.svg"\n', encoding="utf-8"
)
(kit / "logos" / "mark.svg").write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><circle cx="20" cy="20" r="18" fill="#1D3557"/></svg>',
    encoding="utf-8",
)

for file in tb.Brand.load(kit).save_logos("lochside-logos"):  # mark-on-light.png, mark-on-dark.png, logo-sheet.png
    print(file)
```

### An email signature

An email client draws no web fonts, no `<style>` and no layout of its own, so a signature is a table with inline styles in
the kit's colours and font, and the logo is the PNG `save_logos` wrote, which you host. `tabard help signature` prints
the script (the recipe is the one place it lives); `tabard check signature.html` opens the file in a browser and names a
link or text that fails.

## Type sizes

A layout's `size` and an element's style name a size, never points: the kit's type scale sets them (a base size per
medium, times the scale's ratio once per step). In the built-in theme, in points (`tabard help sizes --kit KIT` prints
any kit's):

| size | page | slide |
|---|---|---|
| `display` | 40.1 | 83.9 |
| `title` | 25.6 | 53.7 |
| `heading` | 16.4 | 34.4 |
| `body` | 10.5 | 22.0 |
| `caption` | 8.4 | 17.6 |
| `label` | 8.4 | 17.6 |
| `table` | 8.4 | 22.0 |
| `h1` | 16.4 | 34.4 |
| `h2` | 13.1 | 27.5 |
| `h3` | 10.5 | 22.0 |
| `h4` | 10.5 | 22.0 |
| `h5` | 10.5 | 22.0 |
| `h6` | 10.5 | 22.0 |
| `minimum` | 7.5 | 14.0 |

`h1` is the `heading` size, each deeper level a step smaller, never below `body`; nothing is set below `minimum`, not
even on a layout scaled down to a small paper.

For a fuller look at what kits can do, see the [gallery](../gallery.md): four kits, from editorial to bold product.
Every key: `tabard brand init`, or the built-in theme in `src/tabard/kits/tabard/tabard.toml`.
