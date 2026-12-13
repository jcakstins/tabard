# Logo files and an email signature

A web page, a social profile or an email takes the logo as a picture file: `brand.save_logos("logos")` writes each of the
kit's logos, in each variant, as a PNG with no paper behind it (`mark-on-light.png`, `mark-on-dark.png`) and
`logo-sheet.png`, one picture of them all, each on the ground it is made for. An SVG logo is drawn in the kit's fonts at
three pixels to its unit (`ppi=` changes that); a PNG, JPEG or WebP logo is copied as it is.

An email client draws no web fonts, no `<style>` and no layout of its own, so a signature is a table with inline styles
in the kit's colours (`brand.color(role)`) and font. Host the logo PNG: clients block a picture sent inside the message.
Name the kit's font first and a common one after it: a recipient who has the font sees it.

```python
from pathlib import Path

import tabard as tb

brand = tb.Brand.load()
ink, accent = brand.color("text"), brand.color("primary")
fonts = f'"{brand.font("body").family}", Arial, Helvetica, sans-serif'
signature = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Signature</title></head><body>
<table cellpadding="0" cellspacing="0" style="font-family: {fonts}; font-size: 14px; color: {ink};">
  <tr>
    <td style="padding-right: 12px;"><img src="https://fernhill.example/mark-on-light.png" width="64" height="64" alt="Fernhill" style="display: block;"></td>
    <td style="border-left: 3px solid {accent}; padding-left: 12px; line-height: 1.4;">
      <strong style="font-size: 16px;">Ana Berg</strong><br>Harbour Master<br>
      <a href="tel:+441174960123" style="color: {ink};">+44 117 496 0123</a><br>
      <a href="mailto:ana@fernhill.example" style="color: {ink};">ana@fernhill.example</a>
    </td>
  </tr>
</table>
</body></html>
"""
Path("signature.html").write_text(signature, encoding="utf-8")
```

- Set links in the ink colour (`text`), as above: a brand colour for text must read on white at 4.5 to 1, which an accent
  often does not. `tabard check signature.html` opens the file in a browser and names a link or text that fails.
- The logo's `width` and `height` are the PNG's shown size in pixels; the PNG is larger, so it stays sharp on a high-density
  screen.
