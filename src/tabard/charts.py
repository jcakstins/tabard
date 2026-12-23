"""Charts in the brand: a Vega-Lite chart (an Altair chart, or its spec as a dict) and, as the escape hatch, a
matplotlib or seaborn figure made after `chart()`, each drawn for the place it lands in.

    import altair as alt
    bars = alt.Chart(rows).mark_bar().encode(x="orders:Q", y="region:N")
    r.add(tb.figure(bars, caption="Orders by region"))

    fig, ax = tb.chart()                        # matplotlib, in the brand's style
    ax.plot(weeks, visits, label="visits")
    r.add(tb.figure(fig, caption="Visits a week"))

A chart says what it shows; the brand's `[chart]` style says how it looks. The brand goes in as the chart's Vega-Lite
config, under the chart's own (what the chart sets itself wins), and tabard sizes the chart to its place: the chart's
width and background are tabard's. Vega draws it (through `engine`) with the widths Typst sets its text at; an HTML page
draws the same chart live with the same Vega (tooltips, legends, zoom, where the chart asks for them). A matplotlib
figure is drawn as SVG with its text as text, static everywhere.

Dependency direction: the describe layer, below `blocks` (which turns a chart into a figure with `as_figure`). It
imports `drawing`, `brand`, `engine`, `webfonts` (a generic family), `errors` and `problems`.
"""

import csv
import functools
import io
import json
import math
import re
import textwrap
import warnings
import xml.etree.ElementTree as ElementTree
from collections.abc import Iterator, Mapping, Sequence
from copy import Error as CopyError
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Protocol, cast
from xml.sax.saxutils import escape

from . import engine, webfonts
from .brand import ROLES, Brand, ChartStyle
from .drawing import DataTable, Drawing, Figure
from .errors import ExtraError, InvalidError, missing
from .problems import BELOW_MINIMUM, CUT_OFF, EDGE, TEXT_ON_TEXT, UNCOVERED, Problem, shared, too_small

if TYPE_CHECKING:
    import matplotlib.figure
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure as Plotted
    from matplotlib.typing import RcKeyType

__all__ = ["Chart", "Plot", "Spec", "VegaLite", "as_figure", "chart"]

VIEWS = ("mark", "layer", "facet", "hconcat", "vconcat", "concat", "repeat")
"""The keys of a Vega-Lite view: a spec holds one of them."""
FACETS = ("row", "column", "facet")
"""The encoding channels that make a chart of a mark a grid of charts."""
FIT_X_NOTE = 'Dropping "fit-y" because spec has discrete height.'
"""What Vega-Lite 6.4.1 says when a chart fitted to its width alone has a height of steps (a row per category): what
tabard asks of it on a page, not a problem."""
PROBES = (0.25, 0.5)
"""The cell widths, as shares of its place's width, a chart sized by its cells is drawn at first: its width grows in
proportion to them, so the two drawings give the cell width that fills the place."""
OWNED = ("width", "height", "autosize", "background", "$schema")
"""What tabard decides for every chart: its size (a chart on a page keeps its own height), its ground (transparent: the
page's shows) and its schema (a link to the web, which a document never loads)."""
CELLS = ("continuousWidth", "continuousHeight", "discreteWidth", "discreteHeight")
"""The cell sizes of a chart's config, which tabard decides too (Altair's own theme sets the first two to 300)."""
LIVE = Path(__file__).parent / "js" / "chart-live.js"
"""The script that draws a page's charts live, with the scripts of `engine.chart_scripts()` before it."""
SIZE = re.compile(r'width="([0-9.]+)" height="([0-9.]+)" viewBox="[^"]*"')
FONT_SIZE = re.compile(r'font-size="([0-9.]+)px"')


class Spec(Protocol):
    """Anything that gives its Vega-Lite spec as a dict: an Altair chart."""

    def to_dict(self) -> dict[str, Any]:
        """The chart's Vega-Lite spec."""
        ...


type Chart = Spec | Mapping[str, Any] | Plotted | Axes
"""What a document takes as a chart: an Altair chart, a Vega-Lite spec as a dict, a matplotlib figure or its axes (a
seaborn grid gives its figure as `grid.figure`)."""
PLOTTERS = ("matplotlib", "seaborn")
"""The packages whose figures a document takes as matplotlib figures, known by the module of their type: tabard never
imports them for that."""


def as_figure(source: object, *, caption: str | None = None) -> Figure | None:
    """`source` as a figure when it is a chart: a matplotlib figure, its axes or a seaborn grid (asked first: a
    matplotlib figure has a `draw` of its own), an Altair chart (anything whose `to_dict()` gives a Vega-Lite spec) or a
    Vega-Lite spec as a dict, checked now. `caption` names a matplotlib figure in the message of a refusal.

    Returns:
        The figure, or None when `source` is not a chart (a DataFrame's `to_dict()` holds no view).

    Raises:
        InvalidError: the chart reads data from a URL, carries and makes more than `ROWS` rows (text data by its
            format's rows, a map by its features), has text that is not the JSON its format reads, reads a TopoJSON
            object its data lacks, or calls `sequence()` in an expression.
        TypeError: the spec holds a value JSON cannot carry.
    """
    if type(source).__module__.partition(".")[0] in PLOTTERS:
        return Plot(
            cast("Plotted", getattr(source, "figure", source)), caption
        )  # an axes or a seaborn grid: its figure
    to_dict = getattr(source, "to_dict", None)
    spec = to_dict() if callable(to_dict) else source
    if not isinstance(spec, Mapping) or not any(key in spec for key in VIEWS):
        return None
    return VegaLite(spec)


def _json(value: object) -> object:
    """A value JSON cannot carry as JSON can: a date or a time in ISO 8601, a NumPy number as its Python number."""
    if isinstance(value, date | datetime | time):
        return value.isoformat()
    item = getattr(value, "item", None)
    if callable(item):
        return item()
    raise TypeError(f"a chart spec holds {type(value).__name__} {value!r}, which a chart cannot carry")


