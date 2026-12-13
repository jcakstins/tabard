# Report: pages to read

A `tb.Report`: the title, `summary(...)` under it, then the report proper `add(...)`. Plain by default (white paper,
no page art); `plain=False` gives the theme's look. It opens as the kit says (a cover in the built-in theme);
`title_block="plain"|"band"|"cover"` picks for one report: a quick one wants no cover, one to share a cover (the
summary then a page of its own). A string is Markdown.

```python
import tabard as tb

r = tb.Report("Q3 support review", subtitle="Response times and what changes next", author="Support team")
r.summary(
    "Replies got faster every month: a second shift covers the evening peak.",
    tb.metrics(tb.metric("2 h 10 min", "first response", change="-35 min"), tb.metric("94 %", "solved in one reply")),
)
r.add(
    "## By month",
    tb.table(
        [["July", "2 h 40 min"], ["September", tb.cell("1 h 45 min", tone="success", strong=True)]],
        columns=["Month", "First response"],
    ),
    "| Channel | Share |\n|---|--:|\n| **Email** | 62 % |\n| [Chat](https://example.test/chat) | 38 % |",  # a pipe table is a table
    tb.note("Saturday has no cover yet.", kind="warning", title="Watch"),
)
print(r.save("report.pdf") or "no problems")
r.save("report.png")  # report-1.png, ... (report-01.png from 10 pages): look at each
```

- Blocks: `tb.metrics`, `tb.note(kind=info|success|warning|danger)`, `tb.table` (`tb.cell(text, tone="danger"|"success"|..., strong=True)` for one cell; `markdown=True` for `**strong**`, `` `code` `` and links in cells; a Markdown pipe table in a string and a ```` ```mermaid ```` fence become a table and a diagram), `tb.columns(tb.card(..))`,
  `tb.figure(chart_or_diagram, caption=)`, `tb.image(path, alt=)`, `tb.page_break()`.
- `.docx` for Word (`tabard help office`), `.html` for a page that reflows; both from the same script. After saving
  `.html`, run `tabard check report.html`: it names what overlaps, is cut or fails axe-core, on a desktop and a phone, light and dark.
- The summary keeps to one page: `lint()` names the summary when it runs over: cut words.
