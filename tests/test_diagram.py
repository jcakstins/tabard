"""Diagrams through their public contract: what `draw` and `save` give for a diagram built with `Diagram`'s calls.

The geometry oracle is brute force over the drawn SVG: every node's rectangle against every other and against each
box; every straight piece of every link; each link's ends against its nodes' borders. Expected sizes come from the
brand's own published values, never from the drawing code.
"""

import contextlib
import importlib.util
import itertools
import math
import re
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from PIL import Image, ImageSequence

import tabard as tb
from tabard import InvalidError
from tabard.brand import contrast
from tabard.diagram import Diagram, Flow
from tabard.engine import measure

SVG = "{http://www.w3.org/2000/svg}"
EPSILON = 0.02  # the SVG writes coordinates to two decimals
BRAND = tb.Brand.load("tabard")
WIDE = 100_000.0  # a slot wider than any diagram here: drawn at its natural size


@dataclass(frozen=True)
class Rect:
    left: float
    top: float
    right: float
    bottom: float

    def overlaps(self, other: "Rect") -> bool:
        return (
            self.left < other.right - EPSILON
            and other.left < self.right - EPSILON
            and self.top < other.bottom - EPSILON
            and other.top < self.bottom - EPSILON
        )

    def holds(self, other: "Rect") -> bool:
        return (
            self.left <= other.left + EPSILON
            and other.right <= self.right + EPSILON
            and self.top <= other.top + EPSILON
            and other.bottom <= self.bottom + EPSILON
        )

    def borders(self, x: float, y: float) -> bool:
        on_side = abs(x - self.left) <= EPSILON or abs(x - self.right) <= EPSILON
        on_end = abs(y - self.top) <= EPSILON or abs(y - self.bottom) <= EPSILON
        within_x = self.left - EPSILON <= x <= self.right + EPSILON
        within_y = self.top - EPSILON <= y <= self.bottom + EPSILON
        return (on_side and within_y) or (on_end and within_x)


def rect(element: ElementTree.Element) -> Rect:
    x, y, width, height = (float(element.attrib[key]) for key in ("x", "y", "width", "height"))
    return Rect(x, y, x + width, y + height)


@dataclass(frozen=True)
class Drawn:
    """What a drawn diagram shows, read from its SVG."""

    nodes: dict[str, Rect]  # by label
    extents: dict[str, list[tuple[float, float]]]  # by node label: where each of its lines of text starts and ends
    boxes: dict[str, Rect]  # by title
    titles: dict[str, tuple[float, float]]  # by title: where it starts and ends
    links: list[tuple[str, str, list[tuple[str, float, float]], tuple[float, float]]]  # from, to, path, tip
    texts: list[ElementTree.Element]
    labels: dict[int, tuple[float, float]]  # by the link's place in `links`: the centre of its label
    patches: dict[int, Rect]  # by the link's place in `links`: its label's patch


PIECE = re.compile(r"([MLA])(?:[-\d.]+,[-\d.]+ 0 0 [01] )?(-?[\d.]+),(-?[\d.]+)")  # a command and the point it ends at


def first(group: ElementTree.Element, tag: str) -> ElementTree.Element:
    return group.findall(f"{SVG}{tag}")[0]


def read(svg: str) -> Drawn:
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    names: dict[str, str] = {}
    nodes: dict[str, Rect] = {}
    extents: dict[str, list[tuple[float, float]]] = {}
    box_rects: dict[str, Rect] = {}
    box_titles: dict[str, str] = {}
    title_extents: dict[str, tuple[float, float]] = {}
    links = []
    labels = {}
    patches = {}
    for group in root.iter(f"{SVG}g"):
        kind = group.attrib.get("class")
        if kind == "node":
            label = first(group, "text").text or ""
            names[group.attrib["data-node"]] = label
            nodes[label] = rect(first(group, "rect"))
            extents[label] = [extent(text) for text in group.findall(f"{SVG}text")]
        elif kind == "box":
            box_rects[group.attrib["data-box"]] = rect(first(group, "rect"))
        elif kind == "box-title":
            box_titles[group.attrib["data-box"]] = first(group, "text").text or ""
            title_extents[group.attrib["data-box"]] = extent(first(group, "text"))
    for group in root.iter(f"{SVG}g"):
        if group.attrib.get("class") == "link":
            [path] = group.findall(f"{SVG}path")
            pieces = [(command, float(x), float(y)) for command, x, y in PIECE.findall(path.attrib["d"])]
            arrows = group.findall(f"{SVG}polygon")
            x, y = pieces[-1][1:] if not arrows else map(float, arrows[0].attrib["points"].split()[0].split(","))
            links.append((names[group.attrib["data-from"]], names[group.attrib["data-to"]], pieces, (x, y)))
            for patch in group.findall(f"{SVG}rect"):
                box = rect(patch)
                labels[len(links) - 1] = ((box.left + box.right) / 2, (box.top + box.bottom) / 2)
                patches[len(links) - 1] = box
    boxes = {box_titles[key]: box for key, box in box_rects.items()}
    titles = {box_titles[key]: span for key, span in title_extents.items()}
    return Drawn(nodes, extents, boxes, titles, links, list(root.iter(f"{SVG}text")), labels, patches)


def extent(text: ElementTree.Element) -> tuple[float, float]:
    """Where a line of text starts and ends, its width measured by the engine in the font the SVG names."""
    font = BRAND.font("body")
    size, weight = float(text.attrib["font-size"]), int(text.attrib["font-weight"])
    family = text.attrib["font-family"].split(",")[0]  # the font; a generic family after it stands in when missing
    [(width, _)] = measure([(text.text or "", family, size, weight)], font.files)
    x = float(text.attrib["x"])
    return (x, x + width) if text.attrib["text-anchor"] == "start" else (x - width / 2, x + width / 2)


