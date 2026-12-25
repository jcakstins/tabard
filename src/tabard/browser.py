"""A saved HTML file as a reader's browser shows it: the parts of its live diagrams, and of the page around them, that
overlap or run out of their band or the window, and what axe-core finds that keeps a reader out (`tabard check`).

The file opens in headless Chromium (Playwright: the `tabard[check]` extra, then `playwright install
chromium-headless-shell`) in each of `VIEWPORTS`, in each colour mode it offers (`check.js`'s `modes`: both where it
has a switch, the one its root names, those its host's fragments draw; each opened afresh as a reader whose system
prefers it, the dark theme of a host a fragment follows turned on as its switch does), with reduced motion, so each
state settles at once and the same file gives the same problems, and every request that leaves the file refused. Each
live diagram is walked level by level, in each of `STATES`, and a level told in scenes in each of `SCENES` too;
`js/check.js` measures, the rules here judge, with the one overlap rule of `problems`. axe-core (the extra's pinned
`axe-playwright-python`, for its `axe.min.js`) runs on the page as first shown and on each diagram in each state; what
it finds of `IMPACTS` is a problem, and so is text in the colour of its ground (axe files that 1:1 ratio as
incomplete, not as a violation).

Dependency direction: the entry layer, under `cli`, beside `guide` and `preview`. It imports `errors`, `problems`
and `webfonts` (a character the page's fonts do not draw).
"""

import itertools
import math
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from .errors import InvalidError
from .problems import (
    EDGE,
    LABEL_ON_LABEL,
    LABEL_ON_NODE,
    LINE_ON_TEXT,
    TEXT_ON_EDGE,
    TEXT_ON_TEXT,
    Problem,
    Problems,
    meeting,
    shared,
    within,
)
from .webfonts import uncovered_in

if TYPE_CHECKING:
    from playwright.sync_api import Page

VIEWPORTS = MappingProxyType({"desktop": (1280, 800, 1), "phone": (390, 844, 3)})
"""Each window a page is checked in: its width and height in CSS pixels and its device pixels to a CSS pixel; a
laptop's, and a phone's (390 by 844 at three times: the screen of phones since 2020)."""
STATES = ("as first shown", "with its menu open", "zoomed in", "panned", "fitted", "with a tooltip shown")
"""Each state a level is checked in, in the order a reader reaches them: as it opens, with the download button's menu
open, zoomed in a step, dragged across, fitted whole again, and pointed at, one tooltip at a time."""
SCENES = ("while its scenes play", "at a middle scene", "at its last scene")
"""Each state a level told in scenes is also checked in, after `STATES`' and fitted whole (its first scene is how it
first shows): playing (previous and next disabled), then stopped and stepped to a middle scene, and to its last, where
every part shows."""
VIEWS = ("notes", "overview")
"""Each view of a slideshow the control bar toggles on (`data-action`), which axe-core also checks, once, on the first
slide: with the speaker's notes under the slide, and with every slide shown small."""
PAN = 100
"""How far a zoomed level is dragged across, in CSS pixels: about a third of a phone's width."""
SCRIPT = Path(__file__).parent / "js" / "check.js"
"""The script that measures a page as shown."""
INSTALL = "pip install 'tabard[check]', then: playwright install chromium-headless-shell"
"""What a reader runs once for `check` to have its browser."""
FRAMES = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"
"""Wait two rendering updates: what the page was given before has been handled."""
IMPACTS = ("serious", "critical")
"""The impacts of what axe-core finds that `check` reports: what keeps a reader with assistive technology out, or
nearly; its `moderate` and `minor` (a page's landmarks, a heading's order) are the host page's to judge."""

type _Box = tuple[float, float, float, float]
type _Found = tuple[str, str, tuple[float, ...]]
"""What is wrong, what it is about (empty: the part the problem's place names), and how much: two lengths shared, or
one run past an edge, in CSS pixels."""


