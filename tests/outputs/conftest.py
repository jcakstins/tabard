"""What the writers' tests share: reading a page as a browser does (html5lib, which implements the WHATWG parsing
algorithm and, strict, fails on every parse error), and the facts read from it; a PNG's alpha; the brand's colours; a
deck and a report holding every kind of block."""

import io
import re
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import cast

import html5lib
import pytest
from PIL import Image

import tabard as tb

SVG = "{http://www.w3.org/2000/svg}"
COLOR = re.compile(r"#[0-9A-Fa-f]{6}\b")


class Page:
    """An HTML page, parsed strictly: its elements, the text a reader gets, its stylesheet, its ids and links."""

    def __init__(self, path: Path) -> None:
        self.source = path.read_text(encoding="utf-8")
        parser = html5lib.HTMLParser(strict=True, namespaceHTMLElements=False)
        self.root: ElementTree.Element = parser.parse(self.source)

    def text(self, element: ElementTree.Element | None = None) -> str:
        """The text under `element` (the whole page by default) that is not a script or a stylesheet, its white space
        made single spaces."""
        parts: list[str] = []

        def walk(node: ElementTree.Element) -> None:
            if node.tag in ("script", "style"):
                return
            parts.append(node.text or "")
            for child in node:
                walk(child)
                parts.append(child.tail or "")

        walk(self.root if element is None else element)
        return " ".join("".join(parts).split())

    def all(self, tag: str) -> list[ElementTree.Element]:
        """Every element named `tag` (an HTML name, or an SVG one with its namespace)."""
        return list(self.root.iter(tag))

    def having(self, attribute: str, value: str) -> list[ElementTree.Element]:
        """Every element whose `attribute` holds the word `value`."""
        return [element for element in self.root.iter() if value in (element.get(attribute) or "").split()]

    @property
    def css(self) -> str:
        """The text of every stylesheet."""
        return "\n".join(element.text or "" for element in self.all("style"))

    @property
    def ids(self) -> list[str]:
        """Every id, in order, repeats kept."""
        return [element.get("id") or "" for element in self.root.iter() if element.get("id")]

    @property
    def addresses(self) -> list[str]:
        """Every address the page names: `src`, `href` (SVG's `xlink:href` too) and each CSS `url()`."""
        names = ("src", "href", "{http://www.w3.org/1999/xlink}href")
        found = [element.get(name) or "" for element in self.root.iter() for name in names if element.get(name)]
        return found + re.findall(r"url\(\s*([^)\s]+)\s*\)", self.css)

    @property
    def policy(self) -> dict[str, set[str]]:
        """The page's Content-Security-Policy: each directive and the sources it allows. Only a policy in the head
        before any stylesheet or script governs them, so one after them is no policy: empty."""
        for element in next(self.root.iter("head")):
            if element.tag in ("style", "script"):
                break
            if element.tag == "meta" and (element.get("http-equiv") or "").lower() == "content-security-policy":
                directives = (part.split() for part in (element.get("content") or "").split(";") if part.strip())
                return {name: set(sources) for name, *sources in directives}
        return {}


@pytest.fixture
def page():
    """`page(path)` is the HTML file at `path`, parsed strictly: a parse error fails the test."""
    return Page


@pytest.fixture
def alpha():
    """`alpha(png)` is how strongly the PNG `png` draws its most opaque pixel: its greatest alpha, 0 to 1."""

    def strongest(png: bytes) -> float:
        extrema = Image.open(io.BytesIO(png)).convert("RGBA").getchannel("A").getextrema()
        return cast(tuple[int, int], extrema)[1] / 255

    return strongest


class Labelled:
    """A figure that draws a line and a label."""

    def draw(
        self, brand: tb.Brand, mode: str, medium: str, width_pt: float, height_pt: float | None = None
    ) -> tb.Drawing:
        return tb.Drawing(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_pt}pt" height="60pt">'
            '<path d="M0 30H100" stroke="black"/><text x="0" y="20" font-size="14">Sorting desk</text></svg>'
        )


PHOTO = Path(__file__).with_name("photo.svg")


@pytest.fixture(scope="session")
def a_deck():
    """`a_deck(brand=None)` is a deck in every kind of layout and block: metrics, Markdown with a heading, a list and
    links, a table, cards, a note, code, a figure beside text, a photo, notes."""

    def make(brand: tb.Brand | None = None) -> tb.Deck:
        deck = tb.Deck("Harbour pilots", author="Harbour office", date="November 2026", brand=brand)
        deck.slide("The winter plan", layout="cover", subtitle="Every berth working", notes="Welcome **everyone**.")
        deck.slide("Where we stand", layout="chapter")
        deck.slide(
            "Pilot hours are back to plan",
            layout="numbers",
            numbers=tb.metrics(tb.metric("412", "boardings", change="+12"), tb.metric("97 %", "on time")),
            source="Harbour log, October",
        )
        deck.slide(
            "Launches carry the gain",
            "## Launches {#launches}\n\n- the second launch\n- a *night* crew\n\nRead [the log](https://example.test/log).",
            tb.note("Tides close the inner berth twice a week.", kind="danger", title="Tides"),
        )
        deck.slide(
            "Berths by month",
            tb.table([{"Berth": "North", "Calls": 140}, {"Berth": "South", "Calls": 96}], caption="Calls per berth"),
        )
        deck.slide(
            "Three crews",
            tb.columns(tb.card("Day", "Two pilots."), tb.card("Night", "One pilot."), "Back to [launches](#launches)."),
        )
        deck.slide("Tides decide the schedule", tb.figure(Labelled(), caption="The route"), "Board before high water.")
        deck.slide("Run it", "```\nschedule --tide high\n```", notes="Show the `schedule` output.")
        deck.slide(
            "The harbour at dusk",
            layout="quote-photo",
            quote="Words the pilots said.",
            who="Amira, a pilot",
            photo=tb.image(PHOTO, alt="A harbour at dusk"),
        )
        deck.slide("We hire a third pilot by January.")
        deck.slide("Questions?", layout="end")
        return deck

    return make


