"""Charts through the public API: an Altair chart or a Vega-Lite spec given to `tb.figure` or to a document, drawn in
the brand for its place, and the refusals a caller gets.

Oracles are independent of the chart code: the data's own names (every category and series a reader must find), the
brand's colours as `Brand.color` gives them, the place's size, and pypdf reading the PDF.
"""

import functools
import hashlib
import inspect
import json
import math
import re
import threading
import xml.etree.ElementTree as ElementTree
from collections.abc import Sequence
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, cast

import altair as alt
import pytest
import seaborn as sns
from matplotlib.lines import Line2D

import tabard as tb
from tabard.problems import BELOW_MINIMUM, CUT_OFF, TEXT_ON_TEXT

SVG = "{http://www.w3.org/2000/svg}"
ROWS = [
    {"region": "North quay", "ships": 140, "year": "2025"},
    {"region": "South quay", "ships": 272, "year": "2025"},
    {"region": "North quay", "ships": 151, "year": "2026"},
    {"region": "South quay", "ships": 260, "year": "2026"},
]
NAMES = {"North quay", "South quay", "2025", "2026", "ships"}
"""Every category and series the charts below show, and the field they measure: each is text a reader can find."""
DAYS = [{"day": f"2026-03-{day:02d}", "ships": 30 + day % 5, "quay": quay} for day in range(1, 15) for quay in "AB"]


def data() -> alt.Data:
    return alt.Data(values=ROWS)


CHARTS = {
    "a mark": lambda: alt.Chart(data()).mark_bar().encode(x="ships:Q", y="region:N", color="year:N"),
    "a layer": lambda: alt.layer(
        alt.Chart(data()).mark_bar().encode(x="region:N", y="ships:Q", color="year:N"),
        alt.Chart(data()).mark_rule().encode(y="mean(ships):Q"),
    ),
    "a facet": lambda: alt.Chart(data()).mark_bar().encode(x="year:N", y="ships:Q", color="year:N", column="region:N"),
    "a concatenation": lambda: alt.hconcat(
        alt.Chart(data()).mark_bar().encode(x="region:N", y="ships:Q", color="year:N"),
        alt.Chart(data()).mark_point().encode(x="ships:Q", y="year:N"),
    ),
}


def drawn(
    chart: Any,
    mode: str = "light",
    medium: str = "page",
    width: float = 440,
    height: float | None = None,
    brand: tb.Brand | None = None,
):
    return tb.figure(chart).source.draw(brand or tb.Brand.load(), mode, medium, width, height)


def texts(svg: str) -> list[tuple[str, dict[str, str]]]:
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    return [("".join(text.itertext()), dict(text.attrib)) for text in root.iter(f"{SVG}text")]


@pytest.mark.parametrize("make", CHARTS.values(), ids=CHARTS.keys())
def test_every_name_a_chart_shows_is_text_in_the_brands_font(make):
    shown = texts(drawn(make()).svg)
    assert all(any(name in text for text, _ in shown) for name in NAMES), [text for text, _ in shown]
    assert {attributes["font-family"] for _, attributes in shown} == {tb.Brand.load().font("body").family}


@pytest.mark.parametrize("make", CHARTS.values(), ids=CHARTS.keys())
@pytest.mark.parametrize(("medium", "width"), [("page", 440), ("slide", 880), ("page", 210)])
def test_a_chart_is_drawn_as_wide_as_its_place_with_its_text_legible(make, medium, width):
    drawing = drawn(make(), medium=medium, width=width)
    root = ElementTree.fromstring(drawing.svg)  # noqa: S314  (our own output)
    assert root.get("width") == f"{width:g}pt"
    assert drawing.problems == ()


@pytest.mark.parametrize("height", [300, 180])
def test_a_chart_fills_the_height_its_place_gives(height):
    drawing = drawn(CHARTS["a mark"](), medium="slide", width=880, height=height)
    assert ElementTree.fromstring(drawing.svg).get("height") == f"{height:.2f}pt"  # noqa: S314  (our own output)


def rows_in_pixels(count: int, step: float) -> dict[str, Any]:
    """A table drawn as a chart, as a user drew one: a text and a rule per row, each placed `step` pixels below the
    last (a y without a scale), the spec as tall as its rows."""
    rows = [{"y": index * step, "t": f"Row {index}"} for index in range(count)]
    pixels = {"field": "y", "type": "quantitative", "scale": None, "axis": None}
    return {
        "height": count * step,
        "data": {"values": rows},
        "layer": [
            {"mark": {"type": "rule"}, "encoding": {"y": pixels}},
            {
                "mark": {"type": "text", "align": "left", "baseline": "top"},
                "encoding": {"y": pixels, "text": {"field": "t"}},
            },
        ],
    }


def test_a_chart_placing_its_marks_in_pixels_is_drawn_whole_in_a_shorter_place():
    # the original case: a 40-row table, 800 px tall, given a place 300 pt tall; Vega fits the chart's size to the
    # place but leaves marks placed in pixels where they are
    drawing = drawn(rows_in_pixels(40, 20), width=440, height=300)
    root = ElementTree.fromstring(drawing.svg)  # noqa: S314  (our own output)
    *_, tall = map(float, root.get("viewBox", "").split())
    [last] = [attributes for text, attributes in texts(drawing.svg) if text == "Row 39"]
    assert float(root.get("height", "").removesuffix("pt")) <= 300
    assert tall >= 39 * 20 + float(last["font-size"].removesuffix("px")), "the last row is cut off"
    assert [problem.what for problem in drawing.problems] == [BELOW_MINIMUM]


def on_time() -> alt.Chart:
    """A line over 14 days whose values span 89 to 96: left alone, Vega steps such an axis by 0.5."""
    days = [{"day": f"2026-01-{day:02d}", "on time": 89 + (day * 37 % 71) / 10} for day in range(5, 19)]
    return alt.Chart(alt.Data(values=days)).mark_line().encode(x="day:T", y=alt.Y("on time:Q", scale={"zero": False}))


def numbers(svg: str) -> list[str]:
    """The numeric labels of a drawing: its value axis's, where the other axis shows dates."""
    return [text for text, _ in texts(svg) if re.fullmatch(r"\d+(\.\d+)?", text)]


