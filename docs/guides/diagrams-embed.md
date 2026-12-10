# Embed in your site

`tb.embed` turns a diagram into one piece of HTML that goes inline in another site's page: a docs site, a blog, an
app. It works exactly as it does in a report: levels, tooltips, zoom, downloads. It needs no iframe and loads
nothing, so it runs under the host's own Content Security Policy. A diagram needs the `tabard[diagrams]` extra.

```python
import tabard as tb

api = tb.Diagram("Inside the booking API")
gate = api.add("Gateway", icon="shield", tooltip="Checks the app's token")
api.link(gate, api.add("Seat holds", icon="armchair"))

g = tb.Diagram("How a crossing is booked")
app = g.add("Booking app", icon="smartphone")
pay = g.add("Booking API", icon="server", inside=api)
g.link(app, pay, "HTTPS", highlight=True)

part = tb.embed(g, width=540, theme='[data-theme="dark"]')
assert part.problems == ()
policy = "; ".join(f"{name} {sources}" for name, sources in part.csp.items())
print(policy[:60], "...")

with open("host.html", "w", encoding="utf-8") as page:  # the host's page: its own policy, nothing unsafe-inline
    page.write(
        '<!doctype html><html lang="en" data-theme="light"><head><meta charset="utf-8"><title>Booking</title>'
        f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; {policy}">'
        f"</head><body><h1>Booking</h1>{part.html}</body></html>"
    )
```

`part` holds three things:

| Field | What it is |
|---|---|
| `html` | the fragment: `<div class="tabard-embed">` with the drawing in each of the brand's modes, one `<style>` (the fonts as `data:`, the rules that show one mode) and the script |
| `problems` | what is wrong with the drawing at that width: none when it reads well |
| `csp` | what the host's policy adds, by directive: `script-src` and `style-src` (the hashes of the fragment's elements), `font-src data:` (with `fonts="host"`, `connect-src 'self'` instead) and `img-src data:` |

**Put the fragment in as it is.** Each hash covers its element's text to the character: a minifier or a formatter
that touches it breaks the hash, and the browser refuses the script. In Astro, read the file and put it in with
`<Fragment set:html={fragment} />`; add the hashes to the policy your server or host sends.

**A nonce instead.** A server that renders each page and sends a new nonce with it passes that:
`tb.embed(g, width=540, nonce=nonce)`. Every script and style of the fragment carries it, and `part.csp` names it.

**What the host allows.** No `'unsafe-inline'`, no `'unsafe-eval'`, no iframe: `script-src` and `style-src` the
hashes (or the nonce), `font-src data:` (the brand's fonts travel inside), `img-src data:` (the PNG download). The
script adds its few rules through a constructed stylesheet, which a policy does not govern, and no element carries a
`style` attribute.

**Fonts the host already serves.** A site that serves the brand's fonts itself passes `fonts="host"`:
`tb.embed(g, width=540, fonts="host")`. The fragment then carries no `@font-face`: its text names the brand's
family (`font-family="Figtree, sans-serif"`) and the host's own rules draw it, and `part.csp` has no `font-src`. The drawing was
laid out with the kit's font files, so the host must serve the same family name, with every weight and style the
drawing uses (a variable font whose `font-weight` range covers them will do). If it does not, the browser draws the
text in another font: labels come out wider or narrower than they were measured, and can run out of their boxes.
A downloaded SVG or PNG fetches the host's files of the drawing's family, from the host's own origin, and carries them
inside, so it looks like the page: the host's policy allows it with `connect-src 'self'`, which `part.csp` names.
Where the files cannot be fetched (a policy without it, fonts on another origin), the download still comes, its text in
the generic family the drawing names after the brand's (`sans-serif`, or `monospace` for a code font). A whole page
takes the same option: `Report.save`, `Deck.save` and `Document.save` with `fonts="host"`.

**Light and dark.** Each mode's frame (its title, breadcrumb, drawing, toolbar and note) sits on that mode's page
ground, the kit's `background`, padded by its `pad` space, its text in the kit's body family, so a fragment reads on
any host whatever its own colours and font; the drawing's band keeps its own tint (`live-ground`). Without `theme`, the fragment shows the light drawing, whatever the reader's system prefers.
`mode="dark"` shows the dark one, and
`mode="auto"` carries both and shows the dark one when the reader's system prefers dark, for a host whose own colours
follow the system too. A host with a theme switch of its own names the selector its dark mode puts on an element
around the fragment, usually the root: Starlight's `'[data-theme="dark"]'`, or a class such as `'.dark'`. Then that
decides, whatever the system prefers, and `mode` stays out. `tabard check` on the host's saved page walks both modes
and names what only one shows: a host rule that whitens the fragment's dark ground leaves faint text in its dark
mode.

**The first view.** `view="fit"`, the default, shows each level whole, however small its text: an overview first, a
hint saying to zoom in where the text reads below the brand's minimum next to the page's. `view="readable"` shows a
level whole where its smallest text stays at that minimum, and zoomed in to that size where the column is too narrow
(a phone), to pan.

**Its width.** `width` is the column's width in points (a CSS pixel is 0.75 pt): the diagram is laid out for it, its
flow chosen and its text checked at that size. The drawing scales to the column it is put in.

**Several on a page.** Each fragment carries the script; it brings to life only the diagrams no copy has yet, so two
or more fragments on one page each work on their own, with their own ids.
