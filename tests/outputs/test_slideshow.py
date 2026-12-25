"""A deck saved as HTML (`Deck.save("x.html")`), read as a browser reads it: it parses without an error, ids are unique,
every slide is there in each of the brand's modes with a text copy of what it says and its notes, it loads nothing from
the network, the motion stops for a reader who asks for less, only the brand's colours are used, and user text stays
text.

Oracle: html5lib, strict (the WHATWG parsing algorithm; every parse error fails).
"""

import hashlib
import json
import re
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import altair as alt
import pytest

import tabard as tb
from tabard.engine import chart_scripts

SVG = "{http://www.w3.org/2000/svg}"


class Labelled:
    """A figure that draws a label, with a marker that has an id of its own and a reference to it."""

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        return tb.Drawing(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="60pt">'
            '<defs><marker id="tip"><path d="M0 0L4 2L0 4z"/></marker></defs>'
            '<path d="M0 30H100" stroke="black" marker-end="url(#tip)"/>'
            '<text x="0" y="20" font-size="14">Sorting desk</text></svg>'
        )


def a_deck(brand: tb.Brand | None = None) -> tb.Deck:
    """A deck in several layouts, a figure on two slides (the same id inside each), links, and notes."""
    deck = tb.Deck("Harbour pilots", author="Harbour office", date="November 2026", brand=brand)
    deck.slide("The winter plan", layout="cover", subtitle="Every berth working", notes="Welcome everyone.")
    deck.slide("Where we stand", layout="chapter")
    deck.slide(
        "Pilot hours are back to plan",
        tb.metrics(tb.metric("412", "boardings"), tb.metric("97 %", "on time")),
        "## Launches {#launches}\n\nMost of the gain came from [the second launch](#launches).",
        notes="Thank the **launch crew**.",
    )
    deck.slide("Tides decide the schedule", tb.figure(Labelled(), caption="The route"), "Board before high water.")
    deck.slide("The same route again", Labelled())
    deck.slide("Ask the office", "Write to [the office](https://example.test/office).")
    deck.slide(
        "The harbour at dusk",
        layout="quote-photo",
        quote="Words the pilots said.",
        who="Amira, a pilot",
        photo=tb.image(Path(__file__).with_name("photo.svg"), alt="A harbour at dusk"),
    )
    deck.slide("We hire a third pilot by January.")
    deck.slide("Questions?", layout="end")
    return deck


SLIDES = 9
WORDS = [
    "Harbour pilots", "The winter plan", "Every berth working", "Harbour office", "November 2026", "Welcome everyone.",
    "Where we stand", "Pilot hours are back to plan", "412", "boardings", "97 %", "on time", "Launches",
    "the second launch", "launch crew", "Tides decide the schedule", "Sorting desk", "The route",
    "Board before high water.", "the office", "The harbour at dusk", "Words the pilots said.", "Amira, a pilot",
    "A harbour at dusk", "We hire a third pilot by January.", "Questions?",
]  # fmt: skip


@pytest.fixture
def saved(tmp_path, page):
    """The every-slide deck saved as HTML, parsed."""
    assert a_deck().save(tmp_path / "deck.html") == []
    return page(tmp_path / "deck.html")


def test_the_page_parses_and_its_ids_are_unique(saved):
    ids = saved.ids
    assert ids
    assert sorted(name for name in set(ids) if ids.count(name) > 1) == []


def test_every_reference_inside_a_slide_names_an_id_of_the_page(saved):
    references = [found for value in saved.addresses for found in re.findall(r"^#(.+)$", value)]
    references += [found for value in saved.source.split() for found in re.findall(r"url\(#([^)]+)\)", value)]
    assert references
    assert set(references) <= set(saved.ids)


def test_each_slide_is_a_section_with_its_layers_in_each_mode(saved):
    sections = saved.having("class", "slide")
    assert [section.get("aria-label") for section in sections] == [f"{n} of {SLIDES}" for n in range(1, SLIDES + 1)]
    for section in sections:
        light, dark = (
            [layer for wrapper in section.iter() if f"for-{mode}" in (wrapper.get("class") or "").split()
             for layer in wrapper]
            for mode in ("light", "dark")
        )  # fmt: skip
        assert len(light) == len(dark) >= 2  # the ground and at least the title
        assert all("layer" in (layer.get("class") or "").split() for layer in light + dark)


