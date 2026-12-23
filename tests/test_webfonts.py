"""`webfonts`: every HTML and SVG output carries the brand's fonts cut down to what it shows, as WOFF2, and loses no
glyph it draws. The oracle of a font's characters is its own cmap (`engine.font_characters`); of what a page shows,
its text as an HTML parser reads it (`missing_glyphs`)."""

import base64
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import tabard as tb
from tabard import engine
from tabard.webfonts import font_faces, missing_glyphs

BRAND = tb.Brand.load("tabard")
WORDS = "Café crème – naïve façade → 42 µm"
"""Text with characters beyond ASCII, which the built-in theme's fonts draw."""
FACE = re.compile(r"@font-face\s*\{[^}]*\}")
SOURCE = re.compile(r"url\(data:(font/[\w+-]+);base64,")


def diagram() -> tb.Diagram:
    inner = tb.Diagram("Inside the hall")
    inner.add("Kiosk", tooltip="Open till dawn – ½ price")
    g = tb.Diagram(f"Hall {WORDS}", note="Seen from the quay")
    g.link(g.add("Ticket desk", tooltip="Pay here → board"), g.add("Hall", inside=inner), "walks")
    return g


def report_html(folder: Path, **options: Any) -> str:
    report = tb.Report(f"Harbour {WORDS}")
    report.add(f"## Arrivals\n\nEvery ferry {WORDS}, with `code` too.", tb.figure(diagram(), caption="The hall"))
    report.save(folder / "report.html", **options)
    return (folder / "report.html").read_text(encoding="utf-8")


def deck_html(folder: Path, **options: Any) -> str:
    deck = tb.Deck(f"Harbour {WORDS}")
    deck.slide("The hall", diagram(), notes=f"Say {WORDS}")
    deck.save(folder / "deck.html", **options)
    return (folder / "deck.html").read_text(encoding="utf-8")


def document_html(folder: Path, **options: Any) -> str:
    cards = tb.Document("Cards")
    cards.page(layout="card-front", name="Zoë Brontë", role=f"Harbour {WORDS}")
    cards.save(folder / "cards.html", **options)
    return (folder / "cards.html").read_text(encoding="utf-8")


def embed_html(_: Path) -> str:
    return tb.embed(diagram(), width=540, brand=BRAND).html


def report_svg(folder: Path) -> str:
    report = tb.Report(f"Harbour {WORDS}")
    report.add(tb.figure(diagram(), caption=WORDS))
    report.save(folder / "report.svg")
    return "".join(path.read_text(encoding="utf-8") for path in sorted(folder.glob("report*.svg")))


def diagram_svg(folder: Path) -> str:
    diagram().save(folder / "diagram.svg", brand=BRAND)
    return (folder / "diagram.svg").read_text(encoding="utf-8")


MERMAID = f"flowchart LR\n  a[Ticket desk] -->|walks| b[Hall {WORDS}]\n  b --> c[Kiosk – ½ price]"
"""A Mermaid flowchart: Mermaid sets its text through a style sheet, not attributes."""


def mermaid_embed(_: Path) -> str:
    return tb.embed(tb.Diagram.from_mermaid(MERMAID), width=540, brand=BRAND).html


def mermaid_svg(folder: Path) -> str:
    tb.Diagram.from_mermaid(MERMAID).save(folder / "mermaid.svg", brand=BRAND)
    return (folder / "mermaid.svg").read_text(encoding="utf-8")


OUTPUTS: dict[str, Callable[[Path], str]] = {
    "mermaid-embed": mermaid_embed,
    "mermaid-svg": mermaid_svg,
    "report-html": report_html,
    "deck-html": deck_html,
    "document-html": document_html,
    "embed": embed_html,
    "report-svg": report_svg,
    "diagram-svg": diagram_svg,
}


@pytest.mark.parametrize("make", OUTPUTS.values(), ids=OUTPUTS.keys())
def test_every_output_carries_its_fonts_as_woff2_drawing_every_character_it_shows(make, tmp_path):
    page = make(tmp_path)
    faces = FACE.findall(page)
    assert faces
    assert {SOURCE.search(face)[1] for face in faces} == {"font/woff2"}  # type: ignore[index]
    assert missing_glyphs(page) == ""
    whole = sum(
        path.stat().st_size for path in {path for role in ("heading", "body") for path in BRAND.font(role).files}
    )
    assert len(page.encode()) < whole, "smaller than the fonts it uses, whole"


@pytest.mark.parametrize("make", OUTPUTS.values(), ids=OUTPUTS.keys())
def test_every_family_a_drawing_names_ends_with_a_generic_family(make, tmp_path):
    """So a reader without the font (a download, a host that serves none) sees the brand's kind of type."""
    page = FACE.sub("", make(tmp_path))  # a face names its family alone
    families = {BRAND.font(role).family for role in ("heading", "body", "mono")}
    named = [
        value
        for value in re.findall(
            r'font-family="([^"]*)"|(?:font-family|--font-\w+):\s*([^;}"]*(?:"[^"]*"[^;}"]*)*)', page
        )
        for value in value
        if value and any(family in value for family in families)
    ]
    assert named
    assert [value for value in named if not value.strip().endswith(("sans-serif", "serif", "monospace"))] == []


def test_a_character_the_page_shows_but_its_fonts_do_not_draw_is_found(tmp_path):
    planted = "ß"
    assert engine.uncovered([planted], list(BRAND.font("body").files)) == [""], "the kit draws it"
    page = report_html(tmp_path)
    assert planted not in page
    assert missing_glyphs(page.replace("<h2", f"<p>{planted}</p><h2", 1)) == planted


