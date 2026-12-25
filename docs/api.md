# API reference

The public interface of tabard: every name of `import tabard as tb` (its `__all__`), with its arguments, what it
returns and what it raises. This page is the summary; each name's full argument list, from its docstring, is under
[Documents](reference/documents.md), [Blocks](reference/blocks.md),
[Charts and diagrams](reference/drawings.md), [Brands and paper](reference/brand.md) and
[Problems and errors](reference/errors.md). The [guides](guides/getting-started.md) show how the pieces fit.

`tb.__version__` is the installed version, a string (`importlib.metadata`).

## Conventions

- **Input:** text is Markdown unless a row says otherwise; sizes are points, spaces millimetres. A path is a `str` or
  a `pathlib.Path`.
- **`brand=`:** a `Brand`, a kit folder, or an installed kit's name. Without one: `TABARD_BRAND`, else the nearest
  `tabard.toml` from the working directory up, else the built-in `tabard` theme.
- **`save(path, *more)`:** the format is the path's suffix: `.pdf`, `.png`, `.svg` and `.html` for every document, and
  `.docx` or `.dotx` for a `Report`, `.pptx` or `.potx` for a `Deck` and a `Document` ([Office output](guides/office.md)).
  Every path is checked before any file is written.
- **Output:** `save` and `lint` return `Problems`: what is wrong with the layout, empty when nothing is. The files are
  written either way.
- **Errors:** a mistake of the caller raises a subclass of `TabardError`, which also inherits the builtin it
  resembles (`ValueError`), so `except TabardError` catches all of them. A wrong argument *type* is a plain `TypeError`.

```python
import tabard as tb

r = tb.Report("Q3 reliability review", subtitle="What held and what broke", date="October 2026")
r.summary("Sync met its objective in **every** month.", tb.metrics(tb.metric("99.96 %", "uptime")))
r.add("## Introduction", "This review covers July to September.")
assert r.lint() == []
problems = r.save("review.pdf")  # a Problems list, empty here
```

## Documents

### `Report`

`Report(title, *, subtitle=None, author=None, date=None, brand=None, plain=True, title_block=None, layout=None,
format=None, columns=None, bibliography=None, citation_style=None, section_numbers=False)`: pages that flow, in a
brand's look. `title_block` is `"plain"`, `"band"` or `"cover"`; `format` is a name of `FORMATS` or a size such as
`"6x9 in"`; `bibliography` is a BibTeX or BibLaTeX file, `citation_style` a bundled CSL name (`ieee` by default; `vancouver` and
`ama` among the numbered medical ones) or a `.csl` path.

| Member | Takes | Returns | Raises |
|---|---|---|---|
| `Report.add(*items)` | a Markdown string, a block, a `Figure`, a chart | `None` | `TypeError` for another item; `MarkdownError` for a Markdown image or a broken footnote |
| `Report.summary(*items)` | as `add`: the one-page summary, shown first whenever it is called | `None` | as `add` |
| `Report.place(**areas)` | a page layout's areas by name: Markdown, or `image(...)` | `None` | `InvalidError` for an area the layout lacks; `TypeError`, `MarkdownError` |
| `Report.lint(*, mode="light")` | `mode`: `"light"` or `"dark"` | `Problems`: the brand's `Brand.lint` for that mode, then the layout's | `InvalidError`: bad `mode`, a link to a missing heading, an area not placed |
| `Report.save(path, *more, mode=None, ppi=None, bleed=0, marks=False, sheet=None, show_safe=False, fonts="embedded")` | paths; `ppi` for `.png`; `bleed`, `marks`, `sheet` for print; `fonts` is `"embedded"` or `"host"` | `Problems` | `InvalidError`: an unknown suffix, bad `mode`, `ppi` not above 0, `bleed` below 0, a print option on a format without print |

The constructor raises `InvalidError` (a blank part, a bad `columns`, `title_block` or `format`), `CitationError` (a
bad bibliography or style), `BrandError` (the brand fails its checks) and `TypeError` (a part is not text).

### `Deck`

`Deck(title, *, author=None, date=None, footer=None, brand=None, format="16:9", bibliography=None, citation_style=None)`: slides, one page each; `bibliography` and `citation_style` are as `Report` takes them, so a slide cites `[@key]`, numbers a labelled figure, image, table or equation, and lists what it cites with `references()`, which fills a slide of its own and runs over onto more when it is long.

