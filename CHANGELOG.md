# Changelog

All notable changes to this project are documented here, in the [Keep a Changelog](https://keepachangelog.com/) format.
The release workflow writes each release's section from the Conventional Commits since the last one.

## [0.5.0] - 2026-12-25

### Added

- report: Say when a figure moves whole and leaves its page empty
- blocks: Set a table cell apart with tb.cell(text, tone=, strong=)
- report: Read Markdown tables and mermaid fences in added text
- problems: Print what save and lint return one problem a line
- formats: Add the px unit and named sizes for social posts
- office: Save .dotx and .potx templates, logo on the master
- deck: Add a footer line to every slide
- layouts: Fit a piece of art whole with fit = "contain"
- layouts: Ready-made flyer, price list, invoice and social layouts
- layouts: Copy a built-in page layout to edit, and a footer line
- document: Repeat each page on a sheet with copies
- cli: Preview a template, and say what a preview needs
- brand: Save the kit's logos as PNG files and one sheet
- cli: Help names the logo export and an email signature
- deck: A template whose master has no logo says so
- core: Draw equations from Typst math syntax
- core: MathML for equations and $..$ in Markdown
- core: Citations from BibLaTeX in CSL styles
- engine: Equations and citations through the bindings
- report: Equations, citations and numbered cross-references
- writers: Equations in HTML, Word and PowerPoint
- brand: [page] columns and gutter
- blocks: Wide=True spans a figure, table or equation across columns
- report: Report(columns=) sets the content in columns in PDF
- web: A report in columns is CSS columns on a wide screen
- docx: A report in columns is Word sections of columns
- core: Read Markdown footnotes into a footnote node
- report: Footnotes, numbered sections and @sec: references
- guide: Two-column-paper and equations starters, tested with paper
- charts: Report text drawn over text in a matplotlib figure
- kit: Add the journal-ieee page for an IEEE Transactions article
- layouts: Slide areas take weight and a body takes size
- blocks: Export the block types the tb.* functions return
- deck: Cite, number and list references in slides
- citations: Add the vancouver, vancouver-superscript and ama styles
- brand: Add [citations] form for the look of numbered citations
- markers: Draw numbered callout markers on images
- brand: Style the reference list: size, number colour, hang
- brand: Let a cover's ground and text be written as colours
- blocks: Place a figure as a float at the top or foot of a page
- deck: Slideshow controls as icons, with first slide and all slides
- check: Audit a deck's notes and overview views with axe-core
- gate: Use the template's no-shortcuts check
- brand: Hold graphics to 3:1 contrast when a kit loads
- brand: Hold art under content to the same contrast as the content

### Changed

- **Breaking:** report: Narrow running text to a 70-character measure — one-column reports have narrower running text and so more pages and lines. A kit keeps the old line length by setting `[page] measure = 200` (the margins then rule).

### Removed

- blocks: Drop a label-kinds tuple nothing reads

### Fixed

- charts: Draw marks placed in pixels whole in a shorter place
- mermaid: Keep a word wider than its node whole on a line
- charts: Say when a chart's text is set whole in another font
- browser: Report a lifeline through a sequence's label in check
- mermaid: Break a Chinese or Japanese label between its characters
- diagram: Say when a label is set whole in another font
- mermaid: Set a sequence's message label on a patch of the ground
- report: Break a link in a table cell after its slashes and hyphens
- report: Split a table that would leave much of its page empty
- mermaid: Draw one patch per message label, without a halo
- preview: Find Quick Look on PATH alone, so no test fakes the system
- html: Draw a drawing's text at its font's own metrics
- png: Draw PNG pages from the PDF with hayro
- drawing: Set only the character a font lacks in another font
- formats: Convert inches to millimetres exactly
- blocks: Align a column of amounts with a currency sign right
- brand: Fill a title band and cover with the brand's primary
- fonts: Name a condensed cut by its own family
- brand: Check that a logo's text is in a font the kit has
- brand: Satisfy mypy in the SVG text check and a master test
- layouts: Read a logo and text on the band under them
- deck: Keep the footer clear of the number and report when it is not
- cli: Write an example for every help topic that is a document
- brand: Name a logo whose text runs past its viewBox
- layouts: Close up the lines of a headline in a page area
- brand: Mark save_logos as public API for the dead-code gate
- docs: The flyer recipe says format=, and a check for the class
- deps: The all extra includes check
- cli: Preview stops a reader that hangs and says what to install
- cli: Preview names its PNGs from the whole file name
- types: Satisfy mypy in the reference pass, Word writer and tests
- refs: Resolve cross-references and citations in captions
- core: Read a bibliography as BibTeX and set it as the guides do
- core: A dollar sign before a digit is text, as the guide says
- pages: Report a display equation wider than its column
- deck: Set a slide's display equation at the slide's equation size
- pages: Size a heading in a text area from the area's own text size
- pages: Keep a range of numbers on one line
- docx: Keep the ink of an inline equation picture
- core: End a LaTeX command name at one space with an if
- web: Type the columns code for mypy
- web: Keep the last block's neighbour rule in Markup.blocks
- pages: Report a picture area's problem on its page
- markdown: Maths that starts with a digit is maths again
- deck: Refuse a citation in a title or footer as in a slide's text
- web: Saving a page names the characters its fonts lack
- citations: BibTeX double quotes are curly quotes
- blocks: A negative number in a table shows a minus sign
- docx: End a columns section in its last paragraph
- maths: A refused equation names where it is and what LaTeX needs
- deck: Keep a slide's content clear of its footer
- docx: Cut an inline equation picture to its ink
- math: Refuse a call Typst rejects at the call, and bar(x)
- core: Keep an article number and a container title as written
- refs: Leave appendix headings unnumbered, refuse "Section @sec:x"
- report: Columns, byline, table captions, slide room, docs
- diagram: Release a download's object URL once it has started
- hooks: Poe check sees main's unpushed code
- charts: Count rows given as text by the data's format
- charts: Count a map's features towards the row cap
- report: Draw a bullet list's markers in glyphs every kit font has
- html: Link a footnote back with a character the fonts draw
- charts: Draw a matplotlib figure that holds a lambda
- charts: Name the text a matplotlib figure cuts off
- report: Say how to be rid of a page left empty
- report: Set maths in a caption as maths
- Close the code-scanning alerts on three regular expressions
- markdown: Keep a numbered list's start number in every output
- cli: Tabard check reports text in the colour of its ground
- report: HTML draws a layout's own art and honours kit-art = false
- html: Set text in a logo or an SVG image in the kit's font
- html: Set text in a kit's art SVG in the kit's font
- mermaid: Read a CSS colour name as a sequence box colour
- report: Scale an image to the room at a page's foot, report a gap
- svg: Read a text's size and family as drawn, not by its attributes
- markers: Shrink crowded markers, report those that still touch
- citations: Refuse a .csl style with a tag of over 64 attributes
- references: Start every numbered entry's text at one place
- brand: Report graphics below 3:1 instead of refusing the kit
- brand: Ship STIX Two once and let kits name it as tabard:Name.otf
- brand: Refuse invalid kit values as kit problems
- mermaid: Refuse a source XML cannot carry; report a timeout
- citations: Refuse runaway BibTeX strings and a CSL DOCTYPE
- svg: Refuse an SVG nested too deep; read an empty style attribute
- fonts: Refuse a font whose cmap runs past Unicode
- citations: Refuse crossref and xdata links that loop or fan out
- svg: Refuse a filter that chains too many primitives
- svg: Refuse an SVG that undeclares a namespace prefix
- svg: Refuse an SVG that runs too many filter primitives
- citations: Refuse crossref links in the order the file gives them
- brand: Refuse deep TOML the same way on every Python

### Security

- security: Tie each ignored Rust advisory to a checked condition

## [0.4.0] - 2026-12-09

The first public release: the repository opens at this version. The sections under it describe the releases before
it, as they were written.

### Fixed

- browser: Close a WebSocket a page opens while `tabard check` reads it — the check refused every other request that left the file, but a WebSocket still reached its server
- deps: Update serde_json to 1.0.157 (RUSTSEC-2026-0649, RUSTSEC-2026-0650, RUSTSEC-2026-0659)

## [0.3.1] - 2026-12-08

### Fixed

- mermaid: Carry only the brand's colours in a drawing's markup, in SVG and HTML — Mermaid's defaults that its style sheet overrides (an actor's `#eaeaea`, a note's `#EDF2AE`), rules for parts a drawing does not use (a popup menu's shadows) and markers nothing points at are gone. Colours a source names itself (`classDef`, `style`, `rect rgb(...)`) stay. In PDF and PNG a sequence's arrowhead is now drawn in the link colour, not black, and a kanban column's title in the ink that reads on its fill.
- mermaid: Draw a sequence that groups participants in a `box` (it failed with "Option is not defined")

