"""Diagrams as graphs: nodes, the boxes that group them and the links between them, laid out automatically and drawn
in the brand as vector SVG with real text.

    g = Diagram("How a library book comes back", flow="right")
    drop = g.add("Return box", icon="inbox")
    with g.box("Back room"):
        sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode", highlight=True)
    g.link(drop, sort, "scan")
    g.save("returns.svg")

A diagram says what is connected; the brand's `[diagram]` style says how it looks, and ELK (through `engine`) where
everything goes. Each call checks its arguments, so a mistake fails there.

Dependency direction: the describe layer, above `blocks` (a diagram is drawn as a `Drawing`). It imports `blocks`,
`drawing`, `brand`, `engine` (measuring text, laying the graph out), `webfonts` (a saved SVG's fonts), `errors` and
`problems`.
"""

import contextlib
import copy
import functools
import gzip
import itertools
import json
import math
import re
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, cast
from xml.sax.saxutils import escape, quoteattr

from . import engine, mermaid, webfonts
from .blocks import words
from .brand import Brand, DiagramStyle, MotionStyle, variant, view_box
from .drawing import SVG, DataTable, Drawing, as_csv, fallbacks, prefixed, still
from .errors import InvalidError, unknown
from .problems import (
    BELOW_MINIMUM,
    LABEL_ON_LABEL,
    LABEL_ON_NODE,
    TEXT_ON_EDGE,
    TEXT_ON_TEXT,
    UNCOVERED,
    Problem,
    Problems,
    meeting,
    shared,
    too_small,
    within,
)

__all__ = ["Diagram", "Node"]

Flow = Literal["right", "down"]
FLOWS: Mapping[str, str] = MappingProxyType({"right": "RIGHT", "down": "DOWN"})
"""Each flow and the ELK direction it lays the layers out in."""
SAVE_SUFFIXES = (".svg", ".gif")
"""What `Diagram.save` writes: the whole diagram, or its scenes as a GIF; a diagram reaches PDF and PNG through a
document."""
ICONS = Path(__file__).parent / "vendor" / "lucide" / "icon-nodes.json.gz"
"""Every Lucide icon by name, as its SVG elements (vendor/lucide/NOTICE)."""
LUCIDE_GRID = 24
"""Lucide draws every icon on a 24 by 24 grid (lucide.dev, icon design guide)."""
LUCIDE_STROKE = 2
"""... with strokes 2 units wide, round caps and joins (the same guide)."""
_Side = tuple[float, float, float, float, float]
"""A node's rectangle (left, top, right, bottom) and the radius of its corners, where a link may end."""
LIVE = Path(__file__).parent / "js" / "diagram-live.js"
"""The script an HTML page runs to bring diagrams to life: zoom and pan, tooltips, opening a node's level."""
OPENS = "plus"
"""The Lucide icon on the badge an HTML page shows on a node that opens a level (`inside`)."""
TOOLBAR = (("in", "zoom-in"), ("out", "zoom-out"), ("fit", "scan"), ("export", "download"))
"""The buttons of the toolbar an HTML page shows under a diagram, left to right, each with its Lucide icon: zoom in,
zoom out, fit, download (the level shown as SVG or PNG, the diagram's table as CSV). A row: a new button is a new
entry."""
PLAYER = (("play", "play"), ("stop", "square"), ("previous", "step-back"), ("next", "step-forward"))
"""The buttons of the player an HTML page shows at the toolbar's left for a diagram told in scenes, left to right, each
with its Lucide icon: play (and pause: one button, `PAUSE` while playing), stop (back to scene 1), the previous scene,
the next scene; the counter ("3 / 7") after them."""
PAUSE = "pause"
"""The Lucide icon the play button shows while the scenes play."""
TRACED = frozenset(f"{{{SVG}}}{name}" for name in ("rect", "path", "line", "polyline", "polygon", "circle", "ellipse"))
"""The elements a halo of a part not tabard's own (Mermaid's) outlines: its shapes (SVG 2); never its text, which keeps
the ground it is read on."""
TRACED_OFF = frozenset(("id", "class", "style", "filter", "marker-start", "marker-mid", "marker-end"))
"""What a halo's copy of a part leaves out: what names it, styles it or draws more on it."""
GIF_PPI = 144.0
"""How many pixels a GIF of a diagram's scenes has to an inch of the diagram: sharp on a high-density screen, as PNG
pages are, and small enough to post anywhere (seven scenes of a diagram of eight nodes: 56 KB)."""
WHOLE_HOLD = 2
"""How many times as long as a scene a GIF holds its first frame, the whole diagram: the summary a mail program that
plays nothing shows, read before the scenes and again after them."""
EASING_STEPS = 32
"""How many times a GIF's frame halves a Bézier easing's parameter to find how far a motion has come: to 2^-32 of
the way, far past a pixel."""
EXPORT_SCALE = 2
"""How many pixels of a downloaded PNG make one CSS pixel of the level at its drawn size: sharp on a high-density
screen, as Office's fallback pictures are."""
ZOOM = 4
"""How far a reader may zoom into a level in HTML: to this many times its fitted view, or its natural size when that
is larger. Never out past the fitted view, which shows the whole level."""
ZOOM_STEP = 1.25
"""How much one press of a zoom button, or of + or -, zooms in or out."""
HINT = 1500
"""How long the hint that says how to zoom shows over a page's drawing, in milliseconds: read at a glance, then gone."""
SEPARATOR = " \u203a "
"""What stands between two titles of a level's path (a single right angle quotation mark)."""
PACKED = MappingProxyType({"elk.hierarchyHandling": "SEPARATE_CHILDREN", "elk.algorithm": "rectpacking"})
"""How ELK lays out a box, or a level, that no link reaches into: on its own, its nodes and boxes in rows in the order
added (ELK's rectpacking), where layers would stand every unlinked node in one line."""
FITTED = MappingProxyType(
    {"elk.rectpacking.widthApproximation.strategy": "TARGET_WIDTH", "elk.rectpacking.packing.strategy": "SIMPLE"}
)
"""What `PACKED` adds to wrap its rows at a given width (`elk.rectpacking.widthApproximation.targetWidth`): each row
filled before the next starts, as its compaction would stack nodes within a row out of the order added."""


@functools.cache
def _icons() -> Mapping[str, list[tuple[str, dict[str, str]]]]:
    """The Lucide icons, read once."""
    icons: dict[str, list[tuple[str, dict[str, str]]]] = json.loads(gzip.decompress(ICONS.read_bytes()))
    return MappingProxyType(icons)


@dataclass(frozen=True, eq=False)
class Node:
    """A node of a diagram, made by `Diagram.add`; pass it to `Diagram.link`. Two nodes are the same only if they are
    one object, so two nodes may share a label."""

    label: str
    detail: str | None
    icon: str | None
    highlight: bool
    tooltip: str | None
    """What an HTML page shows when a reader points at the node or focuses it."""
    inside: "Diagram | None"
    """The diagram an HTML page opens in the node's place when a reader clicks it."""


@dataclass(frozen=True)
class _Box:
    """A box grouping nodes and boxes; the diagram itself is the box without a label."""

    label: str | None
    items: "list[Node | _Box]" = field(default_factory=list)


@dataclass(frozen=True)
class _Link:
    source: Node
    target: Node
    label: str | None
    dashed: bool
    highlight: bool
    arrow: bool
    tooltip: str | None
    scene: int
    """The scene it comes in: the latest of the one that adds it and those of its ends (0: no scene's, in every one)."""


