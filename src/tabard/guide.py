"""Help for an agent new to tabard, at the command line: the recipes (`recipes/<topic>.md`, one per kind of document
and a start page), a kit's type sizes in points, and a complete script for a kind of document in a kit.

Dependency direction: under `cli`, which prints what it returns. It imports `brand` (a kit's sizes and layouts),
`layouts` (the sample picture) and `errors`.
"""

import json
import re
from collections.abc import Mapping
from pathlib import Path

from .brand import LEVELS, MEDIA, TYPE_ELEMENTS, Brand
from .errors import InvalidError, unknown
from .layouts import SAMPLE_PHOTO, Layout

RECIPES = Path(__file__).parent / "recipes"
"""The recipes, a Markdown file per topic; `start.md` is what `tabard help` prints without one."""

TOPICS = tuple(sorted(path.stem for path in RECIPES.glob("*.md") if path.stem != "start"))
"""The topics `tabard help TOPIC` takes, besides `sizes` (computed from the kit)."""

DOCUMENTS = {
    "card": ("Business cards", ("card-front", "card-back")),
    "postcard": ("Postcard", ("postcard", "postcard-back")),
    "badge": ("Name badges", ("badge",)),
    "certificate": ("Certificate of completion", ("certificate",)),
    "poster": ("Poster", ("poster",)),
}
"""Each kind of document `tabard example` writes as a `Document`: its title and the page layouts it fills, in order."""

KINDS = ("report", "deck", "letter", *DOCUMENTS)
"""The kinds of document `tabard example` writes a script for."""

DECK_LAYOUTS = ("cover", "numbers", "end")
"""The slide layouts the deck example uses (from `recipes/deck.md`); a kit must have them."""

PICTURE = "photo.svg"
"""The picture an example's image areas show: the sample picture, written beside the script by the script."""

HEADER = '# /// script\n# requires-python = ">=3.12"\n# ///\n'
"""The lines that let `uv run` bring a Python that tabard runs on."""


def recipe(topic: str | None = None) -> str:
    """The recipe for `topic` (`TOPICS`), or the start page without one.

    Returns:
        Its Markdown.

    Raises:
        InvalidError: `topic` is not one of `TOPICS`.
    """
    if topic is not None and topic not in TOPICS:
        raise InvalidError(unknown("help topic", topic, (*TOPICS, "sizes")))
    return (RECIPES / f"{topic or 'start'}.md").read_text(encoding="utf-8")


def page_layouts(brand: Brand) -> str:
    """The page layouts of `brand` (a report's `layout=`, a `Document`'s), each with what it is for: built from the
    layout files' own descriptions, so the list cannot drift from them.

    Returns:
        A Markdown list.
    """
    rows = [f"- `{name}`: {layout.description}" for name, layout in brand.pages.items()]
    return "\n".join(
        (f"## Page layouts of {brand.name}", "", "A report's `layout=`, a `Document`'s `layout=`:", "", *rows, "")
    )


def sizes(brand: Brand) -> str:
    """Every type size name a layout's `size` or a kit's `[text]` takes, with its size in points on a page and on a
    slide in `brand`, and each medium's minimum.

    Returns:
        A Markdown table.
    """
    rows = [
        f"| `{name}` | {brand.size(name, 'page'):.1f} | {brand.size(name, 'slide'):.1f} |"
        for name in (*TYPE_ELEMENTS, *LEVELS, "minimum")
    ]
    return "\n".join(
        (
            f"Type sizes of {brand.name}, in points: a layout's `size` names one; text never goes below `minimum`.",
            "",
            f"| size | {' | '.join(MEDIA)} |",
            "|---|---|---|",
            *rows,
            "",
        )
    )


def example(kind: str, kit: str | None = None) -> str:
    """A complete script that makes a `kind` of document (`KINDS`) in the kit `kit` (a folder or an installed kit's
    name; None: the kit tabard finds, as a document does without `brand=`) and saves it as PDF and PNG.

    Returns:
        The script, ready to run as it is.

    Raises:
        InvalidError: `kind` is not one of `KINDS`, or the kit lacks a layout the script needs.
        BrandError: the kit does not load.
    """
    if kind not in KINDS:
        raise InvalidError(unknown("kind", kind, KINDS))
    brand = Brand.load(kit)
    if kind in DOCUMENTS:
        title, names = DOCUMENTS[kind]
        body = _document(kind, title, [_layout(brand.pages, name, brand) for name in names], kit)
    elif kind == "letter":
        body = _letter(_layout(brand.pages, "letter", brand), kit)
    else:
        if kind == "deck":
            for name in DECK_LAYOUTS:
                _layout(brand.layouts, name, brand)
        body = _code(recipe(kind), kit)
    return f"{HEADER}{body}"