@pytest.mark.parametrize(("medium", "width", "height"), [("slide", 880, 380.0), ("page", 440, None)])
def test_a_value_axis_gets_as_many_ticks_as_its_length_has_room_for(medium, width, height):
    """About one labelled tick per tick gap (in ems of the label size) of the axis, not one every few points. Vega
    rounds the step to 1, 2 or 5 times a power of ten, at most √2 smaller than asked (d3-array's tickIncrement), so the
    count is at most √2 times the length over the gap, and one for the end."""
    style = tb.Brand.load().style("chart", "light", medium)
    drawing = drawn(on_time(), medium=medium, width=width, height=height)
    root = ElementTree.fromstring(drawing.svg)  # noqa: S314  (our own output)
    tall = float((root.get("viewBox") or "").split()[3])
    assert 3 <= len(numbers(drawing.svg)) <= math.sqrt(2) * tall / (style.tick_gap * style.size) + 1


def turns(svg: str, names: set[str]) -> set[float]:
    """The angles, in degrees, the labels that say `names` are turned by (their `rotate(...)`, 0 without one)."""
    found = set()
    for text, attributes in texts(svg):
        if text in names:
            turned = re.search(r"rotate\((-?[\d.]+)", attributes.get("transform", ""))
            found.add(float(turned[1]) % 360 if turned else 0.0)
    return found


@pytest.mark.parametrize(("more", "angle"), [("", 0.0), ("[chart]\nlabel-angle = 90\n", 90.0)], ids=["upright", "kit"])
def test_category_labels_across_a_chart_turn_as_the_brand_says(light_only_kit, tmp_path, more, angle):
    brand = tb.Brand.load(light_only_kit(tmp_path / "kit", more))
    bars = alt.Chart(data()).mark_bar().encode(x="region:N", y="ships:Q")
    assert turns(drawn(bars, brand=brand).svg, {"North quay", "South quay"}) == {angle}


def placed(svg: str, names: set[str]) -> dict[str, float]:
    """How far right each text saying one of `names` starts: its x after every translate of the groups above it."""
    found = {}

    def walk(node: ElementTree.Element, x: float) -> None:
        moved = re.search(r"translate\((-?[\d.]+)", node.get("transform", ""))
        x += float(moved[1]) if moved else 0.0
        if node.tag == f"{SVG}text" and "".join(node.itertext()) in names:
            found["".join(node.itertext())] = x + float(node.get("x", "0"))
        for child in node:
            walk(child, x)

    walk(ElementTree.fromstring(svg), 0.0)  # noqa: S314  (our own output)
    return found


@pytest.mark.parametrize(("place", "beyond"), [("right", True), ("top", False)])
def test_a_legend_sits_where_the_brand_places_it(place, beyond):
    """A legend at the right starts past the plot's last category; one on top starts over the plot."""
    brand = tb.Brand.load().replace({"chart": {"legend": place}})
    bars = alt.Chart(data()).mark_bar().encode(x="region:N", y="ships:Q", color="year:N")
    found = placed(drawn(bars, brand=brand, width=440).svg, {"South quay", "2025", "2026"})
    assert (min(found["2025"], found["2026"]) > found["South quay"]) == beyond, found


def test_the_charts_own_tick_count_wins():
    chart = on_time().encode(y=alt.Y("on time:Q", scale={"zero": False}, axis=alt.Axis(tickCount=14)))
    assert len(numbers(drawn(chart, medium="slide", width=880, height=380).svg)) >= 12


def test_a_chart_that_listens_to_the_pointer_draws_without_a_problem():
    """Zooming and a legend that picks are for a live page; drawn as a picture, they are no problem."""
    pick = alt.selection_point(fields=["year"], bind="legend")
    chart = alt.Chart(data()).mark_point().encode(x="ships:Q", y="ships:Q", color="year:N").add_params(pick)
    chart = chart.interactive()
    assert drawn(chart).problems == ()


def test_the_same_chart_draws_the_same_bytes():
    assert drawn(CHARTS["a facet"]()).svg == drawn(CHARTS["a facet"]()).svg


def fills(svg: str) -> set[str]:
    return {value.upper() for value in re.findall(r'fill="(#[0-9a-fA-F]{6})"', svg)}


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_a_chart_takes_the_brands_colours_in_each_mode(mode):
    brand = tb.Brand.load()
    svg = drawn(CHARTS["a mark"](), mode=mode).svg
    series = brand.color("series", mode)
    assert {series[0].upper(), series[1].upper()} <= fills(svg)
    assert brand.color("text-muted", mode).upper() in fills(svg)  # axis labels


def test_the_charts_own_config_wins_where_it_sets_something():
    chart = CHARTS["a mark"]().configure_axis(labelColor="#123456")
    brand = tb.Brand.load()
    labels = {attributes.get("fill", "").upper() for text, attributes in texts(drawn(chart).svg) if "quay" in text}
    assert labels == {"#123456"}
    assert brand.color("series")[0].upper() in fills(drawn(chart).svg)  # the rest stays the brand's,
    assert f'stroke="{brand.color("border")}"'.upper() in drawn(chart).svg.upper()  # in the axis config too
    unset = {attributes.get("fill", "").upper() for text, attributes in texts(drawn(CHARTS["a mark"]()).svg)}
    assert brand.color("text-muted").upper() in unset


def test_an_axis_title_stands_further_below_its_labels_than_a_second_line_of_them_would():
    """Upright labels with the axis title under them: at a line's distance the title reads as more labels."""
    brand = tb.Brand.load()
    chart = alt.Chart(data()).mark_bar().encode(x="region:N", y="ships:Q")
    root = ElementTree.fromstring(drawn(chart, brand=brand).svg)  # noqa: S314  (our own output)
    tops: dict[str, float] = {}

    def visit(node: ElementTree.Element, y: float) -> None:
        for child in node:
            moved = y + sum(
                float(dy) for _, dy in re.findall(r"translate\(([-\d.]+),\s*([-\d.]+)\)", child.get("transform", ""))
            )
            if child.tag == f"{SVG}text":
                tops["".join(child.itertext())] = moved
            visit(child, moved)

    visit(root, 0)
    size = brand.style("chart").size
    line = size * (1 + brand.style("text").line_spacing)  # a second line of labels: one more line below
    assert tops["region"] - tops["North quay"] > line, tops


def test_text_set_below_the_minimum_is_one_problem_naming_the_chart():
    chart = CHARTS["a mark"]().properties(title="Ships per quay").configure_axis(labelFontSize=4)
    [problem] = drawn(chart).problems
    assert "minimum" in problem.what
    assert "Ships per quay" in problem.where


