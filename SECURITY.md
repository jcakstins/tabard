# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue: use GitHub's private vulnerability reporting at
<https://github.com/jcakstins/tabard/security/advisories/new> ("Report a vulnerability" on the repository's
Security tab). Say what is affected, how to reproduce it (a small file helps), and what an attacker could do with it.

You can expect an acknowledgement within a week. Once a fix is released, the advisory is published with credit to you,
unless you prefer otherwise.

## Supported versions

tabard is before 1.0: only the latest release receives security fixes.

| Version | Supported |
| --- | --- |
| latest 0.x release | yes |
| older releases | no |

## What tabard does to stay safe

- **Audited code and dependencies.** ruff's security rules (flake8-bandit) are part of every `poe check`, and
  `uv run poe audit` checks every release pinned in `uv.lock` with pip-audit and every crate in `Cargo.lock` with
  cargo-deny. Open advisories with no release tabard can take (typst 0.15.1, the latest, pins the crates) are each
  ignored in `deny.toml` under a condition that `poe check` verifies against the dependency graph and the code
  (`tools/check_advisory_ignores.py`):
  RUSTSEC-2026-0194 and RUSTSEC-2026-0195 (quick-xml 0.38, under the CSL reader: a `.csl` file with a tag of thousands of
  attributes or namespace declarations would take minutes of CPU or much memory; tabard refuses a tag of more than 64
  attributes before the reader sees it, with a test); the unmaintained-crate notices, none a vulnerability,
  RUSTSEC-2025-0141 (bincode, syntect's built-in syntax sets), RUSTSEC-2024-0436 (paste, a proc-macro run at build time),
  RUSTSEC-2026-0206 (rustybuzz), RUSTSEC-2026-0192 (ttf-parser), RUSTSEC-2024-0449 (unsafe-libyaml, YAML tabard never
  reads) and RUSTSEC-2024-0320 (yaml-rust, syntax files tabard never loads).
  Python: CVE-2026-137940 (pillow 13.0.0, the latest, no fixed release; ImageMath integer division and modulo), ignored
  in `poe audit` with `--ignore-vuln`: tabard never calls `ImageMath`, and pillow reaches it only through matplotlib.
- **Dynamic analysis (fuzzing) of every input boundary.** Two tools, because the inputs enter at two layers.
  *Hypothesis* (`tests/test_fuzz.py`) generates Markdown text, brand kits (`tabard.toml` with its SVG logos), bibliographies,
  citation styles, Mermaid sources and SVG pictures, as free text and as mutations of valid seeds, and calls the public
  API (loading, drawing and saving a report). *cargo-fuzz* (libFuzzer, `crates/core/fuzz`) covers the Rust core's readers
  with coverage guidance and the optimised build the wheels ship: Markdown, fonts (bytes and files), a bibliography, a
  citation style, an SVG, an equation and a PDF. Seed inputs are in `crates/core/fuzz/seeds`, shared by both. The property
  is the same everywhere: the call returns, or raises a `TabardError` that is not an `InternalError`; a traceback from
  a dependency, a panic that reaches Python, a hang and unbounded memory are findings. A short seeded run of the
  Hypothesis tests is part of `poe test` (about half a minute, the same inputs every run); `.github/workflows/fuzz.yml`
  runs every cargo-fuzz target and 20 times the Hypothesis examples, with a new seed, every night and on demand, under a
  memory cap and a deadline. A scheduled run reports and does not gate. Each finding is fixed where the invalid state
  starts and kept as a regression test (`tests/test_brand.py`, `tests/test_report.py`, `crates/core/tests/it`).
- **HTML and SVG output run no one else's code.** Text is escaped; an SVG picture drawn into a page keeps only the
  elements of a still drawing, no event attribute and no link a browser would run; a Markdown link is to a web page, an email address, a phone or a place
  in the document; a font's name stays a name in the stylesheet. Each HTML page carries a Content-Security-Policy
  that lets it load only its own text and `data:` URIs, so a picture's CSS fetches nothing. The vendored Vega,
  Vega-Lite and ELK are unmodified releases with their checksums (`NOTICE` beside them).
- **A chart cannot end the process.** A chart carries and makes at most 100 000 rows, counted before Vega runs, and an
  expression may not call `sequence()`: V8 ends the whole process when a table outgrows it. A chart or a diagram's
  layout that fills half of V8's heap stops with an error instead.
- **The Rust core** is safe Rust (`#![forbid(unsafe_code)]`), and cargo-deny admits only crates from crates.io under
  permissive licences, with no PyO3 in the core (`deny.toml`, in every `poe check`).
- **Release files** are built in CI without a build cache. Each wheel is installed on its own platform from the built
  file alone and run, and the sdist is built and run, before anything is published.
- **One Python runtime dependency**, mini-racer: the V8 that runs the vendored scripts, with no file system or network.
  Nothing downloads or executes at import.
