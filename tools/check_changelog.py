"""Check that CHANGELOG.md is written only by a release.

The release writes each version's section from the Conventional Commits since the last one (`tools/release.py`,
git-cliff), so the commit subject is the changelog line and no branch edits the file: hand entries repeat what the
subjects say and are the main source of merge conflicts between branches. Every commit on this branch that is not on
main must leave CHANGELOG.md as it found it, except the release's own commit, `chore(release): vX.Y.Z`.

The rule starts at the commit that added this file: that commit and everything before it (the hand entries the rule
ends) are exempt, so no old history blocks a push. The commit is found in the history, as the oldest one that added
`tools/check_changelog.py`; no hash or date is written down.

Interface:
    introducing_commit(head)      -> the oldest commit in `head`'s history that added this file
    offending_commits(base, head) -> (short hash, subject) of each commit in `base..head` that changes CHANGELOG.md, is
                                     not the introducing commit or one of its ancestors, and is not a release commit,
                                     oldest first
    main(argv)                    -> exit code: 0 clean, 1 offences, or no main to compare with (reasons on stderr).
                                     Run in the repository:

        python tools/check_changelog.py [BASE]

    BASE is the revision the branch started from (default: `origin/main`, else local `main`).

Run by `poe check` (`project-gates`), by the pre-push hook and by CI on every pull request. Standard library only.
"""

import argparse
import re
import subprocess
import sys

CHANGELOG = "CHANGELOG.md"
# the subject `tools/release.py` gives its commit; the release is the only author of the changelog
RELEASE_SUBJECT = re.compile(r"chore\(release\): v\d")
TOOL = "tools/check_changelog.py"
# the trunk as the remote has it, so commits merged into local main and not yet pushed count as the branch's too
DEFAULT_BASES = ("refs/remotes/origin/main", "refs/heads/main")


def _git(*args: str) -> str:
    """git's output; a failure (a revision this clone lacks) raises, so the check never passes for lack of a base."""
    return subprocess.run(  # noqa: S603  fixed argv; revisions are arguments, never parsed by a shell
        ["git", *args],  # noqa: S607  git is on the PATH of any clone
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout


def introducing_commit(head: str = "HEAD") -> str:
    """The oldest commit in `head`'s history that added this file; refuse when the history holds none (a shallow
    clone), since the rule would then judge commits that came before it."""
    added = _git(
        "log", "--diff-filter=A", "--no-merges", "--full-history", "--reverse", "--format=%H", head, "--", TOOL
    )
    if not added.strip():
        sys.exit(f"check-changelog: no commit in the history of {head} adds {TOOL}: fetch the whole history")
    return added.split()[0]


def offending_commits(base: str, head: str = "HEAD") -> list[tuple[str, str]]:
    """The commits in `base..head` that change CHANGELOG.md, are not the commit that added this file or before it, and
    are not a release commit, oldest first."""
    log = _git(
        "log",
        "--reverse",
        "--no-merges",
        "--full-history",
        "--format=%h%x00%s",
        f"{base}..{head}",
        f"^{introducing_commit(head)}",
        "--",
        CHANGELOG,
    )
    commits = [tuple(line.split("\0", 1)) for line in log.splitlines()]
    return [(short, subject) for short, subject in commits if not RELEASE_SUBJECT.match(subject)]


def _default_base() -> str:
    """The first of `DEFAULT_BASES` this clone has; refuse when none exists."""
    for ref in DEFAULT_BASES:
        found = subprocess.run(  # noqa: S603  fixed argv
            ["git", "rev-parse", "--verify", "--quiet", ref],  # noqa: S607  git is on the PATH of any clone
            capture_output=True,
            check=False,
        )
        if found.returncode == 0:
            return ref
    sys.exit(f"check-changelog: none of {', '.join(DEFAULT_BASES)} exists to compare with: fetch main, or name BASE")


def main(argv: list[str] | None = None) -> int:
    """Check the branch checked out in the working directory against BASE."""
    parser = argparse.ArgumentParser(description="Check that only a release commit changes CHANGELOG.md.")
    parser.add_argument("base", nargs="?", help="the revision the branch started from (default: main, or origin/main)")
    base = parser.parse_args(argv).base or _default_base()
    offences = offending_commits(base)
    if not offences:
        return 0
    print(
        f"check-changelog: {CHANGELOG} is written only by the release, and these commits since {base} change it:",
        file=sys.stderr,
    )
    print("\n".join(f"  {short} {subject}" for short, subject in offences), file=sys.stderr)
    print(
        "Take the change out of those commits. The release writes the changelog from the commit subjects, so a "
        "subject says the change for a user: `fix(report): keep a numbered list's start`.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