def _layout(layouts: Mapping[str, Layout], name: str, brand: Brand) -> Layout:
    """The layout `name` of `layouts` (a brand's `pages` or `layouts`).

    Returns:
        The layout.

    Raises:
        InvalidError: the kit has no such layout.
    """
    if name not in layouts:
        raise InvalidError(f"{unknown('layout', name, layouts)} (brand {brand.name!r}): the example needs it")
    return layouts[name]


def _quoted(text: str) -> str:
    """`text` as a Python string literal, in double quotes (a JSON string is one)."""
    return json.dumps(text, ensure_ascii=False)


def _brand(kit: str | None) -> str:
    """The `brand=` argument a document's constructor gets, with its comma; none for the kit tabard finds."""
    return "" if kit is None else f", brand={_quoted(kit)}"


def _load(kit: str | None) -> str:
    """The call loading the kit, as the script names it."""
    return "tb.Brand.load()" if kit is None else f"tb.Brand.load({_quoted(kit)})"


def _code(markdown: str, kit: str | None) -> str:
    """The first Python block of a recipe, its document made in `kit`.

    Returns:
        The code.
    """
    code = markdown.split("```python\n", 1)[1].split("```", 1)[0]
    return re.sub(r"tb\.(Report|Deck|Document)\(\"[^\"]*\"", lambda made: f"{made[0]}{_brand(kit)}", code, count=1)


def _imports(layouts: list[Layout]) -> str:
    """A script's imports and, when one of `layouts` has an image area, the lines naming `PICTURE` beside it, written
    as the sample picture when it is missing, so the script runs wherever tabard is installed.

    Returns:
        The lines.
    """
    if not any(area.takes == "image" for layout in layouts for area in layout.areas.values()):
        return "import tabard as tb\n\n"
    sample = SAMPLE_PHOTO.read_text(encoding="utf-8").strip()
    return (
        "from pathlib import Path\n\nimport tabard as tb\n\n"
        f"picture = Path({_quoted(PICTURE)})  # yours (PNG, JPEG, WebP or SVG: name it here); a stand-in if none\n"
        "if not picture.exists():\n"
        f'    picture.write_text({_quoted(sample)}, encoding="utf-8")\n\n'
    )


def _areas(layout: Layout) -> str:
    """A keyword line for each area of `layout` a script fills, with what it takes: a text area without text of its own
    gets its prompt, an image area the script's `picture` (`PICTURE`).

    Returns:
        The lines, indented for a call.
    """
    lines = []
    for name, area in layout.areas.items():
        said = str(area).split(": ", 1)[1]
        if area.takes == "text" and area.text is None:
            lines.append(f"    {name}={_quoted(area.prompt)},  # {said}\n")
        elif area.takes == "image":
            picture = f"tb.image(picture, alt={_quoted(area.prompt)})"
            lines.append(f"    {name}={picture},  # {said}: put yours here\n")
    return "".join(lines)


def _saves(variable: str, kind: str) -> str:
    """The lines that save `variable` as `kind`.pdf, print its problems, and save its PNG pages to look at."""
    return (
        f'problems = {variable}.save("{kind}.pdf")\n'
        'print("\\n".join(map(str, problems)) or "no problems")\n'
        f'{variable}.save("{kind}.png")  # {kind}-1.png, ...: look at each\n'
    )


def _document(kind: str, title: str, layouts: list[Layout], kit: str | None) -> str:
    """A script making a `Document` of one page in each of `layouts`, each area filled with its prompt."""
    pages = "".join(f"doc.page(\n    layout={_quoted(layout.name)},\n{_areas(layout)})\n" for layout in layouts)
    listing = "".join(f"#   print({_load(kit)}.pages[{_quoted(layout.name)}])\n" for layout in layouts)
    return (
        f"# {title}: replace each area's text. Each area's box (mm), size (pt) and what it takes:\n{listing}"
        f"{_imports(layouts)}"
        f"doc = tb.Document({_quoted(title)}{_brand(kit)})\n{pages}{_saves('doc', kind)}"
    )


def _letter(layout: Layout, kit: str | None) -> str:
    """A script making a letter: a `Report` in `layout`, its areas placed with their prompts, a few lines of text."""
    return (
        "# A letter: replace each area's text. Each area's box (mm), size (pt) and what it takes:\n"
        f'#   print({_load(kit)}.pages["letter"])\n'
        f"{_imports([layout])}"
        f'r = tb.Report("The subject of the letter", date="4 December 2026", layout="letter"{_brand(kit)})\n'
        f"r.place(\n{_areas(layout)})\n"
        'r.add("Dear reader,", "The text of the letter, in Markdown.", "Yours sincerely,\\\\\\n\\\\\\nA. Name")\n'
        f"{_saves('r', 'letter')}"
    )