## [0.3.0] - 2026-12-08

### Added

- report: Choose a report's opening per report — `tb.Report(..., title_block="plain" | "band" | "cover")` overrides the kit's `[page] title`, in either look and every output that draws a title block. "plain" opens as a paper does: title, byline, summary, body on page 1.
- browser: Report a line that runs through a text in `tabard check` — a link, a branch or a lifeline a diagram draws over a text's letters, where nothing opaque hides it

### Changed

- **Breaking:** brand: The plain look (`tb.Report(..., plain=True)`, the default) changes the pages only (white paper, no page art) — `[plain]` may no longer set `page.title` or `cover.*`, and a kit that does fails to load (and `tabard brand check` fails) naming the fix: delete those lines. A report opens with the kit's `[page] title` in both looks, a band and a cover in `[cover]`'s colours, so a plain report in the built-in themes now opens on its cover; `title_block="band"` or `"plain"` for one that does not.
- **Breaking:** brand: A kit whose `[cover] background` is its paper's colour fails to load (a band would not show); larchmere's cover and band are now its `sunken` parchment.
- **Breaking:** report: Without a cover, the summary no longer ends its page — the report runs straight on under it, so a short report fits one page. After a cover the summary keeps a page of its own; `r.add(tb.page_break(), ...)` keeps one without.
- **Breaking:** mermaid: Size a sequence's lanes from its text and its place — each participant is as wide as its longest line, at most `[diagram] node-width` and its share of the place, never narrower than its widest word; messages and notes wrap to their lane instead of the whole drawing scaling down, and participants sit one `node-gap` apart (was two). Sequence diagrams come out narrower and, where their words allow, fit their place at the brand's size. A participant's name or a note broken by hand (`<br/>`) gets a box as wide as its own lines.
- deck: Grow a Mermaid diagram to fill its slide area, keeping its shape, instead of drawing it at the brand's size with empty space round it

