# Setup

**When:** the first run on a machine, or when `uv` or tabard will not start.

tabard needs one program, `uv`. uv brings the right Python (3.12 or newer) and tabard's own dependencies; nothing else
is installed system-wide: no browser, Node or fonts.

## Install uv (ask the user first)

Run the official installer for their system, then open a new terminal (or use the full path the installer prints) so
`uv` is found. Windows (PowerShell):

    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

macOS and Linux:

    curl -LsSf https://astral.sh/uv/install.sh | sh

Or a package manager the user already has: `winget install --id=astral-sh.uv -e`, `brew install uv`, `pipx install uv`.
uv lands in `~/.local/bin` (Windows: `%USERPROFILE%\.local\bin`). Source: docs.astral.sh/uv.

## Where tabard comes from

Already installed (`tabard --version` prints a version)? Use it: no `TABARD`, no uv. Otherwise `TABARD` (in
`SKILL.md`) is one of these:

- **PyPI, the default:** `TABARD` is `tabard`. uv downloads the wheel built for the user's system, once per version; no
  Rust, no build. Only this repository's release workflow can publish `tabard` there (PyPI trusted publishing): the
  project page, pypi.org/project/tabard, links to github.com/jcakstins/tabard and shows each file's provenance from its
  release run.
- **A wheel file**, if the owner gives one instead (no build, nothing else needed): pick the one built for the user's system by the end of its name.

| System | The wheel's name ends in |
|---|---|
| Windows, x86-64 | `win_amd64.whl` |
| macOS, Apple silicon | `macosx_..._arm64.whl` |
| macOS, Intel | `macosx_..._x86_64.whl` |
| Linux, x86-64 | `manylinux_..._x86_64.whl` |
| Linux, ARM | `manylinux_..._aarch64.whl` |

- **A commit of the repository**, only for work not yet released and only if the owner names one: `TABARD` is then
  `"tabard @ git+https://github.com/jcakstins/tabard@<commit>"` (with the quotes; in a checkout, `".[all]"` from its
  folder). It builds on the machine, which needs [Rust](https://rustup.rs) and takes 5 to 12 minutes the first time, with
  no output (`-v` shows the compiler's lines): it has not hung. Each commit leaves its own build of about 1.2 GB in uv's
  cache, so keep to one commit, and go back to PyPI once the work is released (`uv cache clean tabard` then frees the old
  builds).

Never a `tabard` from any other package index or fork: it could be anyone's code.

## When it does not start

| Message | Fix |
|---|---|
| `uv` (or `uvx`) is not recognised / not found | open a new terminal after installing, or call uv by its full path |
| a certificate or proxy error while downloading | a company network: add `--native-tls` (uv then trusts the system's certificates) |
| the wheel "is not a supported wheel on this platform" | the wheel is for another system: pick by the table above |
| `ModuleNotFoundError: No module named 'tabard'` | the script ran without `--with TABARD`: run it with `uv run --with TABARD script.py` |
| `ModuleNotFoundError` for altair or matplotlib | add it to the script's header: `# dependencies = ["altair"]` |