class Diagram:
    """A diagram: nodes, boxes that group them, and links, laid out automatically in the brand.

    `title` says what the diagram shows: it is the SVG's accessible name and names the diagram in a problem (a
    document's caption is what readers see). `flow` is the way the links run: `"right"` or `"down"`; without one,
    it runs right, or down in a place where only that keeps its text at the brand's minimum size or above. `note`, in
    HTML only, is a few words on what this diagram shows, under it while it is the level shown (the figure's caption
    is the note for the whole figure, in every output); a line break starts a new line.

    >>> g = Diagram("How a library book comes back", flow="right")
    >>> drop = g.add("Return box", icon="inbox")
    >>> with g.box("Back room"):
    ...     sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode", highlight=True)
    >>> g.link(drop, sort, "scan")

    Raises:
        InvalidError: `flow` is not right or down, or `title` or `note` is blank.
    """

    title: str | None
    """What the diagram shows: its SVG's accessible name; None when it has none."""
    flow: Flow | None
    """The way its links run: right or down; None when each place chooses."""
    note: str | None
    """A few words on what the diagram shows, under it in HTML while it is the level shown; None when it has none."""

    def __init__(self, title: str | None = None, *, flow: Flow | None = None, note: str | None = None) -> None:
        """Start an empty diagram; see the class."""
        if flow is not None and flow not in FLOWS:
            raise InvalidError(unknown("flow", flow, FLOWS))
        self.title = None if title is None else words("title", title)
        self.flow = flow
        self.note = None if note is None else words("note", note)
        self._root = _Box(None)
        self._open = [self._root]
        self._ids: dict[int, str] = {}
        self._links: list[_Link] = []
        self._mermaid: str | None = None  # the source of a diagram Mermaid draws (`from_mermaid`)
        self._told = mermaid.Scenes((), (), {})  # how its source is cut into scenes (`from_mermaid`)
        self._scenes: list[str] = []  # each scene's note, in the order told
        self._scene = 0  # the scene whose block is open: its number from 1, or 0
        self._comes: dict[int, int] = {}  # each node's scene, by the node (0: no scene's)

    def add(
        self,
        label: str,
        *,
        detail: str | None = None,
        icon: str | None = None,
        highlight: bool = False,
        tooltip: str | None = None,
        inside: "Diagram | None" = None,
    ) -> Node:
        """Add a node and return it, to link it: `sort = g.add("Sorting", detail="by shelf mark", icon="scan-barcode")`.

        `label` names it; `detail` is a smaller line under it; `icon` is a Lucide icon name (lucide.dev/icons, such as
        `user`, `server`, `database`, `credit-card`) or the name of an icon of the brand kit's `[icons]`, which wins
        where both have the name; `highlight` draws it in the brand's highlight colour. A line break in `label` or
        `detail` starts a new line. Inside `with g.box(...)`, the node goes in that box. The icon is checked when the
        diagram is drawn (`save`, or a document's): only then is the brand known.

        In HTML only: `tooltip` is text shown when a reader points at the node or focuses it; `inside` is a diagram
        of what the node holds, opened in its place when a reader clicks it (levels nest). Every other output shows
        the diagram as it is, without either.

        Returns:
            The node, to pass to `link`.

        Raises:
            TypeError: `inside` is not a `Diagram`.
            InvalidError: `label`, `detail`, `tooltip` or `icon` is blank, or `inside` is this diagram or holds it; the
                diagram is Mermaid's (`from_mermaid`).
        """
        self._own()
        if inside is not None:
            if not isinstance(inside, Diagram):
                raise TypeError(f"inside must be a Diagram, not {type(inside).__name__}: {inside!r}")
            if inside is self or self in inside._within():  # noqa: SLF001  (another Diagram)
                raise InvalidError(
                    f"inside: {self._where()} would open inside itself; give it a diagram it does not open"
                )
        node = Node(
            words("label", label),
            None if detail is None else words("detail", detail),
            None if icon is None else words("icon", icon),
            highlight,
            None if tooltip is None else words("tooltip", tooltip),
            inside,
        )
        self._ids[id(node)] = f"n{len(self._ids)}"
        self._comes[id(node)] = self._scene
        self._open[-1].items.append(node)
        return node

    @contextlib.contextmanager
    def box(self, label: str) -> Generator[None]:  # noqa: V105  (public API)
        """Group the nodes added inside the `with` block in a box titled `label`; boxes nest.

        >>> g = Diagram("Where books wait")
        >>> with g.box("Main branch"), g.box("Back room"):
        ...     cart = g.add("Returns cart")

        Raises:
            InvalidError: `label` is blank, or the box holds no node when the block ends; the diagram is Mermaid's.
        """
        self._own()
        box = _Box(words("label", label))
        self._open[-1].items.append(box)
        self._open.append(box)
        try:
            yield
        finally:
            self._open.pop()
        if not box.items:
            raise InvalidError(f"box {label!r} holds no nodes; add them inside its with block")

    @contextlib.contextmanager
    def scene(self, note: str) -> Generator[None]:  # noqa: V105  (public API)
        """Tell the diagram in steps: what the `with` block adds comes in at this scene, after those before it, and
        stays; `note` says what happens in it. Scenes follow each other in the order written; what no scene adds is in
        every scene. A link shows once both its ends do, a box with its first node. A box and a scene nest either way.

        >>> g = Diagram("How a library book comes back")
        >>> drop = g.add("Return box", icon="inbox")
        >>> with g.scene("Each book is scanned and sorted"):
        ...     sort = g.add("Sorting", icon="scan-barcode")
        ...     g.link(drop, sort, "scan")

        In HTML a level with scenes opens at its first, and plays them when the reader presses play, the note under the
        drawing, what each scene brings marked with a halo; `save("x.gif")` writes them as an animated GIF. Every other
        output (PDF, PNG, SVG, Office) shows the whole diagram, as without scenes. Each level has scenes of its own.

        Raises:
            InvalidError: `note` is blank, the block is inside another scene's or adds nothing; the diagram is
                Mermaid's (its source tells its scenes: `%% scene: <note>`).
        """
        self._own()
        note = words("note", note)
        if self._scene:
            raise InvalidError(f"scene {note!r} is inside scene {self._scenes[self._scene - 1]!r}; end that one first")
        self._scenes.append(note)
        self._scene = len(self._scenes)
        before = (len(self._ids), len(self._links))
        try:
            yield
        finally:
            self._scene = 0
        if (len(self._ids), len(self._links)) == before:
            raise InvalidError(f"scene {note!r} adds nothing; add a node or a link inside its with block")

    def link(  # noqa: V105  (public API)
        self,
        source: Node,
        target: Node,
        label: str | None = None,
        *,
        dashed: bool = False,
        highlight: bool = False,
        arrow: bool = True,
        tooltip: str | None = None,
    ) -> None:
        """Link two nodes of this diagram: `g.link(shopper, api, "HTTPS")`.

        `label` is written along the link. `dashed` draws it dashed (something optional or asynchronous);
        `highlight` draws it in the brand's highlight colour (the main path); `arrow=False` leaves the arrowhead off
        (a link with no direction); `tooltip`, in HTML only, is text shown when a reader points at it.

        Raises:
            TypeError: `source` or `target` is not a node made by `add`.
            InvalidError: a node belongs to another diagram, or `label` or `tooltip` is blank; the diagram is Mermaid's.
        """
        self._own()
        for name, node in (("source", source), ("target", target)):
            if not isinstance(node, Node):
                raise TypeError(f"link {name} must be a node made by add(...), not {type(node).__name__}: {node!r}")
            if id(node) not in self._ids:
                raise InvalidError(f"link {name} {node.label!r} belongs to another diagram; add it to this one")
        self._links.append(
            _Link(
                source,
                target,
                None if label is None else words("label", label),
                dashed,
                highlight,
                arrow,
                None if tooltip is None else words("tooltip", tooltip),
                max(self._scene, self._comes[id(source)], self._comes[id(target)]),
            )
        )

    def draw(  # noqa: V105  (the protocol)
        self, brand: Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> Drawing:
        """The diagram drawn `width_pt` points wide and at most `height_pt` tall (without it, as tall as it needs) in
        `brand`'s `mode` (light, dark) with the type sizes of `medium` (page, slide). Laid out at its natural size;
        when that is wider or taller, scaled down to fit (a Mermaid diagram on a slide with a height is scaled up or
        down to fill it, keeping its shape), and when its text then falls below the brand's minimum size,
        still drawn, with one problem saying so. Without a `flow`, it runs right, or down where only that keeps its
        text at the minimum or above (where neither does, the way that keeps it larger).

        Returns:
            The SVG and its problems.

        Raises:
            InvalidError: the diagram has no nodes, or too many to lay out in the memory V8 may use; `mode` or
                `medium` is not one of those, or the brand has no such mode.
        """
        return self._drawing(brand, mode, medium, (width_pt, height_pt), fonts=False)

    def save(  # noqa: V105  (public API)
        self, path: str | Path, *, mode: str = "light", medium: str = "page", brand: Brand | Path | str | None = None
    ) -> Problems:
        """Write the diagram at its natural size as a standalone SVG file, its fonts inside: `g.save("flow.svg")`; or
        its scenes as an animated GIF: `g.save("flow.gif")`.

        The SVG is the whole diagram, as a page prints it. The GIF shows the top level's scenes (`scene`): the whole
        diagram first, then each scene with its note under it and what it brings marked, each held `[motion] scene`
        milliseconds (the whole twice as long), looping; on the diagram's ground, at `GIF_PPI`. A diagram without scenes
        is a GIF of one frame. The same diagram saves the same bytes.

        `mode` is light or dark, `medium` page or slide (the type sizes); `brand` is a `Brand`, a kit folder or a
        kit's name, and without one the brand `Brand.load()` finds.

        Returns:
            Its problems: none at its natural size.

        Raises:
            InvalidError: the suffix is not .svg or .gif (a diagram reaches PDF and PNG through a document), or as
                `draw`.
            BrandError: the brand does not load.
        """
        file = Path(path)
        if file.suffix.lower() not in SAVE_SUFFIXES:
            raise InvalidError(unknown("suffix", file.suffix, SAVE_SUFFIXES))
        kit = Brand.load(brand)
        if file.suffix.lower() == ".gif":
            drawing = self._drawing(kit, mode, medium, None, fonts=False)
            style = kit.style("diagram", mode, medium)
            ground = kit.color("background", mode) if style.background is None else style.background
            frames = _frames(drawing.svg, len(self._scenes), ground, style, kit.style("motion"))
            shown, delays = [svg for svg, _ in frames], [held for _, held in frames]
            file.write_bytes(engine.gif(shown, delays, kit.font_files, GIF_PPI))
            return Problems(drawing.problems)
        drawing = self._drawing(kit, mode, medium, None, fonts=True)
        file.write_text(
            webfonts.fallbacks(drawing.svg, kit), encoding="utf-8", newline="\n"
        )  # the same bytes on every system
        return Problems(drawing.problems)

    @classmethod  # noqa: V105  (public API: vulture names the decorator's line)
    def from_mermaid(
        cls,
        source: str,
        *,
        title: str | None = None,
        note: str | None = None,
        inside: "Mapping[str, Diagram] | None" = None,
        tooltips: Mapping[str, str] | None = None,
    ) -> "Diagram":
        """A diagram of any kind Mermaid draws (flowchart, sequence, state, class, ER, gantt, mindmap, architecture, pie
        and the rest), drawn by Mermaid itself in the brand, in every output a diagram reaches. Experimental: Mermaid
        12 runs on a DOM of tabard's own until Mermaid 13, which needs none. Needs the extra `mermaid`.

        >>> flow = Diagram.from_mermaid("flowchart LR\\n  web[Web app] --> db[(Orders DB)]")

        `inside` and `tooltips` give nodes, by their Mermaid id, what `add` gives a node: the diagram it opens in HTML
        (a Mermaid one or tabard's own), the text shown by it in HTML: `from_mermaid(source, inside={"api": api},
        tooltips={"db": "Nightly backup"})`. Nodes are found in a flowchart, a sequence (its participants), a state
        diagram, a class diagram, an ER diagram, a gantt (its tasks), a mindmap (by label) and an architecture diagram
        (its services). `title` and `note` are as for `Diagram`. A node's icon is Mermaid's own syntax, from Lucide or
        the kit's `[icons]`: `db@{ icon: "lucide:database", form: "square", label: "Orders" }`, `service
        api(kit:hub)[API]`. The brand draws the diagram: a source's theme, `classDef` colours and config cannot
        restyle or loosen it, and a `click` runs nothing.

        Returns:
            The diagram, to `save` or put in a document; `add`, `box` and `link` refuse it (change its source).

        Raises:
            InvalidError: Mermaid cannot draw the source (its message names the line); a key of `inside` or
                `tooltips` is no node of it, or a value `add` refuses.
            ExtraError: Mermaid is not installed (the extra `mermaid`).
        """
        found = mermaid.read(source)
        told = mermaid.scenes(source, found.kind)
        opens, notes = inside or {}, tooltips or {}
        for argument, by_node in (("inside", opens), ("tooltips", notes)):
            for name in by_node:
                if name not in found.nodes:
                    raise InvalidError(f"{argument}: {unknown('node', name, found.nodes)}")
        diagram = cls(title, note=note)
        made: dict[str, Node] = {}
        for name, label in found.nodes.items():
            made[name] = diagram.add(label or name, tooltip=notes.get(name), inside=opens.get(name))
            diagram._ids[id(made[name])] = name  # its Mermaid id: what the drawing marks it by
            diagram._comes[id(made[name])] = told.firsts.get(name, 0)  # a sequence's participants: every scene's
        for start, end, text in found.links:
            diagram.link(made[start], made[end], text)
        diagram._mermaid = source
        diagram._scenes = list(told.notes)
        diagram._told = told
        return diagram

    def __repr__(self) -> str:
        """The diagram's title and how much it holds."""
        return f"Diagram({self.title!r}, flow={self.flow!r}: {len(self._ids)} nodes, {len(self._links)} links)"

    # --- laying out and drawing ---------------------------------------------------------------------------------------

    def _drawing(
        self, brand: Brand, mode: str, medium: str, slot: tuple[float, float | None] | None, *, fonts: bool
    ) -> Drawing:
        """The diagram drawn for `slot` (a width and at most a height, in points), or at its natural size without;
        with each level its nodes open (`inside`) drawn for the same slot and hidden, for an HTML page to show, and the
        nodes of every level as a table; with `fonts`, the font files its text is set in inside it (`webfonts`).

        Returns:
            The drawing.
        """
        levels: list[_Level] = []
        rows: list[tuple[str, ...]] = []
        first = _Crumb(self.title or "Diagram", None, self._where())
        self._level(brand, mode, medium, slot, (first,), levels, rows)
        top = levels[0]
        style = brand.style("diagram", mode, medium)
        if len(levels) > 1:  # the top level's breadcrumb: where the reader is, the way back from every other level
            top.crumbs = _Crumbs((first,), brand, style)
        # the frame's bands an HTML page shows around the drawing, each with its height in points
        bands = [_breadcrumb([level.crumbs for level in levels if level.crumbs is not None])] if len(levels) > 1 else []
        told = any(level.scenes for level in levels)
        toolbar, tall = _toolbar(style)
        if told:  # the player at the band's left: the view's buttons beside it, or under it where the row has no room
            player, lines = _player([len(level.scenes) for level in levels], brand, style, top.width)
            toolbar, tall = toolbar + player, tall * lines
        bands.append((toolbar, tall))
        if any(level.note is not None or level.scenes for level in levels):
            bands.append(_notes([(level.note, level.scenes) for level in levels], brand, style, top.width))
        motion = brand.style("motion")
        look = {  # for js/diagram-live.js: lengths in the drawing's units (points)
            "background": style.tooltip,
            "color": style.text,
            "border": style.node_border,
            "font": top.plan.family,
            "generic": webfonts.generic(brand, top.plan.family),  # where the font is missing
            "size": style.detail_size,
            "padding": style.label_gap * style.size,
            "radius": style.radius * style.size,
            "rule": style.line * style.size,
            "duration": motion.duration,
            "easing": list(motion.easing),
            "zoom": ZOOM,
            "step": ZOOM_STEP,
            "readable": brand.size("minimum", medium) / brand.size("body", medium),
            "width": top.width,  # the drawing's width in points: its bands' lengths are in these
            "ground": brand.color("background", mode) if style.background is None else style.background,  # a download's
            "liveGround": style.live_ground if style.background is None else None,  # a page's band, on screen
            "liveEdge": style.live_edge,
            "hint": HINT,
            "export": EXPORT_SCALE,
        }
        if told:  # what the player needs: how long a scene shows and what it brings moves in, its icons on and off
            look |= {
                "scene": motion.scene,
                "enter": style.enter,
                "draw": style.draw,
                "drawEasing": list(style.draw_easing),
                "control": style.control,
                "controlOff": style.control_off,
            }
        look |= {"focus": style.focus, "focusGround": style.focus_ground}  # the keyboard's focus, in every diagram
        left, y, view_width, view_height = top.view
        frame = ""
        if slot is not None and slot[1] is not None:
            # the place a live page whose places are fixed (a slideshow) gives it: room for the bands it cuts from the
            # drawing over its tallest level, at most the place; every other output shows the top level alone
            tallest = max(level.plan.height * level.scale for level in levels)
            frame = f' data-frame="{_n(min(slot[1], tallest + sum(tall for _, tall in bands)))}"'
        named = f' role="img" aria-label={quoteattr(self.title)}' if self.title is not None else ""
        columns = ("Level", "Scene", "Box", "Node", "Note", "Links to")
        shown = [  # a column no row fills is left out, and the level where there is one
            index
            for index, name in enumerate(columns)
            if name in ("Node", "Links to")
            or (any(row[index] for row in rows) and (name != "Level" or len(levels) > 1))
        ]
        data = DataTable(
            self.title,
            tuple(columns[index] for index in shown),
            tuple(tuple(row[index] for index in shown) for row in rows),
        )
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(top.width)}pt" '
            f'height="{_n(view_height * top.scale)}pt" viewBox="{_n(left)} {_n(y)} {_n(view_width)} {_n(view_height)}"'
            f'{named}{frame} data-live="diagram" data-look={quoteattr(json.dumps(look, separators=(",", ":")))} '
            f"data-table={quoteattr(as_csv(data.columns, data.rows))}>"  # its table as CSV: the toolbar downloads it
        ]
        if self.title is not None:
            parts.append(f"<title>{escape(self.title)}</title>")
        drawn = [level.svg(index) for index, level in enumerate(levels)] + [band for band, _ in bands]
        if fonts:  # the files of the families and weights its text is set in, cut down to its characters
            markup = "".join(parts + drawn)
            families = {level.plan.family for level in levels}
            faces = webfonts.font_faces(brand, markup, families, webfonts.drawn_faces(markup))
            parts.append(f"<defs><style>{''.join(faces)}</style></defs>")
        parts += [*drawn, "</svg>"]
        problems = tuple(problem for level in levels for problem in level.problems)
        return Drawing("".join(parts), problems, (LIVE.read_text(encoding="utf-8"),), data)

    def _level(
        self,
        brand: Brand,
        mode: str,
        medium: str,
        slot: tuple[float, float | None] | None,
        path: "tuple[_Crumb, ...]",
        levels: "list[_Level]",
        rows: list[tuple[str, ...]],
    ) -> int:
        """Lay this diagram out as a level of a drawing, `path` the way to it (the diagram on top, then each node that
        opens the next level), then each level its nodes open, after it in `levels`; its nodes go into `rows`. Without
        a flow of its own, a level chooses its way as a diagram on its own does (`draw`).

        Returns:
            The level's place in `levels`.

        Raises:
            InvalidError: the diagram has no nodes, or a node's icon is neither Lucide's nor the brand's.
        """
        where = path[-1].where
        if not self._ids and self._mermaid is None:
            raise InvalidError(f"{where} has no nodes; add one with add(...)")
        known = {*_icons(), *brand.icons}
        for node in self._nodes():
            if node.icon is not None and node.icon not in known:
                label = " ".join(node.label.split())
                raise InvalidError(f"{where}, node {label!r}: {unknown('icon', node.icon, known)}")
        for pack, name in mermaid.icons(self._mermaid or ""):
            names = _icons() if pack == "lucide" else brand.icons
            if name not in names:
                raise InvalidError(f"{where}: {unknown(f'{pack} icon', name, names)}")
        style = brand.style("diagram", mode, medium)
        flows = (self.flow,) if self.flow is not None else ("right",) if slot is None else tuple(FLOWS)
        # each way: a flow, and the width its rows wrap at when nothing is linked (then flows lay it out alike): ELK's
        # own first, then the place's
        ways: list[tuple[str, float | None]] = [(way, None) for way in flows]
        if not self._links and slot is not None:
            ways = [(flows[0], None), (flows[0], slot[0])]
        ground = brand.color("background", mode) if style.background is None else style.background
        plans: list[_Plan | _Mermaid] = (
            [_Plan(self._root, self._links, self._ids, way, brand, style, ground, room) for way, room in ways]
            if self._mermaid is None
            else [_Mermaid(self._mermaid, self._told, self._ids, list(self._nodes()), brand, mode, medium, slot)]
        )
        crumbs = _Crumbs(path, brand, style) if len(path) > 1 else None
        row = 0.0 if crumbs is None else crumbs.height  # the room its breadcrumb takes, kept out of its place
        width, height = (plans[0].width, None) if slot is None else slot

        # a Mermaid drawing on a slide grows to fill its area (Mermaid draws at its own small size); else never larger
        grows = isinstance(plans[0], _Mermaid) and medium == "slide" and height is not None

        def scale(plan: "_Plan | _Mermaid") -> float:
            fits = min(width / plan.width, math.inf if height is None else height / (plan.height + row))
            return fits if grows else min(1.0, fits)

        minimum = brand.size("minimum", medium)
        legible = [plan for plan in plans if plan.smallest * scale(plan) >= minimum]
        plan = legible[0] if legible else max(plans, key=scale)  # right first; else the way that keeps it larger
        problems: tuple[Problem, ...] = ()
        if plan.smallest * scale(plan) < minimum:
            needs, has = f"{plan.width:.0f} pt", f"{width:.0f} pt"
            if height is not None:
                needs, has = f"{plan.width:.0f} by {plan.height + row:.0f} pt", f"{width:.0f} by {height:.0f} pt"
            problems = (
                Problem(
                    BELOW_MINIMUM,
                    where,
                    f"{too_small(plan.smallest * scale(plan), minimum)}; needs {needs}, has {has}",
                ),
            )
        texts = plan.texts() + ([] if crumbs is None else [line.text for line in crumbs.lines])
        texts += ([] if self.note is None else [self.note]) + self._scenes
        problems += tuple(
            Problem(UNCOVERED, where, f"{', '.join(map(repr, chars))} in {text!r}")
            for text, chars in zip(texts, engine.uncovered(texts, brand.font_files), strict=True)
            if chars
        )
        if isinstance(plan, _Mermaid):  # Mermaid's texts are not cut into runs by font (`by_font`)
            problems += tuple(fallbacks(((text, brand.font("body").family) for text in texts), brand, where))
        # judged at the brand's size: growing to fill a slide scales every part alike, so it parts or joins nothing
        problems += tuple(Problem(what, where, why) for what, why in plan.overlaps(min(1.0, scale(plan))))
        index = len(levels)
        comes = dict(self._comes)
        for box in self._boxes():  # a box shows with its first node
            comes[id(box)] = min(self._comes[id(node)] for node in _nodes_of(box))
        level = _Level(
            plan,
            scale(plan),
            width,
            crumbs,
            problems,
            {},
            note=self.note,
            title=path[-1].title,
            scenes=tuple(self._scenes),
            comes=comes,
        )
        levels.append(level)
        way = SEPARATOR.join(crumb.title for crumb in path)
        if self.note is not None:  # the level's note: a row with no node, before its nodes'
            rows.append((way, "", "", "", " ".join(self.note.split()), ""))
        # each scene: a row with no node, its number and its note, before the nodes'
        rows += [(way, str(number), "", "", " ".join(note.split()), "") for number, note in enumerate(self._scenes, 1)]
        rows += self._rows(way) or [(way, "", "", "; ".join(plan.texts()), "", "")]  # no node: what it says (a pie's)
        for node in plan.nodes:
            if node.inside is not None:
                label = " ".join(node.label.split())
                step = _Crumb(label, index, f"{where}{SEPARATOR}{label!r}")
                level.opens[id(node)] = node.inside._level(  # noqa: SLF001  (another Diagram)
                    brand, mode, medium, slot, (*path, step), levels, rows
                )
        return index

    def _rows(self, level: str) -> list[tuple[str, ...]]:
        """Each node of this diagram as a row of its table: `level`, the scene it comes in (none: every scene's), the
        boxes it is in, its label and detail, its tooltip, and the nodes its links lead to, each with the link's label
        and tooltip.

        Returns:
            The rows, in the order the nodes were added.
        """
        rows: list[tuple[str, ...]] = []

        def walk(box: _Box, boxes: tuple[str, ...]) -> None:
            for item in box.items:
                if isinstance(item, _Box):
                    walk(item, (*boxes, item.label or ""))
                    continue
                links = "; ".join(
                    " ".join(link.target.label.split())
                    + (f" ({link.label})" if link.label else "")
                    + (f": {link.tooltip}" if link.tooltip else "")
                    for link in self._links
                    if link.source is item
                )
                detail = "" if item.detail is None else f", {' '.join(item.detail.split())}"
                scene = str(self._comes[id(item)] or "")
                label = " ".join(item.label.split()) + detail
                rows.append((level, scene, SEPARATOR.join(boxes), label, item.tooltip or "", links))

        walk(self._root, ())
        return rows

    def _within(self) -> "list[Diagram]":
        """Every diagram this one's nodes open, and theirs, all the way down."""
        return [
            found
            for node in self._nodes()
            if node.inside is not None
            for found in (node.inside, *node.inside._within())  # noqa: SLF001  (another Diagram)
        ]

    def _nodes(self) -> Iterator[Node]:
        """Every node of this diagram, in the order added, whatever box it is in."""
        return _nodes_of(self._root)

    def _boxes(self) -> Iterator[_Box]:
        """Every box of this diagram, each before the boxes it holds."""

        def walk(box: _Box) -> Iterator[_Box]:
            for item in box.items:
                if isinstance(item, _Box):
                    yield item
                    yield from walk(item)

        return walk(self._root)

    def _where(self) -> str:
        return "diagram" if self.title is None else f"diagram {self.title!r}"

    def _own(self) -> None:
        """Refuse a change to a diagram Mermaid draws: its source says what it holds.

        Raises:
            InvalidError: the diagram is Mermaid's.
        """
        if self._mermaid is not None:
            raise InvalidError(f"{self._where()} is drawn by Mermaid (from_mermaid): change its source")


