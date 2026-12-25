"""`Diagram.from_mermaid`: a diagram of any kind Mermaid draws, drawn by Mermaid itself in the brand, through tabard's
public interface (the diagram, its drawing, documents saved from it).

Oracles: the text the source writes (each label is drawn), the brand's own colours, the run itself (the same bytes in
another process, after other brands and modes), the allowlist (`still` drops nothing from a drawing), the page (every
id a style sheet selects is one of its own).
"""

import hashlib
import re
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Callable

import html5lib
import pytest

import tabard as tb
from tabard import engine, mermaid
from tabard.drawing import still
from tabard.errors import InvalidError

BRAND = tb.Brand.load("tabard")
WIDE = 4000.0
"""A place wider than any diagram here: each draws at its natural size."""
SVG = "{http://www.w3.org/2000/svg}"

KINDS = {
    "flowchart": ("flowchart LR\n  web[Web app] -->|HTTPS| api[Orders API]\n  api --> db[(Orders DB)]", "api"),
    "sequence": (
        "sequenceDiagram\n  participant S as Shopper\n  participant A as Orders API\n  S->>A: POST /orders",
        "A",
    ),
    "state": ("stateDiagram-v2\n  [*] --> Open\n  Open --> Paid: pay\n  Paid --> [*]", "Paid"),
    "class": ("classDiagram\n  class Order {\n    +total: int\n  }\n  Order --> Line : holds", "Order"),
    "er": ("erDiagram\n  ORDER ||--o{ LINE : holds", "ORDER"),
    "gantt": (
        "gantt\n  dateFormat YYYY-MM-DD\n  section Build\n  Design :d1, 2026-01-05, 5d\n  Code :d2, after d1, 9d",
        "d1",
    ),
    "mindmap": ("mindmap\n  root((Orders))\n    Web\n    Shop", "Web"),
    "architecture": (
        "architecture-beta\n  service api(lucide:server)[Orders API]\n  service db(lucide:database)[Orders DB]\n"
        "  api:R --> L:db",
        "api",
    ),
}
"""Each kind whose nodes tabard finds: a source, and a node's Mermaid id (a mindmap's: its label)."""
OTHERS = {
    "pie": 'pie title Orders\n  "Web" : 60\n  "Shop" : 40',
    "block": 'block-beta\n  columns 2\n  web["Web"] api["API"]',
    "kanban": "kanban\n  todo[To do]\n    t1[Design]\n  done[Done]\n    t2[Ship]",
    "requirement": "requirementDiagram\n  requirement fast {\n    id: 1\n    text: Under a second\n  }",
    "journey": "journey\n  title Placing an order\n  section Browse\n    Find a product: 4: Shopper\n"
    "    Compare prices: 3: Shopper\n  section Buy\n    Pay by card: 2: Shopper, Bank\n"
    "    Track it: 4: Shopper, Courier",
    "timeline": "timeline\n  title Shop releases\n  2023 : Beta\n  2024 : Basket : Card payments\n  2025 : Mobile app\n"
    "  2026 : General release",
    "quadrant": "quadrantChart\n  title Channels by reach and cost\n  x-axis Low cost --> High cost\n"
    "  y-axis Few orders --> Many orders\n  quadrant-1 Expand\n  quadrant-2 Promote\n  quadrant-3 Review\n"
    "  quadrant-4 Keep\n  Web: [0.3, 0.6]\n  Shop: [0.45, 0.23]\n  Phone: [0.57, 0.69]\n  Market: [0.78, 0.34]",
    "xychart": 'xychart-beta\n  title "Orders"\n  x-axis [jan, feb, mar, apr, may, jun]\n'
    '  y-axis "Orders (thousands)" 0 --> 50\n  bar [12, 18, 25, 31, 40, 46]\n  line [10, 16, 22, 30, 38, 44]',
    "gitGraph": 'gitGraph\n  commit id: "basket"\n  branch payments\n  checkout payments\n  commit id: "card form"\n'
    '  commit id: "refunds" tag: "v0.2"\n  checkout main\n  merge payments tag: "v1.0"\n  commit id: "notes"',
    "sankey": "sankey-beta\n\nWeb,Orders,70\nShop,Orders,30\nOrders,Posted,45\nOrders,Collected,55",
    "packet": 'packet-beta\n  title Order record\n  0-15: "Source port"\n  16-23: "Kind"\n  24-31: "Flags"\n'
    '  32-63: "Target port"',
    "radar": 'radar-beta\n  title Channels\n  axis speed["Speed"], cost["Cost"], reach["Reach"], care["Care"]\n'
    '  axis range["Range"]\n  curve web["Web"]{4, 3, 2, 5, 4}\n  curve shop["Shop"]{5, 2, 4, 3, 3}\n  max 5',
    "treemap": 'treemap-beta\n"Orders"\n    "Online"\n        "Web": 50\n        "App": 20\n    "Shop": 30',
    "c4": 'C4Context\n  title Placing an order\n  Person(shopper, "Shopper", "Buys online")\n'
    '  System(shop, "Shop", "Sells")\n  System_Ext(bank, "Bank", "Takes payment")\n'
    '  System_Ext(courier, "Courier", "Delivers")\n  Rel(shopper, shop, "Buys", "HTTPS")\n'
    '  Rel(shop, bank, "Charges", "ISO")\n  Rel(shop, courier, "Ships", "API")',
}
"""Every other kind Mermaid 12 draws: no node to give a tooltip or a level. Each writes every kind of text it has (a
title, axes, legends, labels and values), so its sizes are all seen."""
CROWDED = {("c4", "natural"), ("c4", "a4-page"), ("c4", "slide"), ("journey", "slide")}
"""Where Mermaid 12 sets texts over each other or over a shape, whatever the brand: a C4 diagram's relation labels sit
at the middle of straight lines across its grid of elements, over a neighbour; a journey on a slide is as tall as
Mermaid fixes it, so its text is drawn larger against it, and its people's names, a fixed 20 units apart, meet."""
WRITTEN = {
    "flowchart": ["Web app", "HTTPS", "Orders API", "Orders DB"],
    "sequence": ["Shopper", "Orders API", "POST /orders"],
    "state": ["Open", "Paid", "pay"],
    "class": ["Order", "+total: int", "Line", "holds"],
    "er": ["ORDER", "LINE", "holds"],
    "gantt": ["Build", "Design", "Code"],
    "mindmap": ["Orders", "Web", "Shop"],
    "architecture": ["Orders API", "Orders DB"],
    "pie": ["Orders", "Web", "Shop"],
    "block": ["Web", "API"],
    "kanban": ["To do", "Design", "Done", "Ship"],
    "requirement": ["fast", "Under a second"],
    "journey": ["Placing an order", "Browse", "Find a product", "Courier"],
    "timeline": ["Shop releases", "2023", "Basket", "General release"],
    "quadrant": ["Channels by reach and cost", "Low cost", "Many orders", "Expand", "Market"],
    "xychart": ["Orders", "jan", "jun", "Orders (thousands)"],
    "gitGraph": ["main", "payments", "card form", "v1.0"],
    "sankey": ["Web", "Shop", "Posted", "Collected"],
    "packet": ["Order record", "Source port", "Target port", "63"],
    "radar": ["Channels", "Speed", "Range", "Web", "Shop"],
    "treemap": ["Online", "Web", "App", "Shop"],
    "c4": ["Placing an order", "Shopper", "Courier", "Charges", "[ISO]"],
}
"""The words each source writes, which its drawing shows."""
SOURCES = {**{kind: source for kind, (source, _) in KINDS.items()}, **OTHERS}


