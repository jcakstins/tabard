"""Command line: `tabard brand init` (a starter kit), `tabard brand check` (a kit's checks and its specimen), `tabard
help` (the recipes, a kit's sizes), `tabard example` (a script to run), `tabard preview` (PNG pages of a file) and
`tabard check` (saved HTML in a browser: what overlaps or is cut).

A thin layer over the library: it parses the arguments, calls it and prints the answer. A `TabardError` is a user's
mistake: its message goes to stderr and the exit code is 1, never a traceback.

Dependency direction: the entry layer. It imports `guide`, `preview` and `browser`, `pages` (a kit's specimen is laid
out directly, a report and a sample slide of each layout per mode, then joined), `deck` (the sample slides), `diagram`,
`blocks`, `brand` and `errors`.
"""

import argparse
import json
import re
import shutil
import sys
import tomllib
from collections.abc import Callable
from importlib import metadata
from pathlib import Path

from . import __version__
from .blocks import (
    Block,
    Front,
    as_block,
    card,
    columns,
    figure,
    front,
    metric,
    metrics,
    note,
    table,
)
from .brand import BUILT_IN, KIT_FILE, LAYOUT_FOLDER, Brand, starter_kit
from .browser import check as check_html
from .deck import sample
from .diagram import Diagram
from .document import sample as page_sample
from .engine import has_v8
from .errors import InvalidError, TabardError, missing, unknown
from .formats import points, size
from .guide import KINDS, TOPICS, example, page_layouts, recipe, sizes
from .layouts import BUILT_IN as BUILT_IN_LAYOUTS
from .pages import join, lay_out, lay_out_deck
from .preview import preview

SPECIMEN_SLIDE = "16:9"
"""The format of the specimen's sample slides: a deck's own."""


