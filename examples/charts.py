"""A winter review of a made-up ferry line, with charts: a report (PDF, PNG pages, one HTML page) and a short deck (PDF,
PNG slides, one HTML file to present from). The charts are Altair charts and one seaborn figure; tabard draws them in
the brand, as wide as their place. In the HTML files they are live: hover a point for its values, click a legend to
pick a route, scroll over the scatter to zoom.

Run it with a folder to write into (default `out`): `python examples/charts.py out`. It needs Altair and seaborn
(`pip install altair seaborn "tabard[matplotlib]"`).
"""

import math
import sys
from datetime import date, timedelta
from pathlib import Path

import altair as alt
import seaborn as sns

import tabard as tb

out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

# --- the data: made up, the same on every run -------------------------------------------------------------------------
routes = {"North Sound": 0.0, "Harbour Loop": 1.5, "Island Express": 3.0}  # each route's share of bad weather
days = [date(2026, 1, 5) + timedelta(days=n) for n in range(56)]
punctuality = [
    {
        "day": day.isoformat(),
        "route": route,
        "on time": round(96 - exposure * (1 + math.sin(n / 4)) - 2 * math.sin(n / 9) ** 2, 1),
    }
    for n, day in enumerate(days)
    for route, exposure in routes.items()
]
crossings = [
    {
        "route": route,
        "wind": round(8 + 30 * ((n * 37) % 100) / 100, 1),
        "delay": round(max(0.0, (8 + 30 * ((n * 37) % 100) / 100 - 18) * (0.4 + exposure / 6) + (n * 13) % 5), 1),
        "departure": f"{6 + n % 14:02d}:{(n * 20) % 60:02d}",
    }
    for route, exposure in routes.items()
    for n in range(40)
]
months = ["Nov", "Dec", "Jan", "Feb"]
passengers = [
    {"route": route, "month": month, "passengers": 4200 + 900 * index - 600 * months.index(month) - 400 * exposure}
    for index, (route, exposure) in enumerate(routes.items())
    for month in months
]
mean_on_time = {route: sum(r["on time"] for r in punctuality if r["route"] == route) / len(days) for route in routes}

# --- the charts: Altair, with no styling of their own (the brand gives it) --------------------------------------------
by_route = (
    alt.Chart(alt.Data(values=[{"route": r, "late": round(100 - v, 1)} for r, v in mean_on_time.items()]))
    .mark_bar()
    .encode(
        x=alt.X("late:Q", title="departures late (%)"),
        y=alt.Y("route:N", title=None, sort="x"),
        tooltip=["route:N", "late:Q"],
    )
)
pick = alt.selection_point(fields=["route"], bind="legend")
over_winter = (
    alt.Chart(alt.Data(values=punctuality))
    .mark_line()
    .encode(
        x=alt.X("day:T", title=None),
        y=alt.Y("on time:Q", title="on time (%)", scale=alt.Scale(zero=False)),
        color=alt.Color("route:N", title=None),
        opacity=alt.when(pick).then(alt.value(1)).otherwise(alt.value(0.15)),
        tooltip=["day:T", "route:N", "on time:Q"],
    )
    .add_params(pick)
)
wind = (
    alt.Chart(alt.Data(values=crossings))
    .mark_point()
    .encode(
        x=alt.X("wind:Q", title="wind (knots)"),
        y=alt.Y("delay:Q", title="delay (minutes)"),
        color=alt.Color("route:N", title=None),
        tooltip=["route:N", "departure:N", "wind:Q", "delay:Q"],
    )
    .interactive()  # the wheel zooms and a drag moves the view, in the HTML files
)
each_route = (
    alt.Chart(alt.Data(values=passengers))
    .mark_bar()
    .encode(
        x=alt.X("month:N", title=None, sort=months),
        y=alt.Y("passengers:Q"),
        color=alt.Color("route:N", legend=None),
        column=alt.Column("route:N", title=None),
        tooltip=["route:N", "month:N", "passengers:Q"],
    )
)

fig, ax = tb.chart()  # matplotlib in the brand's style; seaborn draws into it
hours = [
    {"hour": hour, "route": route, "delay": round(1 + (hour - 6) * (0.3 + exposure / 5) + (day * 7 + hour) % 4, 1)}
    for route, exposure in routes.items()
    for hour in range(6, 20)
    for day in range(5)
]
sns.lineplot(
    data={key: [row[key] for row in hours] for key in hours[0]},
    x="hour",
    y="delay",
    hue="route",
    ax=ax,
    hue_order=sorted(routes),  # the order Vega-Lite gives the routes their colours in
    seed=1,  # the band is a bootstrap: the same on every run
)
ax.set_xlabel("hour of departure")
ax.set_ylabel("delay (minutes)")
ax.legend(title=None)

# --- the report -------------------------------------------------------------------------------------------------------
r = tb.Report(
    "Larkspur Ferries: winter 2026",
    subtitle="Punctuality, weather and passengers on three routes",
    author="Operations",
    date="March 2026",
)
r.add(
    tb.metrics(
        tb.metric(f"{sum(mean_on_time.values()) / 3:.1f} %", "departures on time"),
        tb.metric("3", "routes"),
        tb.metric("56", "days counted"),
    ),
    "## Which route kept time",
    "The sheltered **North Sound** route kept time best; the exposed **Island Express** lost most in the storms.",
    tb.figure(by_route, caption="Departures late, 5 January to 1 March"),
    "## How it went, day by day",
    tb.figure(over_winter, caption="Share of departures on time each day"),
    "## Wind explains most of the delay",
    "Above about 18 knots every route loses time, the exposed ones most.",
    tb.figure(wind, caption="Each crossing's wind and delay"),
    tb.figure(fig, caption="Mean delay by hour of departure, with its spread (seaborn)"),
    "## Passengers",
    tb.figure(each_route, caption="Passengers a month on each route"),
)
problems = r.save(out / "winter.pdf")
problems += r.save(out / "winter-dark.pdf", mode="dark")
problems += r.save(out / "winter.png")  # one file per page
problems += r.save(out / "winter.html")  # live charts, in the reader's own light or dark setting

# --- the deck ---------------------------------------------------------------------------------------------------------
d = tb.Deck("Winter on the water", author="Larkspur Ferries, operations", date="March 2026")
d.slide("Winter on the water", layout="cover", subtitle="Punctuality, weather and passengers, winter 2026")
d.slide("North Sound kept time; Island Express lost it in the storms", by_route)
d.slide(
    "Storm weeks cost every route, the exposed ones most",
    over_winter,
    "- three storms, in January and February\n- Island Express fell to 87 % on the worst days",
)
d.slide("Above 18 knots, every route loses time", wind)
d.slide("Delays build through the day", fig, "The first sailings run on time; the afternoon ones carry the delay.")
d.slide("Passengers fell on every route as winter went on", each_route)
d.slide("Questions?", layout="end", subtitle="operations@larkspur.example")
problems += d.save(out / "water.pdf")
problems += d.save(out / "water.png")
problems += d.save(out / "water.html")
assert problems == [], problems
