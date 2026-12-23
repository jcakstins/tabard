# tabard, Typst, LaTeX and Word

Typst does the typesetting; tabard adds brand, charts, diagrams, checks, Office and HTML. Every tabard cell links to a
script that runs ([`examples/showcase/`](../examples/showcase)); every other cell is checked against the maker's own
documentation, below, on 2026-12-23. A cell says what the source supports and no more. Tools change: check the source
before you rely on a cell.

| | tabard | Typst | LaTeX | Word |
|---|---|---|---|---|
| **Maths** | Typst's syntax, numbered `@eq:` references ([paper](../examples/showcase/research-paper.py)) | its own maths syntax [1] | amsmath, the standard maths package [2] | equation editor; UnicodeMath and partial LaTeX input [3] |
| **Brand in one file** | a `tabard.toml` for every output ([office](../examples/showcase/office.py)) | templates are functions you wrap the document in [4] | a document class (.cls) and packages (.sty) define layout and commands [5] | themes (fonts, colours) and .dotx templates as starting points [6] |
| **Charts** | Altair, Vega-Lite, matplotlib in the brand ([paper](../examples/showcase/research-paper.py)) | packages such as CeTZ-plot and Lilaq [7] | pgfplots [8] | insert charts (Insert > Chart) with editable data [9] |
| **Animated diagrams** | scenes, saved as a looping GIF or a page with a player ([diagram](../examples/showcase/animated-diagram.py)) | CeTZ, fletcher; stepped reveals through Touying slides [10] | the animate package; beamer overlays [11] | SmartArt graphics; PowerPoint animations [12] |
| **Word and PowerPoint** | .docx, .pptx and the templates .dotx, .potx ([office](../examples/showcase/office.py)) | PDF, PNG, SVG and HTML only [13] | pandoc converts to docx and pptx [14] | native |
| **HTML** | HTML pages, charts live, light and dark ([diagram](../examples/showcase/animated-diagram.py)) | experimental [13] | tex4ht converts to (X)HTML [15] | not checked |
| **Journal templates** | none: tabard reads Typst's maths and runs no journal class files | templates on Typst Universe [4] | arXiv's preferred format [16] | PLOS ONE accepts DOC, DOCX and RTF [17] |
| **Install** | `pip install`; a wheel in seconds, a source build compiles Rust ([install](../README.md#install)) | prebuilt binaries, or the web app [18] | TeX Live: a full install, 7+ GB [19] | a paid app: Microsoft 365 or Office 2024 [20] |

Two limits, said plainly. tabard does not read LaTeX maths syntax: equations are Typst's (`sigma_(e q)`, `mat(1, 2; 3, 4)`),
so a LaTeX formula is retyped. And it runs no journal class files: a paper for a journal that takes only its own class is
written in that class. An Office file from tabard keeps figures as pictures, not editable charts; Word lays the pages out
itself; fonts are named, not embedded ([Office output](guides/office.md)).

## Sources

1. Typst: "Typst has special syntax and library functions to typeset mathematical formulas." <https://typst.app/docs/reference/math/>
2. CTAN: amsmath is "the principal package in the AMS-LaTeX distribution." <https://ctan.org/pkg/amsmath>
3. Microsoft: Word supports "UnicodeMath and LaTeX" linear formats, with "most of the common LaTeX mathematical keywords"; `\begin{}`, `\end{}` and `\eqarray` are not supported. <https://support.microsoft.com/word/linear-format-equations-using-unicodemath-and-latex-in-word>
4. Typst: "In Typst, templates are functions in which you can wrap your whole document." "Templates on Typst Universe are designed to work with this style of function call." <https://typst.app/docs/tutorial/making-a-template/>
5. LaTeX Project, *LaTeX for class and package writers*: new commands go in "a document class or a package"; packages are `.sty` files. <https://www.latex-project.org/help/documentation/clsguide.pdf>
6. Microsoft: a theme gives a document "a look with coordinating theme colors and theme fonts"; "Templates are files that help you design interesting, compelling, and professional-looking documents." <https://support.microsoft.com/en-us/word/differences-between-templates-themes-and-word-styles>
7. Typst Universe: cetz-plot "is a library that adds plots and charts to CeTZ" (<https://typst.app/universe/package/cetz-plot>); Lilaq is "Scientific data visualization" (<https://typst.app/universe/package/lilaq>).
8. CTAN: "PGFPlots draws high-quality function plots in normal or logarithmic scaling with a user-friendly interface directly in TeX." <https://ctan.org/pkg/pgfplots>
9. Microsoft: "Select Insert > Chart." "In the spreadsheet that opens, replace the default data with your own." <https://support.microsoft.com/en-us/word/add-a-chart-to-your-document-in-word>
10. Typst Universe: Touying lists "Rich animations" built on `#pause` and `#meanwhile`, with CeTZ and fletcher support (<https://typst.app/universe/package/touying>); fletcher's `fletcher.hide()` is "useful for incremental diagrams in slides" (<https://typst.app/universe/package/fletcher>).
11. CTAN: animate provides "portable, JavaScript driven PDF and SVG animations" (<https://ctan.org/pkg/animate>); beamer supports "transparency effects, varying slide transitions and animations" (<https://ctan.org/pkg/beamer>).
12. Microsoft: "You can animate the text, pictures, shapes, tables, SmartArt graphics, and other objects in your PowerPoint presentation." (<https://support.microsoft.com/en-us/office/animate-text-or-objects-305a1c94-83b1-4778-8df5-fcf7a9b7b7c6>); "Create a SmartArt graphic to quickly and easily make a visual representation of your information." (<https://support.microsoft.com/en-us/office/graphics-visuals/create-a-smartart-graphic-from-scratch>).
13. Typst: "Four file formats are currently supported: PDF, PNG, SVG, and HTML." (<https://typst.app/docs/web-app/export-and-preview/>); "HTML export is still experimental: some features may be unsupported and some templates may not render properly." (same page); "The feature is still very incomplete and only available for experimentation behind a feature flag." (<https://typst.app/docs/reference/html/>).
14. pandoc's manual lists `latex` among the input formats and `docx` and `pptx` among the output formats. <https://pandoc.org/MANUAL.html>
15. CTAN: tex4ht is "A converter from TeX and LaTeX to SGML-based formats such as (X)HTML, MathML, OpenDocument, and Docbook". <https://ctan.org/pkg/tex4ht>
16. arXiv: "Currently, the best choice is TeX/LaTeX." This is arXiv's own preference, not every publisher's. <https://info.arxiv.org/help/submit/index.html>
17. PLOS ONE: "Manuscript files can be in the following formats: DOC, DOCX, or RTF." <https://journals.plos.org/plosone/s/submission-guidelines>
18. Typst: pre-built binaries of each release (<https://github.com/typst/typst>) and the web app (<https://typst.app/docs/>).
19. TUG: "By default, everything is installed (7+GB)." <https://www.tug.org/texlive/quickinstall.html>
20. Microsoft: "Microsoft 365 is a subscription service"; Office 2024 "is sold as a one-time purchase". <https://support.microsoft.com/office/what-s-the-difference-between-microsoft-365-and-office-2024-ed447ebf-6060-46f9-9e90-a239bd27eb96>

Not checked, so not claimed: Word's HTML export (Microsoft's help article on it is retired); MiKTeX's size; the number of
templates on either side.
