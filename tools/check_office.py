"""Check tabard's Office files where the tests cannot: in a real Office reader, and against the PDF and HTML.

`render`: in each built-in theme, a deck and a report holding every kind of block (`documents`; the report in its plain
and its full look, and opening with a band, its summary running on into the body: a title block Word sets taller than
Typst's loses words from the first page), and documents of fixed pages (`pages`: cards, a badge, a certificate), saved
as .pptx and .docx, converted to PDF by LibreOffice (the Docker image `tabard.preview.IMAGE`, every kit's fonts
mounted), and compared with tabard's own PDF of the same document by the rules of `compare`. Without Docker it says so
and passes, unless `CI` is set: CI must run it.

`unchanged BASE`: when the change from BASE (commits and the working tree) touches an Office writer (`OFFICE`), every
example script (examples/*.py, every built-in theme among them) makes PDF, PNG and HTML files a reader cannot tell apart
with BASE's Office writers and with the tree's (`same`): bytes may differ across versions. Both sides are the tree: its
`src/tabard`, its built extension, its examples; the one difference is that the changed Office writers (`OFFICE`) are
BASE's version on one side. So the answer is the check's own question, whether the Office work altered another output,
whatever else the change did: a change to the Rust core, or a layout that moves every PDF word, is the same on both
sides and does not show. BASE needs no build of its own. An example the tree runs and BASE's writers cannot (it uses
what the change adds to a writer) is not compared.

Run by `poe office-render` (in `full`) and by CI (project.yml), or by hand:
`uv run python tools/check_office.py render [--keep FOLDER]`, `uv run python tools/check_office.py unchanged main`.

Interface:
    documents(theme, plain, title_block) -> the deck and the report `render` saves in `theme`
    pages(theme)                   -> the documents of fixed pages `render` saves in `theme`, by name
    compare(mine, office, words)   -> the problems of an Office reader's PDF against tabard's PDF
    same(before, after)            -> what a reader sees differ between two PDF, PNG or HTML files of one example
    main(argv)                     -> exit code: 0 good or nothing to check, 1 problems (listed on stderr)
"""

import argparse
import html.parser
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, Literal

ROOT = Path(__file__).resolve().parents[1]
OFFICE = ("src/tabard/outputs/pptx.py", "src/tabard/outputs/docx.py", "src/tabard/outputs/ooxml.py")
"""The Office writers: a change touching one must leave the PDF, PNG and HTML as they were (`unchanged`)."""
COMPARED = (".pdf", ".png", ".html")
LINE = 14.0
"""A line of body text in points (10.5 pt type at its line spacing): drawings further than this from tabard's have
moved where a reader sees it."""
SIZE = 0.1
"""How much a word's height may differ from tabard's, as a share: a tenth is a size a reader tells apart (Keynote set
titles at 0.65 of theirs)."""
COLOR = 0.02
"""How far apart two colour components (0 to 1) may be: rounding in a PDF writer's colour space, not another colour."""
SHADE = 0.1
"""How far apart a pixel's components (0 to 1) may be in two PNG pages before it counts as changed: more than the
anti-aliasing of an edge moved by a rounding error, less than any colour a reader tells apart."""
PIXELS = 0.0005
"""The share of a PNG page's pixels that may change (`SHADE`): a few stray edge pixels, not a word (one word moved by a
point changes some hundreds of a 144 ppi page's 2 million)."""

Page = Any
"""A pdfplumber page (pdfplumber has no type hints)."""


