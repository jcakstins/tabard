"""The README's banner: tabard's wordmark and pitch in one line over two slides and two report pages of the gallery,
each from another kit, drawn as a slide of tabard's own theme with a layout of its own (`examples/banner/`), then cut
to the band the layout fills. It writes `banner-light.png` and `banner-dark.png`.

Run it with a folder to write into (default `docs/images`): `python examples/banner.py`. Redraw the gallery first
(`examples/themes.py`) when the kits change. Cutting the band needs Pillow (`pip install pillow`).
"""

import sys
from pathlib import Path
from typing import Literal

from PIL import Image

import tabard as tb

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "docs" / "images"
GALLERY = IMAGES / "gallery"
MODES: dict[Literal["light", "dark"], str] = {"light": "logo.svg", "dark": "logo-dark.svg"}
BAND = 0.635  # the share of the slide's height the band takes: the top margin, the layout's two rows and a margin below
out = Path(sys.argv[1] if len(sys.argv) > 1 else IMAGES)

brand = tb.Brand.load(Path(__file__).resolve().parent / "banner")
out.mkdir(parents=True, exist_ok=True)
for mode, logo in MODES.items():
    # The wordmark at the left of a box of its area's shape (432 by 80 pt): an image fills its area, so the box sets
    # how large the wordmark is drawn.
    word = out / f"banner-word-{mode}.svg"
    word.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 432 80">'
        + (IMAGES / logo)
        .read_text(encoding="utf-8")
        .replace("<svg ", '<svg x="0" y="12" width="432" height="56" preserveAspectRatio="xMinYMid meet" ', 1)
        .replace(' xmlns="http://www.w3.org/2000/svg"', "", 1)
        + "</svg>",
        encoding="utf-8",
    )
    d = tb.Deck("tabard", brand=brand)
    d.slide(
        "tabard",
        layout="banner",
        word=tb.image(word, alt="tabard"),
        pitch="Your brand on every report, deck,\\\nchart and diagram.",
        slide1=tb.image(GALLERY / "larchmere-slide-3.png", alt="A Larchmere chart slide: two thin lines on rose paper"),
        page1=tb.image(GALLERY / "sunmoth-report.png", alt="A Sunmoth report's summary page: heavy title, key figures"),
        page2=tb.image(GALLERY / "altmatt-report-2.png", alt="An Altmatt report page: a chart, a quote and a table"),
        slide2=tb.image(GALLERY / "moraine-slide-3.png", alt="A Moraine chart slide: a teal line chart in mono"),
    )
    assert d.save(out / f"banner-{mode}.png", mode=mode) == []
    word.unlink()
    page = out / f"banner-{mode}-1.png"  # a deck's PNG pages are numbered
    with Image.open(page) as slide:
        band = slide.crop((0, 0, slide.width, round(slide.height * BAND))).convert("RGB")
        band.quantize(256).save(out / f"banner-{mode}.png", optimize=True)  # a palette keeps it under 200 KB
    page.unlink()
