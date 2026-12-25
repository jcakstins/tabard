"""tools/release.py releases the next version, as the release workflow runs it: it checks the repository and the
version, then bumps the version (patch, minor or major), writes the changelog section, commits, tags and pushes main
and the tag together. Whatever it refuses, it refuses before changing anything; a commit or push that fails leaves
origin as it was.

Each test is a rehearsal in a throwaway repository with a local bare `origin` (tests/tools/conftest.py), with the real
git, uv and git-cliff (this repository's git-cliff configuration). The versions are far from this project's own, so no
test ever holds the project's version (tests/tools/test_no_hard_coded_version.py).
"""

import re
import sys
import tomllib
from pathlib import Path

import pytest

pytestmark = pytest.mark.tooling

ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = "https://example.com/owner/demo"
PREAMBLE = "# Changelog\n\nAll notable changes.\n\n"
FIRST_SECTION = "## [7.1.4] - 2026-10-23\n\nThe first release.\n"
FIRST_LINK = f"[7.1.4]: {REPOSITORY}/releases/tag/v7.1.4\n"
DATED = r"\d{4}-\d{2}-\d{2}"


def git_cliff_tables() -> str:
    """This project's `[tool.git-cliff...]` tables, as written in its pyproject.toml."""
    tables = re.split(r"(?m)^(?=\[)", (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return "".join(table for table in tables if table.startswith("[tool.git-cliff"))


def write_project(git_repo, version: str) -> None:
    """pyproject.toml and uv.lock of a project at `version`."""
    git_repo.write(
        "pyproject.toml",
        f'[project]\nname = "demo"\nversion = "{version}"\nrequires-python = ">=3.12"\ndependencies = []\n\n'
        f'[project.urls]\nRepository = "{REPOSITORY}"\n\n' + git_cliff_tables(),
    )
    lock = git_repo.run_uv("lock")
    assert lock.returncode == 0, lock.stderr


def make_project(git_repo, *, version: str, changelog: str) -> None:
    """A project at `version` on main, pushed to origin."""
    write_project(git_repo, version)
    git_repo.write("CHANGELOG.md", changelog)
    git_repo.commit("feat: first")
    git_repo.push()


def released_once(git_repo) -> None:
    """A project whose v7.1.4 is tagged, with user-facing commits since and some that a changelog leaves out, all
    pushed."""
    make_project(git_repo, version="7.1.4", changelog=PREAMBLE + FIRST_SECTION + "\n" + FIRST_LINK)
    git_repo.git("tag", "-a", "v7.1.4", "-m", "v7.1.4")
    git_repo.commit("feat(glow): add a falloff parameter")
    git_repo.commit("docs: explain the recipes")
    git_repo.commit("fix: stop rounding twice")
    git_repo.push()


def release(git_repo, bump: str, *args: str):
    """Release the next `bump` version and assert it succeeded."""
    result = git_repo.run_tool("release.py", bump, *args)
    assert result.returncode == 0, result.stdout + result.stderr
    return result


def snapshot(git_repo) -> dict:
    """What a refused release must leave as it was, here and on origin."""
    return {
        "head": git_repo.git("rev-parse", "HEAD"),
        "status": git_repo.git("status", "--porcelain"),
        "tags": git_repo.git("tag", "--list"),
        "pyproject": git_repo.read("pyproject.toml"),
        "changelog": git_repo.read("CHANGELOG.md"),
        "origin": git_repo.git("ls-remote", "origin"),
    }


def project_version(git_repo) -> str:
    return tomllib.loads(git_repo.read("pyproject.toml"))["project"]["version"]


def locked_version(git_repo) -> str:
    lock = tomllib.loads(git_repo.read("uv.lock"))
    return next(package["version"] for package in lock["package"] if package["name"] == "demo")


def on_origin(git_repo, ref: str) -> str:
    """The commit `ref` (a branch, or an annotated tag, which is peeled to its commit) names on origin."""
    names = {name: sha for sha, name in (line.split() for line in git_repo.git("ls-remote", "origin").splitlines())}
    return names.get(f"{ref}^{{}}", names.get(ref, "missing"))


# ---------------------------------------------------------------------------------------------------------------------
# known-good


@pytest.mark.parametrize(
    ("bump", "version"),
    [
        pytest.param("patch", "7.1.5", id="patch: the last number up"),
        pytest.param("minor", "7.2.0", id="minor: the middle number up, the last zero"),
        pytest.param("major", "8.0.0", id="major: the first number up, the others zero"),
    ],
)
def test_a_bump_releases_the_next_version_committed_tagged_and_pushed(git_repo, bump, version, tmp_path):
    released_once(git_repo)  # at 7.1.4
    outputs = tmp_path / "github-output"

    release(git_repo, bump, "--github-output", str(outputs))

    assert project_version(git_repo) == version
    assert locked_version(git_repo) == version
    assert outputs.read_text(encoding="utf-8") == f"version={version}\n"
    assert git_repo.git("log", "-1", "--format=%s") == f"chore(release): v{version}"
    assert git_repo.git("status", "--porcelain") == ""
    assert git_repo.git("cat-file", "-t", f"v{version}") == "tag"  # annotated
    head = git_repo.git("rev-parse", "HEAD")
    assert on_origin(git_repo, "refs/heads/main") == head
    assert on_origin(git_repo, f"refs/tags/v{version}") == head
    assert git_repo.run_tool("check_release.py", f"v{version}").returncode == 0  # what release.yml checks after


def test_the_section_lists_the_changes_since_the_last_release(git_repo):
    released_once(git_repo)

    release(git_repo, "patch")

    changelog = git_repo.read("CHANGELOG.md")
    section = re.search(rf"\A{re.escape(PREAMBLE)}## \[7\.1\.5\] - {DATED}\n\n(.*?)\n## \[7\.1\.4\]", changelog, re.S)
    assert section, changelog
    added, fixed = "### Added\n\n- glow: Add a falloff parameter", "### Fixed\n\n- Stop rounding twice"
    assert section.group(1).strip() == f"{added}\n\n{fixed}"  # in Keep a Changelog's order; docs and chore left out
    assert FIRST_SECTION in changelog  # the earlier section is kept as it was
    assert b"\r" not in (git_repo.path / "CHANGELOG.md").read_bytes()  # line endings as committed, on Windows too
    assert changelog.endswith(f"[7.1.5]: {REPOSITORY}/compare/v7.1.4...v7.1.5\n{FIRST_LINK}")


def test_two_releases_each_get_their_section_and_tag(git_repo):
    released_once(git_repo)
    release(git_repo, "patch")
    git_repo.commit("perf: blur in one pass")

    release(git_repo, "minor")

    changelog = git_repo.read("CHANGELOG.md")
    assert [line[:13] for line in changelog.splitlines() if line.startswith("## [")] == [
        "## [7.2.0] - ",
        "## [7.1.5] - ",
        "## [7.1.4] - ",
    ]
    newest = changelog.split("## [7.2.0] - ", 1)[1].split("## [7.1.5]", 1)[0]
    assert "- Blur in one pass" in newest
    assert "- Stop rounding twice" not in newest  # released in 7.1.5
    assert f"[7.2.0]: {REPOSITORY}/compare/v7.1.5...v7.2.0\n" in changelog
    assert on_origin(git_repo, "refs/tags/v7.2.0") == git_repo.git("rev-parse", "HEAD")


def test_the_unreleased_preview_lists_the_changes_since_the_last_release_and_changes_no_file(git_repo):
    released_once(git_repo)
    git_repo.commit("feat(cli)!: rename the start command\n\nBREAKING CHANGE: copy a script instead.")
    before = snapshot(git_repo)

    for _ in range(2):  # a preview is the same each time
        result = git_repo.run_tool("release.py", "--unreleased")
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == (
            "## [Unreleased]\n\n"
            "### Added\n\n- glow: Add a falloff parameter\n\n"
            "### Changed\n\n- **Breaking:** cli: Rename the start command — copy a script instead.\n\n"
            "### Fixed\n\n- Stop rounding twice"
        )
        assert snapshot(git_repo) == before


RELEASE_FILES = ("pyproject.toml", "uv.lock", "CHANGELOG.md", "crate.txt")


def test_a_dry_run_leaves_the_files_a_release_writes_and_commits_tags_and_pushes_nothing(git_repo, tmp_path):
    with_hook(git_repo, "open('crate.txt', 'w').write(version + '\\n')\n")
    before = snapshot(git_repo)
    outputs = tmp_path / "github-output"

    dry = git_repo.run_tool("release.py", "minor", "--dry-run", "--github-output", str(outputs))

    assert dry.returncode == 0, dry.stdout + dry.stderr
    assert outputs.read_text(encoding="utf-8") == "version=7.2.0\n"
    after = snapshot(git_repo)
    for unchanged in ("head", "tags", "origin"):
        assert after[unchanged] == before[unchanged]
    assert sorted(line.split()[-1] for line in after["status"].splitlines()) == sorted(RELEASE_FILES)
    prepared = {name: git_repo.read(name) for name in RELEASE_FILES}
    # the oracle is the release itself: the same checkout, put back and released for real, ends with the same files
    git_repo.git("reset", "--hard", "--quiet")
    release(git_repo, "minor")
    assert {name: git_repo.read(name) for name in RELEASE_FILES} == prepared


@pytest.mark.parametrize("bump", ["patch", "minor", "major"])
def test_a_dry_run_makes_the_version_the_real_release_makes(git_repo, bump):
    released_once(git_repo)

    dry = git_repo.run_tool("release.py", bump, "--dry-run")
    assert dry.returncode == 0, dry.stdout + dry.stderr
    prepared = (project_version(git_repo), locked_version(git_repo))
    git_repo.git("reset", "--hard", "--quiet")
    release(git_repo, bump)

    assert prepared == (project_version(git_repo), locked_version(git_repo))


def test_a_dry_run_is_refused_where_the_release_is_refused(git_repo):
    released_once(git_repo)
    git_repo.git("tag", "-a", "v7.1.5", "-m", "v7.1.5")
    before = snapshot(git_repo)

    result = git_repo.run_tool("release.py", "patch", "--dry-run")

    assert result.returncode == 1
    assert "v7.1.5 exists" in result.stderr
    assert snapshot(git_repo) == before


def test_a_dry_run_of_the_unreleased_preview_is_refused(git_repo):
    released_once(git_repo)
    result = git_repo.run_tool("release.py", "--unreleased", "--dry-run")
    assert result.returncode == 2  # argparse's usage error
    assert "--dry-run" in result.stderr


# ---------------------------------------------------------------------------------------------------------------------
# known-bad: one per rule, each refused before anything changes, here or on origin


def refused(git_repo, bump: str) -> str:
    before = snapshot(git_repo)
    result = git_repo.run_tool("release.py", bump)
    assert result.returncode == 1, result.stdout + result.stderr
    assert snapshot(git_repo) == before
    return result.stderr


@pytest.mark.parametrize(
    ("git", "bump", "said"),
    [
        (["tag", "-a", "v7.3.0", "-m", "made elsewhere"], "minor", "v7.3.0"),  # 7.2.0 is not above the latest tag
        (["tag", "-a", "v7.1.5", "-m", "v7.1.5"], "patch", "v7.1.5 exists"),
        (["switch", "-q", "-c", "feature"], "patch", "main"),  # released from another branch
    ],
    ids=["below the latest tag", "tag exists", "another branch"],
)
def test_a_tag_or_branch_in_the_way_is_refused(git_repo, git, bump, said):
    released_once(git_repo)
    git_repo.git(*git)
    assert said in refused(git_repo, bump)


def test_a_version_written_in_the_tests_is_refused(git_repo):
    released_once(git_repo)
    git_repo.commit("test: check the wheel", {"tests/test_build.py": 'WHEEL = "demo-7.1.5-py3-none-any.whl"\n'})
    git_repo.push()
    assert "tests/test_build.py:1" in refused(git_repo, "patch")


def test_a_changelog_that_has_the_new_versions_section_already_is_refused(git_repo):
    released_once(git_repo)
    changelog = git_repo.read("CHANGELOG.md").replace(
        "## [7.1.4]", "## [7.1.5] - 2026-10-24\n\n- by hand\n\n## [7.1.4]"
    )
    git_repo.commit("docs: a section for the next release", {"CHANGELOG.md": changelog})
    git_repo.push()
    assert "section for 7.1.5 already" in refused(git_repo, "patch")


def test_a_release_with_uncommitted_changes_is_refused(git_repo):
    released_once(git_repo)
    git_repo.write("CHANGELOG.md", git_repo.read("CHANGELOG.md") + "\nedited\n")
    assert "uncommitted" in refused(git_repo, "patch")


def test_a_release_behind_origin_is_refused_even_before_a_fetch_shows_it(git_repo):
    released_once(git_repo)
    git_repo.git("reset", "-q", "--hard", "HEAD~1")
    git_repo.git("update-ref", "refs/remotes/origin/main", "HEAD")  # as if the last commit was pushed from elsewhere
    assert "behind origin/main" in refused(git_repo, "patch")


def test_a_release_diverged_from_origin_is_refused(git_repo):
    released_once(git_repo)
    git_repo.git("reset", "-q", "--hard", "HEAD~1")
    git_repo.commit("fix: a different last commit")
    assert "diverged" in refused(git_repo, "patch")


def test_a_release_with_nothing_for_the_changelog_is_refused(git_repo):
    make_project(git_repo, version="7.1.4", changelog=PREAMBLE + FIRST_SECTION + "\n" + FIRST_LINK)
    git_repo.git("tag", "-a", "v7.1.4", "-m", "v7.1.4")
    git_repo.commit("docs: only documentation since the last release")
    git_repo.push()
    assert "empty" in refused(git_repo, "patch")


def test_a_version_instead_of_a_bump_is_refused(git_repo):
    released_once(git_repo)
    before = snapshot(git_repo)
    result = git_repo.run_tool("release.py", "7.2.0")
    assert result.returncode == 2  # argparse's usage error
    assert "patch" in result.stderr
    assert snapshot(git_repo) == before


# ---------------------------------------------------------------------------------------------------------------------
# a commit or push that fails reaches nothing on origin


def test_a_failed_push_reaches_nothing_on_origin(git_repo):
    released_once(git_repo)
    hook = git_repo.origin / "hooks" / "update"  # runs once per ref: refuses the tag, would let main through
    hook.write_text(
        '#!/bin/sh\ncase "$1" in refs/tags/*) echo "origin is closed today" >&2; exit 1;; esac\n', encoding="utf-8"
    )
    hook.chmod(0o755)
    origin_before = git_repo.git("ls-remote", "origin")

    result = git_repo.run_tool("release.py", "patch")

    assert result.returncode == 2
    assert git_repo.git("ls-remote", "origin") == origin_before  # atomic: neither main nor the tag
    assert "origin is closed today" in result.stderr
    assert "nothing reached origin" in result.stderr


def test_a_failure_while_committing_reaches_nothing_on_origin(git_repo):
    released_once(git_repo)
    hook = git_repo.path / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'a hook says no' >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)

    result = git_repo.run_tool("release.py", "patch")

    assert result.returncode == 2
    assert "a hook says no" in result.stderr
    assert "nothing reached origin" in result.stderr
    assert git_repo.git("ls-remote", "origin", "refs/tags/v7.1.5*") == ""


# ---------------------------------------------------------------------------------------------------------------------
# after-bump hooks: the commands of `[tool.release] after-bump`, run with the new version as their last argument


def with_hook(git_repo, script: str) -> None:
    """The released-once project, with a hook `python hook.py VERSION` whose body is `script`, committed and pushed."""
    released_once(git_repo)
    git_repo.write("hook.py", "import sys\nversion = sys.argv[-1]\n" + script)
    git_repo.write("crate.txt", "unbumped\n")
    pyproject = git_repo.read("pyproject.toml") + f'\n[tool.release]\nafter-bump = ["{sys.executable} hook.py"]\n'
    git_repo.commit("chore: add a release hook", {"pyproject.toml": pyproject})
    git_repo.push()


def test_a_file_a_hook_changes_joins_the_release_commit(git_repo):
    with_hook(git_repo, "open('crate.txt', 'w').write(version + '\\n')\nopen('made.txt', 'w').write(version)\n")

    release(git_repo, "patch")

    committed = git_repo.git("show", "--name-only", "--format=", "HEAD").split()
    assert sorted(committed) == ["CHANGELOG.md", "crate.txt", "made.txt", "pyproject.toml", "uv.lock"]
    assert git_repo.read("crate.txt") == "7.1.5\n"  # the hook got the new version as its last argument
    assert git_repo.git("status", "--porcelain") == ""
    assert on_origin(git_repo, "refs/tags/v7.1.5") == git_repo.git("rev-parse", "HEAD")


def test_a_hook_that_fails_stops_the_release_and_puts_the_tree_back(git_repo):
    with_hook(
        git_repo, "open('crate.txt', 'w').write('half done\\n')\nopen('stray.txt', 'w').write('x')\nsys.exit(3)\n"
    )
    before = snapshot(git_repo)

    result = git_repo.run_tool("release.py", "patch")

    assert result.returncode == 2
    assert "hook.py" in result.stderr
    assert "exited with 3" in result.stderr
    assert "as it was" in result.stderr
    assert snapshot(git_repo) == before  # no commit, no tag, the same files; nothing reached origin
    assert not (git_repo.path / "stray.txt").exists()
    assert git_repo.read("crate.txt") == "unbumped\n"


def test_without_the_key_a_release_commits_only_its_own_files(git_repo):
    released_once(git_repo)

    release(git_repo, "patch")

    assert sorted(git_repo.git("show", "--name-only", "--format=", "HEAD").split()) == [
        "CHANGELOG.md",
        "pyproject.toml",
        "uv.lock",
    ]