| Member | Takes | Returns | Raises |
|---|---|---|---|
| `Deck.slide(title, *items, layout=None, notes=None, **areas)` | a title written as the slide's point; items for the body; a brand layout and its areas by keyword; speaker `notes` | `None` | `InvalidError`: no such layout or area, a missing area, a blank text, a page break, a citation or reference in a title or in notes, a footnote, `references()` beside other items; `TypeError`; `MarkdownError` |
| `Deck.lint(*, mode="light")` | as `Report.lint` | `Problems`, each naming its slide | `InvalidError`, and as `Report.lint`: a label used twice, a reference to no label, `references()` with nothing cited; `CitationError` |
| `Deck.save(path, *more, mode=None, ppi=None, fonts="embedded")` | as `Report.save`, without print options | `Problems` | `InvalidError`, and a `.pptx` slide outside PowerPoint's 1 to 56 in; `CitationError` |

```python
import tabard as tb

d = tb.Deck("Q3 platform review", author="Platform team", date="October 2026")
d.slide("Q3 platform review", layout="cover", subtitle="What we shipped and what is next")
d.slide(
    "Error budget is back in the green",
    tb.metrics(tb.metric("99.95 %", "availability"), tb.metric("-62 %", "pages")),
    "Most of the gain came from the **retry fix**.",
    notes="Thank the storage team.",
)
assert d.lint() == []
d.save("review.pdf")
```

### `Document`

`Document(title, *, author=None, date=None, brand=None, plain=False, format=None)`: pages of their own, with no flow
(cards, badges, posters), each a page layout of the brand.

| Member | Takes | Returns | Raises |
|---|---|---|---|
| `Document.page(*, layout, **areas)` | a page layout without a flow, its areas by name: Markdown or `image(...)` | `None` | `InvalidError`: no such layout, a layout with a flow, a missing area, a blank text; `TypeError`; `BrandError`: the layout runs off the paper; `MarkdownError` |
| `Document.lint(*, mode="light")` | as `Report.lint` | `Problems`, each naming its page and area | `InvalidError`: no pages, bad `mode` |
| `Document.save(path, *more, mode=None, ppi=None, bleed=0, marks=False, sheet=None, duplex=False, copies=1, show_safe=False, fonts="embedded")` | as `Report.save`; `duplex` and `copies` need a `sheet` | `Problems` | `InvalidError`: as `Report.save`, an odd page count for `duplex`, `copies` below 1 |

```python
import tabard as tb

cards = tb.Document("Business cards", format="business-card")
cards.page(layout="card-front", name="Ana Berg", role="Harbour Master", contact="ana@fernhill.example")
cards.page(layout="card-back")
cards.save("cards.pdf", bleed=3, marks=True)
```

## Blocks

What a document takes besides Markdown strings. Each function returns a block to pass to `add`, `summary` or `slide`.

