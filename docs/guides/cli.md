# Command line

```bash
tabard help                        # start here: what to make and how, the facts that are not obvious, and the kit's page layouts
tabard help card                   # a recipe: report, deck, letter, card, postcard, badge, certificate, poster, office, print
tabard help sizes                  # every type size name, in points, for the kit tabard finds (--kit for another)
tabard example card                # a complete script making business cards in the kit, printed to run as it is
tabard brand init kits/acme        # a starter kit: every key, commented, with what it does
tabard brand init kits/acme --from tabard   # a copy of a built-in theme (fonts, slide and page layouts) to edit
tabard brand check kits/acme       # checks the kit, draws kits/acme/specimen.pdf, a page per mode (--out elsewhere)
```

`tabard example KIND --kit DIR` prints the script for that kit; redirect it to a file (`> cards.py`) and run it. KIND is a
recipe of `tabard help` (`report`, `deck`, `letter`, `invoice`, `card`, `postcard`, `badge`, `certificate`, `poster`, `flyer`,
`social`); `band`, `office` and `print` have none and say where to read instead.
`tabard preview FILE` draws a `.pdf`, `.pptx` or `.docx` as PNG pages beside it (`--out DIR` for another folder): a
PDF by tabard itself, an Office file through LibreOffice when installed, else Quick Look on a Mac (the first page
only), else LibreOffice in Docker when its image is already pulled.
`tabard check FILE.html ...` opens each saved HTML file in headless Chromium and names every part of a live diagram,
and of the page around it, that overlaps or runs out of its band or the window, in every level and state and each colour mode, and what
axe-core finds of serious or critical impact, exiting with 1 when it finds one ([Checking output](checking.md); `pip install 'tabard[check]'`, then `playwright install
chromium-headless-shell`).

`tabard --help` and `tabard <command> --help` list the options. A mistake prints what went wrong, never a traceback.
