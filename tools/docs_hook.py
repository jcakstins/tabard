"""The documentation site's MkDocs hook (`mkdocs.yml`): the guides' code runs at build time and each page shows what it
made, so every sample is checked and every picture is its real output, made fresh and never committed.

Every ```python block of a page in `docs/guides/` and of `docs/index.md` runs as `examples/readme.py` runs them:
pages in the site's order, blocks in page order, in one empty folder where each ```toml block whose first line is
`# <path>` is written to that path first (so a guide's kit serves the pages after it). Under each block the page shows
what the block made: what it printed, its PNG and GIF pictures, its HTML pages live in a frame, links to its other
files (PDF, SVG, Office). A block that raises fails the build, and so does a name of `tabard.__all__` the API
reference leaves out. A link to a file outside `docs/` points at the repository instead.
"""

import contextlib
import io
import posixpath
import re
import shutil
import tempfile
from pathlib import Path

from mkdocs.config.defaults import MkDocsConfig
from mkdocs.exceptions import PluginError
from mkdocs.structure.files import File, Files
from mkdocs.structure.nav import Navigation
from mkdocs.structure.pages import Page

import tabard

ROOT = Path(__file__).resolve().parents[1]
BLOCK = re.compile(r"^```(python|toml)\n(.*?)^```$", flags=re.MULTILINE | re.DOTALL)
TOML_PATH = re.compile(r"# (\S+\.toml)\b")
"""A ```toml block's first line naming the file it is."""
LINK = re.compile(r"\]\((?!\w+:|#|/)([^)\s]+)\)")
"""A Markdown link's relative target."""
DOCUMENTED = re.compile(r"^::: tabard\.(\w+)$", flags=re.MULTILINE)
"""A name the API reference documents."""
FONTS = {  # the made-up kits' fonts: OFL fonts of the tests, at the paths the guides' kits name (as examples/readme.py)
    "kits/fernhill/fonts/Lexend.ttf": ROOT / "tests" / "fonts" / "lexend" / "Lexend-wght.ttf",
    "kits/tidewater/fonts/CourierPrime.ttf": ROOT / "tests" / "fonts" / "courier-prime" / "CourierPrime-Regular.ttf",
}
FILES = {"research-paper.bib": ROOT / "examples" / "showcase" / "research-paper.bib"}  # the showcase page reads it
THEME_FONTS = ROOT / "src" / "tabard" / "kits" / "tabard" / "fonts"
"""The built-in theme's fonts, which the site itself is set in."""
RUN = "_run"  # where the site serves what the blocks made

made: dict[str, list[tuple[str, list[str]]]] = {}
"""Per page (its source path in `docs/`): what each ```python block printed and the files it wrote, in order."""
_folders: list[tempfile.TemporaryDirectory[str]] = []


def runs(page: str) -> bool:
    """Whether the code of a page runs at build time."""
    return page.startswith("guides/") or page == "index.md"


def snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    """Every file under `folder`, by its path relative to it, with its change time and size."""
    return {
        p.relative_to(folder).as_posix(): (p.stat().st_mtime_ns, p.stat().st_size)
        for p in folder.rglob("*")
        if p.is_file()
    }


def run_page(source: str, page: str, folder: Path, served: Path) -> list[tuple[str, list[str]]]:
    """Run a page's blocks in `folder`, the current folder: per ```python block, what it printed and wrote. What a block
    wrote is copied to `served`, at its place in the site, before the next block runs (which may write the same name).
    """
    results: list[tuple[str, list[str]]] = []
    for kind, code in BLOCK.findall(source):
        if kind == "toml":
            named = TOML_PATH.match(code)
            if named:
                path = Path(named.group(1))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(code, encoding="utf-8")
            continue
        before = snapshot(folder)
        printed = io.StringIO()
        try:
            with contextlib.redirect_stdout(printed):
                exec(code, {"__name__": "__main__"})  # noqa: S102  the guides' own code, which this hook exists to run
        except Exception as error:
            number = len(results) + 1
            raise PluginError(f"{page}: Python block {number} failed: {type(error).__name__}: {error}") from error
        after = snapshot(folder)
        written = sorted(p for p, stamp in after.items() if before.get(p) != stamp)
        for name in written:
            copy = served / place(page, len(results) + 1, name)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / name, copy)
        results.append((printed.getvalue(), written))
    return results