def width_of(svg: str) -> float:
    """The drawing's width in points: a unitless width would be CSS pixels, three quarters of a point each."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    assert root.attrib["width"].endswith("pt")
    assert root.attrib["height"].endswith("pt")
    return float(root.attrib["width"].removesuffix("pt"))


# --- the layout: a brute-force oracle over random diagrams ------------------------------------------------------------

ICONS = [None, "user", "server", "database"]


@st.composite
def plans(draw: st.DrawFn) -> dict:
    """A random diagram, as data: nodes (each in a box or none), nested boxes (each with a node of its own), links."""
    boxes = draw(st.integers(0, 3))
    parents = [draw(st.sampled_from([None, *range(box)])) for box in range(boxes)]
    count = draw(st.integers(max(boxes, 1), 10))
    homes = list(range(boxes)) + [draw(st.sampled_from([None, *range(boxes)])) for _ in range(count - boxes)]
    nodes = [
        {
            "label": f"N{index}" + draw(st.sampled_from(["", " service", " a longer name"])),
            "detail": draw(st.sampled_from([None, "detail", "two\nlines"])),
            "icon": draw(st.sampled_from(ICONS)),
            "highlight": draw(st.booleans()),
            "home": home,
        }
        for index, home in enumerate(homes)
    ]
    links = draw(
        st.lists(
            st.fixed_dictionaries(
                {
                    "ends": st.tuples(st.integers(0, count - 1), st.integers(0, count - 1)),
                    "label": st.sampled_from([None, "scan", "a long label"]),
                    "dashed": st.booleans(),
                    "highlight": st.booleans(),
                    "arrow": st.booleans(),
                }
            ),
            max_size=12,
        )
    )
    return {"flow": draw(st.sampled_from(["right", "down"])), "parents": parents, "nodes": nodes, "links": links}


def build(plan: dict) -> Diagram:
    g = Diagram("Random", flow=plan["flow"])
    made = {}

    def fill(box: int | None) -> None:
        for index, node in enumerate(plan["nodes"]):
            if node["home"] == box:
                made[index] = g.add(
                    node["label"], detail=node["detail"], icon=node["icon"], highlight=node["highlight"]
                )
        for child, parent in enumerate(plan["parents"]):
            if parent == box:
                with g.box(f"B{child}"):
                    fill(child)

    fill(None)
    for link in plan["links"]:
        source, target = link["ends"]
        g.link(
            made[source], made[target], link["label"], **{key: link[key] for key in ("dashed", "highlight", "arrow")}
        )
    return g


def ancestors(plan: dict, box: int | None) -> Iterator[int]:
    while box is not None:
        yield box
        box = plan["parents"][box]


LOOPS = {  # found by a longer run: many loops on one node, one with an arrow
    "flow": "right",
    "parents": [],
    "nodes": [{"label": "N0", "detail": None, "icon": None, "highlight": False, "home": None}],
    "links": [
        {"ends": (0, 0), "label": None, "dashed": False, "highlight": False, "arrow": index == 0} for index in range(10)
    ],
}


@settings(max_examples=30)
@given(plans())
@example(LOOPS)
def test_nodes_never_overlap_boxes_hold_their_nodes_and_links_run_straight_between_borders(plan):
    drawn = read(build(plan).draw(BRAND, "light", "page", WIDE).svg)
    labels = [node["label"] for node in plan["nodes"]]
    assert sorted(drawn.nodes) == sorted(labels)
    for index, first in enumerate(labels):
        for second in labels[index + 1 :]:
            assert not drawn.nodes[first].overlaps(drawn.nodes[second]), (first, second)
    for node in plan["nodes"]:
        inside = set(ancestors(plan, node["home"]))
        for box in range(len(plan["parents"])):
            if box in inside:
                assert drawn.boxes[f"B{box}"].holds(drawn.nodes[node["label"]]), (node["label"], box)
            else:
                assert not drawn.boxes[f"B{box}"].overlaps(drawn.nodes[node["label"]]), (node["label"], box)
    for first, parent in enumerate(plan["parents"]):
        for second in range(first + 1, len(plan["parents"])):
            if plan["parents"][second] == parent:
                assert not drawn.boxes[f"B{first}"].overlaps(drawn.boxes[f"B{second}"]), (first, second)
    for label, rect_of in drawn.nodes.items():
        for left, right in drawn.extents[label]:
            assert rect_of.left <= left, (label, left, rect_of)
            assert right <= rect_of.right, (label, right, rect_of)
    for title, (left, right) in drawn.titles.items():
        assert drawn.boxes[title].left <= left, (title, left)
        assert right <= drawn.boxes[title].right, (title, right)
    assert len(drawn.links) == len(plan["links"])
    routes = [corners(pieces, tip) for _, _, pieces, tip in drawn.links]
    for source, target, pieces, tip in drawn.links:
        assert_calm(drawn, source, target, pieces, tip)
    for index, (x, y) in drawn.labels.items():  # a label sits on its own link (a loop's sits beside it, as ELK puts it)
        if drawn.links[index][0] == drawn.links[index][1]:
            continue
        assert any(piece(start, end).holds(Rect(x, y, x, y)) for start, end in itertools.pairwise(routes[index])), (
            drawn.links[index][:2],
            (x, y),
            routes[index],
        )
    for one, other in itertools.combinations(range(len(routes)), 2):  # two links never share a stretch of line
        for first_piece in itertools.pairwise(routes[one]):
            for second_piece in itertools.pairwise(routes[other]):
                assert not shared(first_piece, second_piece), (drawn.links[one][:2], drawn.links[other][:2])


LABELLED_LOOPS = {  # two labelled loops on one node, running down: their labels close to each other and the node
    "flow": "down",
    "parents": [],
    "nodes": [{"label": "N0", "detail": None, "icon": None, "highlight": False, "home": None}],
    "links": [
        {"ends": (0, 0), "label": label, "dashed": False, "highlight": False, "arrow": True}
        for label in ("scan", "a long label")
    ],
}


def meet(first: Rect, second: Rect) -> bool:
    """Whether two rectangles share more than half a point across and down: more than an edge and its rounding."""
    across = min(first.right, second.right) - max(first.left, second.left)
    down = min(first.bottom, second.bottom) - max(first.top, second.top)
    return across > 0.5 and down > 0.5


@settings(max_examples=30)
@given(plans())
@example(LABELLED_LOOPS)
def test_each_label_over_a_node_or_another_label_is_one_problem(plan):
    drawing = build(plan).draw(BRAND, "light", "page", WIDE)
    drawn = read(drawing.svg)
    patches = list(drawn.patches.values())
    found = sum(meet(patch, node) for patch in patches for node in drawn.nodes.values())
    found += sum(meet(first, second) for first, second in itertools.combinations(patches, 2))
    assert len([problem for problem in drawing.problems if "label" in problem.what]) == found


def assert_calm(
    drawn: Drawn, source: str, target: str, pieces: list[tuple[str, float, float]], tip: tuple[float, float]
):
    """A link runs straight from its source's border to its target's, steps only where needed, keeps clear of boxes'
    borders and passes through no other node."""
    (_, x, y), *rest = pieces
    assert drawn.nodes[source].borders(x, y), (source, x, y)
    assert drawn.nodes[target].borders(*tip), (target, tip)
    for command, next_x, next_y in rest:
        if command == "L":
            assert abs(next_x - x) <= EPSILON or abs(next_y - y) <= EPSILON, (source, target, pieces)
        x, y = next_x, next_y
    route = corners(pieces, tip)
    for index in range(1, len(route) - 2):  # a short step between two pieces running the same way...
        (ax, ay), (bx, by), (cx, cy), (dx, dy) = route[index - 1 : index + 3]
        same_way = (bx - ax) * (dx - cx) + (by - ay) * (dy - cy) > 0
        if same_way and abs(cx - bx) + abs(cy - by) < STEP - EPSILON:
            assert (index, index + 2) == (1, len(route) - 1), (source, target, route)  # ...only between ends
    for start, end in itertools.pairwise(route):
        for title, box in drawn.boxes.items():
            distance, inside = clearance(box, start, end)
            assert distance >= (PAD if inside else CLEAR) - EPSILON, (source, target, title, route, box)
        for label, node in drawn.nodes.items():
            if label not in (source, target):
                assert not node.overlaps(piece(start, end)), (source, target, label, route)


# inside a box, a link keeps from its border the space it keeps from nodes and other links (the box's padding is wider,
# but ELK lets a link that enters a box beside its target's corner come a little nearer); outside, at least half of it
# (ELK routes a link around a box to its target this close); nearer reads as running on the border
PAD = BRAND.style("diagram").link_gap * BRAND.size("label", "page")
CLEAR = PAD / 2


def clearance(box: Rect, start: tuple[float, float], end: tuple[float, float]) -> tuple[float, bool]:
    """How far a straight piece of a link runs from the box's sides parallel to it, where it runs alongside them
    (infinite where it only crosses the border or runs elsewhere), and whether it runs inside the box."""
    (x1, y1), (x2, y2) = start, end
    if abs(y1 - y2) <= EPSILON:  # horizontal: against the top and bottom sides
        alongside = min(max(x1, x2), box.right) - max(min(x1, x2), box.left) > EPSILON
        distance = min(abs(y1 - box.top), abs(y1 - box.bottom)) if alongside else math.inf
        return distance, box.top < y1 < box.bottom
    alongside = min(max(y1, y2), box.bottom) - max(min(y1, y2), box.top) > EPSILON
    distance = min(abs(x1 - box.left), abs(x1 - box.right)) if alongside else math.inf
    return distance, box.left < x1 < box.right


def shared(first: tuple[tuple[float, float], ...], second: tuple[tuple[float, float], ...]) -> bool:
    """Whether two straight pieces run along one line for more than a point's breadth."""
    one, other = piece(*first), piece(*second)
    if one.top == one.bottom and other.top == other.bottom and abs(one.top - other.top) <= EPSILON:
        return min(one.right, other.right) - max(one.left, other.left) > EPSILON
    if one.left == one.right and other.left == other.right and abs(one.left - other.left) <= EPSILON:
        return min(one.bottom, other.bottom) - max(one.top, other.top) > EPSILON
    return False


def piece(start: tuple[float, float], end: tuple[float, float]) -> Rect:
    """A straight piece of a link as a (thin) rectangle."""
    (x1, y1), (x2, y2) = start, end
    return Rect(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))


# a step shorter than half the space between links is straightened: the brand's published lengths, in points
STEP = BRAND.style("diagram").link_gap * BRAND.size("label", "page") / 2


def corners(pieces: list[tuple[str, float, float]], tip: tuple[float, float]) -> list[tuple[float, float]]:
    """The turning points of a drawn link: each rounded corner (an arc) back to the corner it rounds."""
    route = [pieces[0][1:]]
    x, y = route[0]
    for command, next_x, next_y in pieces[1:]:
        if command == "A":
            last_x, last_y = route[-1]
            route.append((next_x, y) if abs(x - last_x) >= abs(y - last_y) else (x, next_y))
        x, y = next_x, next_y
    return [*route, tip]


def returns(note: str | None = None, inside: Diagram | None = None) -> Diagram:
    """A book's way back, with `note`; its shelves open `inside`."""
    g = Diagram("How a library book comes back", flow="right", note=note)
    drop = g.add("Return box", icon="inbox")
    with g.box("Back room"):
        sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode", highlight=True)
        repair = g.add("Repair desk", detail="glue and tape", icon="wrench")
    shelves = g.add("Shelves", icon="library", inside=inside)
    g.link(drop, sort, "scan")
    g.link(sort, repair, "torn", dashed=True)
    g.link(sort, shelves, highlight=True)
    return g


def test_a_link_into_a_box_between_level_nodes_runs_straight():
    """ELK leaves fractions of a point where a link crosses a box's border; drawn, they would be a visible kink."""
    box_to_sorting = [
        link for link in read(returns().draw(BRAND, "light", "page", WIDE).svg).links if link[0] == "Return box"
    ]
    [(_, _, pieces, _)] = box_to_sorting
    assert [command for command, _, _ in pieces] == ["M", "L"]


def test_a_link_that_must_step_leaves_its_node_straight_and_steps_between_nodes():
    """The owner's case: Sorting links to Shelves, outside its box and lower, past Repair desk beside it in the box; the
    link must step down, and does so midway between Sorting and Repair desk, not right at Sorting."""
    g = Diagram(flow="right")
    drop = g.add("Return box", icon="inbox")
    with g.box("Back room"):
        sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode", highlight=True)
        repair = g.add("Repair desk", detail="glue and tape", icon="wrench")
    shelves = g.add("Shelves", detail="open stacks", icon="library")
    g.link(drop, sort, "scan", highlight=True)
    g.link(sort, repair, "torn")
    g.link(sort, shelves, "reshelve", dashed=True)
    drawn = read(g.draw(BRAND, "light", "page", WIDE).svg)
    [(_, _, pieces, tip)] = [link for link in drawn.links if link[1] == "Shelves"]
    route = corners(pieces, tip)
    sorting_right, repair_left = drawn.nodes["Sorting"].right, drawn.nodes["Repair desk"].left
    assert len(route) == 4  # out, one step, on to Shelves
    assert route[1][0] == pytest.approx((sorting_right + repair_left) / 2, abs=BEND)


BEND = BRAND.style("diagram").bend * BRAND.size("label", "page")  # a corner's radius, in points


def test_the_same_calls_draw_the_same_svg():
    assert returns().draw(BRAND, "light", "page", 500).svg == returns().draw(BRAND, "light", "page", 500).svg


def test_both_modes_place_everything_alike_in_their_own_colours():
    light, dark = (returns().draw(BRAND, mode, "page", WIDE).svg for mode in ("light", "dark"))
    assert (read(light).nodes, read(light).boxes) == (read(dark).nodes, read(dark).boxes)
    assert BRAND.color("background", "dark") in dark
    assert BRAND.color("background", "dark") not in light


@pytest.mark.parametrize(
    ("changes", "ground"),
    [
        pytest.param({}, False, id="the theme's: clear, so a slide's or a page's art shows through"),
        pytest.param({"diagram": {"background": "none"}}, False, id="none: clear"),
        pytest.param({"diagram": {"background": "surface"}}, True, id="a role: a ground of its own"),
    ],
)
def test_a_diagram_draws_a_ground_under_it_only_when_its_kit_names_one(changes, ground):
    root = ElementTree.fromstring(returns().draw(BRAND.replace(changes), "light", "page", WIDE).svg)  # noqa: S314  (our own output)
    view = [float(part) for part in root.attrib["viewBox"].split()]
    covers = [
        rect
        for rect in root.iter(f"{SVG}rect")
        if [float(rect.get(key, 0)) for key in ("x", "y", "width", "height")] == pytest.approx(view, abs=EPSILON)
    ]
    assert bool(covers) == ground


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_built_in_theme_keeps_colour_out_of_fills(mode):
    """The owner's rule for the theme: colour marks (outlines, icons, links; the red secondary on the highlighted
    path), it never fills; every area a diagram fills, icon tiles and highlighted nodes included, is one of the brand's
    neutral grounds."""
    root = ElementTree.fromstring(returns().draw(BRAND, mode, "page", WIDE).svg)  # noqa: S314  (our own output)
    fills = {rect.attrib["fill"] for rect in root.iter(f"{SVG}rect") if "fill" in rect.attrib}  # icons: strokes only
    neutral = {BRAND.color(role, mode) for role in ("background", "surface", "sunken")}
    assert fills <= neutral, fills - neutral
    assert BRAND.color("secondary", mode) in {element.attrib.get("stroke") for element in root.iter()}


