"""Mermaid diagrams drawn by Mermaid itself (12.4.1, in V8: `engine.render_mermaid`) in the brand: the one mapping of a
brand's `[diagram]` style to Mermaid's config, the nodes tabard finds in each kind of diagram (what `inside=` and
`tooltips=` attach to), and the drawing made still (`drawing.still`) and stable (its ids numbered afresh).

    found = read("flowchart LR\\n  web[Web app] --> db[(Orders DB)]")      # its nodes and links, no brand
    drawn = render(source, brand, "light", "page", 453.5, packs)          # a group in points, its nodes marked
    told = scenes(source, found.kind)                                    # its `%% scene:` markers, read
    mark(told, drawn, brand, "light", "page", 453.5, packs)              # each part marked with its scene

Experimental: Mermaid 12 needs a DOM, which linkedom and a shim give it (js/mermaid-render.js); Mermaid 13 renders
without one. Python-built diagrams are tabard's own (`diagram`, ELK).

Dependency direction: the describe layer, below `diagram` (its one user), above `blocks`. It imports `brand`,
`drawing`, `engine` and `errors`.
"""

import csv
import math
import re
import xml.etree.ElementTree as ElementTree
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from . import engine
from .brand import Brand, DiagramStyle, contrast
from .drawing import SVG, renamed, still
from .errors import InvalidError

__all__ = [
    "BLOCKS",
    "EM",
    "MARKER",
    "NODES",
    "PACKS",
    "Read",
    "Rendered",
    "Scenes",
    "config",
    "icons",
    "mark",
    "read",
    "render",
    "scenes",
]

PATCH = "message-patch"
"""The class of the patch of ground the shim sets under a sequence's message label (a lifeline runs under its letters):
the label's own ground, which a scene's halo leaves out with the text."""
EM = 16.0
"""The type size tabard sets Mermaid's text in, in Mermaid's units (its classic default, 16 px): one em. The drawing is
scaled so one em is the brand's diagram size (`style.size` points), and every amount of `[diagram]` (in ems) maps to
Mermaid's units by it."""
NODES: Mapping[str, tuple[str, str, str]] = MappingProxyType(
    {
        "flowchart-v2": ("g.node, g.icon-shape", "id", r"flowchart-(?P<id>.+)-\d+"),
        "sequence": ('g[data-et="participant"]', "data-id", r"(?P<id>.+)"),
        # a composite state is a box, as a flowchart's subgraph is: it shows its states already
        "stateDiagram": ("g.statediagram-state:not(.statediagram-cluster)", "id", r"state-(?P<id>.+)-\d+"),
        "classDiagram": ("g.node", "id", r"classId-(?P<id>.+)-\d+"),
        "er": ("g.node", "id", r"entity-(?P<id>.+)-\d+"),
        "gantt": ("rect.task", "id", r"(?P<id>[^-]+)"),  # the task's id; its label is the text `<id>-text`
        "mindmap": ("g.mindmap-node", "label", ""),  # numbered in source order: known by its label
        "architecture": ("g.architecture-service", "id", r"service-(?P<id>.+)"),
    }
)
"""Each kind of Mermaid diagram whose nodes tabard finds (Mermaid's name for it): the elements that are its nodes (a CSS
selector), where an element's Mermaid id is (`label`: its text), and the pattern that reads the id (after the drawing's
`MERMAID_ID-`). Another kind draws, with no node to give a tooltip or a level."""
PACKS = ("lucide", "kit")
"""The icon packs a Mermaid source names icons from (`lucide:database`, `kit:<name>`): Lucide, as tabard's own diagrams
draw it, and the kit's `[icons]`."""
ICON = re.compile(rf"\b({'|'.join(PACKS)}):([A-Za-z0-9][\w-]*)")
LINK = re.compile(r"L_(?P<ends>.+)_\d+")
"""A flowchart link's Mermaid id: `L_<from>_<to>_<n>`."""
MARKER = re.compile(r"[ \t]*%%[ \t]*scene:(?P<note>.*)")
"""A line of a source that starts a scene: `%% scene: <note>`, a comment to Mermaid."""
BLOCKS: Mapping[str, re.Pattern[str]] = MappingProxyType(
    {
        "flowchart-v2": re.compile(r"subgraph\b"),
        "sequence": re.compile(r"(loop|alt|opt|par|par_over|critical|break|rect|box)\b"),
    }
)
"""The kinds of Mermaid diagram a source may tell in scenes (Mermaid's names), each with the statement that opens a
block of it (Mermaid 12.4.1's grammars); `end` closes one."""
NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
"""What an XML 1.0 document cannot carry (W3C XML 1.0, 2.2 "Characters"): Mermaid writes a label into its SVG as is."""
ZENUML = re.compile(r"(?:\s*---\n.*?\n---[ \t]*\n)?(?:\s|%%[^\n]*\n)*zenuml\b", re.DOTALL)
"""A source whose kind is ZenUML: its first statement, after front matter, blank lines and `%%` comments."""
END = re.compile(r"end\b\s*;?\s*")
ACTIVATE = re.compile(r"(?P<how>activate|deactivate)\s+(?P<on>\S+)")
"""A sequence's statement that makes a participant active, or no longer (Mermaid 12.4.1's grammar)."""
MESSAGE = re.compile(r"(?P<from>[^-<>+:]+?)\s*(?:<<)?--?(?:>>|>|x|\))\s*(?P<sign>[+-]?)\s*(?P<to>[^:+-]+?)\s*:.*")
"""A sequence's message, `+` after its arrow making the participant it goes to active, `-` the one it comes from no
longer (Mermaid 12.4.1's grammar)."""
NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE]-?\d+)?")
NEAR = EM / 2
"""How far, in Mermaid's units, a part of a sequence drawn from part of its source may start from where the whole draws
it and still be the same part: Mermaid draws an activation that ends at once 6 units higher (12.4.1); a sequence's
parts stand further apart (a message's line from the next, a margin and a line of text: 40 at the brand's sizes)."""


@dataclass(frozen=True)
class Read:
    """A Mermaid source as Mermaid reads it: its nodes (Mermaid id: label, in drawing order) and, for a flowchart, its
    links (from, to, label or None); `kind`, Mermaid's name for the kind of diagram."""

    nodes: Mapping[str, str]
    links: tuple[tuple[str, str, str | None], ...]
    kind: str


@dataclass(frozen=True)
class Scenes:
    """A source cut into scenes by its markers: each scene's note, in order; `parts`, the source up to the end of what
    no scene brings and of each scene, each block still open closed (Mermaid reads each); `firsts`, in a flowchart, the
    scene each part comes in, by its key (a node's id, a link's `L_` id, `cluster:<subgraph id>`; 0: no scene's)."""

    notes: tuple[str, ...]
    parts: tuple[str, ...]
    firsts: Mapping[str, int]