def _frames(svg: str, scenes: int, ground: str, style: DiagramStyle, motion: MotionStyle) -> list[tuple[str, int]]:
    """The frames of a GIF of the drawing `svg` (its top level told in `scenes` scenes), each an SVG document on
    `ground` and how long it is held, in milliseconds, as HTML plays it: the level whole with its note under it, held
    `WHOLE_HOLD` times `[motion] scene`; then each scene: what it brings comes in as its timing says (`_settle`), at
    `[diagram] frame-rate` frames a second, and once it is in, its links flow (if they do) and it is held for
    `[motion] scene` more. As tall as the drawing and its note band, as wide as the drawing.

    Returns:
        The frames, the whole first, each with its time.
    """
    root = ElementTree.fromstring(svg)  # noqa: S314  (our own drawing)
    [level] = [group for group in root.iter(f"{{{SVG}}}g") if group.get("data-level") == "0"]
    notes = [group for group in root if group.get("class") == "note"]
    wide, high = (float(root.attrib[side].removesuffix("pt")) for side in ("width", "height"))
    band = 0.0 if not notes else float(notes[0].attrib["data-size"].split()[1])
    tick = (
        1000 / style.frame_rate
    )  # ms a frame stands for; a GIF holds whole hundredths, so each is rounded on the clock
    dwell = round(motion.scene)

    def held(start: float, end: float) -> int:
        """The hundredths a frame from `start` to `end` milliseconds of its scene holds: rounded against the clock, so
        the frames of a scene add up to its time, and the average is the frame rate.

        Returns:
            The hundredths.
        """
        return round(end / 10) - round(start / 10)

    def frame(scene: int, at: float | None) -> str:
        drawn = _scene(level, scene, at, style, motion)
        note = ""
        for part in notes[0] if notes else ():
            if part.get("data-at") == "0" and part.get("data-scene", "0") == str(scene):
                shown = copy.deepcopy(part)
                shown.attrib.pop("display")
                note = f'<g transform="translate(0 {_n(high)})">{ElementTree.tostring(shown, encoding="unicode")}</g>'
        return (
            f'<svg xmlns="{SVG}" width="{_n(wide)}pt" height="{_n(high + band)}pt" '
            f'viewBox="0 0 {_n(wide)} {_n(high + band)}"><rect width="{_n(wide)}" height="{_n(high + band)}" '
            f'fill="{ground}"/><svg width="{_n(wide)}" height="{_n(high)}" viewBox="{root.attrib["viewBox"]}">'
            f"{ElementTree.tostring(drawn, encoding='unicode')}</svg>{note}</svg>"
        )

    frames = [(frame(0, None), 10 * held(0, dwell * WHOLE_HOLD))]
    for scene in range(1, scenes + 1):
        settle = _settle(level, scene)
        total = settle + dwell
        flows = any(halo.get("data-halo") == str(scene) and halo.get("data-flow") for halo in level.iter())
        at = 0.0
        while at < total:
            if at >= settle and not flows:  # nothing moves any more: one frame for the rest of the dwell
                frames.append((frame(scene, at), 10 * held(at, total)))
                break
            end = min(at + tick, total)
            if total - end < tick / 2:  # a sliver at the end is not a frame of its own: the last one takes it
                end = total
            if held(at, end):  # a frame the clock rounds to no hundredths has no time to show: it is dropped
                frames.append((frame(scene, at), 10 * held(at, end)))
            at = end
    return frames


def _settle(level: ElementTree.Element, scene: int) -> float:
    """When everything a scene brings is in, in milliseconds: the latest end of its parts' timing (`data-delay` plus
    `data-span`, as `_Told.timed` writes them).

    Returns:
        The milliseconds.
    """
    mine = str(scene)
    return max(
        (
            float(each.get("data-delay", "0")) + float(each.get("data-span", "0"))
            for each in level.iter()
            if (each.get("data-scenes") or "").split()[:1] == [mine]
        ),
        default=0.0,
    )


def _share(since: float, span: float) -> float:
    """How far a motion of `span` milliseconds has come `since` milliseconds after it began: 0 before, 1 once done.

    Returns:
        The share, 0 to 1.
    """
    if since < 0:
        return 0.0
    return 1.0 if since >= span else since / span


def _scene(
    level: ElementTree.Element, scene: int, at: float | None, style: DiagramStyle, motion: MotionStyle
) -> ElementTree.Element:
    """Level `level` as scene `scene` shows it `at` milliseconds after it begins (None: settled): the parts it does not
    show left out, its halos shown; each part it brings at its own start and pace (`data-delay`, `data-span`): a node
    or a box fading and growing in (at the pace of `[motion] easing`), its ring with it; a link drawn from its source
    (at `[diagram] draw-easing`), its head and its label fading in, and once drawn, its links' dashes flowing; scene 0,
    the level whole, without halos.

    Returns:
        A copy of the level, shown.
    """
    drawn = copy.deepcopy(level)
    drawn.attrib.pop("display", None)
    mine = str(scene)
    for parent in list(drawn.iter()):
        for child in list(parent):
            told, halo = child.get("data-scenes"), child.get("data-halo")
            if (scene and told is not None and mine not in told.split()) or (halo and halo != mine):
                parent.remove(child)
            elif halo:
                del child.attrib["display"]
    if at is None or not scene:
        return drawn
    parents = {child: parent for parent in drawn.iter() for child in parent}
    for part in [each for each in drawn.iter() if (each.get("data-scenes") or "").split()[:1] == [mine]]:
        since = at - float(part.get("data-delay", "0"))
        span = float(part.get("data-span", "0"))
        siblings = list(parents[part])
        index = siblings.index(part)
        before = siblings[index - 1] if index > 0 else None
        after = siblings[index + 1] if index + 1 < len(siblings) else None
        flowing = [each for each in part.iter() if each.get("data-flow")]
        if after is not None and after.get("data-flow"):  # a Mermaid link's overlay follows its line
            flowing.append(after)
        if not flowing:  # a node or a box: fading in and growing, its ring with it
            share = _eased(_share(since, span), motion.easing)
            part.set("opacity", f"{share:.3f}")
            _grown(part, share)
            if before is not None and before.get("data-halo") == mine:
                before.set("opacity", f"{share:.3f}")
            continue
        drawing = _eased(_share(since, span), style.draw_easing)  # a link: drawn from its source
        for shape in [*part.iter(), *(each for overlay in flowing for each in overlay.iter())]:
            if shape.tag in STROKES and drawing < 1:
                length = _length(shape)
                shape.set("stroke-dasharray", f"{length:.2f} {length:.2f}")
                shape.set("stroke-dashoffset", f"{length * (1 - drawing):.2f}")
            elif shape.tag not in STROKES and shape.tag in TRACED | {f"{{{SVG}}}text"}:  # a head, a label
                shape.set("opacity", f"{drawing:.3f}")
        if drawing < 1:
            continue
        for overlay in flowing:  # drawn: its dashes move on towards its target, from when it is drawn
            dash, gap, period = map(float, overlay.attrib["data-flow"].split())
            moved = (since - span) / period % 1 * (dash + gap)
            for shape in (each for each in overlay.iter() if each.tag in STROKES):
                shape.set("stroke-dasharray", f"{dash:.2f} {gap:.2f}")
                shape.set("stroke-dashoffset", f"{-moved:.2f}")
    return drawn


