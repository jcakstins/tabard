# Checking output

Two checks run before anyone looks: what tabard knows while it lays a document out, and what a browser shows of the
HTML it saved.

## Problems from `save()` and `lint()`

`save()` writes the file and returns its problems; `lint()` returns them without writing. Each names where it is,
what is wrong and the numbers behind it: content that overflows its area, a table wider than its place, text below
the kit's minimum, a diagram's link label drawn over a node or over another label. An empty list is a clean document.

```python
import tabard as tb


def fan(flow):
    g = tb.Diagram("Fan", flow=flow)
    hub = g.add("Hub")
    for number in range(10):
        g.link(hub, g.add(f"spoke {number} module"))  # running down: a row too wide for the page
    checked = tb.Report("Checked")
    checked.add(tb.figure(g))
    return checked


print(*fan("down").lint(), sep="\n")
report = fan("right")  # the fix: the diagram runs right
print(report.lint() or "no problems")
```

Fix what a problem names in the script, here by letting the diagram run right, and run it again.

## `tabard check`: saved HTML in a browser

A live diagram moves: it opens levels, zooms, pans and shows tooltips, on a wide screen and on a phone. `tabard check`
opens each saved `.html` file in headless Chromium and looks at every state a reader reaches.

```text
pip install 'tabard[check]'
playwright install chromium-headless-shell      # once: the browser
tabard check out/report.html out/deck.html
```

`chromium-headless-shell` is the one browser the check needs (`playwright install` alone fetches three). Playwright keeps its
browsers in one cache for the whole machine and a new version removes the ones it no longer lists
(`Removing unused browser at ...`), also those other projects use. For a cache of its own:
`PLAYWRIGHT_BROWSERS_PATH=$PWD/.browsers playwright install chromium-headless-shell`, and the same variable when you run
`tabard check`.

From a release's wheel, uninstalled (the wheel named as tabard's, as in [Getting started](getting-started.md)):

```text
uv run --with "tabard[check] @ file://$PWD/$(ls wheels/tabard-0.4.0-*$(uname -m).whl)" tabard check out/report.html
```

It opens the file at a desktop's width (1280 by 800) and a phone's (390 by 844, three device pixels to a pixel), with
reduced motion and no network, in each colour mode the file offers: light and dark for a page with a switch, the one
a page saved with `mode=` holds, and in a host's page the modes its embedded diagrams draw. Dark is the reader's
system preferring it; for a diagram that follows the host's theme (`theme=`), the check also puts that theme's
attribute or class on the page's root, as the host's own switch does, so the host's dark rules apply too (a theme
that names more is checked as the host shows it). Each problem names its width and mode. In each live diagram (each slide's, in a deck), at each level, it looks at the level as
first shown, with the download menu open, zoomed in, panned, fitted, and with each tooltip shown, and names:

- two parts that overlap: nodes, links' labels, the breadcrumb, the toolbar, the note, the caption, and the page's text
  and figures around the diagram;
- a line the diagram draws (a link, a branch, a lifeline) that runs through a text's letters, where nothing opaque
  painted over it (the patch under a link's label) hides it;
- a band's line or a button that runs out of its band, a part that runs out of the window, a node the drawing cuts
  when the level is fitted whole;
- a tooltip over what it describes, the download menu over its button, either out of the window;
- page text wider than the window, an animation that runs although the reader asks for less motion, and a script that
  fails;
- each rule of [axe-core](https://github.com/dequelabs/axe-core) an element breaks with a serious or critical impact
  (a name that leaves out the words a control shows, a scroll region no key reaches, text too faint to read): on the
  page as first shown, and in each diagram's states.

Each problem is printed once, with the states it shows in and the most it measured; the command exits with 1 when a
file has one, else 0. The same file gives the same problems.

```text
report.html at phone width in light mode, diagram 'Refunds', label 'submits' on node 'Review': a link's label covers a
node (as first shown, with its menu open, zoomed in, panned and fitted; 2 by 19 px shared)
report.html: 1 problem
```

It looks at boxes, not pixels; colour only as axe's contrast rule does, in each mode. A PDF's problems are what `save()` returns;
an Office file is looked at with `tabard preview`.