SPECS = {
    "at the top": {"data": {"url": "https://example.test/ships.csv"}, "mark": "bar"},
    "in a layer": {"layer": [{"data": {"url": "ships.json"}, "mark": "bar"}]},
    "in a lookup": {
        "data": {"values": ROWS},
        "transform": [{"lookup": "region", "from": {"data": {"url": "quays.csv"}, "key": "region"}}],
        "mark": "bar",
    },
}


@pytest.mark.parametrize("spec", SPECS.values(), ids=SPECS.keys())
def test_a_chart_reading_a_url_is_refused_when_it_is_given(spec):
    with pytest.raises(tb.InvalidError, match="url"):
        tb.figure(spec)


POINT = {"mark": "point", "encoding": {"x": {"field": "x", "type": "quantitative"}}}
MAP = {"mark": "geoshape", "projection": {"type": "equalEarth"}}
ONE = {"values": [{"x": 1, "y": 2}]}
MANY = 100_001
"""One row more than a chart may carry and make together."""


def json_text(count: int) -> str:
    """`count` rows as one line of JSON."""
    return "[" + ",".join(['{"x":1}'] * count) + "]"


def lines(count: int, *, end: str = "\n") -> str:
    """`count` lines of delimited text (a header and its rows), joined by `end`."""
    return end.join(["x", *["1"] * (count - 1)])


def named(text: str, read_as: dict[str, Any] | None = None) -> dict[str, Any]:
    """A chart whose data is the dataset `ships`, given as `text`, read in the format `read_as` its reference gives."""
    data = {"name": "ships"} | ({} if read_as is None else {"format": read_as})
    return {"datasets": {"ships": text}, "data": data, **POINT}


def inline(text: str, read_as: dict[str, Any] | None = None) -> dict[str, Any]:
    """A chart whose data is `text`, read in the format `read_as`."""
    return {"data": {"values": text} | ({} if read_as is None else {"format": read_as})} | POINT