### Fixed

- docx: Set a band title block as tall as the PDF's in LibreOffice (after a plain one, text can still sit up to about 10 pt lower than in the PDF), so a one-page band report no longer loses words across page 1's foot
- docx: Set each line under the descender of the line over it, as the PDF does: a heading, a metric, a box, a table row or a picture no longer moves what follows it
- docx: Keep a card, note or tile among columns in its row, so LibreOffice no longer splits it across a page's foot or moves it to the next page
- mermaid: Set a link's label and a git graph's commit label on an opaque patch of the ground, so no line runs through their letters (Mermaid's patch was half clear)
- mermaid: Measure every text a sequence wraps in the brand's font, so where a label wraps no longer depends on what the process drew before
- mermaid: Keep an entity (`#lt;`, `#59;`) whole where a sequence wraps its text
- mermaid: Say a ZenUML source is not supported and to write it as a `sequenceDiagram`, instead of Mermaid's "No diagram type detected"
- deck: Refuse a slide that fills none of its layout's areas at `slide()`, with an `InvalidError` naming the layout, instead of a bare `ValueError` at save
- layouts: End a letter's text 12 mm over the hairline at its foot, so a full page's last line no longer sits on it

## [0.2.0] - 2026-12-07

### Added

- diagram: Tell a diagram in scenes — `with g.scene(note):` adds what its block adds at that scene. In HTML a player in the toolbar band plays, pauses, stops and steps (keys in a report; a click arms a slide's drawing); what a scene brings draws and fades in under a halo, its links flow while it plays, and a screen reader hears each scene it stops at. Every static output stays as it was. The timings are new `[diagram]` and `[motion]` keys of the theme.
- diagram: Save a diagram's scenes as an animated GIF — `g.save("x.gif")` plays the top level as a page does: the whole diagram first, then each scene with its halo and note, at `[diagram] frame-rate`.
- mermaid: Tell a flowchart or a sequence in scenes — a `%% scene: <note>` line cuts the source.
- report: Save a page with the host's fonts — `Report.save`, `Deck.save` and `Document.save` take `fonts="host"` for their HTML, as `tb.embed` does: no `@font-face`, for a site that serves the brand's fonts itself.
- browser: Check each colour mode a page offers — `tabard check` walks both modes of a page with a switch, the one a page saved with `mode=` holds and those a host's fragments draw, and a level told in scenes at its first, a middle and its last scene; each problem names its mode.
- diagram: Show the keyboard's focus on a live drawing with the kit's ring and tint (`[diagram] focus`, `focus-ground`), none after a click.

### Changed

- **Breaking:** brand: Darken the built-in theme's first series blue — `series[0]` is `#2976D4` (was `#2A78D6`), so white labels on it reach WCAG's 4.5:1; whatever the built-in theme draws in it is a shade darker.
- **Breaking:** mermaid: Draw every kind in the brand's sizes and colours — journey, timeline, quadrant, XY chart, git graph, sankey, packet, radar, treemap and C4 take `[diagram]` and `[chart]` instead of Mermaid's own 10 to 14 px type and its colours, and charts fill their place. No drawing keeps a colour Mermaid derives (its darker shades, greys, a pie's black rim): each takes one of the brand's, and each word takes the brand's ink that reads at 4.5:1 on the fill under it. `tabard.mermaid.config` takes the source, the place's height and a unit as well.

### Fixed

- mermaid: Report where Mermaid sets texts over each other or a shape (a C4 diagram's relation labels), in a document's problems and in `tabard check`
- embed: Give each colour mode's frame its own page ground, pad it, set its words in the kit's family and keep the zoom hint off the drawing
- diagram: Keep a loop's label beside its loop
- diagram: Download beside a stylesheet the page cannot read
- charts: Name a live chart by its title, caption or kind

## [0.1.1] - 2026-12-07

### Added

- diagram: Mark a live diagram's band on a page — the theme's `[diagram]` `live-ground` and `live-edge` give the drawing in a report's HTML or an embed a ground and a hairline, on screen only (never in PDF, PNG or Office); a kit sets either to none to leave it out.

### Changed

- **Breaking:** Ship Mermaid inside tabard — the `tabard-mermaid` package is gone: Mermaid's own files are in tabard's wheel and the `[mermaid]` extra installs only mini-racer. Install `tabard[mermaid]` (or `tabard[all]`) alone and drop any `tabard-mermaid` line (the `#subdirectory=packages/tabard-mermaid` pin).
- **Breaking:** diagram: Scroll the page past live diagrams and start them whole — on a page (a report's HTML, an embed) a plain wheel or a trackpad's two fingers always scroll the page; pinch, Ctrl or Cmd with the wheel and the buttons zoom, and a hint says so the first time. Slides keep the plain wheel. Every level first opens whole, an overview, with a hint to zoom in where whole reads too small; `tb.embed`'s `view` defaults to `"fit"`, and `view="readable"` starts zoomed in to readable text as before.
- **Breaking:** brand: Tighten the theme's diagram spacing — the built-in theme's `[diagram]` `node-width`, `box-padding`, `node-gap`, `layer-gap`, `label-layer-gap`, `link-gap` and `margin` are smaller, so every diagram is drawn tighter, in PDF, PNG and Office too, unless its kit sets these keys itself.
- **Breaking:** diagram: Size a page's frame to its top level — a live diagram on a page is as tall as its top level needs, no longer as tall as its tallest level; a taller level opens whole and smaller, with the hint to zoom in.

### Fixed

- diagram: Centre a slide's level and say only pinch on touch

## [0.1.0] - 2026-12-07

### Added

- core: Typeset Typst in an in-memory world
- core: Export, query and measure documents, read fonts and markdown
- errors: Add BrandError and the did-you-mean message
- problems: Add the Problem value
- brand: Ship the built-in tabard theme
- brand: Load, derive and check brand kits
- brand: Read kit fonts through the engine
- brand: Accept only vector assets in a kit
- blocks: Add the content model
- brand: Style every element from one theme file
- report: Lay a report out as PDF, PNG and SVG pages
- engine: Lay graphs out with ELK
- errors: Count a long list of allowed values instead of listing it
- brand: Style diagrams from the theme file
- diagram: Draw diagrams laid out by ELK, from calls or Mermaid
- brand: Style slides and the slideshow's motion from the theme
- deck: Lay a deck out as slides, lint overflow and present in HTML
- engine: Read a font's default weight
- cli: Add brand init and brand check, and a command that writes a starter script
- brand: Set the built-in theme in ink with a small red accent
- deck: Sit a slide's body where the brand says under its title
- deck: Give a figure beside text the larger share of the slide
- brand: Let a medium set its own type steps
- layouts: Read and check slide layout files
- layouts: Show a layout in one line and say where a kit's go
- brand: Add the [chart] style
- engine: Draw Vega-Lite charts as SVG with Typst's text widths
- chart: Draw Altair charts and Vega-Lite specs in the brand
- outputs: Draw charts live in HTML pages and slideshows
- chart: Add tb.chart(), matplotlib and seaborn in the brand
- charts: Give value axes ticks by the length of their plot
- charts: Carry a live chart's data as a table in HTML
- engine: Outline an SVG's text and name a face's legacy family
- pages: Say where every block of a slide landed
- deck: Save a deck as an editable PowerPoint file
- report: Save a report as an editable Word file
- plugin: Add using-tabard, one agent skill as a Claude Code plugin
- plugin: Teach the skill PowerPoint and Word files
- brand: Ship five built-in themes, chosen by name
- brand: A kit's art on a report's cover page
- outputs: Let save set a PNG page's resolution
- outputs: A report's cover and page art in HTML and Word
- brand: The built-in theme's report opens on a cover
- brand: Let a size name a heading level, h1 to h6
- layouts: Let art bleed off the slide or page edge
- layouts: Override per folder, hide layouts, prompt in samples
- brand: Accept PNG, JPEG and WebP logos, art and assets
- brand: Let a font role name an installed family
- docx: Carry the brand in named styles, not on every run
- blocks: Add page_break() for a report, in every output
- report: Place text anywhere on a page with page layouts
- report: Lay out every report on page layouts
- document: Print fixed pages with bleed, crop marks and sheets
- layouts: Add business card, postcard, badge, certificate, poster
- document: Show a document's pages as one web page
- document: Save a document as PowerPoint to edit
- print: Keep text and a plain report's band inside a safe edge
- cli: Add tabard help and tabard example for agents new to tabard
- cli: Add tabard preview to draw a PDF or Office file as PNGs
- print: Name text below a print minimum and pure white or black
- layouts: List each area's box, size in points and align
- layouts: Refuse page art still boxed in shares, naming it in mm
- diagram: Tooltips, levels a node opens and zoom in HTML
- diagram: Zoom and fit buttons and wider zoom in HTML
- diagram: Start readable on a narrow screen, pan across
- diagram: A live diagram is a frame of fixed bands
- diagram: A brand kit's own icons on a diagram's nodes
- diagram: A node read from Mermaid opens a level, has a tooltip
- diagram: A note per level, in a band under the toolbar
- diagram: Download a level as SVG or PNG, a table as CSV
- diagram: A tooltip sits beside what it describes
- Save several files from one layout, each problem once
- report: Keep a short lead-in paragraph with what it introduces
- deck: Name kit art lying under a slide's table, figure or number
- brand: Let an icon be a logo of the kit
- layouts: Say where a crowded flow would start clear of it
- diagram: Pinch a page's drawing with two fingers to zoom it
- diagram: Name a link's label drawn over a node or another label
- cli: `tabard check` names what overlaps or is cut in saved HTML
- browser: Plant overlaps in a deck, name motion that should rest
- layouts: Set a logo in a report's margin line, in every output
- embed: Put a live figure inline in another site's page
- core: Give a font's ascender, descender and units per em
- engine: Draw Mermaid in a V8 runtime of its own
- browser: Check the nodes Mermaid drew, and find each kind clean
- embed: Leave the fonts to a host that serves them
- browser: Run axe-core in tabard check
- core: Cut a font down for a web page, as WOFF2
- html: Carry only the glyphs a page shows, as WOFF2

### Changed

- **Breaking:** Replace the scale placeholder with the engine module
- **Breaking:** blocks: A figure draws itself into a Drawing
- **Breaking:** brand: Style the page chrome and name the layout options
- **Breaking:** brand: Make the built-in theme's primary red, indigo secondary
- **Breaking:** report: Save a report as one web page — Report.save's mode defaults to None instead of "light"; fixed outputs still come out light.
- **Breaking:** blocks: Draw a figure for its slot's height as well as its width — Figure.draw takes `height_pt` (None when the place has no height); a figure of your own needs the parameter. Diagram's `flow` defaults to None (chosen per place) instead of "right".
- slideshow: Carry each glyph outline and font a deck shows once
- **Breaking:** deck: Lay every slide out by a layout of its brand — Deck.cover, Deck.chapter and Deck.end are gone: use d.slide(title, layout="cover", subtitle=...). The page options move from [layout] to [page] (Brand.page); [layout] now holds paths and packs. [slide] statement-size, number and accent are gone: layouts set them.
- **Breaking:** diagram: Let a diagram's ground be clear, the theme's default
- **Breaking:** brand: Give a kit art behind every slide and page, at a strength — art asset paths are relative to the kit folder, not assets/ ("arcs.svg" is now "assets/arcs.svg"), and art is SVG only.
- **Breaking:** blocks: Give a note's title the space a card's has — [card] title-gap is now [text] title-gap.
- **Breaking:** report: Plain look for paper by default, and a summary page
- **Breaking:** formats: Size reports, decks and kits by named page formats — Deck(size=) is now Deck(format=).
- **Breaking:** document: Draw a document in the kit's full look by default — tb.Document defaults to plain=False; pass plain=True for white paper and no page art.
- **Breaking:** core: Refuse links to other schemes and nesting deeper than 64
- **Breaking:** layouts: Box page art in mm, size text in points, name a logo — a page layout's [[art]] box is millimetres, not shares of the paper: multiply each share by the paper's side (left and width by its width, top and height by its height). letter's fold and punch marks now sit at DIN 5008's A4 places on any paper.
- **Breaking:** charts: Count a chart's rows before Vega runs — a chart that carries and makes more than 100 000 rows, gives a generator in anything but finite numbers, or calls sequence() in an expression is refused with an InvalidError naming the part of the spec.
- **Breaking:** engine: Stop a chart or a layout at half of V8's heap
- **Breaking:** Make the core install light, charts and diagrams an extra — `pip install tabard` no longer installs mini-racer. Code that draws a chart or a diagram (murebot's reports and decks) must install `tabard[charts]`, `tabard[diagrams]` or `tabard[all]`; without it the first save that draws one raises `ExtraError`. `tb.chart()` without matplotlib raises `ExtraError` (still a `ModuleNotFoundError`).
- **Breaking:** diagram: Draw Mermaid of every kind with Mermaid itself — `Diagram.from_mermaid` needs the `[mermaid]` extra (`tabard-mermaid`), for flowcharts too. Its icons= is gone: icons are Mermaid's own syntax, `lucide:<name>` and `kit:<name>`. A cylinder is drawn as a cylinder, no longer as a node with the database icon. add, box and link refuse a diagram read from Mermaid.
- **Breaking:** embed: Show the light drawing unless asked otherwise — a fragment without a theme shows its light drawing, whatever the reader's system prefers; `mode="auto"` follows the reader's system, as the default did before.

### Removed

- **Breaking:** brand: Drop Office templates, list a brand's fonts once — a kit's [templates] section is an unknown key, and Brand.template() is gone.
- **Breaking:** cli: Remove the start command — `tabard start` is gone; copy a script from the guides instead.

### Fixed

- core: Keep heading braces literal unless exactly {#id}
- pages: Space lists, stack tile labels and align numbers right
- diagram: Draw box titles over the links that cross them
- diagram: Draw calm links: straight pieces, labels on their line
- diagram: Step links where there is room, clear of box borders
- engine: Give V8 a small stack so a runaway recursion is an error
- diagram: Keep a moved step off other links' lines
- diagram: Type the diagram's public attributes
- deck: Keep the slideshow visible when the notes show
- brand: Set the built-in theme in static Figtree
- diagram: Give icon tiles and highlighted nodes fills of their own
- pages: Set strong text in the brand's strong weight
- outputs: Keep a figure's text in the brand's font in SVG pages
- diagram: Keep a diagram running right while its text reads
- brand: Write a medium's type steps into a starter kit as TOML
- layouts: Type a layout file's problems and mark slide() public
- deck: Set a slide's logo and number in its margins, centred
- pages: Name each slide's art by its asset, not its place
- layouts: Refuse a picture in rows all as tall as content
- layouts: Type the rows a picture's check reads
- chart: Lay out a copy of a matplotlib figure for each drawing
- docs: Give the chart examples data their libraries take
- chart: Name the font of a matplotlib figure the brand lacks
- charts: Type the tick config an axis gets
- brand: Say where a moved theme key went
- deck: Give the slide logo clear space from the content
- charts: Set category labels upright
- deck: Fit a labelled diagram beside its text, or give it the width
- blocks: Give a card's title more space than its text's lines
- pages: Name the characters the brand's fonts cannot draw
- outputs: Carry only the mode an HTML file is saved in
- pages: Keep the uncovered check and the figure SVGs apart
- plugin: Name only what was checked, and one wheel file per run
- plugin: Show the kit page the layout files, copy files in Python
- pages: Start a metric's label below its value's descenders
- deck: Stretch a filled area to the height of its content-tall row
- diagram: Measure labels with the fonts they are drawn with
- charts: Name the characters the brand's fonts cannot draw
- pages: Say when a metric's value is wider than its tile
- pages: Keep a short table or code block on one page
- pages: Keep a figure or picture on one page with its caption
- charts: Set an axis title further from its labels than a line
- pages: A report's cover draws its own art and logo for its ground
- outputs: Keep the mode switch over a web cover, its title in line
- outputs: Crop a web page's art to its box as the page does
- pages: Draw a figure that almost fits shorter at a page's foot
- pages: Apply [table] split-rows to a table in columns
- outputs: Set a card's and note's title-gap in Word and PowerPoint
- outputs: Let a picture's line in Word grow to the picture
- outputs: Relate each slide layout to its slide master
- outputs: Fade Office art in its own picture, not by alphaModFix
- outputs: Give every slide number room for the deck's widest
- outputs: Make Office table rows as tall as Typst's
- outputs: Give every placed placeholder its geometry for Keynote
- outputs: Leave a body line under a Word cover for Pages
- outputs: Name the cover's body line apart from its rule
- outputs: Make a slide's placeholder as tall as Office's lines
- pages: Set a slide area sized by heading level as a heading
- brand: Keep a raster picture's own pixels in Office's fallback
- blocks: Keep a hard line break a run of its own
- report: Wrap a long byline inside the title block
- docx: Place a header or footer logo clear of the text
- docx: Take a raster logo or art as a picture, not as SVG text
- docx: Set boxes, tables, captions and page tops where Typst does
- pptx: Set a metric's value and label in boxes where Typst sets them
- pptx: Keep an area's word whole where it overruns its box
- examples: Seed the seaborn chart's bootstrap band
- pptx: Crop an SVG picture in itself, not by a crop a reader ignores
- pptx: Keep a kit raster's own pixels when fitting SVGs to boxes
- brand: Name a kit's font file with forward slashes on every system
- layouts: Keep the page's gap between a layout's flow and the rest
- deck: Set a metric's value at the top of its place
- layouts: Give a letter's flow room for a kit's larger gap
- outputs: Write the same bytes on every system
- layouts: Give each first-page layout the later pages it runs with
- report: Check page layouts when used; margin text in every output
- deck: Keep a slide's size in exact points
- docx: Place page areas as anchored text boxes that Pages shows
- docx: Start a flow with no title block at its top
- docx: Keep together in Word what Typst keeps on one page
- docx: End a running line of several lines where Typst ends it
- outputs: Keep inlined drawings and font names from adding markup
- deps: Update the vendored vega to 6.4.0
- outputs: Keep only a still drawing in SVG pages too
- guide: Write an example's stand-in picture beside its script
- pptx: Cut pictures to the slide and in themselves
- outputs: Let HTML pages load nothing from elsewhere
- plugin: Refuse an Office file that unpacks to too much
- problems: Never state a too-small size as the minimum
- diagram: Centre a phone's start, pan without focus, go up quietly
- cli: Draw a kit's specimen into its folder, never the working one
- diagram: Set a page's breadcrumb and note at a caption's size
- diagram: On a slide, make room for the frame's bands over a level
- diagram: Place a tooltip where it covers no link's label
- cli: Say one problem, not one problems, after tabard check
- browser: Type the route callback so vulture sees no unused import
- slideshow: Keep a slide still for a reader who asks for less motion
- diagram: Draw a slide's top level alone, give HTML its frame
- diagram: Keep a tooltip its measured width, never over its node
- browser: Check a saved page given by a relative path
- html: Hide the other mode's logo where a stylesheet shows it
- layouts: Say a report's page needs a flow for a margin's line
- diagram: Let a level without a flow choose its own way
- diagram: Centre a short level down when it starts zoomed in
- diagram: Let a tooltip follow its node when the page scrolls
- drawing: Rename an id in a style sheet's selectors too
- html: Name the families a style sheet sets text in
- errors: Say there is none when no value is allowed
- drawing: Let a drawing fetch nothing from elsewhere
- engine: Draw a Mermaid click that leads to a web address
- engine: Read a Mermaid type size in ex and pt, where the words are
- engine: Key the Mermaid drawing cache by digest, not pack text
- diagram: Lay unlinked nodes out in rows in the order added
- diagram: Centre a box's nodes under its title, and hold the title
- report: Fit a figure taller than its page to the page
- diagram: Keep a page's frame within the window
- diagram: Keep a node's lines apart and name it by its words first
- embed: Let the data table's region scroll, never the table
- charts: Give a live chart's role description its ARIA name
- diagram: Wrap unlinked rows to the width a level has
- html: Follow every brand family with a generic family
- diagram: Carry the host's fonts inside a download

### Security

- security: Record the open advisories and the runtime dependency
- security: Say that SVG pages keep only a still drawing too

[0.5.0]: https://github.com/jcakstins/tabard/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/jcakstins/tabard/releases/tag/v0.4.0
