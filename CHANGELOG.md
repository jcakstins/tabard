# Changelog

All notable changes to this project are documented here, in the [Keep a Changelog](https://keepachangelog.com/) format.
The release workflow writes each release's section from the Conventional Commits since the last one.

## [Unreleased]

### Added

- blocks: the types the block functions return are exported for annotations (`tb.Metrics`, `tb.Note`, `tb.Table`, `tb.Cell`, `tb.Card`, `tb.Columns`, `tb.FigureBlock`, `tb.Image`, `tb.Equation`, `tb.References`, `tb.PageBreak`, `tb.Metric`); build one through its `tb.*` function
- layouts: a slide layout's title, text, metrics and deck areas take `weight`, as a page layout's areas do (default: `[text] heading-weight` in the heading font, else 400), and its `body` area takes `size`, the size of its text items (default: the kit's text size), in PDF, PNG, SVG, HTML and PowerPoint
- deck: `tb.Deck(..., bibliography=, citation_style=)` cites `[@key]` in slide Markdown, `label=` numbers figures, images, tables and equations through the whole deck ("Figure 1.") and `@fig:name` reads "Fig. 1"; `tb.references()` lists the cited works on a slide of its own and a long list runs over onto more slides ("References (1 of 2)"); in PDF, PNG, SVG, HTML and PowerPoint; titles, notes and the footer still refuse a citation, and a deck has no footnotes or section numbers


- report, deck, document: `tb.image(..., markers=[tb.marker(x=0.42, y=0.30, label="1", note="Trachea")])` draws numbered callout circles on an image (`x` and `y` are shares of it, a leader line to an optional `target`), with a legend of labels and notes under the caption, in PDF, PNG, SVG, HTML (a tooltip for each note), Word and PowerPoint; a share outside 0 to 1 is an `InvalidError` naming the marker
- brand: a `[marker]` kit section (`fill`, `text`, `size`, `weight`, `diameter`, `line`, `ring`, `leader`), checked when the kit loads; the built-in theme fills it
- charts: a matplotlib figure with two texts, or a text and a legend, drawn over each other is a problem naming both (`two texts overlap`); tick labels are checked against other texts, not each other, and a line over a text is not checked
- cli: `tabard example two-column-paper` and `tabard example equations`, two short starters (a journal paper in two columns with a wide table; inline, display, matrix, cases and aligned maths), tested with `paper` as scripts that run as printed
- report: footnotes: `text[^1]` and `[^1]: the note` in the same string; at the page foot in PDF, PNG and SVG (in the column), real Word footnotes, and in HTML a list at the end with links back; a note holds paragraphs, maths, citations and references, and a document refuses one, as does a deck
- report: `tb.Report(section_numbers=True)` numbers the headings "1", "1.1" (not the summary or the references) and `@sec:name`, for a heading `{#sec:name}`, reads "Section 2"; an unknown label or `@sec:` without numbering is an `InvalidError`
- report: `tb.Report(columns=2)` sets the content in columns, as a journal paper: the title block and the summary span the page, a figure, image, table or equation fits its column or, with `wide=True`, spans them all (placed at a page's top or foot); PDF, PNG and SVG have real columns, HTML CSS columns on a wide screen and one on a phone, Word sections of columns; `[page] columns` and `[page] gutter` are the kit's defaults, and a `wide` block taller than a page is a problem
- maths: `tb.equation(source, label=)` and `$..$` in a string draw equations from Typst's math syntax in PDF, PNG, SVG, HTML (MathML), Word and PowerPoint (pictures); only maths is read, with a size and nesting cap, and `#` or a name the math library lacks raises `MathError`
- brand: `[citations] form = "style" | "superscript" | "brackets"` sets how the in-text numbers of a numbered citation style (IEEE, Vancouver, AMA, Elsevier) are set: the style's own (default), raised without brackets, or in line; `Brand.citations`; an author-date style ignores it
- citations: `citation_style="vancouver"`, `"vancouver-superscript"` (NLM, Citing Medicine) and `"ama"` (American Medical Association, also `"american-medical-association"`); the two Vancouver styles are tabard's copies of the NLM files, mended so that they print the authors and a year-only date
- citations: `tb.Report(bibliography="refs.bib", citation_style="ieee")` cites `[@key]`, `[@a; @b, p. 4]` from BibTeX or BibLaTeX in `ieee`, `apa`, `chicago-author-date`, `elsevier-harvard`, `elsevier-with-titles` or a `.csl` file (hayagriva), and `tb.references()` lists the cited entries
- report: `label=` on `tb.equation`, `tb.table`, `tb.figure` and `tb.image` numbers the block; `@eq:name`, `@fig:name` and `@tbl:name` in a string read "Eq. (1)", "Fig. 1" and "Table 1"
- brand: a `math` font role in `[fonts]`, STIX Two Math in the built-in theme; a font with no OpenType MATH table is a `BrandError`
- errors: `MathError`, `CitationError` and `InternalError` (a dependency panic caught at the core's edge)
- docs: a "Papers" guide, a `paper` recipe (`tabard help paper`, `tabard example paper`) and `examples/paper.py`
- brand: `Brand.save_logos(folder)` writes each of the kit's logos, in each variant, as a PNG (an SVG drawn in the kit's fonts, a raster copied) and `logo-sheet.png`, one picture of them all, each on the ground it is made for
- cli: `tabard preview` draws a `.potx` or `.dotx` template as the document it makes; the docs name the Docker image it uses and say an Office preview shows the kit's fonts only where they are installed, with the `docker run` that mounts a kit's `fonts/`
- document: `save(..., sheet="a4", copies=10)` sets each page, or with `duplex` each front and back pair, that many times on the sheets, so one business card fills a sheet of ten, a crop mark at every cut
- cli: `tabard brand init K --from THEME` also copies tabard's built-in page layouts (flyer, invoice, social posts, cards, ...) into the kit's layout folder, so a built-in layout is changed by editing a copy
- layouts: an optional `footer` text area (a legal line, a web address) on `flyer`, `social-square`, `social-portrait` and `social-story`; the social pictures are a little shorter to make room
- layouts: Built-in page layouts for a small business: `flyer` (A5), `price-list`, `invoice` (a quote or an invoice, with `invoice-next`), and `social-square`, `social-portrait` and `social-story` (their pixel formats); each reads in every built-in kit and mode, and `tabard help flyer`, `invoice` and `social` give a script each
- layouts: `fit = "contain"` on a layout's `[[art]]` draws a picture whole, at its own shape, centred in its box (its SVG needs a `viewBox`), in every format; `cover`, cutting it to fill the box, stays the default, as a kit's own decorative art covers a large box on purpose
- layouts: `[space.page] band` (and `[space.slide]`), the inset of a layout's filled area, named in the kit and set apart from `pad` (a note, a card): 5 mm and 8 mm in the built-in theme, so a 10 mm strip of small text wants `band = 2`
- docs: a "Bands and panels" section in the pages guide and a `band` recipe (`tabard help band`, and the skill's copy): a band is a rectangle of `[[art]]`, and the logo and text on it read on it
- cli: `tabard help` with no topic also lists the kit's page layouts and what each is for, built from the layout files' own descriptions
- deck: `tb.Deck(..., footer="...")` puts a line at the foot of every slide (bottom left, in the running text's look; a kit sets a default with `[running] footer`); in PowerPoint it is a footer placeholder on the master, each layout and each slide
- office: `save("x.dotx")` and `save("x.potx")` write a Word and a PowerPoint template, the suffix deciding as for every format — the same file as `.docx` and `.pptx` with a template's content type
- formats: `px` as a unit (`format="1080x1920 px"`, a pixel is a point) and the names `social-square` (1080 by 1080), `social-portrait` (1080 by 1350), `social-story` (1080 by 1920) and `social-link` (1200 by 630); a PNG of a document in pixels is saved at 72 ppi, so it has exactly its pixels (`save(ppi=None)` is 144 for any other format)
- problems: `save()` and `lint()` return `tb.Problems`, a list that prints one readable line for each problem (`slide 3: content overflows its area (needs 29 pt, has 23 pt)`), not a row of dataclass reprs
- report: A Markdown pipe table in a string given to `report.add(...)` is a `tb.table` and a ```` ```mermaid ```` fence a Mermaid diagram; the prose around them is unchanged
- blocks: `tb.table(rows, columns=, markdown=True)` reads each cell as inline Markdown (strong, emphasis, code, links), drawn as runs in PDF, PNG, SVG, HTML, Word and PowerPoint
- blocks: `tb.cell(text, tone=, strong=)` sets one table cell apart — `tone` is `accent`, `muted`, `success`, `warning` or `danger`, colours of the brand's `[table]` section, drawn in PDF, PNG, SVG, HTML, Word and PowerPoint
- report: Say when a figure moves whole to the next page and leaves more than `[page] empty` (0.25) of its page empty — the room left and the figure's height, on the page it left; a figure is drawn shorter to stay only while its text keeps the minimum size

### Fixed

- markdown: a numbered list keeps its start number (`7.` gives 7, 8, ...) instead of counting from 1, in PDF, PNG, SVG, HTML (`<ol start="7">`), Word and PowerPoint, in a report, a deck and a document
- report: maths in a figure's, image's or table's caption (`$10^(-4)$`) is set as maths, as in a paragraph, in PDF, PNG, SVG, HTML (MathML), Word (a picture) and PowerPoint (its source, with a problem), instead of printed with its dollar signs; a caption that holds maths tabard cannot draw is a `MathError` where it is given; a caption without maths reads as before
- docs: `tb.equation`, the papers guide and the `paper` recipe say a fraction takes one term each side of `/` (`(sigma_i (0)) / E_i`), and show the two ways a bracket's missing reads (`sigma_i (0) / E_i`, `sigma_i(0) / E_i`)
- report: the "part of a page left empty" problem says how to be rid of it: move the figure later in the text (after the next paragraph), make it shorter, or set the kit's `[page] empty` higher
- charts: a matplotlib axes legend hung outside its plot (`bbox_to_anchor` below it) is cut off by matplotlib's own layout: the problem now says to use `fig.legend(..., loc="outside lower center")`, and `tb.chart` and the charts guide show that and the layout engine's `set(wspace=, hspace=)` as the way to change spacing (`subplots_adjust` is ignored, `tight_layout` swaps the layout)
- charts: the "content cut off at the figure's edge" problem of a matplotlib figure names the text that reaches outside (`y label "Steady start-of-dwell…"`, a title, a legend, a tick label) and the edge, one problem per text, not one number for the figure
- charts: a matplotlib figure holding a lambda or a local function (a secondary axis converting with lambdas) is drawn, not `AttributeError: Can't get local object`; one that cannot be copied at all (a lock, an open file) is an `InvalidError` naming its caption and the cause
- report: a footnote's link back in HTML is `^`, not `↩`, which no font draws and which made every HTML footnote report a missing character
- report: a nested bullet is no longer an empty box in PDF, PNG and SVG: Typst's second marker (‣) is in no kit's text font, so the markers are one list, a bullet, an en dash and a middle dot by depth (Latin-1 glyphs), the same in Word and PowerPoint; a marker is text a list shows, so a kit font without one is a problem like any other missing character; the guide says where emoji meet the fonts
- charts: a map given as an object counts towards the 100,000-row cap by its features, not as one row: a GeoJSON FeatureCollection by its features (a Feature or a bare geometry is one), a TopoJSON topology (`format.type` `topojson`, in an object or in text) by the geometries of the object `format.feature` names (its mesh is one); a topology that lacks the object, or whose format names neither, is an `InvalidError`; the HTML data table lists the values of text data (JSON, CSV, TSV, DSV) and of a map's features (their properties) as it does a list of rows
- charts: rows given as text count towards the 100,000-row cap by the data's format: JSON (the default, also under `format.property`) by its array's length, a CSV, TSV or DSV text by its lines (a lone carriage return ends one too), a named dataset by the format of the data that names it; a one-line JSON text of 150,000 rows is refused, and text that is not JSON where JSON is read is an `InvalidError`
- diagrams: a download (SVG, PNG, CSV) releases its object URL once it has started, so a page that saves many files does not keep them in memory
- maths: `sqrt(x, 3)` and other calls Typst rejects raise `MathError` at the call (with the nth-root hint), not at save; `bar(x)` is refused with the accent to write (`macron(x)`, `overline(x)`) instead of drawing a vertical bar
- report: a heading starting "Appendix" (and every one after it) is left unnumbered under `section_numbers=True`; `@sec:` on one is an `InvalidError`; "Section @sec:x" is refused (it printed "Section Section 2")
- report: in two columns the first page no longer leaves its right column empty under a table that fits a column: the table splits across the columns
- report: the date is on its own line after an author block (PDF, Word and HTML); in Word each author line is a line of its own
- report: a table's caption stands over the table in PDF, PNG, SVG, HTML and Word and stays with the first rows when it splits; a figure's stays under it
- deck: a figure that fills its room is told the room the footer leaves, so it no longer overflows a slide by 7 pt
- charts: a matplotlib figure whose text runs out of its edge (a panel title cut off) is a `CUT_OFF` problem; `tb.chart()` is annotated as returning the figure and its axes, with a panels example in the docs
- citations: a page number with a leading zero (`pages = {013002}`) and a BibLaTeX `eid` are kept as the article number; a proceedings' or book's title keeps its own case ("Conf. on", not "Conf. On")
- errors: the message for a name with nothing to choose from read "is not one: there is none"; it now says "matches nothing: there is no label to choose from"
- docx: an inline equation picture is cut to its ink, so a tall or deep one no longer stretches its line (the Word report band failed `office-render`)
- document: `save()` and `lint()` report an image in a page's area whose text is below the minimum as a problem naming its page and area, not a `KeyError`
- markdown: `$10^5$`, `$3 times 10^4$` and `$2x$` are maths; a price (`costs $5 and $10`, `US$5 or US$6`) stays text
- deck: a citation or cross-reference in a slide's title, the deck's title, its footer or a document's title is an `InvalidError`, as in a slide's text
- report: a wide equation keeps the headings that end the text before it; an equation too wide for the page says `equation wider than the text`, not `its column`
- html: `save()` of a report, deck or document as `.html` names the characters the page's fonts lack (`≈`), as `tabard check` does
- citations: BibTeX ``quoted'' is set with curly quotes
- tables: a negative number shows a minus sign (U+2212), not a hyphen, in every output; the CSV download keeps the hyphen
- deck: a slide with a footer keeps the kit's `logo-clear` between its content and the footer, so a cover's or end slide's subtitle no longer touches it
- maths: a `MathError` for LaTeX (`\frac{a}{b}`) says Typst math is the syntax and what to write (`frac(a, b)`); `\cdot` and `\pi`, which Typst read as other names, are refused too; the error names the equation's label, or the text around maths in a string

- refs: a cross-reference (`@eq:`, `@fig:`, `@tbl:`) or a citation in a figure's or table's caption is resolved, in PDF, HTML and Word, and counts as a citation
- citations: LaTeX in a BibTeX field (`M$_{23}$C$_6$`, `No.\ 43`, `\&`, `\emph{}`) is set as text with its scripts; a thesis keeps its `school`; `381--382, 385--390` keeps its comma; a journal's title keeps its case in APA; no reference has a double space
- citations: in `ieee`, consecutive numbers are a range, `[1]–[4]`
- markdown: a `$` before a digit is text, as the guide says (`$5.50`, `US$ 5`), whatever follows
- report: a display equation wider than its column is a Problem naming its page and the width it needs; in HTML it scrolls in its own box, which a keyboard reaches
- deck: a display equation on a slide is set at the slide's `[slide] equation-size` (the heading size in the built-in theme; `"body"` for the old size)
- layouts: a Markdown heading in a page-layout text area is sized from the area's text size
- report: a range of numbers (`550–650`) is not broken after its dash in a title or a paragraph in PDF, PNG and SVG
- docx: an inline equation's picture keeps its whole ink: its subscripts, accents and brackets are no longer cut off
- cli: `tabard preview` stops a reader that has not finished in 60 seconds (`preview.DEADLINE`, `deadline=`; Quick Look hung for minutes on a `.potx`) and says what to install; its PNGs are named from the whole file name (`deck.potx-1.png`), so a `.potx` and a `.dotx` of one stem keep each their own
- deck: a `.potx` of a kit that has logos and places none (`[page] logo`) returns a problem saying its master has no logo; a deck draws a logo only where the kit places one, in PDF as in PowerPoint
- cli: `tabard help` lists `brand.save_logos` and a `signature` recipe (the email-signature script, one place, the brands guide points to it), and the skill names every recipe; `tabard help` starts with the skill's start page, a test says so
- deps: the `all` extra includes `check`, so `tabard[all]` runs `tabard check` (the browser is still `playwright install`)
- docs: the flyer recipe's larger paper is `format="a4"`, not `paper=`; a test checks every keyword a recipe shows in a comment or in backticks against what tabard takes
- docs: `copies` of a card sheet follow each other: set it to the places on a sheet (ten on A4) for a sheet per card; install the kit's fonts to open a template (office guide and recipe)
- docs: an email signature from `Brand.color()` and the logos `save_logos` writes (the brands guide), install from `main` or a checkout with the first build's 5 to 12 silent minutes (README, getting started, the skill's setup page), and that `playwright install` prunes the machine's shared browser cache (checking guide)
- docs: say how a page draws another of the kit's logos than the first (copy the layout with `tabard brand init --from`, set `logo = "mark"` in its logo area) and that `brand init --from` takes a theme's page layouts too
- layouts: A text area of a page layout set in the heading font keeps its lines as close as a heading's (`[text] heading-line-spacing`), not a paragraph's: a two-line social headline no longer looks double-spaced
- docs: say that a `.potx` saved from a deck with slides keeps them and that a deck with none gives the blank template (the office guide and recipe)
- brand: `brand check` names a logo or icon SVG whose text, set in the kit's font at its own size and `x`, runs past the `viewBox` (`logos.mark.on-light 'logos/mark.svg': its text 'Harbour' runs past the viewBox ...`): the page clips it there
- cli: `tabard example` writes a script for `flyer`, `invoice` and `social`, the topics `tabard help` lists; `band`, `office` and `print`, which have none, say so and where to read instead
- deck: A footer is laid out in the width the slide number and the logo leave at the foot and wraps in it, so a long notice no longer runs over the number; `lint()` and `save()` report a footer that still runs into the number, the logo or a slide's content (a cover's subtitle), or off the slide, naming the slide
- layouts: A logo area on a band (a rectangle of art, or a filled area drawn before it) is drawn in the variant the band's colour needs, not the page's; in PDF, PNG, SVG, Word and PowerPoint
- layouts: A page layout's text is checked for contrast on the rectangle of art that holds its whole box, at its opacity over the page's background, not on the page's background alone: light text on a dark band over a light page loads, and light text on a light band fails naming the band
- docs: Say how to get the agent skill with any install (copy `plugin/skills/using-tabard` into `.claude/skills/` or `.agents/skills/`) and that a source build takes about five minutes; the skill runs an installed `tabard` as it is and no longer assumes uv or says tabard is not on PyPI
- brand: `brand check` names a logo or icon SVG whose text is set in a family the kit does not have (`logos.main.on-light 'logos/full.svg': its text is set in 'Saira Condensed', a family the kit does not have`); text in a kit font draws as it does in the page
- fonts: Name a condensed cut by its own family — Typst trims a style word from a family, so `Barlow Condensed` and `Barlow` were one family and a heading set in the condensed files came out in whichever file the weight picked; a face of another width than normal is now the family its name table gives (`Barlow Condensed`)
- pptx: Put the kit's logo on the slide master once, not on each layout, so a layout added in PowerPoint has it; a layout that places it elsewhere or over art keeps its own and hides the master's
- brand: A report's title band and cover are the brand's `primary`, with `on-primary` text, as the brand-kit guide says `primary` fills — they were the derived ink (near black) unless a kit set `[cover] background`; a kit whose `primary` is its paper's colour is refused, naming `cover.background`
- blocks: Align a table column of amounts right — a currency sign before or after (`£1,608.00`, `-€3.50`, `55 €`) and a `k` or `m` (`$12k`) count as part of a number; the table guide shows a totals row of `tb.cell(..., strong=True)`
- formats: Convert a size in inches exactly — a layout box ending at the edge of a paper of 8.6 in (218.44 mm) was refused as running off it, a float's last digit short
- png: Draw PNG pages from the PDF with hayro, the reader `tabard preview` uses, not Typst's own renderer — a PNG shows what the PDF shows; a page may be a pixel larger or smaller
- charts: Draw a chart whose marks are placed in pixels (a `y` with `scale: null`, a table drawn as a chart) whole in a shorter place — its rows below the height tabard fitted it to were cut, without a problem; it now scales whole, its text below the minimum a problem
- charts: Set only the character a font lacks in another font — a text holding "◆" in Figtree (the brand's body font lacks it, the mono has it) came out wholly in the mono in PDF, PNG and SVG; a chart's or a diagram's text is now cut into runs by the brand font that has each character. Only Mermaid's text is still set whole, and says so (`a drawing's text set whole in another font`)
- mermaid: Keep a word wider than a flowchart's node whole on a line of its own ("recommendation", not "recommendati" / "on"); the node grows to hold it. A Chinese or Japanese label still breaks between its characters
- browser: Report a sequence's lifeline through a message's label in `tabard check` — a `<line>` its style sheet fills was taken for a shape and never checked
- mermaid: Set a sequence's message label on a patch of the ground, as a link's label — a lifeline it crosses ran through its letters
- report: Split a table that would move whole to the next page and leave more than `[page] empty` of its page empty — a table a third of a page tall moved whole, with its heading, and left that third empty; it now splits there, `[table] split-rows` rows at least on each page. The room a figure leaves is measured above its heading too
- report: Break a link in a table cell after its slashes and hyphens — a column was as wide as its longest link, so a table of sources ran off the page, its last column cut ("table wider than its place")
- docs: Run a release's wheel through uv by naming it as tabard's (`--with "tabard[all] @ file://…"`): uv 0.13 skips an absolute wheel path with extras without a word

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

[0.4.0]: https://github.com/jcakstins/tabard/releases/tag/v0.4.0