def main(argv: list[str] | None = None) -> int:
    """Run the command line with `argv` (default: `sys.argv[1:]`).

    Without arguments it prints the help; wrong usage exits with 2 (argparse explains); a refusal (a file that
    exists, a kit with problems) prints its reason and returns 1.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(prog="tabard", description=metadata.metadata("tabard")["Summary"])
    parser.add_argument("--version", action="version", version=f"tabard {__version__}")
    commands = parser.add_subparsers(title="commands", metavar="COMMAND")
    brand = commands.add_parser("brand", help="write or check a brand kit")
    actions = brand.add_subparsers(title="actions", metavar="ACTION", required=True)
    init = actions.add_parser("init", help="write a starter kit into a folder: every key, with what it does")
    init.add_argument("folder", type=Path, help="the kit's folder, made if it does not exist")
    init.add_argument(
        "--from", dest="theme", metavar="THEME", help=f"start from a built-in theme's files ({', '.join(BUILT_IN)})"
    )
    init.set_defaults(run=_init)
    check = actions.add_parser("check", help="check a kit and draw its specimen, one page per mode")
    check.add_argument("kit", help="a kit folder, or the name of an installed kit")
    check.add_argument(
        "--out", type=Path, help="the specimen (default: specimen.pdf in a kit folder; a kit named needs one)"
    )
    check.set_defaults(run=_check)
    helping = commands.add_parser("help", help="how to make each kind of document: start here")
    helping.add_argument(
        "topic", nargs="?", help=f"one of {', '.join((*TOPICS, 'sizes'))}; none: the start page and the page layouts"
    )
    helping.add_argument("--kit", help="the kit whose sizes to list (default: the kit tabard finds)")
    helping.set_defaults(run=_help)
    sample_script = commands.add_parser("example", help="print a complete script for a kind of document, to run")
    sample_script.add_argument("kind", help=f"one of {', '.join(KINDS)}")
    sample_script.add_argument("--kit", help="a kit folder, or an installed kit's name (default: the kit tabard finds)")
    sample_script.set_defaults(run=_example)
    look = commands.add_parser("preview", help="draw a .pdf, .pptx, .docx, .potx or .dotx as PNG pages, to look at")
    look.add_argument("file", type=Path, help="the file to draw")
    look.add_argument("--out", type=Path, help="the folder for the PNGs (default: the file's)")
    look.set_defaults(run=_preview)
    seen = commands.add_parser(
        "check", help="open saved HTML in a browser: what overlaps or is cut, in every diagram's levels and states"
    )
    seen.add_argument("files", type=Path, nargs="+", metavar="FILE", help="an .html file tabard saved")
    seen.set_defaults(run=_check_html)
    args = parser.parse_args(argv)
    if "run" not in args:
        parser.print_help()
        return 0
    run: Callable[[argparse.Namespace], int] = args.run
    try:
        return run(args)
    except TabardError as error:
        print(f"tabard: {error}", file=sys.stderr)
        return 1


def _init(args: argparse.Namespace) -> int:
    """Write a starter kit into a folder: a tabard.toml with a name and a primary colour, and every other key at the
    built-in theme's value, commented out, with what it does. With `--from`, a copy of a built-in theme instead (its
    file, fonts, layouts and art) into a new or empty folder, named for the folder.

    Returns:
        The exit code: 0.

    Raises:
        InvalidError: `--from` names no built-in theme, or its folder has files in it.
    """
    folder: Path = args.folder
    name = folder.resolve().name
    if args.theme is None:
        folder.mkdir(parents=True, exist_ok=True)
        _create(folder / KIT_FILE, starter_kit(name))
    else:
        if args.theme not in BUILT_IN:
            raise InvalidError(unknown("theme", args.theme, BUILT_IN))
        if folder.exists() and any(folder.iterdir()):
            raise InvalidError(f"{folder} is not empty; give a new or empty folder")
        shutil.copytree(BUILT_IN[args.theme], folder, dirs_exist_ok=True)
        toml = folder / KIT_FILE
        text = toml.read_text(encoding="utf-8")
        toml.write_text(re.sub(r"(?m)^name = .*$", f"name = {json.dumps(name)}", text, count=1), encoding="utf-8")
        _copy_page_layouts(folder, tomllib.loads(text).get("layout", {}).get("paths", [LAYOUT_FOLDER])[0])
    print(f"wrote {folder / KIT_FILE}; check it with: tabard brand check {folder}")
    return 0


def _copy_page_layouts(folder: Path, layouts: str) -> None:
    """Copy tabard's built-in page layouts (flyer, invoice, social posts, ...) into `layouts`, the kit's own layout
    folder, so the kit edits a copy: its file of the same name replaces the built-in one. The slide layouts are not:
    the theme has its own."""
    target = folder / layouts
    target.mkdir(parents=True, exist_ok=True)
    for file in sorted(BUILT_IN_LAYOUTS.glob("*.toml")):
        if tomllib.loads(file.read_text(encoding="utf-8")).get("medium") == "page":
            shutil.copyfile(file, target / file.name)


def _check(args: argparse.Namespace) -> int:
    """Check a kit, naming every problem at once, and draw its specimen: per mode the kit has, a page with every element
    in the kit's styles, then a sample slide of each of its layouts and a sample page of each of its document layouts
    (a page layout without a flow), on the paper it is drawn for.

    The specimen goes to `--out`, else into the kit's folder: never the working folder.

    Returns:
        The exit code: 1 when the kit has a problem (a graphic below 3:1, `Brand.lint`) or the specimen shows one
        (each printed), else 0.

    Raises:
        InvalidError: the kit is named (installed or built-in), not a folder, and `--out` is missing.
    """
    out: Path | None = args.out
    diagram = has_v8()
    if not diagram:
        print(missing("diagrams not checked", "diagrams"), file=sys.stderr)
    if out is None:
        if not Path(args.kit).is_dir():
            raise InvalidError(f"{args.kit!r} is a kit's name, not a folder: say where its specimen goes with --out")
        out = Path(args.kit) / "specimen.pdf"
    brand = Brand.load(args.kit)
    slides = [sample(layout, brand) for layout in brand.layouts.values()]
    first, later = (brand.pages[name] for name in brand.page.layouts)
    stills = [layout for layout in brand.pages.values() if not layout.flows]
    laid = {
        mode: (
            lay_out(
                _specimen_front(brand, mode),
                _specimen(diagram=diagram),
                brand,
                mode,
                sheets=((first, {}), (later, {})),
                paper=size(brand.page.paper),
                safe=brand.print.office,
            ),
            lay_out_deck(_specimen_front(brand, mode), slides, brand, mode, points(SPECIMEN_SLIDE)),
            *(
                lay_out(
                    _specimen_front(brand, mode),
                    (),
                    brand,
                    mode,
                    sheets=((layout, page_sample(layout)),),
                    paper=layout.paper or size(brand.page.paper),
                    safe=brand.print.trim,
                )
                for layout in stills
            ),
        )
        for mode in brand.modes
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(join([pages for both in laid.values() for pages in both]).pdf())
    problems = [str(problem) for problem in brand.lint()]  # the kit's own, once
    problems += [
        f"{mode} mode: {problem}" for mode, both in laid.items() for pages in both for problem in pages.problems
    ]
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"{brand.name}: {len(problems) or 'no'} problems; specimen in {out}")
    return 1 if problems else 0


def _help(args: argparse.Namespace) -> int:
    """Print the start page and the kit's page layouts, a topic's recipe, or the kit's type sizes (`sizes`).

    Returns:
        The exit code: 0.
    """
    if args.topic == "sizes":
        print(sizes(Brand.load(args.kit)), end="")
    elif args.topic is None:
        print(recipe(), page_layouts(Brand.load(args.kit)), sep="\n", end="")
    else:
        print(recipe(args.topic), end="")
    return 0


def _example(args: argparse.Namespace) -> int:
    """Print a complete script making a kind of document in a kit; it writes nothing.

    Returns:
        The exit code: 0.
    """
    print(example(args.kind, args.kit), end="")
    return 0


def _preview(args: argparse.Namespace) -> int:
    """Draw a file's pages as PNGs and print where each is; a note on what they leave out goes to stderr.

    Returns:
        The exit code: 0.
    """
    written, note = preview(args.file, args.out)
    for path in written:
        print(path)
    if note is not None:
        print(f"tabard: {note}", file=sys.stderr)
    return 0


def _check_html(args: argparse.Namespace) -> int:
    """Open each saved HTML file in a browser at a desktop's and a phone's width and print what overlaps or is cut,
    each problem to stderr and a count per file.

    Returns:
        The exit code: 1 when a file shows a problem, else 0.
    """
    files: list[Path] = args.files
    found = 0
    for file in files:
        problems = check_html(file)
        for problem in problems:
            print(problem, file=sys.stderr)
        print(f"{file}: {len(problems) or 'no'} problem{'' if len(problems) == 1 else 's'}")
        found += len(problems)
    return 1 if found else 0


def _create(path: Path, text: str) -> None:
    """Write `text` to the new file `path`; one that exists is left as it is."""
    try:
        with path.open("x", encoding="utf-8") as file:
            file.write(text)
    except FileExistsError:
        raise InvalidError(f"{path} exists; give another name or move it away") from None


def _specimen_front(brand: Brand, mode: str) -> Front:
    """The specimen's title block: the kit's name and the mode."""
    return front(brand.name, subtitle=f"Specimen, {mode} mode", author="tabard brand check")


def _specimen(*, diagram: bool) -> list[Block]:
    """Every element a document draws, once, in a page's space: prose, notes, metrics, cards, a table, code and, with
    `diagram`, a diagram.

    Returns:
        The blocks, in order.
    """
    g = Diagram()
    first = g.add("A node", icon="circle")
    with g.box("A box"):
        lit = g.add("Highlighted", detail="a detail line", icon="star", highlight=True)
        other = g.add("Another", detail="a detail line", icon="layers")
    g.link(first, lit, "highlighted link", highlight=True)
    g.link(lit, other, "link")
    items: list[Block | str | Diagram] = [
        "## A heading\n\nBody text with **strong** and *emphasised* words, `inline code` and "
        "[a link](https://example.com).\n\n- A list item\n- Another item\n\n> A quote, set apart.",
        metrics(metric("42 %", "a metric", change="+4 pt"), metric("1,280", "another"), metric("7 d", "a third")),
        columns(
            note("An info note.", kind="info", title="A note's title"),
            note("A success note.", kind="success"),
            note("A warning note.", kind="warning"),
            note("A danger note.", kind="danger"),
        ),
        "### A smaller heading\n\n---",
        columns(card("A card", "Its text, in **Markdown**."), card("Another card", "Side by side.")),
        table(
            [["North", "1,204", "+3 %"], ["South", "980", "-1 %"]],
            columns=["Region", "Units", "Change"],
            caption="A table, with a caption",
        ),
        "```python\nprint('a code block')\n```",
    ]
    if diagram:
        items.append(figure(g, caption="A diagram"))
    return [as_block(item) for item in items]