def test_a_figure_on_a_slide_is_drawn_inline_so_its_text_takes_the_pages_fonts(saved):
    svg, xlink = "{http://www.w3.org/2000/svg}", "{http://www.w3.org/1999/xlink}"
    frames = saved.having("class", "frame")
    texts = ["".join(text.itertext()) for frame in frames for text in frame.iter(f"{svg}text")]
    assert texts.count("Sorting desk") == 2 * 2  # two slides, each drawn in two modes, in the layer of its piece
    pictures = [image.get(f"{xlink}href") or image.get("href") or "" for image in saved.all(f"{svg}image")]
    assert [picture for picture in pictures if picture.startswith("data:image/svg+xml")] == []


def test_a_glyph_drawn_on_many_slides_is_outlined_once(saved):
    symbols = [
        "".join(ElementTree.tostring(part, encoding="unicode") for part in symbol)
        for symbol in saved.all("{http://www.w3.org/2000/svg}symbol")
    ]
    assert symbols, "the slides' text is drawn from outlines"
    assert len(symbols) == len(set(symbols))


def families_of(saved) -> set[str]:
    """The font families the page carries files of, by its @font-face rules."""
    return set(re.findall(r'@font-face \{ font-family: "([^"]+)"', saved.css))


@pytest.mark.parametrize(
    ("notes", "mono"),
    [
        pytest.param("Thank the crew.", False, id="no code in the notes: no code font"),
        pytest.param("Run `make` first.", True, id="code in a note: the code font"),
    ],
)
def test_the_page_carries_only_the_fonts_its_text_is_shown_in(notes, mono, tmp_path, page):
    brand = tb.Brand.load()
    deck = tb.Deck("Fonts")
    deck.slide("A slide", "Some words.", notes=notes)
    deck.save(tmp_path / "deck.html")
    families = families_of(page(tmp_path / "deck.html"))
    assert brand.font("body").family in families
    assert (brand.font("mono").family in families) == mono


def test_every_word_and_note_is_in_the_page(saved):
    text = saved.text()
    assert [words for words in WORDS if words not in text] == []


CONTROLS = [
    pytest.param("first", "First slide", "Home", "Home", id="first"),
    pytest.param("previous", "Previous slide", "\u2190", "ArrowLeft", id="previous"),
    pytest.param("next", "Next slide", "\u2192", "ArrowRight", id="next"),
    pytest.param("overview", "All slides", "O", "O", id="overview"),
    pytest.param("notes", "Speaker notes", "N", "N", id="notes"),
    pytest.param("mode", "Dark mode", "D", "D", id="mode"),
    pytest.param("full", "Full screen", "F", "F", id="full"),
]


@pytest.mark.parametrize(("action", "name", "shown", "key"), CONTROLS)
def test_a_control_is_an_icon_named_for_screen_readers_with_its_key_in_its_tooltip(action, name, shown, key, saved):
    [button] = [each for each in saved.all("button") if each.get("data-action") == action]
    assert button.get("aria-label") == name
    assert button.get("title") == f"{name} ({shown})"
    assert button.get("aria-keyshortcuts") == key
    assert len(list(button.iter(f"{SVG}svg"))) == 1
    assert saved.text(button) == ""  # an icon, no words


def test_the_slide_number_is_the_only_text_of_the_bar(saved):
    [bar] = saved.having("class", "controls")
    assert saved.text(bar) == f"1 / {SLIDES}"


def test_the_overview_has_one_named_button_for_each_slide(saved):
    names = [button.get("aria-label") for button in saved.having("class", "pick")]
    assert names[:3] == ["Slide 1: The winter plan", "Slide 2: Where we stand", "Slide 3: Pilot hours are back to plan"]
    assert len(names) == SLIDES


def test_the_drawings_are_hidden_from_readers_who_get_the_text_copy(saved):
    frames = saved.having("class", "frame")
    assert len(frames) == SLIDES
    assert {frame.get("aria-hidden") for frame in frames} == {"true"}
    assert len(saved.having("class", "copy")) == SLIDES + 1  # one per slide and the deck's title


def test_a_slide_s_table_has_no_download_link(tmp_path, page):
    deck = tb.Deck("Ledger")
    deck.slide("Ledger lines", tb.table([{"Item": "Paper", "Amount": "12"}], caption="Ledger lines"))
    deck.save(tmp_path / "deck.html")
    assert not page(tmp_path / "deck.html").having("class", "download")  # a slide's table is part of its picture


