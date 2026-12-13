<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
  <img src="docs/images/banner-light.png" alt="tabard: your brand on every report, deck, chart and diagram. Below, two slides and two report pages in made-up brands." width="100%">
</picture>
</p>

<p align="center">
<a href="https://github.com/jcakstins/tabard/actions/workflows/ci.yml"><img src="https://github.com/jcakstins/tabard/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
<a href="https://github.com/jcakstins/tabard/releases/latest"><img src="https://img.shields.io/github/v/release/jcakstins/tabard?label=release&color=141922" alt="Latest release"></a>
<img src="https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-141922" alt="Python 3.12, 3.13, 3.14">
<a href="#under-the-hood"><img src="https://img.shields.io/badge/core-Rust-141922" alt="Core in Rust"></a>
<a href="https://jcakstins.github.io/tabard/"><img src="https://img.shields.io/badge/docs-guides-141922" alt="Documentation"></a>
<a href="https://scorecard.dev/viewer/?uri=github.com/jcakstins/tabard"><img src="https://api.scorecard.dev/projects/github.com/jcakstins/tabard/badge" alt="OpenSSF Scorecard"></a>
<img src="https://img.shields.io/badge/licence-MIT-141922" alt="Licence: MIT">
<img src="https://img.shields.io/badge/status-early-C23A2B" alt="Status: early">
</p>

**tabard writes your reports and slide decks in your brand, charts and diagrams included.** Write the
content; the brand does the rest. Like a herald's tabard, one coat of arms on everything.

- **One brand file, every output.** A `tabard.toml` sets colours, fonts and spacing for PDF, PNG, SVG, HTML, PowerPoint
  and Word, light and dark.
- **Nothing to nudge.** No coordinates: a block fits its place, and what doesn't fit is reported.
- **Charts and diagrams in the brand.** Altair, Vega-Lite and matplotlib; diagrams laid out for you, Mermaid accepted.
- **Print-ready pages.** Business cards, badges, certificates and posters at any paper size, with bleed, crop marks and
  many to a sheet ([Documents and print](docs/guides/documents.md)).
- **Vector, real text, a light install.** Rust and Typst inside, no dependency; charts and diagrams are an extra.

## Decks and reports, five built-in themes

One script in each built-in theme (`brand="sunmoth"`; start your own with `tabard brand init my-kit --from sunmoth`;
[gallery](docs/gallery.md)): a slide, a report's one-page summary and its next page, plain for print.

<p>
<img src="docs/images/gallery/tabard-slide-3.png" alt="tabard: a line chart beside its takeaway, under a red rule" width="19%">
<img src="docs/images/gallery/larchmere-slide-3.png" alt="Larchmere: a chart beside its takeaway in a margin column" width="19%">
<img src="docs/images/gallery/altmatt-slide-3.png" alt="Altmatt: a line chart and a black takeaway on a vermilion field" width="19%">
<img src="docs/images/gallery/moraine-slide-3.png" alt="Moraine: a chart beside its takeaway in a grey panel, in mono" width="19%">
<img src="docs/images/gallery/sunmoth-slide-3.png" alt="Sunmoth: an orange line chart beside a heavy takeaway" width="19%"><br>
<img src="docs/images/gallery/tabard-report.png" alt="tabard report summary: the title in an ink band, key results in tiles" width="19%">
<img src="docs/images/gallery/larchmere-report.png" alt="Larchmere report summary: a serif title in a parchment band" width="19%">
<img src="docs/images/gallery/altmatt-report.png" alt="Altmatt report summary: a bold title in a vermilion band, grey tiles" width="19%">
<img src="docs/images/gallery/moraine-report.png" alt="Moraine report summary: a mono title in an ink band, tight tiles" width="19%">
<img src="docs/images/gallery/sunmoth-report.png" alt="Sunmoth report summary: a heavy title in a navy band, rounded tiles" width="19%"><br>
<img src="docs/images/gallery/tabard-report-2.png" alt="tabard report page: an introduction, a blue chart, a pull quote and a table" width="19%">
<img src="docs/images/gallery/larchmere-report-2.png" alt="Larchmere report page: a chart, a pull quote in italics, a ruled table" width="19%">
<img src="docs/images/gallery/altmatt-report-2.png" alt="Altmatt report page: a vermilion chart, a bold pull quote, a table" width="19%">
<img src="docs/images/gallery/moraine-report-2.png" alt="Moraine report page: a teal chart, a mono pull quote, a striped table" width="19%">
<img src="docs/images/gallery/sunmoth-report-2.png" alt="Sunmoth report page: an orange chart, a heavy pull quote, a table" width="19%">
</p>

## A deck and a report in a few lines

```python
import tabard as tb

d = tb.Deck("Opening on Sundays", author="Riverbend Library", date="November 2026")
d.slide("Opening on Sundays", layout="cover", subtitle="A twelve-week pilot")
d.slide(
    "Sunday is when readers are free",
    layout="numbers",
    numbers=tb.metrics(tb.metric("1,840", "survey answers"), tb.metric("62 %", "asked for Sundays")),
)
d.save("pilot.pdf")  # or .html to present from, .png, .svg
d.save("pilot.png")
```

<p>
<img src="docs/images/deck-cover.png" alt="The deck's cover slide: 'Opening on Sundays'" width="49%">
<img src="docs/images/quick-numbers.png" alt="Its second slide: two large numbers under the title" width="49%">
</p>

Add `brand="kits/acme"` (a kit folder) and the same deck wears another coat of arms. A report is the same:

```python
import tabard as tb

fig, ax = tb.chart()  # matplotlib in the brand: the tabard[matplotlib] extra
ax.bar(range(1, 13), [210, 260, 290, 320, 330, 350, 340, 370, 380, 400, 410, 460])
ax.set(xlabel="Sunday", ylabel="visits")

r = tb.Report("Sundays: the first twelve weeks", author="Riverbend Library", date="February 2027", title_block="band")
r.summary(  # page 1, under the title: the point and the numbers
    "We opened on Sundays for twelve weeks to learn who would come, and whether to stay open.",
    tb.metrics(tb.metric("4,120", "Sunday visits"), tb.metric("31 %", "were new members")),
    tb.note("Keep Sundays open, and the children's room with them.", kind="success", title="Our advice"),
)
r.add(  # the report proper; without the break it runs on under the summary
    tb.page_break(),
    "## Visits grew every month",
    "Families came first; students followed once exams began.",
    tb.figure(fig, caption="Visits each Sunday"),
)
r.save("results.pdf")  # white paper, ready to print; or .docx for Word, .html, .png
r.save("results.png")
```

<p>
<img src="docs/images/readme-report-summary.png" alt="The report's first page: the title in a dark band, two numbers and a green note" width="40%">
<img src="docs/images/readme-report.png" alt="Its second page: a heading, a sentence and a bar chart" width="40%">
</p>

Reports are plain by default, for print: white paper, no page art; `plain=False` gives the theme's full look. How a
report opens is the kit's `[page] title` (a cover page in the built-in theme), or `title_block=` for one report:
`"cover"` (a page of its own, to share), `"band"` (the title in a band, the report under it) or `"plain"` (the title
on the paper, as a paper opens). Without a cover the summary runs straight on into the report.

## Install

Not on PyPI yet. Python 3.12+. A release's wheel, from its GitHub page, installed by its path (Linux x86-64 and arm64,
macOS arm64; elsewhere `wheels/tabard-0.4.0.tar.gz`, the sdist, which needs [Rust](https://rustup.rs)):

```bash
gh release download v0.4.0 -R jcakstins/tabard -D wheels
pip install "$(ls wheels/tabard-0.4.0-*$(uname -m).whl)[all]"
```

Or from source (needs Rust): at a release's tag, at `main`, or from a checkout:

```bash
pip install "tabard[all] @ git+https://github.com/jcakstins/tabard@v0.4.0"    # a release's tag
pip install "tabard[all] @ git+https://github.com/jcakstins/tabard"           # main
pip install ".[all]"                                                          # a checkout, from its folder
```

The first build compiles tabard's Rust core and takes 5 to 12 minutes, depending on the machine, and the installer shows
nothing meanwhile (`pip install -v` or `uv pip install -v` shows the compiler's lines): it has not hung. A wheel
installs in seconds.

`tabard` alone makes reports, decks and documents in every format; the extras `charts`, `diagrams`, `mermaid` and
`matplotlib` add what draws charts and diagrams, `check` the browser check (`all` is every extra)
([Getting started](docs/guides/getting-started.md#install)). Mermaid's own files ship inside tabard; the `mermaid`
extra adds only V8.

## For AI agents

One call per block and no sizes to get wrong. A wrong argument raises at once, naming the allowed values; `save()` and
`lint()` return problems naming the slide or page; PNG pages let a model check its own work. An agent starts with
`tabard help` (a recipe per kind of document), `tabard example card` (a script to run in the kit), `tabard preview`
(PNG pages of a PDF, PowerPoint or Word file) and `tabard check` (what overlaps, is cut or fails axe-core in saved HTML, in a browser).
Claude Code:
`/plugin install tabard --marketplace jcakstins/tabard`, then `/tabard:using-tabard`. Any install: copy the folder
`plugin/skills/using-tabard` into `.claude/skills/` (Claude Code) or `.agents/skills/` (other agents) in your project; the
agent then runs `tabard` as installed. More: [AI agents](docs/guides/ai-agents.md).

## Under the hood

The work is done by a core in Rust (`crates/core`, safe code only), which the Python package calls.

- **Typesetting:** [Typst](https://typst.app), compiled in memory with the brand's fonts and no others (no file
  system, network or clock: the same input gives the same bytes), lays out every page and writes the PDF, PNG and SVG.
  The same shaping measures text for PowerPoint, Word, charts and diagrams, so what they place fits once it is set.
- **Markdown:** parsed (pulldown-cmark) into a plain tree; text stays text, never code.
- **Fonts:** read and checked (families, weights, the characters a font cannot draw), and cut to the characters a page
  shows, as WOFF2, for HTML.
- **Pictures:** resvg draws SVG as PNG and turns text into outlines for Office files; a diagram's scenes become an
  animated GIF that stores only what changed; hayro draws any PDF's pages for `tabard preview`.

Altair and Vega-Lite charts and diagram layouts come from their own JavaScript (Vega, ELK, Mermaid), run in V8 by
the extras; matplotlib draws its own figures.

## Guides

[Getting started](docs/guides/getting-started.md) · [Reports](docs/guides/reports.md) · [Pages](docs/guides/pages.md) ·
[Decks and layouts](docs/guides/decks.md) · [Documents and print](docs/guides/documents.md) ·
[Charts](docs/guides/charts.md) · [Diagrams](docs/guides/diagrams.md) · [Office output](docs/guides/office.md) ·
[Brands](docs/guides/brands.md) · [Command line](docs/guides/cli.md) · [Gallery](docs/gallery.md). The same guides as a
website, every sample run and its output shown: [jcakstins.github.io/tabard](https://jcakstins.github.io/tabard/).
Working on tabard: `uv sync && uv run poe setup`, then `uv run poe check` (rules: `CLAUDE.md`, design: `docs/design.md`).

MIT licence; the built-in theme's fonts (Figtree, IBM Plex Mono) are under the SIL Open Font License.