def test_a_diagram_is_measured_with_the_fonts_it_is_drawn_with_whichever_role_holds_them():
    """Text is drawn by family from every font the brand has: a kit whose heading and body share a family at different
    weights draws a label as a kit holding both weights in each role does, so it is laid out the same."""
    regular, bold = "fonts/Figtree-Regular.ttf", "fonts/Figtree-Bold.ttf"
    split = BRAND.replace({"fonts": {"heading": [bold], "body": [regular]}})
    both = BRAND.replace({"fonts": {"heading": [regular, bold], "body": [regular, bold]}})
    assert returns().draw(split, "light", "page", WIDE).svg == returns().draw(both, "light", "page", WIDE).svg


def test_text_is_real_text_in_the_brand_font():
    g = Diagram("Text")
    left = g.add("Vec<u8> & co", detail="first\nsecond")
    with g.box("A <box>"):
        right = g.add("Right")
    g.link(left, right, 'it\'s a "link"')
    texts = read(g.draw(BRAND, "light", "page", WIDE).svg).texts
    assert sorted(text.text or "" for text in texts) == sorted(
        ["Vec<u8> & co", "first", "second", "A <box>", "Right", 'it\'s a "link"']
    )
    assert {text.attrib["font-family"] for text in texts} == {BRAND.font("body").family}


def linked(first: str) -> Diagram:
    g = Diagram("Pieces")
    g.link(g.add(first), g.add("Planned"))
    return g


def test_a_label_whose_font_lacks_a_character_another_brand_font_has_gets_only_that_character_from_it(
    arrow_kit, tmp_path, font_runs
):
    """The original case: "◆ In place", which the body font lacks and the mono has, came out wholly in the mono in the
    PDF and the PNG. Here the body font (Lexend) lacks "→", the mono (Figtree) has it: only the arrow is the mono's."""
    assert linked("→ In place").draw(arrow_kit, "light", "page", WIDE).problems == ()
    report = tb.Report("T", brand=arrow_kit)
    report.add(tb.figure(linked("→ In place")))
    assert report.save(tmp_path / "r.pdf") == []
    runs = font_runs(tmp_path / "r.pdf")
    [arrow] = {font for font, text in runs if "→" in text}
    [words] = {font for font, text in runs if "place" in text}
    assert arrow != words
    assert not [text for _, text in runs if "→" in text and "place" in text]


def test_a_mermaid_label_whose_font_lacks_a_character_another_brand_font_has_is_a_problem(arrow_kit):
    """Mermaid's texts are not cut into runs by font: its drawing says the whole text is set in the other font."""
    make = lambda first: Diagram.from_mermaid(f'flowchart LR\n  a["{first}"] --> b["Planned"]')  # noqa: E731
    assert make("In place").draw(arrow_kit, "light", "page", WIDE).problems == ()
    [problem] = make("→ In place").draw(arrow_kit, "light", "page", WIDE).problems
    assert problem.what == "a drawing's text set whole in another font"
    assert "'→' in '→ In place'" in problem.why


def test_what_reads_a_drawing_s_text_gets_each_line_s_words_apart_from_the_next_line_s():
    g = Diagram("Text", note="A note long enough to wrap onto a second line where the drawing is narrow")
    g.link(g.add("Its box", detail="untrusted"), g.add("Right", detail="second\nthird"))
    root = ElementTree.fromstring(g.draw(BRAND, "light", "page", 200).svg)  # noqa: S314  (our own output)
    groups = [group for group in root.iter(f"{SVG}g") if group.get("class") in ("node", "note")]
    assert len(groups) == 3
    for group in groups:
        lines = [text.text or "" for text in group.iter(f"{SVG}text")]
        assert "".join(group.itertext()).split() == " ".join(lines).split(), lines


@pytest.mark.parametrize("medium", ["page", "slide"])
def test_labels_are_set_in_the_medium_s_label_size(medium):
    g = Diagram()
    g.add("Alone")
    [label] = read(g.draw(BRAND, "light", medium, WIDE).svg).texts
    assert float(label.attrib["font-size"]) == pytest.approx(BRAND.size("label", medium), abs=0.01)


# --- fitting a width ------------------------------------------------------------------------------------------------


def natural_width(g: Diagram, tmp_path) -> float:
    path = tmp_path / "natural.svg"
    assert g.save(path) == []
    return width_of(path.read_text(encoding="utf-8"))


# the smallest text is the label (and caption) size, 8.4 pt on a page; the minimum is 7.5 pt: the brand's published
# values, so text falls below the minimum when the drawing is scaled below 7.5 / 8.4 of its natural width
LIMIT = BRAND.size("minimum", "page") / BRAND.size("label", "page")


@pytest.mark.parametrize(
    ("share", "problems"),
    [
        pytest.param(2.0, 0, id="a wider slot draws it at its natural size"),
        pytest.param(1.0, 0, id="its natural width fits"),
        pytest.param(LIMIT * 1.01, 0, id="scaled down, text still at the minimum or above"),
        pytest.param(LIMIT * 0.99, 1, id="scaled further, text below the minimum: one problem"),
        pytest.param(LIMIT * 0.999, 1, id="a hair below the minimum: the size it states is below it too"),
        pytest.param(0.2, 1, id="much narrower: still exactly one problem"),
    ],
)
def test_a_diagram_scaled_below_the_minimum_text_size_draws_with_one_problem(share, problems, tmp_path):
    g = returns()
    natural = natural_width(g, tmp_path)
    drawing = g.draw(BRAND, "light", "page", natural * share)
    assert width_of(drawing.svg) == pytest.approx(natural * share, abs=0.01)
    assert len(drawing.problems) == problems
    if problems:
        [problem] = drawing.problems
        assert problem.where == "diagram 'How a library book comes back'"
        assert "minimum 7.5 pt" in problem.why
        assert float(problem.why.split(" pt")[0]) < BRAND.size("minimum", "page")


def test_on_a_slide_the_slide_minimum_holds(tmp_path):
    g = returns()
    path = tmp_path / "natural.svg"
    g.save(path, medium="slide")
    share = 0.9 * BRAND.size("minimum", "slide") / BRAND.size("caption", "slide")  # its smallest text falls below
    [problem] = g.draw(BRAND, "light", "slide", width_of(path.read_text(encoding="utf-8")) * share).problems
    assert "minimum 14 pt" in problem.why


def test_the_smallest_text_decides_whether_a_scaled_diagram_reads(tmp_path):
    big_labels = BRAND.replace({"diagram": {"size": "heading"}})  # labels 13.1 pt, details 8.4 pt
    g = returns()
    path = tmp_path / "natural.svg"
    g.save(path, brand=big_labels)
    share = 0.85  # 13.1 pt labels stay above 7.5 pt; 8.4 pt details fall to 7.1 pt
    assert len(g.draw(big_labels, "light", "page", width_of(path.read_text(encoding="utf-8")) * share).problems) == 1


def test_a_diagram_without_a_title_is_named_as_a_diagram():
    g = Diagram()
    g.add("A very long label that cannot fit a narrow slot")
    [problem] = g.draw(BRAND, "light", "page", 20).problems
    assert problem.where == "diagram"


# --- fitting a height, and the way it runs ----------------------------------------------------------------------------


def size_of(svg: str) -> tuple[float, float]:
    """The drawing's width and height in points."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    return float(root.attrib["width"].removesuffix("pt")), float(root.attrib["height"].removesuffix("pt"))


@pytest.mark.parametrize(
    ("share", "problems"),
    [
        pytest.param(2.0, 0, id="a taller slot draws it at its natural size"),
        pytest.param(1.0, 0, id="its natural height fits"),
        pytest.param(LIMIT * 1.01, 0, id="scaled down, text still at the minimum or above"),
        pytest.param(LIMIT * 0.99, 1, id="scaled further, text below the minimum: one problem"),
    ],
)
def test_a_diagram_in_a_lower_slot_is_scaled_to_its_height(share, problems, tmp_path):
    g = returns()
    path = tmp_path / "natural.svg"
    assert g.save(path) == []
    _, natural = size_of(path.read_text(encoding="utf-8"))
    drawing = g.draw(BRAND, "light", "page", WIDE, natural * share)
    assert size_of(drawing.svg) == pytest.approx((WIDE, natural * min(1.0, share)), abs=0.01)
    assert len(drawing.problems) == problems


def tower() -> Diagram:
    """Five shelves, one above another: a level taller than the one that opens it."""
    g = Diagram("Shelves", flow="down")
    shelves = [g.add(f"Shelf {number}", icon="library") for number in range(1, 6)]
    for upper, lower in itertools.pairwise(shelves):
        g.link(upper, lower)
    return g


def root_of(svg: str) -> dict[str, str]:
    """The drawing's own attributes."""
    return ElementTree.fromstring(svg).attrib  # noqa: S314  (our own output)


SHARES = [
    pytest.param(3.0, id="a roomy place"),
    pytest.param(1.0, id="a place just its height"),
]


@pytest.mark.parametrize("note", [None, "A note on it."], ids=["no note", "a note"])
@pytest.mark.parametrize("share", SHARES)
def test_a_diagram_on_a_slide_is_drawn_as_its_top_level_alone(share, note):
    # PDF, PNG and Office show the top level as a static figure: no room kept for a taller level or HTML's bands
    plain = returns()
    _, tall = size_of(plain.draw(BRAND, "light", "slide", WIDE).svg)
    alone = root_of(plain.draw(BRAND, "light", "slide", WIDE, tall * share).svg)
    framed = root_of(returns(note, tower()).draw(BRAND, "light", "slide", WIDE, tall * share).svg)
    assert float(framed["height"].removesuffix("pt")) == pytest.approx(
        float(alone["height"].removesuffix("pt")), abs=0.01
    )
    assert framed["viewBox"] == alone["viewBox"]


