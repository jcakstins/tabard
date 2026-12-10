# Check and fix

**When:** after every run (the loop in `SKILL.md`), or when the user asks to check or fix a tabard document.

## What `save()` and `lint()` return

A list of problems, each one line: where (page, slide, area), what, and the numbers behind it, such as
`slide 3 'Two things change', area body: content overflows its area (needs 714 pt, has 400 pt)`. Empty means none.
`d.lint()` checks without saving. Fix the cause in the content; never hide a problem.

| Problem | Fix |
|---|---|
| content overflows its area, or the slide | cut words; fewer items; split the slide in two; a table's rows over two slides |
| content runs onto another page (a slide) | the same: a slide holds one idea |
| text below the brand's minimum size | less text in that place: shorter labels, fewer columns, a figure alone on its slide |
| table wider than its place | fewer or shorter columns; abbreviate headers; split the table |
| characters the brand's fonts lack | replace the characters (an emoji, a rare symbol), or a kit font that has them |
| the chart engine warned | read the warning: usually a field name that does not match the data |

A call that raises (`InvalidError`, `BrandError`, ...) names the argument, the allowed values and the closest one:
fix the call as it says. A kit that does not load names every problem in the kit at once.

## What to look for in the PNGs

`save("x.png")` writes `x-1.png`, `x-2.png`, ...: open each one. Check what no rule can:

- **The story:** the titles alone, read in order, tell it; the first slide or page says what this is.
- **Balance:** no slide crammed or nearly empty. A lone short bullet, or one number alone on a `numbers` slide, is a
  `headline` slide instead (the number in its title), or joins the next slide's numbers.
- **Fit:** nothing cut at an edge, no label overlapping, a diagram or chart large enough to read.
- **Truth:** every number and name as the user gave it; nothing invented.
- **The brand:** colours and fonts are the kit's (a fallback font looks different from the rest).

Fix in the script (content, order, layout) or in the kit (the look), run again, and look again. Stop when a page needs
no fix, not after a set number of rounds.