def test_the_page_loads_nothing_from_the_network(saved):
    assert [address for address in saved.addresses if not address.startswith(("#", "data:"))] == [
        "https://example.test/office"
    ]
    assert "<script src" not in saved.source
    assert "<link" not in saved.source
    # nor can a picture's CSS make it: the page's policy lets it load only its own text and data: URIs
    assert saved.policy["default-src"] == {"'none'"}
    assert set().union(*saved.policy.values()) <= {"'none'", "'unsafe-inline'", "'unsafe-eval'", "data:"}


@pytest.mark.parametrize(
    ("mode", "root"),
    [pytest.param(None, None, id="the reader's own setting"), pytest.param("dark", "dark", id="dark as asked")],
)
def test_the_page_opens_in_the_mode_asked_for(mode, root, tmp_path, page):
    a_deck().save(tmp_path / "deck.html", mode=mode)
    assert page(tmp_path / "deck.html").root.get("data-mode") == root


@pytest.mark.parametrize(("mode", "other"), [("light", "dark"), ("dark", "light")])
def test_a_mode_asked_for_is_the_only_one_the_slides_carry(mode, other, tmp_path, page):
    a_deck().save(tmp_path / "deck.html", mode=mode)
    saved = page(tmp_path / "deck.html")
    assert len(saved.having("class", f"for-{mode}")) == SLIDES
    assert saved.having("class", f"for-{other}") == []
    assert "mode" not in {button.get("data-action") for button in saved.all("button")}
    assert "prefers-color-scheme: dark" not in saved.css
    assert tb.Brand.load().color("background", other) not in saved.css.upper()


def test_light_and_dark_say_the_same(tmp_path, page):
    deck = a_deck()
    deck.save(tmp_path / "light.html", mode="light")
    deck.save(tmp_path / "dark.html", mode="dark")
    assert page(tmp_path / "light.html").text() == page(tmp_path / "dark.html").text()


def test_a_light_only_kit_gives_light_slides_without_a_switch(tmp_path, page, light_only_kit):
    a_deck(tb.Brand.load(light_only_kit(tmp_path / "kit"))).save(tmp_path / "deck.html")
    saved = page(tmp_path / "deck.html")
    assert saved.having("class", "for-dark") == []
    assert len(saved.having("class", "for-light")) == SLIDES
    assert "mode" not in {button.get("data-action") for button in saved.all("button")}


def test_every_colour_of_the_stylesheet_is_the_brands(tmp_path, page, colors_of, light_only_kit):
    kit = tb.Brand.load(light_only_kit(tmp_path / "fernhill"))
    for name, brand in {"theme": tb.Brand.load(), "kit": kit}.items():
        a_deck(brand).save(tmp_path / f"{name}.html")
        used = {color.upper() for color in re.findall(r"#[0-9A-Fa-f]{6}\b", page(tmp_path / f"{name}.html").css)}
        assert used
        assert used <= colors_of(brand), name


def test_the_same_deck_gives_the_same_bytes(tmp_path):
    a_deck().save(tmp_path / "one.html")
    a_deck().save(tmp_path / "two.html")
    digests = {hashlib.sha256((tmp_path / f"{name}.html").read_bytes()).hexdigest() for name in ("one", "two")}
    assert len(digests) == 1


HOSTILE = "</script><script>alert(1)</script> <b>bold</b> \" ' & <!--"


def test_user_text_stays_text(tmp_path, page):
    deck = tb.Deck(HOSTILE)
    deck.slide(HOSTILE, HOSTILE.replace("<", "\\<"), notes=HOSTILE)
    deck.save(tmp_path / "deck.html")
    saved = page(tmp_path / "deck.html")
    # the page's <title>, the deck's title, the slide's title, its text and its notes
    assert saved.text().count(" ".join(HOSTILE.split())) == 5
    assert saved.all("b") == []
    assert len(saved.all("script")) == 2  # the deck's own: the switch and the slideshow


