# Showcase scripts

The scripts behind the pictures of the README, each a file in [`examples/showcase/`](https://github.com/jcakstins/tabard/tree/main/examples/showcase) that you can run, copy and adapt. Each block below is that script's own code, and a test keeps it so; the authors, data and stories are made up.

## An animated sequence diagram

A [Mermaid](diagrams-mermaid.md) sequence diagram told in [scenes](diagrams-scenes.md#mermaid): each `%% scene:` line is a step, and the messages come in one by one, each drawing itself from its sender to its receiver. `save()` writes the GIF that loops, for a README or an email; the same diagram in a report is a web page with a player (play, step, scene counter). Needs the `mermaid` extra.

```python
# examples/showcase/animated-sequence.py
import tabard as tb

desk = tb.Diagram.from_mermaid(
    """sequenceDiagram
    participant Reader
    participant Desk
    participant Catalogue
    participant Shelf
    %% scene: The reader hands a book in
    Reader->>Desk: Return the book
    %% scene: The desk scans the barcode
    Desk->>+Catalogue: Scan barcode
    %% scene: The catalogue says where it lives
    Catalogue-->>-Desk: Shelf mark 823.9
    %% scene: A torn spine is mended first
    Note over Desk: Torn spine: mend it
    %% scene: The book goes to its shelf
    Desk->>Shelf: Shelve at 823.9
    %% scene: A receipt goes back
    Desk-->>Reader: Receipt
""",
    title="A return at the desk",
    note="Each scene brings one step of the story",
)

problems = desk.save("desk-return.gif")  # loops; every scene with its halo and note
```

## A research paper

Equations (display, aligned, cases, a matrix), numbered references to them, an annotated matplotlib figure, an Altair chart, a table, citations and the reference list from a BibLaTeX file, as a PDF, a web page and a Word file. More: [Papers](papers.md) (citation styles, footnotes, columns, what each output keeps).

```python
# examples/showcase/research-paper.py
import tabard as tb

paper = tb.Report(
    "Creep of a tempered steel: a worked example",
    author="I. Vale and N. Okoro",
    title_block="plain",
    bibliography="research-paper.bib",
    section_numbers=True,
    columns=2,
)
paper.add(
    "## Introduction",
    "Creep follows a power law [@vale2021], $dot(epsilon) = A sigma^n$, in the stress $sigma$. Damage grows with the "
    "strain rate, as in @eq:damage.",
    tb.equation("dot(omega) = (B sigma^chi) / ((1 - omega)^phi)", label="eq:damage"),
    "## Method",
    "The fit has two regimes, @eq:regimes, and the stresses of the three tests form the matrix in @eq:tests.",
    tb.equation(
        'dot(epsilon) = cases(A sigma^n & "if" sigma <= sigma_0, A sigma_0^n e^(beta (sigma - sigma_0)) & "otherwise")',
        label="eq:regimes",
    ),
    tb.equation("bold(S) = mat(60, 80, 100; 120, 140, 160)", label="eq:tests"),
    tb.references(),
)
problems = paper.save("research-paper.pdf")
```

## Word and PowerPoint

A report and a deck saved as `.docx` and `.pptx`, and as templates (`.dotx`, `.potx`) for Office's "New from template": the brand is the file's theme, its styles and slide layouts, and the text stays editable. Limits: figures are pictures, not editable charts; Word and PowerPoint set the lines and pages themselves; fonts are named, not embedded, so hand out the kit's font files ([what is kept and lost](office.md)).

```python
# examples/showcase/office.py
import tabard as tb

r = tb.Report("Quarterly update", author="Operations", date="December 2026", title_block="band")
r.add(
    "## Deliveries",
    "Orders shipped on time rose to **97 %**.",
    tb.metrics(tb.metric("97 %", "on time", change="+4 pt")),
)
problems = r.save("update.docx", "report.png")  # styles named after the brand, text Word can edit
problems += tb.Report("Brand").save("brand.dotx")  # an empty report: a blank Word template

d = tb.Deck("Quarterly update", author="Operations")
d.slide("Quarterly update", layout="cover", subtitle="October to December")
d.slide("Orders shipped on time rose to 97 %", tb.metrics(tb.metric("97 %", "on time", change="+4 pt")))
problems += d.save("update.pptx")  # the brand's layouts are slide layouts
problems += tb.Deck("Brand").save("brand.potx")  # a deck with no slides: a blank PowerPoint template
```

## Print pages and a journal paper

Business cards, badges and certificates with bleed, crop marks and many to a sheet ([`print-pages.py`](https://github.com/jcakstins/tabard/blob/main/examples/showcase/print-pages.py), [Documents and print](documents.md)), and the page of an IEEE Transactions article ([`journal-paper.py`](https://github.com/jcakstins/tabard/blob/main/examples/showcase/journal-paper.py), [Papers](papers.md)).