def _grown(part: ElementTree.Element, share: float) -> None:
    """`part` (a node, a box) grown from 96 % of its size to all of it, `share` of the way, about the middle of its
    outline (its first rectangle). Not where it has a transform of its own (a Mermaid node's): that would be replaced,
    so such a part only fades in (as in HTML, `js/diagram-live.js`).
    """
    outline = next(part.iter(f"{{{SVG}}}rect"), None)
    if outline is None or "transform" in part.attrib:
        return
    x, y, wide, high = (float(outline.get(name, "0")) for name in ("x", "y", "width", "height"))
    centre_x, centre_y, scale = x + wide / 2, y + high / 2, 0.96 + 0.04 * share
    part.set(
        "transform",
        f"translate({centre_x:.2f} {centre_y:.2f}) scale({scale:.4f}) translate({-centre_x:.2f} {-centre_y:.2f})",
    )


STROKES = frozenset(f"{{{SVG}}}{name}" for name in ("path", "line", "polyline"))
"""The shapes a link is drawn with: what draws itself on, and flows."""
PATH = re.compile(r"[MLHVCSQTAZmlhvcsqtaz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
"""A token of an SVG path's data: a command or a number (SVG 2, "The grammar for path data")."""
ARGUMENTS = MappingProxyType({"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0})
"""How many numbers each command of an SVG path takes (SVG 2, "Path data")."""


def _length(shape: ElementTree.Element) -> float:
    """How long the stroke of `shape` (a path, a line, a polyline) is, at least: a curve counted along its control
    points and an arc as a half circle on its chord (each never shorter than the curve), so a dash this long covers it.

    Returns:
        The length, in its units.
    """
    if shape.tag == f"{{{SVG}}}line":
        x1, y1, x2, y2 = (float(shape.get(name, "0")) for name in ("x1", "y1", "x2", "y2"))
        return math.dist((x1, y1), (x2, y2))
    if shape.tag == f"{{{SVG}}}polyline":
        numbers = [float(number) for number in PATH.findall(shape.get("points", "")) if not number.isalpha()]
        points = list(zip(numbers[::2], numbers[1::2], strict=False))
        return sum(itertools.starmap(math.dist, itertools.pairwise(points)))
    tokens = PATH.findall(shape.get("d", ""))
    total, here, start, command, index = 0.0, (0.0, 0.0), (0.0, 0.0), "M", 0
    while index < len(tokens):
        if tokens[index].isalpha():
            command, index = tokens[index], index + 1
        kind, relative = command.upper(), command.islower()
        if kind == "Z":
            total, here = total + math.dist(here, start), start
            continue
        values = [float(value) for value in tokens[index : index + ARGUMENTS[kind]]]
        index += ARGUMENTS[kind]
        base = here if relative else (0.0, 0.0)
        if kind == "H":
            points = [(values[0] + base[0], here[1])]
        elif kind == "V":
            points = [(here[0], values[0] + base[1])]
        elif kind == "A":
            points = [(values[5] + base[0], values[6] + base[1])]
        else:
            points = [(x + base[0], y + base[1]) for x, y in zip(values[::2], values[1::2], strict=True)]
        if kind == "M":
            here = start = points[0]
            command = "l" if relative else "L"  # more pairs after a move are lines
            continue
        for point in points:
            total += math.dist(here, point) * (math.pi / 2 if kind == "A" else 1)
            here = point
    return total


def _eased(share: float, easing: tuple[float, float, float, float]) -> float:
    """How far a motion of `[motion] easing` (a cubic Bézier curve's control points, as CSS `cubic-bezier()` takes
    them) has come when `share` of its time has passed, found by halving the curve's parameter (CSS Easing 1).

    Returns:
        The share of the way, 0 to 1.
    """
    x1, y1, x2, y2 = easing

    def curve(s: float, one: float, two: float) -> float:
        return 3 * (1 - s) ** 2 * s * one + 3 * (1 - s) * s**2 * two + s**3

    low, high = 0.0, 1.0
    for _ in range(EASING_STEPS):
        middle = (low + high) / 2
        low, high = (middle, high) if curve(middle, x1, x2) < share else (low, middle)
    return curve((low + high) / 2, y1, y2)


def _nodes_of(box: _Box) -> Iterator[Node]:
    """Every node `box` holds, in the order added, whatever box inside it holds it."""
    for item in box.items:
        if isinstance(item, _Box):
            yield from _nodes_of(item)
        else:
            yield item


@dataclass(frozen=True)
class _Crumb:
    """A step of the way to a level: the title shown for it, the level a reader goes back to by it (None: the diagram
    on top, the first step), and how a problem names the level it leads to."""

    title: str
    back: int | None
    where: str


class _Crumbs:
    """A level's breadcrumb: the way to it, each step but the last a button back to its level; drawn in points, in
    the band above the drawing an HTML page shows it in, never in the level itself."""

    def __init__(self, path: Sequence[_Crumb], brand: Brand, style: DiagramStyle) -> None:
        self.style = style
        self.family = brand.font("body").family
        self.path = path
        texts = [text for crumb in path for text in (crumb.title, SEPARATOR)][:-1]
        measured = engine.measure(
            [(text, self.family, style.box_size, style.weight) for text in texts], brand.font_files
        )
        self.lines = [
            _Line(text, style.box_size, style.weight, w, cap) for text, (w, cap) in zip(texts, measured, strict=True)
        ]
        em = style.size
        self.width = sum(line.width for line in self.lines) + 2 * style.margin * em
        self.cap = max(line.cap for line in self.lines)
        self.height = self.cap + style.margin * em  # a line of text, the margin below it

    def svg(self, baseline: float) -> str:
        """The breadcrumb, its text starting the diagram's margin in from the band's left, on `baseline`."""
        style = self.style
        x = style.margin * style.size
        parts = []
        for index, line in enumerate(self.lines):
            color = style.detail if index % 2 else style.text if index // 2 == len(self.path) - 1 else style.highlight
            text = (  # its spaces kept: a separator's are part of its measured width
                f'<text x="{_n(x)}" y="{_n(baseline)}" font-family={quoteattr(self.family)} '
                f'font-size="{_n(line.size)}" font-weight="{line.weight}" fill="{color}" xml:space="preserve">'
                f"{escape(line.text)}</text>"
            )
            if index % 2 or index // 2 == len(self.path) - 1:  # a separator, or where the reader is
                parts.append(text)
            else:  # a step back
                parts.append(
                    f'<g class="crumb" data-back="{self.path[index // 2 + 1].back}">'
                    f'<rect x="{_n(x)}" y="{_n(baseline - line.cap)}" width="{_n(line.width)}" '
                    f'height="{_n(line.cap)}" fill="none" pointer-events="all"/>{text}</g>'
                )
            x += line.width
        return "".join(parts)


def _breadcrumb(crumbs: Sequence[_Crumbs]) -> tuple[str, float]:
    """Each level's breadcrumb (`crumbs`, by level), hidden, for an HTML page to show the one of the level it shows in
    a band above the drawing; lengths in points, the band's room as `data-size` (width, height): as wide as the widest,
    its text's baseline a type size down (room for any letter's ascender: the band clips), the margin below it; the same
    for every level.

    Returns:
        Their SVG group.
    """
    style = crumbs[0].style
    baseline = max(line.size for each in crumbs for line in each.lines)
    tall = baseline + style.margin * style.size
    size = f"{_n(max(each.width for each in crumbs))} {_n(tall)}"
    steps = "".join(
        f'<g data-at="{index}" display="none">{each.svg(baseline)}</g>' for index, each in enumerate(crumbs)
    )
    return f'<g class="breadcrumb" display="none" data-size="{size}">{steps}</g>', tall


def _notes(
    notes: Sequence[tuple[str | None, Sequence[str]]], brand: Brand, style: DiagramStyle, width: float
) -> tuple[str, float]:
    """Each level's note and its scenes' (`notes`, by level: its own or None, then each scene's), hidden, each line in
    the diagram's detail look, wrapped to `width` points less the diagram's margins, for an HTML page to show the one
    of the level, or of the scene, it shows in a band under the toolbar (a scene's part carries `data-scene`, its
    number); lengths in points, the band's room as `data-size` (width, height): as tall as the tallest note, the same
    for every level and scene. The first baseline is a type size down (room for any ascender: the band clips), each
    next one a capital and the leading below; the margin under the last.

    Returns:
        Their SVG group.
    """
    em, family = style.size, brand.font("body").family
    margin = style.margin * em
    parts = [(index, 0, note) for index, (note, _) in enumerate(notes)]
    parts += [(index, number, note) for index, (_, told) in enumerate(notes) for number, note in enumerate(told, 1)]
    wrapped = [
        (
            index,
            number,
            []
            if note is None
            else _wrap(note, width - 2 * margin, family, style.detail_size, style.detail_weight, brand.font_files),
        )
        for index, number, note in sorted(parts, key=lambda part: part[:2])
    ]
    steps = []
    tall = 0.0
    for index, number, lines in wrapped:
        cursor, texts = 0.0, []
        for at, line in enumerate(lines):
            cursor += line.cap if at else line.size
            texts.append(
                f'<text x="{_n(margin)}" y="{_n(cursor)}" font-family={quoteattr(family)} font-size="{_n(line.size)}" '
                f'font-weight="{line.weight}" fill="{style.detail}">{escape(line.text)}</text>\n'  # lines apart
            )
            tall = max(tall, cursor)
            cursor += style.leading * em
        scene = f' data-scene="{number}"' if number else ""
        steps.append(f'<g data-at="{index}"{scene} display="none">{"".join(texts)}</g>')
    band = f'<g class="note" display="none" data-size="{_n(width)} {_n(tall + margin)}">{"".join(steps)}</g>'
    return band, tall + margin


def _wrap(text: str, wide: float, family: str, size: float, weight: int, files: Sequence[Path]) -> "list[_Line]":
    """`text` broken into lines no wider than `wide` points, between words (a word wider than that stands alone), and
    at each of its line breaks; each measured in `family`.

    Returns:
        The lines.
    """
    paragraphs = [paragraph.split() for paragraph in text.splitlines()]
    words = sorted({word for paragraph in paragraphs for word in paragraph} | {" "})
    widths = dict(
        zip(words, (w for w, _ in engine.measure([(word, family, size, weight) for word in words], files)), strict=True)
    )
    lines = []
    for paragraph in paragraphs:
        line: list[str] = []
        for word in paragraph:
            if line and sum(widths[each] for each in line) + widths[" "] * len(line) + widths[word] > wide:
                lines.append(" ".join(line))
                line = []
            line.append(word)
        lines.append(" ".join(line))
    measured = engine.measure([(line, family, size, weight) for line in lines], files)
    return [_Line(line, size, weight, w, cap) for line, (w, cap) in zip(lines, measured, strict=True)]


@dataclass
class _Level:
    """A diagram laid out as one level of a drawing: its plan, the scale it is drawn at, the width of its place, its
    breadcrumb, the levels its nodes open (by node), and its problems."""

    plan: "_Plan | _Mermaid"
    scale: float
    width: float
    crumbs: _Crumbs | None
    problems: tuple[Problem, ...]
    opens: dict[int, int]
    note: str | None = None
    """Its diagram's note: shown under it in HTML while it is the level shown."""
    title: str = "Diagram"
    """What it is called on its way: its diagram's title on top, else the label of the node that opens it (a
    download of it is named for it)."""
    scenes: tuple[str, ...] = ()
    """Its diagram's scenes, each's note, in the order told; none when it is told whole."""
    comes: Mapping[int, int] = field(default_factory=dict)
    """The scene each node and box comes in, by the item (0: no scene's, in every one)."""

    @property
    def view(self) -> tuple[float, float, float, float]:
        """The part of the plan the level shows: its left, top, width and height, the plan centred across its place."""
        view_width = self.width / self.scale
        return (self.plan.width - view_width) / 2, 0.0, view_width, self.plan.height

    def svg(self, index: int) -> str:
        """The level as a group of the drawing: shown when it is the first, else hidden, for an HTML page to open; one
        told in scenes says how many (`data-told`).

        Returns:
            The group.
        """
        view = self.view
        hidden = "" if index == 0 else ' display="none"'
        hidden += f' data-told="{len(self.scenes)}"' if self.scenes else ""
        told = _Told(self.comes, len(self.scenes), self.plan.style, _timing(self.plan, self.comes))
        return (
            f'<g data-level="{index}" data-view="{" ".join(map(_n, view))}" data-scale="{self.scale:.4f}" '
            f'data-smallest="{_n(self.plan.smallest)}" data-title={quoteattr(self.title)}{hidden}>'
            f"{self.plan.body(view, self.opens, index, told)}</g>"
        )


def _timing(plan: "_Plan | _Mermaid", comes: Mapping[int, int]) -> dict[object, tuple[float, float]]:
    """When each part a scene brings starts and how long it takes, in milliseconds (`data-delay`, `data-span`): the
    links of a scene draw one after another, `draw_stagger` apart, each over `draw` (the cue that the next has begun);
    a node fades and grows in over `enter`, starting as the link into it reaches it (so its line is what brings it),
    and a box at once. A Mermaid drawing's is set by `mermaid.mark`, which reads its own drawing.

    Returns:
        Each part's start and duration, by the link's place (`("link", index)`) or the node's or box's id.
    """
    if not isinstance(plan, _Plan):
        return {}
    style = plan.style
    timing: dict[object, tuple[float, float]] = {}
    started: dict[int, int] = {}  # the links of each scene so far
    reached: dict[int, float] = {}  # by node: when a link of its own scene reaches it
    for index, link in enumerate(plan.links):
        if not link.scene:
            continue
        start = started.get(link.scene, 0) * style.draw_stagger
        started[link.scene] = started.get(link.scene, 0) + 1
        timing[("link", index)] = (start, style.draw)
        if comes.get(id(link.target)) == link.scene:
            reached.setdefault(id(link.target), start + style.draw)
    for node in plan.nodes:
        if comes.get(id(node)):
            timing[id(node)] = (reached.get(id(node), 0.0), style.enter)
    for box in plan.boxes:
        if comes.get(id(box)):
            timing[id(box)] = (0.0, style.enter)
    return timing


@dataclass(frozen=True)
class _Told:
    """How a level is told in scenes, for its parts: the scene each node and box comes in (`comes`, by the item; 0: no
    scene's), how many there are, the style its halos are drawn in, and when each part a scene brings starts and how
    long it takes (`timing`, by the link's place or the item, in milliseconds)."""

    comes: Mapping[int, int]
    scenes: int
    style: DiagramStyle
    timing: Mapping[object, tuple[float, float]] = field(default_factory=dict)

    def timed(self, key: object) -> str:
        """The attributes that say when a part a scene brings starts and how long it takes (`data-delay`, `data-span`,
        milliseconds), for an HTML page's script and a GIF; none for a part in every scene.

        Returns:
            The attributes, with their space before them.
        """
        if key not in self.timing:
            return ""
        delay, span = self.timing[key]
        return f' data-delay="{_n(delay)}" data-span="{_n(span)}"'

    def listed(self, scene: int) -> str:
        """The scenes a part that comes in `scene` shows in: it and every one after it.

        Returns:
            Their numbers, a space apart.
        """
        return " ".join(map(str, range(scene, self.scenes + 1)))

    def shows(self, scene: int) -> str:
        """The attribute that lists the scenes a part that comes in `scene` shows in (`listed`), for an HTML page's
        script.

        Returns:
            The attribute, with its space before it; none for a part in every scene.
        """
        return f' data-scenes="{self.listed(scene)}"' if scene else ""

    def flow(self, em: float) -> str:
        """How a link's halo flows while its scene plays (`[diagram] flow-dash`, `flow-speed`), for an element whose
        units have `em` to an em: its dash, the gap after it, and the milliseconds a dash takes to move one dash and gap
        on.

        Returns:
            The value of its attribute `data-flow`: the three, a space apart.
        """
        style = self.style
        dash = style.flow_dash * em
        return f"{_n(dash)} {_n(dash)} {_n(2 * style.flow_dash / style.flow_speed * 1000)}"

    def traced(self, part: ElementTree.Element, scene: int, em: float, *, line: bool) -> ElementTree.Element:
        """The halo of `part`, an element of a drawing not tabard's own (Mermaid's) that comes in `scene` (`em`: an
        em in the drawing's units), hidden, for an HTML page to show while that scene does: a copy of it, no id, class
        or mark of its own (its style sheet's rules miss it, its style is its own), and no text (a text keeps the
        ground it is read on). A `line` (a link, a message) is drawn again in the highlight colour at a link's width,
        over it, flowing while its scene plays (`flow`); any other part's shapes are outlined in the highlight colour
        `halo` ems wider than the drawing's line each side, under it.

        Returns:
            The halo's group.
        """
        style = self.style
        width = (style.link_line if line else style.line + 2 * style.halo) * em
        traced = copy.deepcopy(part)
        for parent in list(traced.iter()):
            for child in [child for child in parent if child.tag == f"{{{SVG}}}text"]:
                parent.remove(child)
        for element in traced.iter():
            for name in [name for name in element.attrib if name in TRACED_OFF or name.startswith("data-")]:
                del element.attrib[name]
            if element.tag in TRACED:
                element.set(
                    "style",
                    f"fill:none;stroke:{style.highlight};stroke-width:{_n(width)};stroke-linejoin:round;"
                    "stroke-linecap:round",
                )
        attributes = {"class": "halo", "data-halo": str(scene), "display": "none"}
        if line:
            attributes["data-flow"] = self.flow(em)
        halo = ElementTree.Element(f"{{{SVG}}}g", attributes)
        halo.append(traced)
        return halo

    def line(self, scene: int, shapes: Sequence[tuple[str, str, float]]) -> str:
        """The halo of a link that comes in `scene` (none for a link in every scene): each of its `shapes` (an SVG
        element's tag, its geometry's attributes and its own width: a piece of the link, or 0 for its arrowhead, which
        is filled) drawn again in the highlight colour at its own width, hidden, flowing while its scene plays
        (`flow`), for an HTML page to show while that scene does.

        Returns:
            The halo's group, to draw over the link's pieces and under its label.
        """
        if not scene:
            return ""
        style = self.style
        drawn = "".join(
            f'<{tag} {geometry} fill="none" stroke="{style.highlight}" stroke-width="{_n(own)}"/>'
            if own
            else f'<{tag} {geometry} fill="{style.highlight}"/>'
            for tag, geometry, own in shapes
        )
        return f'<g class="halo" data-halo="{scene}" data-flow="{self.flow(style.size)}" display="none">{drawn}</g>'

    def halo(self, scene: int, shapes: Sequence[tuple[str, str, float]]) -> str:
        """The halo of a part that comes in `scene` (none for a part in every scene): each of its `shapes` (an SVG
        element's tag, its geometry's attributes and the width of its own outline) traced `halo` ems wider each side in
        the highlight colour, hidden, for an HTML page to show while that scene does.

        Returns:
            The halo's group, to draw before (under) its part.
        """
        if not scene:
            return ""
        style = self.style
        traced = "".join(
            f'<{tag} {geometry} fill="none" stroke="{style.highlight}" '
            f'stroke-width="{_n(own + 2 * style.halo * style.size)}" stroke-linejoin="round" stroke-linecap="round"/>'
            for tag, geometry, own in shapes
        )
        return f'<g class="halo" data-halo="{scene}" display="none">{traced}</g>'


def _n(value: float) -> str:
    """A length or coordinate as written in the SVG: two decimals, so the same diagram gives the same bytes."""
    return f"{value:.2f}"


@dataclass(frozen=True)
class _Line:
    text: str
    size: float
    weight: int
    width: float
    cap: float  # the height of a capital: the measured height of a line of text


class _Plan:
    """One diagram measured and laid out for a brand's style: every position in points, at its natural size; with a
    `room` (a width in points), its packed rows wrap to fit that width."""

    def __init__(
        self,
        root: _Box,
        links: Sequence[_Link],
        ids: Mapping[int, str],
        flow: str,
        brand: Brand,
        style: DiagramStyle,
        ground: str,
        room: float | None,
    ) -> None:
        self.style = style
        self.flow = flow
        self.ground = ground  # the colour the diagram sits on: its own ground, else (clear) the page's
        self.family = brand.font("body").family
        # the kit's icons, each in the variant its tile's ground needs, and its width for a height of 1 (its view box)
        self.kit_icons: dict[str, tuple[Path, float]] = {}
        for name in brand.icons:
            path = brand.icon(name, variant(style.icon_fill))
            _, _, wide, tall = cast(tuple[float, ...], view_box(_svg(path)))
            self.kit_icons[name] = (path, wide / tall)
        self.em = em = style.size
        self.ids = ids
        self.links = links
        nodes: list[Node] = []
        boxes: list[_Box] = []
        parents: dict[int, _Box] = {}

        def walk(box: _Box) -> None:
            for item in box.items:
                parents[id(item)] = box
                if isinstance(item, Node):
                    nodes.append(item)
                else:
                    boxes.append(item)
                    walk(item)

        walk(root)
        # the boxes a link reaches into, the diagram itself among them when it has one: laid out in layers together;
        # any other is `PACKED`
        self.linked: set[int] = set()
        for link in links:
            for end in (link.source, link.target):
                holder: _Box | None = parents[id(end)]
                while holder is not None:
                    self.linked.add(id(holder))
                    holder = parents.get(id(holder))
        texts: list[tuple[str, float, int]] = []
        for node in nodes:
            texts += [(line, style.size, style.weight) for line in node.label.splitlines()]
            texts += [(line, style.detail_size, style.detail_weight) for line in (node.detail or "").splitlines()]
        texts += [(link.label, style.link_size, style.detail_weight) for link in self.links if link.label]
        texts += [(box.label or "", style.box_size, style.weight) for box in boxes]
        measured = engine.measure(
            # every file the page draws this family from, whichever role holds it: what is measured is what is drawn
            [(text, self.family, size, weight) for text, size, weight in texts],
            brand.font_files,
        )
        lines = iter(
            _Line(text, size, weight, width, cap)
            for (text, size, weight), (width, cap) in zip(texts, measured, strict=True)
        )
        self.node_lines = {
            id(node): [next(lines) for _ in node.label.splitlines()]
            + [next(lines) for _ in (node.detail or "").splitlines()]
            for node in nodes
        }
        self.link_lines = {index: next(lines) for index, link in enumerate(self.links) if link.label}
        self.box_lines = {id(box): next(lines) for box in boxes}
        self.smallest = min(line.size for line in self.lines())
        self.box_ids = {id(box): f"b{index}" for index, box in enumerate(boxes)}
        self.sizes = {id(node): self._node_size(node) for node in nodes}

        spacing = {
            "elk.direction": FLOWS[flow],
            "elk.spacing.nodeNode": _n(style.node_gap * em),
            # a link's label is a step of its own between two others (ELK's label dummy), with this space either side
            "elk.layered.spacing.nodeNodeBetweenLayers": _n(
                (style.label_layer_gap if self.link_lines else style.layer_gap) * em
            ),
            "elk.spacing.edgeNode": _n(style.link_gap * em),
            "elk.spacing.edgeEdge": _n(style.link_gap * em),
            "elk.layered.spacing.edgeNodeBetweenLayers": _n(style.layer_gap * em / 2),  # leave a node straight
            "elk.layered.spacing.edgeEdgeBetweenLayers": _n(style.link_gap * em),
            "elk.spacing.edgeLabel": _n(style.label_gap * em),
        }
        margin = _n(style.margin * em)
        inner = None if room is None else room - 2 * style.margin * em
        graph = {
            "id": "root",
            "layoutOptions": spacing
            | {"elk.padding": f"[top={margin},left={margin},bottom={margin},right={margin}]"}
            | self._packing(root, inner),
            "children": self._children(root, spacing, inner),
            "edges": [
                {
                    "id": f"e{index}",
                    "sources": [ids[id(link.source)]],
                    "targets": [ids[id(link.target)]],
                    "labels": [
                        {
                            "id": f"l{index}",
                            "text": f"l{index}",
                            "width": line.width + 2 * style.label_gap * em,
                            "height": line.cap + 2 * style.label_gap * em,
                            "layoutOptions": {"elk.edgeLabels.inline": "true"},  # on its link, not beside it
                        }
                        for key, line in self.link_lines.items()
                        if key == index
                    ],
                }
                for index, link in enumerate(self.links)
            ],
        }
        placed = engine.layout_graph(graph)
        self.width: float = placed["width"]
        self.height: float = placed["height"]
        self.rects: dict[str, tuple[float, float, float, float]] = {}

        def collect(item: Mapping[str, Any]) -> None:
            for child in item.get("children", ()):
                self.rects[child["id"]] = (child["x"], child["y"], child["width"], child["height"])
                collect(child)

        collect(placed)
        self.routes = {edge["id"]: edge for edge in placed["edges"]}
        self.nodes = nodes
        self.boxes = boxes
        self.paths = self._paths()

    def lines(self) -> Iterator[_Line]:
        for lines in self.node_lines.values():
            yield from lines
        yield from self.link_lines.values()
        yield from self.box_lines.values()

    def texts(self) -> list[str]:
        """Every text the plan draws."""
        return [line.text for line in self.lines()]

    def _text_height(self, lines: Sequence[_Line]) -> float:
        return sum(line.cap for line in lines) + self.style.leading * self.em * (len(lines) - 1)

    def _node_size(self, node: Node) -> tuple[float, float]:
        style, em = self.style, self.em
        lines = self.node_lines[id(node)]
        width = max(line.width for line in lines)
        height = self._text_height(lines)
        if node.icon is not None:
            width += self._tile(node.icon) + style.gap * em
            height = max(height, style.tile * em)
        return max(style.node_width * em, width + 2 * style.padding * em), height + 2 * style.padding * em

    def _icon_width(self, icon: str) -> float:
        """How wide icon `icon` is drawn: as tall as `icon-size`, a kit's wider one (a wordmark) in its own
        proportions, a narrower one in the square.

        Returns:
            The width, in points.
        """
        side = self.style.icon_size * self.em
        return side * max(1.0, self.kit_icons[icon][1]) if icon in self.kit_icons else side

    def _tile(self, icon: str) -> float:
        """The width of the tile under icon `icon`: `tile` square, as much wider as the icon is.

        Returns:
            The width, in points.
        """
        return (self.style.tile - self.style.icon_size) * self.em + self._icon_width(icon)

    def _children(self, box: _Box, spacing: dict[str, str], room: float | None) -> list[dict[str, Any]]:
        """`box`'s items as ELK's children; `room` the width they may take, or None for ELK's own."""
        style, em = self.style, self.em
        children: list[dict[str, Any]] = []
        for item in box.items:
            if isinstance(item, Node):
                width, height = self.sizes[id(item)]
                children.append({"id": self.ids[id(item)], "width": width, "height": height})
                continue
            title = self.box_lines[id(item)]
            pad = style.box_padding * em
            top = 2 * pad + title.cap
            least, align = (title.width + 2 * pad, top + pad), "[H_CENTER, V_TOP]"  # under its title, when it is wider
            if self.flow == "down" and id(item) in self.linked:  # ELK's layers running down read both transposed
                least, align = least[::-1], "[V_CENTER, H_LEFT]"
            inner = None if room is None else room - 2 * pad
            children.append(
                {
                    "id": self.box_ids[id(item)],
                    "layoutOptions": spacing
                    | {
                        "elk.padding": f"[top={_n(top)},left={_n(pad)},bottom={_n(pad)},right={_n(pad)}]",
                        "elk.nodeSize.constraints": "MINIMUM_SIZE",
                        "elk.nodeSize.minimum": f"({_n(least[0])},{_n(least[1])})",
                        "elk.contentAlignment": align,
                    }
                    | self._packing(item, inner),
                    "children": self._children(item, spacing, inner),
                }
            )
        return children

    def _packing(self, box: _Box, room: float | None) -> dict[str, str]:
        """How ELK lays `box` out: in layers with the rest when a link reaches into it, else on its own.

        Returns:
            ELK's options: none for layers; else `PACKED`, its rows `FITTED` to `room` when given.
        """
        if id(box) in self.linked:
            return {}
        fitted = {} if room is None else FITTED | {"elk.rectpacking.widthApproximation.targetWidth": _n(room)}
        return PACKED | fitted

    # --- the SVG ------------------------------------------------------------------------------------------------------

    def body(self, view: tuple[float, float, float, float], opens: Mapping[int, int], level: int, told: "_Told") -> str:
        """The plan's drawing as level `level` of its drawing, its ground filling `view` (left, top, width, height); a
        node of `opens` (by node) opens that level; each part a scene brings (`told`) says the scenes it shows in, its
        halo drawn hidden under it.

        Returns:
            The SVG elements, as markup.
        """
        left, top, width, height = view
        parts = []
        if self.style.background is not None:
            parts.append(
                f'<rect x="{_n(left)}" y="{_n(top)}" width="{_n(width)}" height="{_n(height)}" '
                f'fill="{self.style.background}"/>'
            )
        parts += [self._box(box, told) for box in self.boxes]
        order = sorted(range(len(self.links)), key=lambda index: self.links[index].highlight)
        parts += [self._link(index, told) for index in order]
        parts += [self._node(node, opens.get(id(node)), level, told) for node in self.nodes]
        parts += [self._title(box, told) for box in self.boxes]  # over any link that crosses a box's top edge
        return "".join(parts)

    def _write(self, line: _Line, x: float, baseline: float, color: str, anchor: str = "start") -> str:
        # a line break after it: what reads the drawing's text (a screen reader, a search) keeps lines' words apart
        return (
            f'<text x="{_n(x)}" y="{_n(baseline)}" font-family={quoteattr(self.family)} font-size="{_n(line.size)}" '
            f'font-weight="{line.weight}" fill="{color}" text-anchor="{anchor}">{escape(line.text)}</text>\n'
        )

    def _side(self, node: Node) -> _Side:
        """Where on `node`'s border a link may end: its rectangle and its corners' radius."""
        x, y, width, height = self.rects[self.ids[id(node)]]
        return x, y, x + width, y + height, self.style.radius * self.em

    def _boxed(self, x: float, y: float) -> bool:
        """Whether the point (`x`, `y`) is inside a box."""
        return any(
            left <= x <= left + width and top <= y <= top + height
            for left, top, width, height in (self.rects[key] for key in self.box_ids.values())
        )

    def _ground(self, x: float, y: float) -> str:
        """The colour under the point (`x`, `y`): a box's fill inside one, else the diagram's ground."""
        return self.style.box if self._boxed(x, y) else self.ground

    def _box(self, box: _Box, told: "_Told") -> str:
        style, em = self.style, self.em
        key = self.box_ids[id(box)]
        x, y, width, height = self.rects[key]
        shape = f'x="{_n(x)}" y="{_n(y)}" width="{_n(width)}" height="{_n(height)}" rx="{_n(style.box_radius * em)}"'
        scene = told.comes[id(box)]
        return (
            f"{told.halo(scene, [('rect', shape, style.line * em)])}"
            f'<g class="box" data-box="{key}"{told.shows(scene)}{told.timed(id(box))}>'
            f'<rect {shape} fill="{style.box}" stroke="{style.box_border}" stroke-width="{_n(style.line * em)}"/></g>'
        )

    def _title(self, box: _Box, told: "_Told") -> str:
        """A box's title on a patch of the box's fill, so a link passing under it does not cross its letters."""
        style, em = self.style, self.em
        key = self.box_ids[id(box)]
        x, y, _, _ = self.rects[key]
        pad, gap = style.box_padding * em, style.label_gap * em
        title = self.box_lines[id(box)]
        return (
            f'<g class="box-title" data-box="{key}"{told.shows(told.comes[id(box)])}>'
            f'<rect x="{_n(x + pad - gap)}" y="{_n(y + pad - gap)}" width="{_n(title.width + 2 * gap)}" '
            f'height="{_n(title.cap + 2 * gap)}" fill="{style.box}"/>'
            f"{self._write(title, x + pad, y + pad + title.cap, style.box_label)}</g>"
        )

    def _node(self, node: Node, opens: int | None, level: int, told: "_Told") -> str:
        """A node of level `level`; it opens level `opens`, when given, in an HTML page."""
        style, em = self.style, self.em
        key = self.ids[id(node)]
        x, y, width, height = self.rects[key]
        fill, border, line = style.node, style.node_border, style.line
        if node.highlight:
            border, fill, line = style.highlight, style.highlight_fill, style.highlight_line
        live = "" if node.tooltip is None else f" data-tooltip={quoteattr(node.tooltip)}"
        live += "" if opens is None else f' data-opens="{opens}"'
        shape = f'x="{_n(x)}" y="{_n(y)}" width="{_n(width)}" height="{_n(height)}" rx="{_n(style.radius * em)}"'
        scene = told.comes[id(node)]
        parts = [
            f"{told.halo(scene, [('rect', shape, line * em)])}"
            f'<g class="node" data-node="{key}"{live}{told.shows(scene)}{told.timed(id(node))}>'
            f'<rect {shape} fill="{fill}" stroke="{border}" stroke-width="{_n(line * em)}"/>'
        ]
        lines = self.node_lines[id(node)]
        left, anchor = x + width / 2, "middle"
        if node.icon is not None:
            tile, wide = style.tile * em, self._tile(node.icon)
            tile_x, tile_y = x + style.padding * em, y + (height - tile) / 2
            color = style.highlight if node.highlight else style.icon
            parts.append(
                f'<rect x="{_n(tile_x)}" y="{_n(tile_y)}" width="{_n(wide)}" height="{_n(tile)}" '
                f'rx="{_n(style.radius * em)}" fill="{style.icon_fill}"/>'
            )
            centre, side = (tile_x + wide / 2, tile_y + tile / 2), style.icon_size * em
            if node.icon in self.kit_icons:  # its ids its own: a level, a node
                path = self.kit_icons[node.icon][0]
                parts.append(_kit_icon(path, *centre, self._icon_width(node.icon), side, color, f"l{level}-{key}-"))
            else:
                parts.append(_icon(node.icon, *centre, side, color))
            left, anchor = tile_x + wide + style.gap * em, "start"
        cursor = y + (height - self._text_height(lines)) / 2
        labels = len(node.label.splitlines())
        for index, text in enumerate(lines):
            cursor += text.cap
            parts.append(self._write(text, left, cursor, style.text if index < labels else style.detail, anchor))
            cursor += style.leading * em
        if opens is not None:  # a badge on its corner, hidden: an HTML page shows it where the level opens
            side = style.icon_size * em
            parts.append(
                f'<g class="opens" display="none"><circle cx="{_n(x + width)}" cy="{_n(y)}" r="{_n(side / 2)}" '
                f'fill="{style.icon_fill}" stroke="{border}" stroke-width="{_n(line * em)}"/>'
                f"{_icon(OPENS, x + width, y, side, style.highlight if node.highlight else style.icon)}</g>"
            )
        parts.append("</g>")
        return "".join(parts)

    def _paths(self) -> dict[int, list[list[tuple[float, float]]]]:
        """Each link's routes (one per ELK section), made orthogonal and calm, then each step next to a node slid to
        the middle of the widest free stretch, so a link leaves and enters its nodes straight.

        Returns:
            Each link's routes, by the link's place in the diagram.
        """
        style, em = self.style, self.em
        paths = {
            index: [
                _orthogonal(
                    [
                        (point["x"], point["y"])
                        for point in [section["startPoint"], *section.get("bendPoints", ()), section["endPoint"]]
                    ],
                    style.link_gap * em / 2,
                    self._side(link.source),
                    self._side(link.target),
                )
                for section in self.routes[f"e{index}"]["sections"]
            ]
            for index, link in enumerate(self.links)
        }
        clear, padding = style.link_gap * em, max(style.link_gap, style.box_padding) * em
        nodes = [(*self.rects[self.ids[id(node)]], clear) for node in self.nodes]
        labels = {  # a label's patch already holds the space around its text
            index: (label["x"], label["y"], label["width"], label["height"], 0.0)
            for index in self.link_lines
            for label in self.routes[f"e{index}"]["labels"]
        }
        sides = [  # each box's four sides, as blocks as thin as a line, kept the space the box gives
            side
            for key in self.box_ids.values()
            for x, y, width, height in [self.rects[key]]
            for side in (
                (x, y, 0.0, height, padding),
                (x + width, y, 0.0, height, padding),
                (x, y, width, 0.0, padding),
                (x, y + height, width, 0.0, padding),
            )
        ]
        for index, link in enumerate(self.links):
            for number, route in enumerate(paths[index]):
                others = [
                    piece
                    for other, routes in paths.items()
                    if other != index
                    for each in routes
                    for piece in itertools.pairwise(each)
                ]
                stops = [rect for key, rect in labels.items() if key == index]
                blocks = nodes + sides + [rect for key, rect in labels.items() if key != index]
                turn, arrow = 2 * style.bend * em, style.arrow * em if link.arrow else 0
                route = _slide(route, blocks, stops, others, clear, turn, arrow)
                if len(route) > 4:  # a route of four points has one step, placed already
                    route = _slide(route[::-1], blocks, stops, others, clear, turn, 0)[::-1]
                paths[index][number] = route
        return paths

    def label(self, index: int) -> tuple[float, float, float, float]:
        """Where link `index`'s label is drawn: its patch on its own link, where ELK put it (`_onto`); a loop's beside
        its loop, where ELK put it (on the loop, running down, it would cover the node and the other loops' labels).

        Returns:
            The patch's left, top, width and height.
        """
        [label] = self.routes[f"e{index}"]["labels"]
        width, height = label["width"], label["height"]
        if self.links[index].source is self.links[index].target:
            return label["x"], label["y"], width, height
        centre = _onto(self.paths[index], (label["x"] + width / 2, label["y"] + height / 2), max(width, height))
        return centre[0] - width / 2, centre[1] - height / 2, width, height

    def overlaps(self, scale: float) -> list[tuple[str, str]]:
        """Each link's label drawn over a node or over another link's label, the plan drawn at `scale`.

        Returns:
            For each, what is wrong and why (the label, what it covers and how much, in points), as a level's problem
            says them.
        """
        boxes = {
            index: (x * scale, y * scale, (x + width) * scale, (y + height) * scale)
            for index in self.link_lines
            for x, y, width, height in [self.label(index)]
        }
        nodes = {
            " ".join(node.label.split()): (x * scale, y * scale, (x + width) * scale, (y + height) * scale)
            for node in self.nodes
            for x, y, width, height in [self.rects[self.ids[id(node)]]]
        }
        found = [
            (
                LABEL_ON_NODE,
                f"label {self.link_lines[index].text!r} on node {name!r}, {size[0]:.1f} by {size[1]:.1f} pt",
            )
            for index, box in boxes.items()
            for name, node in nodes.items()
            if (size := shared(box, node)) is not None
        ]
        found += [
            (
                LABEL_ON_LABEL,
                f"labels {self.link_lines[one].text!r} and {self.link_lines[other].text!r}, "
                f"{size[0]:.1f} by {size[1]:.1f} pt",
            )
            for (one, first), (other, second) in itertools.combinations(boxes.items(), 2)
            if (size := shared(first, second)) is not None
        ]
        return found

    def _link(self, index: int, told: "_Told") -> str:
        style, em = self.style, self.em
        link = self.links[index]
        color = style.highlight if link.highlight else style.link
        width = (style.highlight_line if link.highlight else style.link_line) * em
        note = "" if link.tooltip is None else f" data-tooltip={quoteattr(link.tooltip)}"
        note += told.shows(link.scene) + told.timed(("link", index))
        parts = [
            f'<g class="link" data-from="{self.ids[id(link.source)]}" data-to="{self.ids[id(link.target)]}"{note}>'
        ]
        shapes: list[tuple[str, str, float]] = []  # what its halo draws again: each piece and its head
        for corners in self.paths[index]:
            corners = list(corners)
            points = ""  # its arrowhead's, when it has one
            if link.arrow:
                tip, before = corners[-1], corners[-2]
                length = math.dist(tip, before)
                ux, uy = (tip[0] - before[0]) / length, (tip[1] - before[1]) / length
                back = min(style.arrow * em, length)
                base = (tip[0] - ux * back, tip[1] - uy * back)
                half = style.arrow_width * em / 2
                points = (
                    f'points="{_n(tip[0])},{_n(tip[1])} {_n(base[0] - uy * half)},{_n(base[1] + ux * half)} '
                    f'{_n(base[0] + uy * half)},{_n(base[1] - ux * half)}"'
                )
                corners[-1] = base
            dashes = f' stroke-dasharray="{_n(style.dash * em)} {_n(style.dash * em)}"' if link.dashed else ""
            path = f'd="{_rounded(corners, style.bend * em)}"'
            head = f'<polygon {points} fill="{color}"/>' if points else ""
            parts.append(f'<path {path} fill="none" stroke="{color}" stroke-width="{_n(width)}"{dashes}/>{head}')
            shapes += [("path", path, width)] + ([("polygon", points, 0.0)] if points else [])
        parts.append(told.line(link.scene, shapes))  # over its pieces, under its label
        if index in self.link_lines:
            x, y, wide, high = self.label(index)
            centre, gap = (x + wide / 2, y + high / 2), style.label_gap * em
            text = self.link_lines[index]
            on = "" if self._boxed(*centre) else ' class="ground"'  # on the ground: a page's live band repaints it
            parts.append(
                f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(wide)}" height="{_n(high)}" rx="{_n(gap)}" '
                f'fill="{self._ground(*centre)}"{on}/>'
                + self._write(text, x + gap, y + gap + text.cap, style.link_label)
            )
        parts.append("</g>")
        return "".join(parts)


def _orthogonal(
    points: Sequence[tuple[float, float]], step: float, start: _Side, end: _Side
) -> list[tuple[float, float]]:
    """ELK's route made calm: each piece exactly horizontal or vertical (ELK leaves fractions of a point where a link
    crosses a box's border), each step shorter than `step` between two parallel pieces straightened, and points that
    do not turn dropped. A step is straightened by moving a piece between turns, else a piece whose end slides along
    its node's side and stays within `start` or `end`, the stretch of the source's and target's borders it may use.

    Returns:
        The calm route.
    """
    route = [points[0]]
    for x, y in points[1:]:
        last_x, last_y = route[-1]
        route.append((x, last_y) if abs(x - last_x) >= abs(y - last_y) else (last_x, y))
    route = _turns(route)
    index = 1
    while index < len(route) - 2:
        (ax, ay), (bx, by), (cx, cy), (dx, dy) = route[index - 1 : index + 3]
        turning_back = (bx - ax) * (dx - cx) + (by - ay) * (dy - cy) <= 0  # a hairpin, as a loop makes: not a step
        if math.dist((bx, by), (cx, cy)) >= step or turning_back:
            index += 1
            continue
        before = [(ax, cy), (bx, cy)] if ay == by else [(cx, ay), (cx, by)]  # onto the line of the piece after
        after = [(cx, by), (dx, by)] if cy == dy else [(bx, cy), (bx, dy)]  # onto the line of the piece before
        if index > 1 or _within(start, before[0]):  # its first point is a turn, or slides along the source's side
            route[index - 1 : index + 1] = before
        elif index + 2 < len(route) - 1 or _within(end, after[1]):
            route[index + 1 : index + 3] = after
        else:  # straightening would move an end off its node's side: keep the step
            index += 1
            continue
        route = _turns(route)
        index = 1
    return route


def _within(side: "_Side", point: tuple[float, float]) -> bool:
    """`point` on the node's border away from its rounded corners (a link ends on the border, so only the coordinate
    along the side is checked).

    Returns:
        Whether it is.
    """
    left, top, right, bottom, corner = side
    x, y = point
    along_side = left <= x <= right and top + corner <= y <= bottom - corner
    along_end = top <= y <= bottom and left + corner <= x <= right - corner
    return along_side or along_end


_Point = tuple[float, float]
_Block = tuple[float, float, float, float, float]  # x, y, width, height, and the space to keep from it


def _slide(
    route: list[_Point],
    blocks: Sequence[_Block],
    stops: Sequence[_Block],
    others: Sequence[tuple[_Point, _Point]],
    clear: float,
    turn: float,
    arrow: float,
) -> list[_Point]:
    """`route` with its first step (the piece after the one leaving its node) moved along the first piece to the
    middle of the widest free stretch, so the link leaves its node straight and steps where there is room.

    The stretch runs from `turn` past the start (room for two corners) to `turn` before the next turn (and `arrow`
    when that turn is the route's end). Neither piece beside the step may run into a block (kept `clear`, or by the
    block's own margin) or a stop (the link's own label, which must stay on its piece); the step itself keeps clear of
    blocks across its way and of other links' pieces it would run beside. A box's side is a block as thin as a
    line, so the step stays in the boxes it is in and its pieces keep the space a box gives.

    Returns:
        The route, its first step moved or as it was.
    """
    if len(route) < 4:
        return route
    horizontal = route[0][1] == route[1][1]

    def along(point: _Point) -> tuple[float, float]:  # (position along the first piece, position across it)
        return point if horizontal else (point[1], point[0])

    def back(u: float, w: float) -> _Point:
        return (u, w) if horizontal else (w, u)

    (au, aw), (bu, _), (_, cw), (du, _) = (along(point) for point in route[:4])
    sign = 1 if bu > au else -1
    low, high = min(aw, cw), max(aw, cw)
    begin = au + sign * turn
    end = du - sign * (turn + (arrow if len(route) == 4 else 0))
    blocked: list[tuple[float, float]] = []
    for (x, y, width, height, margin), stop in [(block, False) for block in blocks] + [(stop, True) for stop in stops]:
        u0, u1, w0, w1 = (x, x + width, y, y + height) if horizontal else (y, y + height, x, x + width)
        u0, u1, w0, w1 = u0 - margin, u1 + margin, w0 - margin, w1 + margin
        near, far = (u0, u1) if sign > 0 else (u1, u0)
        if (far - au) * sign <= 0 or (near - du) * sign >= 0:
            continue  # behind the start or past the next turn
        if (stop or w0 < aw < w1) and (far - bu) * sign > 0 and (near - end) * sign < 0:
            end = near  # the first piece, made longer, would run into it
        if (stop or w0 < cw < w1) and (near - bu) * sign < 0 and (far - begin) * sign > 0:
            begin = far  # the piece after the step, made longer backwards, would run into it
        if w1 > low and w0 < high:  # across the step's way
            blocked.append((u0, u1))
    for first, second in others:
        (u0, w0), (u1, w1) = along(first), along(second)
        if u0 == u1 and min(w0, w1) - clear < high and max(w0, w1) + clear > low:  # beside the step
            blocked.append((u0 - clear, u0 + clear))
        if w0 == w1:  # along the first piece's way or the next one's: neither, made longer, may run onto it
            near, far = (min(u0, u1), max(u0, u1)) if sign > 0 else (max(u0, u1), min(u0, u1))
            if abs(w0 - aw) < clear and (far - bu) * sign > 0 and (near - sign * clear - end) * sign < 0:
                end = near - sign * clear
            if abs(w0 - cw) < clear and (near - bu) * sign < 0 and (far + sign * clear - begin) * sign > 0:
                begin = far + sign * clear
    if (end - begin) * sign <= 0:
        return route
    free = [tuple(sorted((begin, end)))]
    for start, stop_at in blocked:
        free = [
            part
            for left, right in free
            for part in ((left, min(right, start)), (max(left, stop_at), right))
            if part[1] > part[0]
        ]
    if not free:
        return route
    left, right = max(free, key=lambda part: part[1] - part[0])
    middle = (left + right) / 2
    return [route[0], back(middle, aw), back(middle, cw), *route[3:]]


def _onto(routes: Sequence[Sequence[_Point]], centre: _Point, reach: float) -> _Point:
    """`centre` (an inline label's, as ELK placed it on the route before it was made calm) moved across onto the
    nearest piece of `routes` that runs past it within `reach`; unmoved when none does.

    Returns:
        The centre on its piece, or as it was.
    """
    x, y = centre
    best: tuple[float, _Point] | None = None
    for route in routes:
        for (x1, y1), (x2, y2) in itertools.pairwise(route):
            if y1 == y2 and min(x1, x2) <= x <= max(x1, x2) and abs(y - y1) <= reach:
                candidate = (abs(y - y1), (x, y1))
            elif x1 == x2 and min(y1, y2) <= y <= max(y1, y2) and abs(x - x1) <= reach:
                candidate = (abs(x - x1), (x1, y))
            else:
                continue
            if best is None or candidate[0] < best[0]:
                best = candidate
    return centre if best is None else best[1]


def _turns(route: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """`route` without repeated points and points that do not turn."""
    kept = [route[0]]
    for point in route[1:]:
        if point == kept[-1]:
            continue
        if len(kept) > 1 and (kept[-2][0] == kept[-1][0] == point[0] or kept[-2][1] == kept[-1][1] == point[1]):
            kept[-1] = point
        else:
            kept.append(point)
    return kept


def _rounded(points: Sequence[tuple[float, float]], radius: float) -> str:
    """An SVG path through orthogonal `points`, each corner turned on an arc of up to `radius` (less where a piece is
    short): straight pieces are `L`, corners `A`.

    Returns:
        The path's `d` attribute.
    """
    path = [f"M{_n(points[0][0])},{_n(points[0][1])}"]
    for previous, corner, following in zip(points, points[1:], points[2:], strict=False):
        into, out = math.dist(previous, corner), math.dist(corner, following)
        turn = (corner[0] - previous[0]) * (following[1] - corner[1]) - (corner[1] - previous[1]) * (
            following[0] - corner[0]
        )
        if not into or not out or not turn:
            path.append(f"L{_n(corner[0])},{_n(corner[1])}")
            continue
        r = min(radius, into / 2, out / 2)
        start = (corner[0] + (previous[0] - corner[0]) * r / into, corner[1] + (previous[1] - corner[1]) * r / into)
        end = (corner[0] + (following[0] - corner[0]) * r / out, corner[1] + (following[1] - corner[1]) * r / out)
        path.append(
            f"L{_n(start[0])},{_n(start[1])}A{_n(r)},{_n(r)} 0 0 {1 if turn > 0 else 0} {_n(end[0])},{_n(end[1])}"
        )
    path.append(f"L{_n(points[-1][0])},{_n(points[-1][1])}")
    return "".join(path)


def _toolbar(style: DiagramStyle) -> tuple[str, float]:
    """The toolbar: the view's buttons (`TOOLBAR`) in a row, hidden, from (0, 0), lengths in points of the page, its
    room with a gap all round as `data-size` (width, height): an HTML page shows it in a band of its own under the
    drawing, at its right, which the drawing never reaches.

    Returns:
        Its SVG group.
    """
    em, side = style.size, style.tile * style.size
    gap = style.gap * em
    size = f"{_n(_toolbar_width(style))} {_n(side + 2 * gap)}"  # with a gap all round
    parts = [f'<g class="toolbar" display="none" data-size="{size}">']
    for index, (name, icon) in enumerate(TOOLBAR):
        parts.append(
            _button(name, index, style, functools.partial(_icon, icon, side=style.icon_size * em, color=style.control))
        )
    parts.append("</g>")
    return "".join(parts), side + 2 * gap


def _toolbar_width(style: DiagramStyle) -> float:
    """The toolbar's width, its buttons with a gap all round, in points."""
    side, gap = style.tile * style.size, style.gap * style.size
    return len(TOOLBAR) * (side + gap) + gap


def _button(name: str, index: int, style: DiagramStyle, icons: Callable[[float, float], str]) -> str:
    """Button `name` (a tile in `node`, outlined in `node-border`), the `index`-th of a row from (0, 0) with a gap all
    round, holding what `icons` draws centred on the point it is given (the tile's middle).

    Returns:
        Its SVG group.
    """
    em, side = style.size, style.tile * style.size
    gap = style.gap * em
    x, y = gap + index * (side + gap), gap
    return (
        f'<g data-control="{name}"><rect x="{_n(x)}" y="{_n(y)}" width="{_n(side)}" height="{_n(side)}" '
        f'rx="{_n(style.radius * em)}" fill="{style.node}" stroke="{style.node_border}" '
        f'stroke-width="{_n(style.line * em)}"/>{icons(x + side / 2, y + side / 2)}</g>'
    )


def _player(counts: Sequence[int], brand: Brand, style: DiagramStyle, across: float) -> tuple[str, int]:
    """The player of a diagram whose levels have `counts` scenes (by level): its buttons (`PLAYER`; the first holds
    the pause icon too, hidden) in a row, then the counter, each level's texts ("3 / 7") hidden for an HTML page to
    show the one of the level and scene shown; hidden, from (0, 0), lengths in points, its room with a gap all round as
    `data-size` (width, height) and the rows the band takes as `data-rows`: one when the player and the view's buttons
    fit across `across` points, else two (the view's buttons under it). The counter is as wide as its widest text.

    Returns:
        Its SVG group, and the rows.
    """
    em, side = style.size, style.tile * style.size
    gap, family = style.gap * em, brand.font("body").family
    icon = style.icon_size * em
    texts = sorted({f"{scene} / {count}" for count in counts for scene in range(1, count + 1)})
    measured = dict(
        zip(
            texts,
            engine.measure(
                [(text, family, style.detail_size, style.detail_weight) for text in texts], brand.font_files
            ),
            strict=True,
        )
    )
    x = gap + len(PLAYER) * (side + gap)  # where the counter starts
    wide = x + max(width for width, _ in measured.values()) + gap
    rows = 1 if wide + _toolbar_width(style) <= across else 2
    parts = [f'<g class="player" display="none" data-size="{_n(wide)} {_n(side + 2 * gap)}" data-rows="{rows}">']

    def icons(shape: str, *, play: bool) -> Callable[[float, float], str]:
        def draw(x: float, y: float) -> str:
            drawn = _icon(shape, x, y, icon, style.control)
            if not play:
                return drawn
            # the one button that plays and pauses: its two icons, the pause icon hidden
            paused = _icon(PAUSE, x, y, icon, style.control)
            return f'<g data-icon="play">{drawn}</g><g data-icon="pause" display="none">{paused}</g>'

        return draw

    for index, (name, shape) in enumerate(PLAYER):
        parts.append(_button(name, index, style, icons(shape, play=name == "play")))
    parts.append('<g class="counter">')
    for level, count in enumerate(counts):
        for scene in range(1, count + 1):
            text = f"{scene} / {count}"
            baseline = gap + side / 2 + measured[text][1] / 2
            parts.append(
                f'<text x="{_n(x)}" y="{_n(baseline)}" font-family={quoteattr(family)} '
                f'font-size="{_n(style.detail_size)}" font-weight="{style.detail_weight}" fill="{style.detail}" '
                f'data-at="{level}" data-scene="{scene}" display="none">{text}</text>'
            )
    parts.append("</g></g>")
    return "".join(parts), rows


def _icon(name: str, x: float, y: float, side: float, color: str) -> str:
    """Lucide icon `name`, `side` points wide, centred on (`x`, `y`), stroked in `color`."""
    scale = side / LUCIDE_GRID
    shapes = "".join(
        f"<{tag} "
        + " ".join(
            f"{key}={quoteattr(color if value == 'currentColor' else value)}" for key, value in attributes.items()
        )
        + "/>"
        for tag, attributes in _icons()[name]
    )
    return (
        f'<g transform="translate({_n(x - side / 2)} {_n(y - side / 2)}) scale({scale:.4f})" fill="none" '
        f'stroke="{color}" stroke-width="{LUCIDE_STROKE}" stroke-linecap="round" stroke-linejoin="round">{shapes}</g>'
    )


PAINTS = ("fill", "stroke", "stop-color", "flood-color", "lighting-color")
"""The properties that give an SVG shape a colour (SVG 2, Filter Effects 1): an icon that sets none of them to a colour
of its own is a glyph, drawn in the node's colour."""
NO_PAINT = frozenset(("", "none", "currentcolor", "inherit", "transparent"))
"""Paint values that name no colour of their own."""
GEOMETRY = frozenset(("width", "height", "viewBox", "x", "y", "preserveAspectRatio", "version", "baseProfile", "id"))
"""Attributes of an icon's `<svg>` that place it or name it: the rest (fill, stroke ...) its shapes inherit."""


def _svg(path: Path) -> ElementTree.Element:
    """The root of the SVG file `path` (a kit's icon, checked when the kit loaded)."""
    return ElementTree.parse(path).getroot()  # noqa: S314  (expat fetches nothing)


def _kit_icon(path: Path, x: float, y: float, wide: float, tall: float, color: str, prefix: str) -> str:
    """A kit's icon (an SVG file, checked when the kit loaded) fitted to `wide` by `tall` points, centred on (`x`, `y`):
    a still drawing (`still`) whose ids begin with `prefix` (`prefixed`), with no class or data a page's script reads,
    and no title (a browser would show it over the node's own tooltip). `currentColor` is `color`; an icon that names
    no colour of its own (`PAINTS`: each `currentColor`, none, or left out) is a glyph, drawn in `color`; any other
    keeps its own colours.

    Returns:
        The icon, as an SVG group.
    """
    root = _svg(path)
    still(root, ("#", "data:"))
    prefixed(root, prefix)
    for parent in list(root.iter()):
        for child in [child for child in parent if child.tag in (f"{{{SVG}}}title", f"{{{SVG}}}desc")]:
            parent.remove(child)
    paints = [
        value.strip().lower()
        for element in root.iter()
        for name, value in [
            *element.attrib.items(),
            *(item.split(":", 1) for item in element.get("style", "").split(";") if ":" in item),
        ]
        if name.strip() in PAINTS
    ]
    glyph = all(value in NO_PAINT for value in paints)
    for element in root.iter():
        for name, value in list(element.attrib.items()):
            if name == "class" or name.startswith("data-"):
                del element.attrib[name]
            else:
                element.set(name, re.sub("currentcolor", color, value, flags=re.IGNORECASE))
    left, top, width, height = cast(tuple[float, ...], view_box(root))  # checked at load
    scale = min(wide / width, tall / height)
    group = ElementTree.Element(
        f"{{{SVG}}}g",
        {name: value for name, value in root.attrib.items() if name not in GEOMETRY and not name.startswith("{")},
    )
    if glyph and "fill" not in group.attrib:  # a shape with no fill is drawn black: a glyph's is the node's colour
        group.set("fill", color)
    group.set(
        "transform",
        f"translate({_n(x - (left + width / 2) * scale)} {_n(y - (top + height / 2) * scale)}) scale({scale:.4f})",
    )
    group.extend(root)
    return ElementTree.tostring(group, encoding="unicode")


# --- diagrams Mermaid draws -------------------------------------------------------------------------------------------


class _Mermaid:
    """A diagram read from Mermaid (`from_mermaid`), drawn by Mermaid for one level: what `_level` lays a level out
    with, as it does a `_Plan`. Mermaid chooses its own way; its nodes are those `from_mermaid` found."""

    flow = None

    def __init__(
        self,
        source: str,
        told: mermaid.Scenes,
        ids: Mapping[int, str],
        nodes: Sequence[Node],
        brand: Brand,
        mode: str,
        medium: str,
        slot: tuple[float, float | None] | None,
    ) -> None:
        self.style = style = brand.style("diagram", mode, medium)
        self.family = brand.font("body").family
        self.drawn = mermaid.render(source, brand, mode, medium, slot, _packs(brand, style))
        mermaid.mark(told, self.drawn, brand, mode, medium, slot, _packs(brand, style))  # each part's scene
        self.width, self.height, self.smallest = self.drawn.width, self.drawn.height, self.drawn.smallest
        self.nodes = list(nodes)
        self.named = {ids[id(node)]: node for node in nodes}
        self.ground = style.background

    def texts(self) -> list[str]:
        """Every text the drawing holds."""
        return list(self.drawn.texts)

    def overlaps(self, scale: float) -> list[tuple[str, str]]:
        """Where Mermaid drew two texts over each other, or a text partly over a shape (over a node it does not belong
        to, or out of its own), the drawing at `scale`; tabard does not move what Mermaid places.

        Returns:
            For each, what is wrong and why (the texts, how much they share, in points).
        """
        words = [(text, [(x * scale, y * scale) for x, y in outline]) for text, outline in self.drawn.words]
        marks = [[(x * scale, y * scale) for x, y in outline] for outline in self.drawn.marks]
        found = [
            (TEXT_ON_TEXT, f"{one!r} and {other!r}, {size[0]:.1f} by {size[1]:.1f} pt")
            for (one, first), (other, second) in itertools.combinations(words, 2)
            if (size := meeting(first, second)) is not None
        ]
        found += [
            (TEXT_ON_EDGE, f"{text!r}, {size[0]:.1f} by {size[1]:.1f} pt over a shape")
            for text, outline in words
            for mark in marks
            if (size := meeting(outline, mark)) is not None and not within(outline, mark)
        ]
        return found

    def body(self, view: tuple[float, float, float, float], opens: Mapping[int, int], level: int, told: "_Told") -> str:
        """The drawing as level `level` of its drawing, its ground filling `view`; a node of `opens` (by node) opens
        that level, with a badge on its corner as tabard's own nodes have, and a node with a tooltip carries it; each
        part a scene brings (`mermaid.mark`) says the scenes it shows in, its halo drawn hidden under it (`told`).

        Returns:
            The SVG elements, as markup.
        """
        style, drawn = self.style, self.drawn
        group = copy.deepcopy(drawn.group)
        parents = {child: parent for parent in group.iter() for child in parent}
        for part in [each for each in group.iter() if each.get("data-scene")]:
            scene = int(part.attrib.pop("data-scene"))
            part.set("data-scenes", told.listed(scene))
            # a link, or a message, is drawn again over itself; any other part has its outline traced under it; a
            # link's label, as a text alone, and a message label's patch (the ground it is read on) have no halo
            line = part.get("data-et") == "message" or (part.get("data-id") or "").startswith("L_")
            halo = told.traced(part, scene, style.size / drawn.scale, line=line)
            alone = {"edgeLabel", mermaid.PATCH} & set((part.get("class") or "").split())
            if not alone and any(each.tag in TRACED for each in halo.iter()):
                parent = parents[part]
                parent.insert(list(parent).index(part) + line, halo)
        side = style.icon_size * style.size / drawn.scale  # the badge, in the node's own units
        for element in group.iter():
            name = element.get("data-node", "")
            node = self.named.get(name)
            if node is None:
                continue
            if node.tooltip is not None:
                element.set("data-tooltip", node.tooltip)
            if id(node) in opens:
                element.set("data-opens", str(opens[id(node)]))
                x, y, width, _ = drawn.boxes[name]
                element.append(
                    ElementTree.fromstring(  # noqa: S314  (our own markup)
                        f'<g xmlns="{SVG}" class="opens" display="none"><circle cx="{_n(x + width)}" cy="{_n(y)}" '
                        f'r="{_n(side / 2)}" fill="{style.icon_fill}" stroke="{style.node_border}" '
                        f'stroke-width="{_n(style.line * style.size / drawn.scale)}"/>'
                        f"{_icon(OPENS, x + width, y, side, style.icon)}</g>"
                    )
                )
        prefixed(group, f"l{level}-")  # two Mermaid levels in one drawing share no id, nor a rule of their style sheets
        left, top, width, height = view
        ground = (
            ""
            if self.ground is None
            else f'<rect x="{_n(left)}" y="{_n(top)}" width="{_n(width)}" height="{_n(height)}" fill="{self.ground}"/>'
        )
        return ground + ElementTree.tostring(group, encoding="unicode")


@functools.cache
def _lucide(color: str) -> dict[str, Any]:
    """Lucide as an Iconify pack for Mermaid (`lucide:<name>`), each icon drawn as tabard's own nodes draw it, in
    `color`.

    Returns:
        The pack.
    """
    side = LUCIDE_GRID
    icons = {name: {"body": _icon(name, side / 2, side / 2, side, color)} for name in _icons()}
    return {"prefix": "lucide", "width": side, "height": side, "icons": icons}


@functools.cache
def _kit(files: tuple[tuple[str, Path], ...], color: str) -> dict[str, Any]:
    """A kit's icons (name, file) as an Iconify pack for Mermaid (`kit:<name>`): a glyph in `color`, a logo in its own
    colours, as tabard's own nodes draw them.

    Returns:
        The pack.
    """
    icons = {}
    for name, path in files:
        _, _, wide, tall = cast(tuple[float, ...], view_box(_svg(path)))  # checked at load
        body = _kit_icon(path, wide / 2, tall / 2, wide, tall, color, f"kit-{name}-")
        icons[name] = {"body": body, "width": wide, "height": tall}
    return {"prefix": "kit", "icons": icons}


def _packs(brand: Brand, style: DiagramStyle) -> dict[str, dict[str, Any]]:
    """The icon packs a Mermaid source names icons from (`mermaid.PACKS`): Lucide and the brand kit's own, in the
    diagram's icon colour, a kit's in the variant a node's ground takes (`variant`). Colours are written in, not left
    to CSS: usvg (the PDF, the PNG) gives `currentColor` no colour from a style sheet.

    Returns:
        The packs, by name.
    """
    files = tuple((name, brand.icon(name, variant(style.node))) for name in brand.icons)
    return {"lucide": _lucide(style.icon), "kit": _kit(files, style.icon)}
