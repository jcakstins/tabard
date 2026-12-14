"""What the tests share: the project's root, a scratch copy of it for the tooling tests, the environment `uv run`
gives a command, a made-up kit with a light mode only, each built-in theme (in each of its modes), a folder to install
packages into, and the text of a PDF and where it stands. A helper one file uses stays in that file."""

import os
import re
import shutil
import sys
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import html5lib
import pytest
from hypothesis import settings
from matplotlib.colors import CSS4_COLORS
from PIL import Image, ImageChops
from pypdf import PdfReader

import tabard as tb

ROOT = Path(__file__).resolve().parents[1]
SVG = "{http://www.w3.org/2000/svg}"


# what the process the tests run in may bring along that would change what they do: a git hook's repository (GIT_DIR,
# GIT_INDEX_FILE, GIT_WORK_TREE; also set by a linked worktree, `rebase -x` and `bisect`), the push the pre-push gate
# runs for (PRE_COMMIT_*), and a developer's Cargo build settings (a build target breaks the gate proofs' Rust builds,
# flags thrash their kept build folders). Where Cargo and rustup live (CARGO_HOME, RUSTUP_HOME) stays.
HIDDEN_PREFIXES = ("GIT_", "PRE_COMMIT_", "CARGO_BUILD_", "CARGO_PROFILE_", "CARGO_TARGET_", "CARGO_ENCODED_")
HIDDEN_NAMES = ("RUSTFLAGS", "RUSTDOCFLAGS", "RUSTUP_TOOLCHAIN", "CARGO_INCREMENTAL")


@pytest.fixture(autouse=True, scope="session")
def no_enclosing_git_push_or_build_settings():
    """Hide `HIDDEN_PREFIXES` and `HIDDEN_NAMES` for the whole session, so the module fixtures that copy the environment
    never see them either; tests/tools/test_isolation.py shows it."""
    hidden = {
        name: os.environ.pop(name)
        for name in list(os.environ)
        if name.startswith(HIDDEN_PREFIXES) or name in HIDDEN_NAMES
    }
    yield
    os.environ.update(hidden)


@pytest.fixture(autouse=True)
def no_brand_from_the_shell(monkeypatch):
    """A developer's TABARD_BRAND never changes what a test sees; a test that needs it sets it."""
    monkeypatch.delenv("TABARD_BRAND", raising=False)


def pytest_sessionstart(session):
    """Name the seed of the random order before any test runs, so a failure seen once, even in a run killed midway, is
    rerun in the same order; `-q` hides the header that names it otherwise. Not on an xdist worker: it shows nothing."""
    config = session.config
    if config.pluginmanager.hasplugin("randomly") and config.get_verbosity() < 0 and not hasattr(config, "workerinput"):
        config.pluginmanager.get_plugin("terminalreporter").write_line(
            f"Using --randomly-seed={config.getoption('randomly_seed')}"
        )


@pytest.fixture
def project_copy(tmp_path):
    """`project_copy(*names)` copies the project's src/ (without bytecode caches) and the files `names` at its root into
    tmp_path, and returns tmp_path: a scratch project to write one fault into, the real one untouched."""

    def copy(*names: str) -> Path:
        shutil.copytree(ROOT / "src", tmp_path / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in names:
            shutil.copy(ROOT / name, tmp_path)
        return tmp_path

    return copy


FONTS = Path(__file__).parent / "fonts"
LIGHT_ONLY = """\
name = "Fernhill"

[colors.light]
primary = "#7B2D8E"

[fonts]
heading = "fonts/Sans.ttf"
body = "fonts/Sans.ttf"
mono = "fonts/Mono.ttf"
"""


@pytest.fixture
def light_only_kit():
    """`light_only_kit(folder, more="", **files)` makes a made-up kit with a light mode only in `folder`, in other fonts
    than the theme's (Lexend, Courier Prime): `LIGHT_ONLY` and the TOML `more` as its tabard.toml, `files` (path: text)
    beside it. It returns the folder."""

    def make(folder: Path, more: str = "", **files: str) -> Path:
        (folder / "fonts").mkdir(parents=True)
        shutil.copyfile(FONTS / "lexend" / "Lexend-wght.ttf", folder / "fonts" / "Sans.ttf")
        shutil.copyfile(FONTS / "courier-prime" / "CourierPrime-Regular.ttf", folder / "fonts" / "Mono.ttf")
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, encoding="utf-8")
        (folder / "tabard.toml").write_text(LIGHT_ONLY + more, encoding="utf-8")
        return folder

    return make


@pytest.fixture
def arrow_kit(tmp_path: Path, light_only_kit: Callable[..., Path]) -> tb.Brand:
    """A made-up kit whose body font (Lexend) lacks "→" and whose mono (the theme's Figtree) has it."""
    kit = light_only_kit(tmp_path / "arrow-kit")
    shutil.copyfile(tb.Brand.load().font("body").files[0], kit / "fonts" / "Mono.ttf")
    return tb.Brand.load(kit)


