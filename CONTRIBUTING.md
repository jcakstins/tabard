# Contributing to tabard

Thank you for helping. This page is the short version; [CLAUDE.md](CLAUDE.md) and [docs/rules.md](docs/rules.md) hold every rule in full (it is written for
AI agents and people alike), and [docs/design-decisions.md](docs/design-decisions.md) and [docs/template-decisions.md](docs/template-decisions.md) say why the project is built the
way it is.

## Set up

You need [uv](https://docs.astral.sh/uv/), git and [rustup](https://rustup.rs/) (the core is Rust;
`rust-toolchain.toml` makes rustup install the right compiler on the first build).

```bash
git clone https://github.com/jcakstins/tabard.git
cd tabard
uv sync                # the project (its Rust extension built) and its development tools, in .venv
uv run poe setup       # once per clone: the git hooks, the commit-message template, cargo-shear and cargo-deny
```

`uv sync` and `uv run` rebuild the extension when a Rust file changes.

## Before you push

```bash
uv run poe fast        # while working: format, lint, types, quick tests
uv run poe check       # every gate: format, lint, workflows, dead code, dependencies, types, tests; the Rust gates when Rust changed
uv run poe fix         # repairs what lint and format can repair by themselves
uv run poe audit       # known vulnerabilities in the locked dependencies (pip-audit, cargo-deny; needs the network)
uv run pytest tests/test_cli.py -n 0  # one file or folder, in one process; `uv run poe test` runs the suite on every core
```

`poe check` is the review: a change that passes it and follows the rules in docs/rules.md is ready. It leaves out the three Rust tasks that
compile (clippy, rustdoc, `cargo test`) when nothing that differs from `main` is Rust or a Rust config, and says so;
`GATE_SCOPE=all uv run poe check-all` runs them anyway, and CI runs every check on every pull request. Tests describe
behaviour through the public API, as properties rather than golden files; the "Testing" section of docs/rules.md says what that
means in practice.

## Test coverage

Coverage is measured and reported, not gated: there is no threshold, and a change is not held for its number.

```bash
rustup component add llvm-tools && cargo install --locked cargo-llvm-cov  # once, for the Rust numbers
uv run poe coverage          # both; reports in dist/coverage (git-ignored)
uv run poe coverage-python   # branch coverage of src/tabard over the project's own suite (coverage.py, pytest-cov)
uv run poe coverage-rust     # line and region coverage of the crates over their own `cargo test` (cargo-llvm-cov)
```

Each prints a table, least covered first for Python, and writes HTML (`python-html/`, `rust-html/`), XML or lcov, and JSON.
The gate proofs and the shared tools' tests are left out of the Python run: they test `tools/`, not the package. The Rust run
does not see what the Python suite reaches through the extension, and has no branch figure (llvm-cov's needs a nightly
compiler). The Nightly workflow runs both every night (and by hand), and keeps the reports as an artifact; nothing is uploaded to a
coverage service.

## Commits and branches

- Work on a short-lived branch named `<type>/<short-description>` and rebase it on `main` before asking for a merge.
- Messages follow [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): imperative subject`, at
  most 72 characters, then a body saying why. The `commit-msg` hook checks the format. The subject is the changelog line:
  the release writes CHANGELOG.md from the subjects of `feat`, `fix`, `perf` and breaking commits, so say the change for a
  user (`fix(report): keep a numbered list's start number`). Never edit CHANGELOG.md in a branch: `poe check` and CI fail
  it. `uv run poe changelog` prints what the next release would say.
- One logical change per commit. Never skip a hook (`--no-verify`): fix what it reports.

## Continuous integration and releasing

Two tiers. Every pull request runs the gate (`ci.yml`, whose one result is `ci-ok`) on GitHub: lint, the tests on Linux and macOS,
the sdist and wheel check, security, and, when the change can alter how a document is drawn, the Office and live-HTML checks. A
tree that already passed is not checked again: the push to `main` that lands a pull request, and a release, wait for the pull
request's `ci-ok` instead. Every night the Nightly workflow runs everything slower or system-dependent on `main`: the other
systems and Pythons, a wheel per platform (Linux x86_64 and aarch64, macOS arm64 and x86_64, Windows x86_64) each installed and run,
the gate proofs, the lowest dependencies, the Office and live-HTML checks in full, coverage and fuzzing; a failure opens one issue
labelled `nightly`, and blocks nothing. A release is started on GitHub (*Actions*, *Release*, *Run workflow*, choosing patch, minor
or major) and publishes only if the gate passes; it prints the latest nightly result and does not wait for it. With *dry-run* ticked
it rehearses the upload to TestPyPI and releases nothing. How it works, how to approve and recover, and the one-time setup are in
[docs/releasing.md](docs/releasing.md).

## Design decisions

A new decision, or a change to an old one, goes in [docs/design-decisions.md](docs/design-decisions.md) with its reason,
in the same change as the code.

## Security problems

Do not open a public issue; see [SECURITY.md](SECURITY.md).

## Reporting a bug

Open an issue with the **Bug report** form (Issues, New issue). Before you open one, search the open and closed issues
for the same error.

A good bug report has:

1. **A minimal reproduction:** the shortest script that shows the problem, with made-up data. It must run on its own.
2. **Expected and actual result:** what you thought would happen, and what happened, copied exactly (the error text in
   full, not paraphrased).
3. **Versions:** tabard (`pip show tabard`), Python, and the OS.
4. **One problem per issue.** Split unrelated problems into separate issues.

Do not paste private data, and do not attach files that contain it. For a security problem, see
[Security problems](#security-problems) instead.

## Requesting a feature

Open an issue with the **Feature request** form. Describe the problem you are trying to solve before the change you
want: a use case lets us find the simplest design. tabard is deliberately small, so a request may be answered with a
simpler option or a "not now".

## Labels and triage

Maintainers label each issue: `bug`, `enhancement`, `documentation`, `question`. An issue that cannot be reproduced
gets `needs-info` until the reporter adds a reproduction. Anyone may comment on an issue or add a reproduction;
maintainers decide the priority.

## Pull requests

Link the issue a pull request closes (`Closes #N`). The pull request checklist lists what a change needs. A fix
includes a test that fails without the fix.
