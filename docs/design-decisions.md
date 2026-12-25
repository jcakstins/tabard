# Design decisions

This project's own decisions and their reasons, one section each: what was chosen, why, and what it costs. The
template's are in [template-decisions.md](template-decisions.md). This file is the project's: an update never changes it.

## Typst runs in process, as the `typst` crate

The Rust core (`crates/core`, module `typeset`) compiles Typst 0.15.1 with the `typst`, `typst-eval`, `typst-layout`,
`typst-pdf` and `typst-svg` crates; Python reaches it only through `tabard.engine`. Rust is here for what
the core owns, not for speed: a Python binding of Typst recompiled a deck in about 2 ms too.

- **An in-memory world.** Files come from a map (virtual path: bytes); a package import or a path on disk is not
  found, and no temporary folder is written. The Python binding measured first failed on every call after the first
  when compiling from bytes.
- **Fonts from the brand only.** The world knows the font files it is given and nothing else: no system fonts, and
  none built into Typst (`typst-kit` is not a dependency). An SVG naming an unknown `font-family` falls back to the
  document's font, so with brand fonts only it can never turn into a built-in serif (a test reads the PDF's fonts).
  With no document font set, such SVG text is dropped silently: templates always set one.
- **No clock.** `today()` is none, so `datetime.today()` fails, and the same input gives the same PDF, PNG and SVG
  bytes (a test compares two cold runs).
- **Every warning returned**, as `path:line:column: message` with its hints; `measure` and `query` fail on one.
- **Exact measuring.** `measure` shapes text with Typst's own shaping (rustybuzz: kerning, ligatures, fallback), through
  a fixed template that reads the texts as JSON data, never as code. Advance widths summed from the font file were up to
  8.2 % off in the spike (kerning).
- **`query`** evaluates a Typst expression against the laid-out document, as `typst eval` does: `location()` finds
  slide markers, and sizes a template measured into labelled `metadata` read back.
- **PNG** at most 1200 ppi (`MAX_PPI`): above that, a page's pixel buffer nears what the renderer can allocate.

Costs: 376 crates in the core's tree; the extension grows from 0.5 MB to 48 MB (macOS arm64, release, unstripped).
Licences in that tree beyond the template's list, all permissive without copyleft (`deny.toml`): BSD-2-Clause,
BSD-3-Clause, Zlib, 0BSD.

### The gate with Typst (macOS arm64, 10 cores, 2026-12-03)

| Run | Result |
|---|---|
| `poe check`, cold (empty build folder, release build of the extension included; measured at the first Typst commit, before the bindings linked Typst into the extension) | 480 s; exit 0 under a 4000 MB cap; largest process 2.7 GB |
| `poe check`, warm | 34 s |
| `poe gate-tests`, cold, `-n auto` | killed at the 4000 MB cap after 47 s: two proof modules build the Typst tree at once, each with every core |
| `poe gate-tests`, cold, `-n 1` (warms `target/gate-proofs`) | 755 s, 307 passed; exit 0 under the cap |
| `poe gate-tests`, warm, `-n auto` | 142 s, 307 passed; exit 0 under the cap; largest process 0.6 GB |
| `poe check` after a Rust change (the 48 MB extension relinked in release) | 231 s; exit 0 under the cap |
| `poe gate-tests`, `-n auto`, after a Rust change (the build proof's release build cold again) | 266 s, 307 passed; exit 0 under the cap |

The proofs' build folders are keyed by `Cargo.lock` (the build proof's also by the Rust sources), so a dependency
change makes them cold again; warm them with one serial run before `poe gate-tests`:
`uv run python tools/run_capped.py -- pytest -q -n 1 -m 'gate or tooling'`.

## Markdown is parsed by `pulldown-cmark`, in the core

Agent text is CommonMark, parsed in Rust (module `markdown`) into a neutral tree of the kinds `tabard.engine.MdNode`
names; no Python Markdown dependency. Beyond CommonMark only heading ids (`{#id}`) are on. What is not Markdown syntax
is literal text, raw HTML included: engineering prose holds `Vec<u8>` and `Map<K, V>`, which CommonMark reads as HTML.
A Markdown image fails (`MarkdownError`): an image needs alt text and a file, which the image block asks for. A
thematic break is the kind `rule`.

## Font facts come from Typst's own reading

`font_info` reports what Typst reads from a font file (family, weight, style, variation axes), so the family a brand
names is the one Typst selects; no fontTools. A variable font's weights are the hundreds its `wght` axis reaches.

## Engine errors

The core's refusals arrive as `TypesetError`, `FontError` and `MarkdownError` (`tabard.errors`), each a `TabardError`
and a `ValueError`: the document, font file or text given was wrong.

## Test fonts

`tests/fonts/` holds two OFL families with their licences, used by no shipped brand (the made-up kits of the brand
tests use them): Courier Prime (static and monospaced, so
n letters are n advances wide: an exact oracle for measuring; Regular and Italic) and Lexend (variable `wght`, with
kerning). The Rust and Python tests share the folder.

## The built-in theme: tabard's own, light and dark

Chosen (owner, 2026-12-03): one built-in theme, `tabard`, with a light and a dark mode; Figtree for text and IBM Plex
Mono for code, from the Google Fonts repository, SIL Open Font License 1.1 (licences beside the files). Why: output
should look designed with no kit at all, in either mode; both fonts are open, legible at small sizes and allowed inside
an MIT package. Cost: about 830 KB of fonts in the wheel.

Colours (owner, 2026-12-03): an ink primary and a red secondary used small (rules, hairlines, the highlighted path of
a diagram), never a fill; fills are neutral grounds. Why: a red primary sat close to the negative status red and
tinted every fill. Links stay `text`, underlined: the theme's element styles are every kit's defaults, and not every
kit's secondary (its primary, when it gives none) reads as text.

## The measure: characters a line of running text, one key (owner, 2026-12-24)

Chosen (owner, card 576): `[page] measure`, the characters a line of running text holds, 70 in the built-in theme (it
was about 100: 10.5 pt Figtree across A4 less 22 mm margins). Why: 45 to 75 is the usual target (Bringhurst: 66) and
WCAG 1.4.8 (AAA) allows 80.