ROWS_OVER = {
    "a sequence": ({"data": {"sequence": {"start": 0, "stop": 1e9, "as": "x"}}, **POINT}, "spec.data.sequence"),
    "a sequence of small steps": (
        {"data": {"sequence": {"start": 0, "stop": 1, "step": 1e-9}}, **POINT},
        "spec.data.sequence",
    ),
    "a sequence in a layer": (
        {"layer": [{"data": {"sequence": {"start": 0, "stop": 1e9}}, **POINT}]},
        "spec.layer[0].data.sequence",
    ),
    "a sequence ending in text": ({"data": {"sequence": {"start": 0, "stop": "1e9"}}, **POINT}, "spec.data.sequence"),
    "a sequence without an end": (
        {"data": {"sequence": {"start": 0, "stop": math.inf}}, **POINT},
        "spec.data.sequence",
    ),
    "rows given inline": ({"data": {"values": [{"x": 1}] * MANY}, **POINT}, "spec.data.values"),
    "rows of a named dataset": (
        {"datasets": {"ships": [{"x": 1}] * MANY}, "data": {"name": "ships"}, **POINT},
        "spec.datasets.ships",
    ),
    "layers under the limit each, over it together": (
        {"layer": [{"data": {"values": [{"x": 1}] * (MANY // 2 + 1)}, **POINT}] * 2},
        "spec.layer[0].data.values",
    ),
    "a sequence made in an expression": (
        {"data": ONE, "transform": [{"calculate": "sequence(0, 1e9)", "as": "s"}, {"flatten": ["s"]}], **POINT},
        "spec.transform[0].calculate",
    ),
    "a sequence made in an expression inside a predicate": (
        {"data": ONE, "transform": [{"filter": {"and": ["length(sequence(0, 1e9)) > 0"]}}], **POINT},
        "spec.transform[0].filter.and[0]",
    ),
    "a sequence beside a density of negative steps": (
        {
            "layer": [
                {"data": {"sequence": {"start": 0, "stop": 1e9}}, **POINT},
                {"data": ONE, "transform": [{"density": "x", "steps": -1e9}], **POINT},
            ]
        },
        "spec.layer[0].data.sequence",
    ),
    "an impute's keys": (
        {"data": ONE, "transform": [{"impute": "y", "key": "x", "keyvals": {"start": 0, "stop": 1e9}}], **POINT},
        "spec.transform[0].keyvals",
    ),
    "a density's steps": (
        {"data": ONE, "transform": [{"density": "x", "steps": 1e9}], **POINT},
        "spec.transform[0].steps",
    ),
    "a graticule's fine grid": ({"data": {"graticule": {"step": [1e-4, 1e-4]}}, **MAP}, "spec.data.graticule"),
    "a graticule's fine lines": ({"data": {"graticule": {"precision": 1e-6}}, **MAP}, "spec.data.graticule"),
    "a graticule's wide extent": (
        {"data": {"graticule": {"extent": [[-1e9, -90], [1e9, 90]]}}, **MAP},
        "spec.data.graticule",
    ),
}


@pytest.mark.parametrize(("spec", "where"), ROWS_OVER.values(), ids=ROWS_OVER.keys())
def test_a_chart_carrying_or_making_too_many_rows_is_refused_naming_where_when_it_is_given(spec, where):
    with pytest.raises(tb.InvalidError, match=re.escape(where)):
        tb.figure(spec)


TEXT_OVER = {
    "JSON text on one line": (inline(json_text(MANY)), "spec.data.values"),
    "JSON text given its format": (inline(json_text(MANY), {"type": "json"}), "spec.data.values"),
    "JSON text under a property": (
        inline('{"rows":' + json_text(MANY) + "}", {"property": "rows"}),
        "spec.data.values",
    ),
    "JSON text under a nested property": (
        inline('{"a":{"b":' + json_text(MANY) + "}}", {"type": "json", "property": "a.b"}),
        "spec.data.values",
    ),
    "JSON text in a layer": (
        {"layer": [{"data": {"values": json_text(MANY)}, **POINT}]},
        "spec.layer[0].data.values",
    ),
    "CSV text": (inline(lines(MANY), {"type": "csv"}), "spec.data.values"),
    "CSV text in lines ended by returns": (inline(lines(MANY, end="\r"), {"type": "csv"}), "spec.data.values"),
    "CSV text in lines ended by returns and feeds": (
        inline(lines(MANY, end="\r\n"), {"type": "csv"}),
        "spec.data.values",
    ),
    "TSV text": (inline(lines(MANY), {"type": "tsv"}), "spec.data.values"),
    "delimited text of a delimiter of its own": (
        inline(lines(MANY), {"type": "dsv", "delimiter": "|"}),
        "spec.data.values",
    ),
    "JSON text of a named dataset": (named(json_text(MANY)), "spec.datasets.ships"),
    "JSON text of a named dataset, under the property its reference gives": (
        named('{"rows":' + json_text(MANY) + "}", {"property": "rows"}),
        "spec.datasets.ships",
    ),
    "CSV text of a named dataset, in the format its reference gives": (
        named(lines(MANY), {"type": "csv"}),
        "spec.datasets.ships",
    ),
    "CSV text of a dataset named in a layer": (
        {
            "datasets": {"ships": lines(MANY)},
            "layer": [{"data": {"name": "ships", "format": {"type": "csv"}}, **POINT}],
        },
        "spec.datasets.ships",
    ),
    "a named dataset read in JSON by one reference and in CSV by another": (
        {
            "datasets": {"ships": json_text(MANY)},
            "layer": [
                {"data": {"name": "ships", "format": {"type": "csv"}}, **POINT},
                {"data": {"name": "ships"}, **POINT},
            ],
        },
        "spec.datasets.ships",
    ),
}


@pytest.mark.parametrize(("spec", "where"), TEXT_OVER.values(), ids=TEXT_OVER.keys())
def test_a_chart_given_more_rows_than_it_may_carry_as_text_is_refused_naming_where(spec, where):
    with pytest.raises(tb.InvalidError, match=f"{re.escape(where)}; a chart takes at most"):
        tb.figure(spec)


ROWS_WITHIN = {
    "the most rows a chart may carry": {"data": {"values": [{"x": 1}] * (MANY - 1)}, "mark": "bar"},
    "rows whose columns have a generator's or an expression's names": {
        "data": {"values": [{"x": n, "density": 4.1, "steps": 9000, "filter": "sequence(1)"} for n in range(20)]},
        **POINT,
    },
    "an impute's keys": {"data": ONE, "transform": [{"impute": "y", "key": "x", "keyvals": {"stop": 10}}], **POINT},
    "a density's steps": {
        "data": ONE,
        "transform": [{"density": "x", "steps": 500}],
        "mark": "line",
        "encoding": {"x": {"field": "value", "type": "quantitative"}},
    },
    "a graticule": {"data": {"graticule": {"step": [15, 15], "precision": 1}}, **MAP},
}


TEXT_WITHIN = {
    "JSON text of the most rows": inline(json_text(MANY - 1)),
    "JSON text under a property": inline('{"rows":' + json_text(MANY - 1) + "}", {"property": "rows"}),
    "JSON text under a property, beside more rows than may be carried": inline(
        '{"rows":[{"x":1}],"other":' + json_text(MANY) + "}", {"property": "rows"}
    ),
    "CSV text of the most rows": inline(lines(MANY - 1), {"type": "csv"}),
    "TSV text of the most rows": inline(lines(MANY - 1, end="\r\n"), {"type": "tsv"}),
    "JSON text of a named dataset": named(json_text(MANY - 1)),
    "CSV text of a named dataset, in the format its reference gives": named(lines(MANY - 1), {"type": "csv"}),
}


@pytest.mark.parametrize("spec", TEXT_WITHIN.values(), ids=TEXT_WITHIN.keys())
def test_a_chart_given_its_rows_as_text_is_taken_up_to_the_rows_a_chart_may_carry(spec):
    tb.figure(spec)


@functools.cache
def geometry(number: int) -> dict[str, Any]:
    """A TopoJSON point with `number` as its property `n`."""
    return {"type": "Point", "coordinates": [10, 20], "properties": {"n": number}}


@functools.cache
def feature(number: int) -> dict[str, Any]:
    """A GeoJSON point feature with `number` as its property `n` (one object for each number, so a collection of a
    hundred thousand holds pointers: they are built when the tests are collected, by every worker)."""
    return {"type": "Feature", "properties": {"n": number}, "geometry": {"type": "Point", "coordinates": [10, 20]}}


def collection(numbers: Sequence[int]) -> dict[str, Any]:
    """A GeoJSON FeatureCollection of the features `numbers` number."""
    return {"type": "FeatureCollection", "features": [feature(number) for number in numbers]}


def topology(numbers: Sequence[int]) -> dict[str, Any]:
    """A TopoJSON topology of two objects: `cells`, a collection of the point geometries `numbers` number (each with
    its number as the property `n`), and `lone`, one point."""
    cells = {"type": "GeometryCollection", "geometries": [geometry(number) for number in numbers]}
    return {
        "type": "Topology",
        "arcs": [],
        "objects": {"cells": cells, "lone": {"type": "Point", "coordinates": [10, 20]}},
    }


def geo(data: dict[str, Any]) -> dict[str, Any]:
    """A map of `data`."""
    return {"data": data, **MAP}


def cells(read_as: dict[str, Any] | None = None) -> dict[str, Any]:
    """The format that reads the topology `topology` makes: its `cells` as features."""
    return {"type": "topojson", "feature": "cells"} | (read_as or {})


GEO_OVER = {
    "a FeatureCollection": (geo({"values": collection([0] * MANY)}), "spec.data.values"),
    "a FeatureCollection given its format": (
        geo({"values": collection([0] * MANY), "format": {"type": "json"}}),
        "spec.data.values",
    ),
    "a FeatureCollection as text": (geo({"values": json.dumps(collection([0] * MANY))}), "spec.data.values"),
    "a FeatureCollection under a property": (
        geo({"values": {"map": collection([0] * MANY)}, "format": {"property": "map"}}),
        "spec.data.values",
    ),
    "a FeatureCollection in a layer": (
        {"layer": [geo({"values": collection([0] * MANY)})]},
        "spec.layer[0].data.values",
    ),
    "a FeatureCollection of a named dataset": (
        {"datasets": {"map": collection([0] * MANY)}, "data": {"name": "map"}, **MAP},
        "spec.datasets.map",
    ),
    "a FeatureCollection beside the rows that tip it over": (
        {"layer": [geo({"values": collection([0] * (MANY - 1))}), {"data": {"values": [{"x": 1}]}, **POINT}]},
        "spec.layer[0].data.values",
    ),
    "a topology's features": (geo({"values": topology([0] * MANY), "format": cells()}), "spec.data.values"),
    "a topology's features as text": (
        geo({"values": json.dumps(topology([0] * MANY)), "format": cells()}),
        "spec.data.values",
    ),
    "a topology's features under a property": (
        geo({"values": {"map": topology([0] * MANY)}, "format": cells({"property": "map"})}),
        "spec.data.values",
    ),
    "a topology's features, its mesh named too": (
        geo({"values": topology([0] * MANY), "format": cells({"mesh": "lone"})}),
        "spec.data.values",
    ),
    "a topology of a named dataset, in the format its reference gives": (
        {"datasets": {"map": topology([0] * MANY)}, "data": {"name": "map", "format": cells()}, **MAP},
        "spec.datasets.map",
    ),
}


@pytest.mark.parametrize(("spec", "where"), GEO_OVER.values(), ids=GEO_OVER.keys())
def test_a_chart_given_a_map_of_more_features_than_it_may_carry_is_refused_naming_where(spec, where):
    with pytest.raises(tb.InvalidError, match=f"{re.escape(where)}; a chart takes at most"):
        tb.figure(spec)


GEO_WITHIN = {
    "a FeatureCollection of the most features": geo({"values": collection([0] * (MANY - 1))}),
    "a FeatureCollection of the most features, as text": geo({"values": json.dumps(collection([0] * (MANY - 1)))}),
    "a FeatureCollection of no feature": geo({"values": collection([])}),
    "a Feature": geo({"values": collection([0])["features"][0]}),
    "a bare geometry": geo({"values": {"type": "Point", "coordinates": [10, 20]}}),
    "a topology of the most features": geo({"values": topology([0] * (MANY - 1)), "format": cells()}),
    "a topology's mesh, however many its features": geo(
        {"values": topology([0] * MANY), "format": {"type": "topojson", "mesh": "cells"}}
    ),
    "a topology's one geometry, beside a collection of many": geo(
        {"values": topology([0] * MANY), "format": {"type": "topojson", "feature": "lone"}}
    ),
}


@pytest.mark.parametrize("spec", GEO_WITHIN.values(), ids=GEO_WITHIN.keys())
def test_a_chart_given_a_map_of_the_features_a_chart_may_carry_is_taken(spec):
    tb.figure(spec)


@pytest.mark.parametrize(
    ("format_", "message"),
    [
        pytest.param({"type": "topojson"}, "feature or mesh", id="neither a feature nor a mesh named"),
        pytest.param({"type": "topojson", "feature": "towns"}, "no TopoJSON object 'towns'", id="no such object"),
        pytest.param(
            {"type": "topojson", "mesh": "towns"}, "no TopoJSON object 'towns'", id="no such object for a mesh"
        ),
    ],
)
def test_a_chart_read_as_topojson_without_the_object_it_names_is_refused_naming_where(format_, message):
    with pytest.raises(tb.InvalidError, match=rf"spec\.data\.values.*{message}"):
        tb.figure(geo({"values": topology([0, 1]), "format": format_}))


N_TABLE = (("n",), (("0",), ("1",)))
XY_TABLE = (("x", "y"), (("1", "a"), ("3", "b")))
TABLES = {
    "rows": ({"data": {"values": [{"x": 1, "y": "a"}, {"x": 3, "y": "b"}]}, **POINT}, XY_TABLE),
    "JSON text": (inline('[{"x": 1, "y": "a"}, {"x": 3, "y": "b"}]'), XY_TABLE),
    "JSON text under a property": (
        inline('{"rows": [{"x": 1}, {"x": 3}]}', {"property": "rows"}),
        (("x",), (("1",), ("3",))),
    ),
    "CSV text": (inline("x,y\n1,a\n3,b", {"type": "csv"}), XY_TABLE),
    "CSV text ended by returns, a quoted comma": (
        inline('x,y\r1,"a,b"\r3,c', {"type": "csv"}),
        (("x", "y"), (("1", "a,b"), ("3", "c"))),
    ),
    "TSV text": (inline("x\ty\n1\ta\n3\tb", {"type": "tsv"}), XY_TABLE),
    "delimited text of a delimiter of its own": (
        inline("x|y\n1|a", {"type": "dsv", "delimiter": "|"}),
        (("x", "y"), (("1", "a"),)),
    ),
    "CSV text of a named dataset": (named("x,y\n1,a\n3,b", {"type": "csv"}), XY_TABLE),
    "a FeatureCollection, by its features' properties": (geo({"values": collection([0, 1])}), N_TABLE),
    "a FeatureCollection as text": (geo({"values": json.dumps(collection([0, 1]))}), N_TABLE),
    "a FeatureCollection under a property": (
        geo({"values": {"map": collection([0, 1])}, "format": {"property": "map"}}),
        N_TABLE,
    ),
    "a topology's features, by their properties": (geo({"values": topology([0, 1]), "format": cells()}), N_TABLE),
    "a topology of a named dataset": (
        {"datasets": {"map": topology([0, 1])}, "data": {"name": "map", "format": cells()}, **MAP},
        N_TABLE,
    ),
}


@pytest.mark.parametrize(("spec", "table"), TABLES.values(), ids=TABLES.keys())
def test_a_chart_gives_the_values_it_carries_as_a_table_whatever_form_they_are_given_in(spec, table):
    data = drawn(spec).data
    assert (data.columns, data.rows) == table


@pytest.mark.parametrize(
    "spec",
    [
        pytest.param(geo({"values": {**collection([0])["features"][0], "properties": None}}), id="a Feature with none"),
        pytest.param(
            geo({"values": topology([0]), "format": {"type": "topojson", "mesh": "cells"}}), id="a topology's mesh"
        ),
    ],
)
def test_a_chart_whose_data_has_no_values_to_show_gives_no_table(spec):
    assert drawn(spec).data is None


@pytest.mark.parametrize(
    "spec",
    [
        pytest.param(inline('[{"x": 1}, {"x": 3}]'), id="JSON text"),
        pytest.param(inline("x\n1\n3", {"type": "csv"}), id="CSV text"),
    ],
)
def test_a_chart_given_its_rows_as_text_is_drawn(spec):
    assert drawn(spec).problems == ()


@pytest.mark.parametrize(
    ("spec", "where"),
    [
        pytest.param(inline("x\n1\n3"), "spec.data.values", id="CSV text with no format"),
        pytest.param(named("[{"), "spec.datasets.ships", id="a named dataset cut short"),
    ],
)
def test_a_chart_given_text_that_is_not_the_json_it_is_read_as_is_refused_naming_where(spec, where):
    with pytest.raises(tb.InvalidError, match=rf"{re.escape(where)} is not JSON"):
        tb.figure(spec)


def test_a_chart_whose_data_is_read_by_a_format_that_is_not_an_object_is_refused_naming_where():
    with pytest.raises(tb.InvalidError, match=r"spec\.data\.values is read by the format 'csv'"):
        tb.figure({"data": {"values": "x\n1", "format": "csv"}, **POINT})


@pytest.mark.parametrize("spec", ROWS_WITHIN.values(), ids=ROWS_WITHIN.keys())
def test_a_chart_within_the_rows_a_chart_may_carry_and_make_is_drawn(spec):
    assert drawn(spec).problems == ()


def test_a_sequence_draws_a_mark_for_each_number_from_its_start_up_to_its_stop():
    svg = drawn({"data": {"sequence": {"start": 3, "stop": 50, "step": 2, "as": "x"}}, **POINT}).svg
    points = ElementTree.fromstring(svg).iterfind(f".//{SVG}path[@aria-roledescription='point']")  # noqa: S314  (our own output)
    assert [point.get("aria-label") for point in points] == [f"x: {number}" for number in range(3, 50, 2)]


class Frame:
    """A table of columns that turns into a dict of them, as a pandas DataFrame does."""

    def to_dict(self) -> dict[str, Any]:
        return {"region": {0: "North quay"}, "ships": {0: 140}}


@pytest.mark.parametrize(
    "source",
    [pytest.param(Frame(), id="rows of values"), pytest.param({"region": "North quay"}, id="a dict with no view")],
)
def test_what_is_not_a_chart_is_not_taken_for_one(source):
    with pytest.raises(TypeError, match=r"table\(rows\)"):
        tb.figure(source)


def charted() -> tb.Report:
    """A report with a matplotlib figure (a line and a band, clipped to its axes) and a Vega-Lite chart, made anew."""
    fig, ax = tb.chart()
    ax.plot([1, 2, 3], [120, 180, 260], label="p95")
    ax.fill_between([1, 2, 3], [100, 150, 220], [140, 210, 300], alpha=0.2)
    report = tb.Report("Load")
    report.add(fig, CHARTS["a mark"]())
    return report


@pytest.mark.parametrize("suffix", [".pdf", ".svg", ".html", ".docx"])
def test_the_same_charts_saved_twice_give_the_same_bytes(suffix, tmp_path):
    for run in ("one", "two"):
        charted().save(tmp_path / run / f"r{suffix}")
    digests = {
        run: {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in (tmp_path / run).iterdir()}
        for run in ("one", "two")
    }
    assert digests["one"]
    assert digests["one"] == digests["two"]


def test_a_document_takes_a_chart_as_it_is(tmp_path, pdf_text):
    chart = CHARTS["a mark"]()
    report = tb.Report("Ships")
    report.add(chart, tb.columns(chart.properties(title="Ships per quay"), "Two quays, two years."))
    assert report.save(tmp_path / "ships.pdf") == []
    text = pdf_text(tmp_path / "ships.pdf")
    assert all(name in text for name in [*NAMES, "Ships per quay"]), text


def plotted() -> tuple[Any, Any]:
    """A `tb.chart()` figure: two series drawn with seaborn, a title and axis labels."""
    fig, ax = tb.chart()
    data = {"load": [1, 2, 3, 1, 2, 3], "p95": [120, 180, 260, 110, 150, 210], "build": ["old"] * 3 + ["new"] * 3}
    sns.lineplot(data=data, x="load", y="p95", hue="build", ax=ax)
    ax.set_title("p95 under load")
    ax.set_xlabel("requests a second")
    return fig, ax


PLOT_WORDS = ["p95 under load", "requests a second", "old", "new"]


def a_plot_titled(title: str) -> Any:
    fig, ax = plotted()
    ax.set_title(title)
    return fig


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda title: CHARTS["a mark"]().properties(title=title), id="a Vega-Lite chart"),
        pytest.param(a_plot_titled, id="a matplotlib figure"),
    ],
)
def test_chart_text_the_brands_fonts_cannot_draw_is_a_problem_naming_its_characters(make):
    """Figtree has no CJK: Typst draws such text as empty boxes, falling back to no other font."""
    assert drawn(make("Ships per quay")).problems == ()
    [problem] = drawn(make("群れ per quay")).problems
    assert problem.what == "characters the brand's fonts lack"
    assert "'群', 'れ'" in problem.why


def a_plot_in(brand: tb.Brand, title: str) -> Any:
    fig, ax = tb.chart(brand=brand)
    ax.plot([1, 2, 3], [120, 180, 260])
    ax.set_title(title)
    return fig


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda brand, title: CHARTS["a mark"]().properties(title=title), id="a Vega-Lite chart"),
        pytest.param(a_plot_in, id="a matplotlib figure"),
    ],
)
def test_chart_text_whose_font_lacks_a_character_another_brand_font_has_gets_only_that_character_from_it(
    make, arrow_kit, tmp_path, font_runs
):
    """The original case: "◆ In place" in a chart, which the body font lacks and the mono has, came out wholly in the
    mono in the PDF and the PNG. Here the body font (Lexend) lacks "→" and the mono (Figtree) has it: only the arrow
    is drawn in the mono, the words in the body font."""
    assert drawn(make(arrow_kit, "→ Ships per quay"), brand=arrow_kit).problems == ()
    report = tb.Report("T", brand=arrow_kit)
    report.add(tb.figure(make(arrow_kit, "→ Ships per quay")))
    assert report.save(tmp_path / "r.pdf") == []
    runs = font_runs(tmp_path / "r.pdf")
    [arrow] = {font for font, text in runs if "→" in text}
    [words] = {font for font, text in runs if "Ships" in text}
    assert arrow != words
    assert not [text for _, text in runs if "→" in text and "Ships" in text]