def documents(
    theme: str, *, plain: bool, title_block: Literal["plain", "band", "cover"] | None = None
) -> tuple[Any, Any]:
    """A deck and a report in `theme` (the report `plain` or in the theme's full look, opening with `title_block`, the
    theme's own without one) holding every kind of block: the deck in each layout that shows words, the report with a
    summary, metrics, a note, a table, cards, a diagram and a quote.

    Returns:
        The deck and the report.
    """
    import tabard as tb

    def flow() -> tb.Diagram:
        diagram = tb.Diagram("Where a parcel goes")  # its words outlined in the Office file: none of the text's
        depot = diagram.add("Depot", icon="warehouse", highlight=True)
        diagram.link(diagram.add("Sender", icon="user"), depot)
        diagram.link(depot, diagram.add("Van", icon="truck"))
        return diagram

    hubs = [
        {"Hub": "North", "Parcels": "41,200", "On time": "97 %"},
        {"Hub": "South", "Parcels": "36,900", "On time": "95 %"},
    ]
    numbers = tb.metrics(tb.metric("€4.6M", "revenue", change="+21 %"), tb.metric("96 %", "renewed"))
    note = tb.note("The north hub is full on Fridays.", kind="warning", title="One limit")
    cards = tb.columns(tb.card("A third hub", "Room for the winter peak."), tb.card("More couriers", "Faster rounds."))
    words = "Now the routes are ready when the drivers walk in."
    deck = tb.Deck("Third quarter", author="Ashgrove", date="October 2026", brand=theme)
    deck.slide("Third quarter 2026", layout="cover", subtitle="Business review for the board")
    deck.slide("Where we stand", layout="chapter")
    deck.slide("Revenue ran ahead of plan", layout="numbers", numbers=numbers, source="Finance close, September")
    deck.slide("Both hubs delivered", tb.table(hubs, caption="Parcels per hub, third quarter"))
    deck.slide("Two ways to grow", cards)
    deck.slide("The quarter in tiles", numbers)
    deck.slide("Every parcel passes a hub", tb.figure(flow(), caption="The route"), "- sorted by noon\n- out by one")
    deck.slide("Fridays are the limit", "Routes are **planned** the evening before.", note)
    deck.slide("What couriers tell us", layout="quote", quote=words, who="Mira Okafor, operations")
    deck.slide("We open the third hub in January.")
    deck.slide("Questions?", layout="end")
    report = tb.Report(
        "Third quarter 2026",
        subtitle="Business review",
        author="Ashgrove",
        date="October 2026",
        brand=theme,
        plain=plain,
        title_block=title_block,
    )
    report.summary(
        "The quarter for the board.", "## Executive summary", "- revenue ahead of plan\n- one decision", numbers, note
    )
    report.add(
        "## Introduction",
        "Ashgrove plans delivery routes for courier networks. This review sets the quarter against the plan.",
        "## Hubs",
        tb.table(hubs, caption="Parcels per hub, third quarter"),
        cards,
        tb.figure(flow(), caption="The route"),
        "A hub is on time when $t_(o k) <= 24$ hours; the share is:",
        tb.equation("p = n_(o k) / n_(a l l)", label="eq:share"),
        "The share counts every parcel, as @eq:share says.",
        f"> {words}",
        "1. open the third hub\n2. hire for the peak",
    )
    return deck, report


def pages(theme: str) -> dict[str, Any]:
    """Documents of fixed pages in `theme`, in tabard's own page layouts: two business cards, a front and a back each;
    a name badge (filled bands, the document's facts); a certificate (text of the layout's own, art lines).

    Returns:
        The documents, by name.
    """
    import tabard as tb

    cards = tb.Document("Business cards", brand=theme)
    for name, role in (("Mira Okafor", "Operations"), ("Tom Reyes", "Routes")):
        cards.page(layout="card-front", name=name, role=role, contact="+44 117 496 0123  \nhello@ashgrove.example")
        cards.page(layout="card-back", company="Ashgrove", line="ashgrove.example")
    badge = tb.Document("Badges", brand=theme)
    badge.page(
        layout="badge",
        event="Routes 2027",
        name="Mira Okafor",
        role="Operations",
        organisation="Ashgrove",
        ticket="Staff",
    )
    certificate = tb.Document("Certificate of completion", date="October 2026", brand=theme)
    certificate.page(
        layout="certificate", recipient="Tom Reyes", reason="for planning the winter routes", signer="Mira Okafor"
    )
    return {"cards": cards, "badge": badge, "certificate": certificate}


# --- render -----------------------------------------------------------------------------------------------------------