def check(file: Path) -> Problems:
    """Open the saved HTML `file` in each of `VIEWPORTS`, in each colour mode it offers, and walk every live diagram
    the reader sees (each slide's, in a deck): every level, in each of `STATES`, and one told in scenes in `SCENES`.

    Returns:
        The problems found, each once per window and mode (its place names both: ``report.html at phone width in dark
        mode, ...``; the states it shows in, the most it measured), sorted: two parts that overlap
        (nodes, links' labels, the diagram's bands, caption and the page's text and figures around it), a band's line
        or a button out of its band, a part out of the window, a node cut at fit, a tooltip or the menu over what it
        belongs to or out of the window, page text out of the window, an animation that runs although the reader asks
        for less motion (what moves is measured mid-way), a script that failed, each rule of axe-core an element
        breaks with an impact of `IMPACTS` (its rule, the element in words, why), and a character the page shows that
        none of the fonts it carries draws.

    Raises:
        InvalidError: the file does not exist or is not HTML, or Playwright or its browser is not installed.
        Error: Playwright's, when its browser fails to start for any other reason.
    """
    file = file.resolve()  # the browser opens a file URI, which only a full path has
    if not file.is_file():
        raise InvalidError(f"{file} is not a file")
    if file.suffix.lower() not in (".html", ".htm"):
        raise InvalidError(f"{file}: check opens HTML; a PDF's problems are what save() and lint() return")
    try:
        import axe_playwright_python  # type: ignore[import-untyped]  # (its axe.min.js; the package has no types)
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise InvalidError(f"check needs a browser: {INSTALL}") from None
    axe = files(axe_playwright_python).joinpath("axe.min.js").read_text(encoding="utf-8")
    found: dict[tuple[str, str], tuple[list[str], tuple[float, ...]]] = {}
    failed: set[Problem] = set()  # a script that fails, once however often
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Error as error:
            if "Executable doesn't exist" not in str(error):
                raise
            raise InvalidError(
                f"check needs its browser: playwright install chromium-headless-shell ({INSTALL})"
            ) from None
        for name, (width, height, scale) in VIEWPORTS.items():
            page = browser.new_page(
                viewport={"width": width, "height": height},
                device_scale_factor=scale,
                is_mobile=scale > 1,
                has_touch=scale > 1,
                reduced_motion="reduce",
                color_scheme="light",
            )
            page.route("**/*", _local)
            page.route_web_socket("**/*", _unanswered)  # `route` never sees a WebSocket
            where = [f"{file.name} at {name} width in light mode"]  # the mode walked now: a failure's place

            def fail(error: Error, where: list[str] = where) -> None:
                failed.add(Problem("a script failed", where[0], str(error)))

            page.on("pageerror", fail)
            page.add_init_script(path=SCRIPT)
            page.add_init_script(script=axe)
            _load(page, file)
            opened = "light"
            for mode in page.evaluate("() => tabardCheck.modes()"):
                if mode != opened:  # each mode afresh, as a reader whose system prefers it opens the file
                    page.emulate_media(color_scheme=mode)
                    _load(page, file)
                    opened = mode
                where[0] = f"{file.name} at {name} width in {mode} mode"
                page.evaluate("(mode) => tabardCheck.show(mode)", mode)
                page.evaluate(FRAMES)
                for place, state, (what, subject, size) in _walk(page, where[0]):
                    key = (f"{place}, {subject}" if subject else place, what)
                    states, most = found.get(key, ([], size))
                    found[key] = ([*states, state] if state not in states else states, max(most, size, key=_area))
            page.close()
        browser.close()
    problems = [Problem(what, place, _why(states, size)) for (place, what), (states, size) in found.items()]
    problems += uncovered_in(file.read_text(encoding="utf-8"), file.name)  # each shows in the reader's fallback font
    return Problems(sorted([*problems, *failed], key=str))


def _load(page: "Page", file: Path) -> None:
    """Open `file` in `page` and wait until its fonts and its scripts' first rendering updates are done."""
    page.goto(file.as_uri())
    page.evaluate("() => document.fonts.ready.then(() => true)")
    page.evaluate(FRAMES)


def _local(route: Any) -> None:  # a Playwright Route
    """Let the page load what it holds (its file, data, the files it makes itself) and nothing from elsewhere."""
    if route.request.url.startswith(("file:", "data:", "blob:")):
        route.continue_()
    else:
        route.abort()


def _unanswered(socket: Any) -> None:  # a Playwright WebSocketRoute
    """Close a WebSocket the page opens before it reaches anything."""
    socket.close()


