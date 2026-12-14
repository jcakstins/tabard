"""The pictures of the README (the guides' own are drawn when the documentation site is built: `poe docs`), drawn by
running its own code, and the guides (`docs/guides/`) and the agent skill's pages (`plugin/skills/using-tabard/`)
checked the same way: every ```python block runs as written, page after page in `PAGES` order and in order within a
page, in one empty folder where each ```toml block that starts with `# <path>` is written to that path first, and each
`tabard ...` line of a ```bash or ```shell block (`uvx --from TABARD tabard ...` in the skill) runs as the command,
which must succeed. So the samples are checked and the pictures are what they make.

Each picture gets a frame of faint white (Pillow): invisible on a light page, an edge on a dark one, where an ink
cover would otherwise melt into GitHub's dark ground.

Run it with a folder to write into (default `docs/images`): `python examples/readme.py`.
"""

import contextlib
import re
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

import tabard as tb
from tabard.cli import main

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ROOT / "docs" / "guides"
SKILL = ROOT / "plugin" / "skills" / "using-tabard"
out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs" / "images").resolve()

PAGES = [  # brands before reports and decks: their kit samples use the Fernhill kit the brands guide writes
    ROOT / "README.md",
    *(
        GUIDES / f"{name}.md"
        for name in (
            "getting-started",
            "brands",
            "reports",
            "papers",
            "pages",
            "documents",
            "decks",
            "office",
            "charts",
            "diagrams",
            "diagrams-boxes",
            "diagrams-icons",
            "diagrams-mermaid",
            "diagrams-live",
            "diagrams-embed",
            "diagrams-tooltips",
            "diagrams-levels",
            "diagrams-scenes",
            "diagrams-captions",
            "diagrams-zoom",
            "diagrams-export",
            "diagrams-static",
            "cli",
            "checking",
            "ai-agents",
        )
    ),
    SKILL / "SKILL.md",
    *sorted((SKILL / "references").glob("*.md")),
    *sorted((SKILL / "recipes").glob("*.md")),
]
FONTS = {  # the made-up kits' fonts: OFL fonts of the tests, at the paths the samples' kits name
    "kits/fernhill/fonts/Lexend.ttf": ROOT / "tests" / "fonts" / "lexend" / "Lexend-wght.ttf",
    "kits/tidewater/fonts/CourierPrime.ttf": ROOT / "tests" / "fonts" / "courier-prime" / "CourierPrime-Regular.ttf",
}
PICTURES = {  # a file the samples save: its name in `out`
    "pilot-2.png": "quick-numbers.png",
    "results-1.png": "readme-report-summary.png",
    "results-2.png": "readme-report.png",
    "sundays-1.png": "deck-cover.png",
}
EDGE = (255, 255, 255, 64)  # faint white: a frame only a dark page shows
SHOWN = 400  # the README shows a picture about this many pixels wide: its frame is one of them
TOML_PATH = re.compile(r"# (\S+\.toml)\b")
"""A ```toml block's first line naming the file it is (what follows the path is a note to the reader)."""
COMMAND = re.compile(r"^(?:uvx --from TABARD )?tabard\b(.*)$", flags=re.MULTILINE)
"""A command line of a page: the arguments after `tabard`."""


def run(line: str) -> int:
    """Run a page's `tabard` command line in this process, as the shell would.

    Returns:
        Its exit code (argparse ends `--version` and `--help` by raising `SystemExit`).
    """
    try:
        return main(shlex.split(line, comments=True))
    except SystemExit as end:
        return int(end.code or 0)


assert set(GUIDES.glob("*.md")) | set(SKILL.rglob("*.md")) <= set(PAGES), "a page is missing from PAGES"
problems: list[tb.Problem] = []
failed: list[str] = []
with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
    for target, source in FONTS.items():
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        for kind, code in re.findall(r"^```(python|toml|bash|shell)\n(.*?)^```$", text, flags=re.MULTILINE | re.DOTALL):
            if kind in {"bash", "shell"}:
                failed += [f"{page.name}: tabard{line}" for line in COMMAND.findall(code) if run(line) != 0]
                continue
            if kind == "toml":
                named = TOML_PATH.match(code)
                assert named, f"{page.name}: a ```toml block starts with `# <path>.toml`"
                path = Path(named.group(1))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(code, encoding="utf-8")
                continue
            names: dict[str, object] = {}
            exec(code, names)  # noqa: S102  the pages' own code, which this script exists to run
            problems += [
                p for v in names.values() if isinstance(v, tb.Report | tb.Deck | tb.Document) for p in v.lint()
            ]
    out.mkdir(parents=True, exist_ok=True)
    for made, name in PICTURES.items():
        with Image.open(made) as page:
            framed = ImageOps.expand(page.convert("RGBA"), border=round(page.width / SHOWN), fill=EDGE)
            framed.save(out / name, optimize=True)
assert problems == [], problems
assert failed == [], failed
