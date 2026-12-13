# A brand kit

**When:** the user wants their own look: their colours, fonts or logo. A kit made from existing reports and decks:
`kit-from-material.md`.

A kit is a folder in the user's project (`kits/<name>/`, never inside tabard or this plugin) holding a `tabard.toml`,
its font files and its logos. A name and a primary colour make a complete kit; everything else comes from tabard's
theme until the kit sets it.

## Steps

1. Ask for what they have: the brand's colours (hex), font files (TTF or OTF they may use; else propose a free OFL
   family close to theirs, and download it only with their OK), a logo as SVG (a light and a dark variant if they have
   both).
2. Write the starter kit, every key commented with what it does:

```shell
uvx --from TABARD tabard brand init kits/harbour
```

3. Edit `kits/harbour/tabard.toml`: uncomment and set only what the brand decides. Colours are roles: `primary` (the
   brand colour; fills and headings), `secondary` (a small accent), `background`, `text`, `series` (chart colours, in
   order). Fonts and logos are paths inside the kit folder.

```toml
# kits/harbour/tabard.toml
name = "Harbour"

[colors.light]
primary = "#0B4F6C"
secondary = "#E4572E"
background = "#FAFAF7"

[table]
header = "primary"
header-text = "on-primary"
```

   With files: `[fonts]` `heading = "fonts/Brand-Bold.ttf"`, `body = ["fonts/Brand-Regular.ttf",
   "fonts/Brand-Italic.ttf"]`; `[logos]` `main = "logo.svg"` (or `[logos.main]` with `on-light` and `on-dark`), and
   `[page]` `logo = "bottom-right"` to place it on every page and slide; `[icons]` `main = "logo.svg"` (the same form,
   SVG with a `viewBox`, no `<style>`) lets a diagram's node show it: `g.add("Hub", icon="main")`.

4. Check it until it says no problems; it draws a specimen with every element and a slide of every layout:

```shell
uvx --from TABARD tabard brand check kits/harbour --out kits/harbour/specimen.pdf
```

5. Use it: `tb.Deck(..., brand="kits/harbour")` (or `tb.Report`). Without `brand=`, tabard takes the nearest
   `tabard.toml` up from the working folder, so a kit at the project's root applies to every script there.

```python
# /// script
# requires-python = ">=3.12"
# ///
import tabard as tb

d = tb.Deck("Harbour in numbers", brand="kits/harbour")
d.slide("Harbour in numbers", layout="cover", subtitle="The year so far")
d.slide(
    "Visits doubled", layout="numbers", numbers=tb.metrics(tb.metric("2x", "visits"), tb.metric("41", "new berths"))
)
print(d.save("harbour.pdf") or "no problems")
d.save("harbour.png")
```

## Checks

- `brand check` reports no problems. A kit with a problem (a colour pair below contrast, an unknown key, a missing
  font) does not load, and the message names every problem: fix each in the kit, never by loosening a check.
- Look at the specimen and the sample PNGs: brand colour where it should lead, text readable, the logo clear of
  content. A dark mode only if the brand has one (`[colors.dark]`).
- Logos as images to hand out (a web page, an email signature): `tb.Brand.load("kits/<name>").save_logos("logos")` writes a PNG
  of each logo and variant and `logo-sheet.png`, one picture of them all.
