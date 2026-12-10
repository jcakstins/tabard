"""The package's layering: which way imports may point (import-linter, configured in pyproject.toml, following the
module map of docs/design.md). Each layer may import only the layers below it, and modules on one row import neither
the other; only `engine` imports `_native` (a second contract). The Rust extension's home (`_native`) imports only
`errors`: the extension imports its error classes when it first raises one.

These are architecture tests: their subject is the package's structure (its import graph and the modules a fresh
import loads), so, unlike behaviour tests, they read source (the linter).
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import tabard

PACKAGE = Path(tabard.__file__).parent
ROOT = PACKAGE.parent.parent  # the repository: pyproject.toml holds the contracts
LINT_IMPORTS = Path(sys.executable).with_name("lint-imports")  # `uv run lint-imports` from the repository root

LAYERS = "Layers: entry > assemble > write > paginate > describe > style > native > shared"
PROTECTED = "Only engine imports the Rust extension"
WRITERS = "Writers: each kind of output on its own"


def lint(cwd: Path, pythonpath: Path | None = None) -> subprocess.CompletedProcess:
    # a wide terminal, so that a contract's name is on one line however long it is
    environment = {**os.environ, "COLUMNS": "1000", **({"PYTHONPATH": str(pythonpath)} if pythonpath else {})}
    return subprocess.run(
        [str(LINT_IMPORTS), "--no-cache"], cwd=cwd, env=environment, capture_output=True, encoding="utf-8", check=False
    )


def lint_a_copy_with(tmp_path: Path, module: str, line: str) -> subprocess.CompletedProcess:
    """Lint a copy of the package (and its contracts) in which `module` also has the import `line`."""
    shutil.copytree(PACKAGE, tmp_path / "tabard", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "pyproject.toml", tmp_path)
    target = tmp_path / "tabard" / module
    target.write_text(target.read_text(encoding="utf-8") + f"\n{line}  # injected by the test\n", encoding="utf-8")
    return lint(tmp_path, pythonpath=tmp_path)


def test_the_package_keeps_every_import_contract():
    result = lint(ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    # the contract was really checked (a dropped or renamed one cannot pass silently)
    for contract in (LAYERS, PROTECTED, WRITERS):
        assert re.search(rf"{re.escape(contract)} KEPT", result.stdout), result.stdout


# One forbidden import per rule, each in a copy of the package: the linter must fail, naming the module and the rule.
FORBIDDEN = {
    "errors to cli": ("errors.py", "import tabard.cli", "tabard.errors", LAYERS),
    "errors to the Rust extension's home": (
        "errors.py",
        "from tabard._native import _core",
        "tabard.errors",
        LAYERS,
    ),
    "the Rust extension's home to cli": (
        "_native/__init__.py",
        "import tabard.cli",
        "tabard._native",
        LAYERS,
    ),
    "cli to main": ("cli.py", "import tabard.__main__", "tabard.cli", LAYERS),
    "engine to cli": ("engine.py", "import tabard.cli", "tabard.engine", LAYERS),
    "errors to problems, on its own row": ("errors.py", "import tabard.problems", "tabard.errors", LAYERS),
    "problems to errors, on its own row": ("problems.py", "import tabard.errors", "tabard.problems", LAYERS),
    "cli to the Rust extension, past the engine": (
        "cli.py",
        "from tabard._native import _core",
        "tabard.cli",
        PROTECTED,
    ),
    "brand to cli": ("brand.py", "import tabard.cli", "tabard.brand", LAYERS),
    "brand to blocks": ("brand.py", "import tabard.blocks", "tabard.brand", LAYERS),
    "blocks to cli": ("blocks.py", "import tabard.cli", "tabard.blocks", LAYERS),
    "blocks to pages": ("blocks.py", "import tabard.pages", "tabard.blocks", LAYERS),
    "pages to the writers": ("pages/__init__.py", "import tabard.outputs.paged", "tabard.pages", LAYERS),
    "the writers to report": ("outputs/paged.py", "import tabard.report", "tabard.outputs.paged", LAYERS),
    "report to cli": ("report.py", "import tabard.cli", "tabard.report", LAYERS),
    "report to deck, on its own row": ("report.py", "import tabard.deck", "tabard.report", LAYERS),
    "deck to report, on its own row": ("deck.py", "import tabard.report", "tabard.deck", LAYERS),
    "the slideshow to the pages' files, on its own row": (
        "outputs/slideshow.py",
        "import tabard.outputs.paged",
        "tabard.outputs.slideshow",
        WRITERS,
    ),
    "the shared HTML to a writer": (
        "outputs/html.py",
        "import tabard.outputs.slideshow",
        "tabard.outputs.html",
        WRITERS,
    ),
    "pages to the Rust extension, past the engine": (
        "pages/__init__.py",
        "from tabard._native import _core",
        "tabard.pages",
        PROTECTED,
    ),
    "blocks to the Rust extension, past the engine": (
        "blocks.py",
        "from tabard._native import _core",
        "tabard.blocks",
        PROTECTED,
    ),
    "blocks to diagram": ("blocks.py", "import tabard.diagram", "tabard.blocks", LAYERS),
    "drawing to blocks": ("drawing.py", "import tabard.blocks", "tabard.drawing", LAYERS),
    "charts to blocks": ("charts.py", "import tabard.blocks", "tabard.charts", LAYERS),
    "drawing to charts": ("drawing.py", "import tabard.charts", "tabard.drawing", LAYERS),
    "diagram to cli": ("diagram.py", "import tabard.cli", "tabard.diagram", LAYERS),
    "diagram to the Rust extension, past the engine": (
        "diagram.py",
        "from tabard._native import _core",
        "tabard.diagram",
        PROTECTED,
    ),
    "brand to the Rust extension, past the engine": (
        "brand.py",
        "from tabard._native import _core",
        "tabard.brand",
        PROTECTED,
    ),
}


@pytest.mark.parametrize(("module", "line", "importer", "contract"), FORBIDDEN.values(), ids=FORBIDDEN.keys())
def test_a_forbidden_import_breaks_its_contract(module, line, importer, contract, tmp_path):
    result = lint_a_copy_with(tmp_path, module, line)
    assert result.returncode != 0
    assert re.search(rf"{re.escape(contract)} BROKEN", result.stdout), result.stdout + result.stderr
    assert importer in result.stdout, result.stdout


ALLOWED = {
    "cli to errors": ("cli.py", "import tabard.errors"),
    "cli to the engine": ("cli.py", "import tabard.engine"),
    "the engine to the Rust extension": ("engine.py", "from tabard._native import _core"),
    "the Rust extension's home to errors": ("_native/__init__.py", "import tabard.errors"),
    "cli to brand": ("cli.py", "import tabard.brand"),
    "cli to blocks": ("cli.py", "import tabard.blocks"),
    "blocks to problems": ("blocks.py", "import tabard.problems"),
    "brand to the engine": ("brand.py", "import tabard.engine"),
    "brand to problems": ("brand.py", "import tabard.problems"),
    "cli to report": ("cli.py", "import tabard.report"),
    "report to the writers": ("report.py", "import tabard.outputs.paged"),
    "the writers to pages": ("outputs/paged.py", "import tabard.pages"),
    "a writer to the shared HTML": ("outputs/slideshow.py", "import tabard.outputs.html"),
    "pages to the engine": ("pages/__init__.py", "import tabard.engine"),
    "diagram to blocks": ("diagram.py", "import tabard.blocks"),
    "blocks to drawing": ("blocks.py", "import tabard.drawing"),
    "blocks to charts": ("blocks.py", "import tabard.charts"),
    "charts to the engine": ("charts.py", "import tabard.engine"),
    "cli to diagram": ("cli.py", "import tabard.diagram"),
}


@pytest.mark.parametrize(("module", "line"), ALLOWED.values(), ids=ALLOWED.keys())
def test_a_layer_may_import_the_layers_below_it(module, line, tmp_path):
    result = lint_a_copy_with(tmp_path, module, line)
    assert result.returncode == 0, result.stdout + result.stderr


def package_modules_loaded_by(module: str) -> list[str]:
    """The modules of the package a fresh interpreter has loaded after importing `module`, besides `module` and
    the packages holding it. The package's own `__init__`, which imports the extension, is replaced by an empty
    package of the same folder (with the version `cli` reads from it), so only what `module` itself imports shows."""
    code = (
        "import importlib.util, json, sys, types\n"
        "package = types.ModuleType('tabard')\n"
        "package.__path__ = list(importlib.util.find_spec('tabard').submodule_search_locations)\n"
        "package.__version__ = '0'\n"
        "sys.modules['tabard'] = package\n"
        f"import {module}\n"
        f"loaded = [m for m in sys.modules if m.startswith('tabard.') and not {module!r}.startswith(m)]\n"
        "json.dump(sorted(loaded), sys.stdout)\n"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, encoding="utf-8", check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize(
    ("module", "leaf"),
    [
        pytest.param("tabard._native._core", True, id="the extension is a leaf"),
        pytest.param("tabard.engine", False, id="a module that imports others is not"),
    ],
)
def test_the_rust_extension_imports_nothing_from_the_package(module, leaf):
    """The import linter checks the extension's home (`_native`) but cannot read the compiled module in it: importing
    the module shows that it loads nothing else of the package either (it imports `errors` only when it first raises an
    `InvalidError`)."""
    assert (package_modules_loaded_by(module) == []) == leaf
