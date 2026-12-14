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
    /// A bibliography or a citation style is not valid, too large, or has no such key, or a citation names a key it has
    /// not: the message names it.
    Citation(String),
    /// A dependency failed in a way that is no fault of the input (it panicked): the message names the stage.
    Internal(String),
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
            | Self::Math(message)
            | Self::Citation(message)
            | Self::Internal(message) => formatter.write_str(message),
        }
    }
}

impl std::error::Error for Error {}

/// Runs `work`, the stage `stage` of a call, and turns a panic inside it (a dependency's bug on input it did not expect)
/// into [`Error::Internal`] naming the stage, so no panic reaches the caller. A stack overflow is not a panic: the
/// callers cap the size and nesting of what they parse.
pub(crate) fn guarded<T>(stage: &str, work: impl FnOnce() -> Result<T, Error>) -> Result<T, Error> {
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(work)).unwrap_or_else(|panic| {
        let reason = panic
            .downcast_ref::<&str>()
            .map(|reason| (*reason).to_owned())
            .or_else(|| panic.downcast_ref::<String>().cloned())
            .unwrap_or_default();
        Err(Error::Internal(format!("{stage} failed unexpectedly: {reason}")))
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    // no public route makes a dependency panic: this is the one place the conversion is checked
    #[test]
    #[expect(clippy::panic, reason = "the panic is what is converted")]
    fn a_panic_becomes_an_internal_error_naming_the_stage_and_other_results_pass() {
        let panicked: Result<(), Error> = guarded("the parser", || panic!("boom"));
        assert!(
            matches!(&panicked, Err(Error::Internal(message)) if message.contains("the parser") && message.contains("boom"))
        );
        assert_eq!(guarded("a stage", || Ok(1)), Ok(1));
        assert_eq!(
            guarded::<()>("a stage", || Err(Error::Math("x".to_owned()))),
            Err(Error::Math("x".to_owned()))
        );
    }
}