@dataclass(frozen=True)
class Rendered:
    """A Mermaid diagram drawn for the brand: `group`, its drawing as one SVG group in points from (0, 0) (`width` by
    `height` at its natural size), its style sheet's rules scoped by the group's id; `smallest`, its smallest type size
    in points; `texts`, the text of each label; `boxes`, each node's box (by Mermaid id) in its own units (where a
    mark drawn inside it goes), `scale` of the group's units to a point; `words`, each text it shows and its outline
    (its box's corners, turned with it), and `marks`, the outline of each outlined rect or polygon and of
    each dot, both in points from (0, 0). Each node is the group's element marked
    `data-node="<Mermaid id>"`."""

    group: ElementTree.Element
    width: float
    height: float
    scale: float
    smallest: float
    texts: tuple[str, ...]
    boxes: Mapping[str, tuple[float, float, float, float]]
    words: tuple[tuple[str, tuple[tuple[float, float], ...]], ...]
    marks: tuple[tuple[tuple[float, float], ...], ...]


def config(
    source: str,
    brand: Brand | None,
    mode: str,
    medium: str,
    width_pt: float | None,
    height_pt: float | None,
    unit: float = EM,
    lane: float | None = None,
) -> dict[str, Any]:
    """Mermaid's config for `source` in `brand`'s `mode` for `medium`, for a place `width_pt` points wide (None: its
    own width) and `height_pt` tall (None: as tall as it needs; a chart then takes `[chart] aspect`), a sequence's
    participants each `lane` units wide and every text wrapped to it (None: unwrapped, each as wide as its name): the
    one mapping of
    the brand's `[diagram]` and `[chart]` styles to Mermaid's theme variables, each kind's sizes and spacing and, where
    neither reaches, its style sheet (`themeCSS`). Without a brand, Mermaid's own look: what reading a source needs.
    Its text is SVG text (no HTML), its security strict, its ids and anything it draws by chance the same each time;
    every key it sets is `secure`, so a `%%{init}%%` or front matter in the source cannot change it.

    Returns:
        The config.
    """
    base: dict[str, Any] = {
        "htmlLabels": False,  # SVG text: tabard's allowlist keeps it, and Typst draws it
        "securityLevel": "strict",  # no click handlers, labels sanitized
        "deterministicIds": True,
        "handDrawnSeed": 1,  # roughjs draws even classic shapes with Math.random unless seeded
    }
    if brand is not None:
        base |= _themed(source, brand, mode, medium, (width_pt, height_pt), unit, lane)
    # Mermaid's own secure keys (its defaults), and every key tabard sets: the brand draws the diagram
    return base | {"secure": [*SECURE, *base]}


SECURE = ("secure", "securityLevel", "startOnLoad", "maxTextSize", "suppressErrorRendering", "maxEdges")
"""Mermaid 12's own `secure` keys (config.schema.yaml, `secure`'s default): what a source may never change."""


