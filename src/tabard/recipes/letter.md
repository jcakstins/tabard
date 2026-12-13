# Letter, memo, form: a report in a page layout

A letter is a `tb.Report` with `layout="letter"` (DIN 5008 geometry: window envelope, fold and punch marks). The report's
title is the subject, its date the letter's. `place(address=Markdown, ...)` fills the areas, `add(...)` the text; two spaces at a
line's end break the line.

```python
import tabard as tb

r = tb.Report("Berth fees for 2027", date="4 December 2026", layout="letter")
r.place(
    sender="**Fernhill Harbour Office**  \n4 Quay Street  \nBristol BS1 4XX",
    address="Ms A Reed  \nHarbour Ltd  \n12 Dock Road  \nBristol BS2 0AB",
    reference="Our ref: HB/27",
)
r.add(
    "Dear Ms Reed,", "We hold the fees for the inner berths at this year's rates.", "Yours sincerely,\\\n\\\nAna Berg"
)
print(r.save("berth-fees.pdf") or "no problems")
r.save("berth-fees.png")
```

- `print(tb.Brand.load().pages["letter"])` lists every area (`return_address`, `company`, `registration`, `bank`, ...) and
  what it takes. A longer letter runs on in `letter-next`.
- A kit restyles the letter by a layout file of the same name in its layouts folder.
- `.docx` for Word (`tabard help office`).