@pytest.mark.parametrize("share", SHARES)
def test_a_diagram_on_a_slide_asks_a_live_page_for_room_for_its_frame_within_its_place(share):
    # HTML cuts the breadcrumb, the toolbar and the note from a fixed place: the drawing says how tall a place it wants
    plain = returns()
    _, tall = size_of(plain.draw(BRAND, "light", "slide", WIDE).svg)
    g = returns("A note on it.", tower())
    frame = float(root_of(g.draw(BRAND, "light", "slide", WIDE, tall * share).svg)["data-frame"])
    assert frame <= tall * share + 0.01
    assert frame > tall or frame == pytest.approx(tall * share, abs=0.01)  # room for the bands, or all the place
    assert "data-frame" not in root_of(g.draw(BRAND, "light", "slide", WIDE).svg)


def steps(flow: Flow | None = None) -> Diagram:
    """Four nodes, one after another: long one way, narrow the other."""
    g = Diagram("Four steps", flow=flow)
    nodes = [g.add(f"Step {number}", icon="user") for number in range(4)]
    for before, after in itertools.pairwise(nodes):
        g.link(before, after)
    return g


def natural(flow: Flow, tmp_path) -> tuple[float, float]:
    path = tmp_path / f"{flow}.svg"
    steps(flow).save(path, medium="slide")
    return size_of(path.read_text(encoding="utf-8"))


def test_without_a_flow_a_diagram_runs_the_way_that_keeps_its_text_legible(tmp_path):
    (right, _), (narrow, tall) = natural("right", tmp_path), natural("down", tmp_path)
    slot = (right * 0.75, tall * 1.05)  # running right it must shrink below the minimum; running down it fits whole
    assert slot[0] > narrow
    chosen = steps().draw(BRAND, "light", "slide", *slot)
    assert chosen.problems == ()
    assert chosen.svg == steps("down").draw(BRAND, "light", "slide", *slot).svg


def test_a_flow_given_is_kept_even_where_the_other_way_would_fit(tmp_path):
    (right, _), (_, tall) = natural("right", tmp_path), natural("down", tmp_path)
    [problem] = steps("right").draw(BRAND, "light", "slide", right * 0.75, tall * 1.05).problems
    assert problem.what == "text set below the minimum size"


def test_without_a_flow_a_diagram_that_reads_running_right_runs_right(tmp_path):
    (right, _), (_, tall) = natural("right", tmp_path), natural("down", tmp_path)
    slot = (right * 0.95, tall * 1.05)  # running right it shrinks a little, its text still at the minimum or above
    chosen = steps().draw(BRAND, "light", "slide", *slot)
    assert chosen.problems == ()
    assert chosen.svg == steps("right").draw(BRAND, "light", "slide", *slot).svg


def test_without_a_flow_a_diagram_that_fits_both_ways_runs_right():
    assert steps().draw(BRAND, "light", "page", WIDE).svg == steps("right").draw(BRAND, "light", "page", WIDE).svg


def fan(flow: Flow | None = None) -> Diagram:
    """One node linked to ten: a column running right, a row too wide for a page running down."""
    g = Diagram("Fan", flow=flow)
    hub = g.add("Hub")
    for number in range(10):
        g.link(hub, g.add(f"spoke {number} module"))
    return g


def test_a_level_without_a_flow_chooses_its_own_whatever_the_level_above_runs():
    def problems(diagram: Diagram) -> list[str]:
        return [str(problem) for problem in diagram.draw(BRAND, "light", "page", 540).problems]

    top = Diagram("Top", flow="down")
    top.link(top.add("Hub", inside=fan()), top.add("Store"))
    assert problems(fan()) == []
    assert problems(top) == []
    assert problems(fan("down"))  # the level the parent's flow would make: below the minimum


GROUPS = {  # unlinked modules by group, of varied widths, as a system's modules are drawn
    "Ledger": ("cash", "receivables and payables", "tax", "fixed assets register"),
    "People and their schedules": ("staff", "rota", "leave requests", "payroll", "pensions"),
    "Stock": ("warehouse locations", "bins", "counts"),
}


def grouped(flow: Flow | None, groups: dict[str, tuple[str, ...]] = GROUPS) -> Diagram:
    """`groups`' modules, a box for each group, nothing linked."""
    g = Diagram("Modules", flow=flow)
    for group, labels in groups.items():
        with g.box(group):
            for label in labels:
                g.add(label)
    return g


def in_reading_order(rects: list[Rect]) -> bool:
    """Whether each rectangle starts on a later row than the one before it, or on its row (its top level with it) and
    right of it."""
    return all(
        second.top > first.top + EPSILON
        or (abs(second.top - first.top) <= EPSILON and second.left >= first.right - EPSILON)
        for first, second in itertools.pairwise(rects)
    )


@pytest.mark.parametrize("flow", ["right", "down"])
def test_unlinked_groups_lay_out_as_grids_in_the_order_added(flow):
    drawing = grouped(flow).draw(BRAND, "light", "page", 540)
    drawn = read(drawing.svg)
    assert drawing.problems == ()  # at the size it is drawn: not a row too wide for the page
    assert in_reading_order([drawn.boxes[group] for group in GROUPS])
    for group, labels in GROUPS.items():
        nodes = [drawn.nodes[label] for label in labels]
        assert in_reading_order(nodes), group
        if len(nodes) >= 4:  # a grid, not one column
            assert any(abs(first.top - second.top) <= EPSILON for first, second in itertools.pairwise(nodes)), group


SIXES = {f"Group {group}": tuple(f"module {group}.{number}" for number in range(6)) for group in range(6)}
"""Six groups of six modules: rows that read on a 540 pt page, too wide for a narrower place unless they wrap."""


@pytest.mark.parametrize(
    ("groups", "width"),
    [
        pytest.param(SIXES, 200, id="a phone's column"),
        pytest.param(SIXES, 270, id="a narrow column"),
        pytest.param(SIXES, 360, id="a narrow page"),
        pytest.param(GROUPS, 260, id="varied widths, packed tight enough to stack out of order"),
    ],
)
def test_unlinked_groups_wrap_to_a_narrow_place_and_grow_taller_in_the_order_added(groups, width):
    narrow, wide = (grouped(None, groups).draw(BRAND, "light", "page", each) for each in (width, 540))
    drawn = read(narrow.svg)
    assert wide.problems == ()
    assert narrow.problems == ()  # fewer columns at full size, not the wide rows scaled below the minimum
    assert size_of(narrow.svg)[1] > size_of(wide.svg)[1]
    assert in_reading_order([drawn.boxes[group] for group in groups])
    for group, labels in groups.items():
        assert in_reading_order([drawn.nodes[label] for label in labels]), group


TITLE = "A box whose title runs far wider than the two short nodes it holds, side by side or not"


def titled(flow: Flow, holds: str) -> Diagram:
    """A box titled `TITLE`, far wider than its two nodes: unlinked, linked, or unlinked in a box whose nodes are."""
    g = Diagram("Titled", flow=flow)
    if holds == "in a linked box":
        with g.box("Around it"):
            g.link(g.add("left"), g.add("right"))
            with g.box(TITLE):
                g.add("one")
                g.add("two")
        return g
    with g.box(TITLE):
        first, second = g.add("one"), g.add("two")
    if holds == "linked":
        g.link(first, second)
    return g


@pytest.mark.parametrize("holds", ["unlinked", "linked", "in a linked box"])
@pytest.mark.parametrize("flow", ["right", "down"])
def test_a_box_wider_than_its_nodes_holds_its_title_and_centres_them_under_it(flow, holds):
    drawn = read(titled(flow, holds).draw(BRAND, "light", "page", WIDE).svg)
    box, (start, end) = drawn.boxes[TITLE], drawn.titles[TITLE]
    assert box.left <= start
    assert end <= box.right
    one, two = drawn.nodes["one"], drawn.nodes["two"]
    left, right = min(one.left, two.left), max(one.right, two.right)
    style = BRAND.style("diagram", "light", "page")
    assert right - left < box.right - box.left - 2 * style.box_padding * style.size  # its title widens it
    assert abs((left + right) / 2 - (box.left + box.right) / 2) <= EPSILON


def test_save_writes_a_standalone_svg_with_its_font(tmp_path):
    path = tmp_path / "flow.svg"
    assert returns().save(path, mode="dark") == []
    svg = path.read_text(encoding="utf-8")
    assert "@font-face" in svg
    assert sorted(read(svg).nodes) == ["Repair desk", "Return box", "Shelves", "Sorting"]


def test_a_diagram_is_a_figure_for_documents():
    assert isinstance(returns(), tb.Figure)
    assert tb.figure(returns(), caption="Returns").caption == "Returns"


# --- in HTML: tooltips and levels a node opens; every output shows the top level -----------------------------------


def branch() -> Diagram:
    """A diagram whose node opens a level, whose node opens another: three levels deep."""
    bindery = Diagram("Inside the bindery")
    bindery.link(bindery.add("Glue pot"), bindery.add("Press", tooltip="Twelve hours under weight"))
    back_room = Diagram("Inside the back room")
    with back_room.box("Repairs"):
        mend = back_room.add("Mending table", tooltip="Tape and glue")
        bind = back_room.add("Bindery", inside=bindery)
    back_room.link(mend, bind, "rebind")
    g = Diagram("How a library book comes back")
    drop = g.add("Return box", icon="inbox", tooltip="Open all night")
    room = g.add("Back room", detail="staff only", inside=back_room)
    g.link(drop, room, "scan", tooltip="Every book, every day")
    return g


def level_words(svg: str) -> dict[str, list[str]]:
    """Each level's texts, by its number."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    return {
        level.get("data-level", ""): ["".join(text.itertext()) for text in level.iter(f"{SVG}text")]
        for level in root.iter(f"{SVG}g")
        if level.get("data-level") is not None
    }


def test_each_level_a_node_opens_is_drawn_hidden_after_the_first():
    root = ElementTree.fromstring(branch().draw(BRAND, "light", "page", 400).svg)  # noqa: S314  (our own output)
    groups = [group for group in root.iter(f"{SVG}g") if group.get("data-level") is not None]
    assert [group.get("data-level") for group in groups] == ["0", "1", "2"]
    assert [group.get("display") for group in groups] == [None, "none", "none"]
    words = level_words(ElementTree.tostring(root, encoding="unicode"))
    assert {"Return box", "Back room"} <= set(words["0"])
    assert {"Mending table", "Bindery", "Repairs"} <= set(words["1"])
    assert {"Glue pot", "Press"} <= set(words["2"])


def test_on_a_slide_the_frame_holds_its_tallest_level_at_the_scale_it_is_drawn():
    """A live slide's frame has a fixed place: each level must fit in it at its own scale."""
    root = ElementTree.fromstring(branch().draw(BRAND, "light", "slide", 600, 400).svg)  # noqa: S314  (our own output)
    height = float(root.get("data-frame", ""))
    for level in root.iter(f"{SVG}g"):
        if level.get("data-level") is not None:
            view_height = float(level.get("data-view", "").split()[3])
            assert view_height * float(level.get("data-scale", "")) <= height + EPSILON
    assert height <= 400 + EPSILON


