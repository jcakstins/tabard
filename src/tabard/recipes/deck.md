# Deck: slides

A `tb.Deck`, one `slide(title, *items, layout=, notes=)` each; the title is the slide's point, as a sentence. 16:9 by default
(`format="4:3"`), in the kit's full look. A layout's areas other than the title and the items are keywords of `slide`.

```python
import tabard as tb

d = tb.Deck("Moving to four-day sprints", author="Platform team", date="November 2026")
d.slide("Moving to four-day sprints", layout="cover", subtitle="A proposal for the first quarter")
d.slide(
    "Shorter sprints shipped more in the trial",
    layout="numbers",
    numbers=tb.metrics(tb.metric("+18 %", "changes shipped"), tb.metric("-1 day", "merge to release")),
    source="Six-week trial, two teams",
)
d.slide("Two things change", tb.columns(tb.card("Planning", "Monday, 30 minutes."), tb.card("Review", "Thursday.")))
d.slide("We start on 5 January.", layout="end", subtitle="Questions to the platform team")
print(d.save("deck.pdf") or "no problems")
d.save("deck.png")  # deck-1.png, ...: look at each
```

- Layouts: `cover`, `chapter`, `slide` (the default), `headline`, `numbers`, `photo`, `quote-photo`, `end`; a kit may add its
  own. `print(tb.Brand.load().layouts["numbers"])` lists a layout's areas and what each takes.
- `.html` to present from (arrow keys, N for notes), `.pptx` to edit (`tabard help office`). After saving `.html`, run
  `tabard check deck.html`: it names what overlaps, is cut or fails axe-core, on a desktop and a phone, light and dark.
- A line on every slide (a notice, an address): `tb.Deck(..., footer="...")`, or the kit's `[running] footer`.
- A slide holds one idea: an overflowing area is a problem naming the slide: cut words or split the slide.
- Items: each string is Markdown, a paragraph of its own; a bulleted list is one string, `"- one\n- two"`.