def _themed(
    source: str,
    brand: Brand,
    mode: str,
    medium: str,
    place: tuple[float | None, float | None],
    unit: float,
    lane: float | None,
) -> dict[str, Any]:
    """The keys of `config` the brand gives."""
    s = brand.style("diagram", mode, medium)
    ground = brand.color("background", mode) if s.background is None else s.background
    font = brand.font("body").family

    def em(amount: float) -> float:
        return round(amount * unit, 2)

    variables: dict[str, Any] = {
        "darkMode": mode == "dark",
        "background": ground,
        "fontFamily": font,
        "fontSize": f"{unit:g}px",
        "radius": em(s.radius),
        "strokeWidth": em(s.line),
        "useGradient": False,
        "dropShadow": "none",
        # nodes
        **dict.fromkeys(("primaryColor", "mainBkg", "nodeBkg", "actorBkg", "stateBkg", "taskBkgColor"), s.node),
        **dict.fromkeys(("primaryBorderColor", "nodeBorder", "actorBorder", "taskBorderColor"), s.node_border),
        **dict.fromkeys(("primaryTextColor", "nodeTextColor", "textColor", "actorTextColor"), s.text),
        **dict.fromkeys(("stateLabelColor", "classText", "taskTextColor", "taskTextOutsideColor"), s.text),
        **dict.fromkeys(("taskTextLightColor", "taskTextDarkColor", "specialStateColor"), s.text),
        "innerEndBackground": s.node,
        "attributeBackgroundColorOdd": s.node,
        "gridColor": s.node_border,
        # boxes: subgraphs, composite states, a sequence's frames and notes, a gantt's sections
        **dict.fromkeys(("secondaryColor", "tertiaryColor", "clusterBkg", "noteBkgColor", "labelBoxBkgColor"), s.box),
        **dict.fromkeys(("activationBkgColor", "compositeBackground", "compositeTitleBackground"), s.box),
        **dict.fromkeys(
            ("altBackground", "attributeBackgroundColorEven", "sectionBkgColor", "sectionBkgColor2"), s.box
        ),
        **dict.fromkeys(
            ("secondaryBorderColor", "tertiaryBorderColor", "clusterBorder", "noteBorderColor"), s.box_border
        ),
        **dict.fromkeys(("labelBoxBorderColor", "compositeBorder"), s.box_border),
        **dict.fromkeys(("titleColor", "secondaryTextColor", "labelTextColor", "loopTextColor"), s.box_label),
        "tertiaryTextColor": s.text,
        "noteTextColor": s.text,
        "activationBorderColor": s.node_border,
        "altSectionBkgColor": ground,
        # links
        **dict.fromkeys(("lineColor", "defaultLinkColor", "arrowheadColor", "actorLineColor"), s.link),
        **dict.fromkeys(("signalColor", "transitionColor"), s.link),
        **dict.fromkeys(("signalTextColor", "transitionLabelColor"), s.link_label),
        **dict.fromkeys(("edgeLabelBackground", "labelBackgroundColor"), ground),
        "sequenceNumberColor": brand.color("on-primary", mode),
        # a gantt's states
        "activeTaskBkgColor": s.highlight_fill,
        "activeTaskBorderColor": s.highlight,
        "doneTaskBkgColor": s.box,
        "doneTaskBorderColor": brand.color("border-strong", mode),
        "critBkgColor": brand.color("negative-soft", mode),
        "critBorderColor": brand.color("negative", mode),
        **dict.fromkeys(("todayLineColor", "vertLineColor"), s.highlight),
        "errorBkgColor": brand.color("negative-soft", mode),
        "errorTextColor": brand.color("negative", mode),
    }
    series = brand.color("series", mode)
    on_primary = brand.color("on-primary", mode)
    # Mermaid's section scales (mindmap, journey, timeline, treemap, kanban) and pie slices: a section's line and its
    # outline (Mermaid's inverse and darker shades) in its own colour
    for index in range(SECTIONS):
        variables[f"cScale{index}"] = variables[f"pie{index + 1}"] = series[index % len(series)]
        variables[f"cScaleInv{index}"] = variables[f"cScalePeer{index}"] = series[index % len(series)]
        variables[f"cScaleLabel{index}"] = _ink(brand, mode, series[index % len(series)])
    # the charts Mermaid draws take `[chart]`: its colours, its sizes, and its place
    chart = brand.style("chart", mode, medium)
    label, title = unit * chart.size / s.size, unit * chart.title_size / s.size
    detail = unit * s.detail_size / s.size
    width_pt, height_pt = place
    wide = None if width_pt is None else round(width_pt / s.size * unit, 2)  # the place in Mermaid's units
    tall = None if wide is None else round(wide * chart.aspect if height_pt is None else height_pt / s.size * unit, 2)
    # a git graph's branches, a journey's sections and people (its config's lists add to Mermaid's, never replace them)
    for index in range(8):
        variables[f"git{index}"] = variables[f"fillType{index}"] = series[index % len(series)]
        variables[f"actor{index}"] = series[index % len(series)]
        variables[f"gitBranchLabel{index}"] = _ink(brand, mode, series[index % len(series)])
    variables["faceColor"] = s.node
    variables |= {
        # a pie's slices parted by the ground, its rim a node's border; an architecture's edges and groups
        "pieStrokeColor": ground,
        "pieOuterStrokeColor": s.node_border,
        **dict.fromkeys(("archEdgeColor", "archEdgeArrowColor"), s.link),
        "archGroupBorderColor": s.box_border,
        "commitLabelColor": s.text,
        "commitLabelBackground": ground,
        "commitLabelFontSize": _px(detail),
        "tagLabelColor": s.text,
        "tagLabelBackground": s.node,
        "tagLabelBorder": s.node_border,
        "tagLabelFontSize": _px(detail),
        **dict.fromkeys((f"quadrant{index}Fill" for index in range(1, 5)), s.node),
        **dict.fromkeys((f"quadrant{index}TextFill" for index in range(1, 5)), s.text),
        **dict.fromkeys(("quadrantTitleFill", "quadrantPointTextFill"), chart.text),
        **dict.fromkeys(("quadrantXAxisTextFill", "quadrantYAxisTextFill"), chart.label),
        **dict.fromkeys(("quadrantInternalBorderStrokeFill", "quadrantExternalBorderStrokeFill"), s.node_border),
        "quadrantPointFill": series[0],
        "xyChart": {
            "backgroundColor": ground,
            **dict.fromkeys(("titleColor", "dataLabelColor"), chart.text),
            **dict.fromkeys(("legendTextColor", "xAxisTitleColor", "xAxisLabelColor"), chart.label),
            **dict.fromkeys(("yAxisTitleColor", "yAxisLabelColor"), chart.label),
            **dict.fromkeys(("xAxisTickColor", "xAxisLineColor", "yAxisTickColor", "yAxisLineColor"), chart.axis),
            "plotColorPalette": ",".join(series),
        },
        "packet": {
            "byteFontSize": _px(detail),
            "labelFontSize": _px(unit),
            "titleFontSize": _px(title),
            **dict.fromkeys(("startByteColor", "endByteColor"), s.detail),
            **dict.fromkeys(("labelColor", "titleColor"), s.text),
            "blockFillColor": s.node,
            "blockStrokeColor": s.node_border,
            "blockStrokeWidth": f"{em(s.line):g}",
        },
        "radar": {
            "axisColor": chart.axis,
            "axisLabelFontSize": label,
            "legendFontSize": label,
            "legendBoxSize": label,
            "graticuleColor": chart.grid,
        },
    }
    spacing = {
        "nodeSpacing": em(s.node_gap),
        "rankSpacing": em(s.layer_gap),
        "padding": em(s.padding),
        "diagramPadding": em(s.margin),
        "wrappingWidth": em(s.node_width),
        "curve": "rounded",  # tabard's own links bend round (`bend`)
    }
    options = engine.ELK_OPTIONS  # the layout tabard's own diagrams run, as far as Mermaid names it
    themed: dict[str, Any] = {
        "theme": "base",
        "fontFamily": font,
        "themeVariables": variables,
        "elk": {
            "nodePlacementStrategy": options["elk.layered.nodePlacement.strategy"],
            "considerModelOrder": options["elk.layered.considerModelOrder.strategy"],
            "mergeEdges": options["elk.layered.mergeHierarchyEdges"] == "true",
        },
        "flowchart": spacing,
        "state": spacing,
        "class": spacing,
        "er": {**spacing, "fontSize": unit, "entityPadding": em(s.padding), "minEntityWidth": em(s.node_width)},
        "sequence": {
            "actorFontFamily": font,
            "messageFontFamily": font,
            "noteFontFamily": font,
            "actorFontSize": unit,
            "messageFontSize": unit * s.link_size / s.size,
            "noteFontSize": unit * s.detail_size / s.size,
            "actorFontWeight": s.weight,
            "messageFontWeight": s.detail_weight,
            "mirrorActors": False,
            # a participant as wide as its lane, every text wrapped to it less its padding; without a lane, its texts
            # unwrapped but a frame's label, which Mermaid always wraps: one as wide as `node-width` fits its frame
            **(
                {"wrap": False, "width": em(s.node_width + 2 * s.label_gap) + FRAME}
                if lane is None
                else {"wrap": True, "width": lane}
            ),
            "wrapPadding": em(s.label_gap),
            "actorMargin": em(s.node_gap),
            "diagramMarginX": em(s.margin),
            "diagramMarginY": em(s.margin),
            "boxTextMargin": em(s.label_gap),
            "noteMargin": em(s.padding),
            "messageMargin": em(s.layer_gap),
        },
        "gantt": {
            "fontSize": unit * s.detail_size / s.size,
            "sectionFontSize": unit,
            "barHeight": em(s.tile),
            "barGap": em(s.link_gap / 2),
            "topPadding": em(s.layer_gap),
            "gridLineStartPadding": em(s.layer_gap),
            # day and month: a date that fits under its tick at the detail size (Mermaid's 2026-01-05 does at 10 px)
            "axisFormat": "%-d %b",
        },
        "mindmap": {"padding": em(s.padding)},
        "journey": {
            **dict.fromkeys(("taskFontFamily", "titleFontFamily"), font),
            "taskFontSize": unit,
            # a task's words on its fill: Mermaid picks light or dark by the fill's brightness, so each is the brand
            # role that reads on the fills of the series
            "taskTextLightColor": on_primary,
            "taskTextDarkColor": chart.text,
            "titleFontSize": _px(title),
            "titleColor": chart.text,
            "width": em(s.node_width + 2 * s.padding),  # a node's box: its label's width and padding either side
            "taskMargin": em(s.node_gap),
            "leftMargin": LEGEND + em(s.node_gap),  # its tasks start this far past its legend's widest name
            "diagramMarginX": em(s.margin),
            "diagramMarginY": em(s.margin),
        },
        "quadrantChart": {
            "titleFontSize": title,
            **dict.fromkeys(("xAxisLabelFontSize", "yAxisLabelFontSize", "pointLabelFontSize"), label),
            "quadrantLabelFontSize": unit,
            # a point a chart's point across, its label a label's gap under it; a quadrant's name a node's padding in
            "pointRadius": em(chart.point / 2),
            "pointTextPadding": em(chart.point / 2 + s.label_gap),
            "quadrantTextTopPadding": em(s.padding),
        },
        "xyChart": {
            "titleFontSize": title,
            "legendFontSize": label,
            **{axis: {"labelFontSize": label, "titleFontSize": label} for axis in ("xAxis", "yAxis")},
        },
        "sankey": {"nodeColors": _sankey(source, series)},
        "c4": {
            **_c4(s, font, unit),
            "c4ShapeMargin": em(s.node_gap),
            "c4ShapePadding": em(s.padding),
            "width": em(s.node_width + 2 * s.padding),
            "diagramMarginX": em(s.margin),
            "diagramMarginY": em(s.margin),
        },
        "timeline": {"leftMargin": em(s.margin)},
        # a packet's rows, each with its bits' numbers over it (Mermaid's 5 holds them at its own 10)
        "packet": {"rowHeight": em(s.tile), "paddingY": em(s.detail_size / s.size + s.label_gap)},
        # a radar sets its title in its top margin, over the top axis's name: the margin holds a line of the title more
        "radar": {"marginTop": RADAR + title * LINE},
        "themeCSS": _css(brand, mode, medium, unit),
        # for the shim (not Mermaid): the inks a word may take over a fill that Mermaid gives one colour for all, and
        # the class of a message label's patch of `ground`
        "tabardInks": {
            "ground": ground,
            "inks": [brand.color("on-primary", mode), brand.color("text", mode)],
            "patch": PATCH,
        },
    }
    if wide is not None and tall is not None:  # a chart fills its place (else Mermaid's own size)
        themed["gantt"]["useWidth"] = wide  # else Mermaid reads its container, which V8 has not
        themed["quadrantChart"] |= {"chartWidth": wide, "chartHeight": tall}
        themed["xyChart"] |= {"width": wide, "height": tall}
        themed["sankey"] |= {"width": wide, "height": tall}
        themed["radar"] |= {"width": wide - 2 * RADAR, "height": tall - 2 * RADAR - title * LINE}
        themed["treemap"] = {"nodeWidth": wide / TREEMAP, "nodeHeight": tall / TREEMAP}
        themed["packet"] |= {"bitWidth": (wide - PACKET) / BITS}
    return themed