@pytest.mark.parametrize("given", [lambda fig, ax: fig, lambda fig, ax: ax], ids=["the figure", "its axes"])
def test_a_matplotlib_figure_is_drawn_with_its_text_as_text_in_the_brands_font(given, tmp_path, pdf_text):
    report = tb.Report("Load")
    report.add(given(*plotted()))
    assert report.save(tmp_path / "load.pdf") == []
    assert all(word in pdf_text(tmp_path / "load.pdf") for word in PLOT_WORDS)
    shown = texts(drawn(plotted()[0]).svg)
    assert all(any(word == text for text, _ in shown) for word in PLOT_WORDS)
    assert {attributes["font-family"] for _, attributes in shown} == {tb.Brand.load().font("body").family}


def test_a_figure_made_for_another_brand_is_one_problem_naming_its_font(light_only_kit, tmp_path):
    """Typst draws text in a font the brand lacks in a fallback font, without a word: the figure says so, once."""
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit"))
    fig, _ = plotted()  # made with the default brand: its text is Figtree, which this kit does not have
    [problem] = drawn(fig, brand=kit).problems
    assert problem.what == "text in a font the brand does not have"
    assert "Figtree" in problem.why
    assert "tb.chart(brand=" in problem.why


def test_a_figure_made_for_the_documents_brand_has_no_such_problem(light_only_kit, tmp_path):
    kit = tb.Brand.load(light_only_kit(tmp_path / "kit"))
    fig, _ = tb.chart(brand=kit)
    assert drawn(fig, brand=kit).problems == ()


