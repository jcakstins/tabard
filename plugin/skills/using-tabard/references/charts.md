# Charts

**When:** numbers that change over time or differ across groups, in a report or on a slide.

## Steps

1. Pick the chart for the message: a line for change over time, bars to compare groups, a scatter for a relation.
   One message per chart, said in the slide's title or the figure's caption.
2. Build it with Altair (a Vega-Lite spec as a dict works too) and pass it where a block goes. Give it no colours,
   fonts or sizes: the brand styles it. Add `altair` to the script's header.
3. In HTML the chart stays live (hover, legend); in PDF, PNG and PowerPoint it is drawn in the brand.

```python
# /// script
# requires-python = ">=3.12"
# dependencies = ["altair"]
# ///
import altair as alt

import tabard as tb

rows = [
    {"month": m, "team": t, "tickets": n}
    for t, counts in {"North": [120, 132, 128, 141], "South": [98, 104, 117, 125]}.items()
    for m, n in zip(["Jul", "Aug", "Sep", "Oct"], counts, strict=True)
]
tickets = (
    alt.Chart(alt.Data(values=rows))
    .mark_line(point=True)
    .encode(
        x=alt.X("month:O", sort=None, title=None),
        y=alt.Y("tickets:Q", title="tickets solved", scale=alt.Scale(zero=False)),
        color=alt.Color("team:N", title=None),
        tooltip=["team:N", "month:O", "tickets:Q"],
    )
)
d = tb.Deck("Support volume")
d.slide("South is closing the gap", tickets, "- South **+28 %** since July\n- North steady")
print(d.save("support-volume.pdf") or "no problems")
d.save("support-volume.png")
```

In a report: `r.add(tb.figure(tickets, caption="Tickets solved per month"))`.

**matplotlib or seaborn** (when the user already has the code): `fig, ax = tb.chart()` gives a figure in the brand's
style; draw on `ax`, then pass `fig` like a chart. Its header needs `dependencies = ["matplotlib"]`.

## Checks

- The chart's text is readable in the PNG (`save()` names text below the brand's minimum size: fewer labels, a
  shorter axis title, or the chart alone on its slide).
- The axis starts where the message needs (`zero=False` only when the change is the point); the legend names what
  the colours mean.
