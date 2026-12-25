# CLAUDE.md: tabard

Stage: product

Template for Rust-first projects with a Python interface (PyO3, maturin): a pure-Rust core, bindings, a Python package, a command
line, and every gate green on the empty project. `README.md` (use), `docs/design-decisions.md` and `docs/template-decisions.md` (why), `docs/shared-files.md` (what
stays identical across projects), `docs/releasing.md` (CI and releases).

**Write docs terse.** This file, the README, `docs/`, docstrings, reports and briefs: state the rule or fact, drop preamble,
repetition and justification a reader does not need to act. Reasons go in `docs/design-decisions.md`, once. Committed files are
public: no absolute paths, no references to folders outside the repository.

## Start here

```bash
uv sync && uv run poe setup          # once per clone: environment (builds the Rust extension: needs rustup), git hooks, commit template, cargo tools
uv run pytest tests/test_brand.py -n 0   # the tests near your change, while you work
cargo test -p tabard --test it markdown::  # one Rust area
uv run poe fast                      # the inner loop, as often as you like: format, lint, types, quick tests
uv run poe check                     # the gate, before you report or merge (then `uv run lint-imports`); skipped in seconds when only docs differ from main, and without the Rust gates when no Rust differs from main
uv run poe check-all                 # the gate with no docs-only skip (the push hook runs this); `GATE_SCOPE=all uv run poe check-all` also runs the Rust gates whatever changed
uv run poe gate-tests                # the gate proofs and the tools' own tests: after changing a gate or a tool (CI runs them)
uv run poe full                      # `check`, the build and the gate proofs: in CI
```

