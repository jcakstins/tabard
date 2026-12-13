# A report

**When:** the user wants pages to read: a review, a summary, a proposal, a one-pager. For slides, `deck.md`.

## Steps

1. Get the content first: the main point and the facts behind it. Ask for what is missing.
2. Write the script (the header from SKILL.md, then the report). First, under the title, `r.summary(...)`: what the
   report covers, the executive summary, the key results (`tb.metrics`, a chart), a `tb.note` for a decision. The
   report proper is `r.add(...)`, straight under it (after a cover: from the next page): introduction, the problem,
   the detail under `##` headings.
3. Save `.pdf` (to share) and `.png` (to look at); `.html` if they want a web page that reflows, `.docx` if they want
   to edit it in Word (`office.md`). A report is plain, for print (white paper, no page art). It opens with the
   kit's choice (a cover in the built-in theme); `title_block="band"` or `"plain"` for a quick report that starts on
   page 1, `"cover"` for one to share; `plain=False` only for a screen look.

```python
# /// script
# requires-python = ">=3.12"
# ///
import tabard as tb

r = tb.Report("Q3 support review", subtitle="Response times and what changes next", author="Support team")
r.summary(
    "Replies got faster every month: a second shift covers the evening peak, and the **ten most common questions** "
    "now have saved answers.",
    tb.metrics(
        tb.metric("2 h 10 min", "first response", change="-35 min"),
        tb.metric("94 %", "solved in one reply", change="+3 pt"),
    ),
)
r.add(
    "## By month",
    tb.table(
        [["July", "2 h 40 min"], ["August", "2 h 05 min"], ["September", "1 h 45 min"]],
        columns=["Month", "First response"],
        caption="Median first response, by month",
    ),
    tb.note("Saturday has no cover yet: the backlog waits until Monday.", kind="warning", title="Watch"),
    "## Next quarter",
    tb.columns(tb.card("Weekend cover", "One person each Saturday."), tb.card("Saved answers", "Ten more.")),
)
print(r.save("support-review.pdf") or "no problems")
r.save("support-review.png")
```

## The blocks

A string is Markdown (headings, **bold**, lists, links, quotes, code). The rest, each with examples in
`python -m pydoc tabard.<name>`:

| Block | Use it for |
|---|---|
| `tb.metrics(tb.metric(value, label, change=))` | two to four numbers that carry the message |
| `tb.note(text, kind=, title=)` | a decision, a risk or a next step: `info`, `success`, `warning`, `danger` |
| `tb.table(rows, columns=, caption=, markdown=False)` | rows as lists or dicts; a caption saying what they show; `markdown=True` reads each cell as inline Markdown (strong, emphasis, code, links) |
| `tb.cell(text, tone=, strong=)` | one table cell set apart: `tone` is `accent`, `muted`, `success`, `warning` or `danger` (the brand picks the colours); `strong=True` |
| `tb.columns(*items)`, `tb.card(title, text)` | options or steps side by side |
| `tb.figure(chart or diagram, caption=)` | a chart (`charts.md`) or a diagram (`diagrams.md`) |
| `tb.image(path, alt=, caption=)` | a PNG, JPEG or SVG the user gave; `alt` says what it shows |
| `tb.page_break()` | what follows starts the next page |

A letter, a memo or a form is a report in a page layout: `tb.Report("Subject", date=..., layout="letter")`, then
`r.place(address="Ms A Reed  \nHarbour Ltd", reference=...)` fills its areas (two spaces end a line) and `r.add(...)`
the text; `print(tb.Brand.load().pages["letter"])` lists the areas. A kit's own: `docs/guides/pages.md` of tabard.

## Checks

- `save()` printed "no problems"; else `check-and-fix.md`.
- Every page PNG: the first page states the main point and keeps to one page (else `lint` names the summary: cut it);
  no table split awkwardly; headings not stranded at a page foot.
