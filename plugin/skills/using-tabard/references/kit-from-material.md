# A kit from existing material

**When:** the user gives a company's existing reports, decks, templates or PDFs (PDF, PPTX, POTX, DOCX, DOTX,
pictures) and wants tabard to look like them. From colours, fonts and a logo alone: `brand-kit.md`.

## Rules

- Use only material the user gives you and may use. Ask before you look further.
- The kit is a folder in the user's project (`kits/<name>/`), never inside tabard or this plugin.
- Fonts: the user's own font files (they hold the licence). Without them, name the closest free OFL family (Google
  Fonts) and why, and download it only with the user's OK; keep its licence file beside it in `kits/<name>/fonts/`.
- Say what you could not match. Close and honest beats a copy that claims to be exact.

## Steps

1. **Inspect the files.** The script `scripts/inspect_material.py` sits in this skill's folder (beside `SKILL.md`);
   pass it the user's files or the folder holding them:

   `uv run <this skill's folder>/scripts/inspect_material.py <their folder> --out material`

   It writes `material/<file>-<n>.png` (every PDF page), `material/<file>-media/` (the pictures inside a PowerPoint
   or Word file: logos are often there) and `material/summary.json`. A PowerPoint or Word file with no PDF of it:
   ask the user to export one (File, Export, PDF), so you can see its pages.
2. **Look at the pages** (the PNGs) and read the summary. Write down what recurs: the cover, a section divider, the
   content slide, a numbers slide, the closing slide; the margins, where the logo sits, the type sizes.
3. **Map to the kit:**

| In their files | In `tabard.toml` |
|---|---|
| theme `accent1` (or the colour that leads on covers and headings) | `[colors.light] primary` |
| `accent2`, or a small recurring accent | `secondary` |
| `lt1` / `dk1` (the page and text colours) | `background` / `text` |
| `accent1` to `accent6` | `series` (chart colours, in order) |
| theme fonts `heading` / `body` | `[fonts] heading` / `body`: the files, or the OFL match |
| title and body sizes (pt; Word's `size_pt`, a deck's look) | `[type.slide]` / `[type.page]` `base`, `[type] ratio` |
| margins (Word's `margins_mm`; a layout's placeholder `x`) | `[space.page]` / `[space.slide]` `margin` (mm) |
| a logo in `-media/` or from the user (SVG) | `[logos]`, `[page] logo` |

   A placeholder box is `x y width height` in shares of the slide: `x = 0.05` on a 338 mm slide is a 17 mm margin.
4. **Write the kit:** `uvx --from TABARD tabard brand init kits/<name>`, then set what step 3 found (`brand-kit.md`
   shows the file). Copy font and logo files with Python, the same on every system:
   `uv run python -c "import shutil; shutil.copytree('material/fonts', 'kits/<name>/fonts')"`.
5. **Recurring layouts** become layout files in `kits/<name>/.tabard/layouts/<layout>.toml`: a grid of named areas
   copying the arrangement (a title panel on the left, numbers in a row, a picture bleeding off an edge). Areas name
   roles (`fill = "primary"`), never hex colours. A kit layout named like a built-in one (`cover`, `chapter`, `end`)
   replaces it. The built-in layouts are the models, one commented file each, in the folder this prints:
   `uv run --with TABARD python -c "import tabard, pathlib; print(pathlib.Path(tabard.__file__).parent / 'layouts')"`.
6. **Check:** `uvx --from TABARD tabard brand check kits/<name>` until it reports no problems.
7. **Compare:** make a short deck and report with the kit (`deck.md`, `report.md`), save the PNGs, and look at each
   beside the matching source page. Fix the biggest difference first (colour, then type, then spacing, then layout),
   and repeat until they read as one family.
8. **Hand over:** the kit folder, the comparison (which source page against which tabard page), and what differs and
   why (a substituted font, an effect tabard does not draw).