SECTIONS = 12
"""The colours a section scale of Mermaid 12 takes (its `THEME_COLOR_LIMIT`)."""
LEGEND = 40
"""Where a journey's legend sets its names, in Mermaid's units (its renderer's constant): its tasks start at its
`leftMargin` plus its widest name, so a margin past the names starts here."""
LEGEND_LINE = 20
"""How far apart a journey's legend sets its names, in Mermaid's units (its renderer's constant)."""
TREEMAP = 10
"""Mermaid 12's treemap is `nodeWidth` and `nodeHeight` times this wide and tall (its renderer's constant)."""
RADAR = 50
"""The margin round a radar, in Mermaid's units (its default `marginTop` and the others), outside its `width`."""
LINE = 1.2
"""A line of text in ems: the CSS `line-height: normal` of most fonts (CSS 2.1, 10.8.1, suggests 1.0 to 1.2)."""
BITS = 32
"""The bits on a row of a packet diagram: Mermaid's `bitsPerRow` (its default)."""
PACKET = 2
"""What a packet diagram's row is wider than its bits, in Mermaid's units (its renderer's constant)."""
WORDS = {f"{{{SVG}}}{tag}" for tag in ("g", "text", "tspan")}
"""What holds a C4 element's text, which Mermaid 12 sets white (`#FFFFFF`)."""


def _ink(brand: Brand, mode: str, fill: str) -> str:
    """The brand's ink for words on `fill`: its on-primary or its text colour, whichever contrasts more with it (WCAG
    contrast, Understanding SC 1.4.3).

    Returns:
        The colour, `#RRGGBB`.
    """
    inks = (brand.color("on-primary", mode), brand.color("text", mode))
    return max(inks, key=lambda ink: contrast(ink, fill))


def _px(size: float) -> str:
    """A type size in Mermaid's units as CSS: `14px`.

    Returns:
        The size.
    """
    return f"{round(size, 2):g}px"


def _sankey(source: str, series: Sequence[str]) -> dict[str, str]:
    """Each node of a sankey diagram `source` (its CSV rows after the `sankey` line) in the colour of the series it
    takes in order of appearance, as Mermaid's own scheme would: none for another kind of diagram.

    Returns:
        The colours by node.
    """
    lines = source.splitlines()
    start = next((at for at, line in enumerate(lines) if re.fullmatch(r"\s*sankey(-beta)?\s*", line)), None)
    if start is None:
        return {}
    rows = [line for line in lines[start + 1 :] if line.strip() and not line.lstrip().startswith("%%")]
    names = dict.fromkeys(name.strip() for row in csv.reader(rows) for name in row[:2])
    return {name: series[index % len(series)] for index, name in enumerate(names)}


def _c4(s: DiagramStyle, font: str, unit: float) -> dict[str, Any]:
    """A C4 diagram's config: each element's type at the diagram's size, a relation's at its links', a boundary's at
    its boxes', all in the brand's font; an element filled as a node, an external one as a box.

    Returns:
        The config.
    """
    elements = ["person", "system", "system_db", "system_queue", "container", "container_db", "container_queue"]
    elements += ["component", "component_db", "component_queue"]
    found: dict[str, Any] = {
        "messageFontSize": unit * s.link_size / s.size,
        "boundaryFontSize": unit * s.box_size / s.size,
    }
    found |= {"messageFontFamily": font, "boundaryFontFamily": font}
    for element in elements:
        for name, fill, border in ((element, s.node, s.node_border), (f"external_{element}", s.box, s.box_border)):
            found |= {f"{name}FontSize": unit, f"{name}FontFamily": font, f"{name}FontWeight": s.weight}
            found |= {f"{name}_bg_color": fill, f"{name}_border_color": border}
    return found


