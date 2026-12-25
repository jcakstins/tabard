"""tools/check_changelog.py fails when a commit on a branch changes CHANGELOG.md, naming the commit, and passes when
only the release's own commit does. Each test is a rehearsal in a throwaway repository with a local bare `origin`
(tests/tools/conftest.py), with the real git."""

import pytest

START = "# Changelog\n\n## [1.0.0] - 2026-01-01\n\nThe first release.\n"
TOOL = "tools/check_changelog.py"  # the file whose first commit starts the rule; only its path matters here


@pytest.fixture
def repo(git_repo):
    """A project whose main, pushed to origin, holds a changelog, a source file and the check (so the rule is in force);
    a branch `work` starts there."""
    git_repo.commit("chore: start", {"CHANGELOG.md": START, "src.py": "x = 1\n", TOOL: "check\n"})
    git_repo.push()
    git_repo.git("switch", "-q", "-c", "work")
    return git_repo


def check(repo, *args: str):
    return repo.run_tool("check_changelog.py", *args)


def test_a_branch_that_leaves_the_changelog_alone_is_clean(repo):
    repo.commit("feat: add a thing", {"src.py": "x = 2\n"})
    repo.commit("docs: explain it", {"README.md": "text\n"})
    assert check(repo).returncode == 0


def test_a_branch_with_no_commits_is_clean(repo):
    assert check(repo).returncode == 0


def test_a_commit_that_edits_the_changelog_fails_naming_the_commit(repo):
    repo.commit("feat: add a thing", {"src.py": "x = 2\n"})
    edit = repo.commit("feat: add another thing", {"CHANGELOG.md": START + "\n- another thing\n"})
    result = check(repo)
    assert result.returncode == 1
    assert edit[:7] in result.stderr
    assert "feat: add another thing" in result.stderr
    assert "feat: add a thing" not in result.stderr, "a commit that leaves the changelog alone is not named"


def test_a_commit_that_adds_to_the_changelog_beside_code_fails(repo):
    repo.commit("fix: stop rounding twice", {"src.py": "x = 3\n", "CHANGELOG.md": START + "\n- fixed\n"})
    assert check(repo).returncode == 1


def test_every_offending_commit_is_named(repo):
    first = repo.commit("feat: one", {"CHANGELOG.md": START + "\n- one\n"})
    second = repo.commit("feat: two", {"CHANGELOG.md": START + "\n- two\n"})
    result = check(repo)
    assert result.returncode == 1
    assert first[:7] in result.stderr
    assert second[:7] in result.stderr


def test_a_commit_that_deletes_the_changelog_fails(repo):
    repo.git("rm", "-q", "CHANGELOG.md")
    repo.git("commit", "-q", "-m", "chore: drop the changelog")
    assert check(repo).returncode == 1


@pytest.mark.parametrize(
    ("subject", "clean"),
    [
        pytest.param("chore(release): v1.1.0", True, id="the release's own commit may write it"),
        pytest.param("chore(release): v2.0.0rc1", True, id="a pre-release is a release"),
        pytest.param("chore(release): bump", False, id="a release commit names a version"),
        pytest.param("chore: release v1.1.0", False, id="only the release's own subject is allowed"),
        pytest.param("feat: chore(release): v1.1.0", False, id="the subject starts with the release's"),
    ],
)
def test_only_the_releases_own_commit_may_change_the_changelog(repo, subject, clean):
    repo.commit(subject, {"CHANGELOG.md": START + "\n## [1.1.0] - 2026-02-01\n\nSomething.\n"})
    assert (check(repo).returncode == 0) is clean


def test_a_change_already_on_main_is_not_the_branchs(repo):
    repo.git("switch", "-q", "main")
    repo.commit("feat: an older hand entry", {"CHANGELOG.md": START + "\n- old\n"})
    repo.push()
    repo.git("switch", "-q", "work")
    repo.git("rebase", "-q", "main")
    repo.commit("feat: new code", {"src.py": "x = 4\n"})
    assert check(repo).returncode == 0


