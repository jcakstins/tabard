"""`embed`: a figure as live HTML for another site's page, through its public contract. What a browser does with it
(both modes, a host's strict policy, the first view) is checked in a browser by `tools/check_html.py`."""

import base64
import hashlib
import itertools
from html.parser import HTMLParser

import pytest

import tabard as tb
from tabard import InvalidError

BRAND = tb.Brand.load("tabard")


def diagram() -> tb.Diagram:
    g = tb.Diagram("Returns")
    g.link(g.add("Return box", icon="inbox", tooltip="Open all night"), g.add("Sorting"))
    return g


class Elements(HTMLParser):
    """Every element's attributes, and the text of each script and style element, as a browser reads them."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=False)
        self.started: list[tuple[str, dict[str, str | None]]] = []
        self.texts: dict[str, list[str]] = {"script": [], "style": []}
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.started.append((tag, dict(attrs)))
        if tag in self.texts:
            self.texts[tag].append("")

    def handle_data(self, data: str) -> None:
        if self.cdata_elem in self.texts:  # inside a script or a style: its text, perhaps in pieces
            self.texts[self.cdata_elem][-1] += data


def sha256(text: str) -> str:
    return f"'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'"


@pytest.mark.parametrize(
    ("options", "modes", "follows"),
    [
        pytest.param({}, ["light"], None, id="default-light-whatever-the-system-prefers"),
        pytest.param({"mode": "dark"}, ["dark"], None, id="dark-always"),
        pytest.param({"mode": "auto"}, ["light", "dark"], "prefers-color-scheme", id="auto-the-system-decides"),
        pytest.param({"theme": '[data-theme="dark"]'}, ["light", "dark"], "data-theme", id="theme-the-host-decides"),
    ],
)
def test_the_fragment_shows_the_mode_asked_for_or_the_one_its_host_or_reader_chooses(options, modes, follows):
    part = tb.embed(diagram(), width=540, brand=BRAND, **options)
    elements = Elements(part.html)
    assert [attrs["data-mode"] for _, attrs in elements.started if "data-mode" in attrs] == modes
    style = "".join(elements.texts["style"])
    for switch in ("prefers-color-scheme", "data-theme"):
        assert (switch in style) is (switch == follows)


def test_the_fragment_holds_the_drawing_in_each_of_the_brand_s_modes_with_ids_of_its_own():
    part = tb.embed(diagram(), width=540, brand=BRAND, mode="auto")
    elements = Elements(part.html).started
    modes = [attrs["data-mode"] for _, attrs in elements if "data-mode" in attrs]
    assert modes == list(BRAND.modes)
    ids = [attrs["id"] for _, attrs in elements if "id" in attrs]
    assert len(ids) == len(set(ids))
    assert part.problems == ()


def test_the_policy_sources_are_the_hashes_of_the_fragment_s_scripts_and_styles():
    part = tb.embed(diagram(), width=540, brand=BRAND)
    texts = Elements(part.html).texts
    assert texts["script"]
    assert texts["style"]
    for kind, found in texts.items():
        assert set(part.csp[f"{kind}-src"].split()) == {sha256(text) for text in found}
    assert part.csp["font-src"] == "data:"
    assert part.csp["img-src"] == "data:"


@pytest.mark.parametrize(
    ("fonts", "faces"),
    [
        pytest.param("embedded", True, id="embedded-the-fonts-travel-inside"),
        pytest.param("host", False, id="host-no-font-face-the-host-serves-them"),
    ],
)
def test_the_fonts_travel_inside_unless_the_host_serves_them(fonts, faces):
    part = tb.embed(diagram(), width=540, brand=BRAND, fonts=fonts)
    elements = Elements(part.html)
    assert ("@font-face" in "".join(elements.texts["style"])) is faces
    assert ("font-src" in part.csp) is faces
    assert part.csp.get("connect-src") == (None if faces else "'self'"), "a download fetches the host's fonts"
    family = BRAND.font("body").family
    assert any(family in (attrs.get("font-family") or "") for _, attrs in elements.started)


def test_a_nonce_is_on_every_script_and_style_and_is_the_policy_s_source():
    part = tb.embed(diagram(), width=540, brand=BRAND, nonce="r4nd0m+/=")
    marked = [attrs.get("nonce") for tag, attrs in Elements(part.html).started if tag in ("script", "style")]
    assert marked
    assert set(marked) == {"r4nd0m+/="}
    assert part.csp["script-src"] == part.csp["style-src"] == "'nonce-r4nd0m+/='"


@pytest.mark.parametrize("view", ["readable", "fit"])
def test_no_element_carries_a_style_attribute_a_strict_policy_would_refuse(view):
    g = diagram()
    top = tb.Diagram("Top")
    top.link(top.add("Hub", inside=g), top.add("Store"))  # a level: its breadcrumb
    part = tb.embed(top, width=540, brand=BRAND, view=view)
    assert [tag for tag, attrs in Elements(part.html).started if "style" in attrs] == []


def test_a_diagram_too_wide_for_its_width_has_its_problem_once():
    g = tb.Diagram("Long", flow="right")
    nodes = [g.add(f"Step number {index}") for index in range(12)]
    for before, after in itertools.pairwise(nodes):
        g.link(before, after)
    [problem] = tb.embed(g, width=200, brand=BRAND).problems
    assert problem.what == "text set below the minimum size"


@pytest.mark.parametrize(
    ("argument", "value", "named"),
    [
        pytest.param("width", 0, "width", id="width-zero"),
        pytest.param("view", "corner", "view", id="view-unknown"),
        pytest.param("theme", "html { color: red", "theme", id="theme-ends-the-rule"),
        pytest.param("theme", "  ", "theme", id="theme-blank"),
        pytest.param("nonce", 'a" onload="x', "nonce", id="nonce-not-base64"),
        pytest.param("fonts", "cdn", "fonts", id="fonts-unknown"),
        pytest.param("mode", "sepia", "mode", id="mode-unknown"),
    ],
)
def test_a_wrong_argument_is_refused_naming_it(argument, value, named):
    arguments = {"width": 540.0, argument: value}
    with pytest.raises(InvalidError, match=named):
        tb.embed(diagram(), brand=BRAND, **arguments)


def test_a_mode_beside_a_theme_is_refused_as_the_host_decides():
    with pytest.raises(InvalidError, match="mode"):
        tb.embed(diagram(), width=540, brand=BRAND, theme='[data-theme="dark"]', mode="auto")
