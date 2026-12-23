"""The examples an agent learns from run as written: every script in examples/ and every docstring example of the
public names (`tabard.__all__`), each in an empty working directory, so the files they save land there."""

import doctest
import runpy
from pathlib import Path

import pytest

import tabard

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"
EXAMPLES = sorted(EXAMPLES_DIR.rglob("*.py"))
PUBLIC = [name for name in tabard.__all__ if not name.startswith("_")]


@pytest.mark.parametrize("script", EXAMPLES, ids=[str(path.relative_to(EXAMPLES_DIR)) for path in EXAMPLES])
def test_an_example_script_runs_and_reports_no_problems(script, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", [str(script), str(tmp_path / "out")])
    runpy.run_path(str(script), run_name="__main__")  # each example asserts that it found no problems
    assert any((tmp_path / "out").iterdir())


@pytest.mark.parametrize("name", PUBLIC)
def test_the_docstring_examples_of_a_public_name_run(name, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS)
    for test in doctest.DocTestFinder().find(getattr(tabard, name), name, globs=dict(vars(tabard))):
        runner.run(test)
    assert runner.summarize(verbose=False).failed == 0


def test_every_public_function_and_the_documents_show_an_example():
    shown = {
        name
        for name in PUBLIC
        if any(test.examples for test in doctest.DocTestFinder().find(getattr(tabard, name), name))
    }
    functions = {name for name in PUBLIC if callable(getattr(tabard, name)) and name[0].islower()}
    assert functions | {"Brand", "Report"} <= shown
