"""`tabard.engine`, the internal door to the native engines, through its own interface: each function reaches the
Rust core, its values arrive as the engine's types, and each refusal as its `TabardError`. The engines' behaviour
(exports, fonts, measuring, Markdown) is proven by the core's tests in crates/core/tests/it/."""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import pytest
from PIL import Image, ImageSequence

from tabard.engine import (
    FontInfo,
    MdNode,
    chart_scripts,
    font_info,
    gif,
    layout_graph,
    measure,
    parse_markdown,
    picture,
    render_chart,
    render_mermaid,
    typeset,
)
from tabard.errors import FontError, InvalidError, MarkdownError, TabardError, TypesetError

FONTS = Path(__file__).parent / "fonts"
COURIER = FONTS / "courier-prime" / "CourierPrime-Regular.ttf"
THEME_FONTS = Path(__file__).parents[1] / "src" / "tabard" / "kits" / "tabard" / "fonts"


def test_a_document_typesets_and_exports_each_page():
    document = typeset(
        "main.typ",
        {"main.typ": b'#set text(font: "Courier Prime")\n#metadata(7) <seven>\nOne\n#pagebreak()\nTwo'},
        [COURIER],
    )
    assert (document.pages, document.warnings) == (2, ())
    assert document.pdf().startswith(b"%PDF-")
    assert [page[:8] for page in document.png(36)] == [b"\x89PNG\r\n\x1a\n"] * 2
    assert all(page.startswith(b"<svg") for page in document.svg())
    assert len(document.svg()) == 2
    assert document.query("query(<seven>).map(m => (m.value, m.location().page()))") == [[7, 1]]


def test_typst_warnings_are_kept():
    document = typeset("main.typ", {"main.typ": b'#set text(font: "Nowhere Sans")\nHi'}, [COURIER])
    assert len(document.warnings) == 1
    assert "nowhere sans" in document.warnings[0]


def test_text_is_measured_in_points():
    [(one, height), (four, _)] = measure(
        [("M", "Courier Prime", 10.0, 400), ("MMMM", "Courier Prime", 10.0, 400)], [COURIER]
    )
    assert one > 0
    assert height > 0
    assert four == pytest.approx(4 * one)


@pytest.mark.parametrize(
    ("path", "facts"),
    [
        pytest.param(
            COURIER,
            FontInfo("Courier Prime", (400,), 400, False, (), "Courier Prime", False, 1600, -700, 2048, False),
            id="a static font draws its weight (hhea and head, as ttx reads them)",
        ),
        pytest.param(
            FONTS / "figtree" / "Figtree[wght].ttf",
            FontInfo(
                "Figtree",
                (300, 400, 500, 600, 700, 800, 900),
                300,
                False,
                ("wght",),
                "Figtree Light",
                False,
                950,
                -250,
                1000,
                False,
            ),
            id="a variable font draws its default instance (fvar and name ID 1, as fontTools' ttx reads them)",
        ),
        pytest.param(
            THEME_FONTS / "Figtree-SemiBold.ttf",
            FontInfo("Figtree", (600,), 600, False, (), "Figtree SemiBold", False, 950, -250, 1000, False),
            id="a weight beyond regular and bold has a legacy family of its own (name ID 1, as ttx reads it)",
        ),
        pytest.param(
            THEME_FONTS / "Figtree-Bold.ttf",
            FontInfo("Figtree", (700,), 700, False, (), "Figtree", True, 950, -250, 1000, False),
            id="a bold is its legacy family's bold (OS/2 fsSelection, as ttx reads it)",
        ),
    ],
)
def test_a_font_file_gives_its_facts(path, facts):
    assert font_info(path) == facts


def test_a_font_with_a_math_table_says_so():
    assert font_info(FONTS / "stix" / "STIXTwoMath-Regular.otf").math is True
    assert font_info(COURIER).math is False


