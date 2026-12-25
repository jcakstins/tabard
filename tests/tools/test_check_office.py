"""`tools/check_office.py unchanged BASE` answers whether the change to an Office writer altered any other output, and
only that: a change elsewhere in the same range (the Rust core, a layout that moves the HTML) is no failure. Each test
is a rehearsal in a throwaway repository (tests/tools/conftest.py) holding a stand-in package whose example script
writes an HTML page, with a copy of the tool, run with the real git."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PAGE = """import sys
from pathlib import Path

from tabard import layout
from tabard.outputs import pptx

out = Path(sys.argv[1])
out.mkdir()
(out / "page.html").write_text(f"<p>{layout.TITLE}</p><p>{pptx.%s}</p>")
"""
"""An example (`%s`: the writer's name it shows) that writes the page the package's `layout.TITLE` and that make."""


@pytest.fixture
def repo(git_repo):
    """A project on `main` with an Office writer, a layout, an example whose page shows the layout's title and the
    writer's `LABEL`, the Rust core and the tool; a branch `work` starts there. `PLACE` shows on no page."""
    (git_repo.path / "tools").mkdir()
    shutil.copy(ROOT / "tools/check_office.py", git_repo.path / "tools/check_office.py")
    git_repo.commit(
        "chore: start",
        {
            "src/tabard/__init__.py": "",
            "src/tabard/layout.py": 'TITLE = "Quarter"\n',
            "src/tabard/outputs/__init__.py": "",
            "src/tabard/outputs/pptx.py": 'LABEL = "Deck"\nPLACE = 1\n',
            "examples/page.py": PAGE % "LABEL",
            "crates/core/src/lib.rs": "// core\n",
        },
    )
    git_repo.git("switch", "-q", "-c", "work")
    return git_repo


def check(repo):
    return subprocess.run(
        [sys.executable, "tools/check_office.py", "unchanged", "main"],
        cwd=repo.path,
        env=repo.env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def test_no_change_to_an_office_writer_has_nothing_to_check(repo):
    repo.commit("fix: reword the title", {"src/tabard/layout.py": 'TITLE = "Third quarter"\n'})
    result = check(repo)
    assert result.returncode == 0, result.stderr
    assert "nothing to check" in result.stdout


def test_an_office_change_that_leaves_every_other_output_alone_passes(repo):
    repo.commit("fix(pptx): place the notes lower", {"src/tabard/outputs/pptx.py": 'LABEL = "Deck"\nPLACE = 2\n'})
    result = check(repo)
    assert result.returncode == 0, result.stderr
    assert "1 PDF, PNG and HTML files from the examples, 0 differ" in result.stdout


def test_an_office_change_that_alters_another_output_fails_naming_the_file(repo):
    repo.commit("fix(pptx): rename the label", {"src/tabard/outputs/pptx.py": 'LABEL = "Slides"\nPLACE = 1\n'})
    result = check(repo)
    assert result.returncode == 1
    assert "page/out/page.html" in result.stderr


def test_a_change_to_the_rust_core_beside_the_office_change_is_not_a_refusal(repo):
    repo.commit("fix(pptx): place the notes lower", {"src/tabard/outputs/pptx.py": 'LABEL = "Deck"\nPLACE = 2\n'})
    repo.commit(
        "feat(core): measure more", {"crates/core/src/lib.rs": "// core, measuring more\n", "Cargo.lock": "1\n"}
    )
    result = check(repo)
    assert result.returncode == 0, result.stderr
    assert "needs a build" not in result.stderr


def test_a_change_to_another_output_beside_the_office_change_is_not_blamed_on_it(repo):
    repo.commit("fix(pptx): place the notes lower", {"src/tabard/outputs/pptx.py": 'LABEL = "Deck"\nPLACE = 2\n'})
    repo.commit("feat(layout)!: retitle the page", {"src/tabard/layout.py": 'TITLE = "Third quarter"\n'})
    result = check(repo)
    assert result.returncode == 0, result.stderr
    assert "0 differ" in result.stdout


def test_an_uncommitted_office_change_is_checked_too(repo):
    repo.write("src/tabard/outputs/pptx.py", 'LABEL = "Slides"\nPLACE = 1\n')
    result = check(repo)
    assert result.returncode == 1
    assert "page/out/page.html" in result.stderr


def test_an_example_that_needs_what_the_change_adds_to_a_writer_is_skipped_not_failed(repo):
    repo.commit(
        "feat(pptx): add a footer",
        {
            "src/tabard/outputs/pptx.py": 'LABEL = "Deck"\nPLACE = 1\nFOOTER = "End"\n',
            "examples/footer.py": PAGE % "FOOTER",
        },
    )
    result = check(repo)
    assert result.returncode == 0, result.stderr
    assert "examples/footer.py needs this change's writers" in result.stdout
    assert "1 PDF, PNG and HTML files from the examples, 0 differ" in result.stdout


def _office_tool():
    spec = importlib.util.spec_from_file_location("check_office", ROOT / "tools/check_office.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_libreoffice_gets_every_font_every_built_in_theme_sets_its_text_in():
    """A theme whose font LibreOffice cannot find is set in a substitute, and its words reflow: the check would blame
    the Office writer for a font the container lacks. A font file wherever tabard keeps it (a kit's folder or the
    shared fonts) is under a folder the container mounts."""
    from tabard.brand import BUILT_IN, Brand

    arguments = _office_tool().font_mounts()
    mounted = [Path(argument.split(":/usr/local/share/fonts/")[0]) for argument in arguments if argument != "-v"]
    missing = {
        f"{name}: {font.name}"
        for name in BUILT_IN
        for font in Brand.load(name).font_files
        if not any(folder in font.parents for folder in mounted)
    }
    assert not missing
