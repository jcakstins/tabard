# Office output

A deck or a document saves as PowerPoint (`.pptx`, a template `.potx`), a report as Word (`.docx`, a template `.dotx`): editable files in the brand, for
people who work in Office. Make and check the document first (`save()` returned nothing, the pictures look right), then
save the Office file from the same script.

```python
import tabard as tb

d = tb.Deck("Quarterly update", author="Operations")
d.slide("Quarterly update", layout="cover", subtitle="October to December")
d.slide("Orders shipped on time rose to 97 %", tb.metrics(tb.metric("97 %", "on time", change="+4 pt")))
print(d.save("update.pdf") or "no problems")
d.save("update.png")  # pictures to look at first
d.save("update.pptx")  # the brand as the theme, the kit's layouts as slide layouts

r = tb.Report("Quarterly update", author="Operations")
r.add("## Deliveries", "Orders shipped on time rose to **97 %**.")
print(r.save("update.docx") or "no problems")  # the brand as the theme and styles
```

## Word

`r.save("review.docx")` writes an editable Word file. The brand is the file's theme and its styles, each naming the
brand's fonts and its spacing: Title, Subtitle, Heading 1 to 6, List Bullet, List Number, Quote, Code, Caption, the
table style Brand Table, and styles for table cells, notes, cards and metrics. Every paragraph is in its style, so text
typed in Word and a style chosen there take the brand. The text, lists, tables, notes, cards, metrics and figures are
Word's own paragraphs, tables and pictures; the lines in the margins (the running text), the logo and the kit's page
art are in the headers and footers, on the brand's paper and margins. A plain report's Word file has no page colour; the summary ends its page.

Word lays the pages out itself, so line breaks and page breaks fall where Word puts them, not where the PDF's do. A
figure is a picture: its chart data is not editable. Fonts are named, not embedded: a reader without the brand's fonts
gets a warning and the app's substitute (Pages sets a semibold or mono face it lacks in Times), so send the kit's font
files with the document, to install before opening it. A Word file holds one mode:
`r.save("review-dark.docx", mode="dark")` writes the dark one.

## PowerPoint

`d.save("sundays.pptx")` writes an editable PowerPoint file. The brand is its theme. Every layout of the brand is a slide
layout, so a slide added in PowerPoint gets the kit's layouts, with placeholders where the layout's areas are. Each
slide's text and tables are native, at the places the PDF puts them, and its notes are notes pages.

Lost, by design: exact line breaks (PowerPoint sets the text itself, so a line may break elsewhere), a figure's data (it
is a picture; its text is drawn as outlines), a code block's fill and a rule in a slide's text. A PowerPoint file holds
one mode, as the PDF does, and fonts are named, not embedded: a reader without the brand's fonts gets a warning and the
app's substitute, so send the kit's font files with the deck, to install before opening it.

## Templates

`r.save("letter.dotx")` and `d.save("deck.potx")` write a Word and a PowerPoint template: the same file as `.docx` and
`.pptx`, with a template's type, so Office's "New from template" (and the Templates folder) starts a new document from
it, with the brand's styles, layouts and logo, not a copy of this one. The suffix decides, as for every format. In
PowerPoint the kit's logo sits on the slide master once (a layout that places it elsewhere, or over art, keeps its own);
in Word it is in the header. The kit decides where a logo goes, as for a PDF deck: `[page] logo = "top-left"` (or another
corner) puts it on every slide and the master; a kit that has logos and leaves it at `none` makes a template with none,
and `save()` says so.

The template is made of what the document holds: a `.potx` saved from a deck with slides keeps those slides, so "New
from template" opens with them. For a blank template save a deck with no slides, `tb.Deck("Brand").save("brand.potx")`;
a `.dotx` likewise carries the report's text, so save an empty `Report` for a blank one.

**Install the kit's fonts first.** A template, like any Office file, names the kit's fonts and does not carry them: on a
machine without them Word and PowerPoint show a substitute (a serif, often), and the template looks wrong the first time
it opens. Install the font files from the kit's `fonts/` folder, on every machine that opens the file: double-click a
font file and choose Install (macOS Font Book, Windows), or copy it to `~/Library/Fonts` (macOS) or `~/.local/share/fonts`
(Linux), then restart Word or PowerPoint. Hand the folder out with the template.

## In each app

The files open in PowerPoint, Word, Keynote, Pages and LibreOffice. What differs is the reader's, not the file's:

| App | What to expect |
|---|---|
| PowerPoint, Word (2019 and later) | everything above; figures as sharp SVG pictures |
| older Office | figures as their PNG fallback |
| Keynote, Pages | a missing brand font becomes Helvetica (Pages: Times for a semibold or mono face); figures as PNG |
| LibreOffice | `tabard preview FILE` draws a file or a template through it, as PNG pages to look at ([the kit's fonts first](cli.md)) |
| Quick Look (macOS) | the first page or slide only, in a substitute font where the kit's is not installed, and a table may be drawn narrower than the text column that Word and LibreOffice fill; `tabard preview` uses it when LibreOffice is missing |

A `.pptx` has no bleed, crop marks or sheets: those are the PDF's ([Documents and print](documents.md#for-print)).