ROWS = 100_000
"""The most rows a chart may carry and make, all its parts together: its data's rows (`values`, `datasets`; a map's
features, or the geometries of the TopoJSON object it reads) and what its generators make (a `sequence`, an `impute`'s
`keyvals`, a `density`'s steps, a `graticule`'s points). Vega holds rows in tables V8 cannot grow at will, and V8 ends
the whole process, Python with it, when one outgrows it (measured: each of those generators asked for 1e9 ended it in 5
to 25 s). 1e5 rows draw as points in 3 to 5 s and 0.65 GB: more than a chart can show, well within what V8 holds."""
EXPRESSIONS = ("calculate", "filter", "expr", "test", "signal", "update")
"""The keys whose text, at any depth (a predicate's `and`, `or`, `not`), is a Vega expression. One that calls
`sequence()` is refused: the rows it makes cannot be counted before it runs (a `data` sequence can)."""
SEQUENCE_CALL = re.compile(r"\bsequence\s*\(")
DELIMITED = ("csv", "tsv", "dsv")
"""The `format.type`s of inline text with one row to a line (the first line, the columns, counted as one); any other
inline text is JSON, Vega-Lite's default."""
LINE_BREAK = re.compile(r"\r\n|[\r\n]")
"""What ends a line of delimited text (d3-dsv's: a lone carriage return too)."""
DELIMITERS = {"csv": ",", "tsv": "\t"}
"""The delimiter of each `DELIMITED` type but `dsv`, which names its own."""
GRATICULE = {
    "extentMajor": ((-180, -90), (180, 90)),
    "extentMinor": ((-180, -80), (180, 80)),
    "stepMajor": (90, 360),
    "stepMinor": (10, 10),
    "precision": 2.5,
}
"""A graticule's lines when a spec gives none of them: d3-geo's `geoGraticule` defaults, in degrees."""


def _checked(spec: Mapping[str, Any]) -> None:
    """Refuse a spec that reads a `url` (a document carries its data and loads nothing from the network) or carries and
    makes more than `ROWS` rows.

    Raises:
        InvalidError: it does, naming the part (the largest one, for rows); see `_rows`.
    """
    formats: dict[str, list[object]] = {}
    _formats(spec, formats)
    parts = dict(_rows(spec, "spec", formats=formats))
    total = sum(parts.values())
    if total > ROWS:
        where = max(parts, key=parts.__getitem__)
        raise InvalidError(
            f"a chart carries and makes {total:,} rows, {parts[where]:,} of them at {where}; a chart takes at most "
            f"{ROWS:,}: aggregate the data before it reaches the chart, or show less of it"
        )


def _formats(value: object, found: dict[str, list[object]]) -> None:
    """Add to `found`, by dataset name, the `format` of each `data` in `value` that names a dataset: a dataset is read
    by the format of the data that names it (rows' own columns, under `values` and `datasets`, are not looked into)."""
    if isinstance(value, list):
        for item in value:
            _formats(item, found)
    elif isinstance(value, Mapping):
        for key, item in value.items():
            if key in ("values", "datasets"):
                continue
            if key == "data" and isinstance(item, Mapping) and isinstance(item.get("name"), str):
                found.setdefault(item["name"], []).append(item.get("format"))
            _formats(item, found)


def _format(reader: object, where: str) -> Mapping[str, Any]:
    """The `format` `reader` of the data at `where`, as an object (none given is an empty one).

    Returns:
        The format.

    Raises:
        InvalidError: `reader` is not an object.
    """
    if reader is not None and not isinstance(reader, Mapping):
        raise InvalidError(f"a chart's {where} is read by the format {reader!r}; a format takes an object")
    return reader or {}


def _carried(item: object, reader: object, where: str) -> int:
    """The rows inline data `item` carries, read as Vega reads it by `reader` (its data's `format`, or None): delimited
    text is counted by its lines, without reading it; anything else by `_read`.

    Returns:
        The rows.

    Raises:
        InvalidError: see `_read`.
    """
    reader = _format(reader, where)
    if isinstance(item, str) and reader.get("type") in DELIMITED:
        return len(LINE_BREAK.findall(item)) + 1
    return len(_read(item, reader, where))


def _read(item: object, reader: Mapping[str, Any], where: str) -> list[Any]:
    """The rows Vega makes of inline data `item` read by the format `reader`: delimited text is a row to a line, other
    text is JSON; JSON is its array, at the `property` of `reader` (a dotted path) when it has one; TopoJSON is the
    features of the object `reader` names, or its mesh (one); a GeoJSON FeatureCollection is its features (Vega's
    `geojson` reads each one's geometry), any other object (a Feature, a bare geometry) one row.

    Returns:
        The rows, each an object (a feature when GeoJSON or TopoJSON makes it) unless JSON gives it as another value.

    Raises:
        InvalidError: text read as JSON is not JSON, or `reader` names no object of a TopoJSON topology.
    """
    if isinstance(item, str):
        if reader.get("type") in DELIMITED:
            delimiter = DELIMITERS.get(reader["type"]) or reader["delimiter"]
            return list(csv.DictReader(io.StringIO(item, newline=""), delimiter=delimiter))
        try:
            item = json.loads(item)
        except ValueError as error:
            raise InvalidError(
                f"a chart's {where} is not JSON text ({error}); Vega reads text as JSON unless its data's format "
                'says {"type": "csv"} (or "tsv", "dsv")'
            ) from error
    for name in str(reader.get("property", "")).split("."):
        if name:
            item = item.get(name) if isinstance(item, Mapping) else None  # Vega: no such property, no rows
    if reader.get("type") == "topojson":
        return _topology(item, reader, where)
    if isinstance(item, list):
        return item
    if isinstance(item, Mapping) and item.get("type") == "FeatureCollection" and isinstance(item.get("features"), list):
        return item["features"]
    return [] if item is None else [item]


def _topology(item: object, reader: Mapping[str, Any], where: str) -> list[Any]:
    """The rows Vega makes of the TopoJSON topology `item` read by `reader`: the `feature` it names (one row to each
    geometry of a collection, else one), else the `mesh` it names (one row).

    Returns:
        The features, each an object of its `type` and `properties`; the mesh as an empty object.

    Raises:
        InvalidError: `reader` names neither, or the topology has no such object.
    """
    name = reader.get("feature") or reader.get("mesh")
    if not name:
        raise InvalidError(f"a chart's {where} is read as TopoJSON by a format with no feature or mesh to read")
    objects = item.get("objects") if isinstance(item, Mapping) else None
    shape = objects.get(name) if isinstance(objects, Mapping) else None
    if not isinstance(shape, Mapping):
        raise InvalidError(f"a chart's {where} is read as TopoJSON, which holds no TopoJSON object {name!r}")
    if not reader.get("feature"):
        return [{}]
    geometries = shape.get("geometries") if shape.get("type") == "GeometryCollection" else [shape]
    if not isinstance(geometries, list) or not all(isinstance(geometry, Mapping) for geometry in geometries):
        raise InvalidError(f"a chart's {where} is read as TopoJSON, whose object {name!r} has no geometries")
    return [{"type": "Feature", "properties": geometry.get("properties")} for geometry in geometries]