def test_an_svg_becomes_a_picture_that_needs_no_font():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="24">'
        '<text x="2" y="18" font-family="Courier Prime" font-size="16">Hello</text></svg>'
    )
    drawn = picture(svg, [COURIER], 192)
    assert "<text" not in drawn.svg
    assert "<path" in drawn.svg
    assert drawn.png[:8] == b"\x89PNG\r\n\x1a\n"
    assert int.from_bytes(drawn.png[16:20]) == 192  # IHDR width (PNG 11.2.2): 96 px at twice 96 ppi


@pytest.mark.parametrize(
    ("svg", "fonts", "error", "message"),
    [
        pytest.param("<svg", [COURIER], InvalidError, "not a drawable SVG", id="not SVG"),
        pytest.param(
            "<svg xmlns='http://www.w3.org/2000/svg'/>", [FONTS / "missing.ttf"], FontError, "missing.ttf", id="a font"
        ),
    ],
)
def test_a_picture_that_cannot_be_drawn_is_refused(svg, fonts, error, message):
    with pytest.raises(error, match=message):
        picture(svg, fonts, 96)


def gif_frame(word: str) -> str:
    """A 96 by 24 px frame that paints its whole area: a white ground and a word."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="24"><rect width="96" height="24" fill="#fff"/>'
        f'<text x="2" y="18" font-family="Courier Prime" font-size="16">{word}</text></svg>'
    )


def test_svg_frames_become_a_gif_each_held_as_long_as_asked():
    made = gif([gif_frame("Return"), gif_frame("Shelve")], [2000, 750], [COURIER], 192)
    with Image.open(io.BytesIO(made)) as image:
        assert image.size == (192, 48)  # 96 by 24 px at twice 96 ppi
        assert image.info["loop"] == 0  # forever
        durations = [frame.info["duration"] for frame in ImageSequence.Iterator(image)]
    assert durations == [2000, 750]


def test_a_gif_of_frames_of_different_sizes_is_refused():
    taller = gif_frame("Shelve").replace('height="24"', 'height="30"')
    with pytest.raises(InvalidError, match="frame 2 is 96 by 30 px"):
        gif([gif_frame("Return"), taller], [100, 100], [COURIER], 96)


def test_markdown_becomes_engine_nodes():
    [paragraph] = parse_markdown("Hi *there* `Vec<u8>`")
    assert paragraph == MdNode(
        "paragraph",
        "",
        {},
        (
            MdNode("text", "Hi ", {}, ()),
            MdNode("emphasis", "", {}, (MdNode("text", "there", {}, ()),)),
            MdNode("text", " ", {}, ()),
            MdNode("code", "Vec<u8>", {}, ()),
        ),
    )
    [heading] = parse_markdown("## Method {#method}")
    assert dict(heading.attrs) == {"level": 2, "id": "method"}


GRAPH = {
    "id": "root",
    "layoutOptions": {"elk.direction": "RIGHT"},
    "children": [
        {"id": "a", "width": 60, "height": 30},
        {"id": "box", "children": [{"id": "b", "width": 60, "height": 30}, {"id": "c", "width": 40, "height": 20}]},
    ],
    "edges": [
        {"id": "ab", "sources": ["a"], "targets": ["b"], "labels": [{"id": "l", "text": "l", "width": 9, "height": 9}]},
        {"id": "bc", "sources": ["b"], "targets": ["c"]},
    ],
}


def test_a_graph_is_laid_out_left_to_right_with_absolute_positions():
    placed = layout_graph(GRAPH)
    a, box = placed["children"]
    b, c = box["children"]
    assert (a["width"], a["height"], c["width"], c["height"]) == (60, 30, 40, 20)
    assert a["x"] + a["width"] <= box["x"] <= b["x"]  # the flow runs right, and b's position counts from the root
    assert b["x"] + b["width"] <= c["x"] <= box["x"] + box["width"]
    [ab, bc] = placed["edges"]
    [section] = ab["sections"]
    assert section["startPoint"]["x"] == a["x"] + a["width"]
    assert section["endPoint"]["x"] == b["x"]
    assert set(ab["labels"][0]) == {"id", "x", "y", "width", "height"}
    assert bc["sections"][0]["endPoint"]["x"] == c["x"]


def test_only_the_layout_comes_back_and_it_is_the_same_each_time():
    placed = layout_graph(GRAPH)
    keys: set[str] = set()

    def collect(value):
        if isinstance(value, dict):
            keys.update(value)
            for item in value.values():
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(placed)
    layout = {"x", "y", "width", "height", "sections", "startPoint", "endPoint", "bendPoints"}
    assert keys <= {"id", "children", "edges", "labels"} | layout  # no options, no ELK internals ($H)
    assert layout_graph(GRAPH) == placed


def test_attributes_cannot_be_changed():
    [heading] = parse_markdown("# Title")
    with pytest.raises(TypeError):
        heading.attrs["level"] = 2  # type: ignore[index]  # the point: attrs is read-only


@pytest.mark.parametrize(
    ("call", "error", "named"),
    [
        pytest.param(
            lambda: typeset("main.typ", {"main.typ": b"#let x = "}, [COURIER]),
            TypesetError,
            "main.typ:1:",
            id="typeset",
        ),
        pytest.param(
            lambda: typeset("main.typ", {"main.typ": b"Hi"}, [FONTS / "nowhere.ttf"]),
            FontError,
            "nowhere.ttf",
            id="a missing font",
        ),
        pytest.param(
            lambda: measure([("Hi", "Nowhere Sans", 10.0, 400)], [COURIER]), TypesetError, "nowhere sans", id="measure"
        ),
        pytest.param(lambda: font_info(FONTS / "courier-prime" / "OFL.txt"), FontError, "OFL.txt", id="font_info"),
        pytest.param(lambda: parse_markdown("![chart](chart.png)"), MarkdownError, "chart.png", id="parse_markdown"),
        pytest.param(
            lambda: render_chart({**chart(), "encoding": {"x": {"field": "orders", "type": "amount"}}}, [COURIER]),
            InvalidError,
            "field type",
            id="render_chart",
        ),
        pytest.param(
            lambda: render_chart(chart(font="Nowhere Sans"), [COURIER]),
            TypesetError,
            "nowhere sans",
            id="a chart's font not among the fonts",
        ),
    ],
)
def test_an_engine_refusal_is_a_tabard_error_and_a_value_error_naming_the_cause(call, error, named):
    with pytest.raises(error, match=named) as raised:
        call()
    assert isinstance(raised.value, TabardError)
    assert isinstance(raised.value, ValueError)


def chart(*, font: str = "Courier Prime", limit: float = 180) -> dict:
    """A Vega-Lite bar chart of three regions, its text in `font`, labels cut at `limit` pixels."""
    values = [
        {"region": "North", "orders": 120},
        {"region": "A long region name that cannot fit", "orders": 80},
        {"region": "South", "orders": 95},
    ]
    return {
        "data": {"values": values},
        "mark": "bar",
        "encoding": {"y": {"field": "region", "type": "nominal"}, "x": {"field": "orders", "type": "quantitative"}},
        "width": 300,
        "config": {"font": font, "axis": {"labelFontSize": 10, "labelLimit": limit}},
    }


def texts(svg: str) -> list[str]:
    return re.findall(r"<text[^>]*>([^<]*)</text>", svg)


def test_a_chart_is_svg_with_its_text_as_text_in_its_font():
    drawn = render_chart(chart(), [COURIER])
    assert drawn.svg.startswith("<svg")
    assert {"North", "South", "region", "orders", "0", "120"} <= set(texts(drawn.svg))
    assert re.findall(r'font-family="([^"]*)"', drawn.svg)
    assert set(re.findall(r'font-family="([^"]*)"', drawn.svg)) == {"Courier Prime"}
    assert drawn.warnings == ()


def test_what_vega_lite_warns_of_comes_back():
    drawn = render_chart({**chart(), "transform": [{"tally": "orders"}]}, [COURIER])
    assert any("tally" in warning for warning in drawn.warnings)


def test_the_same_chart_gives_the_same_bytes():
    assert render_chart(chart(), [COURIER]).svg == render_chart(chart(), [COURIER]).svg


def test_a_label_is_cut_where_typst_measures_it_full():
    """The cut label is the longest start of the name that fits the limit with its ellipsis, as Typst shapes the text
    (Vega's own estimate, 0.8 em a letter, cuts Courier Prime's 0.6 em letters far shorter)."""
    limit, name = 80, "A long region name that cannot fit"
    [cut] = [text for text in texts(render_chart(chart(limit=limit), [COURIER]).svg) if text.endswith("…")]
    start = cut.removesuffix("…")
    assert name.startswith(start)
    longer = name[: len(start) + 1].rstrip() + "…"
    [(shown, _), (more, _)] = measure([(cut, "Courier Prime", 10, 400), (longer, "Courier Prime", 10, 400)], [COURIER])
    assert shown <= limit < more


def test_a_cut_label_takes_no_more_room_than_it_shows():
    """The plot starts after the axis's labels: well before where the whole name would end."""
    drawn = render_chart(chart(limit=80), [COURIER]).svg
    found = re.search(r'<g [^>]*transform="translate\(([0-9.]+),', drawn)
    assert found is not None
    start = float(found[1])
    [(whole, _)] = measure([("A long region name that cannot fit", "Courier Prime", 10, 400)], [COURIER])
    assert start < whole