| Function | Takes | Returns | Raises |
|---|---|---|---|
| `metric(value, label, change=None)` | the number, what it counts, an optional change; shown as written | a metric | `InvalidError`: any part blank |
| `metrics(*items)` | `metric(...)` items | a row of metrics | `InvalidError`: no metrics; `TypeError`: an item is not a metric |
| `note(text, kind="info", title=None)` | Markdown; `kind` is `info`, `success`, `warning` or `danger` | a note | `InvalidError`: bad `kind`, blank `text` or `title` |
| `table(rows, *, columns=None, caption=None, markdown=False, label=None, wide=False)` | a list of dicts, a list of lists with `columns`, or a pandas DataFrame; `label` is `tbl:name` | a table | `InvalidError`: no rows, mixed shapes, `columns` missing or wrong, a bad `label` |
| `cell(text, *, tone=None, strong=False)` | a table cell; `tone` is `accent`, `muted`, `success`, `warning` or `danger` | a cell | `InvalidError`: bad `tone` |
| `card(title, text)` | a titled box of Markdown | a card | `InvalidError`: blank part |
| `columns(*items)` | blocks, Markdown strings, figures or charts, side by side in equal columns | a columns block | `TypeError` |
| `figure(source, *, caption=None, label=None, wide=False, place="here")` | a chart, a `Diagram`, or any object with `draw`; `label` is `fig:name`; `place` is `here` (in the text), or a float: `top`, `bottom` or `auto` (the nearer edge) | a figure block | `TypeError`: `source` cannot draw itself; `InvalidError`: a chart reading a URL, a bad `label`, a `place` that is none of the four |
| `image(path, *, alt, caption=None, label=None, wide=False, markers=())` | a PNG, JPEG or SVG file; `alt` is required; an SVG's text is set in the brand's fonts, and text in another family is a `lint()` problem; `markers` are `marker(...)` callouts, drawn on it in the kit's `[marker]` look with a legend of their labels and notes under the caption (an image area of a slide or a page shows them without a legend); circles that would overlap are drawn smaller, down to the brand's `minimum` type size, and markers that still touch are a problem naming them in `lint()` and `save()` | an image block | `InvalidError`: no such file, another kind of file, blank `alt`, a bad `label`, two markers with one label; `TypeError`: an item of `markers` is not a marker |
| `marker(*, x, y, label, note, target=None)` | `x`, `y`: shares of the image's width and height, 0 to 1 from the left and top; `label`: up to three characters shown in the circle; `note`: the legend's text and, in an HTML page, the tooltip; `target`: an `(x, y)` the circle is joined to by a leader line (the kit's `[marker] leader`) | a marker, for `image(markers=...)` | `InvalidError`: a share outside 0 to 1 (naming the marker by its label), a blank or longer `label`, a blank `note`; `TypeError`: a share that is not a number, a `target` that is not a pair |
| `equation(source, *, label=None, wide=False)` | Typst math syntax; `label` is `eq:name` | an equation | `MathError`: not maths tabard draws, or too large; `InvalidError`: a bad `label` |
| `references(*, heading="References")` | the heading of the bibliography of what the report cites; its look (size, number colour, hanging indent of an author-date entry) is the kit's `[references]`; a numbered list's numbers sit in a column as wide as its widest | a bibliography | `InvalidError`: blank `heading` |
| `page_break()` | nothing | a page break | none |

The types these functions return are exported for annotations, such as `def summary_row() -> tb.Metrics`: `Metric`,
`Metrics`, `Note`, `Table`, `Cell`, `Card`, `Columns`, `FigureBlock` (what `figure` returns), `Image`, `Equation`,
`References`, `PageBreak` and `Marker` (what `marker` returns). Make a block through its function above, never by calling the type.

Read-only members beyond the arguments of the functions: `Table.numeric` (whether each column holds numbers, so it aligns
right), `Cell.runs` (a Markdown cell's styled runs, `None` for plain text), `Columns.shares` (each column's share of the
width, `None` for equal), `Equation.number` (which equation it is, once a report numbers them) and `Equation.tag` (the
`(1)` beside it, `None` without a number).

```python
import tabard as tb

keep = tb.card("Keep", "Lowest cost; the **queue limit** stays.")
tb.columns(keep, tb.card("Replace", "Two sprints."))
tb.table([{"Route": "Harbour", "Late": tb.cell("3", tone="danger", strong=True)}], caption="Late sailings")
```

## Charts and diagrams

| Name | Takes | Returns | Raises |
|---|---|---|---|
| `chart(brand=None)` | a brand | `(matplotlib.figure.Figure, Axes)` in the brand's `[chart]` style | `ExtraError`: matplotlib missing (`tabard[matplotlib]`); `BrandError` |
| `embed(figure, *, width, brand=None, theme=None, view="fit", nonce=None, fonts="embedded", mode="light")` | a `Figure`; `width` in points; `view` is `"fit"` or `"readable"`; `mode` is `"light"`, `"dark"` or `"auto"` | an `Embed` | `InvalidError`: bad `width`, `view`, `fonts`, `mode`, `theme` or `nonce`; `BrandError` |

An Altair chart or a Vega-Lite spec (a dict) needs no function: pass it to `figure`, `add` or `slide`.

### `Diagram`

`Diagram(title=None, *, flow=None, note=None)`: nodes, boxes and links, laid out in the brand. `flow` is `"right"` or
`"down"`. Raises `InvalidError` for another `flow` or a blank `title` or `note`.

| Member | Takes | Returns | Raises |
|---|---|---|---|
| `Diagram.add(label, *, detail=None, icon=None, highlight=False, tooltip=None, inside=None)` | `icon` is a Lucide icon name or the kit's own; `inside` is a `Diagram` shown when the node is opened | the node, to `link` | `TypeError`: `inside` is not a `Diagram`; `InvalidError`: a blank part, `inside` holds this diagram, a Mermaid diagram |
| `Diagram.link(source, target, label=None, *, dashed=False, highlight=False, arrow=True, tooltip=None)` | two nodes of this diagram | `None` | `TypeError`: not a node; `InvalidError`: a node of another diagram, a blank `label`, a Mermaid diagram |
| `Diagram.box(label)` | a context manager: nodes added inside are grouped; boxes nest | `None` | `InvalidError`: blank `label`, an empty box |
| `Diagram.scene(note)` | a context manager: what is added inside appears at this step | `None` | `InvalidError`: blank `note`, a nested or empty scene |
| `Diagram.from_mermaid(source, *, title=None, note=None, inside=None, tooltips=None)` | Mermaid source (any kind); `inside` and `tooltips` by node id | a `Diagram`; experimental | `InvalidError`: Mermaid cannot draw the source; `ExtraError`: `tabard[mermaid]` missing |
| `Diagram.draw(brand, mode, medium, width_pt, height_pt=None)` | the `Figure` protocol: the brand, `mode` (`light`, `dark`), `medium` (`page`, `slide`), a width | a `Drawing` | `InvalidError`: no nodes, too many to lay out, a bad `mode` or `medium` |
| `Diagram.save(path, *, mode="light", medium="page", brand=None)` | an `.svg` (the whole diagram) or `.gif` (its scenes) path | `Problems` | `InvalidError`: another suffix; `BrandError` |

```python
import tabard as tb

g = tb.Diagram("How a library book comes back", flow="right")
drop = g.add("Return box", icon="inbox")
with g.box("Back room"):
    sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode", highlight=True)
g.link(drop, sort, "scan")
g.save("flow.svg")
```

### `Figure`, `Drawing`, `DataTable`, `Embed`

| Name | What it is |
|---|---|
| `Figure` | The protocol of anything a document can draw: a `Diagram`, a chart, or your own object. `Figure.draw(brand, mode, medium, width_pt, height_pt=None)` returns a `Drawing` and is the only member. |
| `Drawing` | A figure drawn for one place. A frozen dataclass: `Drawing.svg` (the SVG text), `Drawing.problems` (a tuple of `Problem`), `Drawing.scripts` (JavaScript an HTML page runs to make it live) and `Drawing.data` (a `DataTable` or `None`). |
| `DataTable` | The values a figure shows, as text, for an HTML page's screen readers: `DataTable.title`, `DataTable.columns` (a tuple of names), `DataTable.rows` (a tuple of tuples of text). |
| `Embed` | What `embed` returns, to write into another site's page: `Embed.html` (the fragment), `Embed.problems` (a tuple of `Problem`), `Embed.csp` (the sources a host's Content-Security-Policy adds, by directive). |