THEMES = ["tabard", "larchmere", "altmatt", "moraine", "sunmoth"]
"""tabard's built-in themes."""


@pytest.fixture(scope="module", params=THEMES)
def theme(request: pytest.FixtureRequest) -> tb.Brand:
    """Each built-in theme."""
    return tb.Brand.load(request.param)


@pytest.fixture(
    scope="module",
    params=[(theme, mode) for theme in THEMES for mode in tb.Brand.load(theme).modes],
    ids=lambda case: "-".join(case),
)
def built_in(request: pytest.FixtureRequest) -> tuple[tb.Brand, str]:
    """Each built-in theme in each of its modes: the brand and the mode."""
    theme, mode = request.param
    return tb.Brand.load(theme), mode


@pytest.fixture
def colors_of():
    """`colors_of(brand)` is every colour `brand` has, in each of its modes, upper case: the roles docs/design.md
    names."""

    def colors(brand: tb.Brand) -> set[str]:
        roles = [
            "background",
            "surface",
            "sunken",
            "border",
            "border-strong",
            "text",
            "text-muted",
            "primary",
            "on-primary",
            "primary-soft",
            "secondary",
            "positive",
            "caution",
            "info",
            "negative",
            "positive-soft",
            "caution-soft",
            "info-soft",
            "negative-soft",
        ]
        found = {cast(str, brand.color(role, mode)).upper() for mode in brand.modes for role in roles}
        return found | {color.upper() for mode in brand.modes for color in brand.color("series", mode)}

    return colors


PAINTS = ("fill", "stroke", "color", "stop-color", "flood-color", "lighting-color", "background", "background-color")
"""The attributes of SVG and HTML that hold a colour (SVG 2, Filter Effects 1; HTML's legacy `color`, `background`)."""
CSS_COLOR = re.compile(r"#[0-9A-Fa-f]{3,8}\b|(?:rgb|hsl|hwb|lab|lch|oklab|oklch|color)a?\([^)]*\)|[A-Za-z]+")
"""A colour in a CSS value (CSS Color 4): a hex, a function or a word (a name of `CSS4_COLORS`, or no colour)."""


@pytest.fixture
def colors_in():
    """`colors_in(markup)` is every colour an HTML or SVG text carries outside its scripts, in its paint attributes, its
    inline styles and its style sheets (each declaration's value): `#RRGGBB` upper case where it is opaque (a hex of
    3, 4, 6 or 8 digits, `rgb()`, a CSS colour name), else as written (a colour with an alpha, `hsl()` and the like);
    `none`, `transparent`, `currentColor` and what a `url()` names are no colours."""

    def opaque(found: str) -> str:
        if found.startswith("#"):
            digits = "".join(c * 2 for c in found[1:]) if len(found) in (4, 5) else found[1:]
            return f"#{digits[:6]}".upper() if digits[6:] in ("", "ff", "FF") else found
        if found.lower().startswith("rgb"):
            parts = [float(part.rstrip("%")) for part in re.split(r"[\s,/]+", found[found.index("(") + 1 : -1]) if part]
            if len(parts) == 3 or parts[3] == 1:
                return "#" + "".join(f"{round(part):02X}" for part in parts[:3])
        return found

    def values(markup: str) -> list[str]:
        root = html5lib.HTMLParser(namespaceHTMLElements=False).parse(markup)
        found: list[str] = []
        for element in root.iter():
            if element.tag in ("script", f"{SVG}script"):
                continue
            found += [value for name, value in element.attrib.items() if name.lower() in PAINTS]
            sheets = [element.text or ""] if element.tag in ("style", f"{SVG}style") else []
            blocks = [element.get("style", "")] + [b for sheet in sheets for b in re.findall(r"\{([^{}]*)\}", sheet)]
            found += [part.split(":", 1)[1] for block in blocks for part in block.split(";") if ":" in part]
        return found

    def colors(markup: str) -> set[str]:
        found = set()
        for value in values(markup):
            bare = re.sub(r"url\([^)]*\)|\"[^\"]*\"|'[^']*'", "", value)
            for token in CSS_COLOR.findall(bare):
                if token.isalpha():
                    if token.lower() in CSS4_COLORS:
                        found.add(str(CSS4_COLORS[token.lower()]).upper())
                else:
                    found.add(opaque(token))
        return found

    return colors


@pytest.fixture
def strength():
    """`strength(svg, color)` is how strongly the first element an SVG page fills in `color` (`#RRGGBB`) is drawn: its
    fill's alpha (`#RRGGBBAA`, as Typst writes a transparent colour) times the `opacity` of each group around it (SVG
    1.1, 14.5); None when nothing is filled in that colour."""

    def find(svg: str, color: str) -> float | None:
        def walk(element: ElementTree.Element, outer: float) -> float | None:
            at = outer * float(element.get("opacity", 1))
            fill = (element.get("fill") or "").upper()
            if fill[:7] == color.upper():
                return at * (int(fill[7:], 16) / 255 if len(fill) == 9 else 1)
            return next((found for child in element if (found := walk(child, at)) is not None), None)

        return walk(ElementTree.fromstring(svg), 1.0)  # noqa: S314  (our own output)

    return find


