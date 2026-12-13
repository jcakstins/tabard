//! What the core refuses, as one error type the bindings map to the package's exceptions.

use std::fmt;

/// Why a call of the core was refused. The message says what and where; each variant is one class of
/// `tabard.errors`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Error {
    /// A document did not compile or export: Typst's diagnostics, one per line.
    Typeset(String),
    /// A font file could not be read, or is not a font: the message names the path.
    Font(String),
    /// Markdown text holds something that is not text (an image): the message names it.
    Markdown(String),
    /// An SVG document could not be read, or drawn at the size asked: the message says why.
    Svg(String),
    /// A PDF could not be read, or drawn at the size asked: the message says why.
    Pdf(String),
    /// Frames could not be made into a GIF (none, of different sizes, a delay too long): the message says why.
    Gif(String),
    /// An equation is not Typst math syntax, or holds something that is not maths (code, a name the math library does
    /// not define), or is too large: the message names it.
    Math(String),
}

impl fmt::Display for Error {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Typeset(message)
            | Self::Font(message)
            | Self::Markdown(message)
            | Self::Svg(message)
            | Self::Pdf(message)
            | Self::Gif(message)
            | Self::Math(message) => formatter.write_str(message),
        }
    }
}

impl std::error::Error for Error {}