def breadcrumbs(svg: str) -> dict[str, str]:
    """Each level's breadcrumb, by its number: the text of the band an HTML page shows above the drawing."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    bands = [group for group in root.iter(f"{SVG}g") if group.get("class") == "breadcrumb"]
    return {
        step.get("data-at", ""): "".join("".join(text.itertext()) for text in step.iter(f"{SVG}text"))
        for band in bands
        for step in band
    }


def test_each_level_s_breadcrumb_shows_the_way_to_it_outside_the_drawing():
    svg = branch().draw(BRAND, "light", "page", 400).svg
    way = " \u203a "
    assert breadcrumbs(svg) == {
        "0": "How a library book comes back",
        "1": way.join(["How a library book comes back", "Back room"]),
        "2": way.join(["How a library book comes back", "Back room", "Bindery"]),
    }
    assert not any(way in "".join(words) for words in level_words(svg).values())  # the drawing never holds it
    assert breadcrumbs(returns().draw(BRAND, "light", "page", 400).svg) == {}  # no levels, no way back


def test_a_node_that_opens_a_level_and_a_tooltip_say_so_in_the_drawing():
    root = ElementTree.fromstring(branch().draw(BRAND, "light", "page", 400).svg)  # noqa: S314  (our own output)
    opens = {group.get("data-opens") for group in root.iter(f"{SVG}g") if group.get("data-opens") is not None}
    tips = {group.get("data-tooltip") for group in root.iter(f"{SVG}g") if group.get("data-tooltip") is not None}
    assert opens == {"1", "2"}
    assert tips == {"Open all night", "Every book, every day", "Tape and glue", "Twelve hours under weight"}


def test_every_node_of_every_level_is_a_row_of_the_drawing_s_table():
    data = branch().draw(BRAND, "light", "page", 400).data
    assert data is not None
    assert data.columns == ("Level", "Box", "Node", "Note", "Links to")
    rows = {row[2]: dict(zip(data.columns, row, strict=True)) for row in data.rows}
    assert set(rows) == {"Return box", "Back room, staff only", "Mending table", "Bindery", "Glue pot", "Press"}
    assert rows["Return box"]["Links to"] == "Back room (scan): Every book, every day"
    assert rows["Mending table"]["Box"] == "Repairs"
    assert rows["Mending table"]["Level"] == "How a library book comes back \u203a Back room"
    assert rows["Press"]["Note"] == "Twelve hours under weight"


def test_a_plain_diagram_s_table_leaves_out_what_none_of_its_nodes_has():
    data = returns().draw(BRAND, "light", "page", 400).data
    assert data is not None
    assert data.columns == ("Box", "Node", "Links to")


def test_a_level_s_problem_names_the_way_to_it():
    crowded = Diagram("Crowded")
    nodes = [crowded.add(f"Station number {index}") for index in range(12)]
    for first, second in itertools.pairwise(nodes):
        crowded.link(first, second, "next")
    g = Diagram("Top", flow="right")
    g.add("Small", inside=crowded)
    problems = g.draw(BRAND, "light", "page", 200, 120).problems
    assert [problem.where for problem in problems] == ["diagram 'Top' \u203a 'Small'"]


# --- labels clear of nodes and of each other ----------------------------------------------------------------------


def looped(flow: Flow, labels: list[str]) -> Diagram:
    """A worker, each label a link from it back to itself."""
    g = Diagram("Loops", flow=flow)
    worker = g.add("Worker")
    for label in labels:
        g.link(worker, worker, label)
    return g


def labelled_steps(flow: Flow) -> Diagram:
    g = Diagram("Chain", flow=flow)
    nodes = [g.add(name) for name in ("Request", "Review", "Approve")]
    for first, second in itertools.pairwise(nodes):
        g.link(first, second, "next step")
    return g


@pytest.mark.parametrize(
    "diagram",
    [
        pytest.param(labelled_steps("down"), id="labels on links between nodes"),
        *(
            pytest.param(looped(flow, labels), id=f"running {flow}: {len(labels)} loops on a node")
            for flow in ("right", "down")
            for labels in (["retry"], ["x", "a long label"], ["retry", "again", "later"])
        ),
    ],
)
def test_a_link_s_label_is_clear_of_every_node_and_every_other_label(diagram):
    drawing = diagram.draw(BRAND, "light", "page", WIDE)
    drawn = read(drawing.svg)
    patches = list(drawn.patches.values())
    assert len(patches) == len(drawn.links)
    assert [(patch, node) for patch in patches for node in drawn.nodes.values() if meet(patch, node)] == []
    assert [pair for pair in itertools.combinations(patches, 2) if meet(*pair)] == []
    assert drawing.problems == ()


def test_a_report_names_the_page_and_the_diagram_of_a_diagram_s_problem():
    report = tb.Report("Fans", title_block="band")
    report.add(tb.figure(fan("down")))  # a row too wide for the page: its text below the minimum
    [problem] = report.lint()
    assert "page 1" in problem.where
    assert "diagram 'Fan'" in problem.where


def test_a_report_and_a_deck_crowded_with_live_diagrams_lay_out_in_pdf_with_no_problems():
    """The documents `tabard check` must find clean in a browser (`tools/check_html.py`, `crowded`) are clean in
    print too: diagrams with levels right after headings, between chapters, before tables, at a page's top and foot,
    beside long paragraphs, with captions and notes."""
    spec = importlib.util.spec_from_file_location("check_html", Path(__file__).parents[1] / "tools" / "check_html.py")
    assert spec is not None
    assert spec.loader is not None
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    for name, document in tool.crowded().items():
        assert [str(problem) for problem in document.lint()] == [], name


def test_print_shows_the_top_level_only(tmp_path, pdf_text):
    report = tb.Report("Returns")
    report.add(tb.figure(branch()))
    report.save(tmp_path / "returns.pdf")
    text = pdf_text(tmp_path / "returns.pdf")
    assert "Return box" in text
    assert "Mending table" not in text
    assert "Glue pot" not in text


TOP_NOTE = "Every returned book is scanned before it is sorted, so the catalogue always knows where it is."
ROOM_NOTE = "Staff only."


def noted() -> Diagram:
    """Three levels, the top one and the back room noted, the bindery not."""
    bindery = Diagram("Inside the bindery")
    bindery.add("Press")
    room = Diagram("Inside the back room", note=ROOM_NOTE)
    room.link(room.add("Mending table"), room.add("Bindery", inside=bindery))
    g = Diagram("How a library book comes back", note=TOP_NOTE)
    g.link(g.add("Return box"), g.add("Back room", inside=room))
    return g


def notes(svg: str) -> dict[str, list[str]]:
    """Each level's note, by its number, as the lines of the band an HTML page shows under the toolbar."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    bands = [group for group in root.iter(f"{SVG}g") if group.get("class") == "note"]
    return {
        step.get("data-at", ""): ["".join(text.itertext()) for text in step.iter(f"{SVG}text")]
        for band in bands
        for step in band
    }


def test_each_level_s_note_is_in_a_band_of_its_own_hidden_from_every_static_output():
    svg = noted().draw(BRAND, "light", "page", 400).svg
    shown = notes(svg)
    assert " ".join(shown["0"]) == TOP_NOTE
    assert shown["1"] == [ROOM_NOTE]
    assert shown["2"] == []  # a level without one keeps the band, empty
    assert not any("catalogue" in " ".join(words) for words in level_words(svg).values())  # never in a level
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    [band] = [group for group in root.iter(f"{SVG}g") if group.get("class") == "note"]
    assert band.get("display") == "none"  # PDF, PNG and Office drop it; an HTML page shows it


def test_a_long_note_wraps_to_the_drawing_s_width():
    svg = noted().draw(BRAND, "light", "page", 200).svg
    lines = notes(svg)["0"]
    assert len(lines) > 1
    assert " ".join(lines) == TOP_NOTE
    style = BRAND.style("diagram", "light", "page")
    family = BRAND.font("body").family
    widths = measure([(line, family, style.detail_size, style.detail_weight) for line in lines], BRAND.font_files)
    assert max(width for width, _ in widths) <= 200 - 2 * style.margin * style.size + EPSILON


def test_a_level_s_note_is_a_row_of_the_drawing_s_table():
    data = noted().draw(BRAND, "light", "page", 400).data
    assert data is not None
    rows = [dict(zip(data.columns, row, strict=True)) for row in data.rows]
    assert {"Level": "How a library book comes back › Back room", "Node": "", "Note": ROOM_NOTE} in [
        {key: row[key] for key in ("Level", "Node", "Note")} for row in rows
    ]


def test_a_slide_s_text_copy_holds_every_level(tmp_path):
    deck = tb.Deck("Returns")
    deck.slide("How a book comes back", branch())
    deck.save(tmp_path / "returns.html")
    copy = re.search(r'<div class="copy">(.*?)</div></section>', (tmp_path / "returns.html").read_text("utf-8"), re.S)
    assert copy is not None
    assert all(word in copy[1] for word in ("Return box", "Mending table", "Glue pot", "Twelve hours under weight"))


# --- a brand kit's own icons --------------------------------------------------------------------------------------

OWN = "#12AB34"
"""The colour of the kit's wordmark: in no theme, so where it shows, the kit's icon is drawn."""
KIT_ICONS = {
    # a wide wordmark in colours of its own, a gradient by id, a class and data a page's script must not see
    "wordmark": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 10"><defs><linearGradient id="g">'
    '<stop offset="0" stop-color="#FFFFFF"/></linearGradient></defs><rect width="30" height="10" '
    f'fill="{OWN}" class="crumb" data-opens="9"/><rect x="30" width="10" height="10" fill="url(#g)"/></svg>',
    "glyph": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M2 2h20v20H2z"/></svg>',
    "outline": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor">'
    '<circle cx="12" cy="12" r="9"/></svg>',
    "server": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="5" fill="#ABCDEF"/>'
    "</svg>",
    "hostile": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" onload="alert(1)">'
    '<script>alert(2)</script><foreignObject width="9" height="9"/><title>Ours</title>'
    '<a href="javascript:alert(3)"><rect width="10" height="10" fill="#0F0F0F" onclick="alert(4)"/></a></svg>',
}


