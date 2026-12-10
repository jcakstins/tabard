# PowerPoint and Word

**When:** the user wants a file to edit or present in Office: a deck as PowerPoint (`.pptx`, also opens in Keynote), a
report as Word (`.docx`, also opens in Pages). Make and check the document first (`deck.md` or `report.md`: `save()`
returned nothing, the PNGs look right), then save the Office file from the same script.

```python
# /// script
# requires-python = ">=3.12"
# ///
import tabard as tb

d = tb.Deck("Quarterly update", author="Operations", date="January 2027")
d.slide("Quarterly update", layout="cover", subtitle="October to December")
d.slide(
    "Orders shipped on time rose to 97 %",
    tb.metrics(tb.metric("97 %", "on time", change="+4 pt"), tb.metric("2 days", "lead time", change="-1 day")),
)
print(d.save("quarterly-update.pdf") or "no problems")
d.save("quarterly-update.png")
d.save("quarterly-update.pptx")  # PowerPoint: the brand as its theme, the kit's layouts as slide layouts

r = tb.Report("Quarterly update", author="Operations")
r.add(
    "## Deliveries",
    "Orders shipped on time rose to **97 %**.",
    tb.table([["October", "95 %"]], columns=["Month", "On time"]),
)
print(r.save("quarterly-update-report.pdf") or "no problems")
r.save("quarterly-update-report.docx")  # Word: the brand as its theme and styles
```

A deck saves as `.pptx`, a report as `.docx`; not the other way round.

## What the files hold

- **PowerPoint:** the brand is the theme (colours, fonts) and every layout of the kit a slide layout, so a slide added
  in PowerPoint looks like the rest. Text, lists and tables are native and editable; notes, cards and metric tiles
  are shapes; speaker notes are notes.
- **Word:** the brand is the theme and the styles (Title, Heading 1-6, Normal, Caption, Quote, Code, lists), so the
  user can keep writing in the same look. Word lays out the pages itself. A report is plain: white paper, no page
  colour, the summary on a page of its own.
- **Both:** charts, diagrams and photos are pictures (to change one, change the script and save again); one mode per
  file (`mode="dark"` for the dark one).

## Tell the user

- Fonts are named, not embedded: on a machine without the kit's fonts, Office shows a substitute. Send the font files
  with the file, or send the PDF when the exact look matters.
- Office breaks lines (and Word pages) itself, so they can differ a little from the PDF and the PNGs you checked. If
  the user can, they should open the file once before sending it.