def make(folder: Path) -> list[str]:
    """Save `documents` in each theme into `folder/<theme>/`: each as tabard's PDF and its Office file.

    Returns:
        The problems tabard reported, one line each.
    """
    from tabard.brand import BUILT_IN

    problems = []
    for theme in BUILT_IN:
        deck, plain = documents(theme, plain=True)
        _, full = documents(theme, plain=False)
        _, band = documents(theme, plain=True, title_block="band")
        named = {"deck": deck, "report": plain, "report-full": full, "report-band": band, **pages(theme)}
        for name, document in named.items():
            office = ".docx" if name.startswith("report") else ".pptx"
            for suffix in (".pdf", office):
                problems += [
                    f"{theme}/{name}{suffix}: {problem}"
                    for problem in document.save(folder / theme / f"{name}{suffix}")
                ]
    return problems


def font_mounts() -> list[str]:
    """The `docker run` arguments that give LibreOffice's container the folder of every font file a built-in theme loads
    (a kit's own folder, or tabard's shared one): where a font lives is the brand's to say, not this tool's."""
    from tabard.brand import BUILT_IN, Brand

    folders = sorted({font.parent for name in BUILT_IN for font in Brand.load(name).font_files})
    return [
        argument
        for folder in folders
        for argument in ("-v", f"{folder}:/usr/local/share/fonts/{'-'.join(folder.relative_to(ROOT / 'src').parts)}:ro")
    ]


def convert(folder: Path) -> None:
    """Every .pptx and .docx under `folder` as LibreOffice prints it to PDF, beside it as `<name>.lo.pdf`."""
    fonts = font_mounts()
    from tabard.preview import IMAGE  # the one pin, shared with `tabard preview`

    soffice = [IMAGE, "--headless", "--convert-to", "lo.pdf", "--outdir", "/work"]
    for theme in sorted(path for path in folder.iterdir() if path.is_dir()):
        names = [f"/work/{path.name}" for path in sorted(theme.iterdir()) if path.suffix in (".pptx", ".docx")]
        docker = ["docker", "run", "--rm", "-v", f"{theme}:/work", "-e", "HOME=/tmp", *fonts, "--entrypoint", "soffice"]
        # S603: docker, with our own folder and file names; `--rm` removes the container
        subprocess.run([*docker, *soffice, *names], check=True, capture_output=True)  # noqa: S603


def words_of(path: Path) -> set[str]:
    """The words a .pptx or .docx holds as text (a picture's words are outlined, so not among them)."""
    with zipfile.ZipFile(path) as archive:
        xml = " ".join(archive.read(name).decode() for name in archive.namelist() if name.endswith(".xml"))
    return {word for run in re.findall(r"<[aw]:t(?: [^>]*)?>([^<]*)</[aw]:t>", xml) for word in run.split()}


def compare(mine: Path, office: Path, words: set[str] | None, *, fixed: bool) -> list[str]:
    """The problems of `office`, an Office reader's PDF, against `mine`, tabard's PDF of the same document, by the
    contract of docs/design.md ("Office: PowerPoint and Word"):
    - the same number of pages;
    - each page's ground the same colour (within `COLOR`);
    - every word of `words` (what the Office file holds as text; None: every word) tabard prints on a page is on the
      same page;
    - drawings (lines, shapes, a picture's outlines; the ground left out) on a page where tabard draws some;
    and, `fixed` (a slide, which keeps the PDF's places; a Word page flows: its lines fall where the reader sets them):
    - a word printed once on the page by both: within its own height of where tabard put it, across and down (a line
      away is another line), and as tall within `SIZE`;
    - the page's drawings within `LINE` of tabard's.

    Returns:
        One line per problem, naming the page (from 1).
    """
    import pdfplumber

    problems = []
    with pdfplumber.open(mine) as ours, pdfplumber.open(office) as theirs:
        if len(ours.pages) != len(theirs.pages):
            problems.append(f"{len(theirs.pages)} pages, tabard's {len(ours.pages)}")
        for number, (page, other) in enumerate(zip(ours.pages, theirs.pages, strict=False), start=1):
            problems += [f"page {number}: {problem}" for problem in compare_page(page, other, words, fixed=fixed)]
    return problems