## Brands and paper

### `Brand`

A loaded, checked brand kit. `Brand.load()` returns the built-in `tabard` theme. Immutable.

| Member | Takes | Returns | Raises |
|---|---|---|---|
| `Brand.load(source=None)` | a `Brand`, a kit folder, or a kit's name (installed, or built in) | a `Brand` | `BrandError`: no such kit, or it fails its checks (every problem named with its file, key and value): text below 4.5:1, a status colour below 3:1, an unknown key, a missing font. A graphic below 3:1 does not refuse: see `Brand.lint` |
| `Brand.lint(*, mode=None)` | `mode`: `"light"`, `"dark"`, or none for every mode the kit has | `Problems`: each graphic (a series colour, a diagram's link, icon, highlight or focus ring, a chart ramp's strongest colour, a marker's ring) below 3:1 on its ground, in the words `Brand.load` once refused it with; empty when every one holds | — |
| `Brand.replace(changes)` | a mapping in the structure of `tabard.toml`, such as `{"table": {"stripes": False}}` | a new `Brand`; this one is unchanged | `BrandError` |
| `Brand.color(role, mode="light")` | a role (`primary`, `text`, `surface`, `series`, ...); `mode` is `"light"` or `"dark"` | `"#RRGGBB"`; a tuple for `"series"` | `InvalidError`: bad `role` or `mode` |
| `Brand.font(role)` | `heading`, `body`, `mono` or `math` | the font's family and files | `InvalidError` |
| `Brand.size(element, medium)` | an element (`display`, `title`, `heading`, `body`, `caption`, `label`, `table`, `h1`..`h6`, `minimum`); `medium` is `"page"` or `"slide"` | points | `InvalidError` |
| `Brand.heading_size(depth, medium)` | levels below the top heading | points | `InvalidError`: `depth` below 0 |
| `Brand.space(name, medium)` | `margin`, `gap`, `section`, `pad`, ... | millimetres | `InvalidError` |
| `Brand.measure_width()` | | the width of a line of running text, in millimetres: `[page] measure` characters of the body font | |
| `Brand.style(element, mode="light", medium="page")` | `text`, `quote`, `references`, `code`, `table`, `note`, `metric`, `card`, `cover`, `running`, `diagram`, `chart`, `marker`, `slide` or `motion` | the element's resolved style type | `InvalidError` |
| `Brand.logo(name, variant="on-light")` | a name from `Brand.logos`; `variant` is `"on-light"` or `"on-dark"` | the file's `Path` | `InvalidError` |
| `Brand.icon(name, variant="on-light")` | a name from `Brand.icons` | the SVG's `Path` | `InvalidError` |
| `Brand.asset(name)` | a path relative to the kit's `assets/` | the file's `Path` | `InvalidError` |
| `Brand.save_logos(folder, *, ppi=288.0)` | a folder (made if missing) | the PNG files written, then `logo-sheet.png` | `InvalidError`: no logos, `ppi` not above 0 |

Read-only attributes and properties:

| Member | Holds |
|---|---|
| `Brand.name` | The kit's display name. |
| `Brand.folder` | The kit's folder, a `Path`. |
| `Brand.modes` | The colour modes: `("light",)` or `("light", "dark")`. |
| `Brand.page` | The `[page]` options, among them `measure`: the characters a line of running text holds. |
| `Brand.print` | How far in from the page's edge print is safe (`[print]`). |
| `Brand.citations` | How a numbered citation style's in-text numbers are set (`[citations] form`: `style`, `superscript`, `brackets`). |
| `Brand.layouts` | The slide layouts by name. `print(brand.layouts["cover"])` lists what its areas take. |
| `Brand.pages` | The page layouts by name (`medium = "page"`). |
| `Brand.art` | The kit's art by medium: `slide`, `page`, `cover`. |
| `Brand.art_under_content` | The most opacity slide art may have under content, 0 to 1. |
| `Brand.font_files` | Every font file of the brand's roles, each once. |
| `Brand.logos` | The kit's logo names, in order. |
| `Brand.icons` | The kit's icon names, in order. |
| `Brand.plain` | The brand's plain look, for paper: white, no page art. |

```python
import tabard as tb

brand = tb.Brand.load()  # TABARD_BRAND, else the built-in theme
assert brand.color("primary").startswith("#")
flat = brand.replace({"table": {"stripes": False}})
```

### `FORMATS`

A read-only mapping of a format's name to its `(width, height)` in millimetres: ISO A and B paper, envelopes, cards,
postcards, posters and slides. Every `format=` takes a name of `FORMATS` or a size (`"85x55 mm"`, `"3.5x2 in"`),
then `landscape` or `portrait` to turn it; another value raises `InvalidError`.

## Problems and errors

### `Problem` and `Problems`

| Name | What it is |
|---|---|
| `Problem` | A frozen dataclass: `Problem.what` is wrong, `Problem.where` (a page, slide or node) and `Problem.why` (the numbers). `str(problem)` is one line: `slide 3: text overflows (needs 714 pt, has 406 pt)`. |
| `Problems` | A `list` of `Problem` that prints one a line. Falsy when empty: `print(problems or "no problems")`. Its methods are those of `list`: `Problems.append`, `Problems.extend`, `Problems.copy` and the rest. |

### Errors

Catch `TabardError`; it is the base of every error tabard raises on purpose. Each subclass inherits the builtin it
resembles.

| Error | Also a | Raised when |
|---|---|---|
| `TabardError` | `Exception` | The base of the rest. |
| `InvalidError` | `ValueError` | An argument breaks a rule; the message names the argument and what is valid. |
| `BrandError` | `ValueError` | A brand kit fails a check when it loads; the message names the kit, file and value. |
| `FontError` | `ValueError` | A font file cannot be read or holds no font. |
| `MarkdownError` | `ValueError` | Markdown holds what is not text (an image). |
| `MathError` | `ValueError` | An equation is not Typst math syntax, holds code, or is too large. |
| `CitationError` | `ValueError` | A bibliography or citation style is not valid, or a citation names a missing key. |
| `TypesetError` | `ValueError` | A document did not typeset; the message holds Typst's diagnostics. |
| `ExtraError` | `ModuleNotFoundError` | A feature needs an extra that is not installed; the message names the extra and how to install it. |
| `InternalError` | `RuntimeError` | A dependency failed on an input it did not expect; the message names the stage. |
