# Office files: PowerPoint and Word

Make and check the document first (`save()` returned nothing, the PNGs look right), then save the Office file from the same
script. A deck or a document saves as `.pptx`, a report as `.docx`; `.potx` and `.dotx` write the same file as a
template (Office's "New from template"), the kit's logo once on the PowerPoint master
(set `[page] logo` in the kit: with none the master has no logo, and `save()` says so). A template holds what the
document holds: for a blank `.potx` save a `tb.Deck(...)` with no slides.

```python
import tabard as tb

d = tb.Deck("Quarterly update", author="Operations")
d.slide("Quarterly update", layout="cover", subtitle="October to December")
d.slide("Orders shipped on time rose to 97 %", tb.metrics(tb.metric("97 %", "on time", change="+4 pt")))
print(d.save("update.pdf") or "no problems")
d.save("update.pptx")  # the brand as the theme, the kit's layouts as slide layouts

r = tb.Report("Quarterly update", author="Operations")
r.add("## Deliveries", "Orders shipped on time rose to **97 %**.")
print(r.save("update.docx") or "no problems")  # the brand as the theme and styles
```

- Text, lists and tables are native and editable; charts, diagrams and photos are pictures. One mode per file
  (`mode="dark"`).
- Fonts are named, not embedded: a machine without the kit's fonts shows a substitute. Install the files in the kit's
  `fonts/` folder on each machine that opens the file (double-click a font file, Install), or send the PDF when the exact
  look matters. A `.pptx` has no bleed, crop marks or sheets.
- Office breaks lines and pages itself, a little differently from the PDF. Look at the file without Office:
  `tabard preview update.pptx` (also a `.potx` or `.dotx`; LibreOffice when installed, else Quick Look on a Mac: page 1
  only). It shows the kit's fonts only where they are installed on this machine.
