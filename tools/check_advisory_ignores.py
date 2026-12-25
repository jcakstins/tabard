"""Fail when an advisory ignored in deny.toml rests on a condition that no longer holds.

An ignore's `reason` starts with the condition it relies on, in a form this check can verify, then the prose:

    `kind(crate[ version][; argument, ...]): why`

- `unmaintained(crate)`: an unmaintained notice, no vulnerability, no release fixes it. Fails when the crate is no
  longer in the dependency graph.
- `build-only(crate)`: a proc-macro or build script, run at build time only. Fails when the crate is not in the graph
  or has a target that links into a build (`lib`, `bin`, ...).
- `guarded(crate version; test)`: the flaw is reachable and tabard's own code refuses the input that reaches it. Fails
  when no crate of that version (a prefix, `0.38`) is in the graph, or no `fn test` exists under `crates/*/tests/`.
- `unused(crate; token, ...)`: tabard's code never calls the part of the crate that holds the flaw. Fails when the
  crate is not in the graph, or a token (a function or crate name) appears in `crates/*/src/`.

`cargo deny check -D advisory-not-detected` (`poe audit`, with the network) covers the other half of staleness: an
ignore whose advisory no longer applies to any locked crate.

Interface:
    parse(reason)                       -> (kind, crate, version, arguments), or None when the reason has no condition
    problems(ignores, metadata, root)   -> one sentence per ignore whose condition fails (empty when all hold)
    main(argv)                          -> exit code: 0 every condition holds, 1 otherwise (said on stderr)

Run by hand with `python tools/check_advisory_ignores.py [ROOT]`; `poe advisory-ignores` runs it in `poe check`.
"""

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

REASON = re.compile(
    r"^(?P<kind>[a-z-]+)\((?P<crate>[^\s;)]+)(?: (?P<version>[^;)]+))?(?:; (?P<arguments>[^)]*))?\): \S"
)
LINKED = {"lib", "rlib", "dylib", "cdylib", "staticlib", "bin"}
"""The target kinds that end up in what is built: a crate with one of them is code of the product, not of the build
(a proc-macro, a build script, or the crate's own tests and examples are not)."""
KINDS = {"unmaintained", "build-only", "guarded", "unused"}


def parse(reason: str) -> tuple[str, str, str, tuple[str, ...]] | None:
    """The `(kind, crate, version, arguments)` a reason states, or None when it does not start with a condition."""
    match = REASON.match(reason)
    if match is None or match["kind"] not in KINDS:
        return None
    arguments = tuple(part.strip() for part in (match["arguments"] or "").split(",") if part.strip())
    return match["kind"], match["crate"], match["version"] or "", arguments


def _problem(id_: str, parsed: tuple[str, str, str, tuple[str, ...]], packages: list[dict], root: Path) -> str | None:
    kind, crate, version, arguments = parsed
    found = [package for package in packages if package["name"] == crate]
    if kind == "guarded":
        found = [package for package in found if package["version"].startswith(version)]
    if not found:
        wanted = f"{crate} {version}".strip()
        return f"{id_}: {wanted} is not in the dependency graph any more: remove the ignore"
    if kind == "build-only":
        kinds = {target_kind for package in found for target in package["targets"] for target_kind in target["kind"]}
        linked = sorted(kinds & LINKED)
        if linked:
            return f"{id_}: {crate} is not build-time only any more (it has a {', '.join(linked)} target)"
    if kind == "guarded":
        [test] = arguments
        tests = "\n".join(path.read_text(encoding="utf-8") for path in sorted(root.glob("crates/*/tests/**/*.rs")))
        if not re.search(rf"\bfn {re.escape(test)}\b", tests):
            return f"{id_}: the guard's test `{test}` is gone from crates/*/tests/"
    if kind == "unused":
        for path in sorted(root.glob("crates/*/src/**/*.rs")):
            text = path.read_text(encoding="utf-8")
            used = [token for token in arguments if token in text]
            if used:
                return (
                    f"{id_}: {path.relative_to(root)} uses {', '.join(used)}, which the ignore says tabard never does"
                )
    return None


def problems(ignores: list[dict], metadata: dict, root: Path) -> list[str]:
    """One sentence per ignore of deny.toml (`ignores`) whose condition fails in `cargo metadata`'s graph."""
    in_graph = {node["id"] for node in metadata["resolve"]["nodes"]}
    packages = [package for package in metadata["packages"] if package["id"] in in_graph]
    found = []
    for ignore in ignores:
        id_ = ignore["id"] if isinstance(ignore, dict) else ignore
        parsed = parse(ignore.get("reason", "")) if isinstance(ignore, dict) else None
        if parsed is None:
            found.append(
                f"{id_}: its reason does not start with a checked condition, `kind(crate[ version][; args]): why`, "
                f"kind one of {', '.join(sorted(KINDS))} (tools/check_advisory_ignores.py)"
            )
        elif problem := _problem(id_, parsed, packages, root):
            found.append(problem)
    return found


def main(argv: list[str] | None = None) -> int:
    """Check the project in the folder given (default: the current one); see the module docstring."""
    parser = argparse.ArgumentParser(description="Fail when an ignored advisory's stated condition no longer holds.")
    parser.add_argument("root", nargs="?", default=".", type=Path, help="the project's folder (default: here)")
    root = parser.parse_args(argv).root.resolve()
    ignores = tomllib.loads((root / "deny.toml").read_text(encoding="utf-8")).get("advisories", {}).get("ignore", [])
    listed = subprocess.run(
        ["cargo", "metadata", "--format-version", "1", "--locked", "--offline", "--all-features"],  # noqa: S607  cargo is on the PATH
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    if listed.returncode:
        print(f"check_advisory_ignores: cargo metadata failed: {listed.stderr.strip()}", file=sys.stderr)
        return 1
    found = problems(ignores, json.loads(listed.stdout), root)
    for line in found:
        print(line, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
