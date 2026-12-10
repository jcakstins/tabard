"""The public API's type gate can fail: `poe api-types` (basedpyright --verifytypes) rejects a public function without
types, naming it, and passes the package as it is.

An architecture test of the tooling: its subject is the `api-types` task in pyproject.toml, so it runs that task, the
way `uv run poe check` does, against a copy of the package put first on the import path.
"""

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.gate

UNTYPED = '''

def untyped(value):
    """A public function with no types."""
    return value
'''


@pytest.fixture
def checkout(project_copy) -> Path:
    return project_copy("pyproject.toml")


def api_types(checkout: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    command = [sys.executable, "-m", "poethepoet", "api-types"]
    environment = {**env, "PYTHONPATH": str(checkout / "src"), "VIRTUAL_ENV": str(Path(sys.executable).parents[1])}
    return subprocess.run(command, cwd=checkout, env=environment, capture_output=True, encoding="utf-8", check=False)


@pytest.mark.control
def test_the_package_as_it_is_has_complete_types(checkout, copy_env):
    result = api_types(checkout, copy_env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert str(checkout / "src" / "tabard") in result.stdout, "the copy, not the project, was checked"


def test_a_public_function_without_types_fails_the_gate_by_name(checkout, copy_env):
    problems = checkout / "src" / "tabard" / "problems.py"
    problems.write_text(problems.read_text(encoding="utf-8") + UNTYPED, encoding="utf-8")
    result = api_types(checkout, copy_env)
    assert result.returncode != 0
    assert "tabard.problems.untyped" in result.stdout