@pytest.fixture
def icon_kit(tmp_path) -> tb.Brand:
    """A made-up kit holding `KIT_ICONS`, one file for both grounds each."""
    (tmp_path / "icons").mkdir()
    for name, svg in KIT_ICONS.items():
        (tmp_path / "icons" / f"{name}.svg").write_text(svg, encoding="utf-8")
    entries = "".join(f'{name} = "icons/{name}.svg"\n' for name in KIT_ICONS)
    toml = f'name = "Fernhill"\n\n[colors.light]\nprimary = "#7B2D8E"\n\n[icons]\n{entries}'
    (tmp_path / "tabard.toml").write_text(toml, encoding="utf-8")
    return tb.Brand.load(tmp_path)


def node_group(svg: str, label: str) -> ElementTree.Element:
    """The drawn node whose text is `label`, on the top level."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    [level] = [group for group in root.iter(f"{SVG}g") if group.get("data-level") == "0"]
    return next(
        group
        for group in level.iter(f"{SVG}g")
        if group.get("data-node") is not None and label in "".join(group.itertext())
    )


def one(label: str, icon: str, *, highlight: bool = False) -> Diagram:
    g = Diagram("Hubs")
    g.add(label, icon=icon, highlight=highlight)
    return g


def test_a_kit_icon_keeps_its_own_colours_and_its_ids_its_own(icon_kit):
    svg = one("Hub", "wordmark").draw(icon_kit, "light", "page", 400).svg
    node = node_group(svg, "Hub")
    fills = {element.get("fill") for element in node.iter()}
    assert OWN in fills
    [gradient] = node.iter(f"{SVG}linearGradient")
    assert f"url(#{gradient.get('id')})" in fills  # renamed, and its user follows
    assert gradient.get("id") != "g"
    assert not any(element.get("class") == "crumb" or "data-opens" in element.attrib for element in node.iter())


@pytest.mark.parametrize(("icon", "highlight"), [("glyph", False), ("glyph", True), ("outline", False)])
def test_an_icon_with_no_colour_of_its_own_takes_the_node_s(icon_kit, icon, highlight):
    style = icon_kit.style("diagram", "light", "page")
    color = style.highlight if highlight else style.icon
    node = node_group(one("Hub", icon, highlight=highlight).draw(icon_kit, "light", "page", 400).svg, "Hub")
    [drawn] = [group for group in node.iter(f"{SVG}g") if "scale(" in group.get("transform", "")]
    paints = {element.get(name) for element in drawn.iter() for name in ("fill", "stroke") if element.get(name)}
    assert paints <= {color, "none"}
    assert color in paints


def test_a_kit_icon_named_as_a_lucide_one_is_the_kit_s(icon_kit):
    kit = node_group(one("API", "server").draw(icon_kit, "light", "page", 400).svg, "API")
    lucide = node_group(one("API", "server").draw(BRAND, "light", "page", 400).svg, "API")
    assert "#ABCDEF" in {element.get("fill") for element in kit.iter()}
    assert not any(element.get("stroke-linecap") == "round" for element in kit.iter())  # Lucide's strokes
    assert any(element.get("stroke-linecap") == "round" for element in lucide.iter())


def test_a_kit_icon_is_drawn_still(icon_kit, tmp_path):
    drawn = one("Hub", "hostile").draw(icon_kit, "light", "page", 400).svg
    one("Hub", "hostile").save(tmp_path / "hub.svg", brand=icon_kit)
    for svg in (drawn, (tmp_path / "hub.svg").read_text(encoding="utf-8")):
        assert "#0F0F0F" in svg  # the icon is there
        for word in ("<script", "alert", "onload", "onclick", "foreignObject", "javascript:", "Ours"):
            assert word not in svg, word


def test_a_wide_icon_keeps_its_proportions_and_widens_its_tile(icon_kit):
    style = icon_kit.style("diagram", "light", "page")
    node = node_group(one("Hub", "wordmark").draw(icon_kit, "light", "page", 400).svg, "Hub")
    tile = next(rect for rect in node.iter(f"{SVG}rect") if rect.get("fill") == style.icon_fill)
    height = style.icon_size * style.size  # the wordmark is 40 by 10: four times as wide as tall
    assert float(tile.get("width", "")) == pytest.approx(
        (style.tile - style.icon_size) * style.size + 4 * height, abs=EPSILON
    )
    assert float(tile.get("height", "")) == pytest.approx(style.tile * style.size, abs=EPSILON)


@pytest.mark.parametrize(
    ("icon", "closest"),
    [pytest.param("wordmrk", "wordmark", id="the kit's"), pytest.param("sever", "server", id="Lucide's")],
)
def test_an_unknown_icon_names_its_node_and_the_closest_of_both_sets(icon_kit, icon, closest):
    g = Diagram("Hubs")
    g.link(g.add("Edge"), g.add("Hub", icon=icon))
    with pytest.raises(InvalidError, match=f"diagram 'Hubs', node 'Hub': icon '{icon}' .*did you mean '{closest}'"):
        g.draw(icon_kit, "light", "page", 400)


def test_a_kit_icon_reaches_every_output(icon_kit, tmp_path, painted):
    deck = tb.Deck("Hubs", brand=icon_kit)
    deck.slide("One hub", one("Hub", "wordmark"))
    report = tb.Report("Hubs", brand=icon_kit, title_block="band")
    report.add(tb.figure(one("Hub", "wordmark")))
    for document, suffixes in ((deck, (".png", ".pptx", ".html")), (report, (".docx", ".html", ".svg"))):
        for suffix in suffixes:
            document.save(tmp_path / f"{type(document).__name__}{suffix}")
    painted(tmp_path / "Deck-1.png", 96, OWN)  # fails when no pixel is the icon's own colour
    for name in ("Deck.html", "Report.html", "Report-1.svg"):
        assert OWN in (tmp_path / name).read_text(encoding="utf-8"), name
    for name in ("Deck.pptx", "Report.docx"):
        with zipfile.ZipFile(tmp_path / name) as package:
            pictures = [part for part in package.namelist() if part.endswith(".svg")]
            assert any(OWN.lower().encode() in package.read(part).lower() for part in pictures), name  # Typst's case


# --- scenes -----------------------------------------------------------------------------------------------------------

SCENES = (
    "Each book is scanned and sorted by shelf mark",
    "Torn books go to the repair desk first",
    "Every book ends on its shelf",
)


def told(*, scenes: bool = True) -> Diagram:
    """The library's returns told in three scenes (`scenes`), or the same calls without them."""
    g = Diagram("How a library book comes back", note="From the return box to the shelf")

    def scene(note: str) -> contextlib.AbstractContextManager[None]:
        return g.scene(note) if scenes else contextlib.nullcontext()

    reader = g.add("Reader", icon="user", tooltip="Anyone with a card")
    drop = g.add("Return box", icon="inbox")
    g.link(reader, drop, "drops")
    with g.box("Back room"):
        with scene(SCENES[0]):
            sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode")
            g.link(drop, sort, "scan")
        with scene(SCENES[1]):
            fix = g.add("Repair desk", icon="wrench")
            g.link(sort, fix, "torn", dashed=True)
    with scene(SCENES[2]):
        shelves = g.add("Shelves", icon="library", highlight=True)
        g.link(sort, shelves, "sort")
        g.link(fix, shelves)
    return g


def without_hidden(svg: str) -> str:
    """`svg` as a static output draws it: every element hidden (`display="none"`) dropped, and every `data-` attribute
    (what only a page's script reads)."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    for parent in list(root.iter()):
        for child in [child for child in parent if child.get("display") == "none"]:
            parent.remove(child)
    for element in root.iter():
        for name in [name for name in element.attrib if name.startswith("data-")]:
            del element.attrib[name]
    return ElementTree.tostring(root, encoding="unicode")


def saved(diagram: Diagram, kind: str, suffix: str, folder: Path) -> list[bytes]:
    """`diagram` in a report or a deck saved as `suffix`: each file's bytes (one per page for PNG)."""
    document: tb.Report | tb.Deck
    if kind == "report":
        document = tb.Report("Returns")
        document.add(tb.figure(diagram, caption="How a book comes back"))
    else:
        document = tb.Deck("Returns")
        document.slide("How a book comes back", diagram)
    folder.mkdir()
    document.save(folder / f"returns{suffix}")
    return [path.read_bytes() for path in sorted(folder.iterdir())]


@pytest.mark.parametrize(
    ("kind", "suffix"),
    [
        pytest.param("report", ".pdf", id="report PDF"),
        pytest.param("report", ".png", id="report PNG"),
        pytest.param("report", ".docx", id="Word"),
        pytest.param("deck", ".pdf", id="deck PDF"),
        pytest.param("deck", ".pptx", id="PowerPoint"),
    ],
)
def test_a_static_output_shows_the_whole_byte_for_byte_as_without_scenes(kind, suffix, tmp_path):
    assert saved(told(), kind, suffix, tmp_path / "scenes") == saved(
        told(scenes=False), kind, suffix, tmp_path / "plain"
    )


@pytest.mark.parametrize("medium", ["page", "slide"])
def test_a_saved_svg_is_the_whole_once_its_hidden_parts_are_dropped(medium, tmp_path):
    scened, plain = tmp_path / "scened.svg", tmp_path / "plain.svg"
    told().save(scened, medium=medium)
    told(scenes=False).save(plain, medium=medium)
    assert without_hidden(scened.read_text(encoding="utf-8")) == without_hidden(plain.read_text(encoding="utf-8"))


