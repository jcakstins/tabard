---
name: using-tabard
description: Make reports, slide decks, business cards, badges, certificates and posters in a brand, with charts and diagrams, as PDF (print-ready, with bleed and crop marks), PowerPoint, Word, HTML and PNG, with tabard (a Python library); set up a brand kit from a company's colours, fonts and logo, or from its existing reports and decks; check and fix what tabard made. Use when the user asks for a report, a deck, slides, a presentation, business cards, a badge, a certificate, a poster, a chart, a diagram or a brand kit, or names tabard.
argument-hint: "[what to make, e.g. a 6-slide deck about our Q3 results]"
---

# Using tabard

tabard makes a report or a deck from a short Python script: Markdown and a few blocks, styled by a brand kit. You
write the script, run it, check what it reports, look at the pages, and fix. This file is the way in; `recipes/`
(beside this file) holds a short recipe per kind of document, and `references/` the details: read only the ones the
request needs.

## 1. Set up, once per machine

Every command here runs the same on Windows, macOS and Linux as long as each runs on its own: one command per call,
never joined with `&&` or `;`.

1. **Is tabard already installed?** Run `tabard --version`. It prints a version: use it as it is. Below, `tabard ...`
   is then the command itself and a script runs with `python script.py` (or `uv run script.py`); read every
   `uvx --from TABARD tabard ...` as `tabard ...` and every `uv run --with TABARD script.py` as `python script.py`.
   Not found: go on to 2.
2. Run `uv --version`. Missing: tell the user, and with their OK install it as `references/setup.md` says.
3. **Where tabard comes from.** Install only what the owner gave: never `tabard` by name from a package index, which
   may not be the owner's package. Ask the user for the tabard wheel (a file like
   `tabard-0.4.0-cp312-abi3-macosx_11_0_arm64.whl`); given several, pick the one built for their system
   (`references/setup.md`). Below, `TABARD` stands for that file's path. Quote it if it has spaces.
4. Check it works:

```shell
uvx --from TABARD tabard --version
```

## 2. Read what the request needs

**First `recipes/start.md`** (the facts that are not obvious: the `background` role is the kit's paper, sizes are
names, pictures are cropped to fill, the logo's variant), then **the recipe for the kind of document**:
`recipes/report.md`, `paper.md` (equations, citations, numbered references), `deck.md`, `letter.md`, `card.md`, `postcard.md`, `badge.md`, `certificate.md`, `poster.md`,
`flyer.md` (a flyer, a price list), `invoice.md` (a quote or an invoice), `social.md` (a post, a story), `band.md` (a logo or text on a colour), `office.md`, `print.md`, `signature.md` (the logo as PNG files, `brand.save_logos("logos")`; an email signature). The same text is what `tabard help <kind>` prints (here every `tabard` command is
`uvx --from TABARD tabard ...`). With a kit, `tabard example <kind>` (not `band`, `office`, `print`, `signature`) `--kit
<kit>` prints a script that runs as it is in that kit, its every area named: start from it. `tabard help sizes --kit
<kit>` gives the kit's sizes in points; `print(tb.Brand.load("<kit>").pages["card-front"])` a layout's areas, boxes,
sizes and align.

For more:

| The user wants | Read |
|---|---|
| a report (pages) | `references/report.md` |
| a deck, slides, a presentation | `references/deck.md` |
| business cards, badges, a certificate, a poster; a print shop's file (bleed, crop marks) | `references/print.md` |
| a chart from data | `references/charts.md` |
| a diagram (architecture, a flow, a process) | `references/diagrams.md` |
| their brand: colours, fonts, a logo they give | `references/brand-kit.md` |
| a kit made from their existing reports, decks, templates or PDFs | `references/kit-from-material.md` |
| PowerPoint or Word files | `references/office.md` |
| a problem fixed, or a check of what tabard made | `references/check-and-fix.md` |
| setup trouble (uv, Python, Windows) | `references/setup.md` |

## 3. Make it: the loop, every time

1. **Write a script** in the user's folder, named for the document (`q3-review.py`). Start it with this header, so
   `uv` brings a Python that tabard runs on:

```python
# /// script
# requires-python = ">=3.12"
# ///
import tabard as tb

d = tb.Deck("Q3 results", author="Finance team", date="October 2026")
d.slide("Revenue grew for the third quarter running", "- **+12 %** on Q2\n- Every region grew")
problems = d.save("q3-results.pdf")
print(problems or "no problems")
d.save("q3-results.png")  # one picture per slide, to look at
```

2. **Run it:** `uv run --with TABARD q3-results.py` (the first run downloads Python and tabard; later runs start at
   once).
3. **Read what `save()` returned.** An empty list means no problems. Otherwise `print` shows one line for each, which names the page or slide, the area
   and what is wrong: fix each (`references/check-and-fix.md`) and run again. Never hand over a document with problems
   without saying which and why.
4. **Look at every PNG** (`q3-results-1.png`, `-2.png`, ...; `-01.png` from 10 pages) with your file-reading tool;
   for a `.pptx`, `.docx` or a template (`.potx`, `.dotx`), `uvx --from TABARD tabard preview FILE` draws its pages as PNGs first. For an `.html`,
   `uvx --from "TABARD[check]" tabard check FILE.html` names what overlaps or is cut on a desktop and a phone, light and dark (once
   before: `uvx --from "TABARD[check]" playwright install chromium-headless-shell`). Check what `save()` cannot:
   the story reads in order, no slide is crowded or empty, nothing is cut or awkwardly placed, numbers are right. Fix
   and run again until it looks finished.
5. **Hand over:** the files you made, the command to make them again (`uv run --with TABARD q3-results.py`), and
   anything you could not fix.

## Rules

- **Content first.** A slide's title is its point, as a sentence. Use only facts the user gave; a number you do not
  have is a question for the user, not a guess. Write numbers as they should read (`f"{n:,}"`, `"12 %"`).
- **No styling in the script.** No sizes, positions, colours or fonts: the brand and the layout decide them. A look
  that is wrong is fixed in the kit (`references/brand-kit.md`), never in the script.
- **The same commands on Windows, macOS and Linux.** One command per call; no `&&`, `;`, `$(...)`, pipes, heredocs,
  `ls` or `cat`: write, read and list files with your own file tools. Relative paths with forward slashes.
- **A wrong argument raises at once**, naming the allowed values and the closest one: read the message and fix the
  call. The full API, with examples: `uv run --with TABARD python -m pydoc tabard.Deck` (or `tabard.Report`,
  `tabard.metrics`, any public name).
- **Files stay in the user's folder.** Never write into tabard's own folders or the plugin's.