def _css(brand: Brand, mode: str, medium: str, unit: float) -> str:
    """The style sheet for what no theme variable of Mermaid 12 reaches: corners, label weights, line widths, the
    highlighted link, a sequence's lifelines, a gantt's axis, a class diagram's cardinalities, and the sizes Mermaid
    sets in code (a timeline's title, a sankey's labels, a radar's title, a C4 element's lines, a treemap's text).

    Returns:
        The style sheet.
    """
    s = brand.style("diagram", mode, medium)
    c = brand.style("chart", mode, medium)
    series = brand.color("series", mode)
    font = brand.font("body").family

    def em(amount: float) -> str:
        return f"{round(amount * unit, 2):g}px"

    links = ".flowchart-link, .transition, .relation, .messageLine0, .messageLine1"
    return " ".join(
        (
            f".node rect.basic, .node rect.label-container, rect.actor, .statediagram-state rect.basic "
            f"{{ rx: {em(s.radius)}; ry: {em(s.radius)}; }}",
            # a label's words are tspans that set their own weight (normal): the rule reaches them
            f".nodeLabel, .classTitle, .entityLabel, text.actor tspan, text.actor, .node .label tspan "
            f"{{ font-weight: {s.weight}; }}",
            f".edgeLabel text, .edgeLabel tspan, .messageText, .loopText, .labelText "
            f"{{ font-weight: {s.detail_weight}; fill: {s.link_label}; }}",
            f".edgeLabel .label {{ font-size: {em(s.link_size / s.size)}; }}",  # a link's label (Mermaid: 14 px in ER)
            # a link's label on a patch of the ground that hides the lines under it (Mermaid's is half clear: its own
            # line and any other ran through its letters), as tabard's own labels are
            ".edgeLabel rect.background { opacity: 1; }",
            ".commit-label-bkg { opacity: 1; }",  # a git graph's commit label: on a branch's curve, the same
            f".cluster-label text, .cluster-label tspan {{ font-weight: {s.weight}; fill: {s.box_label}; }}",
            f"{links} {{ stroke-width: {em(s.link_line)}; }}",
            f".flowchart-link.edge-thickness-thick {{ stroke: {s.highlight}; stroke-width: {em(s.highlight_line)}; }}",
            f".node rect, .node polygon, .node path, .node circle, rect.actor {{ stroke-width: {em(s.line)}; }}",
            f".cluster rect {{ stroke-width: {em(s.line)}; rx: {em(s.box_radius)}; ry: {em(s.box_radius)}; }}",
            f".actor-line {{ stroke: {s.link}; stroke-width: {em(s.link_line)}; }}",
            f".taskText, .taskTextOutsideRight, .taskTextOutsideLeft, .sectionTitle {{ fill: {s.text}; }}",
            # a gantt's axis: d3 sets its own font (10 px sans-serif) and draws its lines in the text colour
            f'.tick text {{ fill: {s.detail}; font-family: "{font}"; font-size: {em(s.detail_size / s.size)}; }}',
            f".grid .tick line {{ stroke: {s.node_border}; }}",
            # a class diagram's cardinalities (Mermaid sets 11 px) at the size of a link's label
            f".edgeTerminals {{ font-size: {em(s.link_size / s.size)}; }}",
            # what Mermaid 12 sets in code, out of its config's reach: a title it writes straight into the drawing
            # (a timeline's at 4ex, a C4's at its font size) and a radar's, a timeline's line (black), a sankey's
            # labels (14), a C4 element's type and description (0.75 and 0.82 em), and a treemap's labels and values,
            # set in each one's own style (38 down to 8, 12, 10): there the rule must be important
            f"> text, .radarTitle {{ font-size: {em(c.title_size / s.size)}; font-weight: {c.title_weight}; "
            f"fill: {c.text}; }}",
            f"text.journey-section {{ fill: {s.text}; }}",  # Mermaid gives it its section's class: its box's fill
            # a journey's people, a line each at Mermaid's fixed spacing: no larger than a line (`render` may grow
            # the unit), which on a slide is still at the minimum or above
            f"text.legend {{ font-size: {round(min(unit, LEGEND_LINE), 2):g}px; }}",
            f".lineWrapper line {{ stroke: {s.link}; stroke-width: {em(s.link_line)}; }}",
            f".node-labels {{ font-size: {em(c.size / s.size)}; fill: {c.text}; }}",
            f".c4-shape .label .c4-type, .c4-shape .label .c4-descr {{ font-size: {em(s.detail_size / s.size)}; }}",
            # no filter: a timeline's events in their section's colour, not brightened; a sequence's participants flat,
            # without the shadow Mermaid gives them whatever `dropShadow` says
            ".eventWrapper, rect.actor { filter: none; }",
            # a section's shapes in its colour of the series, as Mermaid sets them (`cScale`) but for kanban, which
            # lightens or darkens it in code
            *(
                f".section-{index - 1} rect, .section-{index - 1} path, .section-{index - 1} circle, "
                f".section-{index - 1} polygon {{ fill: {color}; stroke: {color}; }}"
                for index in range(SECTIONS)
                for color in [series[index % len(series)]]
            ),
            # the colours Mermaid 12 writes into an element itself, out of its theme's reach: a C4 relation's line and
            # words (#444444), a journey's task outlines, faces and people's rims (#666, #999, #000)
            f'[stroke="#444444"] {{ stroke: {s.link}; }} [fill="#444444"] {{ fill: {s.link_label}; }}',
            f'rect[stroke="#666"], .face, circle[stroke="#000"] {{ stroke: {s.node_border}; }}',
            f'circle[fill="#666"] {{ fill: {s.text}; stroke: {s.text}; }} .mouth {{ stroke: {s.text}; }}',
            # a packet's bit numbers end 2 units over their field: their bottom, not their baseline, so none touches it
            ".packetByte { dominant-baseline: text-after-edge; }",
            f".treemapLabel, .treemapSectionLabel {{ font-size: {em(c.size / s.size)} !important; }}",
            f".treemapValue, .treemapSectionValue {{ font-size: {em(s.detail_size / s.size)} !important; }}",
        )
    )


def icons(source: str) -> list[tuple[str, str]]:
    """Each icon `source` names from tabard's packs (`PACKS`), as (pack, name), in order.

    Returns:
        The icons.
    """
    return ICON.findall(source)


def read(source: str) -> Read:
    """`source` as Mermaid reads it, drawn once without a brand or fonts (fast: Mermaid's estimates).

    Returns:
        Its nodes and links.

    Raises:
        InvalidError: Mermaid cannot draw it, with Mermaid's message (a mistake names its line); a ZenUML source,
            which the vendored Mermaid does not draw (its plugin is not bundled); a source with a character an SVG
            cannot carry (a control character, a lone surrogate).
        ExtraError: Mermaid is not installed (the extra `mermaid`).
    """
    if bad := NOT_XML.search(source):
        raise InvalidError(
            f"the source has {bad.group()!r} at character {bad.start()}, which cannot be drawn: an SVG carries no "
            "control character (but a tab and a line break) and no lone surrogate"
        )
    if ZENUML.match(source):
        raise InvalidError("ZenUML is not supported: write it as a sequenceDiagram")
    root, drawn = _drawn(source, None, "light", "page", None, {})
    kind = drawn.kind
    nodes = {name: _label(element, root) for name, element in _nodes(root, kind).items()}
    links: list[tuple[str, str, str | None]] = []
    if kind == "flowchart-v2":
        labels = {
            label.get("data-id"): " ".join("".join(label.itertext()).split())
            for label in root.iter(f"{{{SVG}}}g")
            if label.get("class") == "label" and label.get("data-id")
        }
        for path in root.iter(f"{{{SVG}}}path"):
            found = LINK.fullmatch(path.get("data-id") or "")
            ends = None if found is None else _ends(found["ends"], nodes)
            if ends is not None:
                links.append((*ends, labels.get(path.get("data-id")) or None))
    return Read(MappingProxyType(nodes), tuple(links), kind)


def scenes(source: str, kind: str) -> Scenes:
    """`source` (of Mermaid's `kind`) cut into scenes by its markers (`MARKER`): what follows a marker comes in at that
    scene. A flowchart's scene brings the nodes, links and subgraphs its part names first (each part read by Mermaid);
    a sequence's is found where it is drawn (`mark`).

    Returns:
        The scenes; none for a source without markers.

    Raises:
        InvalidError: a marker in a kind not of `BLOCKS`, with a blank note, or bringing nothing (no statement before
            the next marker or the end), naming its line.
    """
    lines = source.splitlines()
    markers = [(at, found["note"].strip()) for at, line in enumerate(lines) if (found := MARKER.fullmatch(line))]
    if not markers:
        return Scenes((), (), MappingProxyType({}))
    if kind not in BLOCKS:
        raise InvalidError(
            f"line {markers[0][0] + 1}: scene markers are for flowcharts and sequences, not a Mermaid {kind}"
        )
    ends = [at for at, _ in markers[1:]] + [len(lines)]
    for (at, note), end in zip(markers, ends, strict=True):
        if not note:
            raise InvalidError(f"line {at + 1}: a scene needs a note: %% scene: <note>")
        if not any(line.strip() and not line.strip().startswith("%%") for line in lines[at + 1 : end]):
            raise InvalidError(f"line {at + 1}: scene {note!r} brings nothing; write what it brings under its marker")

    def upto(end: int) -> str:
        depth = sum(
            1 if BLOCKS[kind].match(line.strip()) else -1 if END.fullmatch(line.strip()) else 0 for line in lines[:end]
        )
        # a sequence's participant still active ends active (Mermaid draws an activation once it ends)
        active: Counter[str] = Counter()  # by participant: how many activations it has open
        for line in lines[:end] if kind == "sequence" else ():
            if found := ACTIVATE.fullmatch(line.strip()):
                active[found["on"]] += 1 if found["how"] == "activate" else -1
            elif (found := MESSAGE.fullmatch(line.strip())) and found["sign"]:
                active[found["to"] if found["sign"] == "+" else found["from"]] += 1 if found["sign"] == "+" else -1
        ending = [f"deactivate {name}" for name, count in active.items() for _ in range(count)]
        return "\n".join(lines[:end] + ending + ["end"] * depth)

    parts = tuple(upto(end) for end in [markers[0][0], *ends])
    firsts: dict[str, int] = {}
    if kind == "flowchart-v2":
        for scene, part in enumerate(parts):
            root, _ = _drawn(part, None, "light", "page", None, {})
            for key in _keys(root, kind):
                firsts.setdefault(key, scene)
    return Scenes(tuple(note for _, note in markers), parts, MappingProxyType(firsts))


