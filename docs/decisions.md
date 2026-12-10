# Design decisions

Why tabard works the way it does, in short. Each line links to the decision in full, with its reasons and what was
tried.

- **One install, no browser.** Typst lays out every page inside the library
  ([Typst in process](design-decisions.md#typst-runs-in-process-as-the-typst-crate)); diagrams and charts are laid
  out and drawn in an embedded V8, not a browser
  ([diagrams](design-decisions.md#diagrams-are-laid-out-by-elk-run-in-mini-racer-v8),
  [charts](design-decisions.md#charts-are-vega-lite-drawn-by-the-vendored-vega-in-our-v8-owner-2026-12-03-spike)).
- **The look lives in one file.** Every formatting value is in the theme's file, never in code
  ([one file](design-decisions.md#every-formatting-value-lives-in-the-themes-file-owner-2026-12-03)); a kit that
  fails a check does not load, and says every problem at once
  ([the loader](design-decisions.md#brand-owns-the-look-the-loader-reports-every-problem)).
- **Light and dark are both designed.** Dark is never derived from light
  ([dark](design-decisions.md#dark-is-never-derived-from-light)); derived colours meet WCAG contrast
  ([colour arithmetic](design-decisions.md#colour-arithmetic-wcag-2x-contrast-cie76-distance-srgb-mixing)).
- **Layouts are files anyone writes.** Slides and pages are laid out by TOML layouts, not code
  ([layouts](design-decisions.md#slides-are-laid-out-by-layouts-files-anyone-writes),
  [millimetres](design-decisions.md#a-page-layout-has-one-unit-millimetres-for-its-art-too-2026-12-05)).
- **Plain for print by default.** A report prints without wasting ink; the theme's full look is one argument away
  ([plain](design-decisions.md#reports-are-plain-by-default-a-themes-plain-look-is-its-own-keys-owner-2026-12-04)).
- **HTML is one offline file**, live diagrams and charts included
  ([HTML](design-decisions.md#html-one-file-offline-both-modes),
  [live diagrams](design-decisions.md#live-diagrams-every-level-drawn-the-script-only-shows-it-owner-2026-12-06)).
- **Office files are native**: text and tables editable, at the places the PDF puts them
  ([Office](design-decisions.md#office-files-native-objects-at-typsts-boxes-our-own-ooxml-spike-2026-12-04)).
- **Agents are first-class users**: recipes, examples and previews from the command line
  ([agents](design-decisions.md#an-agents-way-in-recipes-examples-and-previews-from-the-command-line-owner-2026-12-05)).

Every decision: [the full record](design-decisions.md).