def shows(svg: str) -> dict[str, set[int] | None]:
    """Each part of the top level by its mark (`n0`, a node; `b0`, a box; `e0`, the first link drawn) and the scenes
    it shows in, as its `data-scenes` says: None, in every scene."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    [level] = [group for group in root.iter(f"{SVG}g") if group.get("data-level") == "0"]
    found: dict[str, set[int] | None] = {}
    links = 0
    for group in level.iter(f"{SVG}g"):
        kind, scenes = group.get("class"), group.get("data-scenes")
        shown = None if scenes is None else {int(scene) for scene in scenes.split()}
        if kind == "node":
            found[group.attrib["data-node"]] = shown
        elif kind in ("box", "box-title"):
            found.setdefault(group.attrib["data-box"], shown)
            assert found[group.attrib["data-box"]] == shown, "a box's title shows when its box does"
        elif kind == "link":
            found[f"e{links}"] = shown
            links += 1
    return found


@st.composite
def stories(draw: st.DrawFn) -> list[dict]:
    """A random diagram told in parts, in the order written: each part outside every scene or a scene of its own, its
    nodes in a box or not, and links from any node so far to any other."""
    parts, count = [], 0
    for _ in range(draw(st.integers(1, 5))):
        scene, boxed = draw(st.booleans()), draw(st.sampled_from([None, "around", "within"]))
        added = draw(st.integers(1 if scene or not count else 0, 3))
        ends = st.tuples(st.integers(0, count + added - 1), st.integers(0, count + added - 1))
        links = draw(st.lists(ends, max_size=3)) if count + added else []
        parts.append({"scene": scene, "boxed": boxed if added else None, "nodes": added, "links": links})
        count += added
    return parts


def tell(story: list[dict]) -> tuple[Diagram, dict[str, int]]:
    """The diagram `story` tells, and the scene each part comes in by its mark (0: no scene's, in every one), worked
    out from the story itself: a node's scene is its part's, a link's the latest of its part's and its ends', a box's
    the earliest of its nodes'."""
    g = Diagram("Told")
    nodes: list = []
    comes: dict[str, int] = {}
    scenes = links = boxes = 0
    for part in story:
        number = scenes + 1 if part["scene"] else 0
        with ExitStack() as stack:
            box = None
            if part["boxed"] == "around":
                box, boxes = f"b{boxes}", boxes + 1
                stack.enter_context(g.box(f"Box {box}"))
            if part["scene"]:
                scenes += 1
                stack.enter_context(g.scene(f"Scene {scenes}"))
            if part["boxed"] == "within":
                box, boxes = f"b{boxes}", boxes + 1
                stack.enter_context(g.box(f"Box {box}"))
            for _ in range(part["nodes"]):
                comes[f"n{len(nodes)}"] = number
                nodes.append(g.add(f"N{len(nodes)}"))
            if box is not None:
                comes[box] = min(comes[f"n{len(nodes) - index - 1}"] for index in range(part["nodes"]))
            for source, target in part["links"]:
                g.link(nodes[source], nodes[target])
                comes[f"e{links}"] = max(number, comes[f"n{source}"], comes[f"n{target}"])
                links += 1
    return g, comes


@settings(max_examples=25, deadline=None)
@given(stories())
def test_a_part_shows_from_the_scene_that_brings_it_a_link_once_both_ends_do_and_the_rest_in_every_scene(story):
    g, comes = tell(story)
    total = max(comes.values(), default=0)
    shown = shows(g.draw(BRAND, "light", "page", WIDE).svg)
    assert shown.keys() == comes.keys()
    for mark, scene in comes.items():
        assert shown[mark] == (None if scene == 0 else set(range(scene, total + 1))), mark
    links = [mark for mark in comes if mark.startswith("e")]
    ends = {}
    root = ElementTree.fromstring(g.draw(BRAND, "light", "page", WIDE).svg)  # noqa: S314  (our own output)
    drawn = [group for group in root.iter(f"{SVG}g") if group.get("class") == "link"]
    for mark, group in zip(links, drawn, strict=True):
        ends[mark] = (group.attrib["data-from"], group.attrib["data-to"])
    for scene in range(1, total + 1):
        seen = {mark for mark, scenes in shown.items() if scenes is None or scene in scenes}
        for mark in links:
            if mark in seen:
                assert set(ends[mark]) <= seen, f"link {mark} shows in scene {scene} before an end"


def halos(svg: str) -> dict[int, int]:
    """How many halos the top level draws for each scene, each hidden."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    [level] = [group for group in root.iter(f"{SVG}g") if group.get("data-level") == "0"]
    found: dict[int, int] = {}
    for group in level.iter(f"{SVG}g"):
        if group.get("class") == "halo":
            assert group.get("display") == "none"
            found[int(group.attrib["data-halo"])] = found.get(int(group.attrib["data-halo"]), 0) + 1
    return found


def test_what_a_scene_brings_has_a_halo_of_its_own_drawn_hidden():
    # scene 1: Sorting, the link "scan" and the back room (its first node); 2: Repair desk and "torn"; 3: Shelves and
    # its two links
    assert halos(told().draw(BRAND, "light", "page", WIDE).svg) == {1: 3, 2: 2, 3: 3}
    assert halos(told(scenes=False).draw(BRAND, "light", "page", WIDE).svg) == {}


def test_a_halo_traces_a_node_s_outline_wider_under_it_and_draws_a_link_again_at_its_own_width():
    style = BRAND.style("diagram", "light", "page")
    em = style.size
    root = ElementTree.fromstring(told().draw(BRAND, "light", "page", WIDE).svg)  # noqa: S314  (our own output)
    [level] = [group for group in root.iter(f"{SVG}g") if group.get("data-level") == "0"]
    checked = set()
    for halo, part in itertools.pairwise(list(level)):  # a node's and a box's: right before it
        if halo.get("class") != "halo":
            continue
        assert part.get("data-scenes", "").split()[0] == halo.get("data-halo"), "a halo comes with what it marks"
        [outline] = list(halo)
        own = first(part, "rect")
        assert outline.get("stroke") == style.highlight
        assert rect(outline) == rect(own)
        wider = float(own.attrib["stroke-width"]) + 2 * style.halo * em
        assert float(outline.attrib["stroke-width"]) == pytest.approx(wider, abs=EPSILON)
        checked.add(part.get("class"))
    for link in (group for group in level if group.get("class") == "link" and group.get("data-scenes")):
        [halo] = [group for group in link if group.get("class") == "halo"]  # over its pieces, under its label
        pieces = list(link.findall(f"{SVG}path"))
        again = list(halo.findall(f"{SVG}path"))
        assert [path.get("d") for path in again] == [path.get("d") for path in pieces]
        assert [path.get("stroke-width") for path in again] == [path.get("stroke-width") for path in pieces]
        assert {path.get("stroke") for path in again} == {style.highlight}
        dash, gap, period = map(float, halo.attrib["data-flow"].split())
        assert dash == pytest.approx(style.flow_dash * em, abs=EPSILON)
        assert gap == pytest.approx(style.flow_dash * em, abs=EPSILON)
        assert period == pytest.approx(2 * style.flow_dash / style.flow_speed * 1000, abs=EPSILON)
        checked.add("link")
    assert checked == {"node", "box", "link"}


def test_each_scene_s_note_is_in_the_note_band_hidden_from_every_static_output():
    root = ElementTree.fromstring(told().draw(BRAND, "light", "page", 400).svg)  # noqa: S314  (our own output)
    [band] = [group for group in root.iter(f"{SVG}g") if group.get("class") == "note"]
    assert band.get("display") == "none"
    found = {
        step.get("data-scene"): " ".join("".join(text.itertext()) for text in step.iter(f"{SVG}text"))
        for step in band
        if step.get("data-at") == "0"
    }
    assert found == {None: "From the return box to the shelf", "1": SCENES[0], "2": SCENES[1], "3": SCENES[2]}


def test_a_diagram_told_in_scenes_has_a_player_and_one_without_has_none():
    def player(g: Diagram) -> list[ElementTree.Element]:
        root = ElementTree.fromstring(g.draw(BRAND, "light", "page", 400).svg)  # noqa: S314  (our own output)
        return [group for group in root.iter(f"{SVG}g") if group.get("class") == "player"]

    [shown] = player(told())
    assert shown.get("display") == "none"
    assert [button.get("data-control") for button in shown if button.get("data-control")] == [
        "play",
        "stop",
        "previous",
        "next",
    ]
    counts = ["".join(text.itertext()) for text in shown.iter(f"{SVG}text")]
    assert counts == ["1 / 3", "2 / 3", "3 / 3"]
    assert player(told(scenes=False)) == []


def test_each_scene_is_a_row_of_the_table_and_each_node_says_its_scene():
    data = told().draw(BRAND, "light", "page", 400).data
    assert data is not None
    rows = [dict(zip(data.columns, row, strict=True)) for row in data.rows]
    scenes = [(row["Scene"], row["Note"]) for row in rows if row["Node"] == "" and row["Scene"]]
    assert scenes == [("1", SCENES[0]), ("2", SCENES[1]), ("3", SCENES[2])]
    comes = {row["Node"].split(",")[0]: row["Scene"] for row in rows if row["Node"]}
    assert comes == {"Reader": "", "Return box": "", "Sorting": "1", "Repair desk": "2", "Shelves": "3"}
    assert "Scene" not in told(scenes=False).draw(BRAND, "light", "page", 400).data.columns  # type: ignore[union-attr]


GIF_PPI = 144  # the design's: two pixels to a point


def frames(path: Path) -> tuple[list[Image.Image], list[int]]:
    """Each frame of the GIF at `path` as a reader sees it (RGB), and how long each is held, in milliseconds."""
    shown, held = [], []
    with Image.open(path) as gif:
        for frame in ImageSequence.Iterator(gif):
            shown.append(frame.convert("RGB"))
            held.append(frame.info["duration"])
    return shown, held


def inked(frame: Image.Image, box: Rect) -> bool:
    """Whether a node shows in `box` (points of the drawing at its natural size): its text and icon are drawn in many
    shades; where it is not, the ground or its box's fill is one colour."""
    left, top, right, bottom = (round(side * GIF_PPI / 72) for side in (box.left, box.top, box.right, box.bottom))
    return len(frame.crop((left + 2, top + 2, right - 2, bottom - 2)).getcolors(maxcolors=4096) or ()) > 4


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_focus_ring_is_three_to_one_against_the_page_and_against_the_tint_behind_a_drawing(mode):
    style = BRAND.style("diagram", mode, "page")
    ground = BRAND.color("background", mode)
    assert contrast(style.focus, ground) >= 3  # WCAG 1.4.11: the ring against what is round it
    assert contrast(style.focus, style.focus_ground) >= 3


def settled(svg: str, scene: int) -> float:
    """When everything scene `scene` brings is in, in milliseconds, from the timing the drawing writes (`data-delay`
    plus `data-span`)."""
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own output)
    mine = str(scene)
    return max(
        float(each.get("data-delay", "0")) + float(each.get("data-span", "0"))
        for each in root.iter()
        if (each.get("data-scenes") or "").split()[:1] == [mine]
    )


