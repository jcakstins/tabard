//! `tabard._native._core`: gives the Rust core to Python. Generic: it holds no logic of the core, only the mapping of
//! its calls, values and errors. A refusal of the core is raised as the package's matching `tabard.errors` class,
//! imported when the first one is raised: importing the extension imports nothing of the package.

mod error;

use std::collections::HashMap;
use std::path::PathBuf;

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyTuple};
use tabard::Attr;

/// tabard's Rust core.
#[pymodule]
mod _core {
    #[pymodule_export]
    use super::{
        Document, bibliography_keys, check_math, citation_styles, cite, equations, font_characters, font_info, gif,
        ink, inline_maths, installed, mathml, measure, parse_markdown, picture, preview, svg_texts, typeset, uncovered,
        web_font,
    };
}

/// Each page of the PDF `pdf` as a PNG at `ppi` pixels per inch.
#[pyfunction]
pub(crate) fn preview(py: Python<'_>, pdf: &[u8], ppi: f64) -> PyResult<Vec<Vec<u8>>> {
    tabard::preview(pdf, ppi).map_err(|error| error::raised(py, &error))
}

/// One compiled document: its pages, Typst's warnings, and its exports.
#[pyclass(frozen, module = "tabard._native._core")]
pub(crate) struct Document(tabard::Typeset);

#[pymethods]
impl Document {
    /// The number of pages.
    #[getter]
    fn pages(&self) -> usize {
        self.0.pages()
    }

    /// Every warning Typst gave, as `path:line:column: message`.
    #[getter]
    fn warnings(&self) -> Vec<String> {
        self.0.warnings().to_vec()
    }

    /// The document as a tagged PDF, without a creation date.
    fn pdf(&self, py: Python<'_>) -> PyResult<Vec<u8>> {
        self.0.pdf().map_err(|error| error::raised(py, &error))
    }

    /// Each page as a PNG image at `ppi` pixels per inch.
    fn png(&self, py: Python<'_>, ppi: f64) -> PyResult<Vec<Vec<u8>>> {
        self.0.png(ppi).map_err(|error| error::raised(py, &error))
    }

    /// Each page as an SVG document.
    fn svg(&self) -> Vec<String> {
        self.0.svg()
    }

    /// The value of the Typst code `expression` against the laid-out document, as JSON text.
    fn query(&self, py: Python<'_>, expression: &str) -> PyResult<String> {
        self.0.query(expression).map_err(|error| error::raised(py, &error))
    }
}

/// Compiles the Typst file `entry` of `files` (virtual path: content) with the fonts in the files `fonts` only.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn typeset(
    py: Python<'_>,
    entry: &str,
    files: HashMap<String, Vec<u8>>,
    fonts: Vec<PathBuf>,
) -> PyResult<Document> {
    tabard::typeset(entry, files, &fonts)
        .map(Document)
        .map_err(|error| error::raised(py, &error))
}

/// The (width, height) in points of each (text, family, size in points, weight), as Typst shapes it with `fonts`.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn measure(
    py: Python<'_>,
    texts: Vec<(String, String, f64, u16)>,
    fonts: Vec<PathBuf>,
) -> PyResult<Vec<(f64, f64)>> {
    tabard::measure(&texts, &fonts).map_err(|error| error::raised(py, &error))
}

/// The characters of each of `texts` that none of the fonts at `fonts` draws, each once.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn uncovered(py: Python<'_>, texts: Vec<String>, fonts: Vec<PathBuf>) -> PyResult<Vec<String>> {
    tabard::uncovered(&texts, &fonts).map_err(|error| error::raised(py, &error))
}

/// The face at `path` cut down to the glyphs `text` needs, as WOFF2.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn web_font(py: Python<'_>, path: PathBuf, text: &str) -> PyResult<Vec<u8>> {
    tabard::web_font(&path, text).map_err(|error| error::raised(py, &error))
}

/// The characters the font `data` (OpenType or WOFF2) maps to a glyph.
#[pyfunction]
pub(crate) fn font_characters(py: Python<'_>, data: &[u8]) -> PyResult<String> {
    tabard::font_characters(data).map_err(|error| error::raised(py, &error))
}

/// The installed font files holding a face of `family`: in `folders` when it names any, else the system's.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn installed(family: &str, folders: Vec<PathBuf>) -> Vec<PathBuf> {
    tabard::installed(family, &folders)
}