def place(page: str, number: int, name: str) -> str:
    """Where the site serves the file `name` that block `number` of `page` wrote."""
    return f"{RUN}/{page.removesuffix('.md')}/{number}/{name}"


def on_files(files: Files, config: MkDocsConfig, **_: object) -> None:
    """Serve the built-in theme's fonts at `fonts/` (`stylesheets/tabard.css` names them), and fail when a name of
    `tabard.__all__` has no `::: tabard.<name>` in the API reference (`docs/reference/`)."""
    for font in THEME_FONTS.glob("*.ttf"):
        files.append(File.generated(config, f"fonts/{font.name}", abs_src_path=str(font)))
    documented = {
        name
        for file in files.documentation_pages()
        if file.src_uri.startswith("reference/")
        for name in DOCUMENTED.findall(file.content_string)
    }
    missing = sorted(set(tabard.__all__) - {"__version__"} - documented)
    if missing:
        raise PluginError(
            f"the API reference (docs/reference/) leaves out {', '.join(missing)}: add `::: tabard.<name>`"
        )


def on_nav(nav: Navigation, config: MkDocsConfig, files: Files) -> None:
    """Run the code of every page that runs, in the site's order, and serve what it made."""
    made.clear()
    folder_handle = tempfile.TemporaryDirectory(prefix="tabard-docs-")
    _folders.append(folder_handle)
    folder = Path(folder_handle.name)
    for target, font in (FONTS | FILES).items():
        (folder / target).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(font, folder / target)
    served_handle = tempfile.TemporaryDirectory(prefix="tabard-docs-served-")
    _folders.append(served_handle)
    served = Path(served_handle.name)
    with contextlib.chdir(folder):
        for file in (page.file for page in nav.pages):
            if not runs(file.src_uri):
                continue
            made[file.src_uri] = run_page(file.content_string, file.src_uri, folder, served)
            for number, (_, written) in enumerate(made[file.src_uri], start=1):
                for name in written:
                    uri = place(file.src_uri, number, name)
                    files.append(File.generated(config, uri, abs_src_path=str(served / uri)))


def shown(page: str, number: int, printed: str, written: list[str]) -> str:
    """What a page shows under its block `number`: the output, pictures, live pages, links."""

    def link(name: str) -> str:
        return posixpath.relpath(place(page, number, name), posixpath.dirname(page) or ".")

    parts = []
    if printed.strip():
        parts.append(f'```text title="Output"\n{printed.rstrip()}\n```')
    pictures = [n for n in written if n.endswith((".png", ".gif"))]
    if pictures:
        images = "\n".join(f"![{n}]({link(n)}){{ loading=lazy }}" for n in pictures)
        wide = " tabard-run--one" if len(pictures) == 1 else ""
        parts.append(f'<div class="tabard-run{wide}" markdown>\n{images}\n</div>')
    parts += [
        f'<iframe class="tabard-live" src="{link(n)}" title="{n}, live" loading="lazy"></iframe>'
        for n in written
        if n.endswith(".html")
    ]
    others = [n for n in written if not n.endswith((".png", ".gif", ".html"))]
    if others:
        parts.append("Files: " + " · ".join(f"[`{n}`]({link(n)})" for n in others))
    return "\n\n".join(parts)


def repository_link(target: str, page: str, config: MkDocsConfig) -> str:
    """A relative link's target, or the repository's page for a file outside `docs/`."""
    path, _, anchor = target.partition("#")
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(page), path))
    if not resolved.startswith("../"):
        return target
    in_repository = posixpath.normpath(posixpath.join("docs", resolved))
    return f"{config.repo_url}/blob/main/{in_repository}" + (f"#{anchor}" if anchor else "")


def on_page_markdown(markdown: str, page: Page, config: MkDocsConfig, **_: object) -> str:
    """Show what each block made under it, and point links outside `docs/` at the repository."""
    src = page.file.src_uri
    markdown = LINK.sub(lambda m: f"]({repository_link(m.group(1), src, config)})", markdown)
    if src not in made:
        return markdown
    results = iter(made[src])
    count = 0

    def under(block: re.Match[str]) -> str:
        nonlocal count
        if block.group(1) != "python":
            return block.group(0)
        count += 1
        output = shown(src, count, *next(results))
        return f"{block.group(0)}\n\n{output}" if output else block.group(0)

    return BLOCK.sub(under, markdown)


def on_shutdown() -> None:
    """Remove the folders the blocks ran in."""
    for folder in _folders:
        folder.cleanup()
    _folders.clear()