@pytest.fixture
def pdf_text():
    """`pdf_text(path)` is every page's text, as pypdf extracts it, its white space made single spaces; with
    `pages=True`, a list of each page's."""

    def read(path: Path, *, pages: bool = False) -> str | list[str]:
        texts = [" ".join(page.extract_text().split()) for page in PdfReader(path).pages]
        return texts if pages else " ".join(texts)

    return read


@pytest.fixture
def font_runs():
    """`font_runs(path)` is the text a PDF draws, as (the base font's name without its subset tag, text) for each run
    of characters in one font, in the order pypdf reads them: which font draws which characters."""

    def read(path: Path) -> list[tuple[str, str]]:
        found: list[tuple[str, str]] = []

        def visit(text: str, _cm: Any, _tm: Any, font: Any, _size: Any) -> None:
            if font is not None:
                name = str(font["/BaseFont"]).lstrip("/").split("+")[-1]
                found.append((name, found.pop()[1] + text) if found and found[-1][0] == name else (name, text))

        for page in PdfReader(path).pages:
            page.extract_text(visitor_text=visit)
        return found

    return read


@pytest.fixture
def baseline():
    """`baseline(path, words)` is the height above the first page's bottom edge, in points, of the baseline of the
    line that says `words`, as pypdf reads it: where a document placed that text."""

    def find(path: Path, words: str) -> float:
        found = []

        def visit(text: str, cm: list[float], tm: list[float], *_: object) -> None:
            if words in text:
                found.append(tm[4] * cm[1] + tm[5] * cm[3] + cm[5])

        PdfReader(path).pages[0].extract_text(visitor_text=visit)
        return found[0]

    return find


@pytest.fixture
def spot():
    """`spot(path, words, page)` is where the line that says `words` starts on page `page` (from 0) of a PDF, as pypdf
    reads it: (x, y) in points from the page's left edge and from its top edge to the line's baseline."""

    def find(path: Path, words: str, page: int = 0) -> tuple[float, float]:
        found = []
        sheet = PdfReader(path).pages[page]

        def visit(text: str, cm: list[float], tm: list[float], *_: object) -> None:
            if words in text:
                x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                found.append((x, float(sheet.mediabox.height) - y))

        sheet.extract_text(visitor_text=visit)
        return found[0]

    return find


@pytest.fixture
def size_of():
    """`size_of(path, words, page)` is the size in points the first text of page `page` (from 0) of a PDF that holds
    `words` is set in, as pypdf reads it."""

    def find(path: Path, words: str, page: int = 0) -> float:
        found: list[float] = []

        def visit(text: str, _cm: object, tm: list[float], _font: object, size: float) -> None:
            if words in text:
                found.append(round(size * abs(tm[3]), 2))

        PdfReader(path).pages[page].extract_text(visitor_text=visit)
        return found[0]

    return find


@pytest.fixture
def painted():
    """`painted(page, ppi, against)` is where a PNG page draws, in millimetres from its top-left corner: the box
    `(left, top, right, bottom)` of its pixels that differ from the PNG `against` (a path), or that are the colour
    `against` (`#RRGGBB`); it fails when there are none."""

    def box(page: Path, ppi: float, against: Path | str) -> tuple[float, float, float, float]:
        with Image.open(page) as image:
            drawn = image.convert("RGB")
            if isinstance(against, Path):
                with Image.open(against) as before:
                    gap = ImageChops.difference(drawn, before.convert("RGB")).convert("L")
                mask = gap.point(lambda value: 255 if value > 8 else 0)
            else:
                solid = Image.new("RGB", drawn.size, tuple(int(against[n : n + 2], 16) for n in (1, 3, 5)))
                gap = ImageChops.difference(drawn, solid).convert("L")
                mask = gap.point(lambda value: 255 if value < 3 else 0)
            found = mask.getbbox()
        assert found is not None, f"{page.name} draws nothing of {against}"
        left, top, right, bottom = (side / ppi * 25.4 for side in found)
        return left, top, right, bottom

    return box


@pytest.fixture
def site(tmp_path, monkeypatch):
    """A folder on sys.path to install packages (kits, layout packs) into; the packages imported from it are forgotten
    afterwards."""
    folder = tmp_path / "site"
    folder.mkdir()
    monkeypatch.syspath_prepend(folder)
    yield folder
    for module in [name for name, module in sys.modules.items() if str(folder) in str(getattr(module, "__file__", ""))]:
        del sys.modules[module]


@pytest.fixture
def uv_run_env() -> dict[str, str]:
    """The environment a command gets under `uv run`: this one, with its executables first on PATH."""
    return {**os.environ, "PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "")])}


# property tests are deterministic (the same cases on every run, so a failure reproduces) and never time out
settings.register_profile("project", derandomize=True, deadline=None)
settings.load_profile("project")