def compare_page(page: Page, other: Page, words: set[str] | None, *, fixed: bool) -> list[str]:
    """The problems of page `other` against tabard's `page` (`compare`)."""
    problems = []
    if not same_color(ground(page), ground(other)):
        problems.append(f"ground {ground(other)}, tabard's {ground(page)}")
    ours = [word for word in page.extract_words() if words is None or word["text"] in words]
    printed = other.extract_words()
    counted, theirs = Counter(word["text"] for word in ours), Counter(word["text"] for word in printed)
    if missing := counted - theirs:
        problems.append(f"missing {sorted(missing.elements())}")
    box, other_box = drawn(page), drawn(other)
    if (box is None) != (other_box is None):
        problems.append(f"drawings in {rounded(other_box)}, tabard's in {rounded(box)}")
    if not fixed:
        return problems
    found = {word["text"]: word for word in printed if theirs[word["text"]] == 1}
    moved, resized = [], []
    for word in (word for word in ours if counted[word["text"]] == 1 and word["text"] in found):
        at, tall = found[word["text"]], word["bottom"] - word["top"]
        shift = (at["x0"] - word["x0"], at["bottom"] - word["bottom"])
        if max(map(abs, shift)) > tall:
            moved.append((max(map(abs, shift)), f"{word['text']!r} by {shift[0]:+.1f}, {shift[1]:+.1f} pt"))
        if abs((at["bottom"] - at["top"]) / tall - 1) > SIZE:
            resized.append(f"{word['text']!r} {at['bottom'] - at['top']:.1f} pt tall, tabard's {tall:.1f}")
    if moved:
        problems.append(f"{len(moved)} words more than their height from tabard's, the most {max(moved)[1]}")
    problems += resized
    if box and other_box and max(abs(a - b) for a, b in zip(box, other_box, strict=True)) > LINE:
        problems.append(f"drawings in {rounded(other_box)}, tabard's in {rounded(box)}")
    return problems


def ground(page: Page) -> tuple[float, ...]:
    """The colour of `page`'s ground: the fill of a shape covering it, else white."""
    covering = [
        shape["non_stroking_color"]
        for shape in page.rects
        if shape["fill"] and shape["width"] >= page.width - 1 and shape["height"] >= page.height - 1
    ]
    return tuple(covering[-1]) if covering else (1.0, 1.0, 1.0)


def same_color(one: tuple[float, ...], other: tuple[float, ...]) -> bool:
    """Whether two PDF colours (gray or RGB) are the same within `COLOR`."""
    one, other = (color * 3 if len(color) == 1 else color for color in (one, other))
    return len(one) == len(other) and all(abs(a - b) <= COLOR for a, b in zip(one, other, strict=True))


def drawn(page: Page) -> tuple[float, float, float, float] | None:
    """The box round `page`'s drawings (lines, shapes, a picture's outlines) on the page (art may bleed off it), the
    ground left out."""
    shapes = [
        shape
        for shape in page.curves + page.rects + page.lines
        if not (shape["width"] >= page.width - 1 and shape["height"] >= page.height - 1)
    ]
    if not shapes:
        return None
    return (
        max(0, min(shape["x0"] for shape in shapes)),
        max(0, min(shape["top"] for shape in shapes)),
        min(page.width, max(shape["x1"] for shape in shapes)),
        min(page.height, max(shape["bottom"] for shape in shapes)),
    )


def rounded(box: tuple[float, ...] | None) -> tuple[int, ...] | None:
    """`box` in whole points, to read."""
    return None if box is None else tuple(round(side) for side in box)