def _walk(page: "Page", where: str) -> Iterator[tuple[str, str, _Found]]:
    """Each problem found on `page`, slide by slide in a deck: its place, the state it shows in, and what was found.

    Yields:
        Each, as found.
    """
    slides = page.evaluate("() => document.querySelectorAll('.slide').length")
    for number in range(1, slides + 1) if slides else (None,):
        at = where
        if number is not None:
            page.evaluate("(n) => { location.hash = `#${n}`; }", number)
            page.evaluate(FRAMES)
            at = f"{where}, slide {number}"
        measured = page.evaluate("() => [document.documentElement.clientWidth, tabardCheck.content(null)]")
        for text, _, over in _within(measured[1], (0.0, 0.0, measured[0], 0.0), across=True):
            yield at, STATES[0], ("text runs out of the window", text, over)
        # what moves is measured mid-way (a piece fading in is skipped as unseen): it must rest when asked
        for name in page.evaluate("() => tabardCheck.moving()"):
            yield at, STATES[0], ("an animation runs although the reader asks for less motion", repr(name), ())
        for found in _audit(page.evaluate("(i) => tabardCheck.audit(null, i)", IMPACTS)):
            yield at, STATES[0], found
        if number == 1:
            for view in VIEWS:
                toggle = page.locator(f'[data-action="{view}"]')
                toggle.click()
                page.evaluate(FRAMES)
                for found in _audit(page.evaluate("(i) => tabardCheck.audit(null, i)", IMPACTS)):
                    yield at, f"with {view} shown", found
                toggle.click()
        for index in range(page.evaluate("() => tabardCheck.diagrams().length")):
            yield from _diagram(page, at, index)


def _diagram(page: "Page", where: str, index: int) -> Iterator[tuple[str, str, _Found]]:
    """Each problem of the `index`-th diagram the reader sees, level by level, state by state.

    Yields:
        Each, with its place and state.
    """
    svg = page.evaluate_handle("(i) => tabardCheck.diagrams()[i]", index)
    name = page.evaluate("([svg, i]) => tabardCheck.named(svg, i)", [svg, index])
    around = svg.evaluate("(svg) => tabardCheck.content(svg)")
    for level, title in svg.evaluate("(svg) => tabardCheck.levels(svg)"):
        at = f"{where}, diagram {name!r}" + ("" if level == "0" else f", level {title!r}")
        svg.evaluate("(svg, level) => tabardCheck.open(svg, level)", level)
        page.evaluate(FRAMES)
        for state in STATES[:-1]:
            if state == STATES[1]:
                svg.evaluate("(svg) => tabardCheck.press(svg, 'export')")
            elif state == STATES[2]:
                svg.evaluate("(svg) => tabardCheck.press(svg, 'export')")  # the menu closed again
                svg.evaluate("(svg) => tabardCheck.press(svg, 'in')")
            elif state == STATES[3]:
                x, y = svg.evaluate("(svg) => tabardCheck.middle(svg)")
                page.mouse.move(x, y)
                page.mouse.down()
                page.mouse.move(x - PAN, y, steps=4)
                page.mouse.up()
            elif state == STATES[4]:
                svg.evaluate("(svg) => tabardCheck.press(svg, 'fit')")
            page.evaluate(FRAMES)
            shown = svg.evaluate("(svg) => tabardCheck.measure(svg)")
            for found in _judge(shown, around, fitted=state == STATES[4]):
                yield at, state, found
            for found in _audit(svg.evaluate("(svg, i) => tabardCheck.audit(svg, i)", IMPACTS)):
                yield at, state, found
        yield from _scenes(page, svg, at, around)
        for tip in range(svg.evaluate("(svg) => tabardCheck.tipped(svg)")):
            aimed = svg.evaluate("(svg, i) => tabardCheck.aim(svg, i)", tip)
            page.mouse.move(aimed["x"], aimed["y"])
            page.evaluate(FRAMES)
            shown = svg.evaluate("(svg) => tabardCheck.measure(svg)")
            for found in _tooltip(shown, aimed):
                yield at, STATES[5], found
            if tip == 0:  # axe once: the next tooltips differ in their words only, and a run walks the whole page
                for found in _audit(svg.evaluate("(svg, i) => tabardCheck.audit(svg, i)", IMPACTS)):
                    yield at, STATES[5], found
            page.mouse.move(0, 0)
        page.evaluate(FRAMES)


