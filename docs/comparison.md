# tabard, Typst, LaTeX and Word

Typst does the typesetting; tabard adds brand, charts, diagrams, checks, Office and HTML. Every tabard cell links to a
script that runs ([`examples/showcase/`](../examples/showcase)); every other cell is checked against the maker's own
documentation, below, on 2026-12-24. A cell says what the source supports and no more: ✅ supported, ⚠️ partly (the sentence
under the table says what is missing), ❌ not. Tools change: check the source before you rely on a cell.

| | tabard | Typst | LaTeX | Word |
|---|---|---|---|---|
| **Journal templates** | ⚠️ ([IEEE Transactions](../examples/showcase/journal-paper.py)) | ✅ [1] | ✅ [2] | ✅ [3] |
| **One source for PDF, HTML, Word, PowerPoint** | ✅ ([paper](../examples/showcase/research-paper.py), [office](../examples/showcase/office.py)) | ⚠️ [4] | ⚠️ [5], [6] | ⚠️ [7] |
| **Animated diagram GIFs** | ✅ ([diagram](../examples/showcase/animated-sequence.py)) | ⚠️ [8] | ⚠️ [9] | ⚠️ [10] |
| **Charts from Python** | ✅ ([paper](../examples/showcase/research-paper.py)) | ⚠️ [11] | ⚠️ [12] | ⚠️ [13] |
| **Equations in Word** | ⚠️ ([paper](../examples/showcase/research-paper.py)) | ❌ [4] | ⚠️ [5] | ✅ [14] |
| **Citations from BibTeX** | ✅ ([paper](../examples/showcase/research-paper.py)) | ⚠️ [15] | ✅ [16] | ⚠️ [17] |
| **Runs without a LaTeX install** | ✅ ([install](../README.md#install)) | ✅ [18] | ❌ [19] | ✅ [20] |

What each ⚠️ and ❌ means, one sentence each:

- **Journal templates, tabard:** one journal is built in, the page of an IEEE Transactions article (`brand="journal-ieee"`;
  [Papers](guides/papers.md) quotes each rule and the test that checks it on the PDF); no other journal's class or layout is.
- **One source, Typst:** it writes PDF, PNG, SVG and HTML, and its HTML export is experimental [4]. **LaTeX:** tex4ht
  converts to HTML and pandoc to Word and PowerPoint, as separate tools [5], [6]. **Word:** it saves its own documents as
  PDF [7]; whether it exports clean HTML is not checked here.
- **Animated diagrams, Typst:** stepped reveals in slides through Touying and fletcher, not a GIF [8]. **LaTeX:** the
  animate package makes PDF animations, beamer overlays step slides [9]. **Word:** PowerPoint animates objects and saves a
  slide show as an animated GIF, and SmartArt is its diagram [10]; neither lays a diagram out from code.
- **Charts, Typst, LaTeX, Word:** each has charts (CeTZ-plot and Lilaq, pgfplots, Insert > Chart), written in its own
  language or drawn by hand, not from Python data code [11], [12], [13]; tabard's are Altair, Vega-Lite or matplotlib.
- **Equations in Word, tabard:** a Word file holds each equation as a picture with its source as the alt text, not an
  editable Word equation. **LaTeX:** pandoc writes TeX maths to Word's own equation markup (OMML) [5], as a separate step.
- **Citations, Typst:** reads BibLaTeX `.bib` and Hayagriva files [15], which covers most BibTeX entries but is not BibTeX.
  **Word:** keeps its own list of sources; the page does not mention importing a BibTeX file [17].

tabard does not read LaTeX maths syntax: equations are Typst's (`sigma_(e q)`, `mat(1, 2; 3, 4)`), so a LaTeX formula is
retyped. A journal that takes only a `.tex` file in its own class needs LaTeX, and tabard writes no `.tex` today; a basic export to the standard `article` class plus a `.bib` file, to move into that class, is a direction, not a promise. An Office file from tabard keeps figures as pictures, not editable charts; Word lays the pages out itself; fonts
are named, not embedded ([Office output](guides/office.md)). tabard has no Python-API row: a fair cell for LaTeX needs a
source this page does not have.

## Why tabard over LaTeX and plain Typst

What the makers' own pages say, and what tabard does about it today.

| Pain | Source | What tabard does |
|---|---|---|
| LaTeX: a large document can take longer to compile than a hosted compiler allows [21] | Overleaf's page on compile timeouts | tabard runs on your machine: no hosted time limit |
| LaTeX: two packages that ask for different options of a third stop the build, "option clash" [22] | the TeX FAQ | tabard has no packages to combine: a brand is one `tabard.toml`, a document is Python calls |
| LaTeX: load order matters, hyperref "comes last of your loaded packages" [23] | the hyperref manual | the same: there is no order of loading to get wrong |
| LaTeX: 7+ GB for a full install [19] | TeX Live | `pip install tabard`; Typst is inside, no dependency |
| Typst: "there are still features that Typst does not (yet) support", among them a plotting ecosystem as established as LaTeX's [24] | Typst's guide for LaTeX users | charts (Altair, Vega-Lite, matplotlib) and diagrams in the brand are built in |
| Typst: HTML export is experimental, and it writes PDF, PNG, SVG and HTML only [4] | Typst's docs | HTML pages, Word and PowerPoint from the same script |

A row says what tabard does, not that it is better in every way: Typst typesets every tabard page, and the LaTeX packages
for a journal's exact layout have no match here beyond the IEEE page.

## Sources

1. Typst Universe: charged-ieee is "An IEEE-style paper template to publish at conferences and journals for Electrical Engineering, Computer Science, and Computer Engineering" (<https://typst.app/universe/package/charged-ieee>); "In Typst, templates are functions in which you can wrap your whole document." (<https://typst.app/docs/tutorial/making-a-template/>).
2. CTAN: IEEEtran is a "Document class for IEEE Transactions journals and conferences" (<https://ctan.org/pkg/ieeetran>); elsarticle is a "Class for articles for submission to Elsevier journals" (<https://ctan.org/pkg/elsarticle>).
3. IEEE, "Preparation of Articles for IEEE TRANSACTIONS and JOURNALS": "This document is a template for Microsoft Word. If you would prefer to use LaTeX, download IEEE's LaTeX style and sample files from [the template selector]." (a society's copy of the template: <https://sscs.ieee.org/images/files/Transactions-template-and-instructions-on-how-to-create-your-article-formatted_4.pdf>); IEEE Author Center: "Use IEEE article templates in Word or LaTeX to easily format your article for publication." (<https://journals.ieeeauthorcenter.ieee.org/create-your-ieee-journal-article/authoring-tools-and-templates/>).
4. Typst: "Four file formats are currently supported: PDF, PNG, SVG, and HTML." (<https://typst.app/docs/web-app/export-and-preview/>); "HTML export is still experimental: some features may be unsupported and some templates may not render properly." (same page); "The feature is still very incomplete and only available for experimentation behind a feature flag." (<https://typst.app/docs/reference/html/>).
5. pandoc's manual lists `latex` among the input formats and `docx` and `pptx` among the output formats; for `docx` TeX maths "will be rendered using OMML math markup". <https://pandoc.org/MANUAL.html>
6. CTAN: tex4ht is "A converter from TeX and LaTeX to SGML-based formats such as (X)HTML, MathML, OpenDocument, and Docbook". <https://ctan.org/pkg/tex4ht>
7. Microsoft: a Word document exported as a PDF "is a convenient way create a shareable copy of your document" (<https://support.microsoft.com/en-us/office/export-word-document-as-pdf-4e89b30d-9d7d-4866-af77-3af5536b974c>). Not checked, so not claimed: Word's HTML export (Microsoft's help article on it is retired).
8. Typst Universe: Touying lists "Rich animations" built on `#pause` and `#meanwhile`, with CeTZ and fletcher support (<https://typst.app/universe/package/touying>); fletcher's `fletcher.hide()` is "useful for incremental diagrams in slides" (<https://typst.app/universe/package/fletcher>).
9. CTAN: animate provides "portable, JavaScript driven PDF and SVG animations" (<https://ctan.org/pkg/animate>); beamer supports "transparency effects, varying slide transitions and animations" (<https://ctan.org/pkg/beamer>).
10. Microsoft: "You can animate the text, pictures, shapes, tables, SmartArt graphics, and other objects in your PowerPoint presentation." (<https://support.microsoft.com/en-us/office/animate-text-or-objects-305a1c94-83b1-4778-8df5-fcf7a9b7b7c6>); "Create a SmartArt graphic to quickly and easily make a visual representation of your information." (<https://support.microsoft.com/en-us/office/graphics-visuals/create-a-smartart-graphic-from-scratch>); "With PowerPoint you can save a presentation as an animated GIF which can be shared via social or other digital channels." (<https://support.microsoft.com/en-us/office/make-an-animated-gif-from-a-slide-show-a598753e-92de-4f1b-8393-714db4d334b4>).
11. Typst Universe: cetz-plot "is a library that adds plots and charts to CeTZ" (<https://typst.app/universe/package/cetz-plot>); Lilaq is "Scientific data visualization" (<https://typst.app/universe/package/lilaq>).
12. CTAN: "PGFPlots draws high-quality function plots in normal or logarithmic scaling with a user-friendly interface directly in TeX." <https://ctan.org/pkg/pgfplots>
13. Microsoft: "Select Insert > Chart." "In the spreadsheet that opens, replace the default data with your own." <https://support.microsoft.com/en-us/word/add-a-chart-to-your-document-in-word>
14. Microsoft: Word supports "UnicodeMath and LaTeX" linear formats, with "most of the common LaTeX mathematical keywords"; `\begin{}`, `\end{}` and `\eqarray` are not supported. <https://support.microsoft.com/word/linear-format-equations-using-unicodemath-and-latex-in-word>
15. Typst: a bibliography is made "with a path to a bibliography file in either one of two formats": a Hayagriva `.yaml`/`.yml` file or a BibLaTeX `.bib` file. <https://typst.app/docs/reference/model/bibliography/>
16. CTAN: biblatex is "Sophisticated Bibliographies in LaTeX". <https://ctan.org/pkg/biblatex>
17. Microsoft: "Choose Add New Source and fill out the information about your source."; the page does not mention BibTeX or importing a bibliography file. <https://support.microsoft.com/en-us/office/create-a-bibliography-citations-and-references-17686589-4824-4940-9c69-342c289fa2a5>
18. Typst: pre-built binaries of each release (<https://github.com/typst/typst>) and the web app (<https://typst.app/docs/>).
19. TUG: "By default, everything is installed (7+GB)." <https://www.tug.org/texlive/quickinstall.html>
20. Microsoft: "Microsoft 365 is a subscription service"; Office 2024 "is sold as a one-time purchase". <https://support.microsoft.com/office/what-s-the-difference-between-microsoft-365-and-office-2024-ed447ebf-6060-46f9-9e90-a239bd27eb96>
21. Overleaf: "Some large or complex documents may take a longer time to compile than the timeout limit on Overleaf's free plan". <https://docs.overleaf.com/troubleshooting-and-support/fixing-and-preventing-compile-timeouts>
22. TeX FAQ: the error "means what it says — your document contains a (potentially) clashing pair of options." <https://texfaq.org/FAQ-optionclash>
23. hyperref manual: "Make sure it comes last of your loaded packages, to give it a fighting chance of not being over-written". <https://mirrors.ctan.org/macros/latex/contrib/hyperref/doc/hyperref-doc.pdf>
24. Typst, *Guide for LaTeX users*: "Although Typst can be a LaTeX replacement for many today, there are still features that Typst does not (yet) support", the first of them a "Well-established plotting ecosystem". <https://typst.app/docs/guides/for-latex-users/>

Not checked, so not claimed: Word's HTML export; MiKTeX's size; the number of templates on either side; whether LaTeX or Word has an official Python API; LaTeX's compile speed or learning curve (no maker's page found that says either).
