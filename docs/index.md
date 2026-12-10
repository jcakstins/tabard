---
title: tabard
hide:
  - navigation
  - toc
---

# tabard { .tabard-hidden }

![tabard: your brand on every report, deck, chart and diagram](images/banner-light.png#only-light)
![tabard: your brand on every report, deck, chart and diagram](images/banner-dark.png#only-dark)

**tabard writes your reports and slide decks in your brand, charts and diagrams included.** Write the content; the
brand does the rest. Like a herald's tabard, one coat of arms on everything.

<div class="grid cards" markdown>

- **One brand file, every output**

    A `tabard.toml` sets colours, fonts and spacing for PDF, PNG, SVG, HTML, PowerPoint and Word, light and dark.
    [Brand kits](guides/brands.md)

- **Nothing to nudge**

    No coordinates: a block fits its place, and what doesn't fit is reported. [Reports](guides/reports.md) ·
    [Decks](guides/decks.md)

- **Charts and diagrams in the brand**

    Altair, Vega-Lite and matplotlib; diagrams laid out for you, live in HTML, Mermaid accepted.
    [Charts](guides/charts.md) · [Diagrams](guides/diagrams.md)

- **Print-ready pages**

    Business cards, badges, certificates and posters at any paper size, with bleed, crop marks and many to a sheet.
    [Documents and print](guides/documents.md)

</div>

## A deck and a report in a few lines

Vector, real text, a light install: Rust and Typst inside, no browser, no Node; charts and diagrams are an extra. The pictures under the code are what
it made when this site was built.

```python
import tabard as tb

d = tb.Deck("Opening on Sundays", author="Riverbend Library", date="November 2026")
d.slide("Opening on Sundays", layout="cover", subtitle="A twelve-week pilot")
d.slide(
    "Sunday is when readers are free",
    layout="numbers",
    numbers=tb.metrics(tb.metric("1,840", "survey answers"), tb.metric("62 %", "asked for Sundays")),
)
d.save("pilot.png")  # or .pdf, .html to present from, .pptx

r = tb.Report("Sunday pilot: results", author="Riverbend Library", date="March 2027")
r.summary(
    "Twelve Sundays at three branches, from December to February.",
    tb.metrics(tb.metric("4,920", "Sunday visits"), tb.metric("31 %", "first-time visitors")),
    tb.note("Open on Sundays at all three branches from April.", kind="success", title="Recommendation"),
)
r.save("results.png")  # or .pdf, .html, .docx
```

## Five built-in themes

One script in each built-in theme (`brand="sunmoth"`): the calls never change, the look is the theme's.
[All five](gallery.md).

<div class="tabard-run tabard-hero" markdown>
![tabard: a line chart beside its takeaway, under a red rule](images/gallery/tabard-slide-3.png)
![Larchmere: a chart beside its takeaway in a margin column](images/gallery/larchmere-slide-3.png)
![Altmatt: a line chart and a black takeaway on a vermilion field](images/gallery/altmatt-slide-3.png)
![Moraine: a chart beside its takeaway in a grey panel, in mono](images/gallery/moraine-slide-3.png)
![Sunmoth: an orange line chart beside a heavy takeaway](images/gallery/sunmoth-slide-3.png)
![tabard cover: "Third quarter 2026" large on an ink field](images/gallery/tabard-cover.png)
</div>

## Where next

- [Getting started](guides/getting-started.md): install, and a first report, deck and card in five minutes.
- [For AI agents](guides/ai-agents.md): `tabard help` and the plugin, so an agent writes documents in your brand.
- [API reference](reference/index.md): every name `import tabard as tb` gives.