@pytest.mark.parametrize("end", ["</script>", "</script >", "</SCRIPT\t>", "</script foo>"])
def test_a_script_ends_where_a_browser_ends_it_so_the_text_after_it_keeps_its_glyphs(end):
    shown = "ñ"
    markup = f"<script>1;{end}<p>{shown}</p><script>2;</script>"
    families = {BRAND.font("body").family}
    carried = set().union(
        *(
            engine.font_characters(base64.b64decode(source))
            for source in re.findall(r"base64,([A-Za-z0-9+/=]+)", "".join(font_faces(BRAND, markup, families)))
        )
    )
    assert shown in carried


def _approx_report(path: Path) -> list[tb.Problem]:
    report = tb.Report("Fit")
    report.add("The exponent n ≈ 11.5 here.")
    return list(report.save(path))


def _approx_deck(path: Path) -> list[tb.Problem]:
    deck = tb.Deck("Fit")
    deck.slide("Norton", "- Exponent n ≈ 11.5\n- Second")
    return list(deck.save(path))


def _approx_document(path: Path) -> list[tb.Problem]:
    cards = tb.Document("Cards")
    cards.page(layout="card-front", name="Zoë", role="n ≈ 11.5")
    return list(cards.save(path))


@pytest.mark.parametrize("make", [_approx_report, _approx_deck, _approx_document], ids=["report", "deck", "document"])
def test_saving_a_page_names_the_characters_its_own_fonts_lack_as_the_check_does(make, tmp_path):
    """A PDF falls back to any font of the brand, so `≈` is drawn there; the page carries the text faces only."""
    assert [p for p in make(tmp_path / "fit.pdf") if "lack" in p.what] == []
    found = [p for p in make(tmp_path / "fit.html") if "lack" in p.what]
    assert [(p.what, p.where, p.why) for p in found] == [
        ("characters the brand's fonts lack", "fit.html", missing_glyphs((tmp_path / "fit.html").read_text("utf-8")))
    ]
    assert "≈" in found[0].why


def test_a_page_without_fonts_of_its_own_has_nothing_to_miss():
    assert missing_glyphs(tb.embed(diagram(), width=540, brand=BRAND, fonts="host").html) == ""


PAGES: dict[str, Callable[..., str]] = {"report": report_html, "deck": deck_html, "document": document_html}
"""Each kind of document that saves a web page."""
POLICY = re.compile(r'http-equiv="Content-Security-Policy" content="([^"]*)"')


@pytest.mark.parametrize("make", PAGES.values(), ids=PAGES.keys())
def test_a_page_with_the_hosts_fonts_carries_none_and_lets_the_host_serve_them(make, tmp_path):
    """`fonts="host"`, as `embed`'s: no `@font-face`, the families still named with their generic one after, and a
    policy that loads the host's font files from its own origin and lets a download fetch them."""
    assert FACE.search(make(tmp_path)), "by default the fonts travel inside"
    page = make(tmp_path, fonts="host")
    assert not FACE.search(page)
    policy = {name: sources for name, *sources in (part.split() for part in POLICY.search(page)[1].split(";"))}  # type: ignore[index]
    assert policy["font-src"] == ["'self'"]
    assert policy["connect-src"] == ["'self'"]
    assert missing_glyphs(page) == "", "no font of its own: nothing it lacks"
    named = re.findall(r"--font-\w+:\s*([^;]*);", page)
    assert named
    assert [value for value in named if not value.strip().endswith(("sans-serif", "serif", "monospace"))] == []


@pytest.mark.parametrize("make", PAGES.values(), ids=PAGES.keys())
def test_fonts_other_than_embedded_or_host_are_refused(make, tmp_path):
    with pytest.raises(tb.InvalidError, match="fonts"):
        make(tmp_path, fonts="linked")


def test_a_drawing_carries_only_the_faces_it_sets_text_in(tmp_path):
    """The built-in theme has a file per weight (static Figtree): a drawing carries the files of the weights its text
    names, upright, and no other."""
    fragment = embed_html(tmp_path)
    named = {int(weight) for weight in re.findall(r'font-weight="(\d+)"', fragment)}
    carried = re.findall(r"font-weight: (\d+) \d+; font-style: (\w+)", "".join(FACE.findall(fragment)))
    assert sorted((int(weight), style) for weight, style in carried) == sorted((weight, "normal") for weight in named)


@pytest.mark.parametrize("make", [report_html, embed_html], ids=["report-html", "embed"])
def test_the_same_content_gives_the_same_bytes_in_one_process_and_in_another(make, tmp_path):
    folders = [tmp_path / name for name in "abc"]
    for folder in folders:
        folder.mkdir()
    # UTF-8 bytes, whatever the child's stdout encoding is (cp1252 on Windows)
    script = (
        "import pathlib, sys; sys.path.insert(0, sys.argv[1]); import test_webfonts; "
        f"sys.stdout.buffer.write(test_webfonts.{make.__name__}(pathlib.Path(sys.argv[2])).encode('utf-8'))"
    )
    other = subprocess.run(
        [sys.executable, "-c", script, str(Path(__file__).parent), str(folders[2])],
        capture_output=True,
        check=True,
        encoding="utf-8",
    ).stdout
    assert make(folders[0]) == make(folders[1]) == other