def _rows(
    value: object, where: str, *, formats: Mapping[str, list[object]], expression: bool = False, data: bool = False
) -> Iterator[tuple[str, int]]:
    """Each part of a spec at `where` that carries or makes rows, and how many; `formats` the formats the data naming
    each dataset gives it (`_formats`), `expression` when `value` is under a key of `EXPRESSIONS`, `data` when it is a
    chart's rows: their columns are data, and only a `url` among them is refused.

    Yields:
        The part's place in the spec, and its rows.

    Raises:
        InvalidError: the spec reads a `url`, an expression calls `sequence()`, or a generator is not given in
            finite numbers.
    """
    if isinstance(value, str) and expression and SEQUENCE_CALL.search(value):
        raise InvalidError(
            f"a chart's expression at {where} calls sequence(): {value!r}; give the numbers as data instead, "
            '{"sequence": {"start": ..., "stop": ...}}'
        )
    if isinstance(value, list):
        for index, item in enumerate(value):
            yield from _rows(item, f"{where}[{index}]", formats=formats, expression=expression, data=data)
    if not isinstance(value, Mapping):
        return
    for key, item in value.items():
        here = f"{where}.{key}"
        if key == "url":
            raise InvalidError(
                f"a chart reads {here} {item!r}; a document carries its data: pass the rows "
                "(a DataFrame or a list of dicts) to the chart instead"
            )
        if data or (key == "values" and where.endswith(".data")) or where == "spec.datasets":
            if not data:
                # a dataset is read by every format that names it: the most rows any of them makes counts
                read = formats.get(key, [None]) if where == "spec.datasets" else [value.get("format")]
                yield here, max(_carried(item, reader, here) for reader in read)
            yield from _rows(item, here, formats=formats, data=True)
            continue
        if key in ("sequence", "keyvals") and isinstance(item, Mapping):
            start, stop = (
                _finite(item.get(end, 0 if end == "start" else None), f"{here}.{end}") for end in ("start", "stop")
            )
            step = _finite(item.get("step", 1), f"{here}.step") or 1  # Vega reads a step of 0 as 1
            yield here, max(0, math.ceil((stop - start) / step))
        elif key in ("steps", "maxsteps") and "density" in value:
            yield here, max(0, math.ceil(_finite(item, here)))
        elif key == "graticule" and isinstance(item, Mapping):
            yield here, _graticule(item, here)
        yield from _rows(item, here, formats=formats, expression=expression or key in EXPRESSIONS)


def _graticule(given: Mapping[str, Any], where: str) -> int:
    """How many points the graticule `given` draws, about: each of its lines, major and minor, with a point every
    `precision` degrees along it (d3-geo's `geoGraticule`, whose `extent` sets both extents, `step` the minor one).

    Returns:
        The points.

    Raises:
        InvalidError: an extent is not two pairs of finite numbers, or a step or the precision is not positive.
    """
    lines = dict(GRATICULE)
    if "extent" in given:
        lines |= {"extentMajor": given["extent"], "extentMinor": given["extent"]}
    if "step" in given:
        lines["stepMinor"] = given["step"]
    lines |= {key: given[key] for key in GRATICULE if key in given}
    precision = _finite(lines["precision"], f"{where}.precision", positive=True)
    points = 0.0
    for size in ("Major", "Minor"):
        extent, step = lines[f"extent{size}"], lines[f"step{size}"]
        if not (isinstance(extent, Sequence) and len(extent) == 2 and isinstance(step, Sequence) and len(step) == 2):
            raise InvalidError(f"a chart's {where}.extent{size} and step{size} take two pairs and a pair of numbers")
        corners = [_finite(number, f"{where}.extent{size}") for corner in extent for number in corner]
        across, down = (_finite(number, f"{where}.step{size}", positive=True) for number in step)
        width, height = abs(corners[2] - corners[0]), abs(corners[3] - corners[1])
        points += (width / across * height + height / down * width) / precision
    return math.ceil(points)


def _finite(value: object, where: str, *, positive: bool = False) -> float:
    """`value` as a number, when it is a finite one (and above 0, when `positive`): Vega would read text or an
    endless number as a number of rows it cannot hold.

    Returns:
        The number.

    Raises:
        InvalidError: it is not.
    """
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise InvalidError(f"a chart's {where} is {value!r}; it takes a finite number")
    if positive and value <= 0:
        raise InvalidError(f"a chart's {where} is {value!r}; it takes a number above 0")
    return float(value)


