"""tools/ci_tree.py lets a tree that already passed CI skip it: a pass is an artifact named for the git tree, and
`lookup` finds it through GitHub's artifacts API (replaced here by a function that answers as the API does)."""

import importlib.util
import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.tooling

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("ci_tree", ROOT / "tools" / "ci_tree.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ci_tree = _load()

TREE, OTHER_TREE, SHA = "a" * 40, "b" * 40, "c" * 40


def artifact(tree, run, *, expired=False, created="2026-12-20T10:00:00Z"):
    return {
        "name": ci_tree.passed_name(tree),
        "expired": expired,
        "created_at": created,
        "workflow_run": {"id": run},
    }


class FakeGitHub:
    """What `gh api` answers for one repository: the tree of every commit and the artifacts that exist. A listing is
    filtered by the `name` it is asked for, as the real API does."""

    def __init__(self, trees, artifacts):
        self.trees, self.artifacts, self.asked = trees, artifacts, []

    def __call__(self, *args):
        self.asked.append(args)
        path = args[0]
        if "/git/commits/" in path:
            return self.trees[path.rsplit("/", 1)[1]] + "\n"
        name = path.split("name=")[1]
        return json.dumps({"artifacts": [a for a in self.artifacts if a["name"] == name]})


def test_a_tree_that_passed_is_found_by_the_run_that_passed():
    github = FakeGitHub({SHA: TREE}, [artifact(TREE, 42)])
    assert ci_tree.lookup("o/r", SHA, force=False, api=github) == (TREE, 42)


def test_the_tree_is_the_commits_not_the_commits_hash():
    """A squash or merge commit has a new hash but the tree the pull request tested."""
    github = FakeGitHub({SHA: TREE, "d" * 40: TREE}, [artifact(TREE, 42)])
    assert ci_tree.lookup("o/r", "d" * 40, force=False, api=github) == (TREE, 42)


@pytest.mark.parametrize(
    ("artifacts", "why"),
    [
        pytest.param([], "no run recorded a pass", id="nothing-recorded"),
        pytest.param([artifact(OTHER_TREE, 7)], "a pass on another tree says nothing about this one", id="other-tree"),
        pytest.param([artifact(TREE, 7, expired=True)], "an expired record's files are gone", id="expired"),
    ],
)
def test_a_tree_that_did_not_pass_runs_its_checks(artifacts, why):
    github = FakeGitHub({SHA: TREE}, artifacts)
    assert ci_tree.lookup("o/r", SHA, force=False, api=github) == (TREE, None), why


def test_force_ignores_a_pass_and_does_not_ask_for_one():
    github = FakeGitHub({SHA: TREE}, [artifact(TREE, 42)])
    assert ci_tree.lookup("o/r", SHA, force=True, api=github) == (TREE, None)
    assert all("artifacts" not in args[0] for args in github.asked)


def test_only_an_artifact_named_for_the_tree_counts_whatever_the_listing_holds():
    assert ci_tree.passed_run([artifact(OTHER_TREE, 7), {**artifact(TREE, 8), "name": "coverage"}], TREE) is None


def test_the_newest_unexpired_pass_is_the_one_named():
    found = ci_tree.passed_run(
        [
            artifact(TREE, 1, created="2026-12-01T00:00:00Z"),
            artifact(TREE, 3, created="2026-12-03T00:00:00Z"),
            artifact(TREE, 2, created="2026-12-02T00:00:00Z"),
            artifact(TREE, 4, created="2026-12-04T00:00:00Z", expired=True),
        ],
        TREE,
    )
    assert found == 3


def test_lookup_writes_what_the_workflow_reads(tmp_path, monkeypatch):
    out, summary = tmp_path / "out", tmp_path / "summary"
    for key, value in {
        "GITHUB_REPOSITORY": "o/r",
        "GITHUB_SHA": SHA,
        "GITHUB_SERVER_URL": "https://github.example",
        "GITHUB_OUTPUT": str(out),
        "GITHUB_STEP_SUMMARY": str(summary),
    }.items():
        monkeypatch.setenv(key, value)
    assert ci_tree.main(["lookup"], api=FakeGitHub({SHA: TREE}, [artifact(TREE, 42)])) == 0
    assert out.read_text(encoding="utf-8").splitlines() == [
        f"tree={TREE}",
        "tested=true",
        "run_url=https://github.example/o/r/actions/runs/42",
    ]
    assert TREE in summary.read_text(encoding="utf-8")