def render(keep: Path | None) -> int:
    """Make, convert and compare (the module's docstring); the files stay in `keep` when given."""
    docker = shutil.which("docker")
    if docker is None or subprocess.run([docker, "info"], capture_output=True, check=False).returncode:  # noqa: S603  (no input of ours)
        print("check_office render: Docker is not running, so LibreOffice cannot be run: not checked", file=sys.stderr)
        return 1 if os.environ.get("CI") else 0
    # in the repository's git-ignored dist/, not the system's temporary folder: Docker Desktop shares the home
    # folder with its containers, not macOS's /var/folders
    (ROOT / "dist").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "dist", prefix="office-render-") as scratch:
        folder = keep or Path(scratch)
        problems = make(folder)
        folder.chmod(0o755)  # LibreOffice runs as the image's own user: a scratch folder is its owner's only
        convert(folder)
        for made in sorted(path for path in folder.rglob("*") if path.suffix in (".pptx", ".docx")):
            name = made.relative_to(folder)
            pdfs = (made.with_suffix(".pdf"), made.with_suffix(".lo.pdf"))
            opened = pdfs[1].exists()  # LibreOffice writes nothing for a file it cannot open
            found = (
                compare(*pdfs, words_of(made), fixed=made.suffix == ".pptx") if opened else ["LibreOffice made no PDF"]
            )
            problems += [f"{name}: {problem}" for problem in found]
            print(f"{name}: {f'{len(found)} problems' if found else 'as tabard drew it'}")
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


# --- unchanged --------------------------------------------------------------------------------------------------------


def git(*arguments: str) -> str:
    """Run git in the repository.

    Returns:
        What it printed.
    """
    return subprocess.run(["git", *arguments], cwd=ROOT, check=True, capture_output=True, text=True).stdout  # noqa: S603, S607  (git, our own arguments)


def examples(out: Path, source: Path) -> tuple[dict[Path, Path], dict[str, str]]:
    """Run every example script with the package in `source` first on the path, each into its folder of `out`.

    Returns:
        Every PDF, PNG and HTML file they wrote, by its path in `out`; and the scripts that failed, with the end of what
        they printed.
    """
    failed = {}
    for script in sorted((ROOT / "examples").glob("*.py")):
        (out / script.stem).mkdir(parents=True)
        ran = subprocess.run(  # noqa: S603  (our interpreter and our own scripts)
            [sys.executable, str(script), str(out / script.stem / "out")],
            cwd=out / script.stem,
            env=os.environ | {"PYTHONPATH": str(source)},
            capture_output=True,
            text=True,
            check=False,
        )
        if ran.returncode:
            failed[script.stem] = ran.stderr[-2000:]
    made = {path.relative_to(out): path for path in out.rglob("*") if path.suffix in COMPARED}
    return {name: data for name, data in made.items() if name.parts[0] not in failed}, failed


def without_office_changes(source: Path, base: str, names: list[str]) -> None:
    """Write `base`'s version of each Office writer in `names` over its copy under `source` (a folder holding a copy of
    `src/tabard` as `tabard`); a writer `base` did not have is removed."""
    for name in names:
        target = source / name.removeprefix("src/")
        old = subprocess.run(["git", "show", f"{base}:{name}"], cwd=ROOT, capture_output=True, check=False)  # noqa: S603, S607  (git, our own arguments)
        if old.returncode:
            target.unlink()  # new since BASE
        else:
            target.write_bytes(old.stdout)


def unchanged(base: str) -> int:
    """The `unchanged` check of the module's docstring, against `base` (where the tree's history left it)."""
    base = git("merge-base", base, "HEAD").strip()
    changed = set(git("diff", "--name-only", base).split()) | set(
        git("ls-files", "--others", "--exclude-standard").split()
    )
    touched = sorted(changed & set(OFFICE))
    if not touched:
        print(f"check_office unchanged: no Office writer differs from {base}: nothing to check")
        return 0
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        shutil.copytree(ROOT / "src/tabard", folder / "before/tabard", ignore=shutil.ignore_patterns("__pycache__"))
        without_office_changes(folder / "before", base, touched)
        before, needs_change = examples(folder / "made-before", folder / "before")
        after, broken = examples(folder / "made-after", ROOT / "src")
        if broken:
            sys.exit(f"check_office unchanged: examples/{', '.join(broken)}.py failed:\n{next(iter(broken.values()))}")
        for (
            script
        ) in needs_change:  # it uses what the change adds to a writer: BASE's cannot run it, nothing to compare
            print(
                f"check_office unchanged: examples/{script}.py needs this change's writers (fails with BASE's): skipped"
            )
        after = {name: path for name, path in after.items() if name.parts[0] not in needs_change}
        differ: dict[Path, list[str]] = {}
        for made in sorted(before.keys() | after.keys()):
            found = same(before[made], after[made]) if made in before and made in after else ["made by one side only"]
            if found:
                differ[made] = found
    for made, problems in differ.items():
        for problem in problems:
            print(f"check_office unchanged: {made}: {problem}", file=sys.stderr)
    print(f"check_office unchanged: {len(after)} PDF, PNG and HTML files from the examples, {len(differ)} differ")
    return 1 if differ else 0


