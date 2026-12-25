"""Run a command of the local gate only when the change can break it, and say when it was left out.

    python tools/gate_scope.py AREA -- COMMAND [ARG...]

`poe check` is the gate before a push. Most changes touch no Rust, and the three Rust tasks that compile (clippy,
rustdoc, `cargo test`: `rust-lint`, `rust-doc`, `rust-test`) were most of a run that took 20 to 50 minutes under load.
Those tasks run their command through this tool. It skips the command only when `GATE_SCOPE=changed` (which `poe
check-all`, and so `poe check` and the push hook, set unless the caller set it) and no path that differs from `main`
(`pre_push.changed_from_main`: commits, staged, unstaged and untracked files) is in the area: `[tool.gate-scope] AREA`
in pyproject.toml, patterns in `fnmatch`'s sense (`*` also matches `/`). A skip prints a line saying so. Anything
else runs the command and exits with its status: `GATE_SCOPE` unset or `all`, `poe full`, a task run by itself, a
repository with no `main` to compare with, and a branch that differs from `main` in no file.

CI runs every check on every pull request; this tool only shortens the local run.

Interface:
    touches(changed, patterns)     -> whether any changed path matches a pattern
    main(argv)                     -> exit code: the command's, 0 when skipped, 2 for a wrong call
"""

import fnmatch
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pre_push

ROOT = Path(__file__).resolve().parents[1]


def touches(changed: list[str], patterns: list[str]) -> bool:
    """Whether any path of `changed` matches any of `patterns` (`fnmatch`: `*` also matches `/`)."""
    return any(fnmatch.fnmatchcase(path, pattern) for path in changed for pattern in patterns)


def _patterns(area: str) -> list[str]:
    """The patterns `[tool.gate-scope]` names for `area`."""
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return list(config["tool"]["gate-scope"][area])


def run_when_touched(area: str, command: list[str]) -> int:
    """Run `command` unless `GATE_SCOPE=changed` and nothing that differs from `main` is in `area`; its exit code."""
    if os.environ.get("GATE_SCOPE") == "changed":
        changed = pre_push.changed_from_main()
        if changed and not touches(changed, _patterns(area)):
            print(
                f"gate-scope: no change in {area} ({len(changed)} files differ from main), so `{' '.join(command)}` "
                "is skipped; `GATE_SCOPE=all` runs it",
                flush=True,
            )
            return 0
    return subprocess.run(command, check=False).returncode  # noqa: S603  the command is the poe task's own, fixed


def main(argv: list[str]) -> int:
    """Run the command named by `argv`; the exit code."""
    match argv:
        case [area, "--", *command] if command:
            return run_when_touched(area, command)
        case _:
            print(__doc__, file=sys.stderr)
            return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