def parsed(svg: str) -> ElementTree.Element:
    return ElementTree.fromstring(svg)  # noqa: S314  (our own output)


def shown(svg: str) -> str:
    """Every text of the drawing, each a word apart."""
    return " ".join(" ".join("".join(text.itertext()).split()) for text in parsed(svg).iter(f"{SVG}text"))


def node(svg: str, name: str) -> ElementTree.Element:
    """The element a drawing marks as the node with Mermaid id `name`."""
    [found] = [element for element in parsed(svg).iter() if element.get("data-node") == name]
    return found


# --- every kind draws, in the brand -----------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", SOURCES)
def test_every_kind_draws_each_word_its_source_writes_as_a_still_drawing(kind):
    drawing = tb.Diagram.from_mermaid(SOURCES[kind], title=kind).draw(BRAND, "light", "page", WIDE)
    text = shown(drawing.svg)
    assert [word for word in WRITTEN[kind] if word not in text] == []
    root = parsed(drawing.svg)
    before = ElementTree.tostring(root)
    still(root, ("#", "data:"))
    assert ElementTree.tostring(root) == before, "the allowlist finds nothing to drop"


@pytest.mark.parametrize("kind", [kind for kind in SOURCES if (kind, "natural") not in CROWDED])
def test_every_kind_draws_legibly_at_its_natural_size(kind, tmp_path):
    assert tb.Diagram.from_mermaid(SOURCES[kind]).save(tmp_path / f"{kind}.svg") == []


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_a_diagram_draws_in_the_brands_colours_of_each_mode(mode):
    style = BRAND.style("diagram", mode, "page")
    svg = tb.Diagram.from_mermaid(KINDS["flowchart"][0]).draw(BRAND, mode, "page", WIDE).svg.lower()
    assert {style.node.lower(), style.node_border.lower(), style.link.lower()} <= set(re.findall(r"#[0-9a-f]{6}", svg))


def test_each_node_rect_carries_the_corners_its_style_sheet_gives_it():
    """usvg, which draws the PDF and the PNG, reads a rect's corners only as attributes."""
    root = parsed(tb.Diagram.from_mermaid(KINDS["flowchart"][0]).draw(BRAND, "light", "page", WIDE).svg)
    sheet = "".join(style.text or "" for style in root.iter(f"{SVG}style"))
    [radius] = set(re.findall(r"rect\.label-container[^{]*\{\s*rx:\s*([\d.]+)px", sheet))
    rects = [rect for rect in root.iter(f"{SVG}rect") if "label-container" in (rect.get("class") or "")]
    assert len(rects) == 2
    assert {rect.get("rx") for rect in rects} == {radius}


def test_a_wide_flowchart_in_an_a4_column_says_its_text_falls_below_the_minimum(tmp_path):
    """Mermaid keeps the direction a source names, as tabard keeps a flow given; the document says so."""
    source = "flowchart LR\n  " + " --> ".join(f"n{index}[Step number {index}]" for index in range(9))
    report = tb.Report("Wide")
    report.add(tb.figure(tb.Diagram.from_mermaid(source, title="Steps")))
    [problem] = report.save(tmp_path / "wide.pdf")
    assert problem.what == "text set below the minimum size"
    assert "Steps" in problem.where


def a_report(diagram: tb.Diagram) -> tb.Report:
    report = tb.Report("Orders")
    report.add(tb.figure(diagram, caption="Placing an order"))
    return report


def a_deck(diagram: tb.Diagram) -> tb.Deck:
    deck = tb.Deck("Orders")
    deck.slide("Placing an order", diagram)
    return deck


PLACES: dict[str, Callable[[tb.Diagram], tb.Report | tb.Deck]] = {"a4-page": a_report, "slide": a_deck}
"""Where a typical diagram of each kind must fit: an A4 report's column, a 16:9 slide's body."""


@pytest.mark.parametrize(
    ("kind", "place"), [(kind, place) for kind in SOURCES for place in PLACES if (kind, place) not in CROWDED]
)
def test_every_kind_fits_an_a4_page_and_a_slide_with_its_text_at_the_minimum_or_above(kind, place, tmp_path):
    """Its text at the brand's sizes, nothing over anything else (`test_where_mermaid_crowds_a_drawing_it_says_so`)."""
    assert PLACES[place](tb.Diagram.from_mermaid(SOURCES[kind], title=kind)).save(tmp_path / f"{kind}.pdf") == []


MESSAGES = (
    "pay",
    "check the card",
    "the card is valid",
    "post the order now",
    "write it to the ledger",
    "send the customer a receipt mail",
)
"""A sequence's messages, of one to six words."""


PARTICIPANTS = ("Shop", "API gateway service", "Orders", "Payments", "Ledger", "Mailer")
"""A sequence's participants, one with a name long enough to wrap."""
REPLY, NOTE = "done,<br/>with its receipt", "checks the token and its scope"