def test_commits_on_main_that_origin_lacks_count_as_the_branchs(repo):
    repo.git("switch", "-q", "main")
    repo.commit("feat: unpushed hand entry", {"CHANGELOG.md": START + "\n- unpushed\n"})
    assert check(repo).returncode == 1


def test_a_merge_of_main_into_the_branch_is_not_the_branchs_change(repo):
    repo.git("switch", "-q", "main")
    repo.commit("chore(release): v1.1.0", {"CHANGELOG.md": START + "\n## [1.1.0] - 2026-02-01\n\nSomething.\n"})
    repo.push()
    repo.git("switch", "-q", "work")
    repo.commit("feat: new code", {"src.py": "x = 5\n"})
    repo.git("merge", "-q", "--no-ff", "-m", "merge main", "main")
    assert check(repo).returncode == 0


def test_the_base_can_be_named(repo):
    repo.git("tag", "start")
    edit = repo.commit("feat: hand entry", {"CHANGELOG.md": START + "\n- entry\n"})
    repo.git("push", "-q", "origin", "work:main")  # the entry is on origin's main now, so by default not the branch's
    assert check(repo).returncode == 0
    named = check(repo, "start")
    assert named.returncode == 1
    assert edit[:7] in named.stderr


# ---------------------------------------------------------------------------------------------------------------------
# the rule starts at the commit that adds the check


@pytest.fixture
def before_the_rule(git_repo):
    """A project on origin's main with a changelog and no check yet, and a branch `work` on it."""
    git_repo.commit("chore: start", {"CHANGELOG.md": START, "src.py": "x = 1\n"})
    git_repo.push()
    git_repo.git("switch", "-q", "-c", "work")
    return git_repo


def test_hand_entries_before_the_commit_that_adds_the_check_are_exempt(before_the_rule):
    repo = before_the_rule
    repo.commit("feat: old hand entry", {"CHANGELOG.md": START + "\n- old\n"})
    repo.commit("ci: add the check", {TOOL: "check\n"})
    repo.commit("feat: new code", {"src.py": "x = 2\n"})
    assert check(repo).returncode == 0


def test_the_commit_that_adds_the_check_may_clear_the_changelog(before_the_rule):
    repo = before_the_rule
    repo.commit("ci: add the check and clear the old entries", {TOOL: "check\n", "CHANGELOG.md": "# Changelog\n"})
    assert check(repo).returncode == 0


def test_a_hand_entry_after_the_commit_that_adds_the_check_fails_and_the_old_ones_are_not_named(before_the_rule):
    repo = before_the_rule
    old = repo.commit("feat: old hand entry", {"CHANGELOG.md": START + "\n- old\n"})
    repo.commit("ci: add the check", {TOOL: "check\n"})
    new = repo.commit("feat: new hand entry", {"CHANGELOG.md": START + "\n- old\n- new\n"})
    result = check(repo)
    assert result.returncode == 1
    assert new[:7] in result.stderr
    assert old[:7] not in result.stderr


def test_a_branch_made_before_the_rule_and_edited_after_it_fails(before_the_rule):
    repo = before_the_rule
    repo.git("switch", "-q", "main")
    repo.commit("ci: add the check", {TOOL: "check\n"})
    repo.git("switch", "-q", "work")
    edit = repo.commit("feat: hand entry", {"CHANGELOG.md": START + "\n- entry\n"})
    repo.git("merge", "-q", "--no-ff", "-m", "merge main", "main")
    result = check(repo)
    assert result.returncode == 1
    assert edit[:7] in result.stderr


def test_a_history_without_the_check_refuses_instead_of_judging_old_commits(before_the_rule):
    before_the_rule.commit("feat: hand entry", {"CHANGELOG.md": START + "\n- entry\n"})
    result = check(before_the_rule)
    assert result.returncode != 0
    assert TOOL in result.stderr


def test_without_a_main_to_compare_with_it_refuses_instead_of_passing(git_repo):
    git_repo.git("switch", "-q", "-c", "elsewhere")  # no commit yet: this repository has no main
    git_repo.commit("feat: something", {"CHANGELOG.md": START})
    result = check(git_repo)
    assert result.returncode != 0
    assert "origin/main" in result.stderr