def _scenes(page: "Page", svg: Any, at: str, around: list[dict[str, Any]]) -> Iterator[tuple[str, str, _Found]]:
    """Each problem of the level `svg` shows, when it is told in scenes, in each of `SCENES`, fitted whole: while
    playing (then stopped, back at scene 1), at a middle scene and at its last, where the tooltips are walked next.

    Yields:
        Each, with its place and state.
    """
    told = svg.evaluate("(svg) => tabardCheck.told(svg)")
    if not told:
        return
    middle = told // 2 + 1
    steps = (["play"], ["stop"] + ["next"] * (middle - 1), ["next"] * (told - middle))
    for state, presses in zip(SCENES, steps, strict=True):
        for button in presses:
            svg.evaluate("(svg, name) => tabardCheck.press(svg, name)", button)
        page.evaluate(FRAMES)
        shown = svg.evaluate("(svg) => tabardCheck.measure(svg)")
        for found in _judge(shown, around, fitted=True):
            yield at, state, found
        for found in _audit(svg.evaluate("(svg, i) => tabardCheck.audit(svg, i)", IMPACTS)):
            yield at, state, found


def _judge(shown: dict[str, Any], around: list[dict[str, Any]], *, fitted: bool) -> Iterator[_Found]:
    """What is wrong with a diagram at one moment (`shown`, from `check.js`'s `measure`), the page around it `around`.

    Yields:
        Each problem its frame (`_frame`), its level (`_level`) and its download menu (`_menu`) show.
    """
    yield from _frame(shown, around)
    yield from _level(shown, fitted=fitted)
    yield from _menu(shown)


def _frame(shown: dict[str, Any], around: list[dict[str, Any]]) -> Iterator[_Found]:
    """What is wrong with a diagram's frame: the drawing, its bands and its caption.

    Yields:
        Two parts that overlap, a band over a node or a label, a band's line or a button out of its band, a part out
        of the window, a part over the page around it.
    """
    parts: dict[str, _Box] = {"drawing": shown["drawing"]}
    parts |= {name: band["box"] for name, band in shown["bands"].items()}
    if shown["caption"] is not None:
        parts["caption"] = shown["caption"]
    for (first, one), (second, other) in itertools.combinations(parts.items(), 2):
        if (size := shared(one, other)) is not None:
            yield f"the {first} and the {second} overlap", "", size
    for name, band in shown["bands"].items():
        for seen in shown["seen"]:
            if (size := shared(seen["box"], band["box"])) is not None:
                yield f"the {name} covers a node or a label", seen["name"], size
        for _, _, over in _within([{"name": "", "box": line} for line in band["lines"]], band["box"]):
            yield f"a line of the {name} runs out of its band", "", over
    toolbar = shown["bands"].get("toolbar")
    if toolbar is not None:
        for button, _, over in _within(shown["buttons"], toolbar["box"]):
            yield "a button runs out of the toolbar", button, over
    for name, box in parts.items():
        for _, _, over in _within([{"name": name, "box": box}], shown["window"], across=shown["scrolls"]):
            yield f"the {name} runs out of the window", "", over
        for thing in around:
            if (size := shared(box, thing["box"])) is not None:
                yield f"the {name} overlaps the page around it", thing["name"], size


