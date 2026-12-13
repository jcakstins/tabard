# Command line

```bash
tabard help                        # start here: what to make and how, the facts that are not obvious, and the kit's page layouts
tabard help card                   # a recipe: report, deck, letter, card, postcard, badge, certificate, poster, office, print
tabard help sizes                  # every type size name, in points, for the kit tabard finds (--kit for another)
tabard example card                # a complete script making business cards in the kit, printed to run as it is
tabard brand init kits/acme        # a starter kit: every key, commented, with what it does
tabard brand init kits/copy --from tabard   # a copy of a built-in theme (fonts, slide and page layouts) to edit
tabard brand check kits/acme       # checks the kit, draws kits/acme/specimen.pdf, a page per mode (--out elsewhere)
```

`tabard example KIND --kit DIR` prints the script for that kit; redirect it to a file (`> cards.py`) and run it. KIND is a
recipe of `tabard help` (`report`, `deck`, `letter`, `invoice`, `card`, `postcard`, `badge`, `certificate`, `poster`, `flyer`,
`social`); `band`, `office` and `print` have none and say where to read instead.
`tabard preview FILE` draws a `.pdf`, `.pptx`, `.docx`, or a `.potx` or `.dotx` template (as the document it makes) as PNG
pages beside it, named from the whole file name (`deck.potx-1.png`, `deck.dotx-1.png`; `--out DIR` for another folder): a PDF by tabard itself, an Office file through LibreOffice when
installed, else Quick Look on a Mac (the first page only), else LibreOffice in Docker when its image,
`gotenberg/gotenberg:8.17.3`, is already pulled (`docker pull gotenberg/gotenberg:8.17.3`; nothing is downloaded by
`preview`). A reader that has not printed in 60 seconds (Quick Look can hang on an Office file) is stopped, and the error
names what to install: LibreOffice (`brew install --cask libreoffice` on a Mac).

An Office file names its fonts and does not embed them, so a reader draws the kit's only where they are installed: install
the kit's `fonts/` first (macOS: Font Book; Linux: `~/.local/share/fonts`), or the preview shows the reader's substitutes
(Quick Look: Times; LibreOffice in Docker has none of the kit's fonts). To draw with the kit's fonts through Docker,
mount them and preview the PDF it prints:

```text
docker run --rm -v "$PWD:/work" -v "$PWD/kits/acme/fonts:/usr/share/fonts/kit" -e HOME=/tmp --entrypoint soffice \
  gotenberg/gotenberg:8.17.3 --headless --convert-to pdf --outdir /work /work/deck.pptx
tabard preview deck.pdf
```

`tabard check FILE.html ...` opens each saved HTML file in headless Chromium and names every part of a live diagram,
and of the page around it, that overlaps or runs out of its band or the window, in every level and state and each colour mode, and what
axe-core finds of serious or critical impact, exiting with 1 when it finds one ([Checking output](checking.md); `pip install 'tabard[check]'`, then `playwright install
chromium-headless-shell`).

`tabard --help` and `tabard <command> --help` list the options. A mistake prints what went wrong, never a traceback.