def test_a_matplotlib_figure_is_drawn_as_wide_as_its_place_and_kept_as_it_was():
    fig, _ = plotted()
    size = tuple(fig.get_size_inches())
    for medium, width in [("page", 440), ("slide", 600)]:
        root = ElementTree.fromstring(drawn(fig, medium=medium, width=width).svg)  # noqa: S314  (our own output)
        assert root.get("width") == f"{width:g}pt"
        height = float((root.get("viewBox") or "").split()[3])
        assert all(float(text.get("y") or 0) < height for text in root.iter(f"{SVG}text"))  # every label inside
    assert tuple(fig.get_size_inches()) == size
    assert drawn(fig).svg == drawn(fig).svg


def test_a_matplotlib_figure_holding_a_lambda_is_drawn(tmp_path):
    """The original case: a secondary axis converting with lambdas, which cannot be pickled, was `AttributeError: Can't
    get local object`."""
    fig, ax = tb.chart()
    ax.plot([1, 2, 3], [1, 4, 9])
    ax.secondary_xaxis("top", functions=(lambda x: 2 * cast(Any, x), lambda x: cast(Any, x) / 2))
    report = tb.Report("Reproduction", layout="report-plain")
    report.add("## A section", tb.figure(fig, caption="A caption.", label="fig:x"))
    assert report.save(tmp_path / "x.pdf", tmp_path / "x.png") == []
    assert drawn(fig).svg == drawn(fig).svg