It narrows running text only, not the flow. A measure is a rule for prose; a figure, a table, a row of tiles or a diagram
is laid out for the text's width (the page between the margins), and a first version that narrowed the flow made
reports that fit stop fitting (four metric tiles, Mermaid's Gantt, journey, quadrant and XY charts). `blocks.RUNNING`
(paragraphs, headings, lists, quotes) is the one place that says what a measure applies to, and `pages.running_inset`
the one that says how far in: half of what the text's width has over the measure. Writers use both: the Typst template
reads an `inset` on each item of a top-level text, the HTML page marks those items `data-prose` (its style sheet sets
`max-width` from `--prose`, in the reader's text size), Word sets each such paragraph in from both sides. Text inside a
note, card, table cell or row of columns is not narrowed (its box is the block). Code and rules keep the whole width.
In a report of several columns (a journal's) nothing is narrowed, not even the summary above them: the column is the
measure, and an abstract is as wide as the journal's format sets it (`pages.measure_applies`). Decks are not narrowed.

A character is the mean advance of a fixed sentence of English running text in the body font at the body size
(`brand.CHARACTER`, measured by Typst as the page is), not the width of a zero (CSS `ch`, about a fifth wider than the
mean character in the built-in font), so that 70 reads as 70 characters on the page.

## Static Figtree; a variable font must default to regular

The theme ships Figtree's static Regular, Italic, SemiBold, SemiBoldItalic and Bold, unmodified (`fonts/NOTICE`), not
the variable file, and its element weights are those three (400, 600, 700). The brand check refuses a variable font
whose default `wght` instance is not 400. Why: Typst draws text in an SVG image (charts, diagrams) set at the regular
weight with a variable font's default instance; variable Figtree's is Light (300), so every figure's text came out
Light (measured: SVG text at 400 made 20 % less ink than Typst's own text at 400). Native text was right; a static file
has one instance, so both agree. Cost: five files instead of two, and no weights between the shipped ones.

## Dark is never derived from light

A kit's dark mode is its own `[colors.dark]`; without one the kit has light only and asking for dark fails. Why: a dark
palette guessed from a light one (inverted lightness, shifted hues) rarely matches what a brand would choose, and a
wrong dark mode is worse than none.

## Every formatting value lives in the theme's file (owner, 2026-12-03)

The built-in theme's `tabard.toml` gives every font, type size, space, layout option, element style and derivation
parameter; a kit may leave any of them out, and the theme's value fills it. The types in `brand` that read these
sections have no defaults in code, so a key missing from the theme fails at load. Why: a kit with a primary colour
alone must be complete, tabard's opinion stays in one editable file, and `tabard brand init` can write that file with
each key's docstring. This is not inheritance between kits: only the built-in theme fills gaps. The WCAG thresholds
(4.5:1, 3:1) stay in code: they are the standard, not a look.

## `brand` owns the look, the loader reports every problem

Content (`blocks`, `diagram`, `charts`) and look (`brand`) are split: each element kind has a style type whose values
name roles and type elements, resolved by `Brand.style` for a mode and a medium, so writers never pick a colour or a
size. The loader reads the whole kit and names every problem in one `BrandError`. Why: an agent fixing a kit should
see all its mistakes at once, not one per run. `Brand.replace` goes through the same loader, so a changed brand is
checked exactly as a kit file is.

## A kit file is found by walking up to the repository root

With no `brand=` and no `TABARD_BRAND`, the nearest `tabard.toml` from the working directory up is the kit, stopping
at a folder holding `.git`. Why: a project keeps its kit next to its scripts and every script in it uses it, with no
configuration; stopping at the repository keeps a stray file elsewhere on the disk from changing a build.

## Colour arithmetic: WCAG 2.x contrast, CIE76 distance, sRGB mixing

Chosen: text contrast is the WCAG 2.x ratio (4.5:1, success criterion 1.4.3; 3:1 for status colours and graphics, 1.4.11), not
APCA: it is the standard accessibility audits check against, with published reference pairs to test with. Series
colours are told apart by CIE76 ΔE*ab in CIELAB (D65): a few lines of stdlib maths, with a threshold of 20 under the
closest pair of Tableau 10 (25.9), Okabe-Ito (26.4) and matplotlib's tab10 (27.7), measured with colour-science; the
built-in dark series' closest pair is 20.7. Derived colours mix in sRGB and turn hues in HLS (`colorsys`): no
dependency. Cost: ΔE76 overstates differences among saturated blues and greens compared with CIEDE2000; colour-vision
deficiency is not checked.

## Graphics are held to 3:1 where a reader needs them (owner, 2026-12-24), and reported, not refused

Chosen: at load, in each mode, `SEEN` in `brand.py` lists per element style the (graphic, ground) pairs that reach 3:1
(WCAG 2.2 success criterion 1.4.11, non-text contrast), beside `READABLE`'s text pairs at 4.5:1, and checked in the same
place; each `series` colour, given or derived, is checked on `background`. Held to 3:1:
a diagram's `link` (on the ground and on a box), `icon` (on its tile), `highlight` (on the ground, a box and a tile),
`focus` (on the ground, a live band, the focus tint); a chart's `ramp-end`; a marker's `ring` against its circle (`fill`);
every series colour. Why: a built-in theme's diagram in the dark mode drew its links in `border-strong`, 2:1 on the
page, readable and faint, and nothing flagged it.

Not held to it, on purpose: the outline and fill of a node, a box, a note, a table's rules, a chart's axis and grid (their
text and values say what they hold, as WCAG leaves out what is not needed to understand the content); the `ramp-start`
end of a ramp (the smallest value); `control-off` (an inactive component, WCAG 1.4.11); the leader of a marker (it is
drawn over a picture of any colour, which the ring is there for); and decoration, the kit's `art` seen by itself.
A diagram's clear ground is the page's `background`.

Every other ground is one more ground the same pairs are held on, through `_leaves` (the text pairs of `READABLE`, which
refuse the kit, and the graphics of `SEEN` that sit on the page, which are reported): a coloured art shape of the kit's page art, at its
opacity; its slide art, and a layout's own art in a layout with a body, at the least of its opacity and `[art]
under-content` (lint refuses more under a table, a figure or a metric, and now under a body, whatever the kit's
layouts: `layout art lies under the body`); a page layout's art under its flow, whose box is known on the kit's paper.
A slide layout's own `background` hosts no graphic the kit draws: a body (the only area that holds a diagram, a chart or
a table) must sit on the page's `background` (checked when the layout loads), and the other areas' text reads on
the layout's ground, an area's fill or the art under it at 4.5:1 (`Readable`). Not knowable when the kit loads: the
colours of a picture an image area shows, which a user gives and which carries its own ground; and where a slide's
content-tall rows put its body, so a layout's art that does not lie under it for sure is checked when a deck is laid
out (`lint()`), not as the kit loads. Body prose over art stronger than `under-content` is not checked either: its extent is its words', not its area's (as for a title beside art), and no geometry says whether art lies under
them.

A derived series colour keeps its hue and saturation and takes the HLS lightness toward the ink it needs to reach 3:1
(mixing it toward the ink would grey it, and pastel greys close up: ΔE under `series-distance`). The primary is the first
series colour, an icon and a ring, so a primary too close to the paper is reported, naming what it draws. A mid-tone
paper (a teal, a slate) may leave no room for five colours told apart and 3:1 on it: the derived series ends as near
3:1 as its lightness steps reach, `lint` names each colour below it, and colours too alike to tell apart are refused,
saying so; the kit gives its `series`. A kit that gives a primary and the built-in papers (white, `#121212`) loads whenever its primary does.
Visible change: the built-in theme's links are `text-muted`, not `border-strong`; its light series colours 2, 3 and 5 are a little darker;
larchmere's, altmatt's and journal-ieee's greys and golds the same, and sunmoth's orange (its light primary) a little
deeper.

A graphic below 3:1 is a problem the kit reports, not one that stops it loading (2026-12-25). The first version
refused such a kit, and a kit that loaded under v0.4.0 (a series of three light colours, 2.56, 1.97 and 2.45:1 on a pale
grey) stopped loading on upgrade. Faint graphics make a drawing harder to follow and leave text readable, so an upgrade
must not break a kit over them; text below 4.5:1 and a status colour below 3:1 still refuse, as before. One mechanism
carries both outcomes: the checks of `SEEN`, of the series and of art under content write to `_Kit.faint`, which
`Brand.lint(mode)` returns as `Problems` (the same message text, under `FAINT_GRAPHIC`), instead of to `_Kit.problems`,
which `load` raises. A report, a deck and a document add those of the mode they draw (every mode when an HTML file with
no `mode` carries all) once to `save()` and `lint()`, not per page, and `tabard brand check` prints them and exits 1.
The plain look of a report is its own brand, so it says what its own paper makes of the kit's colours (a series on white
paper). Cost: a kit can ship faint graphics unnoticed by a script that does not read the returned problems; the
specimen check fails them.

## Derived colours move toward their target, never past it

A derived ground or text colour starts at its share (`[derive]`) and, if that would fail a contrast check, steps the
share down (`step`) until it holds; a derived status colour steps toward the ink until it reaches 4.5:1. Why: with
fixed shares a valid background (a mid grey) could fail because of tabard's own tint. Black or white text reaches
4.5:1 on any background, so a kit giving only a primary and a background loads, and a failure involves a colour the
kit gave (a mid-tone background that leaves no room for a derived series: see "Graphics are held to 3:1"; a primary too
faint where it is drawn loads, and `Brand.lint` names it); the message says which.

## A kit name resolves through entry points

An installed kit registers a package under the `tabard.brands` entry point; the package's folder is the kit. Why: a
company keeps its kit in a private repository and `pip install`s it next to tabard, with no tabard configuration and no
code in the kit. A string naming an existing folder loads that folder first, so `brand="fernhill"` works for a folder
in the working directory too. Two installed kits with one name are refused rather than one chosen silently.

## A report is laid out by fixed templates reading data

`pages` hands Typst two fixed templates (`report.typ`, `blocks.typ`) and one `document.json`: the content model, the
brand's resolved styles and its spaces in points. Why: user text is placed as text and never evaluated (a test sets
`#read("x")`, `$x$`, `Vec<u8>` and `]` in every field and finds them in the PDF as written), and every look comes from
the theme file. Figures are drawn for the width of their place (`draw(..., width_pt)`), and on a slide where they fill
the room under the title for its height too, and go in as SVG files. That height comes from a first, cheap layout of
those slides' titles alone (Typst measures the room and each caption), so the figure is drawn once, for the place
it really has, and no figure is laid out twice.

- **Rows of boxes share a height, measured.** Cards and metric tiles in a row are measured at their column's width and
  all set as tall as the tallest, so a box grows with its text and nothing is cut at its edge, by construction.
- **Table columns as a browser sizes an auto table.** A column needs its longest word and wants its widest cell (plus
  the cell inset): all wants that fit are scaled up to the full width; otherwise each gets its need plus a share of the
  rest in proportion to what it still wants. The same numbers decide the lint: needs wider than the place are one
  problem naming the table. Why: full-width tables without stretched short columns, and a lint that cannot disagree
  with the layout.
- **Page options are named arrangements** (`[page] title = plain | band | cover`, `running = quiet | full`, `logo`,
  `paper`), their sizes from `[space]` and the element styles. They replaced free header and footer item lists and
  `layout.cover`: two ways to place one thing (the logo could appear twice) became one, and the title band's colours
  moved into `[cover]`, where they are contrast-checked like every element.
- **A report opens on a cover by default** (the built-in theme's `[page] title = "cover"`): an ink page, the title at
  display size at its foot under a short red rule (`[cover] rule`), as the deck's cover, so the two read as one set. A
  cover draws its own art (`[[art.cover]]`) and the logo in the variant its ground needs, never the page art. In Word
  it is a section of its own; its title sits at the foot of a cell the page's height, as LibreOffice ignores a
  section's own bottom alignment. In HTML the art is a sheet of the paper's shape that scrolls with the page.
- **`[cover]`'s colours may be written out** (`background`, `title`, `text`: a role, or `#RRGGBB`, the same in both
  modes). A cover's art is a picture, so its ground can stay dark where the mode's `primary` turns light; a role could
  only follow the mode, and the title and logo then came in the variant of a ground that was not drawn. A written-out
  ground is what the logo, the art variants and the contrast checks read, so they judge what is drawn. The smaller
  alternative, a ground declared on the art, still left the title's colour to the role. Only `[cover]` takes it: any
  other element sits on the mode's paper, which a role follows.
- **The built-in theme gives its status fills.** Derived, a `-soft` fill mixes the page with a dark, text-safe status
  colour and turned grey-brown; the theme sets light tints of each hue instead. Kits still derive theirs.
- **PNG pages at 144 ppi** (`outputs.paged.PNG_PPI`): twice a point's 72, sharp on a high-density screen; PNG is for
  looking at pages, never how a figure travels.

## A deck is laid out like a report, one page per slide

`pages/deck.typ` reads the same `document.json` and draws blocks with the same `blocks.typ`; each slide is one
`page()` (16:9 is 960 by 540 points, PowerPoint's Widescreen), its sizes and spaces the brand's slide medium.

- **Placement in a body is the deck's, not the agent's.** One item fills the body; one figure or image with only
  Markdown sits beside the text; the rest stacks; `tb.columns` is the explicit form. Why: no layout method per slide
  kind to learn; where a body is on the slide is its layout's.
- **Overflow: per area, and off the page.** Each area whose box has a height of its own (it spans only rows that share
  the height) keeps that height whatever it holds (an unbreakable block), so content too tall runs past it instead of
  growing its row; a measure out of the flow gives what it needs against what it has, one problem per area. Markers at
  a slide's start and end catch the content tall rows push onto another page.
- **The accent is a mark, never text.** The chapter layout sets its number in `text-muted` under a hairline in
  `secondary`: any primary must give a readable kit, and a pale primary as text would not.

## Slides are laid out by layouts, files anyone writes

A layout is a TOML file: a grid of named areas, what each takes and how it looks, art behind (docs/design.md,
"Layouts"). tabard's own slides are such files, read the same way, so the mechanism is proven by what ships.

- **Declarative, versioned.** Names, numbers and colours, nothing evaluated (no templating, no conditions): a shared
  design cannot run code, and logic stays in Python, where it is tested. `format = 1` in every file lets the format
  change without breaking shared designs: an unknown or newer one fails naming what this tabard reads.
- **One slide method.** `cover`, `chapter` and `end` became pass-throughs to `slide(layout=...)` once layouts held their
  look; the design-philosophy review counts a pass-through as interface without depth, and design.md calls one-off
  slide methods an anti-goal. What they filled in (author, date, chapter number) are deck facts a layout shows.
- **Names are the API.** `title` and `body` are areas by name (the title and items `slide` already takes); every other
  area is filled by keyword, so `print(brand.layouts[name])` is the whole interface of a layout.
- **Columns are shares, rows may be as tall as their content.** Each area's width is then known before Typst runs,
  which tables and figures need; a title row takes the height its words need.
- **Precedence by place, not by order.** A kit's own folders replace its packs', which replace tabard's: how a kit
  restyles `cover`. The same name twice in one place is an error naming both files. Only the packs a kit names load:
  an installed pack never changes another script's slides.
- **Colours: roles by default, the layout's own by choice** (the owner's call). A hex is the same in every mode; text
  is checked on what it sits on in each mode of the kit that loads the layout. Text over a photo is checked on the
  veil mixed with black and with white (the worst photo); tabard's own layouts must read in every kit (a property test
  feeds them any colours), which no veil light enough to show the photo does, so none sets text on a photo. Text over
  a shape is checked by `lint()`, once the areas' boxes are known; a kit's SVG art is its own and not checked.
- **`[page]` and `[layout]`.** The report's options moved from `[layout]` to `[page]` (`Brand.page`) so that
  `Brand.layouts` (the designs) does not sit one letter from the options; `[layout]` says where layouts come from.
- **The logo follows the ground, not the mode.** Its `on-light` or `on-dark` variant is chosen by whether white or
  black reads better on the background under it, so a dark opener in a light deck gets the light-on-dark logo.

## A kit's own art: behind every slide and page, at a strength the kit sets

A kit with a mark behind all its content had to repeat one `[[art]]` in every layout and bake a faint colour into the
SVG. `[art]` holds the kit's own art, read like a layout's.

- **Two lists, by medium.** `[[art.slide]]` and `[[art.page]]`: art is cropped to its box, and one box cannot fit a
  16:9 slide and a portrait page.
- **Strength is `opacity`**, the kit's default in `[art]`, a piece's own beside it; the theme's is 1, so art drawn
  before keeps its look. Typst draws no image translucent, so an SVG is drawn in a group of that opacity (group
  opacity reaches PDF and PNG; an HTML page sets it in CSS).
- **Art is SVG, named by its path in the kit**, as a logo is, through the same check (inside the kit after links, an
  SVG that parses): one rule for every file a kit names. PDF art would take no opacity and shows in no `<img>`.
- **Opting out is the layout's.** `kit-art = false` in a layout, not a list of names in the kit: the photo layouts
  opt out, as art would show only in pieces beside a photo that runs off the slide.
- **Checks.** Text over a shape is checked on the shape at its opacity over the background: by `lint()` on a slide, at
  load for a page (any text may land anywhere on it). A missing variant is named once, by the first ground needing it.
- **Diagrams are clear** (`[diagram] background = "none"`, the theme's), as charts are, so art shows through them.

## HTML: one file, offline, both modes

- **`save(path, mode=None)`.** Fixed outputs are light without a mode, as before. HTML without a mode carries every
  mode the brand has and a switch, opening in the reader's `prefers-color-scheme`; with one it carries that mode only,
  no switch. Why: an agent asked for "a dark deck" writes `mode="dark"` and must get dark, and a page asked for in one
  mode is that mode, not a default (lead's decisions, 2026-12-03 and 2026-12-04).
- **A slide opens in layers.** Typst's SVG pages are flat (no element per block), so the slideshow lays the deck out a
  second time, layered: per slide its ground, then one page per piece (title, each item), every other piece `hide()`-den
  in place. Same layout by construction; CSS stacks the layers and staggers them. Headings lose their `{#id}` labels
  there (each would occur once per layer) and the slide's text copy carries the ids instead.
- **Figures are inlined.** Typst exports an SVG image as a data URI picture, whose text cannot reach the page's fonts;
  the writers replace it with the drawing itself, ids prefixed per figure, layer and mode, scripts and outside links
  dropped. A slide's frame is `aria-hidden`; its visually hidden text copy (figures as their caption and text) is what
  screen readers and search read.
- **The control bar is icons, and the overview is the deck itself.** Words made the bar wide and loud; Lucide's icons
  (already vendored for diagrams, so `icons` is the one place that reads them) are inline SVG, named by `aria-label`
  and a tooltip with the key. Each button's key is its `aria-keyshortcuts`, which the script binds: a key is written
  once, in `Control` (`outputs/slideshow.py`), and what the tooltip says is what the key does. "All slides" shows every
  slide in a grid by CSS alone (`:root[data-overview]`), each slide with a button over it, not copies of the slides:
  a copy would repeat every id its drawing references.
- **A deck's file carries each thing once.** Typst names each glyph outline for its shape and writes it into every page
  that uses it: one per slide, layer and mode, most of the file. The slideshow moves them into one hidden `<svg>` the
  pages share (1.95 MB to 0.66 MB for the example deck). A font file travels only for text the page shows: the body's
  and headings' (notes, controls), the code font when a note holds code, a family a figure names. Slides are drawn as
  outlines and need no font. Each file is cut down to the page's characters ("Fonts in HTML").
- **SVG pages carry their figures inline too**, with the brand's font files their text names, so `save("x.svg")` shows
  a diagram's labels in the brand's font, as text.
- **The web page is the PDF at the reader's text size.** Every length is the page's value over the page's body size, in
  `rem`: the body at the reader's default size, every ratio of the brand kept, the measure the page's width between its
  margins; line height `calc(1cap + leading)`, Typst's leading model. Below the measure, rows stack and the margin
  becomes the gap. No size constant in CSS: generated custom properties carry every resolved value as a bare number.
- **Test oracle: html5lib**, strict (the WHATWG parsing algorithm), a development dependency with its type stubs.

## The public API's types are a gate

`poe api-types` runs `basedpyright --verifytypes tabard --ignoreexternal` and fails below 100 %; ruff's `DOC` rules and
`D417` keep Returns, Raises and Args sections honest, `FBT` refuses positional booleans in `src/`. Why: agents learn
the API from `help()` and an editor's completion, so a missing type or an undocumented return is an API defect.
basedpyright, not pyright: its wheel ships Node.js (`nodejs-wheel-binaries`), while pyright's PyPI wrapper downloads
the npm package when it first runs, and the gate runs offline. It finds the package through the active environment
(`uv run` sets it); outside one it reports 0 %.

## Diagrams are laid out by ELK, run in `mini-racer` (V8)

`engine.layout_graph` runs elkjs 0.12.2 (the Eclipse Layout Kernel compiled to JavaScript) in mini-racer 0.14.1, the
one runtime dependency besides the extension. Why: ELK's layered algorithm gives nested boxes, orthogonal links and
placed link labels, which no Python package does; mini-racer is V8 in a wheel (ISC; V8 BSD) for every platform
tabard targets, with no Node or browser. QuickJS laid out the same graphs 6–12 times slower and has no wheels for
Python 3.13 or Linux arm64.

- **Measured** (spike, macOS arm64): a 50-node graph in 3 nested boxes with 65 links, 44 labelled, lays out in about
  0.4 s the first time and 0.2 s after; the runtime starts in about 0.2 s (`MiniRacer()` and the bundle) and takes
  52 MB of memory. Two processes gave identical layouts.
- **One runtime per process,** made by the first layout and closed at exit: an open runtime keeps Python 3.13 from
  exiting.
- **Two one-line shims:** `globalThis.global` (the bundle looks for `Map` on a global), and a `setTimeout` that runs
  its callback as a microtask (mini-racer 0.14.1's own fails for a delay of 0, which ELK's fake worker uses).
- **ELK sees ids and sizes only,** never an agent's text, and only known keys come back from its result (ELK adds
  internal fields). A label is placed only when it has a `text`, so the diagram passes the label's id.
- **The bundle ships unmodified, gzipped** (`vendor/elkjs/`, 0.48 MB; 1.65 MB uncompressed, over the commit hook's
  file size limit), with its EPL-2.0 licence and a NOTICE naming the source at that version and the file's checksum.
  EPL-2.0 is file-level copyleft: it covers the bundle, not tabard's own code.

Costs: about 20 MB per wheel and 62 MB installed (the V8 library and its ICU data); glibc 2.27 or newer on Linux; one
maintainer upstream.

## Diagrams are drawn by tabard, from the brand

ELK only places; `diagram` measures every text with `engine.measure` (so a node is exactly as wide as its label), and
draws the SVG itself from `[diagram]`: rounded nodes with an icon tile, boxes with their title, orthogonal links with
rounded corners and arrowheads, labels where ELK put them. Why: the look is the brand's, and the drawing is real text
in the brand's fonts, never an engine's default style.

- **Lengths in ems of the label size,** so the theme holds no point size and a diagram keeps its proportions in any
  medium.
- **Calm links:** ELK places nodes for straight links (network simplex), keeps the order the diagram lists them in, and
  gives each link leaving a box its own way out. Its routes are drawn exactly orthogonal (it leaves fractions of a
  point where a link crosses a box's border, which rounded corners turned into hooks), steps shorter than half the
  space between links are straightened, and a label sits on its link on a patch of the ground behind it.
- **Steps where there is room:** a link leaves a node straight for half a layer gap, and a step next to a node slides
  to the middle of the widest free stretch, never into a node, a label, another link's line or across a box's side;
  boxes give 1.8 em inside, so a link in a box runs well clear of its border. ELK alone stepped right at the node and
  ran the link along the box's border (the owner's "lines a bit off").
- **Fitting a slot:** laid out at its natural size, scaled down when wider than the slot, never up; when its smallest
  text would fall below the brand's minimum, it still draws and reports one problem naming the diagram, so the
  document's author decides (a wider slot, fewer nodes).
- **The title is the accessible name** (`<title>`, `aria-label`), not drawn: a document's caption is what readers see.
- **A standalone `.svg` carries its font** (`@font-face`, the files of the weights its text is set in, cut down to its
  characters: "Fonts in HTML"), so it looks the same in a browser; the SVG a document draws does not, as Typst has the
  fonts.

## Icons are Lucide's, or the kit's, by their plain names

A node's `icon` is any Lucide icon name (`server`, `database`, `credit-card`). Why: one consistent stroke style that
reads at small sizes, ISC-licensed, no brand logos. `vendor/lucide/icon-nodes.json.gz` holds every icon as its SVG
elements (lucide-static 1.87.0, unmodified, 0.1 MB gzipped), with the licence and a NOTICE.

**A kit's own icons (owner, 2026-12-06).** A diagram may show the brand's own mark on a node, so a kit names SVG files
in `[icons]`, by plain names as Lucide's are; no pack prefix.
- **A section of its own, not `[logos]`.** Pages and layouts place logos by name, the first on every page; icons are
  many and small, and in `[logos]` each would become a logo a layout may place. The value is `[logos]`'s form (one file
  or the two variants, the same parser): a logo becomes an icon by naming its file again.
- **The kit wins a clash.** The brand decides the look everywhere; and an error would break a kit that loaded
  yesterday the day a Lucide update adds the same name. The view buttons and a node's badge stay Lucide's.
- **Checked when drawn.** `add` cannot know the brand; `draw` does, and a name in neither set raises naming the
  diagram, the node and the closest name of both, so a misspelt Lucide name is as plain to fix at `save` as it was at
  `add`.
- **The same filter as every page's SVG.** The still-drawing filter moved below the writers (`drawing.still`), so a
  kit's icon is still before it enters the diagram, and a standalone `Diagram.save` file is as safe as a page. Its ids
  are prefixed per level and node (one icon twice, or two icons that both say `id="a"`, never share one); its classes
  and `data-` attributes go (the page's script reads those), and its title (a browser shows it over the node's tooltip).
- **No `<style>`, a view box (load checks).** A style sheet's rules reach the whole SVG it is drawn in, so two icons'
  `.cls-1` would colour each other; exporters write presentation attributes instead. The view box is what the icon is
  fitted by.
- **Glyph or full colour, from the file.** An icon whose fills and strokes are only `currentColor`, none or left out
  is a glyph in the node's colour, as a Lucide icon is; any colour of its own (a logo) keeps its colours, and its
  variant follows the icon tile's ground, as a logo's follows a page's. No key says which: the file does.
- **A wordmark keeps its proportions.** A 3.5:1 logo fitted to the icon's square was 3 points tall; at the icon's height
  it keeps its width and widens its tile and node.

## Mermaid is drawn by Mermaid (owner, 2026-12-06; spike)

`Diagram.from_mermaid` hands its source to Mermaid 12.4.1 and draws what Mermaid draws, of every kind, in the brand. It
replaced tabard's own reader of a flowchart subset, which drew flowcharts with ELK as tabard nodes. Python-built
diagrams stay tabard's own.

- **One JavaScript engine.** Mermaid runs in mini-racer's V8, which charts and diagrams already use, in a runtime of its
  own: no browser (Playwright and Chromium add 370 MB and a second-long start to each process). Mermaid 12 needs a
  DOM: linkedom gives the document, and a shim (`js/mermaid-render.js`) answers layout (getBBox and the rest) with
  Typst's widths of the brand's fonts, in passes as charts are measured, a line's box from its font's `hhea`. Against
  Chromium with the same config the spike drew sequence and gantt pixel-identical, the rest within 0.7 to 6.5 % of
  pixels and 1.3 % of size.
- **TODO: Mermaid 13, when stable.** It renders without a DOM and takes an integrator's measurer: drop linkedom,
  `js/mermaid-dom.js` and the DOM half of the shim. `mermaid.config` carries over (13 has no themeCSS: what it sets
  needs theme variables or a pass afterwards), and so does the node table (13 gives each node a stable `data-id`).
  Until then Mermaid is labelled experimental.
- **The brand draws it.** `mermaid.config` maps `[diagram]` to Mermaid's theme `base`: its theme variables, spacing in
  ems (16 of Mermaid's units an em, scaled to the diagram's size) and a style sheet where no variable reaches. Every
  key it sets is in Mermaid's `secure` list, so a directive or front matter cannot restyle or loosen it; a source's
  `classDef` and `style` still colour what they name.
- **Every kind at the brand's sizes.** Ten kinds kept Mermaid's own (10 to 14 px, a title at 4ex): their text fell
  below the minimum on an A4 page and a slide. Each now takes `[diagram]` and `[chart]` (a chart's labels and title)
  through its config or theme variables, and through the style sheet where Mermaid sets a size in code: a treemap
  writes its sizes into each text's own style, so its rule is important and the shim's cascade ranks important rules
  over inline styles, as CSS does (usvg and Chromium agree). A chart fills its place, as a gantt does. Mermaid fixes
  some geometry in its own units whatever the type size (a journey's faces and lines, a timeline's rows, a legend's
  line spacing): a drawing that would have to shrink below the minimum is drawn once more with more units to the em,
  which shrinks that geometry against the text. A C4 element's words are white in Mermaid's code, as an important
  inline style no sheet can outrank: tabard sets them in the text colour after drawing. Lists in the config (a
  journey's colours) only add to Mermaid's own, so colours go by theme variables.
- **Accessible series.** A word over a series fill meets WCAG 2.x AA (4.5:1). The built-in theme's first series blue
  is darkened from `#2A78D6` to `#2976D4` (the same hue, its lightness 0.502 to 0.495), the least that gives white
  4.5:1; visible change: the first series colour of the built-in theme is a little darker everywhere it is used
  (charts, diagrams, the palette). Each word takes the brand's on-primary or text, whichever reads better on the fill
  beneath it, where Mermaid gives one label colour to all fills.
- **ZenUML: possible, not bundled.** `@mermaid-js/mermaid-zenuml` 1.0.1 draws in this V8 with no browser: SVG text, no
  `foreignObject`, once `location` and `localStorage` are stubbed (spike, 2026-12-07). It is a 3.3 MB bundle (React 19,
  antlr4) with its own fonts, colours and 12 px text that Mermaid's theme does not reach, and it measures text on a
  canvas, which V8 has not (an estimate). Bundling it is a decision of its own: the size of the data wheel doubles, and
  the brand needs a style sheet of ZenUML's classes and a measurer.
- **Flowcharts through Mermaid too: one path.** On the docs' and tests' 11 flowcharts, in an A4 column and on a slide,
  Mermaid's text is as large as ELK's for 10 of 11 sources (a seven-way fan-out on a slide: 13.0 against 15.5 pt).
  Mermaid draws every shape and syntax where the reader refused what it did not know: one reader of Mermaid, one
  experimental surface, 200 lines fewer. The diagram's table still lists where each link leads (Mermaid's link ids). A
  direction the source names is kept, as a diagram's `flow` is; text below the minimum is reported.
- **Mermaid's ELK layout: tried, not shipped** (owner, 2026-12-07). `@mermaid-js/layout-elk` 1.0.2 runs in this V8 on
  tabard's own elkjs, but it is a 995 KB bundle (229 KB xz) of Mermaid's renderer and d3 again. On a top-down flowchart
  with loops it gave orthogonal routes but kept a stub arrow between two boxes; on one with many labelled links it
  traded diagonal crossings for orthogonal runs with more hops: no clear gain. C4 and git graphs ignore `layout`.
- **Levels and tooltips** reach the nodes found per kind by Mermaid's ids (`mermaid.NODES`): a flowchart's nodes, a
  sequence's participants, states (a composite state is a box, as a subgraph is), classes, entities, gantt tasks,
  mindmap nodes (by label), architecture services. Other kinds draw with none.
- **The same bytes.** Mermaid numbers some ids on from one render to the next in a process (sequence, class): each
  drawing's ids are numbered afresh. The clock, chance (a seeded `Math.random`, `handDrawnSeed`) and the config are
  set for each render.
- **Untrusted text.** Strict security, SVG labels (no foreign object), and `drawing.still` on Mermaid's output: no
  script, event, link or foreign element. A `url()` to anything but the drawing itself, and `@import`, go from every
  figure: a state diagram's `classDef fill:url(https://...)` reached an HTML page before. DOMPurify, which Mermaid
  runs on labels, hands them back unchanged under linkedom (measured: an `<img onerror=...>` label is drawn as
  written); a label is SVG text, never markup.
- **One package, the bundles xz-compressed in it (owner, 2026-12-07; reverses the data wheel of 0.1.0).**
  mermaid.min.js is 5.76 MB, linkedom 0.50 MB; `xz -9e` makes them 1.26 and 0.13 MB (gzip: 1.66 and 0.16), so the
  wheel grows by about 1.4 MB. They live in `vendor/mermaid` beside their licences, and `engine` decompresses them
  (stdlib `lzma`) once per process, with the first Mermaid diagram. 0.1.0 shipped them as a second distribution,
  `tabard-mermaid`, pinned `==` by the extra: two wheels to attach and install, a version hook, a uv workspace, and an
  install from source that had to name both. tabard is the one package; `[mermaid]` is the same V8 as `[diagrams]`,
  kept as a name for what a user draws. The large-file hook excepts mermaid.min.js.xz, which cannot be smaller.

## Charts are Vega-Lite, drawn by the vendored Vega in our V8 (owner, 2026-12-03; spike)

A document takes Altair charts and Vega-Lite specs; tabard adds no chart helpers of its own. Why: agents already write
Altair, and Vega-Lite covers the kinds a report needs (bars, lines, scatters, facets, layers) with interaction a live
page can use. Altair is the agent's install, never a dependency: a chart is anything whose `to_dict()` gives a spec.

- **Static output runs vega 6.4.0 and vega-lite 6.4.1** (`vendor/vega`, unmodified, 0.77 MB, BSD-3 with the
  bundled d3, topojson, delaunator and robust-predicates licences in NOTICE) in the mini-racer V8 the diagrams use,
  not vl-convert: that adds 30 to 33 MB per wheel, reads the machine's fonts and measures every weight of a variable
  font as its default instance. One Vega serves the static drawing and the live page, so both look the same.
- **Text widths are Typst's.** Vega asks for widths while it lays out, synchronously; mini-racer cannot call Python
  then, so Vega reads a table and records what it lacks, Python measures those (`engine.measure`) and Vega draws again
  until nothing is missing (a chart with labels to cut takes up to five passes, the rest two; `CHART_PASSES` caps it).
  A width is capped at a label's limit, as Vega's own measuring does in effect, and never comes from Vega's estimate,
  which would call back into the table.
- **Dates are UTC everywhere.** `js/utc.js` makes Date's local methods UTC and reads a zone-less ISO date and time
  as UTC, before Vega loads, in V8 and in each page: a chart draws the same in every time zone (pandas writes dates
  without a zone), and the static and live drawings agree. Chosen over rewriting each temporal encoding to a `utc`
  scale, which leaves zone-less data read as local time.
- **What tabard decides:** the chart's size, its cell sizes (Altair's theme sets 300), its background (none: the
  page's shows through) and its `$schema` (a link). The brand is the config under the chart's own; a `url` anywhere
  in a spec is refused, as a document carries its data and loads nothing.
- **Rows are counted before Vega runs.** V8 ends the whole process, Python with it, when a table outgrows it: a
  `sequence`, an `impute`'s keys, a `density`'s steps or a `graticule` asked for 1e9 rows each ended it. So a spec's
  rows and what its generators make are counted where it enters (`charts.ROWS`, 100 000 together), and an
  expression's `sequence()`, which cannot be counted before it runs, is refused. Checked where the spec enters, not in
  V8: a memory limit there does not catch a table that reaches V8's size limit before its heap is full. What counted
  rows multiply into (an impute of 4 100 groups by 4 100 keys filled the heap in 37 s) is stopped by V8 at half its
  heap (`engine.HEAP_SHARE`), an `InvalidError`, then a collection frees the runtime for the next chart or layout.
- **Sizing:** Vega-Lite fits a single or layered chart to a width (and a height) itself; for a grid of charts it does
  not, so tabard draws it at two cell widths and solves the straight line from cell to total width, which Vega-Lite's
  layout follows. Two of Vega-Lite's notes are not problems: dropping a fit along an axis of steps, and an event
  source with no window (a drawing has none).
- **Ticks by the plot's length:** a value axis gets one tick per `[chart] tick-gap` (ems of the label size) of its
  length: Vega-Lite's `width` and `height` signals for a single chart, the cell size for a grid. Vega alone counts one
  per 40 units, which on a slide (1 unit is 1 point, labels 16 pt) gave 13 ticks at steps of 0.5; now about 6.

## Live charts: the drawing carries its spec and its scripts

A chart's SVG holds the spec it was drawn from in `<metadata>`, and its `Drawing` names the scripts that bring it to
life (UTC dates, Vega, Vega-Lite, `js/chart-live.js`); pages collect them and each HTML writer inlines each once. Why:
the slideshow draws a slide from Typst's SVG pages, where a figure survives only as its own SVG; a second protocol
method (`interactive(...)`) could not reach it there, and writers would have to know charts. The live script redraws
each chart inside its own SVG element, so it stays in its layer and its place.

- **Pointer positions:** Vega reads a pointer in screen pixels, but a chart is shown scaled to its page or slide;
  a capture listener moves each pointer event's coordinates into the chart's units before Vega sees it (measured: a
  100 px drag pans the chart 99.5 px with it, 152 px without), so zoom and pan follow the pointer.
- **In a slideshow** a slide's layers ignore the pointer and a live chart takes it, so a chart under a later layer
  still answers.
- **Keyboard route (owner's decision): the data, as a table.** Tooltips, legend picks and zoom stay pointer extras.
  A figure may give its values (`Drawing.data`, a `DataTable`); a chart gives the rows its spec carries. Each HTML
  writer puts them in a table captioned with the chart's title, visually hidden, reached by Tab and shown while
  focused (in a slideshow, in the slide's text copy). Why: a keyboard route per mark would re-implement Vega's
  interaction for every chart kind; the table gives every value to the keyboard and to screen readers, offline, from
  data the chart already carries. Not yet: a layer's own data; touch drags; inputs a spec binds to (they are not
  shown).

## Live diagrams: every level drawn, the script only shows it (owner, 2026-12-06)

- **New names, not `detail`.** `detail` is the line drawn under a node's label: hover text there would change every
  diagram, and a sub-diagram would make it two types. `tooltip=` says where the text shows; `inside=` reads as what the
  node holds.
- **Python draws everything; the script shows, hides and moves it.** `draw` knows a medium, never an output, so its SVG
  goes to PDF, PNG and Office too. Each level, a node's badge and the tooltips' look are in that SVG, hidden or as data,
  so a figure kind's interactivity still never touches a writer and the slideshow gets it through Typst's pages (as a
  chart's spec). Probed: a `display="none"` level is not in the PDF's text and not in the Office picture; without
  `Drawing.data`, a slide's text copy (`svg_text`) would read the hidden levels.
- **No new options.** Every diagram in HTML is live; a plain wheel is the page's, so a reader scrolling past never
  zooms.
- **View buttons (owner, 2026-12-06): zoom in, zoom out, fit, on every diagram.** Zoom first stopped at the level's
  natural size, so a level drawn at 0.9 zoomed 1.1 times and the buttons did little; the SVG stays sharp, so a level
  zooms to `ZOOM` (4) times its fitted view, or its natural size when larger (a small level still reads whole). Never
  out past the fitted view: that only shows empty ground. Buttons are SVG drawn by Python, hidden, as a node's badge:
  one drawing for every output, so PDF, PNG and Office lack them without a writer knowing, and print CSS hides them.
  Fit keeps the current level: going up is the breadcrumb's.
- **A frame of fixed bands (owner, 2026-12-06): breadcrumb, drawing, toolbar, note, caption.** Spacing the buttons
  away from nodes failed twice: in a page's corner they covered the last node of a short, wide diagram, and in a
  slide's corner the database node and an opened level's last node. So no band may be reached by the drawing, by
  construction: each is an `<svg>` of its own, the drawing's clips, and none moves when the level, the zoom or (later)
  a step changes, so the toolbar is always where the reader left it. The breadcrumb left the level for the same
  reason: it zoomed and panned out of sight with the nodes. The bands are HTML's only (lead, 2026-12-06): `draw` cannot
  tell outputs apart, and PDF, PNG and Office must not pay for an HTML control (the same choice as "readable on a
  phone"); proved by rendering the browser check's documents and every example with main's code and with the change:
  PDF, PNG and Office byte for byte the same, SVG pages the same once their hidden parts are dropped. The cost: on an
  HTML slide the top level shows smaller by the bands' share of its place. The layout's numbers did not change: a level
  a node opens still keeps its breadcrumb's room out of its place, and a slide's drawing is still as tall as its
  tallest level, so the static outputs stay as they were.
- **A static diagram is its top level; HTML's frame is HTML's (owner, 2026-12-06).** A slide's drawing was as tall as
  its tallest level, then also kept the bands' room above the level: in the PDF a flat top level sat in the slide's
  bottom third, and in HTML its view, padded to that height, showed it smaller than every level it opens. Now `draw`
  returns the top level alone, every level's view its own, and declares the place a fixed live page should give the
  frame (`data-frame`: the bands over the tallest level, at most the place). The slideshow's layout grows the figure
  to it, so the caption sits under the frame there and under the level in the PDF; the script fits each level to the
  drawing's box. This replaces "a slide's drawing is still as tall as its tallest level" above.
- **Every level centred (lead, 2026-12-06).** An opened level on a slide sat low in a tall box; the view now always has
  the box's proportions, grown about the level's middle, so every level is centred by construction and the zoom keeps
  the point under the pointer with no letterboxing to correct for. A page's box is as tall as its tallest level needs
  where it starts: it no longer grows with the zoom, so the toolbar under it stays put.
- **The caption is the whole-figure note; `note=` is per level (owner, 2026-12-06).** The document's figure caption
  already sits outside the drawing in every output (a `<figcaption>` after the frame; Typst's caption under a slide's
  picture), so the whole diagram needs no second parameter. A note says what the level shown shows (later, a step):
  HTML only, its own band between the toolbar and the caption, as tall as the longest note so the frame never moves;
  static outputs keep the caption only. It is a row of the diagram's table too: a slide's text copy reads only that.
  A band clips what leaves it, so its text's first baseline is a type size down, not a capital's height: an ascender
  stands above a capital, and the browser check measures every band's lines inside it.
- **Downloads, not a print button (owner, 2026-12-06).** The toolbar's download button offers the level shown as SVG
  or PNG and the diagram's table as CSV; a report's tables get a quiet link. Made in the page (blobs, a `data:`
  picture on a canvas for the PNG; a table's link carries its file), so the page's `default-src 'none'` stands:
  `img-src data:` admits the PNG's picture and a download is no fetch. A text cell that starts as a formula (`= + - @`)
  is made text with a quote mark (OWASP, CSV injection), a numeric column's left alone so -5 stays a number. A deck's
  tables are drawn in its slides, so they get no link. The diagram carries its own CSV (`data-table`) rather than the
  script reading the writer's table: a figure's interactivity never reaches into a writer.
- **A plain wheel (owner, 2026-12-07).** A slide has no page to scroll, so a plain wheel zooms there; a page always
  scrolls past a diagram. Zooming once the reader had clicked in it (2026-12-06) caught a trackpad's two fingers on a
  Mac: the page stopped scrolling until a click outside. Pinch (which a trackpad sends as Ctrl and the wheel), Ctrl or
  ⌘ with the wheel, and the buttons zoom; the first plain wheel over a drawing shows a hint saying so, once, for
  `HINT` ms (a polite live region, so a screen reader says it once too).
- **A visible band (owner, 2026-12-07).** A clear drawing on a page had no edge: a reader could not tell where it
  began. `[diagram] live-ground` and `live-edge` give the band a ground and a hairline on screen only (CSS in the
  script's sheet, under `@media screen`), so PDF, PNG, Office and print stay as they were; a link label's patch on the
  ground is repainted with it. Roles, not colours, so each mode and kit picks its own; `link-label` must read on it.
- **Readable on a phone (owner, 2026-12-06): start zoomed, pan, fit.** Reversed for the default (owner,
  2026-12-07, "overview first"): a diagram that opened zoomed in, parts out of sight and blank above, could not be
  understood. Every level now starts whole, fitted to the frame in width and height, on any screen; a hint says to
  zoom in where its text reads below the floor. `embed(view="readable")` keeps what follows as an opt-in. A report's column on a phone shrank a 14 pt-label
  diagram to 4 px labels beside 16 px body text. Chosen over a full-screen view (a second UI, a second focus trap) and a
  downward layout (every output pays; a diagram's flow is the author's): the buttons and pan are there already. The
  floor is the brand's own ratio, `[type.page] minimum` / `body` (7.5 / 10.5), no new key. Only where the column
  shrinks the drawing below its drawn size: a desktop report still starts fitted. The drawing's box is as tall as the
  level at that zoom, or the window (a 16:1 diagram at readable scale would otherwise show a strip of its nodes), set
  once; a narrow level starts centred on its nodes (it first started at its padded left edge, its nodes cut at the
  right); touch pans across only, so a finger still scrolls the page. Slides are not changed: a slide is one 16:9
  picture, small on a phone as all its text is.
- **Slideshow keys:** a slide's frame is `aria-hidden`, so its buttons take no focus and no key reaches the diagram:
  arrows, Space and Enter turn slides as before, and the buttons answer the pointer.
- **Keyboard (owner):** more than a chart's table: in a report a node that opens a level is a button, as it is cheap
  here (a few listeners; a chart's marks would need Vega's interaction rebuilt). A slideshow's frame is `aria-hidden`
  (its text copy speaks for it), and a focusable element under `aria-hidden` misleads a screen reader, so there the
  table is the keyboard route and a level opens with a click.
- **No appendix pages for print.** A figure draws into one slot; pages of levels would make `pages` know diagrams. The
  caller holds the level's diagram and adds it as a figure.
- **Cost, measured:** about 1.2 KB of SVG per node per mode (a 20-node diagram 23.6 KB, 2.4 KB gzipped); ELK about
  0.7 s for 20 nodes, twice without a `flow`, per mode, and every output pays for every level (`draw` cannot tell PDF
  from HTML). A level runs its parent's way when it has none, which halves its cost. No cap on depth or size until
  evidence asks for one.
- **The browser check runs Playwright's own headless Chromium**, installed by `playwright install`. Tried first: the
  Playwright image in Docker; it holds the browsers but not the Python package (installing it there needs the network
  and per-architecture hashes), and its headless shell does not listen outside its container for a host to connect.

## Overlaps: measured in a browser for HTML, by the layout for print (owner, 2026-12-06)

The owner saw zoom buttons cover a node before any check did. Two checks, one rule (`problems.shared`: two boxes share
more than half a unit across and down):

- **Print knows its boxes.** A link's label over a node or over another label is a problem of the level, so every
  output's `lint()` names it. Found by a probe of 300 random diagrams: a loop's label running down sits 1.4 pt over its
  node, and two loops' labels on one node overlap; none without loops. Cause: ELK sets a loop's label beside its loop,
  and tabard moved it onto the loop as it does an inline label. A loop's label now stays where ELK sets it; a probe of
  400 random diagrams, loops among them, finds none. The rule stays, the guard against a layout change. No rule for a
  figure or its caption against the blocks beside it: Typst stacks a flow's blocks, a report's block boxes are not even
  exposed, and a probe of slides with figures beside text, stacked with tables and in the `figure` layout found nothing
  crossing but overflowing text, which is already a problem. Art under text is kit art's own check.
- **HTML moves, so it is measured where it moves.** `tabard check FILE.html` opens the file in headless Chromium at a
  desktop's and a phone's width and walks every level of every live diagram through the states a reader reaches (as
  shown, menu open, zoomed in, panned, fitted, each tooltip). Boxes, not pixels: what overlaps, runs out of its band or
  out of the window. Reduced motion always: every state settles at once, so the same file gives the same problems,
  and that is a reader's setting worth checking anyway. An animation still running then is a problem itself: it
  found that a slide's pieces rose for such a reader (the override lost to the rise rule's `:not()` in specificity;
  the rise now exists only under `no-preference`), and a piece fading in had hidden the deck's diagrams from the
  check. Every mode the file offers, each opened afresh as a reader whose system prefers it: the dark one has its
  own drawings and colours (axe's contrast differs). A fragment that follows its host's theme turns dark when the
  check puts the theme's selector on the root, as the host's switch does, never by showing its dark drawing
  alone: the host's ground must go dark with it, or every themed host would fail axe's contrast rule. Its first run
  found no fault of tabard's, but a real one of a page's: a host that stays white holding `mode="auto"` fragments
  showed a dark-system reader the bands' light text on white. Each mode's frame now has that mode's page ground
  (`background`), so a fragment reads on any host.
- **Overlays are judged by what they belong to.** A tooltip and the download menu are meant to cover the page; each
  must keep off what it describes or opens from, and inside the window, and is not compared with anything else.
- **Clicks as a reader makes them, sent to the element.** Playwright's own clicks wait for a target nothing covers:
  on a page where the toolbar covers a node that is 30 s per click before a timeout. A pointer down, up and a click
  sent to the element never wait; pans and tooltips use the real pointer, as they must.
- **A drawing's text at its font's own metrics** (2026-12-12). Its boxes are measured unhinted, and macOS draws text
  so; Chromium on Linux hints glyphs and rounds their advances, so a label came out 1 to 4 px wider: out of its node,
  past the patch under it (76 problems in CI, none on macOS). Every drawing's root says `text-rendering:
  geometricPrecision` (`outputs.html.TEXT_RENDERING`), an attribute, so a host page's own style policy cannot drop it;
  the same files in Linux Chromium then show none.
- **Text is measured where it shows.** A line's font box overhangs its block (a heading's leading reached 2 px into the
  breadcrumb under it) and a zoomed drawing's text runs past the window while its `<svg>` cuts it; both are cut to their
  block and to every ancestor that clips before they are compared.
- **An extra, and the command, not `tb.check`.** Playwright and its browser are about 370 MB (162 MB and 206 MB on
  macOS arm64) for a check an agent runs after saving; `pip install 'tabard[check]'` and `playwright install
  chromium-headless-shell` say so when missing.
  A public name would need a docstring example the browserless test job could run; the command is the contract.
- **One measuring script.** `js/check.js` holds what the check measures (an `<svg>`'s place, the frame's boxes);
  `tools/check_html.py` measures with it, so the two never disagree on where a band is. That tool keeps the behaviour
  (clicks, keys, zoom about the pointer), runs the check on a crowded report and deck that must come back clean and on
  overlaps planted in a report and a deck (`PLANTS`) that must each be named, and fails when a broken overlap rule
  lets them through.

## Accessibility: axe-core in `tabard check` (2026-12-07)

A docs site's own axe run (axe 4.14) found two faults in embedded diagrams that no check of tabard's had: a node's
lines written with nothing between them, so its text read "Its boxuntrusted" and its name "Open Its box, untrusted"
did not hold it (WCAG 2.5.3); and the hidden data table, made a scroll region by the host's rule `table { display:
block; overflow: auto }` (Starlight's), which no key reaches. So `tabard check` runs axe-core too; its first run over
the examples found a third, on every live chart: Vega names its container's role description `aria-roleDescription`,
which only an HTML container folds to the ARIA name, and tabard's is an `<svg>`.

- **On what a reader reaches.** The page once as first shown (each slide in a deck), each diagram's drawing, bands,
  tooltip and menu in each state; the page's run leaves the diagrams to theirs, so a fault is named once.
- **Serious and critical only.** `moderate` and `minor` are mostly the host page's (landmarks, heading order).
- **The element in words, not axe's selector,** which holds attribute values that change with the window (a
  drawing's height): a node by its first line, else its tag and its name or text. The same file gives the same
  problems.
- **A pinned dependency of `check`, not vendored.** `axe-playwright-python==0.1.10` ships axe-core 4.14.1's
  `axe.min.js` (the same bytes as npm's); `browser` reads only that file, not its wrapper (whose import reads a file
  without an encoding). Vendored, the file would add 654 KB installed (182 KB compressed) to every core wheel; as a
  dependency of the extra it adds nothing to the core, a 190 KB wheel to `check`, and an update is one pin. Licences:
  axe-core MPL-2.0 (used unmodified), the wrapper MIT.

## matplotlib is the escape hatch, an optional extra

`tb.chart()` sets matplotlib's style from `[chart]` and returns a figure and its axes; seaborn plots drawn after it are
in the brand. matplotlib is the `tabard[matplotlib]` extra, imported only by `chart()` and when a figure is drawn:
most documents need Vega-Lite only, and matplotlib with numpy is about 190 MB installed.

- **Global style, as `seaborn.set_theme`:** matplotlib reads its settings when an artist is made, so a style set only
  inside `chart()` would miss the titles and labels set after it.
- **Modes by colour:** a figure's colours are fixed when it is drawn, so for the dark mode each colour of a light role
  becomes that role's dark colour in the SVG (the first role that has it). A figure styled otherwise keeps its colours.
- **Slides:** a figure is styled for a page, so on a slide it is laid out smaller by the slide's label size over the
  page's and drawn at the slot's width: its text reaches the slide's sizes.
- **Checks on the laid-out copy:** after drawing, each title, axis label, text, annotation, tick label in view and
  legend has its window extent measured (matplotlib's own, in the copy's layout): one that reaches past an edge is a
  cut-off problem naming it; two that overlap, a tick label with another tick label excepted, are a problem naming
  both. Text boxes only: a line through a text is not checked, as a curve behind a label is often meant. A legend
  hung outside its axes is the common cut-off, and matplotlib's layout does not make room for it (it does for a figure
  legend placed "outside"), so the problem says to use that.
- **Same bytes:** `svg.hashsalt`, no date, and each drawing lays out a copy of the figure (`copy.deepcopy`: a pickle would refuse a figure holding a lambda,
  which matplotlib allows; the copy keeps functions by reference) at its place's size: constrained layout starts from where the last layout ended, which moved coordinates in the sixth decimal, and
  setting each axes back to its first position takes it out of the layout. The caller's figure is never resized.
  The owner needs a figure that looks the same, not the same bytes (2026-12-07): if a matplotlib release breaks the
  bytes in a way a setting cannot fix, the test compares the rasterised pages within a tolerance instead.

## Office files: native objects at Typst's boxes, our own OOXML (spike, 2026-12-04)

A deck becomes a .pptx and a report a .docx with the theme kept and the content editable. A spike tried three routes in
Apple's Office renderer (Quick Look) against tabard's PNG pages.

- **Native objects, not slides as pictures:** text and tables placed at the boxes Typst measured land within a few
  points of the PDF; a slide as one picture is shown as its PNG fallback by Quick Look, so nothing on it could be
  edited, searched or translated. The PDF already is the faithful copy.
- **Figures as pictures, text outlined:** Quick Look draws the PNG fallback, not the SVG, so the fallback must look
  right alone; it is drawn from the same SVG. Our SVGs keep `<text>` in the brand's fonts, which a reader may lack:
  `usvg` (in Typst's tree) outlines it, pixel for pixel. Native charts would need an embedded workbook and keep only
  plain marks: later, if users ask to edit chart data.
- **Our own writer, Python's standard library:** python-pptx and python-docx add about 36 MB (lxml, Pillow) and write
  neither SVG pictures nor embedded fonts, the two hard parts. The probe wrote both formats in about 600 lines.
- **Fonts named, not embedded:** a weight beyond regular and bold is selected by its face's legacy family name
  ("Figtree SemiBold"). Embedding (EOT in PowerPoint, an obfuscated TTF in Word) could not be checked: Quick Look
  ignores embedded fonts, and neither PowerPoint nor Word was at hand. It comes once an app confirms it.
- **Checked in LibreOffice too (2026-12-04):** what Quick Look forgives, LibreOffice may not. Art is faded in its own
  SVG and PNG, not by `a:alphaModFix`: LibreOffice ignores that in a Word header, Quick Look everywhere, and drew a
  faint backdrop at full strength. A slide number's box has a digit to spare: LibreOffice measures digits a little
  wider than Typst and broke "10" in a box exactly as wide. Tests read colours as an Office reader resolves them,
  through each part's relationships: slide layouts that did not relate to their master looked right in Quick Look
  and lost every theme colour in LibreOffice.
- **Pages and Word over Quick Look (2026-12-05):** they are the apps a file is edited in, Quick Look a preview. A
  page layout's areas were frames because Quick Look once dropped text boxes; Pages ignores a frame's place and set a
  letter's address, date and subject in its text. They are now text boxes anchored to the page, which Quick Look,
  LibreOffice and Word place at their boxes too. Quick Look left out the letter's fold marks for their size, not
  their kind: it draws no picture under a point a side. Lines are at least, not exactly, Typst's pitch: an exact line
  cut text a user set bigger.

## The agent skill: one entry, the rest as its references (owner, 2026-12-04)

`plugin/` is a Claude Code plugin (the repository root's `.claude-plugin/marketplace.json` lists it) holding one Agent
Skill, `using-tabard`: the user calls `/tabard:using-tabard` or simply asks, and the skill reads the page the request
needs from its `references/`.

- **References, not more skills:** a skill hidden from the `/` menu is still one the model may pick, another way in;
  one folder also works unchanged in every agent that reads Agent Skills (`.agents/skills/`).
- **`plugin/`, not the root:** Claude Code copies a plugin's folder into its cache; the root would copy the Rust
  workspace. No `version` in `plugin.json`: Claude Code then tracks the plugin's commit, so `pyproject.toml` stays the
  one version.
- **`uv` only:** the same commands on Windows, macOS and Linux, Python included, no shell scripts or hooks.
- **Never `tabard` by name before it is the owner's on PyPI:** whoever registers the name would run code on every user
  of the skill. Until then the skill installs a wheel file the owner gives (`--with <wheel>`).
- **`scripts/inspect_material.py`** reads a company's PDF, PowerPoint and Word files for a kit (theme colours and
  fonts, layout boxes, styles, page pictures). Its own PEP 723 header names its dependencies; the dev group has them
  for its test: `pypdfium2` renders PDF pages (wheels on every platform, no system library), `defusedxml` parses the
  files' XML without entity expansion (the files come from outside).
- **Its examples run:** `examples/readme.py` runs every page's code blocks and `tabard` command lines, the skill's too.

## Built-in themes are kits in the package, chosen by name

Five built-in themes ship: `tabard` and four made-up ones: each is a kit folder under `src/tabard/kits/`, read by the same loader as a
user's kit, so a theme is a kit's test too. A name resolves through the same lookup as an installed kit, which gives the
did-you-mean for free. The fonts add about 2 MB to the wheel: OFL fonts, only the weights the themes use. Each theme's
own layouts (`layouts/`) carry its look; the shared layouts stay in `src/tabard/layouts/`, read in every kit.

## Reports are plain by default; a theme's plain look is its own keys (owner, 2026-12-04)

Reports are printed, and a dark or tinted page wastes ink; most company reports open on a one-page summary, not a dark
title page. So `tb.Report` is plain unless it asks for `plain=False`: white paper, the title in a light band on the first
page, no page art, no ink-filled boxes. The switch sits on the report, not on `save`, because it changes the pages (no
cover page): `lint` and every format agree. A theme says what plain means for it in `[plain]`, keys of its own file laid
over it (the merge `Brand.replace` uses), so there are no constants and a kit author needs no new vocabulary; the
built-in theme's `[plain]` fills what a kit leaves out, as every other section does. The plain look is built and checked
when the kit loads (about 6 ms), so a `[plain]` that breaks a contrast rule fails there, naming it. Word gets no page
colour for white paper: Word's own page is white, and a reader has nothing to switch off. Decks stay as they are:
they are shown on screens.
`tb.Document` (cards, postcards, badges, a certificate, a poster) is in the full look too (owner, 2026-12-05): each is a
designed piece, not long text for an office printer, and a layout on `background` must draw the kit's paper colour, not
white. `plain=True` asks for the plain look.

`Report.summary` holds the first page: it is set first whenever it is called, the rest starts on the next page, and
`lint` names a summary that runs over its page (marks before and after it, compared). A page-break block was the other
way; it would need a rule for which break is the summary's, and a deck would have to refuse it.

## A kit may hold raster pictures (owner, 2026-12-04)

A kit author with a textured mark or a photo for a cover had to trace it or crop an SVG around it. Logos, art and
`assets/` take PNG, JPEG and WebP as well as SVG; vector stays the advice. Every writer still draws a kit's picture as
an SVG: a raster one is wrapped, at load-checked pixel size, in an SVG holding it (`brand.as_svg`), so opacity, cropping
and the Office fallback PNG work as they do for SVG, with no second path per writer.

## A font role may name an installed family (owner, 2026-12-04)

A kit naming a family every office machine has (a system serif) had to copy its files in. A role may name the family
instead: the core finds its files with fontdb (name tables only, a few milliseconds), and Typst still sees only those
files, so a document is set in the brand's fonts alone. A value with a `/` or a suffix is a path, anything else a family.
Only `.ttf` and `.otf` files count: a collection's first face is all `font_info` describes, and browsers do not load one
from `@font-face`, so a family installed only as `.ttc` fails, naming it. The files are embedded as a kit's own are (PDF
subsets, HTML and SVG data URIs); whether a family's licence allows that is the kit author's call, as for files in the
kit. `TABARD_FONT_PATHS` replaces the system's folders, so tests and CI are hermetic.

## An agent's way in: recipes, examples and previews from the command line (owner, 2026-12-05)

A new agent made correct business cards in minutes, then lost its time reading source for three facts, guessing
silently wrong, writing its own PDF checks and needing Docker to look at a .pptx. So the facts are printed, not read:

- **`tabard help`** prints a recipe per kind of document from `src/tabard/recipes/` (in the wheel); the plugin's skill
  holds the same files (`plugin/skills/using-tabard/recipes/`), byte for byte (a test), as the plugin cannot read the
  package. A recipe's scripts run in the tests.
- **`tabard example`** builds its script from the kit's own layouts, each area filled with its prompt and commented
  with what it takes, so a kit's layouts get a script that runs as printed; a picture is the packaged sample, by its
  path.
- **`tabard preview`** draws a PDF with hayro (Typst's PDF reader, already built in: no new crate; its standard-14
  fonts left out, since tabard and LibreOffice embed theirs). An Office file is printed to PDF by the first reader on
  PATH: LibreOffice, else Quick Look on macOS (the first page only, said so), else LibreOffice in Docker when its
  pinned image is already pulled; never a download.
- **PNG pages are the PDF's, drawn by hayro (2026-12-13):** `Typeset::png` draws `Typeset::pdf` as `preview` does, so a
  PNG shows what the PDF shows. `typst-render` drew a glyph of a chart's SVG wrongly at 144 ppi ("token" as "to<en")
  that the PDF and hayro drew right; a page is up to a pixel larger or smaller than before.
- **A drawing's text is cut into runs by font before Typst sees it (2026-12-13):** usvg shapes a whole line with each
  font and, when a fallback has every glyph, replaces all of it, so "◆ In place" came out wholly in the mono; a `tspan`
  that only changes the font does not help (it shapes the whole chunk again). `drawing.by_font` writes each run as a
  `tspan` at its own `x` (a new chunk), measured with `engine.measure` and anchored at its start. A line with its own
  elements, a shift or a size that is not a number stays whole; Mermaid's texts (nested spans, sizes from its style
  sheet) are such, and keep the `FALLBACK` problem.
- **Markdown tables and Mermaid fences are blocks, cut where `add` takes the text (2026-12-13):** the core parses pipe
  tables (`table`, `table_head`, `table_row`, `table_cell`); `blocks.markdown_parts` cuts a string at its top-level
  tables and ```` ```mermaid ```` fences, and `source.as_blocks` draws a fence with `Diagram.from_mermaid`, a layer above
  `diagram` (`blocks` cannot import it). `Text` stays prose, so no writer learned a nested table: one in a list, quote,
  note or card is refused, naming `report.add(text)` and `table(..., markdown=True)`. A table's cells are `Cell`s that
  carry their runs, a `str` of their plain text, so a column of numbers still aligns and `shown` still reads them; the
  four writers draw `cell_runs` where they drew the text. A deck's strings are unchanged: they stay Markdown prose.

## Formats, documents of fixed pages, and print (owner, 2026-12-05)

The owner wanted business cards, posters and the page sizes print shops and slide tools expect. A format is one string
(a name or `"W x H mm|in"`, then `landscape` or `portrait`), so a kit's TOML and a call read alike; the catalogue cites
its standard per family. A page layout without a flow is a document's page, so cards, badges and posters reuse the page
layout format, its checks and `report.typ` instead of a second template. A layout drawn for one paper scales to another
by the smaller of the two side ratios (a poster drawn on A4 fills A2; a card for Europe prints in the US), text never
below the kit's minimum, which a small paper would otherwise break in a theme whose captions sit at it. Crop marks and
sheets are a second Typst pass placing the first PDF's pages as PDF images: one way for any document, kept vector (a
spike showed the text and fonts survive). Sheets abut on shared cuts: ten 85 by 55 mm cards fit A4 only so. The
PowerPoint file of a document moves a box a leading on the side away from its text's alignment: LibreOffice sets a
line's baseline 0.2 em above its exact pitch's foot, measured on three themes, so bottom-set text keeps its place.

## A safe edge for print: two distances, one section (owner, 2026-12-05)

Office and home printers leave the outer 3 to 6 mm of a sheet blank, so a plain report's title band, run edge to edge,
printed with a white strip at each side; print shops want text a few millimetres inside the trim, as a cut may wander.
Two uses, two distances: `[print] office = 5` (the middle of that range) and `trim = 3` (the safe zone print shops
publish beside their 3 mm bleed). They sit in a section of their own: `[page]` holds named arrangements and `[space]`
the rhythm, and these are facts of the printing. A report is the office printer's (`lint` holds its text to `office`,
its plain look insets its band to it), a document's page the print shop's (`trim`). Only text and logos are checked:
pictures and grounds run to the edge on purpose, and a bleed carries them past it. The full look keeps its band edge
to edge (a screen has no edge to lose) and Word sets its band margin to margin already. `show_safe` is a preview in the
PDF or PNG, refused with marks or a sheet, which go to the press.

## A page layout has one unit: millimetres, for its art too (2026-12-05)

A client's card had areas in millimetres and art in shares of the paper, so each rule was divided by 85 or 55 by hand,
and on another paper the art stretched apart from the areas it framed. A page layout's art is now boxed as its areas
are (millimetres, a negative left or top from the far edge, scaled with the layout), read by the file's `medium`; a
slide layout's art and a kit's own `[art]` keep shares, as a slide's grid does and as they sit on any paper. A box
cannot start past the left or top edge, which art in shares could; art at an edge runs into the bleed. A box still in
shares would load and draw a speck at the corner, so one whose every value is within what shares allowed (-1 to 2)
fails at load, naming it in millimetres on the layout's paper; a real mark that small in a corner is the price.
`letter`'s fold and punch marks are DIN 5008's A4 places on every paper. An area may give its size in points: a card's name at 12 pt
needed the whole type scale retuned, and the number is the kit's own value, checked against its minimum, not a tunable
in code. A logo area names any logo of `[logos]`; the first stays the default.

## Documentation site: Material for MkDocs, the guides' code run at build time (2026-12-06)

The guides are the site's pages (`mkdocs.yml`), not copies: one fact, one page, readable on GitHub too. Material for
MkDocs (the owner's choice, 2026-12-06: the look of the FastAPI, Pydantic and uv docs) and mkdocstrings, whose API reference is
the docstrings themselves, so there is no hand-written `docs/api.md` and the `api-doc` gate stays unused: one source
of truth. Both are development dependencies (the `dev` group, as every tool a poe task runs), never a
runtime dependency; `uv.lock` pins them. The samples run in a MkDocs hook of our own (`tools/docs_hook.py`) rather than markdown-exec: a
page's code stays plain ```python that GitHub shows and a reader copies as it runs, in one folder for the whole site
as `examples/readme.py` runs it (a guide's kit serves the pages after it), and the hook shows what each block saved
(PNG pages, live HTML in a frame, links to the PDF and Office files) with no display code in the sample. Outputs are
made at every build, never committed. The strict build takes seconds, so it is a gate (`project-gates`). Every URL is
relative (`use_directory_urls: false`, so the guides' raw `<img>` paths hold), so the site works from any host.
Read the Docs or GitHub Pages can both build it, chosen when the repository goes public: Read the Docs with a
`.readthedocs.yaml` that installs Rust and uv, Pages with a workflow that runs `poe docs` and uploads `site/`.
The site makes no third-party request: it is set in the built-in theme's own font files, which the hook serves from
`src/tabard/kits/tabard/fonts` (one copy, no Google Fonts), and its repository link fetches no GitHub counts.

## A light core, extras by capability (owner, 2026-12-06)

`pip install tabard` has no dependency: the Rust extension makes reports, decks and documents in every format, Office
included. mini-racer (V8, about 64 MB installed, half of the old install) is needed only to lay out diagrams (ELK) and
draw charts (Vega), so it is an extra, named twice by what it gives: `charts` and `diagrams` carry the same pin, and a
user types the name of what they draw. `matplotlib` and `check` stay as they were. `all` is every extra, `check`
included (owner, 2026-12-13: a user who installed `all` and found `tabard check` unusable had to guess two packages; pip
installs only the small Python package, the browser (about 220 MB) stays a `playwright install` that `check` names).
A feature without its extra raises `ExtraError` (also a `ModuleNotFoundError`) where it first needs it, naming the
command that installs it (`errors.missing`, one message for every extra); `tabard brand check` leaves the diagram out of
the specimen and says so. Vega, ELK and Lucide stay in the core wheel (under 1 MB): an extra cannot remove package data,
only a second distribution can, which is not worth it at that size. Nor for Mermaid's files, xz-compressed: about
1.4 MB more ("Mermaid is drawn by Mermaid"). The release build strips the
extension's symbol table (`[profile.release] strip`): 11-13 MB less installed; a panic's backtrace loses names, and the
core may not panic.

## Fonts in HTML: cut down to the page, as WOFF2 (2026-12-07)

Every HTML and SVG output carried each file of a family whole, base64 TTF: a small diagram embedded in another site was
673 KB, 609 of them eight Figtree files. Now `webfonts` writes each `@font-face`, its file cut down to the characters the
page can show and encoded as WOFF2 (`engine.web_font`).
- **skera, not Typst's `subsetter`.** Typst's drops `cmap` and `OS/2`, which a browser needs (its README: for PDFs only).
  skera, fontations' port of HarfBuzz's subsetter (MIT or Apache-2.0), keeps them, and keeps the layout tables
  reaching from the kept glyphs (kerning, ligatures) and a variable font's axes; its hashing is seeded, so the same
  page gives the same bytes. It brings its own versions of read-fonts, skrifa and write-fonts beside Typst's (a longer
  build; `deny.toml` warns, does not fail). `ttf2woff2` (pure Rust, brotli) encodes it, its tables untransformed;
  every browser in use reads WOFF2.
- **A page's characters are its markup's, but its scripts'**: its text, what a live diagram shows later (its other
  levels, notes and breadcrumb are SVG in the page, tooltips attributes), a chart's data, plus `webfonts.ALWAYS`, what a
  script may write (ASCII, the dashes, quotes and d3-format's minus and micro). A vendored script holds every escape
  of Unicode's identifiers: it is no reader's text.
- **A picture in an `<img>` or a background carries its own font (logos, SVG images, kit art).** An `<img>` or a
  CSS background image cannot reach the page's `@font-face`,
  so a logo's text drew in the reader's serif. Options: inline the SVG (its `<style>`, classes and ids reach the page,
  and its box sizes differently from an image); outline the text (a shaper in the writer, and the words stop being
  text); embed the font in the SVG, as a saved `.svg` does (`standalone_svg`). Embedding keeps the `<img>` (its alt
  text, its sizing, its isolation) and reuses the one routine; the cost is a few glyphs of font per picture and mode.
- **A drawing on its own** (an embed, a saved `.svg`) carries only the files a browser picks for the weights and styles
  its text names (CSS font matching). **A page** keeps every file of the families it names: which weight its rules give
  an element is the browser's to work out, and a missing one would be faked.
- **The check:** `webfonts.missing_glyphs` reads what a page shows (its text and tooltips, with an HTML parser) and
  each font it carries (its cmap, WOFF2 decoded by the core) and names a character none draws; `tabard check` reports
  it, and the tests run it on every kind of output, with a planted character.
- **A host that serves the fonts itself** (`embed(..., fonts="host")`) gets none: the text names the family. So does
  a saved page (`save(..., fonts="host")`); its own policy then has `font-src 'self'` and `connect-src 'self'` in place
  of `font-src data:`, or the host's files could never load, nor a download fetch them.

## A logo in a margin's line (2026-12-07)

A kit wanted its logo in the footer of every page, HTML too. A `logo` area takes an `edge` as text does; it is as tall
as `[space.page] logo`, the height the corner logo in the same line already has, so a kit sets one value, not a key per
place. Any area in a margin's line may sit at its middle (`center`), so a logo can centre: Typst draws the line in
three columns and Word adds a centre tab only when something sits there, so every line without one is drawn as before.
HTML has no pages: each text and logo in a margin's line shows once, a row at its start, middle and end; a footer's is
the page's `<footer>` after the text, a header's a row before the title block, as the paper reads it (a second
`<header>` there would be a second banner beside the title block's). A logo is passed to the writers by name, not as a
file: each draws the variant its ground needs, so an HTML page's dark mode shows the on-dark logo.

## A page's frame fits the window (2026-12-07)

A short top level that opens a taller one sat centred in a frame as tall as the taller one: a user's containers
diagram had 99 px of blank above its first node, and a level taller than the window put the toolbar out of sight.
Four frames were measured in Chromium (desktop 1280 by 900, a 540 pt column, a phone) on that diagram, a chain opening
a tower of five floors and one of sixteen. As tall as the top level only: the first view has no blank, but a taller
level gets a slit (74 px, its text 2 px, or one floor of five at a time), so it was dropped. The top level at the top
of the frame: the blank moves under it, which a report asked to undo for an opened level (629fd53 centres it), so it
is left to the owner. Kept: today's frame, capped at the window less the bands unless the top level
needs more; a level taller than that starts zoomed in to the readable size, from its top. It changes nothing for a
frame the window holds; for the tower of sixteen it halves the first view's blank (714 to 394 px on a desktop) and
keeps the toolbar in sight. The containers diagram's own blank went from 99 to 12 px with unlinked nodes laid out in
rows, which shortened its tallest level.

Then (owner, 2026-12-07, "overview first, no needless white space"): the frame is as tall as the **top level** needs,
never taller than the window less its bands; every level starts whole in it, a taller one it opens narrower and
smaller, with a hint to zoom in. This reverses "kept: today's frame" above: the slit dropped then was a taller level
started at a readable zoom; with every level whole, the cost of the tallest level's frame was the blank under the top
level on every first view (Murebot's system diagram: 350 px under it in a 614 px column, 213 px on a phone; now 7 and
4 px, the frame 669 to 327 px). On a page a level sits at the top of the frame, never centred down (a slide keeps it
centred between its title and its toolbar). The theme's diagram spacing was tightened to the Murebot showcase's (node, layer, link and box gaps, the
margin): six docs diagrams in a 614 px column take 15 to 18 % less height; where the window sets the frame (a desktop)
their smallest text shows 9 to 20 % larger, where the column does (a phone) the same size on a shorter drawing.

## Scenes: a diagram told in the order it is written (owner, 2026-12-07)

- **Blocks.** A scene is a `with` block, as a box is: what the block adds comes in at that scene. The order written is
  the order told, and every part is told, as every part is added somewhere. A Mermaid source gets the same model as
  markers (`%% scene: <note>`), comments to Mermaid.
- **The name `scene`.** `step` is already the zoom's (`ZOOM_STEP`) and the type scale's (`[type.steps]`) word here.
  The player's buttons keep the plain words (previous, next).
- **The halo.** Every text keeps its colour, and so its contrast (WCAG 1.4.3), in every scene a reader pauses on. A
  part's own outline traced wider under it marks any part, tabard's or Mermaid's, in a browser and in resvg alike.
- **A scene changes at once (owner, 2026-12-07: no transition; replaced the same day by "Motion", below).** Reduced
  motion needs no second path, a GIF needs one frame a scene, and HTML, a GIF and the printed page agree on what each
  scene holds.
- **Drawn whole; the script hides.** Typst and the Office pictures drop `display="none"`, so a level drawn whole prints
  whole by construction: no writer knows of scenes, and a page without the script shows the whole too.
- **A page shows the summary.** A page is read, not played: every static output shows each level whole, and a figure
  still draws into one slot.
- **The reader starts it.** Play begins on a press: a reader scrolling past sees a still diagram, and nothing starts on
  its own for WCAG 2.2.2 (pause, stop, hide) to govern. The owner's player (2026-12-06): play and pause one button
  (pause holds), Stop stops playing and goes back to scene 1, previous and next always shown and disabled while playing (never
  hidden: no shift), a "3 / 7" counter, in the toolbar band.
- **The first scene, in the whole view.** A level opens at scene 1 (the owner's "stop goes back to the first"), with
  the view fitted to the whole level ("overview first"): each part shows where it will stay.
- **Keys.** Space opens a node that opens a level, as a button's key does (WAI-ARIA), and plays elsewhere on the
  drawing. Arrows panned a zoomed level; on a level with scenes ← → change the scene and Shift pans across, so a key
  means one thing on a level. On a slide, a click arms the drawing's keys; this replaces "Slideshow keys" (no key
  reached the diagram). The focus stays out of the frame, which is `aria-hidden` (axe: `aria-hidden-focus`).
- **Mermaid, measured (12.4.1, `mermaid.read`'s drawing).** In a sequence only a message's line carries its mark
  (`data-et="message"`); its text, its number and a second line are unmarked siblings, and a `loop` or `alt` frame
  carries the id of its `end`. Parts are found by place, which follows the source: a sequence is drawn top to bottom,
  so a scene is a cut where its part of the source, drawn on its own, ends. That cut is to be proven when it is built
  (a note, an activation and a frame at a scene's edge). In a flowchart, links are `L_<from>_<to>_<n>`; chains
  (`A --> B --> C`), `&` and a node first named in a link all come back from `mermaid.read`, so reading the source up
  to each marker gives each scene's parts. A part of a source with a block still open does not parse ("Parse error on
  line 10"); with `end` added, it reads.

**GIF: the core's `gif` crate, one frame a scene (measured 2026-12-07, macOS arm64).** A diagram of eight nodes and
eight links in seven scenes plus the whole, drawn by `Diagram.draw` for a 453.5 pt column, the scenes made by hiding
parts, each frame drawn by `engine.picture` (8 frames: 0.05 s at 96 ppi, 0.08 s at 144) and encoded with `gif` 0.14.2
(NeuQuant, speed 10):

| frames encoded as | 96 ppi (605 × 138) | 144 ppi (907 × 207) |
|---|---|---|
| whole frames | 57.4 KB, 38 ms | 89.9 KB, 86 ms |
| the changed rectangle | 50.6 KB, 29 ms | 78.8 KB, 62 ms |
| the changed rectangle, unchanged pixels transparent (chosen) | 35.9 KB, 23 ms | 55.8 KB, 45 ms |
| Pillow 13 (`optimize=True`), for reference | 50.9 KB, 67 ms | 70.5 KB, 97 ms |
| ffmpeg `palettegen`, for reference | 32.0 KB | 51.7 KB |

Every encoding wrote the same bytes twice. Decoded by Pillow, each frame is within 5 of its source in any channel (mean
0.02): a diagram's few colours fit one frame's palette. NeuQuant's slowest setting (speed 1) was 4 to 9 times slower
and no smaller. The chosen encoding is 8 to 12 % larger than ffmpeg's, with no binary to install; Pillow would be a
runtime dependency for a larger file. `gif` (with `color_quant`) is already compiled into the core through Typst's
image support (`cargo tree -e features -i gif`), so no crate joins `Cargo.lock` and GIF export needs no extra. What the
encoder's own code adds to the wheel (the linker drops it today) is measured when it is built.

- **Opaque frames.** The first run drew frames on a transparent ground: with each frame kept under the next, the whole
  diagram of the first frame showed through every scene and the notes printed over each other. A frame is drawn on the
  diagram's ground, so only the pixels it makes transparent on purpose show the frame under it.
- **The whole first.** Microsoft's support page ("The animated graphic in my e-mail message doesn't work") says
  Outlook shows only a GIF's first frame when animation is off, and a Microsoft Q&A answer adds that recent versions
  follow Windows' own animation setting: a reader who asked for less motion, or a mail program that plays nothing,
  gets the whole diagram, its summary. The loop then reads whole, scene 1 … scene N, whole.
- **144 ppi.** 55.8 KB for seven scenes is small enough to post anywhere, and sharp on a high-density screen, as PNG
  pages are (`PNG_PPI`).
- **Approved (owner, 2026-12-07).** `scene` as the name; a level opens at scene 1 in the whole view; the GIF's whole
  first, at 144 ppi; ← → change the scene and Shift or ↑ ↓ pan; scenes change at once; static outputs show the whole;
  a sequence without markers is a still. The back-to-start button is labelled Stop: it stops playing and shows scene 1.

**Built (2026-12-07).**

- **The theme's values.** `[motion] scene = 3000` ms: a scene's note (up to a dozen words) read and its new part found;
  `[diagram] control-off = "border-strong"`, lighter than `control`, an inactive control's (no contrast asked of it).
  `WHOLE_HOLD = 2`.
- **A sequence's cut, proven.** "Starts above where its part of the source ends" misfiled the case the design flagged:
  Mermaid 12.4.1 draws an activation only once it ends, so a part of the source with one still open draws none, and an
  activation opened at the very end of a scene starts exactly where that part ends. Each part of the source is now
  drawn with its blocks ended and its active participants deactivated, and a part of the whole comes in the first scene
  whose own drawing has a part of its kind (tag and class) starting where it does: what is drawn stays where it is as
  more follows. Within `NEAR`, half an em: an activation that ends at once is drawn 6 units higher (the next part
  starts 40 below). Pinned by tests: a note ending a scene and opening the next, a loop opening a scene, a cut inside a
  loop, an activation opened in either scene.
- **No halo under text.** Traced under a message's text, a halo put the text on the highlight colour (about 3 to 1
  against `link-label`): a text has no halo, its line has.
- **The encoder's weight.** Release wheels built from one tree with the core as on main and as here (macOS arm64):
  the extension grows by 32 bytes (its segments are padded to whole pages) and the wheel by 3.7 KB compressed
  (16 566 912 to 16 570 636 bytes for the extension), the encoder's own code: `gif` and NeuQuant were compiled in.
- **The player's band on a page** is a row of two pictures, the player and the view's buttons, each at its own size,
  that wraps where the column is narrow; on a slide, whose place is fixed, one picture across the drawing, in one row
  or two as Python decides. A slide's drawing is armed by a click anywhere in its place (its picture takes a click on
  the blank, where no shape is).

**Motion (owner, 2026-12-07, after the first build: "a WOW factor").** This replaces "a scene changes at once".

- **What moves.** A link a scene brings draws itself from its source to its target (its dash offset, over `[diagram]
  draw`, 600 ms); a node or a box fades and grows in (`[diagram] enter`, 320 ms; from 96 %), both at `[motion]
  easing`. While the scenes play, the shown scene's links carry dashes (`flow-dash` 0.5 em, as far apart) that move
  towards their target (`flow-speed` 2.5 em a second); earlier scenes' links stay still.
- **Still tabard's own.** What moves is a link's own stroke: its dash pattern runs along it. No object travels along a
  link, nothing dims, and nothing moves on its own: the dashes run only while the reader plays the scenes.
- **The reader starts it, and it stops.** A step draws what the scene brings and settles within `draw` (under WCAG
  2.2.2's five seconds); the endless flow runs only while playing, so Pause (WCAG 2.2.2's mechanism) holds the frame,
  as the owner's player asked. With reduced motion nothing draws, grows or flows (WCAG 2.3.3).
- **The halo at the theme's weights.** Measured against the theme's hairline (`line` 0.08 em, a link 0.1 em, a
  highlighted link 0.18 em), the first build's halo traced 0.3 em out on every side: a ring almost four times a
  node's outline, and a link 0.7 em wide, seven times a link. A node's or a box's ring is now 0.1 em
  (`[diagram] halo`), and a link's halo is the link itself drawn again in the highlight colour at its own width, under
  its label: what flows.
- **A GIF moves as the page does.** `[diagram] frame-rate` (24) frames a second: each frame is held whole
  hundredths, rounded against the clock, so a scene's frames add up to its `[motion] scene` and average 24 a
  second (40 and 50 ms). Each scene draws on and flows for its `[motion] scene`, a scene that brings no link holds its last frame. The
  changed-rectangle encoding keeps the many frames small, as most of each frame is unchanged. The demo's diagrams
  (macOS arm64, 144 ppi, three scenes and the whole, 15 s a loop):

  | diagram | frames (scenes only, 24 a second) | size (light, dark) | saved in | one frame a scene, first pass |
  |---|---|---|---|---|
  | tabard's own, 1231 × 194 px | 203 (202 in the scenes: 8.45 s) | 196.5 KB, 190.3 KB | 0.8 to 2.3 s | 36.9 KB |
  | a Mermaid sequence, 597 × 411 px | 185 (184 in the scenes: 7.65 s) | 180.5 KB, 179.3 KB | 1.3 to 2.8 s | 29.2 KB |
**Principles and focus (owner, 2026-12-07: feedback after the first motion round).**

- **Principles applied** (Raphael Salaja, "12 Principles of Animation", the owner's reference; the page says they were
  written for characters and "most of them carry over", and it ranks none for interfaces):
  - *Timing*: a few durations, reused: 400 ms for an entrance, 900 ms for a link's draw, 450 ms between two links'
    starts, 1500 ms to hold once a scene is in. The page's 300 ms guide is for an interaction the reader makes; a scene
    is one they wait for, so its draws are slower on purpose.
  - *Slow in and slow out*: a link's draw is `cubic-bezier(0.65, 0, 0.35, 1)` (in and out, a line that starts and ends
    gently); an entrance eases out (`[motion] easing`), as the page says for things entering.
  - *Overlap and follow-through*: links draw one after another, 450 ms apart, so the next starts before the last ends,
    and a node enters as the line into it reaches it: the line brings the node.
  - *Staging*: one scene at a time; each part comes in when its turn comes, nothing else moves.
  - *Restraint*: no squash, no shake, no sound, nothing moves once a scene is in except the dashes while it plays.
- **Principles not applied**: anticipation (the page says it "starts to feel like a gimmick" on every step; the line
  reaching its node is the cue instead, so no wind-up is added), squash and stretch and exaggeration (decoration in a
  diagram), arcs (links are orthogonal), solid drawing (no depth to show), secondary action (no second action), pose to
  pose and straight ahead (the scenes are the poses), appeal (not measured).
- **Focus** (WCAG 2.4.7, 2.4.11, 1.4.11). The black square outline is gone: an outline comes from the keyboard's focus
  only (`:focus-visible`), never a click. The drawing with the keyboard's focus takes the kit's tint (`focus-ground`,
  `info-soft`) and the kit's radius, and a thin ring of `focus` (`info`) in the box-shadow; a focused node or button has
  its outline ring in `focus`, rounded by its own corners. Measured: `info` against the page is 5.6:1 (light) and 7.7:1
  (dark), against the tint 5.3:1 and 6.4:1, both above the 3:1 WCAG 1.4.11 asks; `tests/test_diagram.py` pins it, and
  `tools/check_html.py` checks a keyboard focus shows the ring and a click shows none.

## The title block is the report's choice; the plain look changes the pages only (owner, 2026-12-07)

A quick report wants its title and then the content, as a paper opens (title, byline, abstract, body); a report to
share wants a cover. So `tb.Report(..., title_block="cover" | "band" | "plain")` chooses, over the kit's `[page] title`
(its house default; the built-in theme's is `cover`), in the words the kit uses. `plain=` changes the pages only (white
paper, no page art): before, `[plain]` also set `page.title` and `cover.*`, so a kit's "band" in the plain look could be
white on white, and the two arguments gave combinations that looked alike. A band and a cover are drawn in `[cover]`'s
colours in either look; the kit check refuses `page.title` and `cover.*` under `[plain]`, naming the fix. The summary
ends its page only after a cover: without one it is the abstract, and the report runs on under it, so a short report is
one page; `tb.page_break()` gives it a page of its own. Supersedes the plain look's title band of 2026-12-04.

## Equations, citations and numbered cross-references (owner, 2026-12-14)

A paper needs equations, a bibliography and "see Eq. (1)". Decided:

- **Typst's math syntax, no LaTeX.** Typst is already the layout engine; a LaTeX reader would be a second parser and a
  second set of bugs. The docs link https://typst.app/docs/reference/math.
- **Only maths is evaluated** (the one hole in "user text never becomes Typst code", `design.md`): size and nesting caps,
  `#` refused, a SyntaxKind allowlist and every name checked against the math library, then a fixed template. Parsers run
  in `catch_unwind` because a stack overflow cannot be caught, so the caps come first.
- **`costs $5 and $10` stays text:** `$` opens maths only as CommonMark's math extension says (pulldown-cmark
  `ENABLE_MATH`), parsed in Rust with the rest of the Markdown. `$$..$$` is refused: a display equation is `tb.equation`.
- **A label numbers the block, and its prefix (`eq:`, `fig:`, `tbl:`) fixes the kind.** No label, no number, so existing
  documents do not change. Numbers count per kind in document order; one pass (`refs.resolve`) runs before any writer, so a
  writer never sees a citation or a cross-reference, only text. The words ("Eq. (1)", "Fig. 1", "Table 1") are fixed English
  for now. Cross-references are plain text, not links, in this change.
- **Citations: hayagriva in the core.** `[@a; @b, p. 4]` and `@eq:name` are parsed Python-side over text runs (code spans
  stay literal); other `@words` stay text. The bundled styles are `ieee`, `apa`, `chicago-author-date`, `elsevier-harvard`,
  `elsevier-with-titles`, or a `.csl` path. hayagriva's bundled CSL files are CC-BY-SA and compile into the extension with it. `vancouver` and
  `vancouver-superscript` are the exception: hayagriva draws the archive's NLM file with no authors and a stray space
  after a year-only date, so the core carries its own copy in place of the archive's (`crates/core/styles`, CC-BY-SA like
  the original, the two changes noted at the head of each file); `ama` is a name for `american-medical-association`. Tests compare each style's in-text citation and entry with strings written by hand
  from the style's guide over a hand-built `.bib`; the CSL display options (hanging indent, margin) are ignored.
- **A numbered reference list sets its numbers in one column.** The text of entry 1 and entry 10 started at different places
  (the text followed its number). Each writer would have needed the list's widest number, which Typst, CSS, Word and PowerPoint
  each measure differently, so `refs.resolve` measures it once, as Typst shapes it in the brand's body font (`engine.measure`),
  and puts it on every entry as `Paragraph.column`, in ems of the entry's text, with a gap of `ENTRY_GAP`: Typst boxes the
  number in it, HTML sets the number inline-block and the paragraph's `--hang` to it, Word and PowerPoint set an indent and a
  tab stop at it. A column fixed in ems (the old 2.5, enough for "[99]") is wide for "[1]" and short for a long label. A
  numbered entry always hangs: a label column with later lines under the number is no layout any style asks for, so
  `[references] hanging` is left to entries with no number. `resolve` takes the brand for the font, so the content model
  holds a width a writer cannot get wrong; a browser's fallback font moves the text by a fraction of a point, the box's
  width being fixed.
- **A `.csl` file is checked before hayagriva reads it.** hayagriva's CSL reader (citationberg 0.7.0) is on quick-xml 0.38,
  which takes time quadratic in a tag's attributes (RUSTSEC-2026-0194) and memory in its namespace declarations
  (RUSTSEC-2026-0195); 0.41 fixes both and no citationberg release accepts it (its `main` does, unreleased). A style file is the
  one untrusted XML tabard reads, so the core counts each tag's attributes first, with quick-xml 0.42 (the version the tree
  already builds for plist; it has no such flaw and counts without the comparison), and refuses a tag of more than
  `MAX_CSL_ATTRIBUTES` (64; the CSL schema's own tags carry a dozen) with a `CitationError`. Measured before the limit: 80 000
  attributes in one tag took 12 s, 160 000 took 33 s. The two ignores stay in `deny.toml` as `guarded(...)`: the check
  `tools/check_advisory_ignores.py` fails when quick-xml 0.38 leaves the graph (drop the ignores and `quick-xml` here) or the
  guard's test is gone. A bibliography is BibLaTeX only, so hayagriva's YAML reader (unsafe-libyaml) is never called.
- **Every ignored Rust advisory states a condition the gate checks.** A reason that said "tabard typesets no bibliography"
  stayed in `deny.toml` after tabard began to. An ignore's reason now starts `kind(crate[ version][; argument]): why` with a
  kind from `tools/check_advisory_ignores.py` (`unmaintained`, `build-only`, `guarded`, `unused`), and `poe check` fails when
  the condition stops holding; `poe audit` runs `cargo deny -D advisory-not-detected`, which fails on an ignore whose
  advisory applies to no locked crate. No standard tool ties a reason to the dependency graph: cargo-deny keeps the reason as
  text.
- **Citation numbers are the kit's choice.** A journal decides whether numbers are raised, so `[citations] form`
  (`style`, `superscript`, `brackets`) is a kit key, not a `Report` argument. `style` is the default so that each style keeps
  its own look (AMA's raised numbers win over the default; the kit has to say so to change them). The core rewrites the
  in-text pieces of a style that says `citation-format="numeric"` (so the writers see only raised runs: PDF, HTML `<sup>`
  and Word `vertAlign` already draw them): `superscript` drops the brackets and parentheses and raises, `brackets` lowers
  a raised number into square brackets.
- **MathML in HTML, SVG where MathML cannot say it.** Typst 0.15 exports MathML; it leaves out `overline`, `underline`,
  `cancel` and skewed fractions with a warning, and the core then compiles each equation alone to find which has none:
  those are drawn as SVG. Chromium needs two fixes the core makes: a combining accent draws left of its base (spacing accents
  instead), and a radical needs U+221A in the font subset. The subset keeps the MATH table.
- **Word and PowerPoint: a picture, the source as alt text.** Editable Office equations (OMML) are later. An inline equation
  cannot be a picture inside a PowerPoint text run: its source is shown and reported as a problem. In Word the inline picture
  sits on the baseline by approximation.
- **The math font is a kit role** (`[fonts] math`; STIX Two Math, OFL, in the built-in theme). A kit that names a font with
  no OpenType MATH table is a `BrandError`, with no silent fallback: Typst would draw wrong glyph sizes.
- **A caption reads inline maths and references, nothing else of Markdown (2026-12-23).** A figure's, image's or table's
  caption is a string like any other, and the guides say `$..$` in a string is inline maths; it was printed as typed. Every
  writer now sets the caption from its runs (`blocks.caption_runs`: text, maths, and the references `refs.resolve` writes
  out), as it sets a paragraph: Typst (`pages/blocks.typ`), HTML (MathML), Word (the equation's picture inline) and
  PowerPoint (the source, and the `INLINE_MATHS` problem). Only the maths is split out of the string, in the core
  (`inline_maths`, which shares `parse_markdown`'s rule for prices), because a caption is plain text everywhere else: a
  default table cell reads no Markdown, and `*stars*`, `[brackets]` and `` `ticks` `` in a caption (`p < 0.05*`, `[1]`) must
  stay as typed. Full inline Markdown (`markdown=True` on a table) would read them. The caption keeps its runs
  (`blocks.Caption`, a `str` as `Cell` is) from the call that makes it, so maths that is not maths is refused where the caption
  is given, and the numbering ("Figure 1.") and the references do not read the text twice. A citation in a caption stays plain
  text, as it was. A caption without a `$` or a `@` reads as it always did: every caption in the examples, the docs and the
  tests was compared before and after.
- **Proof and slide HTML** (`outputs.proof`, `outputs.slideshow`) show a math run as its source in a `math-source` span:
  they have no resolver and no equation font in their own markup.
- **A Document refuses citations, labels and `tb.references()`** (`InvalidError`): its pages have no flow to number.
  Inline maths works there as in a report.
- **A Deck cites and numbers through `refs.resolve`, the code a Report uses.** The deck hands it every block of every
  slide in order and writes the result back (`Slide.rewritten`), at `save` and `lint`, so the slides it lays out and the
  HTML and PowerPoint writers read are the numbered ones. A footnote, `@sec:` and a citation in a title, the notes or the
  footer stay refused: no foot to put a note on, no sections, and those texts are shown as written. `references()` fills
  its slide alone; the list is split by laying candidate slides out and keeping the most entries that do not overflow the
  body (a binary search, one layout per probe), the slide's title standing for the heading (`resolve(titled=True)`).
  Why not split by estimate: the body's room depends on the brand's layout and type, and the layout engine already
  knows it.


## Numbered markers on an image (2026-12-24)

- **One drawing, in the picture's own units.** An image with markers is drawn once (`markers.draw`) as an SVG holding
  the file and the circles, its view box the picture's own size, so a marker's `x` and `y` are shares of the picture
  with no arithmetic anywhere else. Typst, Word and PowerPoint place that SVG as they place a figure; none of them draws
  a circle of its own. Where an area covers its box (`fit: "cover"`), the crop cuts the whole drawing, so the markers
  stay on the picture by construction; the box's size is used to size the circles and to name a marker the crop
  cuts off. A slide's image area does not know its height until its rows are laid out, so a deck is laid out once
  first with the picture drawn by its width (`_pictures`), only to measure each such area's box, and then drawn from
  it: Typst, Word and PowerPoint size the circles from the same box.
- **Circles shrink before they overlap, and a crowd is a problem.** The circles are the kit's size in points. A
  picture drawn small, or markers placed close, would draw them on one another, and an area cannot grow, so the
  circles are drawn smaller instead, all alike (label and ring in step), as much as the nearest two need to keep a
  ring's width between their rings. The floor is the brand's `minimum` type size for the label: below it the text is
  unreadable. Markers that still touch at the floor are drawn there and reported, one problem a pair naming both
  (`CROWDED`): dropping a marker would lose what the author meant to show, and one number a kit cannot override
  would be a hidden tunable. The rule reads only the markers' places and the drawn size, so every output gives the
  same answer. A marker the crop cuts off does not count: it is reported already and is not on the picture.
- **HTML draws it live, not through the Typst pages.** A report's HTML takes the same drawing with the page's custom
  properties (`--marker-fill`, ...) for colours, so one drawing serves light and dark with the picture once in the
  file, and a small script (`js/markers-live.js`) shows a marker's `data-tooltip` in the page's look. A slideshow and a
  proof page are Typst's pages as SVG, like the PDF: no tooltips there.
- **The legend is text, not part of the picture.** Under the caption in every output (a badge and the note; in Word and
  PowerPoint the label strong and the note: neither has a badge to draw beside text), so it is read, searched and
  translated, and a screen reader gets the notes: the markers in an HTML page are not tab stops (an image's children are
  not exposed), the legend is the keyboard's route to the same text.
- **A leader needs a target.** A marker sits at (`x`, `y`); `target=` is the point a leader line runs to, for a circle set
  where there is room. The kit says whether leaders are drawn (`[marker] leader`, a role or `none`), as it says whether
  a ring is.
- **Rejected: markers as HTML elements over an `<img>`.** Responsive and simple in HTML, but a second implementation of
  the circles and their positions beside the one every other output needs.


## A figure's place: in the text by default, a float on request (2026-12-24)

`tb.figure(..., place="here" | "auto" | "top" | "bottom")`. `here` is the default and is today's behaviour: a figure
that misses the foot of its page is drawn shorter or moves whole, and the text after it moves with it. `auto` as the
default would move every figure of every existing report to the top or foot of a page, so no document would stay as it
is; a report opts in per figure. A float is Typst's `place(float: true)`, the same mechanism a `wide` figure in columns
already used: the text after it fills the room it leaves. It is drawn at its natural height: the shrink-to-fit and the
empty-page problem belong to figures in the text, where the room is known at the figure. A float taller than a page is
a problem (`float taller than a page`, formerly worded for `wide` blocks only). HTML and Word keep every figure in the
text: a screen has no page foot, and Word places its own.

- **A font shared by built-in kits is stored once, in `src/tabard/fonts`, and a kit names it `tabard:Name.otf` (2026-12-25).**
  `journal-ieee` and the built-in theme both set STIX Two Math, and each kit folder held its own copy: the wheel then
  carried the file twice (check-wheel-contents W002). A kit's paths may not leave its folder (a kit is read from anywhere,
  and a path out of it would read any file), so the shared folder is a second place with a name of its own, resolved by the
  kit loader to a file that must exist there; any kit may use it, which gives a user kit tabard's math font without a copy.
  The alternative, one built-in kit naming a file in another kit's folder, makes the theme depend on a kit that is not the
  theme. The duplicate check stays check-wheel-contents's.


## Fuzzing: Hypothesis for the public API, cargo-fuzz for the Rust readers (2026-12-25)

OpenSSF's `dynamic_analysis` criterion asks that the inputs a program reads are run against it with random and
malformed data. tabard's inputs enter at two layers, so it uses the standard tool of each.

- **Hypothesis** (`tests/test_fuzz.py`, marker `fuzz`) for what Python reads and for end-to-end behaviour: a brand kit
  (`tabard.toml` and its assets), Mermaid source, Markdown going into a report, an SVG picture saved as PDF and HTML.
  A property over the public API finds a fault that is in no one function: a kit that loads and then breaks the layout
  reader, an SVG the core accepts and the HTML writer cannot nest. It is a dev dependency already.
- **cargo-fuzz** (`crates/core/fuzz`, libFuzzer) for the core's readers of bytes: Markdown, fonts, a bibliography, a
  citation style, an SVG, an equation, a PDF. Coverage guidance reaches the input a generator does not (a font table, a
  quick-xml state), and it runs the optimised build the wheels ship.
- The seeds (`crates/core/fuzz/seeds`) are one set of valid inputs for both. A fuzzer writes what it finds to its first
  corpus folder, so the workflow gives it `fuzz/corpus/<target>` before the seeds.
- One property for both: the call returns, or raises a `TabardError` that is not an `InternalError`. A dependency's
  traceback, a panic that reaches Python (`InternalError`), a hang and unbounded memory are findings. `poe test` runs the
  Hypothesis tests with a fixed seed (about half a minute); the nightly workflow runs 20 times the examples with a new
  seed and every cargo-fuzz target, under a memory cap and a deadline, and reports without gating (a finding is fixed
  forward, like any failure on a platform that blocks nothing).
- Fuzz tests are one file, as an exception to "a test file only for a new module": the concern is one, dynamic
  analysis, with one set of generators. A finding's regression test goes in its module's file.

What the first runs found, each fixed where the invalid state is made:

| Input | Fault | Fix |
|---|---|---|
| bibliography | `@string{a = a # {x}}`, or a chain of 100 000 strings: stack overflow, the process killed; doubling strings and a large expansion: no end, gigabytes | `MAX_STRING_DEPTH` and `MAX_CITATION_BYTES` checked on the raw entries before biblatex resolves them |
| bibliography | `crossref` or `xdata` naming its own entry, two entries naming each other, or a chain of fifty thousand: stack overflow in biblatex, the process killed; links that fan out double the steps at each level | the links of the raw entries are checked first: no cycle, at most 32 deep, at most 1000 resolutions for one entry |
| citation style | a DOCTYPE inside an element: `unreachable!` in the XML reader inside hayagriva, an `InternalError` | the guard that already refuses crowded tags refuses a DOCTYPE (a CSL file has none) |
| SVG | nested a thousand deep: `RecursionError` in the HTML writer | `MAX_SVG_DEPTH` checked before the SVG is parsed |
| SVG | a filter chaining a hundred primitives: 1.3 GB in a PDF, a few hundred fill the machine | `MAX_FILTER_PRIMITIVES` checked before the SVG is parsed |
| SVG | a blur on 317 rectangles: 88 s to draw a PDF, the filter applied by attribute or style sheet | `MAX_FILTER_RUNS`: the primitives of every filter, once per element it applies to, counted on usvg's resolved tree |
| SVG | `xmlns:xlink=""`: usvg reads it, the HTML writer's expat raises `ParseError` | refused in the core's scan, as Namespaces in XML 1.0 forbids it |
| font | a cmap group naming four billion code points: Typst reads each of them, gigabytes; `font_characters` the same | the cmap's groups must be ascending, apart and within Unicode, else the font is refused; `font_characters` visits Unicode once |
| font | a font without `maxp`, and others: skera panics when cutting it down | `web_font` refuses it as a font that cannot be cut down |
| brand kit | a path value the system cannot look up (too long, a NUL byte, `~unknownuser`): `OSError`, `ValueError`, `RuntimeError` | the kit's file lookup turns each into a kit problem |
| brand kit | `[running] text = []` (an invalid style value): the layout reader used the invalid value, a `TypeError` | a style's fallback is the theme's value, never the invalid one |
| brand kit | `type = "0"`: `AttributeError` | the type table is checked to be a table |
| brand kit | a type size or step so large that `ratio ** step` overflows a float; a TOML key of a thousand parts; `nan` as a number | sizes are limited to `MAX_TYPE_POINTS` and a number must be finite; a kit's and a layout's TOML is read by `tomlfile`, which refuses nesting past `MAX_DEPTH` (32) and turns a parser's `RecursionError` into the same refusal, because `tomllib`'s own stop for a deep key or table varies with the Python's patch release and stack |
| Mermaid | a character XML cannot carry (a control character, a lone surrogate): `ParseError`, `UnicodeEncodeError` | refused at the source as an `InvalidError` |
| Mermaid | a diagram Mermaid takes more than the budget to draw: V8's `JSTimeoutException` | the engine's one wait for V8 reports it as an `InvalidError`; `render_mermaid` takes the budget as `seconds`, so a test needs no minute-long diagram |
| SVG picture | an empty `style=""` attribute: `TypeError` in the web writer's font search | the search reads the attribute when it is there, else the style sheet |

Limits that are not fixed: V8 runs a script to the end after its wait has timed out, so a Mermaid diagram that hangs
holds its runtime until it finishes; a large diagram (an 18 KB sequence diagram took 37 s) draws, slowly, within the
budget. The ELK, Vega and Mermaid bundles are vendored and unmodified, so a fault inside one
is reported to its project and bounded by the budget, not patched here.

## CI in two tiers, and a gate that runs once per tree (owner, 2026-12-25)

Getting one release pull request green took a day. Measured on GitHub (a green run of the release-prep pull request, 2026-12-25):
the Linux test job took 21 minutes, 10 of them the gate proofs and 3 the Rust tests; the live-HTML job 16 minutes, the Office job
10, CodeQL 8, macOS 6, min-deps 5; the same tree was then checked again on the push to main and in the release, with the
platform grid beside each. Locally `poe check` took 20 to 50 minutes under load, and the shared heavy slot added 30 to 80 minutes
of queue.

- **The gate keeps what can stop a change; a schedule keeps the rest.** `ci.yml` is lint, the two reference systems' tests, the
  package check, security and the commit hooks. The proofs (a cold build each), the other systems and Pythons, every platform's
  wheel, the lowest dependencies, coverage and fuzzing move to `nightly.yml`; the Office and live-HTML checks run on a pull
  request only when a path they depend on changes. *Reason:* a check that fails for a reason the change did not make, or that
  cannot fail for the paths a change touches, only delays the merge. *Cost:* a break the gate no longer sees shows up the next
  morning, as an issue, and a release prints the latest result instead of waiting for it. A pull request that changes a gate, a tool
  or a workflow runs the proofs itself, since those are the changes that can break them.
- **One decision per tree, recorded as an artifact.** `ci-ok` uploads `ci-passed-tree-<git tree>` when it passes; `plan` looks
  it up before anything runs. *Reason:* the tree the pull request tested is the tree main gets and the tree a release starts from,
  so a second and third run prove nothing new. The tree is the commit's, not its hash, so a squash or merge commit finds its
  pull request's pass. *Rejected:* a third-party action for skipping duplicate runs (`fkirc/skip-duplicate-actions`): the question is one exact
  lookup, whether this tree passed `ci-ok`, which thirty lines of `gh api` answer with the workflow's own token, and the job that
  decides whether CI runs should not run code we do not control. *Rejected:* a merge
  queue, which tests the merge result itself: it exists only for repositories owned by an organization. Instead the ruleset
  requires branches to be up to date, so the merge commit's tree is the pull request's.
- **The local gate skips the three Rust tasks that compile when no Rust differs from `main`; the Python suite always runs
  whole.** Measured here, step by step (2026-12-25): the static gates total 80 seconds; clippy 37, rustdoc 14 and `cargo test` 152
  seconds cannot fail for a change that touches no crate or Rust config; the suite took 326 seconds with the machine's load at
  30 and about 190 on a CI runner. The other Rust gates (format, shear, deny, layout) take a second each and always run. *Rejected:* selecting Python tests by what changed with pytest-testmon. Tried: after an edit
  to a kit's `tabard.toml` it ran no test, though `tests/test_brand.py` reads that file; it records only code that runs in
  the test's own process, so tests that start `tabard` in a subprocess, read the source or the docs, or use a rebuilt extension are
  not tracked either. Making it sound means a full run for every change but pure `.py` edits, a list of tests to run
  always, and a database per worktree to start from (a fresh worktree has no history, which is where the agents work). The suite
  takes 3 to 4 minutes on a CI runner, so the gain is small beside the risk of a regression that the local gate passes and CI
  finds.