SVG_OPEN = '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="60" viewBox="0 0 100 60"'
RUN = "document.title='tabard-ran'"
SCRIPTED = {
    "a script in no namespace": f'{SVG_OPEN}><script xmlns="">{RUN}</script><rect width="9" height="9"/></svg>',
    "a script in capitals": f"{SVG_OPEN}><SCRIPT>{RUN}</SCRIPT><rect width='9' height='9'/></svg>",
    "an event attribute in capitals": f'{SVG_OPEN} ONLOAD="{RUN}"><rect width="9" height="9"/></svg>',
    "an event attribute in capitals on a picture": (
        f'{SVG_OPEN}><image href="data:image/png;base64,AA" width="5" height="5" ONERROR="{RUN}"/></svg>'
    ),
    "an HTML element in no namespace, then a frame": (
        f'{SVG_OPEN}><p xmlns=""/><iframe xmlns="" srcdoc="&lt;script&gt;{RUN}&lt;/script&gt;"/></svg>'
    ),
    "an HTML element's name in SVG, then a frame": (
        f'{SVG_OPEN}><p/><iframe srcdoc="&lt;script&gt;{RUN}&lt;/script&gt;"/></svg>'
    ),
}


@pytest.mark.parametrize("svg", SCRIPTED.values(), ids=SCRIPTED.keys())
def test_a_picture_brings_its_drawing_and_never_a_script(tmp_path, page, svg):
    """An SVG picture is drawn inline, as the browser parses the page: only SVG's own drawing comes in."""
    picture = tmp_path / "picture.svg"
    picture.write_text(svg, encoding="utf-8")
    deck = tb.Deck("Pictures")
    deck.slide("A picture", tb.image(picture, alt="A picture"))
    deck.save(tmp_path / "deck.html")
    saved = page(tmp_path / "deck.html")
    assert "tabard-ran" not in saved.source
    assert len(saved.all("script")) == 2  # the deck's own: the switch and the slideshow


def test_a_kits_art_and_a_filled_area_reach_the_page(tmp_path, page, light_only_kit):
    layout = (
        'format = 1\ndescription = "A band of art behind a filled panel."\ngrid = ["panel"]\n'
        '[[art]]\nshape = "rect"\ncolor = "#C8D2DC"\nbox = [0, 0.4, 1, 0.2]\n'
        '[areas.panel]\ntakes = "text"\nfill = "sunken"\n'
    )
    kit = light_only_kit(tmp_path / "kit", **{".tabard/layouts/band.toml": layout})
    deck = tb.Deck("Band", brand=tb.Brand.load(kit))
    deck.slide("A band", layout="band", panel="Set on a filled panel.")
    assert deck.save(tmp_path / "band.html") == []
    saved = page(tmp_path / "band.html")
    assert "Set on a filled panel." in saved.text()
    assert "#c8d2dc" in saved.source.lower(), "the art is drawn in its own colour, inline"


SHIPS = [{"quay": "North quay", "ships": 140}, {"quay": HOSTILE, "ships": 272}]


def test_a_chart_on_a_slide_comes_alive_in_its_layer_with_its_scripts_once(tmp_path, page):
    """A chart is drawn inline in its piece's layer, carrying its spec; the page carries the scripts the static chart
    was drawn with once, takes the pointer only on the chart, and loads nothing."""
    chart = alt.Chart(alt.Data(values=SHIPS)).mark_bar().encode(x="ships:Q", y="quay:N", tooltip=["ships:Q"])
    deck = tb.Deck("Ships")
    deck.slide("Ships per quay", chart)
    deck.slide("Again, beside its point", chart, "South takes most.")
    assert deck.save(tmp_path / "deck.html") == []
    saved = page(tmp_path / "deck.html")
    live = saved.having("data-live", "vega-lite")
    assert len(live) == 2 * 2  # two slides, two modes
    for drawing in live:
        [metadata] = drawing.iter(f"{SVG}metadata")
        assert json.loads(metadata.text or "")["data"]["values"] == SHIPS
    sources = [element.text for element in saved.all("script")]
    assert [sources.count(source) for source in chart_scripts()] == [1, 1, 1]
    assert saved.all("b") == []
    assert re.search(r"\.layer \{[^}]*pointer-events: none", saved.css)
    assert re.search(r"\.layer \[data-live\] \{[^}]*pointer-events: auto", saved.css)
    assert [address for address in saved.addresses if not address.startswith(("#", "data:"))] == []


def test_maths_in_a_figures_caption_is_its_source_in_the_text_copy(tmp_path):
    deck = tb.Deck("Harbour pilots")
    deck.slide("Tides", tb.figure(Labelled(), caption="Stops at $10^(-4)$ in the dry."))
    deck.save(tmp_path / "d.html")
    html = (tmp_path / "d.html").read_text(encoding="utf-8")
    assert '<figcaption>Stops at <span class="math-source">10^(-4)</span> in the dry.</figcaption>' in html