def test_a_gif_shows_the_whole_first_then_each_scene_held_as_the_brand_says(tmp_path):
    told().save(tmp_path / "returns.svg")
    drawn = read((tmp_path / "returns.svg").read_text(encoding="utf-8"))
    assert told().save(tmp_path / "returns.gif") == []
    shown, held = frames(tmp_path / "returns.gif")
    scene = BRAND.style("motion").scene
    rate = BRAND.style("diagram", "light", "page").frame_rate
    assert held[0] > scene  # the whole, read first, held longer
    ends = list(itertools.accumulate(held))
    svg = (tmp_path / "returns.svg").read_text(encoding="utf-8")
    scenes, start = [], held[0]
    for number in range(1, len(SCENES) + 1):
        total = round((settled(svg, number) + scene) / 10) * 10  # what it brings comes in, then it is held its dwell
        scenes.append([index for index, end in enumerate(ends) if start < end <= start + total])
        assert sum(held[index] for index in scenes[-1]) == total, f"scene {number}"
        start += total
    assert all(len(frames_of) > 1 for frames_of in scenes)  # what it brings moves in
    assert min(held) == pytest.approx(1000 / rate, abs=10)  # a GIF holds whole hundredths of a second
    assert {frame.size for frame in shown} == {shown[0].size}
    width = round(width_of((tmp_path / "returns.svg").read_text(encoding="utf-8")) * GIF_PPI / 72)
    assert shown[0].size[0] == width
    every = ["Reader", "Return box", "Sorting", "Repair desk", "Shelves"]
    comes = {"Reader": 0, "Return box": 0, "Sorting": 1, "Repair desk": 2, "Shelves": 3}
    assert [name for name in every if inked(shown[0], drawn.nodes[name])] == every
    for number, frames_of in enumerate(scenes, 1):
        seen = [name for name in every if inked(shown[frames_of[-1]], drawn.nodes[name])]
        assert seen == [name for name in every if comes[name] <= number], f"scene {number}"


def ink(frame: Image.Image, box: tuple[float, float, float, float], color: str) -> int:
    """How many pixels of `frame` inside `box` (left, top, right, bottom in points) are near `color`."""
    target = tuple(int(color[at : at + 2], 16) for at in (1, 3, 5))
    left, top, right, bottom = (round(side * GIF_PPI / 72) for side in box)
    region = frame.crop((left, top, right, bottom))
    near = 0
    for count, pixel in region.getcolors(maxcolors=1 << 16) or ():
        if max(abs(a - b) for a, b in zip(pixel, target, strict=True)) <= 40:  # type: ignore[arg-type]
            near += count
    return near


def test_a_gif_marks_what_its_scene_brings_draws_its_links_on_and_moves_their_dashes(tmp_path):
    told().save(tmp_path / "returns.svg")
    drawn = read((tmp_path / "returns.svg").read_text(encoding="utf-8"))
    sorting = drawn.nodes["Sorting"]
    told().save(tmp_path / "returns.gif")
    shown, held = frames(tmp_path / "returns.gif")
    style = BRAND.style("diagram", "light", "page")
    reach = (style.line / 2 + style.halo) * style.size  # the halo's outer edge, out from the node's side
    ring = (sorting.left - reach, sorting.top, sorting.left, sorting.bottom)
    scene = BRAND.style("motion").scene
    first = [index for index, end in enumerate(itertools.accumulate(held)) if held[0] < end <= held[0] + scene]
    assert ink(shown[first[-1]], ring, style.highlight) > 0  # scene 1 brings Sorting: its halo
    assert ink(shown[0], ring, style.highlight) == 0  # the whole: no halo
    later = len(held) - 1
    assert ink(shown[later], ring, style.highlight) == 0  # the last scene: Sorting stays, unmarked
    # the link "scan" (Return box to Sorting) is drawn in the highlight colour from its start, then its dashes move:
    # watched over its first stretch out of its source, where nothing else is drawn
    [(_, _, pieces, _)] = [link for link in drawn.links if link[:2] == ("Return box", "Sorting")]
    _, x, y = pieces[0]
    stretch = (x + 1, y - 2, x + 3 * style.flow_dash * style.size, y + 2)
    marked = [ink(shown[index], stretch, style.highlight) for index in first]
    assert marked[0] < marked[len(marked) // 2]  # drawn on as the scene begins
    assert shown[first[-2]].tobytes() != shown[first[-1]].tobytes()  # still moving at the scene's end: its dashes


def test_a_gif_is_opaque_on_the_diagram_s_ground_in_its_mode(tmp_path):
    told().save(tmp_path / "dark.gif", mode="dark")
    shown, _ = frames(tmp_path / "dark.gif")
    ground = BRAND.color("background", "dark")
    assert shown[0].getpixel((0, 0)) == tuple(int(ground[at : at + 2], 16) for at in (1, 3, 5))


def test_the_same_diagram_saves_the_same_gif(tmp_path):
    told().save(tmp_path / "first.gif")
    told().save(tmp_path / "second.gif")
    assert (tmp_path / "first.gif").read_bytes() == (tmp_path / "second.gif").read_bytes()


def test_a_diagram_without_scenes_saves_a_gif_of_one_frame(tmp_path):
    told(scenes=False).save(tmp_path / "whole.gif")
    shown, _ = frames(tmp_path / "whole.gif")
    assert len(shown) == 1


def test_each_level_has_scenes_of_its_own():
    inside = Diagram("Inside the desk")
    inside.add("Scanner")
    with inside.scene("The stamp comes last"):
        inside.add("Stamp")
    g = Diagram("Returns")
    with g.scene("A desk opens"):
        g.add("Desk", inside=inside)
    root = ElementTree.fromstring(g.draw(BRAND, "light", "page", 400).svg)  # noqa: S314  (our own output)
    levels = {group.get("data-level"): group for group in root.iter(f"{SVG}g") if group.get("data-level")}
    scenes = {
        index: sorted(group.attrib["data-scenes"] for group in level.iter(f"{SVG}g") if "data-scenes" in group.attrib)
        for index, level in levels.items()
    }
    assert scenes == {"0": ["1"], "1": ["1"]}


# --- the error contract -------------------------------------------------------------------------------------------


def other_diagram_node() -> None:
    g = Diagram()
    mine = g.add("Mine")
    g.link(mine, Diagram().add("Theirs"))


def empty_box() -> None:
    g = Diagram()
    with g.box("Empty"):
        pass


def blank_link_tooltip() -> None:
    g = Diagram()
    g.link(g.add("A"), g.add("B"), tooltip="")


def opens_itself() -> None:
    g = Diagram("Loop")
    g.add("Me", inside=g)


def opens_its_opener() -> None:
    outer, inner = Diagram("Outer"), Diagram("Inner")
    inner.add("Inner node")
    outer.add("Way in", inside=inner)
    inner.add("Way out", inside=outer)


def nested_empty_box() -> None:
    g = Diagram()
    with ExitStack() as stack:
        stack.enter_context(g.box("Outer"))
        stack.enter_context(g.box("Inner"))


def scene_in_a_scene() -> None:
    g = Diagram()
    with g.scene("Outer"), g.scene("Inner"):
        g.add("A")


def empty_scene() -> None:
    g = Diagram()
    g.add("A")
    with g.scene("Nothing yet"):
        pass


def blank_scene_note() -> None:
    g = Diagram()
    with g.scene(" "):
        g.add("A")


def scene_of_mermaid() -> None:
    g = Diagram.from_mermaid("flowchart LR\n  a --> b")
    with g.scene("A step"):
        pass


@pytest.mark.parametrize(
    ("call", "error", "message"),
    [
        pytest.param(lambda: Diagram().add("API", icon=" "), InvalidError, "icon is blank", id="blank icon"),
        pytest.param(
            lambda: Diagram(flow="left"),  # type: ignore[arg-type]  # the point: a wrong flow raises at once
            InvalidError,
            "flow 'left' is not one of 'down', 'right'",
            id="flow",
        ),
        pytest.param(other_diagram_node, InvalidError, "target 'Theirs' belongs to another diagram", id="foreign node"),
        pytest.param(lambda: Diagram().link("a", "b"), TypeError, "made by add", id="not a node"),  # type: ignore[arg-type]
        pytest.param(lambda: Diagram().add("  "), InvalidError, "label is blank", id="blank label"),
        pytest.param(lambda: Diagram().add("A", detail=""), InvalidError, "detail is blank", id="blank detail"),
        pytest.param(lambda: Diagram(" "), InvalidError, "title is blank", id="blank title"),
        pytest.param(lambda: Diagram("A", note="\n"), InvalidError, "note is blank", id="blank note"),
        pytest.param(lambda: Diagram().add("A", tooltip=" "), InvalidError, "tooltip is blank", id="blank tooltip"),
        pytest.param(
            blank_link_tooltip,
            InvalidError,
            "tooltip is blank",
            id="blank link tooltip",
        ),
        pytest.param(opens_itself, InvalidError, "would open inside itself", id="opens itself"),
        pytest.param(opens_its_opener, InvalidError, "would open inside itself", id="opens what opens it"),
        pytest.param(
            lambda: Diagram().add("A", inside="sub"),  # type: ignore[arg-type]  # the point: a wrong type raises
            TypeError,
            "must be a Diagram",
            id="inside not a diagram",
        ),
        pytest.param(empty_box, InvalidError, "box 'Empty' holds no nodes", id="empty box"),
        pytest.param(nested_empty_box, InvalidError, "box 'Inner' holds no nodes", id="empty nested box"),
        pytest.param(scene_in_a_scene, InvalidError, "scene 'Inner' is inside scene 'Outer'", id="scene in a scene"),
        pytest.param(empty_scene, InvalidError, "scene 'Nothing yet' adds nothing", id="empty scene"),
        pytest.param(blank_scene_note, InvalidError, "note is blank", id="blank scene note"),
        pytest.param(scene_of_mermaid, InvalidError, "drawn by Mermaid", id="scene on a Mermaid diagram"),
        pytest.param(
            lambda: Diagram("Nothing").draw(BRAND, "light", "page", 100), InvalidError, "has no nodes", id="no nodes"
        ),
        pytest.param(
            lambda: Diagram().save("flow.pdf"),
            InvalidError,
            "suffix '.pdf' is not one of '.gif', '.svg'",
            id="save suffix",
        ),
    ],
)
def test_a_mistake_raises_at_once_naming_it(call, error, message):
    with pytest.raises(error, match=re.escape(message)):
        call()
