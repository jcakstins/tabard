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
        Document, font_characters, font_info, gif, installed, measure, parse_markdown, picture, preview, typeset,
        uncovered, web_font,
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
type FontFacts = (String, Vec<u16>, u16, bool, Vec<String>, String, bool, i16, i16, u16);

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