def lanes(count: int) -> str:
    """A sequence of the first `count` of `PARTICIPANTS`, each message of `MESSAGES` from one to the next, a `REPLY`
    on two lines and a `NOTE` wrapped to its lane."""
    lines = ["sequenceDiagram", *(f"  participant p{at} as {name}" for at, name in enumerate(PARTICIPANTS[:count]))]
    lines += [f"  p{at % count}->>p{(at + 1) % count}: {words}" for at, words in enumerate(MESSAGES)]
    lines += [f"  p{count - 1}-->>p0: {REPLY}", f"  Note over p1: {NOTE}"]
    return "\n".join(lines)


COLUMN = 330.0
"""A docs site's column, in points: the width a sequence of up to six participants fits."""


@pytest.mark.parametrize("count", [3, 4, 5, 6])
def test_a_sequence_of_up_to_six_participants_fits_a_column_with_its_text_at_the_minimum_or_above(count):
    """Its lanes share the column out, each message wrapped to its lane: the drawing shrinks to the column no further
    than its smallest text stays at the brand's minimum."""
    drawn = mermaid.render(lanes(count), BRAND, "light", "page", (COLUMN, None), {})
    assert drawn.smallest * min(1.0, COLUMN / drawn.width) >= BRAND.size("minimum", "page")


@pytest.mark.parametrize("count", [3, 4, 5, 6])
def test_a_sequence_in_too_narrow_a_place_takes_lanes_as_narrow_as_its_widest_word(count):
    """Where no lane can be narrow enough, each is as wide as the widest word it shows, measured in the participants'
    type, the larger and bolder (an independent oracle), and its padding either side, the next a node's gap away; the
    whole a margin in either side (the brand's `label-gap`, `node-gap` and `margin`). One point of tolerance a lane,
    Mermaid's rounding to whole units."""
    style = BRAND.style("diagram", "light", "page")
    shown = [*PARTICIPANTS[:count], *MESSAGES, REPLY, NOTE]
    words = {word for text in shown for word in text.replace("<br/>", " ").split()}
    family = BRAND.font("body").family
    measured = engine.measure([(f"{w} ", family, style.size, style.weight) for w in words], BRAND.font_files)
    widest = max(width for width, _ in measured)  # each with a space after it, as Mermaid measures a word it wraps
    lane = widest + 2 * style.label_gap * style.size
    bound = count * lane + (count - 1) * style.node_gap * style.size + 2 * style.margin * style.size
    drawn = mermaid.render(lanes(count), BRAND, "light", "page", (100.0, None), {})
    assert drawn.width <= bound + count


@pytest.mark.parametrize("count", [3, 6])
def test_a_line_the_source_breaks_itself_stays_inside_its_participant_and_its_note(count, tmp_path):
    """Mermaid keeps the lines of a name or a note the source breaks itself, each in a box as wide as they are, wider
    than its lane: no text crosses its box or meets another (the column may shrink it below the minimum)."""
    source = lanes(count).replace("API gateway service", "API gateway service<br/>at the edge")
    source = source.replace(NOTE, "checks the token and its scope<br/>before it lets it through")
    problems = a_report(tb.Diagram.from_mermaid(source, title="Paying")).save(tmp_path / "paying.pdf")
    assert {problem.what for problem in problems} <= {"text set below the minimum size"}


@pytest.mark.parametrize(
    ("line", "colour"),
    [
        ("box Shop", None),
        ("box rgb(42, 157, 143) Shop", "rgb(42, 157, 143)"),
        ("box Aqua Shop", "Aqua"),
        ("box RebeccaPurple Shop", "RebeccaPurple"),
        ("box aqua Marine Shop", "aqua"),
    ],
    ids=[
        "a title",
        "a colour and a title",
        "a colour name and a title",
        "a CSS Color 4 name",
        "a lower-case name and a title",
    ],
)
def test_a_sequence_box_draws_its_title_in_the_colour_its_source_names(line, colour):
    source = f"sequenceDiagram\n  {line}\n    participant S as Shopper\n  end\n  participant A as API\n  S->>A: order"
    svg = tb.Diagram.from_mermaid(source).draw(BRAND, "light", "page", WIDE).svg
    assert "Shop" in shown(svg).split()
    assert colour is None or f'fill="{colour}"' in svg


@pytest.mark.parametrize(
    "source",
    [
        'flowchart LR\n  a["The owner gets a card with a recommendation"] --> b["Owner decides"]',
        'flowchart TB\n  a["Lead sends a recommendation"] --> b{"Owner agrees with the recommendation?"}',
    ],
    ids=["node", "diamond"],
)
def test_a_flowchart_wraps_a_word_wider_than_its_nodes_whole(source):
    """The original case: "recommendation", wider than the brand's `node-width`, which Mermaid broke between its
    letters ("recommendati" / "on"), stays whole on a line of its own and inside its node."""
    drawing = tb.Diagram.from_mermaid(source).draw(BRAND, "light", "page", WIDE)
    lines = wrapped(drawing.svg)
    assert "recommendation" in lines
    assert {word for line in lines for word in line.split()} <= set(source.replace('"', " ").split())
    assert drawing.problems == ()


def test_a_flowchart_breaks_a_label_without_spaces_between_its_characters():
    """Chinese and Japanese break a line between any two characters: a label with no space still wraps."""
    label = "群れの中で一番強い者が最後まで勝ち残るという古い考え方"
    source = f'flowchart LR\n  a["{label}"] --> b["終わり"]'
    lines = wrapped(tb.Diagram.from_mermaid(source).draw(BRAND, "light", "page", WIDE).svg)
    assert len(lines) > 2
    assert "".join(lines) == label + "終わり"


def wrapped(svg: str) -> list[str]:
    """The lines Mermaid wrapped its labels into, in order."""
    return [
        "".join(line.itertext())
        for line in parsed(svg).iter(f"{SVG}tspan")
        if "text-outer-tspan" in line.get("class", "")
    ]


def test_a_sequence_wraps_words_written_with_entities_whole():
    """Mermaid writes `#lt;` and `#59;` as `<` and `;`: a word holding them is measured as shown, wrapped whole."""
    source = lanes(6) + "\n  p0->>p1: start #lt;name#gt; #lt;model#gt; #lt;effort#gt;#59; done"
    texts = mermaid.render(source, BRAND, "light", "page", (COLUMN, None), {}).texts
    assert {"<name>", "<model>", "<effort>;"} <= {word for text in texts for word in text.split()}


