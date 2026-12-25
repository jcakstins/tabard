"""Whether CI already passed on exactly this git tree, so one tree is checked once.

    python3 tools/ci_tree.py lookup    # the first job of ci.yml: find a run that passed on this tree

A change is checked on its pull request. When it lands, main holds the same tree (the ruleset on `main` requires
branches to be up to date, so a merge adds nothing the pull request did not test), and a release then checks main's
tip again. Each of those runs asks `lookup` whether `ci-ok` already passed on the tree it runs on.

How a pass is kept: when `ci-ok` passes, it uploads an artifact named for the tree (`passed_name`). `lookup` asks the
artifacts API for that name, so the answer is exact: the tree is the one the run checked out (`GITHUB_SHA`, which for
a pull request is the merge commit the jobs test), not the head of the branch. An artifact expires with the run's
retention, after which the tree is checked again.

`lookup` reads `GITHUB_REPOSITORY`, `GITHUB_SHA` and `GH_TOKEN` (the `gh` command, on every runner, uses the token) and
`CI_FORCE` (`true`: ignore any earlier pass). It writes `tree`, `tested` (`true` or `false`) and `run_url` to
`GITHUB_OUTPUT`, and a line saying so to the job summary.

Interface:
    passed_name(tree)              -> the artifact name that records a pass on `tree`
    lookup(repository, sha, ...)   -> the commit's tree and the run that passed on it
    passed_run(artifacts, tree)    -> the id of the run that passed on `tree`, None when none did
    main(argv)                     -> exit code
"""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

PREFIX = "ci-passed-tree-"
"""What every artifact that records a pass starts with; the tree's hash follows."""


def passed_name(tree: str) -> str:
    """The name of the artifact `ci-ok` uploads when CI passed on `tree` (a git tree hash)."""
    return f"{PREFIX}{tree}"


def passed_run(artifacts: list[dict[str, Any]], tree: str) -> int | None:
    """The id of the workflow run whose artifact records a pass on `tree`, from the `artifacts` the API listed.

    Only an artifact of exactly that name counts, and not one that has expired (its files are gone, and so is the
    claim it keeps). With several, the newest run's.

    Args:
        artifacts: the `artifacts` list of the API's answer, each with `name`, `expired`, `created_at`, `workflow_run`.
        tree: the git tree hash to look for.

    Returns:
        The run id, or None when no run is known to have passed on this tree.
    """
    found = [a for a in artifacts if a["name"] == passed_name(tree) and not a["expired"]]
    if not found:
        return None
    return int(max(found, key=lambda a: a["created_at"])["workflow_run"]["id"])


def gh_api(*args: str) -> str:
    """The output of `gh api ARGS`; a failure ends the job, so a flaky answer is rerun, never read as 'untested'."""
    return subprocess.run(  # noqa: S603  fixed argv; the values are the job's own repository, commit and tree hash
        ["gh", "api", *args],  # noqa: S607  gh is on every runner
        capture_output=True,
        check=True,
        encoding="utf-8",
    ).stdout


def lookup(repository: str, sha: str, *, force: bool, api: Callable[..., str] = gh_api) -> tuple[str, int | None]:
    """The tree of commit `sha` and the run that passed on it (None: none did, or `force`).

    Args:
        repository: `owner/name`.
        sha: the commit the job runs on.
        force: ignore an earlier pass.
        api: how GitHub's API is asked, as `gh_api` is: its arguments are those of `gh api`, its result the answer's
            text. Replaced by a test only.

    Returns:
        (tree hash, run id or None).
    """
    tree = api(f"repos/{repository}/git/commits/{sha}", "--jq", ".tree.sha").strip()
    if force:
        return tree, None
    listing = json.loads(api(f"repos/{repository}/actions/artifacts?per_page=100&name={passed_name(tree)}"))
    return tree, passed_run(listing["artifacts"], tree)


def main(argv: list[str], *, api: Callable[..., str] = gh_api) -> int:
    """Run `lookup` (asking GitHub through `api`, as `lookup` does); the exit code."""
    match argv:
        case ["lookup"]:
            repository = os.environ["GITHUB_REPOSITORY"]
            tree, run = lookup(
                repository, os.environ["GITHUB_SHA"], force=os.environ.get("CI_FORCE") == "true", api=api
            )
            url = f"{os.environ['GITHUB_SERVER_URL']}/{repository}/actions/runs/{run}" if run else ""
            if run:
                said = f"CI passed on tree {tree} in {url}: its checks are not run again."
            else:
                said = f"No CI pass is known for tree {tree}: its checks run."
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
                out.write(f"tree={tree}\ntested={'true' if run else 'false'}\nrun_url={url}\n")
            with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
                summary.write(said + "\n")
            print(said)
            return 0
        case _:
            print(__doc__, file=sys.stderr)
            return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
