# Name badges: a Document, one page per person

`badge` is drawn for A6 (105 x 148 mm): the event in a band, the name large, role and organisation, the logo, the ticket's
kind in a strip at the foot. Every area but `name` is optional.

```python
import tabard as tb

people = [("Ana Berg", "Harbour Master", "Speaker"), ("Joe Hale", "Chief Pilot", "Staff")]
badges = tb.Document("Open day badges")
for name, role, ticket in people:
    badges.page(
        layout="badge",
        event="Harbour Open Day 2027",
        name=name,
        role=role,
        organisation="Fernhill Harbour",
        ticket=ticket,
    )
print(badges.save("badges.pdf") or "no problems")
badges.save("badges-sheet.pdf", sheet="a4", marks=True)  # four to an A4 sheet, crop marks to cut
badges.save("badges.png")
```

- The name is set large and is a problem when it does not fit: shorten it, never pass a size.
- `print(tb.Brand.load().pages["badge"])` lists each area with its box (mm) and size (pt). Print: `tabard help print`.