def test_a_chart_draws_the_same_in_every_time_zone():
    """Dates (which JavaScript reads as UTC) and times without a zone (which it reads as local) draw as their data
    writes them, wherever the machine is and across a change to summer time (the United States', 8 March 2026): V8
    reads the zone once per process, so each zone draws in an interpreter of its own."""
    rows = [{"at": "2026-03-07", "orders": 3}, {"at": "2026-03-08T12:00:00", "orders": 5}, {"at": "2026-03-10"}]
    spec = {
        "data": {"values": rows},
        "mark": "line",
        "encoding": {
            "x": {"field": "at", "type": "temporal", "axis": {"format": "%b %d %H:%M"}},
            "y": {"field": "orders", "type": "quantitative"},
        },
        "width": 300,
        "config": {"font": "Courier Prime"},
    }
    code = (
        "import hashlib, json, sys\n"
        "from pathlib import Path\n"
        "from tabard.engine import render_chart\n"
        "svg = render_chart(json.loads(sys.argv[1]), [Path(sys.argv[2])]).svg\n"
        "print(hashlib.sha256(svg.encode()).hexdigest())\n"
    )
    digests = {
        zone: subprocess.run(
            [sys.executable, "-c", code, json.dumps(spec), str(COURIER)],
            env={**os.environ, "TZ": zone},
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout.strip()
        for zone in ("UTC", "Pacific/Kiritimati", "America/Los_Angeles")
    }
    assert len(set(digests.values())) == 1, digests
    assert texts(render_chart(spec, [COURIER]).svg)[0] == "Mar 07 00:00"


def test_the_scripts_a_page_runs_are_the_vega_the_charts_are_drawn_with():
    utc, vega, vega_lite = chart_scripts()
    assert "getUTC" in utc
    assert ").vega={}" in vega[:400]
    assert '"6.4.1"' in vega_lite[:400]


# --- Mermaid ----------------------------------------------------------------------------------------------------------

STOCK = {"htmlLabels": False, "securityLevel": "strict", "deterministicIds": True, "fontFamily": "Courier Prime"}
"""Mermaid's own look, its labels SVG text in Courier Prime."""
SVG = "{http://www.w3.org/2000/svg}"


def boxes(svg: str) -> dict[str, tuple[float, ...]]:
    """Each element's `data-box`, by its first text."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    return {
        "".join(next(element.iter(f"{SVG}text")).itertext()).strip(): tuple(
            map(float, element.get("data-box", "").split())
        )
        for element in root.iter()
        if element.get("data-box")
    }


@pytest.mark.parametrize("letters", [20, 24, 30])
def test_mermaid_draws_a_box_round_its_label_as_typst_measures_it(letters):
    """A label in a monospace font, long enough to set its node's width, fits inside it as Typst measures it at
    Mermaid 12's own type size (its style sheet's `font-size: 14px`); Mermaid's estimate (0.55 em a letter, Courier's
    are 0.6) would draw the box too narrow."""
    label = "A" * letters
    config = {**STOCK, "flowchart": {"wrappingWidth": 1000}}  # one line
    drawn = render_mermaid(f"flowchart LR\n  a[{label}]", config, [COURIER], {}, "g.node")
    assert drawn.kind == "flowchart-v2"
    assert ElementTree.fromstring(drawn.svg).get("id") == "mermaid"  # noqa: S314  (our own output)
    assert drawn.smallest == 14
    [(width, _)] = measure([(label, "Courier Prime", 14, 400)], [COURIER])
    assert width <= boxes(drawn.svg)[label][2]


def test_mermaid_gives_each_rect_the_corners_its_style_sheet_gives_it():
    """usvg (the PDF, the PNG) reads corners only as attributes."""
    config = {**STOCK, "themeCSS": ".node rect { rx: 7px; ry: 5px; }"}
    root = ElementTree.fromstring(render_mermaid("flowchart LR\n  a[One] --> b[Two]", config, [COURIER], {}, "").svg)  # noqa: S314  (our own output)
    rects = [rect for rect in root.iter(f"{SVG}rect") if rect.get("class") == "basic label-container"]
    assert len(rects) == 2
    assert {(rect.get("rx"), rect.get("ry")) for rect in rects} == {("7", "5")}


@pytest.mark.parametrize(
    ("size", "pixels"),
    [
        pytest.param("2ex", 16, id="an ex is half an em where the font's x-height is unknown (CSS Values 4)"),
        pytest.param("1.5rem", 24, id="a rem is the root's size"),
        pytest.param("12pt", 16, id="72 points make the inch 96 pixels make"),
        pytest.param("150%", 24, id="a percentage of the parent's size"),
    ],
)
def test_mermaid_reads_a_type_size_in_every_unit(size, pixels):
    """A label set in a size of another unit is measured and reported at its size in pixels (the root is 16)."""
    config = {
        **STOCK,
        "themeVariables": {"fontSize": "16px"},
        "themeCSS": f".text-inner-tspan {{ font-size: {size}; }}",  # a label's words, in its 16 px line
    }
    drawn = render_mermaid("flowchart LR\n  a[One]", config, [COURIER], {}, "")
    assert drawn.smallest == pixels


def test_mermaid_draws_an_icon_of_a_pack_it_is_given():
    pack = {"prefix": "demo", "width": 24, "height": 24, "icons": {"dot": {"body": '<circle cx="12" cy="12" r="5"/>'}}}
    source = 'flowchart LR\n  a@{ icon: "demo:dot", form: "square", label: "Dot" }'
    drawn = render_mermaid(source, STOCK, [COURIER], {"demo": pack}, "")
    assert '<circle cx="12" cy="12" r="5"' in drawn.svg


def test_a_mermaid_mistake_comes_back_with_mermaids_message():
    with pytest.raises(InvalidError, match=r"Mermaid cannot draw it: .*line 2"):
        render_mermaid("flowchart LR\n  a --> -->", STOCK, [COURIER], {}, "")


def test_mermaid_draws_the_same_in_another_process():
    source = "flowchart LR\n  a[Return box] --> b[Sorting desk]"
    code = (
        "import hashlib, json, sys\n"
        "from pathlib import Path\n"
        "from tabard.engine import render_mermaid\n"
        "svg = render_mermaid(sys.argv[1], json.loads(sys.argv[2]), [Path(sys.argv[3])], {}, 'g.node').svg\n"
        "print(hashlib.sha256(svg.encode()).hexdigest())\n"
    )
    there = subprocess.run(
        [sys.executable, "-c", code, source, json.dumps(STOCK), str(COURIER)],
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout.strip()
    here = render_mermaid(source, STOCK, [COURIER], {}, "g.node").svg
    assert hashlib.sha256(here.encode()).hexdigest() == there


# --- without an extra -------------------------------------------------------------------------------------------------

CHART = 'tb.figure({"data": {"values": [{"a": 1}]}, "mark": "bar", "encoding": {"y": {"field": "a"}}})'
WITHOUT = [
    pytest.param(
        "py_mini_racer",
        "r = tb.Report('Core')\nr.add('A line.')\nfor kind in ('pdf', 'png', 'svg', 'html', 'docx'):\n"
        "    r.save(f'report.{kind}')\n"
        "d = tb.Deck('Core')\nd.slide('A slide', 'A line.')\nfor kind in ('pdf', 'html', 'pptx'):\n"
        "    d.save(f'deck.{kind}')\n"
        "c = tb.Document('Core')\nc.page(layout='card-back', company='Fernhill', line='fernhill.example')\n"
        "c.save('card.pdf')\nc.save('card.pptx')",
        None,
        id="without V8 a report, a deck and a document save in every format",
    ),
    pytest.param(
        "py_mini_racer",
        f"r = tb.Report('Chart')\nr.add({CHART})\nr.save('chart.pdf')",
        'ExtraError: a chart needs V8: pip install "tabard[charts]"',
        id="without V8 a chart names the extra charts",
    ),
    pytest.param(
        "py_mini_racer",
        "g = tb.Diagram()\ng.link(g.add('A'), g.add('B'))\nd = tb.Deck('Diagram')\nd.slide('A diagram', g)\n"
        "d.save('diagram.html')",
        'ExtraError: a diagram needs V8: pip install "tabard[diagrams]"',
        id="without V8 a diagram names the extra diagrams",
    ),
    pytest.param(
        "py_mini_racer",
        "tb.Diagram.from_mermaid('flowchart LR\\n  a --> b')",
        'ExtraError: a Mermaid diagram needs V8: pip install "tabard[mermaid]"',
        id="without V8 a Mermaid diagram names the extra mermaid",
    ),
    pytest.param(
        "matplotlib",
        "tb.chart()",
        'ExtraError: tabard.chart() needs matplotlib: pip install "tabard[matplotlib]"',
        id="without matplotlib tb.chart names the extra matplotlib",
    ),
]


@pytest.mark.parametrize(("module", "script", "error"), WITHOUT)
def test_without_an_extra_the_core_draws_and_what_needs_it_names_it(module, script, error, tmp_path):
    # a fresh process: the module not installed, as a user without the extra has it (its import fails)
    done = subprocess.run(
        [sys.executable, "-c", f"import sys\nsys.modules[{module!r}] = None\nimport tabard as tb\n{script}"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if error is None:
        assert (done.returncode, done.stderr) == (0, "")
    else:
        assert done.returncode == 1
        assert error in done.stderr


def test_a_mermaid_drawing_that_takes_longer_than_its_budget_is_refused_not_leaked_from_v8():
    with pytest.raises(InvalidError, match="takes longer than"):
        render_mermaid("flowchart LR\n  a --> b", STOCK, [COURIER], {}, "", seconds=0.001)
    drawn = render_mermaid("flowchart LR\n  a --> b", STOCK, [COURIER], {}, "")
    assert "<svg" in drawn.svg  # the runtime draws on after the refusal
