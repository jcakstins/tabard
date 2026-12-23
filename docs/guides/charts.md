# Charts

An Altair chart (or a Vega-Lite spec as a dict) goes wherever a block does. It carries no styling: the brand gives it.
In HTML it stays live: hover, legends, zoom. Charts need the `tabard[charts]` extra.

```python
import altair as alt  # pip install altair

import tabard as tb

weeks = {
    "Millbrook": [380, 395, 402, 410, 415, 420],
    "Eastgate": [340, 350, 355, 360, 365, 368],
    "Riverbend": [300, 330, 352, 370, 385, 398],
}
rows = [{"week": w, "branch": b, "visits": v} for b, vs in weeks.items() for w, v in enumerate(vs, start=1)]
visits = (
    alt.Chart(alt.Data(values=rows))
    .mark_line(point=True)
    .encode(
        x=alt.X("week:O", title="week of the pilot"),
        y=alt.Y("visits:Q", title="Sunday visits", scale=alt.Scale(zero=False)),
        color=alt.Color("branch:N", title=None),
        tooltip=["branch:N", "week:O", "visits:Q"],
    )
)
d = tb.Deck("Opening on Sundays")
d.slide("Sunday visits grew every week", visits, "- Riverbend passed Eastgate in week 4\n- Millbrook is levelling off")
d.save("visits.png")
d.save("visits.html")  # the chart is live here: hover a point for its values
```

A chart carries its data, at most 100 000 rows: its rows and what its generators make (a `sequence`, an `impute`'s
`keyvals`, a `density`'s steps, a `graticule`'s points), all together. Aggregate larger data before it reaches the
chart. A `url` and a `sequence()` call in an expression are refused too; the `InvalidError` names the part of the spec.

## matplotlib and seaborn

`fig, ax = tb.chart()` gives a matplotlib figure in the brand's style (the `tabard[matplotlib]` extra); draw on it with
matplotlib or seaborn, and a document takes the figure as it takes an Altair chart. `tb.chart()` returns a
`matplotlib.figure.Figure` and its one `Axes`; for panels, `fig.clf()` then `left, right = fig.subplots(1, 2)`.
More: `examples/charts.py`.

A key outside the plot goes on the figure, not the axes. matplotlib's layout leaves an axes legend that hangs outside
its axes (`ax.legend(..., bbox_to_anchor=(0.5, -0.45))`) out of the room it makes, so the figure cuts it off, and the
problem names the legend. A figure legend with an "outside" location gets room; the other edges are `"outside upper
center"` and `"outside center right"`:

```python
import tabard as tb

fig, ax = tb.chart()
ax.plot([1, 2, 3], [410, 365, 380], label="visits")
ax.plot([1, 2, 3], [300, 320, 350], label="returns")
fig.legend(loc="outside lower center", ncol=2)
report = tb.Report("Visits")
report.add(tb.figure(fig, caption="Sunday visits"))
report.save("visits.pdf")
```

The figure is laid out by matplotlib's constrained layout, which sets the spacing: `fig.subplots_adjust` is ignored with
a warning, and `fig.tight_layout` swaps the layout for another. Change the spacing through the layout engine, as shares
of the axes' size (0.02 each by default): `fig.get_layout_engine().set(wspace=0.1, hspace=0.1)`.

A matplotlib figure is checked after it is laid out: `save()` returns a problem for text that runs out of the figure
(naming the text, as `y label "Steady start-of-dwell…"` or `legend "A key"`, and the edge) and for two texts, or a text
and a legend, drawn over each other (naming both). Lines over text are not checked.

The same figure gives the same file on every run. seaborn draws a line's confidence band from a fresh random bootstrap
each time: pass `seed=` (`sns.lineplot(..., seed=1)`), or the band, the axes and so the file change from run to run.
