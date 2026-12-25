"""What the scheduled workflow (nightly.yml) tells people: one GitHub issue while it fails, and its latest result for
a release.

    python3 tools/nightly.py report   # the last job of nightly.yml: open, update or close the one `nightly` issue
    python3 tools/nightly.py status   # release.yml: print the latest finished nightly run, never fail on it

`report` reads `NEEDS` (the `needs` context of the jobs it waits for, as JSON), `GH_TOKEN` (the workflow's own token,
with `issues: write`), `GITHUB_REPOSITORY`, `GITHUB_SERVER_URL` and `GITHUB_RUN_ID`. While any job failed there is
exactly one open issue with the label `nightly`: the first failure opens it, each later night rewrites it with the
latest state, and the first green night comments and closes it. A skipped job is not a failure.

`status` reads `GH_TOKEN` (`actions: read`), `GITHUB_REPOSITORY` and `GITHUB_SHA`, and writes to the job summary. A
release is gated by `ci.yml` alone; this line is for the person approving it.

Interface:
    failed_jobs(needs)             -> the names of the jobs that did not succeed
    issue_body(needs, run_url)     -> the text of the issue for a failing night
    describe(run, release_sha)     -> the sentence `status` prints for the latest finished run (None: there is none)
    main(argv)                     -> exit code
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

LABEL = "nightly"
WORKFLOW = "nightly.yml"


def failed_jobs(needs: dict[str, dict[str, Any]]) -> list[str]:
    """The jobs of `needs` (the GitHub `needs` context) that failed or were cancelled; a skipped job did not fail."""
    return sorted(name for name, job in needs.items() if job["result"] not in {"success", "skipped"})


def issue_body(needs: dict[str, dict[str, Any]], run_url: str) -> str:
    """The issue's text for a night on which some job failed: every job and its result, and the run to open."""
    rows = "\n".join(f"- `{name}`: {job['result']}" for name, job in sorted(needs.items()))
    return (
        f"The scheduled checks failed: {', '.join(f'`{name}`' for name in failed_jobs(needs))}.\n\n"
        f"{rows}\n\nRun: {run_url}\n\n"
        "This issue is rewritten by each failing run and closed by the first green one."
    )


def describe(run: dict[str, Any] | None, release_sha: str) -> str:
    """The sentence about the latest finished nightly run for a release's job summary (`run`: a `gh run list` row)."""
    if run is None:
        return "No nightly run has finished yet. The nightly checks do not gate a release."
    same = "this commit" if run["headSha"] == release_sha else f"commit {run['headSha'][:12]}"
    return (
        f"Latest finished nightly run: **{run['conclusion']}** on {same}, started {run['createdAt']}: {run['url']}. "
        "The nightly checks do not gate a release."
    )


def _gh(*args: str) -> str:
    """The output of `gh ARGS`; a failure raises."""
    return subprocess.run(  # noqa: S603  fixed argv; the values are the job's own repository, run and issue number
        ["gh", *args],  # noqa: S607  gh is on every runner
        capture_output=True,
        check=True,
        encoding="utf-8",
    ).stdout


def _report(needs: dict[str, dict[str, Any]], run_url: str) -> None:
    """Open, rewrite or close the one `nightly` issue so it matches this run."""
    _gh("label", "create", LABEL, "--force", "--description", "Failed scheduled checks", "--color", "B60205")
    open_issues = json.loads(_gh("issue", "list", "--label", LABEL, "--state", "open", "--json", "number"))
    number = str(open_issues[0]["number"]) if open_issues else None
    if failed_jobs(needs):
        body = issue_body(needs, run_url)
        if number is None:
            _gh("issue", "create", "--label", LABEL, "--title", "Nightly checks fail", "--body", body)
        else:
            _gh("issue", "edit", number, "--body", body)
    elif number is not None:
        _gh("issue", "close", number, "--comment", f"Green again: {run_url}")


def main(argv: list[str]) -> int:
    """Run `report` or `status`; the exit code."""
    match argv:
        case ["report"]:
            server, repository = os.environ["GITHUB_SERVER_URL"], os.environ["GITHUB_REPOSITORY"]
            run_url = f"{server}/{repository}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
            _report(json.loads(os.environ["NEEDS"]), run_url)
            return 0
        case ["status"]:
            listing = json.loads(
                _gh(
                    "run",
                    "list",
                    "--workflow",
                    WORKFLOW,
                    "--branch",
                    "main",
                    "--status",
                    "completed",
                    "--limit",
                    "1",
                    "--json",
                    "conclusion,createdAt,headSha,url",
                )
            )
            line = describe(listing[0] if listing else None, os.environ["GITHUB_SHA"])
            with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
                summary.write(line + "\n")
            print(line)
            return 0
        case _:
            print(__doc__, file=sys.stderr)
            return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