| To ... | Look at |
|---|---|
| add Python logic | the module the map in `docs/design.md` gives it; a public name in `src/tabard/__init__.py` only if agents use it |
| add Rust logic | a `pub` function in `crates/core/src/<concept>.rs`, re-exported in `lib.rs`; `markdown.rs` is a small model |
| expose it to Python | a `#[pyfunction]` in `crates/python/src/lib.rs` exported from `mod _core`; its stub line in `src/tabard/_native/_core.pyi`; a function in `src/tabard/engine.py`, the only module that imports it |
| add a command | `src/tabard/cli.py` |
| change what `tabard help` tells an agent | `src/tabard/recipes/*.md` and the same file in `plugin/skills/using-tabard/recipes/` (a test keeps them identical; their scripts run in the tests); `tabard example` builds its scripts in `src/tabard/guide.py` |
| add an error | the core's `Error` (`error.rs`), mapped in `crates/python/src/error.rs`, a class in `errors.py`; a choice's message comes from `errors.unknown` |
| change any default look (a derived colour, a size, a space, an element's style) | `src/tabard/kits/tabard/tabard.toml`, never code; a new key is a field, with a docstring, on its type in `src/tabard/brand.py` |
| style a new kind of element | a frozen style type in `brand.py` (fields with kinds, `READABLE`), its section in the theme file; writers read `Brand.style` |
| change how a page is laid out | `src/tabard/pages/` (`report.typ`, `blocks.typ`: they read `document.json`, never user text as code); a choice a kit makes is a named value in `[page]` |
| add or change a page layout (text placed on a report's pages) | a TOML file with `medium = "page"` in `src/tabard/layouts/` (the format: `docs/guides/pages.md`; drawn by `pages/report.typ`, Word text boxes in `outputs/docx.py`) |
| add or change a document's page (a card, a badge, a poster: no flow) | a TOML file with `medium = "page"`, no flow, its `paper`, in `src/tabard/layouts/` (`docs/guides/pages.md`); filled by `Document.page` |
| add a paper or slide size | `FORMATS` in `src/tabard/formats.py`, its standard in the comment |
| add or change a slide layout | a TOML file in `src/tabard/layouts/` (the format: `docs/design.md`, "Layouts"; read by `layouts`, drawn by `pages/deck.typ`); it must read in every kit |
| change how Mermaid looks in the brand, or which nodes it finds | `config` and `NODES` in `src/tabard/mermaid.py`; Mermaid's own files are `src/tabard/vendor/mermaid` (NOTICE); the shim `src/tabard/js/mermaid-*.js` |
| build what a release attaches | `uv run poe release-wheels`: tabard's sdist and wheel in `dist/release`, checked |
| look at a report or a deck | `uv run python examples/report.py out` (or `deck.py`), then the PNG pages and the HTML in `out/` |
| change the documentation site | the guides in `docs/guides/` are its pages (their ```python blocks run at build time, their output shown under them: `tools/docs_hook.py`); the nav, theme and API reference in `mkdocs.yml` and `docs/reference/`; `uv run poe docs-serve` to watch, `uv run poe docs` (strict, in `check`) to build `site/` |
| check Office output | the rules every .pptx and .docx keeps: `RULES` in `tests/outputs/test_ooxml.py` (a reader's new failure is a row); in LibreOffice against the PDF: `uv run poe office-render` (Docker; `full` and CI); PDF, PNG and HTML unchanged by Office work: `uv run python tools/check_office.py unchanged main` |
| check live HTML (a diagram's levels, tooltips, zoom) | `uv run poe html-render` (headless Chromium, once: `uv run playwright install chromium-headless-shell`; `full` and CI): the checks are `CHECKS` in `tools/check_html.py`, the script `src/tabard/js/diagram-live.js` |
| find what overlaps, is cut or fails axe-core in saved HTML | `uv run tabard check out/report.html`: `src/tabard/browser.py` (the rules, the states walked), `src/tabard/js/check.js` (what it measures, `audit` runs axe); its crowded documents and planted overlaps are `crowded` and `PLANTS` in `tools/check_html.py`; the one overlap rule is `problems.shared` |
| word a changelog line | the commit subject, as a user reads it (`docs/rules.md`, "Git conventions"); never edit `CHANGELOG.md`: `uv run poe changelog` prints what the next release writes |
| test it | "Testing" and "Rust tests" in `docs/rules.md`; `crates/core/tests/it/` (Rust), `tests/` (Python) |
| add a macros crate | "Adding a macros crate" in `docs/rules.md` |
| change a gate | `pyproject.toml` (Python tools, poe tasks), `Cargo.toml` (Rust lints, tool pins); a proof in `tests/tools/` (the template's shared gates all have one; for your own it is recommended) |
| keep files identical across projects | `docs/shared-files.md` |

**State:** phases 1 and 2 (`docs/design.md`, "Phases"): `errors`, `problems`, `engine` (Rust core: `typeset`,
`markdown`, `fonts`), `brand` (with the built-in `tabard` theme in `src/tabard/kits/tabard`), `layouts` (slide and page
layouts as files, a report's own pages among them, tabard's own in `src/tabard/layouts`), `blocks`, `Report` to PDF,
PNG, SVG and HTML (`report`, `pages`, `outputs.paged`, `outputs.web`), `Deck` to the same (`deck`, `pages/deck.typ`,
`outputs.slideshow`; `outputs.html` is what the HTML writers share), `Document` (pages without a flow: cards, badges,
posters; `document`, `outputs.proof`, `outputs.pptx`; print: bleed, crop marks, sheets in `outputs.paged`), page
sizes by name (`formats`), diagrams (`diagram`: ELK through
`engine.layout_graph`, Lucide icons; Mermaid of every kind drawn by Mermaid, `mermaid` through `engine.render_mermaid`,
experimental, its files xz-compressed in `src/tabard/vendor/mermaid`), charts (`charts`: Altair and Vega-Lite through `engine.render_chart`,
the vendored Vega in `src/tabard/vendor/vega` and our scripts in `src/tabard/js`, live in HTML; `tb.chart()` for
matplotlib; `drawing` holds the `Figure` protocol) and the commands (`cli`: `brand init`, `brand check`; `help` and
`example` from `guide`; `preview` from `preview`, a PDF drawn by the core's `preview`; `check` from `browser`, saved
HTML in headless Chromium, the `tabard[check]` extra) are in.

## Names

`tabard` (PyPI package, GitHub repository, Rust crate; `tabard-python` is the bindings crate), `tabard` (import; alias `tb` in
docs), `tabard` (command, config file `tabard.toml`, cache folder), `TABARD_*` (env vars), `TabardError` (base exception).
Identity is spelled in full, what a person types with the short prefix; a hyphen for what lives in a shell or a file system,
an underscore only where Python, Rust or an environment variable needs it. Names inside the package carry no prefix.

## Architecture

The module map (layers, each module's job, interface and what it hides) is in `docs/design.md`, "Structure"; it lives
there only. Imports flow **downward only**, modules on one row are independent (import-linter: contracts in
`pyproject.toml`, run by `tests/test_layering.py` and `uv run lint-imports`); a new module gets its row in both. A
forbidden import means the code is in the wrong layer: move it. Only `engine` imports `_native`; writers know content
only through `blocks`.

**Rust core:** `crates/core` (pure Rust: no PyO3, no numpy, `#![forbid(unsafe_code)]`; one
file per concept; `error.rs` the one error type) and `crates/python` (PyO3 bindings building `tabard._native._core`; generic: no
logic of the core, only the mapping of calls and errors). A refusal of the core is a Python `InvalidError`, imported when the first
one is raised. There is no other boundary. Python code never reimplements the core; a core function is exposed as it is.

## Rules

@docs/rules.md

The shared rules above come from the template (`docs/rules.md`, updated by `copier update`). This project's own rules go
here, below them; this file is the project's and an update never changes it.

- **Design:** `docs/design.md` is the source of truth for what tabard is and how it is built.
- **No other brands.** No logos, marks, fonts, templates or palettes of other companies or products live in this
  repository; the built-in `tabard` theme is the project's own. Tests and examples use made-up kits with other OFL fonts.
- **No positional booleans in `src/`** (ruff `FBT`, which the template leaves off): a library call reads as English, and
  `save(path, True)` says nothing at the call site; a boolean parameter is keyword-only.
- **Portable tests:** expect what the run itself derives (Typst's box against Word's, a file saved twice), with a stated
  tolerance; exact only for what tabard computes from its inputs. Never a value captured on one machine (hash, pixel, size).
- **Fuzz tests are one file:** `tests/test_fuzz.py` holds every boundary's input fuzzing (the default "a new test file only for a new module" is overridden: the file is about one concern, dynamic analysis, across modules, with one set of generators); a finding's regression test goes in its module's test file.
- **Name guard:** `tools/check_names.py` (in `poe check`) fails on tokens whose SHA-256 is in its blocklist. Never add the
  words themselves to the repository, only their hashes.
