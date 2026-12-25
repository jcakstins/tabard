"""tools/gate_scope.py leaves out the Rust tasks that compile, in `poe check`, when a change touches no Rust, and never
when it might.

The commands it is asked to run leave a file behind, so a test sees whether one ran."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.tooling

ROOT = Path(__file__).resolve().parents[2]


def _load():
    sys.path.insert(0, str(ROOT / "tools"))  # the tool imports its sibling, pre_push
    spec = importlib.util.spec_from_file_location("gate_scope", ROOT / "tools" / "gate_scope.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate_scope = _load()


@pytest.mark.parametrize(
    ("changed", "touched"),
    [
        pytest.param(["crates/core/src/lib.rs"], True, id="a source file of a crate"),
        pytest.param(["crates/core/tests/it/main.rs"], True, id="a test of a crate"),
        pytest.param(["Cargo.lock"], True, id="the lock file"),
        pytest.param(["deny.toml"], True, id="a Rust config at the root"),
        pytest.param(["src/tabard/report.py", "docs/api.md"], False, id="Python and a page"),
        pytest.param(["src/tabard/kits/tabard/tabard.toml"], False, id="a kit's file, not Rust's config"),
        pytest.param(["src/tabard/report.py", "crates/python/src/lib.rs"], True, id="Python and a crate"),
    ],
)
def test_the_rust_patterns_of_the_project_match_what_can_change_a_rust_task(changed, touched):
    patterns = gate_scope._patterns("rust")  # noqa: SLF001  the project's own list is what this test is about
    assert gate_scope.touches(changed, patterns) is touched


MARK = "import pathlib; pathlib.Path('{}.ran').touch()"


def run(repo, *command, scope=None):
    env = {**repo.env, **({"GATE_SCOPE": scope} if scope else {})}
    return subprocess.run(
        [sys.executable, str(ROOT / "tools" / "gate_scope.py"), "rust", "--", *command],
        cwd=repo.path,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def marker(name, exit_code=0):
    """A command that leaves `name.ran` in the working directory and exits with `exit_code`."""
    return [sys.executable, "-c", MARK.format(name) + f"; raise SystemExit({exit_code})"]


def ran(repo):
    return sorted(path.name for path in repo.path.glob("*.ran"))


def branch_with(repo, files):
    repo.commit("chore: start", {"start.txt": "start"})
    repo.push()
    repo.git("switch", "-q", "-c", "feat/change")
    repo.commit("feat: change", files)


def test_a_change_without_rust_skips_the_command_and_says_which_and_why(git_repo):
    branch_with(git_repo, {"src/code.py": "x = 1"})
    done = run(git_repo, *marker("first"), scope="changed")
    assert done.returncode == 0, done.stderr
    assert "skipped" in done.stdout
    assert "GATE_SCOPE=all" in done.stdout
    assert ran(git_repo) == []


def test_a_change_to_a_crate_runs_the_command(git_repo):
    branch_with(git_repo, {"src/code.py": "x = 1", "crates/core/src/lib.rs": "// changed"})
    done = run(git_repo, *marker("first"), scope="changed")
    assert done.returncode == 0, done.stderr
    assert "skipped" not in done.stdout
    assert ran(git_repo) == ["first.ran"]


def test_the_commands_exit_code_is_the_tools(git_repo):
    branch_with(git_repo, {"crates/core/src/lib.rs": "// changed"})
    assert run(git_repo, *marker("fails", 3), scope="changed").returncode == 3


@pytest.mark.parametrize("scope", [None, "all"], ids=["a task run by itself", "GATE_SCOPE=all"])
def test_the_command_runs_whatever_changed_unless_asked_to_scope(git_repo, scope):
    branch_with(git_repo, {"src/code.py": "x = 1"})
    assert run(git_repo, *marker("first"), scope=scope).returncode == 0
    assert ran(git_repo) == ["first.ran"]


def test_the_command_runs_when_there_is_nothing_to_compare_with(git_repo):
    git_repo.commit("chore: start", {"start.txt": "start"})  # on main, no origin/main: no base
    assert run(git_repo, *marker("first"), scope="changed").returncode == 0
    assert ran(git_repo) == ["first.ran"]


def test_the_command_runs_on_main_when_nothing_differs_from_it(git_repo):
    git_repo.commit("chore: start", {"start.txt": "start"})
    git_repo.push()
    assert run(git_repo, *marker("first"), scope="changed").returncode == 0
    assert ran(git_repo) == ["first.ran"]


@pytest.mark.parametrize("argv", [[], ["rust"], ["rust", "--"], ["--", "true"]])
def test_a_wrong_call_is_refused(git_repo, argv):
    done = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "gate_scope.py"), *argv],
        cwd=git_repo.path,
        env=git_repo.env,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 2
