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
<a href="https://www.bestpractices.dev/projects/18616"><img src="https://www.bestpractices.dev/projects/18616/badge" alt="OpenSSF Best Practices"></a>
<img src="https://img.shields.io/badge/licence-MIT-141922" alt="Licence: MIT">
<img src="https://img.shields.io/badge/status-early-C23A2B" alt="Status: early">
</p>

**Tabard turns a short Python script into finished, on-brand documents**: reports, slide decks, papers, letters and invoices, in PDF, HTML, Word and PowerPoint. You write the text in Markdown and add charts and diagrams; a brand kit sets the look, and the same script produces every format. Like a herald's tabard, one coat of arms on everything.

<p align="center">
<img src="docs/images/desk-return.gif" alt="An animated sequence diagram: a reader hands a book in at the desk, the desk scans it, the catalogue answers with a shelf mark, and the book goes to its shelf, one message at a time with a note under each" width="100%">
</p>

That is a Mermaid sequence diagram told in scenes: one short script saves the GIF above and a web page with a player (play, step, scene counter). [See the script](docs/guides/showcase.md#an-animated-sequence-diagram).

- **One brand file, every output.** A `tabard.toml` sets colours, fonts and spacing for PDF, PNG, SVG, HTML, PowerPoint and Word, light and dark.
- **Nothing to nudge.** No coordinates: a block fits its place, and what doesn't fit is reported by `save()`.
- **Charts and diagrams in the brand.** Altair, Vega-Lite and matplotlib; diagrams laid out for you, Mermaid accepted.
- **Vector, real text, a light install.** Rust and Typst inside, no dependency; charts and diagrams are an extra.

## What you can build

Decks (with quote and timeline slides), reports, papers, letters, invoices, certificates, flyers, social posts, business cards, price lists and print pages, each from a layout that ships with tabard (`src/tabard/layouts`, a recipe per kind in `tabard help`), and Word and PowerPoint files from the same script. One journal's page is built in, an IEEE Transactions article ([`examples/showcase/journal-paper.py`](examples/showcase/journal-paper.py)).

## Why not LaTeX?

Typst does the typesetting; tabard adds brand, charts, diagrams, checks, Office and HTML. Each tabard cell links to a script that runs; each other cell is checked against the maker's own documentation, quoted with its link in [the comparison](docs/comparison.md). ✅ supported, ⚠️ partly, ❌ not.

| | tabard | Typst | LaTeX | Word |
|---|---|---|---|---|
| Journal templates | ⚠️ ([IEEE Transactions](examples/showcase/journal-paper.py)) | ✅ | ✅ | ✅ |
| One source for PDF, HTML, Word, PowerPoint | ✅ ([paper](examples/showcase/research-paper.py), [office](examples/showcase/office.py)) | ⚠️ | ⚠️ | ⚠️ |
| Animated diagram GIFs | ✅ ([diagram](examples/showcase/animated-sequence.py)) | ⚠️ | ⚠️ | ⚠️ |
| Charts from Python | ✅ ([paper](examples/showcase/research-paper.py)) | ⚠️ | ⚠️ | ⚠️ |
| Equations in Word | ⚠️ ([paper](examples/showcase/research-paper.py)) | ❌ | ⚠️ | ✅ |
| Citations from BibTeX | ✅ ([paper](examples/showcase/research-paper.py)) | ⚠️ | ✅ | ⚠️ |
| Runs without a LaTeX install | ✅ ([install](#install)) | ✅ | ❌ | ✅ |

What each ⚠️ means:

- **Journal templates:** tabard has one, the page of an IEEE Transactions article; Typst, LaTeX and Word have templates for many journals.
- **One source:** Typst writes PDF, PNG, SVG and an experimental HTML, no Word; LaTeX needs tex4ht and pandoc for HTML and Word; Word saves PDF, and its HTML export is not checked here.
- **Animated diagrams:** Typst steps reveals through slide packages and LaTeX through animate and beamer; PowerPoint animates objects and saves a GIF; none lays out a diagram from code.
- **Charts:** Typst, LaTeX and Word draw charts in their own packages or by hand, not from Python data code.
- **Equations in Word:** tabard writes each as a picture with its source as the alt text, not an editable Word equation; LaTeX's route is pandoc.
- **Citations:** Typst reads BibLaTeX and Hayagriva files, not BibTeX as such; Word keeps its own source list and the page does not mention BibTeX.

Two limits, said up front: tabard does not read LaTeX maths syntax (equations are Typst's), and it has one journal's page, not a library of them. A journal that takes only a `.tex` file in its own class needs LaTeX, and tabard writes no `.tex` today; a basic export to the standard `article` class plus a `.bib` file, to move into that class, is a direction, not a promise. Office files keep figures as pictures, Word lays the pages out itself, and fonts are named, not embedded ([Office output](docs/guides/office.md)).

### Why tabard over LaTeX and plain Typst

| What the makers' own pages say | What tabard does |
|---|---|
| LaTeX: a large document can outrun a hosted compiler's time limit | runs on your machine: no hosted limit |
| LaTeX: packages clash over options (the TeX FAQ's "option clash") | no packages to combine: a brand is one `tabard.toml`, a document is Python calls |
| LaTeX: load order matters (hyperref "comes last of your loaded packages") | no load order to get wrong |
| LaTeX: a full install is 7+ GB | `pip install tabard`; Typst is inside, no dependency |
| Typst: "features that Typst does not (yet) support", such as a mature plotting ecosystem | charts (Altair, Vega-Lite, matplotlib) and diagrams in the brand are built in |
| Typst: HTML export is experimental; PDF, PNG, SVG and HTML only | HTML pages, Word and PowerPoint from one script |

Sources for every row: [the comparison](docs/comparison.md#why-tabard-over-latex-and-plain-typst).

### Built for developers and AI agents

A document is a short Python script with typed calls: a wrong argument raises at once and names the allowed values, and `save()` returns what does not fit. One brand kit (`tabard.toml`: colours, fonts, spacing, logos) gives the same look to decks, reports, papers, letters, invoices, certificates, flyers, social posts and the Word and PowerPoint files ([Brand kits](docs/design.md#brand-kits-one-theme-file-styles-everything)). For agents, see [For AI agents](#for-ai-agents).

## A research paper

Equations (display, aligned, cases, a matrix), numbered references to them, an annotated matplotlib figure, an Altair chart, a table, citations and the reference list from a BibLaTeX file, as a PDF, a web page and a Word file ([`examples/showcase/research-paper.py`](examples/showcase/research-paper.py); the authors, data and references are made up).

<p>
<img src="docs/images/paper-1.png" alt="A two-column paper page: title, abstract, numbered equations including cases and a matrix, two figures with captions, a table and three references" width="55%">
</p>

[The script](docs/guides/showcase.md#a-research-paper) and [Papers](docs/guides/papers.md) (citation styles, footnotes, columns, what each output keeps).

## Word and PowerPoint, from the same brand

A report and a deck saved as `.docx` and `.pptx`, and as templates (`.dotx`, `.potx`) for Office's "New from template": the brand is the file's theme, its styles and slide layouts, and the text stays editable ([`examples/showcase/office.py`](examples/showcase/office.py)).

<p>
<img src="docs/images/office-report.png" alt="The report's first page: the title in a band, a heading, a sentence and a metric tile showing 97 %" width="30%">
<img src="docs/images/office-slide.png" alt="The deck's cover slide, 'Quarterly update'" width="45%">
</p>

Limits: figures are pictures, not editable charts; Word and PowerPoint set the lines and pages themselves; fonts are named, not embedded, so hand out the kit's font files ([what is kept and lost](docs/guides/office.md)). [The script](docs/guides/showcase.md#word-and-powerpoint).

## Five themes, and print pages

One script in each built-in theme ([gallery](docs/gallery.md); [start your own kit from one](docs/guides/brands.md)):

<p>
<img src="docs/images/gallery/tabard-slide-3.png" alt="tabard: a line chart beside its takeaway, under a red rule" width="19%">
<img src="docs/images/gallery/larchmere-slide-3.png" alt="Larchmere: a chart beside its takeaway in a margin column" width="19%">
<img src="docs/images/gallery/altmatt-slide-3.png" alt="Altmatt: a line chart and a black takeaway on a vermilion field" width="19%">
<img src="docs/images/gallery/moraine-slide-3.png" alt="Moraine: a chart beside its takeaway in a grey panel, in mono" width="19%">
<img src="docs/images/gallery/sunmoth-slide-3.png" alt="Sunmoth: an orange line chart beside a heavy takeaway" width="19%">
</p>

Print pages too: business cards, badges and certificates, with bleed, crop marks and many to a sheet ([`examples/showcase/print-pages.py`](examples/showcase/print-pages.py), [Documents and print](docs/guides/documents.md)).

<p>
<img src="docs/images/print-card.png" alt="A business card, front: a name, a role, a short red rule and contact lines" width="30%">
<img src="docs/images/print-badge.png" alt="An event badge: the event in a band, a name, a role, an organisation and a ticket band" width="20%">
<img src="docs/images/print-certificate.png" alt="A landscape certificate of thanks with the recipient, the reason and a signature line" width="40%">
</p>

## Install

```bash
pip install tabard
```

Python 3.12+, with wheels for Linux, macOS and Windows. [Getting started](docs/guides/getting-started.md#install) has the extras (charts, diagrams, Mermaid, matplotlib, the browser check) and how to build from source.

## For AI agents

One call per block and no sizes to get wrong. A wrong argument raises at once, naming the allowed values; `save()` and `lint()` return problems naming the slide or page; PNG pages let a model check its own work. An agent starts with `tabard help` (a recipe per kind of document), `tabard example`, `tabard preview` and `tabard check`. A Claude Code plugin and a skill for other agents ship in the repository: [AI agents](docs/guides/ai-agents.md) has the install steps.

## Under the hood

A core in Rust (`crates/core`, safe code only) that the Python package calls: [Typst](https://typst.app) typesets every page in memory with the brand's fonts and no others (no file system, network or clock: the same input gives the same bytes); Markdown is parsed into a plain tree; fonts are checked and cut for HTML; resvg draws SVG as PNG and a diagram's scenes as an animated GIF. Altair, Vega-Lite and diagram layouts come from their own JavaScript (Vega, ELK, Mermaid), run in V8 by the extras; matplotlib draws its own figures.

## Guides and examples

The examples to run, copy and adapt are in [`examples/`](examples) and [`examples/showcase/`](examples/showcase), and [Showcase scripts](docs/guides/showcase.md) shows them in full.

[Getting started](docs/guides/getting-started.md) · [Reports](docs/guides/reports.md) · [Pages](docs/guides/pages.md) · [Decks and layouts](docs/guides/decks.md) · [Documents and print](docs/guides/documents.md) · [Charts](docs/guides/charts.md) · [Diagrams](docs/guides/diagrams.md) · [Office output](docs/guides/office.md) · [Brands](docs/guides/brands.md) · [Showcase scripts](docs/guides/showcase.md) · [Command line](docs/guides/cli.md) · [Gallery](docs/gallery.md). The same guides as a website, every sample run and its output shown: [jcakstins.github.io/tabard](https://jcakstins.github.io/tabard/). Working on tabard: `uv sync && uv run poe setup`, then `uv run poe check` (rules: `CLAUDE.md`, design: `docs/design.md`).

MIT licence; the built-in theme's fonts (Figtree, IBM Plex Mono) are under the SIL Open Font License. 