@pytest.mark.parametrize(
    "note", ["nowrap:stamps<br/>it", "wrap:stamps<br/>it", "stamps<br/>it"], ids=["nowrap", "wrap", "none"]
)
def test_a_note_the_source_breaks_shows_its_words_and_no_prefix(note):
    """However the source says a broken note wraps (Mermaid's `nowrap:`, `wrap:`, nothing), it shows its words only."""
    source = f"sequenceDiagram\n  participant A\n  participant B\n  A->>B: x\n  Note over B: {note}\n"
    assert {"stamps", "it"} <= set(mermaid.render(source, BRAND, "light", "page", None, {}).texts)


@pytest.mark.parametrize("text", ["iiiiii ii", "WWW MM"], ids=["narrow letters", "wide letters"])
def test_a_sequence_s_note_in_a_lane_as_wide_as_it_stays_on_one_line(text):
    """Its lane is as wide as its longest line, measured in the brand's font whatever the letters: Mermaid wraps the
    note only where it is wider."""
    source = f"sequenceDiagram\n  participant A\n  participant B\n  A->>B: x\n  Note right of B: {text}\n"
    assert text in mermaid.render(source, BRAND, "light", "page", None, {}).texts


def svg_height(svg: str) -> float:
    return float(ElementTree.fromstring(svg).attrib["height"].removesuffix("pt"))  # noqa: S314  (our own drawing)


def test_a_small_diagram_on_a_slide_grows_with_its_area_keeping_its_shape():
    """Mermaid draws small: on a slide its drawing fills the area's width (here the tighter side), keeping its shape,
    so its height grows in step with the width (a scaling is linear: equal steps of width, equal steps of height;
    0.1 pt tolerance, the SVG's rounding), and never past the area."""
    diagram = tb.Diagram.from_mermaid("flowchart LR\n  a[Order] --> b[Pack]")
    brand = tb.Brand.load()
    tall = 2000.0  # room enough that the width limits it
    heights = [svg_height(diagram.draw(brand, "light", "slide", width, tall).svg) for width in (600, 900, 1200)]
    assert heights[1] - heights[0] == pytest.approx(heights[2] - heights[1], abs=0.1)
    assert heights[0] < heights[1] < heights[2] <= tall


@pytest.mark.parametrize(("kind", "place"), sorted(CROWDED))
def test_where_mermaid_crowds_a_drawing_it_says_so(kind, place, tmp_path):
    """Mermaid 12 places these itself, and tabard does not move what it places: the document says where texts meet
    each other or a shape (`CROWDED`)."""
    diagram = tb.Diagram.from_mermaid(SOURCES[kind], title=kind)
    problems = (
        diagram.save(tmp_path / f"{kind}.svg")
        if place == "natural"
        else PLACES[place](diagram).save(tmp_path / f"{kind}.pdf")
    )
    assert problems
    assert {problem.what for problem in problems} <= {"two texts overlap", "a text crosses a shape's edge"}


SERIES = ["journey", "timeline", "xychart", "gitGraph", "sankey", "radar", "treemap"]
"""The kinds that tell their parts apart by colour: a section, a series, a branch, a flow."""


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("kind", SERIES)
def test_a_kind_that_tells_its_parts_apart_by_colour_takes_the_brands_series(kind, mode):
    svg = tb.Diagram.from_mermaid(SOURCES[kind]).draw(BRAND, mode, "page", WIDE).svg.lower()
    first, second, *_ = BRAND.color("series", mode)
    assert {first.lower(), second.lower()} <= set(re.findall(r"#[0-9a-f]{6}", svg))


FRAMED = {
    "sequence-framed": "sequenceDiagram\n  autonumber\n  box Shop\n    participant S as Shopper\n  end\n"
    "  actor C as Courier\n  participant A as Orders API\n  Note over S,A: Order\n  S->>+A: POST /orders\n"
    "  alt paid\n    A-->>S: 201\n  else declined\n    A--xS: 402\n  end\n  loop daily\n    A-)C: pick list\n  end\n"
    "  critical ship\n    C->>A: picked\n  end\n  rect rgb(0, 0, 0)\n    Note right of C: rect is the source's own\n"
    "  end\n  A-->>-S: shipped",
    "state-composite": "stateDiagram-v2\n  [*] --> Open\n  state Open {\n    [*] --> Basket\n    Basket --> [*]\n  }\n"
    "  state choice <<choice>>\n  Open --> choice\n  choice --> Paid\n  choice --> Lost\n  state fork <<fork>>\n"
    "  Paid --> fork\n  fork --> Packed\n  note right of Paid: settled\n  Lost --> [*]",
}
"""Parts of a sequence and a state diagram the sources above leave out: notes, frames, boxes, actors, activations,
numbers, a composite state, a choice, a fork, a note."""
OWN_COLOURS = {"sequence-framed": {"#000000"}}
"""What a source paints in colours of its own (a sequence's `rect rgb(...)`): Mermaid keeps them, as the guide says."""


@pytest.mark.parametrize("kind", [*SOURCES, *FRAMED])
def test_every_colour_a_drawing_carries_is_the_brands(kind, tmp_path, light_only_kit, colors_of, colors_in):
    """Every colour in the markup, painted or not (an attribute a style sheet overrides, a rule nothing it draws
    matches, a marker nothing uses), is one of the brand's: a made-up kit's light mode, the theme's dark one."""
    kit = tb.Brand.load(light_only_kit(tmp_path / "fernhill"))
    diagram = tb.Diagram.from_mermaid({**SOURCES, **FRAMED}[kind])
    for brand, mode in ((kit, "light"), (BRAND, "dark")):
        found = colors_in(diagram.draw(brand, mode, "page", WIDE).svg)
        assert found - colors_of(brand) - OWN_COLOURS.get(kind, set()) == set(), mode