/// A font file's facts as Python gets them: (family, weights, default weight, italic, axes, legacy family, bold).
type FontFacts = (
    String,
    Vec<u16>,
    u16,
    bool,
    Vec<String>,
    String,
    bool,
    i16,
    i16,
    u16,
    bool,
);

/// The family, weights, default weight, italic flag, variation axes, legacy family and bold flag of the font file at
/// `path`.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn font_info(py: Python<'_>, path: PathBuf) -> PyResult<FontFacts> {
    let info = tabard::font_info(&path).map_err(|error| error::raised(py, &error))?;
    Ok((
        info.family,
        info.weights,
        info.default_weight,
        info.italic,
        info.axes,
        info.legacy_family,
        info.bold,
        info.ascender,
        info.descender,
        info.units_per_em,
        info.math,
    ))
}

/// `svg` with its text outlined in the fonts in the files `fonts` only, and drawn as a PNG at `ppi`: (svg, png).
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn picture(py: Python<'_>, svg: &str, fonts: Vec<PathBuf>, ppi: f64) -> PyResult<(String, Vec<u8>)> {
    let drawn = tabard::picture(svg, &fonts, ppi).map_err(|error| error::raised(py, &error))?;
    Ok((drawn.svg, drawn.png))
}

/// Where the ink of `svg` is, as shares of its width and height: `[left, top, right, bottom]`.
#[pyfunction]
pub(crate) fn ink(py: Python<'_>, svg: &str) -> PyResult<[f64; 4]> {
    tabard::ink(svg).map_err(|error| error::raised(py, &error))
}

/// A text of an SVG as Python gets it: `(characters, spans, left, right)`, each span `(families, size)`.
type SvgText = (String, Vec<(Vec<String>, f64)>, f64, f64);

/// The width of `svg` and each text it draws as `(characters, [(families, size)], left, right)`, laid out in `fonts`
/// only.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn svg_texts(py: Python<'_>, svg: &str, fonts: Vec<PathBuf>) -> PyResult<(f64, Vec<SvgText>)> {
    let found = tabard::svg_texts(svg, &fonts).map_err(|error| error::raised(py, &error))?;
    let texts = found
        .texts
        .into_iter()
        .map(|text| {
            let spans = text.spans.into_iter().map(|span| (span.families, span.size)).collect();
            (text.text, spans, text.left, text.right)
        })
        .collect();
    Ok((found.width, texts))
}

/// The SVG documents `frames` drawn at `ppi` with the fonts in the files `fonts` only, each held `delays_ms` (one a
/// frame), as an animated GIF that loops.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn gif(
    py: Python<'_>,
    frames: Vec<String>,
    delays_ms: Vec<u32>,
    fonts: Vec<PathBuf>,
    ppi: f64,
) -> PyResult<Vec<u8>> {
    tabard::gif(&frames, &delays_ms, &fonts, ppi).map_err(|error| error::raised(py, &error))
}

/// The blocks of the Markdown `text`, each a `(kind, text, attrs, children)` tuple.
#[pyfunction]
pub(crate) fn parse_markdown<'py>(py: Python<'py>, text: &str) -> PyResult<Vec<Bound<'py, PyTuple>>> {
    let nodes = tabard::parse_markdown(text).map_err(|error| error::raised(py, &error))?;
    nodes.into_iter().map(|node| tuple(py, node)).collect()
}

/// `node` as a `(kind, text, attrs, children)` tuple.
fn tuple(py: Python<'_>, node: tabard::Node) -> PyResult<Bound<'_, PyTuple>> {
    let attrs = PyDict::new(py);
    for (name, value) in node.attrs {
        match value {
            Attr::Text(text) => attrs.set_item(name, text)?,
            Attr::Int(number) => attrs.set_item(name, number)?,
            Attr::Bool(flag) => attrs.set_item(name, flag)?,
        }
    }
    let children = node
        .children
        .into_iter()
        .map(|child| tuple(py, child))
        .collect::<PyResult<Vec<_>>>()?;
    (node.kind, node.text, attrs, children).into_pyobject(py)
}

/// The parts of the line of text `text`, each `(maths, text)`: its inline maths and the text between, as written.
#[pyfunction]
pub(crate) fn inline_maths(py: Python<'_>, text: &str) -> PyResult<Vec<(bool, String)>> {
    tabard::inline_maths(text).map_err(|error| error::raised(py, &error))
}

/// Raises `MathError` unless `source` is an equation in Typst math syntax.
#[pyfunction]
pub(crate) fn check_math(py: Python<'_>, source: &str) -> PyResult<()> {
    tabard::check_math(source).map_err(|error| error::raised(py, &error))
}

/// Each `(source, display)` equation drawn as an SVG, in `font` at `size` points, in the colour `ink`.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn equations(
    py: Python<'_>,
    items: Vec<(String, bool)>,
    font: &str,
    size: f64,
    ink: &str,
    pad: (f64, f64),
    fonts: Vec<PathBuf>,
) -> PyResult<Vec<String>> {
    tabard::equations(&items, font, size, ink, pad, &fonts).map_err(|error| error::raised(py, &error))
}