def same(before: Path, after: Path) -> list[str]:
    """What a reader sees differ between `before` and `after`, two files of one example from BASE and from the tree:
    for a PDF, `compare` of every word (its page, and its place and size within its own height and `SIZE`), the pages'
    grounds and drawings; for a PNG page, its size, and more than `PIXELS` of its pixels changed by more than `SHADE`;
    for an HTML page, its visible text and its elements' nesting (`Seen`).

    Returns:
        One line per difference; none when a reader sees the same.
    """
    if before.suffix == ".pdf":
        return compare(before, after, None, fixed=True)
    if before.suffix == ".png":
        from PIL import Image, ImageChops

        with Image.open(before) as one, Image.open(after) as other:
            if one.size != other.size:
                return [f"{other.size[0]} by {other.size[1]} px, {one.size[0]} by {one.size[1]} before"]
            red, green, blue, alpha = ImageChops.difference(one.convert("RGBA"), other.convert("RGBA")).split()
            largest = ImageChops.lighter(ImageChops.lighter(red, green), ImageChops.lighter(blue, alpha))
            changed = largest.point([255 if level > SHADE * 255 else 0 for level in range(256)]).histogram()[255]
            share = changed / (one.size[0] * one.size[1])
        return [f"{share:.3%} of its pixels changed, at most {PIXELS:.2%}"] if share > PIXELS else []
    seen = [Seen(), Seen()]
    for reader, path in zip(seen, (before, after), strict=True):
        reader.feed(path.read_text(encoding="utf-8"))
    first, second = (reader.seen for reader in seen)
    if first == second:
        return []
    at = next(
        (index for index, (one, other) in enumerate(zip(first, second, strict=False)) if one != other),
        min(len(first), len(second)),
    )
    return [f"from item {at}: {second[at : at + 3]}, before {first[at : at + 3]}"]


class Seen(html.parser.HTMLParser):
    """What a reader sees of an HTML page: each element opening and closing, and the text between them (its spaces
    collapsed), in order; not the text of a script or a style, nor any attribute (styles, data, ids)."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:  # noqa: D102  (the parser's)
        self.seen.append(f"<{tag}>")
        self.hidden += tag in ("script", "style")

    def handle_endtag(self, tag: str) -> None:  # noqa: D102  (the parser's)
        self.seen.append(f"</{tag}>")
        self.hidden -= tag in ("script", "style")

    def handle_data(self, data: str) -> None:  # noqa: D102  (the parser's)
        words = " ".join(data.split())
        if words and not self.hidden:
            self.seen.append(words)


def main(argv: list[str] | None = None) -> int:
    """Run the command `argv` names.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(
        description="Check tabard's Office files in LibreOffice and against the PDF and HTML"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "render", help="compare LibreOffice's PDF of each theme's documents with tabard's"
    ).add_argument("--keep", type=Path, help="a folder to keep the files in")
    commands.add_parser(
        "unchanged", help="the examples' PDF, PNG and HTML as a reader sees them, with BASE's Office writers and ours"
    ).add_argument("base")
    arguments = parser.parse_args(argv)
    if arguments.command == "render":
        return render(arguments.keep)
    return unchanged(arguments.base)


if __name__ == "__main__":
    sys.exit(main())