@dataclass(frozen=True)
class VegaLite:
    """A Vega-Lite chart as a figure: made by `as_figure` (through `tb.figure`, or by giving a document the chart)."""

    spec: Mapping[str, Any] = field(repr=False)
    """The chart's spec, as JSON reads it, without what tabard decides (`OWNED`)."""

    def __init__(self, spec: Mapping[str, Any]) -> None:
        """Keep a copy of `spec`, checked: see `as_figure`."""
        copied = json.loads(json.dumps(spec, default=_json))
        _checked(copied)
        object.__setattr__(self, "spec", MappingProxyType(copied))

    def draw(  # noqa: V105  (the protocol)
        self, brand: Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> Drawing:
        """The chart drawn `width_pt` points wide (1 unit is 1 point) and, where the place gives `height_pt`, that
        tall, in `brand`'s `mode` with the type sizes of `medium`. A chart Vega-Lite cannot fit (facets, concatenations
        and repeats) is fitted by the width of its cells; one that still does not fit is scaled down, and when its text
        then falls below the brand's minimum size it still draws, with one problem saying so.

        Returns:
            The SVG and its problems: text below the minimum size, and anything Vega-Lite or Vega warned of.

        Raises:
            InvalidError: Vega-Lite or Vega cannot draw the chart; `mode` or `medium` is not one of those, or the
                brand has no such mode.
            TypesetError: the chart sets its text in a font the brand does not have.
        """
        style = brand.style("chart", mode, medium)
        own = dict(self.spec)
        given = dict(own.pop("config", {}))
        given["view"] = {key: value for key, value in given.get("view", {}).items() if key not in CELLS}
        config = _merged(_config(brand, style, mode, width_pt), given)  # the chart's own config wins
        height = own.pop("height", None) if height_pt is None else height_pt
        for key in OWNED:
            own.pop(key, None)
        own["usermeta"] = {**own.get("usermeta", {}), "tabard": {"tooltip": _tooltip(brand, style)}}
        fonts = brand.font_files
        where = _where(own)
        if _fitted(own):
            fit = {"type": "fit" if height_pt is not None else "fit-x", "contains": "padding"}
            ticks = _ticks(style, "width", "height")  # the plot's size, as Vega-Lite names it
            spec = {**own, "config": _merged(ticks, config), "width": width_pt, "autosize": fit}
            spec |= {} if height is None else {"height": height}
            rendered = engine.render_chart(spec, fonts)
            natural = _natural(rendered.svg)
            if any(reach > size + EDGE for reach, size in zip(rendered.reach, natural, strict=True)):
                # a mark placed in pixels (a scale of null) stays put when Vega fits the chart to the size tabard
                # sets, and the SVG cuts it: drawn again as large as it reaches, its place scales it whole
                spec |= {"width": max(rendered.reach[0], natural[0]), "height": max(rendered.reach[1], natural[1])}
                rendered = engine.render_chart(spec, fonts)
            rendered = replace(rendered, warnings=tuple(w for w in rendered.warnings if w != FIT_X_NOTE))
        else:
            spec, rendered = _cells(own, config, style, width_pt, height_pt, fonts)
        drawing = _drawing(spec, rendered, (width_pt, height_pt), brand.size("minimum", medium), where)
        problems = (*drawing.problems, *_uncovered(rendered.svg, brand, where))
        return replace(drawing, problems=problems, data=_data(self.spec))


def _data(spec: Mapping[str, Any]) -> DataTable | None:
    """The rows `spec` carries as its data (`data.values`, or the `datasets` entry `data.name` names), as text, read as
    Vega reads them (`_read`): a feature as its `properties`; columns in the order their keys first appear, a missing
    value empty. The chart's top-level data only: not a layer's own, a generator's or a transform's result.

    Returns:
        The table, titled as the chart is, or None when the chart carries no values to show.
    """
    data = spec.get("data", {})
    item = data.get("values", spec.get("datasets", {}).get(data.get("name")))
    rows = [] if item is None else _read(item, data.get("format") or {}, "spec.data")
    if not all(isinstance(row, Mapping) for row in rows):
        return None
    rows = [row.get("properties") or {} if row.get("type") == "Feature" else row for row in rows]
    columns = tuple(dict.fromkeys(key for row in rows for key in row))
    if not columns:
        return None
    return DataTable(
        _title(spec),
        columns,
        tuple(tuple("" if row.get(key) is None else str(row[key]) for key in columns) for row in rows),
    )


def _fitted(spec: Mapping[str, Any]) -> bool:
    """Whether Vega-Lite fits `spec` to a size itself: one mark or a layer of them, not a grid of charts (facets,
    concatenations, repeats), which tabard sizes by their cells.

    Returns:
        True for one mark or a layer.
    """
    encoding = spec.get("encoding", {})
    return any(key in spec for key in ("mark", "layer")) and not any(key in encoding for key in FACETS)


def _cells(
    own: dict[str, Any],
    config: dict[str, Any],
    style: ChartStyle,
    width: float,
    height: float | None,
    fonts: Sequence[Path],
) -> tuple[dict[str, Any], engine.Rendered]:
    """A chart sized by its cells, drawn with the cell size that fills `width` (and `height`, when given): its size
    grows in proportion to its cells', so two drawings at `PROBES` give the cells that fill it.

    Returns:
        The spec as drawn, and the drawing.
    """

    def drawn(cell: float, tall: float) -> tuple[dict[str, Any], engine.Rendered, float, float]:
        view = {**config.get("view", {}), "continuousWidth": cell, "discreteWidth": cell, "continuousHeight": tall}
        view |= {} if height is None else {"discreteHeight": tall}  # on a page, categories down a cell take steps
        header = {**config.get("header", {}), "labelLimit": cell}  # a cell's title is cut to the cell
        spec = {**own, "config": _merged(_ticks(style, cell, tall), {**config, "view": view, "header": header})}
        rendered = engine.render_chart(spec, fonts)
        return spec, rendered, *_natural(rendered.svg)

    cells = [share * width for share in PROBES]
    talls = [cell * style.aspect for cell in cells]
    (_, _, wide, high), (_, _, wider, higher) = (drawn(cell, tall) for cell, tall in zip(cells, talls, strict=True))
    cell = _solve(cells, (wide, wider), width)
    tall = cell * style.aspect if height is None else _solve(talls, (high, higher), height)
    spec, rendered, _, _ = drawn(cell, tall)
    return spec, rendered


def _solve(cells: Sequence[float], sizes: Sequence[float], target: float) -> float:
    """The cell size that makes a chart `target` long, from two cell sizes and the lengths they drew.

    Returns:
        The cell size; the first one when the length does not grow with it (the chart sets its cells itself) or no
        cell size fits.
    """
    growth = (sizes[1] - sizes[0]) / (cells[1] - cells[0])
    solved = cells[0] + (target - sizes[0]) / growth if growth > 0 else cells[0]
    return solved if solved > 0 else cells[0]


def _drawing(
    spec: Mapping[str, Any],
    rendered: engine.Rendered,
    slot: tuple[float, float | None],
    minimum: float,
    where: str,
) -> Drawing:
    """The drawing of `rendered`, exactly as wide as `slot`: scaled down to fit it if it is larger (never up: a smaller
    chart is centred), carrying `spec` for an HTML page to draw it live.

    Returns:
        The drawing, with its problems: text below `minimum` points, and what Vega warned of.
    """
    natural = _natural(rendered.svg)
    width, height = slot
    scale = min(1.0, width / natural[0], math.inf if height is None else height / natural[1])
    view = width / scale
    root = (
        f'width="{width:g}pt" height="{natural[1] * scale:.2f}pt" '
        f'viewBox="{(natural[0] - view) / 2:g} 0 {view:g} {natural[1]:g}" data-live="vega-lite"'
    )
    live = f"<metadata>{escape(json.dumps(spec, ensure_ascii=False))}</metadata>"
    svg = SIZE.sub(root, rendered.svg, count=1).replace(">", ">" + live, 1)
    problems = [Problem("the chart engine warned", where, warning) for warning in rendered.warnings]
    sizes = [float(size) for size in FONT_SIZE.findall(rendered.svg)]
    if sizes and min(sizes) * scale < minimum:
        problems.append(Problem(BELOW_MINIMUM, where, too_small(min(sizes) * scale, minimum)))
    return Drawing(svg, tuple(problems), (*engine.chart_scripts(), _live()))


def _uncovered(svg: str, brand: Brand, where: str) -> list[Problem]:
    """A problem for each text of a drawn chart's `svg` (titles, axis and legend labels, marks) holding characters none
    of the brand's fonts draws: each shows as an empty box, as no other font stands in.

    Returns:
        The problems, in the order the texts are drawn.
    """
    root = ElementTree.fromstring(svg)  # noqa: S314  (drawn on the line by Vega or matplotlib; expat fetches nothing)
    texts = list(dict.fromkeys("".join(text.itertext()) for text in root.iter(f"{{{SVG}}}text")))
    return [
        Problem(UNCOVERED, where, f"{', '.join(map(repr, chars))} in {text!r}")
        for text, chars in zip(texts, engine.uncovered(texts, brand.font_files), strict=True)
        if chars
    ]


def _natural(svg: str) -> tuple[float, float]:
    """The width and height of the chart Vega drew as `svg`, in its units.

    Returns:
        The width and the height.

    Raises:
        ValueError: `svg` gives no size: Vega always writes one.
    """
    found = SIZE.search(svg)
    if found is None:
        raise ValueError(f"Vega drew a chart without its size: {svg[:200]!r}")
    return float(found[1]), float(found[2])


@functools.cache
def _live() -> str:
    """The script an HTML page runs, after `engine.chart_scripts()`, to draw its charts live."""
    return LIVE.read_text(encoding="utf-8")


def _tooltip(brand: Brand, style: ChartStyle) -> dict[str, Any]:
    """How a live chart's tooltip looks, for `js/chart-live.js`: lengths in the chart's units (points).

    Returns:
        Its colours, font, size, padding, corner radius and outline width.
    """
    return {
        "background": style.tooltip,
        "color": style.text,
        "border": style.grid,
        "font": brand.font("body").family,
        "generic": webfonts.generic(brand, brand.font("body").family),  # where the font is missing
        "size": style.size,
        "padding": style.padding * style.size,
        "radius": style.bar_radius * style.size,
        "rule": style.rule * style.size,
    }


def _where(spec: Mapping[str, Any]) -> str:
    """The chart's name in a problem: its title, when it has one."""
    title = _title(spec)
    return "chart" if title is None else f"chart {title!r}"


def _title(spec: Mapping[str, Any]) -> str | None:
    """The chart's title, when it gives one as text."""
    title = spec.get("title")
    text = title.get("text") if isinstance(title, Mapping) else title
    return text if isinstance(text, str) else None


def _ticks(style: ChartStyle, across: str | float, down: str | float) -> dict[str, Any]:
    """How many ticks the value axes of a plot `across` wide and `down` tall get (each a Vega expression or a number
    of points): one per `tick_gap` of its length, at least the two at its ends. Vega rounds each step to a round number.

    Returns:
        The axes' config, to lay under the chart's own.
    """
    gap = style.tick_gap * style.size

    def count(length: str | float) -> dict[str, dict[str, str]]:
        return {"tickCount": {"expr": f"max(2, floor({length} / {gap:g}))"}}  # an axis shows its two ends at least

    return {"axisX": count(across), "axisY": count(down)}


def _merged(base: Mapping[str, Any], over: Mapping[str, Any]) -> dict[str, Any]:
    """`over` laid on `base`: a table merges key by key, anything else in `over` replaces `base`'s."""
    merged = dict(base)
    for key, value in over.items():
        below = merged.get(key)
        merged[key] = _merged(below, value) if isinstance(below, Mapping) and isinstance(value, Mapping) else value
    return merged


def _config(brand: Brand, style: ChartStyle, mode: str, width: float) -> dict[str, Any]:
    """The brand's `[chart]` style as a Vega-Lite config, for a chart `width` points wide.

    Returns:
        The config, its sizes in points (which the chart draws as its pixels).
    """
    em = style.size
    series = list(brand.color("series", mode))
    ramp = [style.ramp_start, style.ramp_end]
    rule = style.rule * em
    labels = {
        "labelColor": style.label,
        "titleColor": style.label,
        "labelFontSize": em,
        "titleFontSize": em,
        "labelFontWeight": style.weight,
        "titleFontWeight": style.weight,
    }
    return {
        "font": brand.font("body").family,
        "background": None,
        "padding": style.padding * em,
        "view": {"stroke": None, "continuousHeight": width * style.aspect, "step": style.step * em},
        "title": {
            "color": style.text,
            "fontSize": style.title_size,
            "fontWeight": style.title_weight,
            "anchor": "start",
            "subtitleColor": style.label,
            "subtitleFontSize": em,
        },
        "axis": {
            **labels,
            "titlePadding": style.axis_title_gap * em,
            "domainColor": style.axis,
            "domainWidth": rule,
            "ticks": style.ticks,
            "tickColor": style.axis,
            "tickWidth": rule,
            "grid": False,
            "gridColor": style.grid,
            "gridWidth": rule,
        },
        "axisQuantitative": {"grid": style.gridlines, "domain": not style.gridlines},
        "axisXDiscrete": {"labelAngle": style.label_angle},
        "legend": {**labels, "orient": style.legend},
        "header": labels,
        "range": {"category": series, "ramp": ramp, "heatmap": ramp, "ordinal": ramp},
        "mark": {"color": series[0]},
        "line": {"strokeWidth": style.line * em},
        "point": {"size": (style.point * em) ** 2, "filled": True},
        "bar": {"cornerRadiusEnd": style.bar_radius * em},
        "text": {"color": style.text, "fontSize": em},
        "rule": {"color": style.axis, "strokeWidth": rule},
    }


# --- matplotlib, the escape hatch -------------------------------------------------------------------------------------


def chart(brand: Brand | Path | str | None = None) -> "tuple[matplotlib.figure.Figure, Axes]":
    """A matplotlib figure and its axes in the brand's style: for what Vega-Lite does not draw, or for seaborn.

    It sets matplotlib's style to the brand's `[chart]` style, as `seaborn.set_theme` does (the brand's fonts,
    colours, sizes, grid; a transparent ground), so seaborn plots drawn after it are in the brand too: call it first.
    Put the figure in a document like any figure; it is drawn as wide as its place, its text as text.

    >>> fig, ax = chart()
    >>> lines = ax.plot([1, 2, 3], [410, 365, 380], label="visits")
    >>> visits = figure(fig, caption="Sunday visits")

    For panels, replace the one axes: `fig.clf()`, then `left, right = fig.subplots(1, 2)`; the figure goes into the
    document whole.

    >>> fig, ax = chart()
    >>> fig.clf()
    >>> left, right = fig.subplots(1, 2)
    >>> panels = figure(fig, caption="Two panels")

    A key outside the plot belongs to the figure, not the axes: matplotlib's layout leaves an axes legend that hangs
    outside its axes out of the room it makes, so the figure cuts it off (a problem names it). A figure legend with
    an "outside" location gets room (`"outside upper center"`, `"outside center right"` for the other edges).

    >>> fig, ax = chart()
    >>> lines = ax.plot([1, 2, 3], [410, 365, 380], label="visits")
    >>> key = fig.legend(loc="outside lower center", ncol=2)

    The figure is laid out by matplotlib's constrained layout, which sets the spacing: `fig.subplots_adjust` is
    ignored with a warning, and `fig.tight_layout` swaps the layout for another. Change the spacing through the layout
    engine, as shares of the axes' size: `fig.get_layout_engine().set(wspace=0.1, hspace=0.1)` (0.02 each by default).

    `brand` is a `Brand`, a kit folder or a kit's name; without one, the brand `Brand.load()` finds.

    Returns:
        A `matplotlib.figure.Figure` and its one `matplotlib.axes.Axes`.

    Raises:
        ExtraError: matplotlib is not installed (`pip install "tabard[matplotlib]"`).
        BrandError: the brand does not load.
    """
    try:
        import matplotlib as plotting
        from matplotlib.figure import Figure as Plotted
    except ModuleNotFoundError as error:
        raise ExtraError(missing("tabard.chart() needs matplotlib", "matplotlib")) from error
    kit = Brand.load(brand)
    style = kit.style("chart", "light", "page")
    for path in kit.font_files:  # as a page draws the figure's text: by family, from every role's files
        _register(path)
    plotting.rcParams.update(_rc(kit, style))
    width = plotting.rcParams["figure.figsize"][0]
    figure = Plotted(figsize=(width, width * style.aspect), layout="constrained")
    return figure, figure.add_subplot()


@functools.cache
def _register(path: Path) -> None:
    """Make matplotlib know the font file at `path`, once."""
    from matplotlib import font_manager

    font_manager.fontManager.addfont(str(path))


def _rc(brand: Brand, style: ChartStyle) -> "dict[RcKeyType, Any]":
    """The brand's `[chart]` style as matplotlib's settings, for a page: grid lines across the y axis (where most
    figures put their values), no box, a transparent ground.

    Returns:
        The settings, as `matplotlib.rcParams` takes them.
    """
    from matplotlib.rcsetup import cycler

    em = style.size
    rule = style.rule * em
    ticks: dict[RcKeyType, Any] = {} if style.ticks else {"xtick.major.size": 0, "ytick.major.size": 0}
    return {
        "font.family": [brand.font("body").family],
        "font.size": em,
        "font.weight": style.weight,
        "text.color": style.text,
        "axes.titlesize": style.title_size,
        "axes.titleweight": style.title_weight,
        "axes.titlecolor": style.text,
        "axes.titlelocation": "left",
        "axes.labelsize": em,
        "axes.labelcolor": style.label,
        "axes.labelweight": style.weight,
        "axes.labelpad": style.axis_title_gap * em,
        "axes.edgecolor": style.axis,
        "axes.linewidth": rule,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": not style.gridlines,
        "axes.grid": style.gridlines,
        "axes.grid.axis": "y",
        "axes.axisbelow": True,
        "axes.prop_cycle": cycler(color=list(brand.color("series"))),
        "axes.facecolor": "none",
        "figure.facecolor": "none",
        "savefig.transparent": True,
        "grid.color": style.grid,
        "grid.linewidth": rule,
        "xtick.color": style.axis,
        "ytick.color": style.axis,
        "xtick.labelcolor": style.label,
        "ytick.labelcolor": style.label,
        "xtick.labelsize": em,
        "ytick.labelsize": em,
        "xtick.major.width": rule,
        "ytick.major.width": rule,
        **ticks,
        "legend.frameon": False,
        "legend.fontsize": em,
        "legend.title_fontsize": em,
        "legend.labelcolor": style.label,
        "lines.linewidth": style.line * em,
        "lines.markersize": style.point * em,
        "patch.linewidth": 0,
    }


@dataclass(frozen=True, eq=False)
class Plot:
    """A matplotlib figure as a figure: made by `as_figure` (through `tb.figure`, or by giving a document the figure).
    Drawing it lays out a copy at the place's size: the figure itself is left as it is."""

    figure: "Plotted"
    caption: str | None = None
    """What a refusal calls the figure: the caption it is given in a document."""

    def draw(  # noqa: V105  (the protocol)
        self, brand: Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> Drawing:
        """The figure drawn `width_pt` points wide and, where the place gives `height_pt`, that tall (else as tall as
        its own shape makes it), as SVG with its text as text. A figure is styled for a page (`chart()`); on a slide it
        is laid out smaller and drawn larger, so its text has the slide's sizes. A figure made in the brand's light
        colours is drawn in `mode`'s: each colour of a role becomes that role's colour in `mode`.

        Returns:
            The SVG, and one problem when its text is drawn below the brand's minimum size.

        Raises:
            InvalidError: `mode` or `medium` is not one of those, or the brand has no such mode; the figure holds
                something that cannot be copied (a lock, an open file), which the message names.
        """
        import matplotlib as plotting

        scale = brand.style("chart", "light", medium).size / brand.style("chart", "light", "page").size
        size = tuple(self.figure.get_size_inches())
        tall = width_pt * size[1] / size[0] if height_pt is None else height_pt
        # A layout starts where the last one ended, so each drawing lays out a fresh copy of the figure as it was given:
        # the same figure gives the same bytes, and the caller's figure keeps its size.
        try:
            copy = deepcopy(
                self.figure
            )  # not a pickle: a figure holding a lambda or a local function is a valid figure
        except (TypeError, CopyError) as error:
            named = "the matplotlib figure" if self.caption is None else f"the matplotlib figure {self.caption!r}"
            raise InvalidError(f"{named} cannot be copied to be laid out at its place's size: {error}") from error
        copy.set_size_inches(width_pt / scale / 72, tall / scale / 72)  # 72 points to the inch
        laid = io.StringIO()
        with plotting.rc_context({"svg.fonttype": "none", "svg.hashsalt": "tabard"}), warnings.catch_warnings():
            # a glyph the font lacks is a problem of the drawing (`_uncovered`), not a warning on the caller's console
            warnings.filterwarnings("ignore", message="Glyph .* missing from font", category=UserWarning)
            copy.savefig(laid, format="svg", metadata={"Date": None})
            reach = (
                copy.get_tightbbox()
            )  # every artist's extent, in inches: a title wider than its panel is beyond the figure
            parts = _parts(copy, 72 * scale / copy.dpi)  # measuring text warns of a missing glyph too
        svg, smallest = _plotted(laid.getvalue(), width_pt, tall)
        colours = _recolour(brand, mode)
        svg = HEX.sub(lambda found: colours.get(found[0].upper(), found[0]), svg)
        minimum = brand.size("minimum", medium)
        problems: list[Problem] = []
        width_in, height_in = copy.get_size_inches()
        beyond = max(-reach.x0, reach.x1 - width_in, -reach.y0, reach.y1 - height_in) * 72 * scale  # in points drawn
        problems += _overlaps(parts)
        problems += _cut_off(parts, width_in * 72 * scale, height_in * 72 * scale)
        if beyond > EDGE and not any(_past(part.box, width_in * 72 * scale, height_in * 72 * scale) for part in parts):
            why = f"{beyond:.0f} pt of it lies outside the figure: shorten the text or make the figure's sizes smaller"
            problems.append(Problem(CUT_OFF, "matplotlib figure", why))
        if smallest is not None and smallest * scale < minimum:
            why = too_small(smallest * scale, minimum)
            problems.append(Problem(BELOW_MINIMUM, "matplotlib figure", why))
        families = {brand.font(role).family for role in ("heading", "body", "mono")}
        foreign = sorted(set(FAMILY.findall(svg)) - families)
        if foreign:  # Typst would draw such text in a fallback font, silently: say so where the figure is
            why = f"set in {', '.join(foreign)}, which this brand does not have; make it with tb.chart(brand=...)"
            problems.append(Problem("text in a font the brand does not have", "matplotlib figure", why))
        problems += _uncovered(svg, brand, "matplotlib figure")
        return Drawing(svg, tuple(problems))


NAMED = 24
"""The most characters of a text a problem quotes (cut at a word, "…" after it): enough to find it in the figure."""
FIX_LEGEND = {
    "top": "upper center",
    "bottom": "lower center",
    "left": "center left",
    "right": "center right",
}
"""The `loc` of a figure legend that sits outside the axes at an edge: where a legend cut off at that edge goes."""


TICK_SLACK = 1e-10
"""How far outside its axis a tick may lie, as a share of the axis, and still be drawn: matplotlib's own tolerance
(`matplotlib.transforms._interval_contains_close`), so the ticks checked are the ticks drawn."""


@dataclass(frozen=True)
class _Part:
    """A text or a legend of a drawn matplotlib figure: its name in a problem, its box (left, top, right, bottom, in
    points drawn) and what kind of part it is."""

    name: str
    box: tuple[float, float, float, float]
    tick: bool = False
    axes_legend: bool = False


def _parts(figure: "Plotted", points: float) -> list[_Part]:
    """Each text and legend `figure` shows, laid out, with its box `points` per pixel of its drawing.

    Returns:
        The parts: titles, axis labels, texts, annotations, tick labels (those in view) and legends (their own texts
        are the legend's, not parts).
    """
    from matplotlib.axes import Axes
    from matplotlib.axis import Axis, XAxis, YAxis
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.legend import Legend
    from matplotlib.text import Text

    renderer = FigureCanvasAgg(figure).get_renderer()
    height = figure.bbox.height
    axes = figure.findobj(Axes)
    axises = figure.findobj(Axis)  # of every axes, a secondary axis's too
    legends = figure.findobj(Legend)
    inside = {id(text) for legend in legends for text in legend.findobj(Text)}
    kinds = {
        id(text): kind
        for kind, texts in [
            ("x label", [axis.label for axis in axises if isinstance(axis, XAxis)]),
            ("y label", [axis.label for axis in axises if isinstance(axis, YAxis)]),
            ("title", [ax.title for ax in axes]),
            ("offset text", [axis.get_offset_text() for axis in axises]),
        ]
        for text in texts
    }
    titled = {
        text for ax in axes for text in (ax.get_title("left"), ax.get_title("right"), figure.get_suptitle()) if text
    }
    ticks = {
        id(label)
        for axis in axises
        for tick in (*axis.majorTicks, *axis.minorTicks)
        for label in (tick.label1, tick.label2)
    }
    shown = {
        id(label)
        for axis in axises
        for tick in (*axis.get_major_ticks(), *axis.get_minor_ticks())
        for label in (tick.label1, tick.label2)
        if label.get_visible() and _in_view(axis, tick.get_loc())
    }

    def part(name: str, artist: Any, *, tick: bool = False, axes_legend: bool = False) -> _Part:
        box = (
            Text.get_window_extent(artist, renderer) if isinstance(artist, Text) else artist.get_window_extent(renderer)
        )
        edges = (box.x0 * points, (height - box.y1) * points, box.x1 * points, (height - box.y0) * points)
        return _Part(name, edges, tick, axes_legend)

    found = []
    for text in figure.findobj(Text):
        words = text.get_text().strip()
        if not words or not text.get_visible() or id(text) in inside:
            continue
        if id(text) in ticks:
            if id(text) in shown:
                found.append(part(f"tick label {_quoted(words)}", text, tick=True))
            continue
        kind = kinds.get(id(text)) or (
            "title" if words in titled else "annotation" if hasattr(text, "arrow_patch") else "text"
        )
        found.append(part(f"{kind} {_quoted(words)}", text))
    for legend in legends:
        if legend.get_visible():
            title = legend.get_title().get_text().strip()
            found.append(
                part(
                    f"legend {_quoted(title)}" if title else "legend", legend, axes_legend=legend not in figure.legends
                )
            )
    return found


def _in_view(axis: Any, location: float) -> bool:
    """Whether a tick at `location` is within `axis`'s view, as matplotlib draws it (the same relative tolerance)."""
    low, high = sorted(axis.get_transform().transform(axis.get_view_interval()))
    spot = axis.get_transform().transform(location)
    return bool(low - TICK_SLACK * (high - low) <= spot <= high + TICK_SLACK * (high - low))


def _quoted(words: str) -> str:
    """The start of `words`, in double quotes: cut at a word after `NAMED` characters."""
    return f'"{textwrap.shorten(words, NAMED, placeholder="…")}"'


def _past(box: tuple[float, float, float, float], width: float, height: float) -> dict[str, float]:
    """How far `box` (left, top, right, bottom) lies past each edge of a figure `width` by `height` that it passes by
    more than `EDGE`, in the unit of its coordinates.

    Returns:
        The distance by edge name; empty when the box lies inside.
    """
    left, top, right, bottom = box
    past = {"left": -left, "top": -top, "right": right - width, "bottom": bottom - height}
    return {edge: far for edge, far in past.items() if far > EDGE}


def _overlaps(parts: Sequence[_Part]) -> list[Problem]:
    """A problem for each two of `parts` whose boxes overlap: a text over a text, or over a legend. A tick label is
    set against the texts and legends, not against the other tick labels (a crowded axis is another problem); a
    legend's own texts are the legend's.

    Returns:
        The problems, each naming both parts and how much they share.
    """
    return [
        Problem(TEXT_ON_TEXT, "matplotlib figure", f"{first.name} on {second.name}, {across:.1f} by {down:.1f} pt")
        for index, first in enumerate(parts)
        for second in parts[index + 1 :]
        if not (first.tick and second.tick) and (size := shared(first.box, second.box)) is not None
        for across, down in [size]
    ]


def _cut_off(parts: Sequence[_Part], width: float, height: float) -> list[Problem]:
    """A problem for each of `parts` that lies outside a figure `width` by `height` points: which part, which edge, and
    for a legend in the axes, where a legend that is not cut goes.

    Returns:
        The problems, in the order of the parts.
    """
    problems = []
    for part in parts:
        past = _past(part.box, width, height)
        if not past:
            continue
        reach = " and ".join(f"{far:.0f} pt past its {edge} edge" for edge, far in past.items())
        edge = max(past, key=lambda edge: past[edge])
        fix = (
            f'put it in the figure: fig.legend(..., loc="outside {FIX_LEGEND[edge]}") makes room for it'
            if part.axes_legend
            else "shorten the text or make the figure's sizes smaller"
        )
        problems.append(Problem(CUT_OFF, "matplotlib figure", f"{part.name} lies {reach}: {fix}"))
    return problems


SVG = "http://www.w3.org/2000/svg"
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")
FAMILY = re.compile(r'font-family="([^"]*)"')
"""A text's font family in a drawn figure's SVG, as `_plotted` writes it (its first family, quotes removed)."""
TEXT_STYLE = ("font-family", "font-size", "font-weight", "font-style", "text-anchor", "fill")
"""What matplotlib writes in a text's `style` that tabard moves into attributes, where every SVG reader looks."""


def _plotted(svg: str, width: float, height: float) -> tuple[str, float | None]:
    """matplotlib's SVG made `width` by `height` points (its view box kept), its own metadata left out, and each text's
    style written as attributes (the first family of its font list only).

    Returns:
        The SVG, and the size of its smallest text in its own units (None without text).
    """
    ElementTree.register_namespace("", SVG)
    ElementTree.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    root = ElementTree.fromstring(svg)  # noqa: S314  (matplotlib's own output; expat fetches nothing)
    root.set("width", f"{width:g}pt")
    root.set("height", f"{height:.2f}pt")
    for metadata in root.findall(f"{{{SVG}}}metadata"):
        root.remove(metadata)
    sizes = []
    for text in root.iter(f"{{{SVG}}}text"):
        declarations = (part.partition(":") for part in text.attrib.pop("style", "").split(";"))
        rules = {name.strip(): value.strip() for name, _, value in declarations if name.strip() in TEXT_STYLE}
        if "font-family" in rules:
            rules["font-family"] = rules["font-family"].split(",")[0].strip().strip("'\"")
        text.attrib.update(rules)
        if "font-size" in rules:
            sizes.append(float(rules["font-size"].removesuffix("px")))
    return ElementTree.tostring(root, encoding="unicode"), min(sizes, default=None)


def _recolour(brand: Brand, mode: str) -> dict[str, str]:
    """Each colour of the brand's light mode and what its role is in `mode` (a colour two roles share: the first
    role's; the series in order), upper case.

    Returns:
        The colours that change, light to `mode`.

    Raises:
        InvalidError: the brand has no `mode`.
    """
    pairs = [
        (light.upper(), dark.upper())
        for role in ROLES
        for light, dark in zip(_colours(brand, role, "light"), _colours(brand, role, mode), strict=True)
    ]
    first = dict(reversed(pairs))
    return {light: dark for light, dark in first.items() if light != dark}


def _colours(brand: Brand, role: str, mode: str) -> tuple[str, ...]:
    colour = brand.color(role, mode)
    return colour if isinstance(colour, tuple) else (colour,)