def _keys(root: ElementTree.Element, kind: str) -> list[str]:
    """The keys of a flowchart drawing's parts (`Scenes.firsts`): its nodes, its links and its subgraphs, in drawing
    order.

    Returns:
        The keys.
    """
    links = [
        path.attrib["data-id"] for path in root.iter(f"{{{SVG}}}path") if LINK.fullmatch(path.get("data-id") or "")
    ]
    clusters = [f"cluster:{name}" for name in _clusters(root)]
    return [*_nodes(root, kind), *links, *clusters]


def _clusters(root: ElementTree.Element) -> list[str]:
    """The subgraph id of each cluster a flowchart drawing draws, in drawing order, from its element's id (its own
    Mermaid's before `render` numbers them afresh).

    Returns:
        The ids.
    """
    return [
        (group.get("id") or "").removeprefix(f"{engine.MERMAID_ID}-")
        for group in root.iter(f"{{{SVG}}}g")
        if "cluster" in (group.get("class") or "").split()
    ]


def mark(
    told: Scenes,
    rendered: Rendered,
    brand: Brand,
    mode: str,
    medium: str,
    place: tuple[float, float | None] | None,
    packs: Mapping[str, Mapping[str, Any]],
) -> None:
    """Mark each part of `rendered`, a drawing of the source `told` cuts, with the scene it comes in (`data-scene`), and
    when it comes in (`data-delay`, `data-span`, milliseconds: `_timed`), as a tabard drawing's parts are (`diagram`).
    The drawing is `render`ed for `place` (its width and at most its height, in points) with `packs`, once for each
    prefix of the source; see `_mark`.
    """
    if not told.notes:
        return
    _mark(told, rendered, brand, mode, medium, place, packs)
    _timed(rendered.group, brand.style("diagram", mode, medium))


def _set(element: ElementTree.Element, start: float, span: float) -> None:
    """Write when `element` starts and how long it takes, in milliseconds (`data-delay`, `data-span`)."""
    element.set("data-delay", f"{start:.2f}")
    element.set("data-span", f"{span:.2f}")


def _timed(group: ElementTree.Element, style: DiagramStyle) -> None:
    """When each part a scene brings starts and how long it takes, as `diagram._timing` sets a tabard drawing's: each
    link of a scene draws one after another, `draw_stagger` apart, each over `draw`, and a flowchart's node comes in as
    the link into it reaches it (its line brings it); a label comes with its link; a sequence's message brings the text
    written before it (its own text) with it; the rest fades in over `enter`.
    """
    marked = [each for each in group.iter() if each.get("data-scene")]
    nodes = {name: "" for each in group.iter() if (name := each.get("data-node"))}  # the names, as `_ends` reads them
    sequence = group.get("data-mermaid") == "sequence"
    started: dict[str, int] = {}  # the links and messages of each scene so far
    starts: dict[str, float] = {}  # a flowchart link's start, by its Mermaid id
    reached: dict[str, tuple[str, float]] = {}  # a node: the scene of the link reaching it, and when that link ends
    waiting: dict[str, list[ElementTree.Element]] = {}  # a sequence's texts not yet followed by their message, by scene
    for each in marked:
        scene = each.get("data-scene", "")
        link = each.get("data-id") or ""
        if each.tag == f"{{{SVG}}}path" and link.startswith("L_"):
            start = started.get(scene, 0) * style.draw_stagger
            started[scene] = started.get(scene, 0) + 1
            starts[link] = start
            found = LINK.fullmatch(link)
            ends = None if found is None else _ends(found["ends"], nodes)
            if ends is not None:
                reached.setdefault(ends[1], (scene, start + style.draw))
            _set(each, start, style.draw)
        elif each.get("data-et") == "message":
            start = started.get(scene, 0) * style.draw_stagger
            started[scene] = started.get(scene, 0) + 1
            _set(each, start, style.draw)
            for text in waiting.pop(scene, []):  # its text, written before it in the source
                _set(text, start, style.draw)
        elif "edgeLabel" in (each.get("class") or "").split():
            inner = next(
                (child.get("data-id") for child in each.iter() if (child.get("data-id") or "").startswith("L_")), None
            )
            _set(each, starts.get(inner or "", 0.0), style.draw if inner in starts else style.enter)
        elif sequence and each.get("data-node") is None:
            waiting.setdefault(scene, []).append(each)
        # a node is set below, once every link is known
    for each in marked:
        name = each.get("data-node")
        if name is not None and name in reached and reached[name][0] == each.get("data-scene"):
            _set(each, reached[name][1], style.enter)
    for scene in waiting:  # a text with no message after it in its scene: as the rest
        for text in waiting[scene]:
            _set(text, 0.0, style.enter)
    for each in marked:
        if each.get("data-delay") is None:
            _set(each, 0.0, style.enter)