def _level(shown: dict[str, Any], *, fitted: bool) -> Iterator[_Found]:
    """What is wrong with the level a diagram shows.

    Yields:
        Two nodes that overlap, a link's label over a node or another label, a text Mermaid placed over another or over
        a shape's edge, a line through a text's letters (`_crossings`), a node's text out of it, and once the level
        is `fitted` whole, a node the drawing cuts.
    """
    nodes, labels = shown["nodes"], shown["labels"]
    for one, other in itertools.combinations(nodes, 2):
        if (size := shared(one["box"], other["box"])) is not None:
            yield "two nodes overlap", f"nodes {one['name']!r} and {other['name']!r}", size
    for label in labels:
        for node in nodes:
            if (size := shared(label["box"], node["box"])) is not None:
                yield LABEL_ON_NODE, f"label {label['name']!r} on node {node['name']!r}", size
    for one, other in itertools.combinations(labels, 2):
        if (size := shared(one["box"], other["box"])) is not None:
            yield LABEL_ON_LABEL, f"labels {one['name']!r} and {other['name']!r}", size
    for drawn in shown["mermaid"]:  # what Mermaid placed: texts that meet each other or a shape's edge
        for one, other in itertools.combinations(drawn["words"], 2):
            if (size := meeting(one["outline"], other["outline"])) is not None:
                yield TEXT_ON_TEXT, f"texts {one['name']!r} and {other['name']!r}", size
        for word in drawn["words"]:
            for mark in drawn["marks"]:
                if (size := meeting(word["outline"], mark)) is not None and not within(word["outline"], mark):
                    yield TEXT_ON_EDGE, f"text {word['name']!r}", size
    yield from _crossings(shown)
    for node in nodes:
        for _, _, over in _within([{"name": "", "box": text} for text in node["texts"]], node["box"]):
            yield "a node's text runs out of it", f"node {node['name']!r}", over
        if fitted:
            for _, _, over in _within([node], shown["drawing"]):
                yield "the drawing cuts a node fitted whole", f"node {node['name']!r}", over


def _crossings(shown: dict[str, Any]) -> Iterator[_Found]:
    """Each line the level shown draws through a text's letters, unhidden, further than only touching (`EDGE`).

    Yields:
        The text, how far the line runs through it and the line's width.
    """
    for crossing in shown["crossings"]:
        if crossing["run"] > EDGE:
            yield LINE_ON_TEXT, f"text {crossing['name']!r}", (crossing["run"], crossing["width"])


def _menu(shown: dict[str, Any]) -> Iterator[_Found]:
    """What is wrong with the download button's menu, where it is open.

    Yields:
        The menu over its button, or out of the window.
    """
    if shown["menu"] is None:
        return
    if shown["download"] is not None and (size := shared(shown["menu"], shown["download"])) is not None:
        yield "the download menu covers its button", "", size
    for _, _, over in _within([{"name": "", "box": shown["menu"]}], shown["window"]):
        yield "the download menu runs out of the window", "", over


def _tooltip(shown: dict[str, Any], aimed: dict[str, Any]) -> Iterator[_Found]:
    """What is wrong with the tooltip shown for `aimed` (the element pointed at, from `check.js`'s `aim`).

    Yields:
        The tooltip over what it describes, or out of the window.
    """
    tip = shown["tooltip"]
    if tip is None:  # nothing shown: what covers the element is a problem of its own
        return
    subject = repr(aimed["name"])
    if (size := shared(tip, aimed["box"])) is not None:
        yield "the tooltip covers what it describes", subject, size
    for _, _, over in _within([{"name": "", "box": tip}], shown["window"]):
        yield "the tooltip runs out of the window", subject, over


def _audit(broken: list[list[str]]) -> Iterator[_Found]:
    """What axe-core found (`check.js`'s `audit`: each rule, impact, element and why) as problems.

    Yields:
        Each, about its element.
    """
    for rule, impact, element, why in broken:
        yield f"axe {rule} ({impact}): {why}", element, ()


def _within(things: list[dict[str, Any]], outer: _Box, *, across: bool = False) -> Iterator[_Found]:
    """Each of `things` (a name and a box) that runs out of `outer` by more than `EDGE`: across only with `across`.

    Yields:
        Its name, nothing, and how far it runs out.
    """
    for thing in things:
        left, top, right, bottom = thing["box"]
        sides = [outer[0] - left, right - outer[2]]
        sides += [] if across else [outer[1] - top, bottom - outer[3]]
        if max(sides) > EDGE:
            yield thing["name"], "", (max(sides),)


def _area(size: tuple[float, ...]) -> float:
    """How large a measure is: two lengths' product, one length, or none (nothing measured)."""
    return math.prod(size) if size else 0.0


def _why(states: list[str], size: tuple[float, ...]) -> str:
    """The states a problem shows in, and the most it measured.

    Returns:
        ``as first shown and fitted; 40 by 12 px shared``, ``...; 8 px out``, or the states alone.
    """
    named = states[0] if len(states) == 1 else f"{', '.join(states[:-1])} and {states[-1]}"
    if not size:
        return named
    measure = f"{size[0]:.0f} by {size[1]:.0f} px shared" if len(size) == 2 else f"{size[0]:.0f} px out"
    return f"{named}; {measure}"