def test_a_matplotlib_figure_that_cannot_be_copied_is_refused_naming_its_caption_and_the_cause():
    fig, ax = tb.chart()
    ax.plot([1, 2, 3], [1, 4, 9])
    cast(Any, ax).guard = threading.Lock()  # an attribute no copy can take
    block = tb.figure(fig, caption="Stress over time")
    with pytest.raises(tb.errors.InvalidError, match=r"(?s)'Stress over time'.*lock"):
        block.source.draw(tb.Brand.load(), "light", "page", 440, None)


def test_a_matplotlib_figure_takes_each_modes_colours():
    brand = tb.Brand.load()
    fig, _ = plotted()
    light, dark = (fills(drawn(fig, mode=mode).svg) for mode in ("light", "dark"))
    assert brand.color("text").upper() in light
    assert brand.color("text", "dark").upper() in dark
    assert brand.color("text").upper() not in dark
    assert brand.color("series", "dark")[0].upper() in dark.union(
        value.upper() for value in re.findall(r"stroke: (#[0-9a-fA-F]{6})", drawn(fig, mode="dark").svg)
    )


def test_a_chart_carries_its_spec_for_a_live_page():
    svg = drawn(CHARTS["a mark"]()).svg
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    assert root.get("data-live") == "vega-lite"
    [metadata] = root.iter(f"{SVG}metadata")
    spec = json.loads(metadata.text or "")
    assert spec["mark"]["type"] == "bar"
    assert spec["width"] == 440
    assert "$schema" not in spec


class Tables(HTMLParser):
    """The tables of an HTML page inside `.chart-data`, each as its caption and its rows of cell text (the header
    first), and whether `.chart-data` is reached by Tab."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, list[list[str]]]] = []
        self.focusable: list[bool] = []
        self.depth = 0  # inside a .chart-data element while above 0
        self.cell: list[str] | None = None
        self.caption: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        named = dict(attrs)
        if self.depth == 0 and named.get("class") == "chart-data":
            self.focusable.append(named.get("tabindex") == "0")
            self.found.append(("", []))
            self.depth = 1
        elif self.depth:
            self.depth += tag != "br"
            if tag == "tr":
                self.found[-1][1].append([])
            elif tag in ("td", "th"):
                self.cell = []
            elif tag == "caption":
                self.caption = []

    def handle_endtag(self, tag: str) -> None:
        if not self.depth:
            return
        self.depth -= 1
        if tag in ("td", "th") and self.cell is not None:
            self.found[-1][1][-1].append("".join(self.cell))
            self.cell = None
        elif tag == "caption" and self.caption is not None:
            self.found[-1] = ("".join(self.caption), self.found[-1][1])
            self.caption = None

    def handle_data(self, data: str) -> None:
        for part in (self.cell, self.caption):
            if part is not None:
                part.append(data)


def chart_tables(path: Path) -> Tables:
    tables = Tables()
    tables.feed(path.read_text(encoding="utf-8"))
    return tables


BARS = {"mark": "bar", "title": "Ships per quay", "encoding": {"x": {"field": "region", "type": "nominal"}}}


@pytest.mark.parametrize(
    "spec",
    [BARS | {"data": {"values": ROWS}}, BARS | {"data": {"name": "quays"}, "datasets": {"quays": ROWS}}],
    ids=["values in the spec", "named datasets (Altair's for a data frame)"],
)
@pytest.mark.parametrize("kind", ["report", "deck"])
def test_a_live_charts_values_are_a_table_the_keyboard_reaches(tmp_path, spec, kind):
    """The rows of the table are the chart's data, by an oracle of their own (`ROWS`); the caption its title."""
    chart = tb.figure(spec)
    if kind == "report":
        report = tb.Report("Ships")
        report.add(chart)
        assert report.save(tmp_path / "ships.html") == []
    else:
        deck = tb.Deck("Ships")
        deck.slide("Ships per quay", chart)
        assert deck.save(tmp_path / "ships.html") == []
    tables = chart_tables(tmp_path / "ships.html")
    [(caption, rows)] = tables.found
    assert tables.focusable == [True]
    assert caption == "Ships per quay"
    assert rows == [["region", "ships", "year"], *([row["region"], str(row["ships"]), row["year"]] for row in ROWS)]
    assert all("http" not in cell for row in rows for cell in row)