def _mark(
    told: Scenes,
    rendered: Rendered,
    brand: Brand,
    mode: str,
    medium: str,
    place: tuple[float, float | None] | None,
    packs: Mapping[str, Mapping[str, Any]],
) -> None:
    """Mark each part of `rendered`, a drawing of the source `told` cuts, with the scene it comes in (`data-scene`, from
    1; a part in every scene is left as it is). In a flowchart a node, a link with its label and a subgraph come in
    `told.firsts` says. A sequence is drawn top to bottom in source order: its participants and lifelines are in every
    scene, and each other part drawn at the root (a message's line, its text, a note, a frame, an activation) comes in
    the first scene whose part of the source, drawn on its own as the whole is (`brand`, `mode`, `medium`, `width_pt`,
    `packs`), draws a part of its kind starting where it starts: what a part of the source draws stays where it is
    when more follows.
    """
    group = rendered.group
    if not told.notes:
        return
    if group.get("data-mermaid") == "flowchart-v2":
        whole, _ = _drawn(told.parts[-1], None, "light", "page", None, {})
        clusters = iter(_clusters(whole))  # the same subgraphs, in the same order, as in the drawing
        for element in group.iter():
            classes = (element.get("class") or "").split()
            key = element.get("data-node")
            if element.tag == f"{{{SVG}}}path" and LINK.fullmatch(element.get("data-id") or ""):
                key = element.attrib["data-id"]
            elif "edgeLabel" in classes:
                key = next((label.get("data-id") for label in element if label.get("data-id")), None)
            elif "cluster" in classes:
                key = f"cluster:{next(clusters)}"
            if key is not None and told.firsts.get(key, 0):  # a label or a node Mermaid drew of none: every scene's
                element.set("data-scene", str(told.firsts[key]))
        return
    found = [
        [_place(part) for part in _told(render(source, brand, mode, medium, place, packs).group)]
        for source in told.parts
    ]

    def drawn(where: tuple[str, str, float], places: list[tuple[str, str, float]]) -> bool:
        return any(where[:2] == other[:2] and abs(where[2] - other[2]) <= NEAR for other in places)

    for part in _told(group):
        where = _place(part)
        scene = next(scene for scene, places in enumerate(found) if drawn(where, places) or scene == len(found) - 1)
        if scene:
            part.set("data-scene", str(scene))


def _told(group: ElementTree.Element) -> list[ElementTree.Element]:
    """The parts of a sequence's drawing (`group`, its root's children) a scene may bring: all but its style sheet,
    its definitions and what draws a participant or its lifeline (in every scene).

    Returns:
        The parts, in drawing order.
    """
    always = ("participant", "life-line")
    return [
        part
        for part in group
        if part.tag not in (f"{{{SVG}}}style", f"{{{SVG}}}defs")
        and len(part) + len(part.text or "") + len(part.attrib) > 0
        and not any(
            each.get("data-et") in always or "actor-bottom" in (each.get("class") or "") for each in part.iter()
        )
    ]


def _place(part: ElementTree.Element) -> tuple[str, str, float]:
    """Where a part of a sequence's drawing starts: its tag, its class and its top in the drawing's units (the least
    `y` its shapes and texts give: a sequence's parts are drawn where they are, with no transform).

    Returns:
        The three.
    """
    tops: list[float] = []
    for each in part.iter():
        tops += [float(NUMBER.findall(each.attrib[name])[0]) for name in ("y", "y1", "y2") if name in each.attrib]
        if "cy" in each.attrib:
            tops.append(float(each.attrib["cy"]) - float(each.get("r", "0")))
        if "points" in each.attrib or "d" in each.attrib:
            numbers = [float(number) for number in NUMBER.findall(each.get("points") or each.get("d") or "")]
            tops += numbers[1::2]
    return part.tag, part.get("class") or "", round(min(tops), 1) if tops else 0.0


def render(
    source: str,
    brand: Brand,
    mode: str,
    medium: str,
    place: tuple[float, float | None] | None,
    packs: Mapping[str, Mapping[str, Any]],
) -> Rendered:
    """`source` drawn by Mermaid in `brand`'s `mode` for `medium`, for a `place` (its width and at most its height, in
    points; None: its own size), with the icon packs `packs` (Iconify JSON, by name). Mermaid draws some of a kind in
    its own units whatever the type size (a journey's faces, a timeline's rows): a drawing that would have to shrink
    below the brand's minimum size to fit its place is drawn again with as many more units to the em as it must
    shrink, which shrinks those parts against its text: once, kept where its text then comes out larger (what is still
    too small is the document's problem).

    Returns:
        The drawing: a group in points, each node marked, its ids numbered afresh (`MERMAID_ID`, then `-1`, `-2` ...).

    Raises:
        InvalidError: Mermaid cannot draw it, with Mermaid's message.
        ExtraError: Mermaid is not installed (the extra `mermaid`).
    """
    size = brand.style("diagram", mode, medium).size
    unit = EM
    root, drawn = _drawn(source, brand, mode, medium, place, packs, unit)
    lane = None  # a sequence's, in ems: drawn in whole units up, so what fits it exactly is not wrapped
    if drawn.kind == "sequence":
        lane = _lane(root, brand, mode, medium, place)
        source = KEPT.sub(r"\g<head>nowrap:", source)
        root, drawn = _drawn(source, brand, mode, medium, place, packs, unit, math.ceil(lane * unit))
    if place is not None:
        fit, least = _fitted(root, drawn.smallest, unit, size, place)
        if least < brand.size("minimum", medium):
            larger = unit / fit
            lanes = None if lane is None else math.ceil(lane * larger)
            again = _drawn(source, brand, mode, medium, place, packs, larger, lanes)
            if _fitted(again[0], again[1].smallest, larger, size, place)[1] > least:  # kept where its text is larger
                (root, drawn), unit = again, larger
    kind = drawn.kind
    boxes: dict[str, tuple[float, float, float, float]] = {}
    for name, element in _nodes(root, kind).items():
        element.set("data-node", name)
        left, top, wide, tall = map(float, element.attrib.pop("data-box").split())
        boxes[name] = (left, top, wide, tall)
    for element in root.iter():
        element.attrib.pop("data-box", None)  # a node of a kind tabard does not find
    order = [old for element in root.iter() if (old := element.get("id"))]  # the root's first: MERMAID_ID
    names = {old: f"{engine.MERMAID_ID}-{index}" if index else engine.MERMAID_ID for index, old in enumerate(order)}
    renamed(root, lambda old: names.get(old, old))
    scale = size / unit
    left, top, width, height = map(float, root.get("viewBox", "").split())
    group = ElementTree.Element(
        f"{{{SVG}}}g",
        {
            "id": engine.MERMAID_ID,
            "class": root.get("class", ""),
            "data-mermaid": kind,  # what Mermaid drew: `tabard check` measures its nodes as drawn
            "transform": f"scale({scale:.6f}) translate({-left:.3f} {-top:.3f})",
            # the paint its style sheet gives the root, which the shim wrote into its attributes, for what inherits it
            **{paint: root.attrib[paint] for paint in ("fill", "stroke") if paint in root.attrib},
        },
    )
    group.extend(root)
    texts = tuple(
        text for element in root.iter(f"{{{SVG}}}text") if (text := " ".join("".join(element.itertext()).split()))
    )

    def points(outline: tuple[tuple[float, float], ...]) -> tuple[tuple[float, float], ...]:
        return tuple(((x - left) * scale, (y - top) * scale) for x, y in outline)

    return Rendered(
        group,
        width * scale,
        height * scale,
        scale,
        (drawn.smallest or unit) * scale,
        texts,
        MappingProxyType(boxes),
        tuple((text, points(outline)) for text, outline in drawn.words),
        tuple(points(outline) for outline in drawn.marks),
    )


def _fitted(
    root: ElementTree.Element, smallest: float | None, unit: float, size: float, place: tuple[float, float | None]
) -> tuple[float, float]:
    """How much a drawing at `unit` Mermaid units to the em (`size` points) shrinks to fit `place`, and its smallest
    text in points then.

    Returns:
        The shrink (at most 1) and the size.
    """
    *_, width, height = (float(each) * size / unit for each in root.get("viewBox", "").split())
    fit = min(1.0, place[0] / width, math.inf if place[1] is None else place[1] / height)
    return fit, (smallest or unit) * size / unit * fit