@pytest.mark.parametrize("make", [a_report, a_deck], ids=["a4-page", "slide"])
def test_a_mermaid_drawing_says_where_its_texts_overlap(make, tmp_path):
    """Two points at one place: Mermaid sets their labels over each other, and tabard does not move them."""
    source = "quadrantChart\n  x-axis Low --> High\n  y-axis Few --> Many\n  Web shop: [0.25, 0.25]\n"
    source += "  Web store: [0.25, 0.25]"
    problems = make(tb.Diagram.from_mermaid(source, title="Channels")).save(tmp_path / "channels.pdf")
    overlaps = [problem for problem in problems if problem.what == "two texts overlap"]
    assert overlaps
    assert all("Channels" in problem.where and "Web shop" in problem.why for problem in overlaps)


def test_a_radar_takes_in_its_legend():
    """Mermaid sizes a radar's box without its legend, which it sets right of the plot: the drawing takes in each name,
    measured in the brand's font from where it starts (a radar moves its parts by translations only)."""
    source = 'radar-beta\n  axis a["Speed"], b["Cost"], c["Reach"]\n  curve web["Orders on the web"]{1, 2, 3}'
    drawn = mermaid.render(source, BRAND, "light", "slide", (881.0, 394.0), {})
    shift = re.search(r"translate\(([-\d.]+) ", drawn.group.get("transform", ""))
    assert shift is not None
    right = -float(shift[1]) + drawn.width / drawn.scale  # the drawing's right edge, in Mermaid's units
    size = BRAND.style("chart", "light", "slide").size  # a legend's names are a chart's labels

    def ends(element: ElementTree.Element, x: float) -> list[tuple[str, float]]:
        moved = re.match(r"translate\(([-\d.]+)", element.get("transform", ""))
        x += 0.0 if moved is None else float(moved[1])
        if "radarLegendText" in (element.get("class") or ""):
            [(wide, _)] = engine.measure([(element.text or "", BRAND.font("body").family, size, 400)], BRAND.font_files)
            return [(element.text or "", x + float(element.get("x", "0")) + wide / drawn.scale)]
        return [end for child in element for end in ends(child, x)]

    [(name, end)] = ends(drawn.group, 0.0)
    assert end <= right + 0.5, f"{name!r} ends at {end:.1f}, the drawing at {right:.1f}"


def test_a_c4_diagram_draws_its_boxes_and_words_in_the_brands_colours():
    """C4 paints each box and its words in their own style, not by the style sheet: a system as a node, an external
    one as a box, the words in the text colour (Mermaid sets them white)."""
    style = BRAND.style("diagram", "light", "page")
    root = parsed(tb.Diagram.from_mermaid(SOURCES["c4"]).draw(BRAND, "light", "page", WIDE).svg)
    fills = {
        (element.tag.removeprefix(SVG), fill.lower())
        for element in root.iter()
        for fill in re.findall(r"(?<![-\w])fill:\s*(#[0-9a-fA-F]{6})", element.get("style") or "")
    }
    assert {fill for tag, fill in fills if tag == "rect"} == {style.node.lower(), style.box.lower()}
    assert {fill for tag, fill in fills if tag == "text"} == {style.text.lower()}


@pytest.mark.parametrize(("suffix", "make"), [(".docx", a_report), (".pptx", a_deck)])
def test_a_diagram_reaches_office_as_a_picture_and_its_fallback(suffix, make, tmp_path):
    """Word and PowerPoint get the drawing as SVG (its text outlined) with a PNG for apps that draw no SVG."""
    assert make(tb.Diagram.from_mermaid(KINDS["sequence"][0])).save(tmp_path / f"orders{suffix}") == []
    with zipfile.ZipFile(tmp_path / f"orders{suffix}") as saved:
        media = [name.rsplit(".", 1)[-1] for name in saved.namelist() if "/media/" in name]
    assert {"svg", "png"} <= set(media)


# --- drawn the same everywhere ----------------------------------------------------------------------------------------

DRAW = (
    "import hashlib, sys\nimport tabard as tb\n"
    "for theme, mode, source in [*{before}, ('tabard', 'light', sys.argv[1])]:\n"
    "    svg = tb.Diagram.from_mermaid(source).draw(tb.Brand.load(theme), mode, 'page', 4000.0).svg\n"
    "print(hashlib.sha256(svg.encode()).hexdigest())\n"
)


