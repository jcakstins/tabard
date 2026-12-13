"""`tabard check` where no browser runs: what it refuses, and what it says when Playwright or its browser is missing.

What it finds in a page needs Chromium: `tools/check_html.py` (`poe html-render`, CI's browser job) checks it, on
crowded documents that must come back clean and on planted overlaps it must report.
"""

import sys
from importlib import metadata

import pytest
from packaging.requirements import Requirement

import tabard as tb
from tabard.cli import main


@pytest.fixture
def saved(tmp_path):
    """A report saved as HTML."""
    path = tmp_path / "report.html"
    report(path)
    return path


def report(path):
    """Save a one-line report to `path`, in the format its suffix names."""
    checked = tb.Report("Checked")
    checked.add("A line.")
    checked.save(path)


@pytest.mark.parametrize(
    ("name", "says"),
    [
        pytest.param("missing.html", "is not a file", id="a file that is not there"),
        pytest.param("report.pdf", "check opens HTML", id="a PDF: its problems are what save() returns"),
    ],
)
def test_check_refuses_what_it_cannot_open(name, says, tmp_path, capsys):
    if name.endswith(".pdf"):
        report(tmp_path / name)
    assert main(["check", str(tmp_path / name)]) == 1
    err = capsys.readouterr().err
    assert says in err
    assert "Traceback" not in err


def test_without_playwright_check_names_the_extra_to_install(saved, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)  # the package not installed: its import fails
    assert main(["check", str(saved)]) == 1
    assert "pip install 'tabard[check]'" in capsys.readouterr().err


def test_without_its_browser_check_names_the_command_that_installs_it(saved, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "no-browsers"))  # where Playwright finds none
    assert main(["check", str(saved)]) == 1
    assert "playwright install chromium-headless-shell" in capsys.readouterr().err


def test_the_all_extra_installs_every_other_extra():
    """`pip install "tabard[all]"` is all of it: charts, diagrams, Mermaid, matplotlib and what `tabard check` needs."""
    requirements = [Requirement(line) for line in metadata.requires("tabard") or []]
    included = {
        extra
        for requirement in requirements
        if requirement.name == "tabard" and requirement.marker and requirement.marker.evaluate({"extra": "all"})
        for extra in requirement.extras
    }
    assert included == set(metadata.metadata("tabard").get_all("Provides-Extra") or []) - {"all"}