def _lane(
    root: ElementTree.Element, brand: Brand, mode: str, medium: str, place: tuple[float, float | None] | None
) -> float:
    """How wide, in ems, each of a sequence's participants and the lane its texts wrap to is, from its drawing
    unwrapped (`root`): as wide as its longest line, at most the brand's `node-width` (where tabard's own labels wrap)
    and, in a `place`, its share of the place (a `margin` either side, a `node-gap` between two), but never narrower
    than a word, which Mermaid would break. Each with a `label-gap` of padding either side, measured as Mermaid wraps
    (12.4.1's `wrapLabel`: a word stays on its line while the line before it and the word with a space after it, each
    measured whole, are narrower than the lane), in the participants' type, the larger and bolder; a frame's label
    beside the frame's own (`FRAME`).

    Returns:
        The lane, in ems.
    """
    s = brand.style("diagram", mode, medium)
    said = [
        (element.get("class", ""), " ".join("".join(element.itertext()).split()))
        for element in root.iter(f"{{{SVG}}}text")
    ]
    texts = [(kind, text) for kind, text in said if text]
    units = {(word, _beside(kind, s.node_gap)) for kind, text in texts for word in text.split()}
    lines = [(*text.rpartition(" ")[::2], _beside(kind, s.node_gap)) for kind, text in texts]
    family = brand.font("body").family
    asked = sorted({f"{unit} " for unit, _ in units} | {before for before, _, _ in lines if before})
    widths = engine.measure([(text, family, s.size, s.weight) for text in asked], brand.font_files)
    measured = {text: width / s.size for text, (width, _) in zip(asked, widths, strict=True)} | {"": 0.0}
    widest = max((measured[f"{unit} "] + extra for unit, extra in units), default=0.0)
    lane = max(
        (min(measured[before] + measured[f"{last} "], s.node_width) + extra for before, last, extra in lines),
        default=0.0,
    )
    if place is not None:
        count = len(_nodes(root, "sequence"))
        lane = min(lane, (place[0] / s.size - 2 * s.margin + s.node_gap) / count - s.node_gap - 2 * s.label_gap)
    return max(lane, widest) + 2 * s.label_gap


def _beside(kind: str, gap: float) -> float:
    """What a sequence's text of class `kind` must clear beside it in its lane, in ems: a frame's label, the frame's
    tag less the `gap` between two lanes, which the frame spans.

    Returns:
        The width, in ems.
    """
    return FRAME / EM - gap if "loopText" in kind.split() else 0.0


KEPT = re.compile(
    r"^(?P<head>[ \t]*(?:(?:create[ \t]+)?(?:participant|actor)[ \t]+\S+[ \t]+as[ \t]+"
    r"|note[ \t]+(?:left[ \t]+of|right[ \t]+of|over)[ \t]+[^:\n]+:[ \t]*))"
    r"(?![ \t]*:?(?:no)?wrap:)(?=[^\n]*<br\s*/?>)",
    re.IGNORECASE | re.MULTILINE,
)
"""A sequence's participant name or note the source breaks itself (`<br/>`), up to its text, which does not say how it
wraps: Mermaid 12.4.1 keeps such a label's lines but sets it in a box as wide as a lane, so tabard marks it `nowrap:`
(Mermaid's own), which sizes its box to its lines."""
FRAME = 50
"""How much narrower than the lanes it spans a sequence frame's label wraps, in Mermaid's units: the tag that names
the frame (`loop`, `alt`), Mermaid 12.4.1's `labelBoxWidth` (its default)."""


def _drawn(
    source: str,
    brand: Brand | None,
    mode: str,
    medium: str,
    place: tuple[float, float | None] | None,
    packs: Mapping[str, Mapping[str, Any]],
    unit: float = EM,
    lane: float | None = None,
) -> tuple[ElementTree.Element, engine.Mermaid]:
    """`source` drawn by Mermaid (`config`, a sequence's lanes `lane` units wide) as a still drawing (`still`) without
    the titles a browser would show over tabard's own tooltips, a C4 element's text in the brand's (Mermaid 12 sets it
    white in code, important: no style sheet reaches it).

    Returns:
        Its root, and what Mermaid drew (its kind, smallest type size, words and marks, in Mermaid's units).
    """
    selector = ", ".join(dict.fromkeys(selected for selected, _, _ in NODES.values()))
    width_pt, height_pt = (None, None) if place is None else place
    drawn = engine.render_mermaid(
        source,
        config(source, brand, mode, medium, width_pt, height_pt, unit, lane),
        None if brand is None else brand.font_files,
        packs,
        selector,
    )
    root = ElementTree.fromstring(drawn.svg)  # noqa: S314  (expat fetches nothing; Mermaid's own output)
    still(root, ("#", "data:"))
    for parent in list(root.iter()):
        for child in [child for child in parent if child.tag in (f"{{{SVG}}}title", f"{{{SVG}}}desc")]:
            parent.remove(child)
    if brand is not None and drawn.kind == "c4":
        ink = brand.style("diagram", mode, medium).text
        for element in root.iter():
            if element.tag in WORDS and "style" in element.attrib:
                element.set("style", re.sub(r"\b(color|fill):#FFFFFF\b", rf"\1:{ink}", element.attrib["style"]))
    return root, drawn


def _nodes(root: ElementTree.Element, kind: str) -> dict[str, ElementTree.Element]:
    """The nodes of a drawing of `kind` (`NODES`), by Mermaid id, in drawing order: the elements the selector marked
    with their box whose id reads as one.

    Returns:
        The nodes; none for a kind `NODES` does not name.
    """
    if kind not in NODES:
        return {}
    _, where, pattern = NODES[kind]
    tag = "rect" if kind == "gantt" else "g"
    prefix = "" if where == "data-id" else f"{engine.MERMAID_ID}-"
    found: dict[str, ElementTree.Element] = {}
    for element in root.iter(f"{{{SVG}}}{tag}"):
        if element.get("data-box") is None:
            continue
        if where == "label":
            name = _label(element, root)
        else:
            read = re.fullmatch(re.escape(prefix) + pattern, element.get(where) or "")
            if read is None:
                continue
            name = read["id"]
        found.setdefault(name, element)
    return found


def _label(element: ElementTree.Element, root: ElementTree.Element) -> str:
    """A node's label: its first text, each of its lines (`tspan`) a word apart; a gantt task's, the text `<id>-text`.

    Returns:
        The label, its white space single spaces.
    """
    text = next(element.iter(f"{{{SVG}}}text"), None)
    if text is None:
        named = f"{element.get('id')}-text"
        text = next((each for each in root.iter(f"{{{SVG}}}text") if each.get("id") == named), None)
    if text is None:
        return ""
    lines = [" ".join("".join(line.itertext()).split()) for line in text] or [text.text or ""]
    return " ".join(" ".join(lines).split())


def _ends(ends: str, nodes: Mapping[str, str]) -> tuple[str, str] | None:
    """A link's two nodes from `<from>_<to>` (either may hold `_`): the one split into two known nodes.

    Returns:
        The two, or None when no split names two nodes.
    """
    for at in range(len(ends)):
        if ends[at] == "_" and ends[:at] in nodes and ends[at + 1 :] in nodes:
            return ends[:at], ends[at + 1 :]
    return None