@pytest.mark.parametrize("kind", ["sequence", "class"])
def test_a_diagram_draws_the_same_bytes_whatever_a_process_drew_before(kind):
    """Mermaid numbers a sequence's participants and a class's ids on from one drawing to the next in a process, and
    keeps the config it was given last: drawn first, or after others in another theme and mode, it is the same."""
    source = KINDS[kind][0]
    others = [("moraine", "dark", KINDS["class"][0]), ("sunmoth", "light", KINDS["sequence"][0])]
    digests = {
        subprocess.run(
            [sys.executable, "-c", DRAW.format(before=before), source],
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout.strip()
        for before in ([], others)
    }
    here = tb.Diagram.from_mermaid(source).draw(BRAND, "light", "page", WIDE).svg
    assert digests == {hashlib.sha256(here.encode()).hexdigest()}


# --- tooltips and levels on Mermaid's nodes ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_a_node_of_each_kind_carries_its_tooltip_and_opens_its_level(kind):
    source, name = KINDS[kind]
    inside = tb.Diagram("Inside")
    inside.add("Detail")
    drawing = tb.Diagram.from_mermaid(source, tooltips={name: "Holds the orders"}, inside={name: inside}).draw(
        BRAND, "light", "page", WIDE
    )
    marked = node(drawing.svg, name)
    assert marked.get("data-tooltip") == "Holds the orders"
    assert marked.get("data-opens") == "1"
    assert [badge.get("class") for badge in marked.iter() if badge.get("class") == "opens"] == ["opens"]
    assert 'data-level="1"' in drawing.svg


def test_a_tabard_node_opens_a_mermaid_level_and_a_mermaid_node_one_of_tabards_own():
    api = tb.Diagram.from_mermaid(KINDS["sequence"][0], title="Placing an order")
    shop = tb.Diagram("Shop")
    shop.add("Checkout", inside=api)
    drawing = shop.draw(BRAND, "light", "page", WIDE)
    assert 'data-opens="1"' in drawing.svg
    assert "POST /orders" in shown(drawing.svg)


def test_the_data_table_lists_each_node_and_where_its_links_lead():
    drawing = tb.Diagram.from_mermaid(KINDS["flowchart"][0], tooltips={"db": "Nightly backup"}).draw(
        BRAND, "light", "page", WIDE
    )
    assert drawing.data is not None
    rows = {row[drawing.data.columns.index("Node")]: row for row in drawing.data.rows}
    assert set(rows) == {"Web app", "Orders API", "Orders DB"}
    assert rows["Web app"][drawing.data.columns.index("Links to")] == "Orders API (HTTPS)"
    assert rows["Orders DB"][drawing.data.columns.index("Note")] == "Nightly backup"


def test_a_kind_without_nodes_puts_its_words_in_the_data_table():
    drawing = tb.Diagram.from_mermaid(OTHERS["pie"]).draw(BRAND, "light", "page", WIDE)
    assert drawing.data is not None
    [row] = drawing.data.rows
    assert all(word in " ".join(row) for word in WRITTEN["pie"])


# --- icons, Lucide's and the kit's ------------------------------------------------------------------------------------

GLYPH = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M1 1h8v8H1z" fill="#12AB34"/></svg>'


def test_a_node_takes_an_icon_of_the_kit(tmp_path, light_only_kit):
    kit = tb.Brand.load(
        light_only_kit(tmp_path / "kit", '[icons]\nhub = "icons/hub.svg"\n', **{"icons/hub.svg": GLYPH})
    )
    source = 'flowchart LR\n  h@{ icon: "kit:hub", form: "square", label: "Hub" } --> d@{ icon: "lucide:database" }'
    svg = tb.Diagram.from_mermaid(source).draw(kit, "light", "page", WIDE).svg
    assert "#12AB34" in svg.upper()


@pytest.mark.parametrize(
    ("source", "message"),
    [
        pytest.param(
            'flowchart LR\n  a@{ icon: "lucide:databse" }', "did you mean 'database'", id="a Lucide misspelling"
        ),
        pytest.param(
            "architecture-beta\n  service a(kit:hub)[A]",
            "kit icon 'hub' matches nothing: there is no kit icon to choose from",
            id="kit",
        ),
    ],
)
def test_an_icon_neither_lucide_nor_the_kit_has_is_refused_when_drawn(source, message):
    diagram = tb.Diagram.from_mermaid(source)
    with pytest.raises(InvalidError, match=re.escape(message)):
        diagram.draw(BRAND, "light", "page", WIDE)


# --- mistakes -----------------------------------------------------------------------------------------------------

OWN = tb.Diagram("Own")
NODES = (OWN.add("a"), OWN.add("b"))
"""Two nodes of a diagram of tabard's own."""


@pytest.mark.parametrize(
    ("call", "message"),
    [
        pytest.param(lambda: tb.Diagram.from_mermaid("flowchart LR\n  a --> -->"), "line 2", id="Mermaid's mistake"),
        pytest.param(lambda: tb.Diagram.from_mermaid("no diagram"), "No diagram type", id="no kind"),
        pytest.param(
            lambda: tb.Diagram.from_mermaid("zenuml\n  title Order\n  Client->Shop.order()"),
            "ZenUML is not supported: write it as a sequenceDiagram",
            id="zenuml names the kind to use",
        ),
        pytest.param(
            lambda: tb.Diagram.from_mermaid("---\ntitle: Order\n---\n%% a note\n\n  zenuml\n  Client->Shop.order()"),
            "ZenUML is not supported",
            id="zenuml after front matter and a comment",
        ),
        pytest.param(
            lambda: tb.Diagram.from_mermaid("\n" * 64 + "no diagram"),
            "No diagram type",
            id="a long run of blank lines before the kind is read in linear time",
        ),
        pytest.param(
            lambda: tb.Diagram.from_mermaid(KINDS["flowchart"][0], tooltips={"apj": "x"}),
            "tooltips: node 'apj' is not one of",
            id="an unknown node names the closest",
        ),
        pytest.param(
            lambda: tb.Diagram.from_mermaid(OTHERS["pie"], inside={"Web": tb.Diagram()}),
            "inside: node 'Web' matches nothing: there is no node to choose from",
            id="a kind without nodes",
        ),
        pytest.param(
            lambda: tb.Diagram.from_mermaid(KINDS["flowchart"][0], tooltips={"api": " "}), "tooltip", id="blank"
        ),
        pytest.param(lambda: tb.Diagram.from_mermaid("graph LR\n a-->b").add("c"), "drawn by Mermaid", id="add"),
        pytest.param(
            lambda: tb.Diagram.from_mermaid("graph LR\n a-->b").box("c").__enter__(), "drawn by Mermaid", id="box"
        ),
        pytest.param(lambda: tb.Diagram.from_mermaid("graph LR\n a-->b").link(*NODES), "drawn by Mermaid", id="link"),
    ],
)
def test_a_mistake_raises_at_once_naming_it(call, message):
    with pytest.raises(InvalidError, match=re.escape(message)):
        call()


@pytest.mark.parametrize(
    "character",
    [
        pytest.param("\x00", id="NUL"),
        pytest.param("\x08", id="backspace"),
        pytest.param("\x1f", id="a control character"),
        pytest.param("\ufffe", id="a noncharacter"),
        pytest.param("\ud800", id="a lone surrogate"),
    ],
)
def test_a_source_with_a_character_xml_cannot_carry_is_refused_not_a_parse_error(character):
    with pytest.raises(InvalidError, match="cannot be drawn"):
        tb.Diagram.from_mermaid(f"flowchart LR\n  a[A{character}] --> b[B]")


# --- a source is untrusted text -------------------------------------------------------------------------------------

UNTRUSTED = {
    "a click calling a function": "flowchart LR\n  a[A] --> b[B]\n  click a call alert(1)",
    "a click to a javascript: address": 'flowchart LR\n  a[A] --> b[B]\n  click a "javascript:alert(1)"',
    "a click to a web address": 'flowchart LR\n  a[A] --> b[B]\n  click a "https://example.invalid/click"',
    "a directive loosening security and restyling": (
        '%%{init: {"securityLevel": "loose", "htmlLabels": true, "theme": "dark",'
        ' "themeCSS": ".node { opacity: 0 }"}}%%\nflowchart LR\n  a[A] --> b[B]'
    ),
    "front matter loosening security": (
        "---\nconfig:\n  securityLevel: loose\n  htmlLabels: true\n  theme: dark\n---\nflowchart LR\n  a[A] --> b[B]"
    ),
    "markup in labels": (
        'flowchart LR\n  a[A] --> b[B]\n  b --> c["<img src=x onerror=alert(1)>"]'
        '\n  b --> d["<script>alert(2)</script>"]'
    ),
    "a state's class asking for a file": (
        "stateDiagram-v2\n  A --> B\n  classDef x fill:url(https://example.invalid/st)\n  class A x"
    ),
    "a class's style asking for a file": (
        "classDiagram\n  class A\n  class B\n  style A fill:url(https://example.invalid/cs)"
    ),
}
KEYFRAMES = re.compile(r"@keyframes[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}")


@pytest.mark.parametrize("source", UNTRUSTED.values(), ids=UNTRUSTED.keys())
def test_an_untrusted_source_draws_a_still_drawing_in_the_brand_that_reaches_nothing_else(source, tmp_path):
    """Mermaid's strict security and the keys tabard sets stay (labels SVG text, the brand's look); tabard's allowlist
    keeps no script, event, link or request; every rule of a drawing's style sheet selects inside that drawing."""
    report = tb.Report("Untrusted")
    report.add(tb.figure(tb.Diagram.from_mermaid(source)))
    report.save(tmp_path / "untrusted.html", mode="light")
    source_text = (tmp_path / "untrusted.html").read_text(encoding="utf-8")
    assert "example.invalid" not in source_text
    assert "javascript:" not in source_text.lower()
    root = html5lib.parse(source_text, namespaceHTMLElements=False)
    ids = {element.get("id") for element in root.iter() if element.get("id")}
    drawings = list(root.iter(f"{SVG}svg"))
    inside = [element for drawing in drawings for element in drawing.iter()]
    assert [e.tag for e in inside if not e.tag.startswith(SVG)] == []  # no script, no foreign object: nothing else
    assert [name for e in inside for name in e.attrib if name.lower().startswith("on")] == []
    for style in (e for e in inside if e.tag == f"{SVG}style"):
        for prelude in re.findall(r"([^{}]+)\{", KEYFRAMES.sub("", style.text or "")):
            scopes = [re.match(r"#([\w-]+)", selector.strip()) for selector in prelude.split(",")]
            assert all(scope is not None and scope[1] in ids for scope in scopes), prelude
    assert {"A", "B"} <= {word for text in drawings[0].iter(f"{SVG}text") for word in "".join(text.itertext()).split()}
    assert BRAND.style("diagram", "light", "page").node.lower() in source_text.lower()


# --- scenes: a source cut by `%% scene: <note>` markers ---------------------------------------------------------------

FLOW_TOLD = """flowchart LR
    reader[Reader] -->|drops| drop[Return box]
    %% scene: Each book is scanned and sorted
    subgraph room [Back room]
        sort[Sorting]
        %% scene: Torn books go to the repair desk
        fix[Repair desk]
    end
    drop -->|scan| sort
    sort -.->|torn| fix
    %% scene: Every book ends on its shelf
    sort --> shelves[Shelves]
    fix --> shelves
"""
"""A flowchart told in three scenes, the second cut inside a subgraph (closed with `end` to read the part before)."""
SEQUENCE_TOLD = """sequenceDiagram
    participant Reader
    participant Desk
    participant Catalogue
    %% scene: The reader hands the book in
    Reader->>Desk: Return the book
    %% scene: The desk scans it and the catalogue answers
    Desk->>Catalogue: Scan the barcode
    Catalogue-->>Desk: Shelf mark 823.9
    %% scene: A receipt goes back
    Desk-->>Reader: Receipt
"""
"""The design's sequence told in three scenes."""


def level_of(diagram: tb.Diagram) -> ElementTree.Element:
    """The top level of `diagram` drawn at its natural size."""
    root = ElementTree.fromstring(diagram.draw(BRAND, "light", "page", WIDE).svg)  # noqa: S314  (our own drawing)
    [level] = [group for group in root.iter(f"{SVG}g") if group.get("data-level") == "0"]
    return level


def comes(level: ElementTree.Element, found: dict[str, ElementTree.Element]) -> dict[str, int]:
    """The scene each of `found` (by name, elements of `level`) comes in: the first its part, or the part holding it,
    shows in (`data-scenes`); 0 for a part in every scene."""
    parents = {child: parent for parent in level.iter() for child in parent}
    scenes = {}
    for name, element in found.items():
        holder: ElementTree.Element | None = element
        while holder is not None and holder.get("data-scenes") is None:
            holder = parents.get(holder)
        scenes[name] = 0 if holder is None else min(int(scene) for scene in holder.attrib["data-scenes"].split())
    return scenes


def texts_of(level: ElementTree.Element, words: tuple[str, ...]) -> dict[str, ElementTree.Element]:
    """The first text of `level` (outside any halo) that says each of `words`."""
    parents = {child: parent for parent in level.iter() for child in parent}

    def in_halo(element: ElementTree.Element) -> bool:
        holder = parents.get(element)
        while holder is not None:
            if holder.get("class") == "halo":
                return True
            holder = parents.get(holder)
        return False

    texts = [text for text in level.iter(f"{SVG}text") if not in_halo(text)]
    return {word: next(text for text in texts if word in "".join(text.itertext())) for word in words}


def test_a_flowchart_s_scene_brings_the_nodes_links_and_subgraphs_its_part_names_first():
    level = level_of(tb.Diagram.from_mermaid(FLOW_TOLD, title="Returns"))
    nodes = {element.attrib["data-node"]: element for element in level.iter() if element.get("data-node")}
    links = {element.attrib["data-id"]: element for element in level.iter(f"{SVG}path") if element.get("data-id")}
    labels = texts_of(level, ("drops", "scan", "torn", "Back room"))
    assert comes(level, nodes) == {"reader": 0, "drop": 0, "sort": 1, "fix": 2, "shelves": 3}
    assert comes(level, links) == {
        "L_reader_drop_0": 0,
        "L_drop_sort_0": 2,  # written after the subgraph's second scene began
        "L_sort_fix_0": 2,
        "L_sort_shelves_0": 3,
        "L_fix_shelves_0": 3,
    }
    assert comes(level, labels) == {"drops": 0, "scan": 2, "torn": 2, "Back room": 1}  # a box with its first node


def test_a_sequence_s_scene_brings_what_its_part_of_the_source_draws_participants_in_every_scene():
    level = level_of(tb.Diagram.from_mermaid(SEQUENCE_TOLD, title="A return at the desk"))
    words = ("Return the book", "Scan the barcode", "Shelf mark 823.9", "Receipt", "Reader", "Catalogue")
    assert comes(level, texts_of(level, words)) == {
        "Return the book": 1,
        "Scan the barcode": 2,
        "Shelf mark 823.9": 2,
        "Receipt": 3,
        "Reader": 0,
        "Catalogue": 0,
    }
    lines = [element for element in level.iter(f"{SVG}line") if element.get("data-et") == "message"]
    assert [comes(level, {"line": line})["line"] for line in lines] == [1, 2, 2, 3]


EDGES = {  # a sequence's second scene: what stands at the cut, and the scene it comes in
    "a note ending the first scene": (
        "  A->>B: First\n  Note right of B: stamps it\n  %% scene: Second\n  B->>A: Second\n",
        "stamps it",
        1,
    ),
    "a note opening the second scene": (
        "  A->>B: First\n  %% scene: Second\n  Note right of B: stamps it\n  B->>A: Second\n",
        "stamps it",
        2,
    ),
    "a loop opening the second scene": (
        "  A->>B: First\n  %% scene: Second\n  loop every copy\n  B->>A: Second\n  end\n",
        "every copy",
        2,
    ),
    "a cut inside a loop": (
        "  A->>B: First\n  loop every copy\n  B->>A: Inside\n  %% scene: Second\n  A->>B: Second\n  end\n",
        "every copy",
        1,
    ),
}


@pytest.mark.parametrize(("body", "word", "scene"), EDGES.values(), ids=EDGES.keys())
def test_a_sequence_part_at_a_scene_s_edge_comes_with_the_source_that_writes_it(body, word, scene):
    source = f"sequenceDiagram\n  participant A\n  participant B\n  %% scene: First\n{body}"
    level = level_of(tb.Diagram.from_mermaid(source))
    found = comes(level, texts_of(level, (word, "First", "Second")))
    assert found == {word: scene, "First": 1, "Second": 2}


@pytest.mark.parametrize(("opened", "scene"), [("before", 1), ("after", 2)], ids=["in the first", "in the second"])
def test_an_activation_comes_in_the_scene_that_opens_it(opened, scene):
    first = "  A->>B: First\n" + ("  activate B\n" if opened == "before" else "")
    second = ("  activate B\n" if opened == "after" else "") + "  B->>A: Second\n  deactivate B\n"
    source = (
        f"sequenceDiagram\n  participant A\n  participant B\n  %% scene: First\n{first}  %% scene: Second\n{second}"
    )
    level = level_of(tb.Diagram.from_mermaid(source))
    activations = [element for element in level.iter(f"{SVG}rect") if "activation" in element.get("class", "")]
    assert [comes(level, {"activation": each})["activation"] for each in activations][:1] == [scene]


def test_a_sequence_without_markers_is_a_still():
    level = level_of(tb.Diagram.from_mermaid(KINDS["sequence"][0]))
    assert [element for element in level.iter() if element.get("data-scenes")] == []


def test_what_a_mermaid_scene_brings_has_a_hidden_halo_in_the_highlight_colour():
    level = level_of(tb.Diagram.from_mermaid(SEQUENCE_TOLD))
    halos = [group for group in level.iter(f"{SVG}g") if group.get("class") == "halo"]
    assert {group.get("data-halo") for group in halos} == {"1", "2", "3"}
    highlight = BRAND.style("diagram", "light", "page").highlight
    for group in halos:
        assert group.get("display") == "none"
        assert all(highlight in (shape.get("style") or "") for shape in group.iter() if shape.get("style"))


@pytest.mark.parametrize("source", [FLOW_TOLD, SEQUENCE_TOLD], ids=["flowchart", "sequence"])
def test_a_pdf_of_a_mermaid_diagram_told_in_scenes_is_byte_for_byte_the_one_without(source, tmp_path):
    plain = "\n".join(line for line in source.splitlines() if "%% scene:" not in line)
    made = []
    for name, text in (("told", source), ("plain", plain)):
        report = tb.Report("Returns")
        report.add(tb.figure(tb.Diagram.from_mermaid(text, title="Returns")))
        report.save(tmp_path / f"{name}.pdf")
        made.append((tmp_path / f"{name}.pdf").read_bytes())
    assert made[0] == made[1]


def test_each_mermaid_scene_is_a_row_of_the_table():
    data = tb.Diagram.from_mermaid(FLOW_TOLD, title="Returns").draw(BRAND, "light", "page", 400).data
    assert data is not None
    rows = [dict(zip(data.columns, row, strict=True)) for row in data.rows]
    assert [(row["Scene"], row["Note"]) for row in rows if not row["Node"]] == [
        ("1", "Each book is scanned and sorted"),
        ("2", "Torn books go to the repair desk"),
        ("3", "Every book ends on its shelf"),
    ]
    assert {row["Node"]: row["Scene"] for row in rows if row["Node"]} == {
        "Reader": "",
        "Return box": "",
        "Sorting": "1",
        "Repair desk": "2",
        "Shelves": "3",
    }


@pytest.mark.parametrize(
    ("source", "message"),
    [
        pytest.param('pie\n  %% scene: Slices\n  "A" : 1', "not a Mermaid pie", id="another kind"),
        pytest.param("flowchart LR\n  a --> b\n  %% scene:   \n  b --> c", "line 3: a scene needs a note", id="blank"),
        pytest.param(
            "flowchart LR\n  a --> b\n  %% scene: Nothing\n  %% a comment\n  %% scene: More\n  b --> c",
            "line 3: scene 'Nothing' brings nothing",
            id="empty",
        ),
        pytest.param(
            "flowchart LR\n  a --> b\n  %% scene: Last", "line 3: scene 'Last' brings nothing", id="empty last"
        ),
    ],
)
def test_a_marker_mistake_raises_at_once_naming_its_line(source, message):
    with pytest.raises(InvalidError, match=re.escape(message)):
        tb.Diagram.from_mermaid(source)