@pytest.fixture(scope="session")
def a_document():
    """`a_document(brand=None)` is a document of fixed pages in every kind of area tabard's own page layouts have: a
    business card's front and back (a ground of the kit's colour), a badge (filled bands), a certificate (text of the
    layout's own, the document's facts, art lines) and a postcard (a picture), each scaled to A5 across."""

    def make(brand: tb.Brand | None = None) -> tb.Document:
        document = tb.Document("Harbour pilots", date="November 2026", brand=brand, format="a5 landscape")
        document.page(layout="card-front", name="Amira Hale", role="Pilot", contact="+44 117 496 0123  \nahale.example")
        document.page(layout="card-back", company="Harbour office", line="harbour.example")
        document.page(layout="badge", event="Pilot days", name="Amira Hale", role="Pilot", ticket="Speaker")
        document.page(layout="certificate", recipient="Amira Hale", reason="for the winter pilotage", signer="Joe Hale")
        document.page(layout="postcard", picture=tb.image(PHOTO, alt="A harbour at dusk"), caption="The harbour")
        return document

    return make


@pytest.fixture(scope="session")
def a_report():
    """`a_report(brand=None, plain=True)` is a report holding every kind of block: metrics, a note, headings with an id
    and a link to it, lists, a table, cards in columns, code, a quote, a figure and an image."""

    def make(brand: tb.Brand | Path | None = None, *, plain: bool = True) -> tb.Report:
        report = tb.Report(
            "Harbour review",
            subtitle="The winter quarter",
            author="Harbour office",
            date="2026",
            brand=brand,
            plain=plain,
        )
        report.add(
            tb.metrics(tb.metric("412", "boardings", change="+12"), tb.metric("97 %", "on time")),
            tb.note("Tides close the inner berth twice a week.", kind="danger", title="Tides"),
            "## Launches {#launches}",
            "The **second** launch carried the gain; see [the log](https://example.test/log).",
            "1. first berth\n2. second berth\n\n- day crew\n- night crew",
            tb.table([{"Berth": "North", "Calls": 140}, {"Berth": "South", "Calls": 96}], caption="Calls per berth"),
            tb.columns(tb.card("Day", "Two pilots."), tb.card("Night", "One pilot.")),
            "```\nschedule --tide high\n```",
            "> Words the pilots said.",
            tb.figure(Labelled(), caption="The route"),
            tb.image(PHOTO, alt="A harbour at dusk", caption="The harbour"),
            "Back to [launches](#launches).",
        )
        return report

    return make


@pytest.fixture(scope="session")
def a_letter():
    """`a_letter(brand=None)` is the built-in `letter`: its address, reference and sender placed, its text (an image
    among it) running on to later pages."""

    def make(brand: tb.Brand | Path | None = None) -> tb.Report:
        letter = tb.Report("Berth fees for 2027", date="4 December 2026", brand=brand, layout="letter")
        letter.place(address="Ms A Reed  \nHarbour Ltd", reference="Our ref: B-12", sender="Harbour office")
        letter.add("Dear Ms Reed,", "The fees for next year. " * 300, tb.image(PHOTO, alt="The berth"), "Yours,")
        return letter

    return make


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@pytest.fixture(scope="session")
def word_look():
    """`word_look(styles, paragraph, run)` is how Word shows `run` of `paragraph`, the styles part `styles` given
    (ECMA-376 Part 1, 17.7.2): what the styles give it (the document's defaults; the paragraph's style, the default
    one without a `w:pStyle`, after each it is based on; the run's character style after its bases) and what the run
    says itself, each a property's last value: font, bold and italic (as said, not toggled: no style here is bold or
    italic under another that is), colour, size, underline."""

    def chain(by_id: dict[str, ElementTree.Element], style_id: str) -> list[ElementTree.Element | None]:
        found: list[ElementTree.Element | None] = []
        while style_id:
            style = by_id[style_id]
            found.insert(0, style.find(f"{W}rPr"))
            style_id = next((based.attrib[f"{W}val"] for based in style.iterfind(f"{W}basedOn")), "")
        return found

    def look(layers: list[ElementTree.Element | None]) -> dict[str, object]:
        shown: dict[str, object] = {}
        for layer in (layer for layer in layers if layer is not None):
            for element in layer:
                name, said = element.tag[len(W) :], element.get(f"{W}val")
                if name == "rFonts":
                    shown[name] = element.attrib[f"{W}ascii"]
                elif name in ("b", "i"):
                    shown[name] = said not in ("0", "false")
                elif name in ("color", "sz", "u"):
                    shown[name] = said
        return shown

    def resolve(
        styles: ElementTree.Element, paragraph: ElementTree.Element, run: ElementTree.Element
    ) -> tuple[dict[str, object], dict[str, object]]:
        by_id = {style.attrib[f"{W}styleId"]: style for style in styles.iter(f"{W}style")}
        default = next(style.attrib[f"{W}styleId"] for style in by_id.values() if style.get(f"{W}default") == "1")
        named = next((style.attrib[f"{W}val"] for style in paragraph.iterfind(f"{W}pPr/{W}pStyle")), default)
        character = next((style.attrib[f"{W}val"] for style in run.iterfind(f"{W}rPr/{W}rStyle")), "")
        given = [styles.find(f"{W}docDefaults/{W}rPrDefault/{W}rPr"), *chain(by_id, named), *chain(by_id, character)]
        return look(given), look([run.find(f"{W}rPr")])

    return resolve