/// Each `(source, display)` equation as `MathML`: `(style sheet, [one `<math>` element each])`.
#[pyfunction]
#[expect(
    clippy::needless_pass_by_value,
    reason = "PyO3 hands over the converted arguments by value"
)]
pub(crate) fn mathml(
    py: Python<'_>,
    items: Vec<(String, bool)>,
    fonts: Vec<PathBuf>,
) -> PyResult<(String, Vec<Option<String>>)> {
    let marked = tabard::mathml(&items, &fonts).map_err(|error| error::raised(py, &error))?;
    Ok((marked.style, marked.equations))
}

/// The names of the bundled citation styles.
#[pyfunction]
pub(crate) fn citation_styles() -> Vec<String> {
    tabard::citation_styles()
}

/// The keys of the entries of the BibLaTeX text `bibliography`.
#[pyfunction]
pub(crate) fn bibliography_keys(py: Python<'_>, bibliography: &str) -> PyResult<Vec<String>> {
    tabard::bibliography_keys(bibliography).map_err(|error| error::raised(py, &error))
}

/// A piece of citation text as Python gets it: `(text, strong, emphasis, small caps, script, link)`, the script one of
/// `""`, `"super"` and `"sub"`.
type PieceFacts = (String, bool, bool, bool, &'static str, Option<String>);

/// Citations and bibliography as Python gets them: each citation's pieces, and each reference's `(key, label, body)`.
type CitedFacts = (Vec<Vec<PieceFacts>>, Vec<(String, Vec<PieceFacts>, Vec<PieceFacts>)>);

fn piece_facts(pieces: Vec<tabard::Piece>) -> Vec<PieceFacts> {
    pieces
        .into_iter()
        .map(|piece| {
            let script = match piece.script {
                tabard::Script::Normal => "",
                tabard::Script::Super => "super",
                tabard::Script::Sub => "sub",
            };
            (
                piece.text,
                piece.strong,
                piece.emphasis,
                piece.small_caps,
                script,
                piece.link,
            )
        })
        .collect()
}

/// Formats `citations` (groups of `(key, locator)`) and the bibliography of what they cite, over the BibLaTeX text
/// `bibliography`, in the CSL style `style`: a bundled name, or the XML of a `.csl` file when `xml` is true; `numbers`
/// is `style`, `superscript` or `brackets` (`tabard::NumberForm`).
#[pyfunction]
pub(crate) fn cite(
    py: Python<'_>,
    bibliography: &str,
    style: &str,
    xml: bool,
    numbers: &str,
    citations: Vec<Vec<(String, Option<String>)>>,
) -> PyResult<CitedFacts> {
    let groups: Vec<Vec<tabard::Cite>> = citations
        .into_iter()
        .map(|group| {
            group
                .into_iter()
                .map(|(key, locator)| tabard::Cite { key, locator })
                .collect()
        })
        .collect();
    let style = if xml {
        tabard::Csl::Xml(style)
    } else {
        tabard::Csl::Named(style)
    };
    let numbers = match numbers {
        "style" => tabard::NumberForm::Style,
        "superscript" => tabard::NumberForm::Superscript,
        "brackets" => tabard::NumberForm::Brackets,
        other => {
            let message = format!("{other:?} is not a number form: style, superscript or brackets");
            return Err(error::raised(py, &tabard::Error::Citation(message)));
        }
    };
    let cited = tabard::cite(bibliography, style, numbers, &groups).map_err(|error| error::raised(py, &error))?;
    Ok((
        cited.citations.into_iter().map(piece_facts).collect(),
        cited
            .references
            .into_iter()
            .map(|reference| (reference.key, piece_facts(reference.label), piece_facts(reference.body)))
            .collect(),
    ))
}
