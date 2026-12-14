//! The core's errors raised as the package's exceptions of `tabard.errors`.

use pyo3::prelude::*;
use pyo3::sync::PyOnceLock;
use pyo3::types::PyType;

use tabard::Error;

/// Each class of `tabard.errors` a core error maps to, imported when the first one is raised and kept.
static TYPESET_ERROR: PyOnceLock<Py<PyType>> = PyOnceLock::new();
static FONT_ERROR: PyOnceLock<Py<PyType>> = PyOnceLock::new();
static MARKDOWN_ERROR: PyOnceLock<Py<PyType>> = PyOnceLock::new();
static MATH_ERROR: PyOnceLock<Py<PyType>> = PyOnceLock::new();
static CITATION_ERROR: PyOnceLock<Py<PyType>> = PyOnceLock::new();
static INTERNAL_ERROR: PyOnceLock<Py<PyType>> = PyOnceLock::new();
static INVALID_ERROR: PyOnceLock<Py<PyType>> = PyOnceLock::new();

/// The Python exception for `error`: its class in `tabard.errors`, with the core's message.
pub(crate) fn raised(py: Python<'_>, error: &Error) -> PyErr {
    let (class, name) = match error {
        Error::Typeset(_) => (&TYPESET_ERROR, "TypesetError"),
        Error::Font(_) => (&FONT_ERROR, "FontError"),
        Error::Markdown(_) => (&MARKDOWN_ERROR, "MarkdownError"),
        Error::Math(_) => (&MATH_ERROR, "MathError"),
        Error::Citation(_) => (&CITATION_ERROR, "CitationError"),
        Error::Internal(_) => (&INTERNAL_ERROR, "InternalError"),
        Error::Svg(_) | Error::Pdf(_) | Error::Gif(_) => (&INVALID_ERROR, "InvalidError"),
    };
    match class.import(py, "tabard.errors", name) {
        Ok(class) => PyErr::from_type(class.clone(), error.to_string()),
        // the package's errors module cannot be imported: that failure is the error to see
        Err(failure) => failure,
    }
}
