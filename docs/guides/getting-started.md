# Getting started

## Install

Not on PyPI yet. Python 3.12+. A release's wheel, from its GitHub page, installed by its path (Linux x86-64 and arm64,
macOS arm64; elsewhere `wheels/tabard-0.4.0.tar.gz`, the sdist, which needs [Rust](https://rustup.rs)):

```bash
gh release download v0.4.0 -R jcakstins/tabard -D wheels
pip install "$(ls wheels/tabard-0.4.0-*$(uname -m).whl)[all]"
```

Or run a script with it, uninstalled, through uv. Name the wheel as tabard's: uv 0.13 skips an absolute path with
extras (`--with "/…/tabard-….whl[all]"`) without a word, and Python then finds no `tabard`.

```bash
uv run --with "tabard[all] @ file://$PWD/$(ls wheels/tabard-0.4.0-*$(uname -m).whl)" python report.py
```

Or from source (needs Rust): at a release's tag, at `main`, or from a checkout:

```bash
pip install "tabard[all] @ git+https://github.com/jcakstins/tabard@v0.4.0"    # a release's tag
pip install "tabard[all] @ git+https://github.com/jcakstins/tabard"           # main
pip install ".[all]"                                                          # a checkout, from its folder
```

The first build compiles tabard's Rust core and takes 5 to 12 minutes, depending on the machine, with no output
meanwhile (`pip install -v` shows the compiler's lines): it has not hung.

The core (`pip install tabard`) has no dependency: reports, decks and documents in PDF, PNG, SVG, HTML, PowerPoint and
Word, kits and the commands. What needs more is an extra; a feature used without its extra raises `ExtraError`, naming
the command that installs it.

| Extra | For | Installs |
|---|---|---|
| `charts` | Altair and Vega-Lite charts | mini-racer (V8) |
| `diagrams` | diagrams, Lucide icons | mini-racer (V8), the same as `charts` |
| `mermaid` | [Mermaid](diagrams-mermaid.md) diagrams of every kind | mini-racer (V8), the same as `charts`; Mermaid's own files ship in tabard |
| `matplotlib` | `tb.chart()` | matplotlib |
| `all` | all four above | |
| `check` | `tabard check` (not in `all`) | Playwright, then `playwright install chromium-headless-shell` |

No browser, Node or system packages. Charts take Altair (`pip install altair`) or a Vega-Lite dict.

## A first document

A document is a `tb.Report` (pages that flow), a `tb.Deck` (slides) or a `tb.Document` (pages of their own: cards,
badges, posters). A report or a deck takes blocks; a plain string is Markdown.

```python
import tabard as tb

r = tb.Report("Sunday opening", author="Riverbend Library", date="November 2026")
r.add(
    "Readers asked for Sundays, and **62 %** of them said so in the survey.",
    tb.metrics(tb.metric("1,840", "survey answers"), tb.metric("62 %", "asked for Sundays")),
    tb.note("We decide in June.", kind="info", title="Next"),
)
r.save("sunday.pdf")
r.save("sunday.png")  # a picture per page, to look at
```

The same content as slides, and a page of its own (a business card) from the same brand:

```python
import tabard as tb

d = tb.Deck("Sunday opening", author="Riverbend Library")
d.slide("Readers want Sundays", tb.metrics(tb.metric("62 %", "asked for Sundays")))
d.save("sunday-deck.png")

card = tb.Document("Business card")
card.page(layout="card-front", name="Ana Berg", role="Head librarian", contact="ana@riverbend.example")
card.save("card.png")
```

## Saving

`save()` picks the format from the suffix:

| Suffix | What you get |
|---|---|
| `.pdf` | vector pages, real text, the brand's fonts inside |
| `.png` | one picture per page or slide, always numbered, even a single page: `post.png` is saved as `post-1.png` (`name-1.png`, ...; from 10 pages `name-01.png`, ..., so they sort): previews to look at; 144 pixels per inch, or 72 for a format in `px` (`social-story`: exactly 1080 by 1920 pixels) |
| `.svg` | one vector picture per page or slide |
| `.html` | a report: one page that reflows; a deck: one file to present from (arrow keys, O for all slides, N for notes, D for dark) |

Each output comes in the brand's light or dark mode: `save(path, mode="dark")`. HTML saved without a mode carries
both, with a switch, and opens in the reader's setting.

## Checking the result

`save()` and `lint()` return the problems they find (a slide that overflows, text below the brand's minimum size), each
naming the page, slide or area. Nothing is fixed silently.

```python
import tabard as tb

d = tb.Deck("Sunday opening")
d.slide("Sunday is when readers are free", "- 62 % asked for Sundays\n- 1 in 3 visit less than they'd like")
assert d.lint() == []
```

A mistake in a call fails at once, naming the allowed values and the closest one. Same script, same output: no clock,
no network, no random state.

## An AI agent

An agent new to tabard runs `tabard help` first: a recipe per kind of document, the facts that are not obvious, and
the kit's sizes in points (`tabard help sizes`). `tabard example deck` prints a script that runs as it is in the kit;
`tabard preview` draws any PDF, PowerPoint or Word file as PNG pages to look at. [AI agents](ai-agents.md) has the
skill and a line to paste into a repository's `CLAUDE.md` or `AGENTS.md`.

## Next

[Reports](reports.md), [decks and layouts](decks.md), [charts](charts.md), [diagrams](diagrams.md),
[documents and print](documents.md), [Office output](office.md), [brands](brands.md), [the command line](cli.md),
[AI agents](ai-agents.md).