class Sketch:
    """A figure of the caller's own that gives no values: a drawing only."""

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        del brand, mode, medium, height_pt
        return tb.Drawing(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="20pt"/>')


def test_a_figure_without_data_has_no_table(tmp_path):
    report = tb.Report("Sketch")
    report.add(tb.figure(Sketch()))
    report.save(tmp_path / "sketch.html")
    assert chart_tables(tmp_path / "sketch.html").found == []


def test_chart_names_the_types_it_returns_as_matplotlibs_own():
    returned = inspect.signature(tb.chart).return_annotation
    assert "matplotlib.figure.Figure" in returned
    assert "Plotted" not in returned  # the reference showed tabard's private alias


def test_a_chart_figure_can_be_cleared_and_split_into_panels_as_the_docs_say(tmp_path):
    fig, _ = tb.chart()
    fig.clf()
    left, right = fig.subplots(1, 2)
    left.plot([1, 2], [3, 4])
    right.plot([1, 2], [4, 3])
    report = tb.Report("Panels")
    report.add(tb.figure(fig, caption="Two panels"))
    assert report.save(tmp_path / "panels.pdf") == []


def panels(title: str) -> Any:
    """A `tb.chart()` figure of two panels, the right one titled `title`."""
    fig, _ = tb.chart()
    fig.clf()
    left, right = fig.subplots(1, 2)
    left.plot([1, 2, 3], [3, 1, 2])
    right.hist([1, 2, 2, 3, 3, 3])
    left.set_title("(a) rate")
    right.set_title(title)
    return fig


@pytest.mark.parametrize(
    ("title", "problems"),
    [
        pytest.param("(b) product", [], id="a title that fits its panel"),
        pytest.param("(b) scatter of the product of the rate and the life", [CUT_OFF], id="a title wider than it"),
    ],
)
def test_text_that_runs_out_of_a_matplotlib_figure_is_one_problem_as_the_svg_cuts_it(title, problems):
    drawing = drawn(panels(title), medium="slide", width=330, height=250)
    assert [problem.what for problem in drawing.problems if problem.what == CUT_OFF] == problems


def long_ylabel() -> Any:
    """The original case: two short panels, the left one with a y label longer than the figure is tall."""
    fig, _ = tb.chart()
    width = fig.get_size_inches()[0]
    fig.clf()
    fig.set_size_inches(width, 0.3 * width)
    left, right = fig.subplots(1, 2)
    left.plot([1, 2, 3], [1, 4, 9])
    left.set_ylabel("Steady start-of-dwell stress over the bulk yield stress of the section")
    right.plot([1, 2, 3], [9, 4, 1])
    return fig


@pytest.mark.parametrize(
    ("fig", "named"),
    [
        pytest.param(
            long_ylabel,
            r'y label "Steady start-of-dwell…" lies \d+ pt past its top edge and \d+ pt past its bottom edge',
            id="a y label",
        ),
        pytest.param(
            lambda: panels("(b) scatter of the product of the rate and the life"),
            r'title "\(b\) scatter of the…" lies \d+ pt past its right edge',
            id="a title",
        ),
    ],
)
def test_the_text_that_runs_out_of_a_matplotlib_figure_is_named_with_the_edge(fig, named):
    drawing = drawn(fig(), medium="slide", width=330, height=250)
    [problem] = [problem for problem in drawing.problems if problem.what == CUT_OFF]
    assert re.search(named, problem.why)


def keyed(place: str) -> Any:
    """The original case: a two-entry key under the plot, as an axes legend (`axes`) or as the figure's (`figure`)."""
    fig, ax = tb.chart()
    width = fig.get_size_inches()[0]
    fig.set_size_inches(width, 0.5 * width)
    ax.plot([1, 2, 3], [1, 4, 9])
    ax.set_xlabel("An x label")
    key = [Line2D([], [], linestyle=":", label="short"), Line2D([], [], linestyle="--", label="long")]
    if place == "axes":
        ax.legend(handles=key, title="A key", loc="upper center", bbox_to_anchor=(0.5, -0.45), ncol=2)
    else:
        fig.legend(handles=key, title="A key", loc="outside lower center", ncol=2)
    return fig


def test_an_axes_legend_below_the_plot_that_is_cut_off_is_named_with_the_figure_legend_that_is_not():
    [problem] = drawn(keyed("axes")).problems
    assert problem.what == CUT_OFF
    assert problem.why.startswith('legend "A key" lies ')
    assert 'fig.legend(..., loc="outside lower center")' in problem.why
    assert drawn(keyed("figure")).problems == ()


def labelled(texts: Sequence[tuple[float, float, str]], key: str | None) -> Any:
    """A line, `texts` set in its axes (x, y of their top and the words), and a key in the corner `key` names."""
    fig, ax = tb.chart()
    ax.plot([1, 2, 3], [1, 4, 9], label="a curve")
    for x, y, words in texts:
        ax.text(x, y, words, va="top")
    if key:
        ax.legend(loc=cast(Any, key))
    return fig


@pytest.mark.parametrize(
    ("texts", "key", "named"),
    [
        pytest.param(
            [(1.5, 5, "first label"), (1.5, 5.3, "second label")],
            None,
            ['text "first label" on text "second label"'],
            id="a text over a text",
        ),
        pytest.param(
            [(1.1, 8.9, "a label under the key")],
            "upper left",
            ['text "a label under the key" on legend'],
            id="a text under a key",
        ),
        pytest.param([(1.5, 5, "first label"), (1.5, 7, "second label")], None, [], id="two texts apart"),
        pytest.param([(1.5, 4, "a label away from the key")], "upper left", [], id="a text away from the key"),
    ],
)
def test_texts_and_a_legend_drawn_over_each_other_in_a_matplotlib_figure_are_a_problem_naming_both(texts, key, named):
    problems = drawn(labelled(texts, key)).problems
    assert [problem.what for problem in problems] == [TEXT_ON_TEXT] * len(named)
    assert all(words in problem.why for words, problem in zip(named, problems, strict=True))
