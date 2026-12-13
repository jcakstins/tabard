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

Already installed (`tabard --version` prints a version)? Use it: no `TABARD`, no uv. Otherwise install it only from what the owner gives (`TABARD` in `SKILL.md`):

- **A wheel file** (no build, nothing else needed): pick the one built for the user's system by the end of its name.

| System | The wheel's name ends in |
|---|---|
| Windows, x86-64 | `win_amd64.whl` |
| macOS, Apple silicon | `macosx_..._arm64.whl` |
| macOS, Intel | `macosx_..._x86_64.whl` |
| Linux, x86-64 | `manylinux_..._x86_64.whl` |
| Linux, ARM | `manylinux_..._aarch64.whl` |

- **A commit of the repository** (or `main`, or a checkout), if the owner names one instead: `TABARD` is then
  `"tabard @ git+https://github.com/jcakstins/tabard@<commit>"` (with the quotes; without `@<commit>`, `main`; in a
  checkout, `".[all]"` from its folder). It builds on the machine, which needs [Rust](https://rustup.rs) and takes 5 to 12
  minutes the first time, with no output (`-v` shows the compiler's lines): it has not hung.

Never `--with tabard` or `uvx tabard` by name: a package index's `tabard` may not be the owner's, so it could be anyone's code.

## When it does not start

| Message | Fix |
|---|---|
| `uv` (or `uvx`) is not recognised / not found | open a new terminal after installing, or call uv by its full path |
| a certificate or proxy error while downloading | a company network: add `--native-tls` (uv then trusts the system's certificates) |
| the wheel "is not a supported wheel on this platform" | the wheel is for another system: pick by the table above |
| `ModuleNotFoundError: No module named 'tabard'` | the script ran without `--with TABARD`: run it with `uv run --with TABARD script.py` |
| `ModuleNotFoundError` for altair or matplotlib | add it to the script's header: `# dependencies = ["altair"]` |
