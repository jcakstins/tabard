//! Typesetting: Typst compiled in memory, from the files and fonts given and nothing else.
//!
//! The world a document compiles in has no file system, no packages, no system or built-in fonts and no clock
//! (`datetime.today()` fails), so the same input gives the same bytes.

use std::collections::HashMap;
use std::path::PathBuf;

use typst::comemo::Track;
use typst::diag::{FileError, FileResult, PackageError, SourceDiagnostic, Warned};
use typst::engine::Sink;
use typst::foundations::{Bytes, Context, Datetime, Duration, Scope, StyleChain};
use typst::introspection::Introspector;
use typst::routines::SpanMode;
use typst::syntax::{FileId, RootedPath, Source, Span, SyntaxMode, VirtualPath, VirtualRoot};
use typst::text::{Font, FontBook};
use typst::utils::LazyHash;
use typst::{Feature, Library, LibraryExt, World, WorldExt};
use typst_layout::PagedDocument;
use typst_svg::SvgOptions;

use crate::{Error, fonts};

/// The highest resolution [`Typeset::png`] renders. An A4 page at 1200 ppi is about 140 million pixels (560 MB);
/// much more and a page's pixel buffer outgrows what the renderer can allocate.
pub const MAX_PPI: f64 = 1200.0;

/// How many compilations Typst's process-wide memo cache keeps an unused entry for (as `typst watch` does): later
/// compilations of similar documents reuse the work, and memory stays bounded in a long-running process.
const CACHE_AGE: usize = 10;

/// The document [`measure`] compiles: it reads the texts as JSON data, never as code, and measures each on one line
/// in infinite space with Typst's own shaping (the default text box: cap height to baseline).
const MEASURE: &str = r#"#let texts = json("texts.json")
#context [#metadata(texts.map(((body, family, size, weight)) => {
  let shape = measure(text(font: family, size: size * 1pt, weight: weight, body))
  (shape.width.pt(), shape.height.pt())
})) <sizes>]
"#;

/// One compiled document: its pages, ready to export, and every warning Typst gave.
pub struct Typeset {
    document: PagedDocument,
    world: Memory,
    warnings: Vec<String>,
}

/// Compiles the Typst file `entry`, one of `files` (virtual path, content), with the fonts in the files at `fonts`
/// only.
///
/// Promises: a file outside `files` (a package, a path on disk) is not found; a family not among `fonts` falls back
/// to one of them, never to a system or built-in font; the same input gives the same document.
///
/// # Errors
///
/// [`Error::Typeset`] with every diagnostic (`path:line:column: message` and its hints) when the document does not
/// compile or a path in `files` is not a valid virtual path; [`Error::Font`] naming a font file that cannot be read.
pub fn typeset(
    entry: &str,
    files: impl IntoIterator<Item = (String, Vec<u8>)>,
    fonts: &[PathBuf],
) -> Result<Typeset, Error> {
    let world = Memory::new(entry, files, fonts, Library::default())?;
    let Warned { output, warnings } = typst::compile::<PagedDocument>(&world);
    typst::comemo::evict(CACHE_AGE);
    let document = output.map_err(|errors| Error::Typeset(describe_all(&world, &errors)))?;
    let warnings = warnings.iter().map(|warning| describe(&world, warning)).collect();
    Ok(Typeset {
        document,
        world,
        warnings,
    })
}

/// The width and height in points of each `(text, family, size in points, weight)`, on one line, as Typst shapes it
/// with the fonts in the files at `fonts` (kerning, ligatures and all). Typst takes a weight outside 100 to 900 as
/// the nearer end.
///
/// # Errors
///
/// [`Error::Typeset`] when a size is not a number above 0, or Typst warns (a family not among the fonts);
/// [`Error::Font`] naming a font file that cannot be read.
pub fn measure(texts: &[(String, String, f64, u16)], fonts: &[PathBuf]) -> Result<Vec<(f64, f64)>, Error> {
    if let Some((text, _, size, _)) = texts.iter().find(|(_, _, size, _)| !(*size > 0.0 && size.is_finite())) {
        return Err(Error::Typeset(format!(
            "the size of {text:?} must be a number of points above 0, not {size}"
        )));
    }
    let data = serde_json::to_vec(texts).map_err(|error| Error::Typeset(error.to_string()))?;
    let files = [
        ("measure.typ".to_owned(), MEASURE.as_bytes().to_vec()),
        ("texts.json".to_owned(), data),
    ];
    let document = typeset("measure.typ", files, fonts)?;
    if !document.warnings.is_empty() {
        return Err(Error::Typeset(document.warnings.join("\n")));
    }
    let sizes = document.query("query(<sizes>).first().value")?;
    serde_json::from_str(&sizes).map_err(|error| Error::Typeset(error.to_string()))
}

impl Typeset {
    /// The value of the Typst code `expression`, evaluated against the laid-out document, as JSON: so
    /// `query(<mark>).map(m => m.location().page())` reads where labelled elements landed, and
    /// `query(<need>).first().value` what the document measured into a labelled `metadata` in `context`.
    ///
    /// # Errors
    ///
    /// [`Error::Typeset`] naming the expression when it does not evaluate, warns, or has no JSON form.
    pub fn query(&self, expression: &str) -> Result<String, Error> {
        let failed = |message: String| Error::Typeset(format!("query {expression}: {message}"));
        let world: &dyn World = &self.world;
        let introspector: &dyn Introspector = self.document.introspector().as_ref();
        let library = world.library();
        let mut sink = Sink::new();
        let value = typst_eval::eval_string(
            world.track(),
            library,
            sink.track_mut(),
            introspector.track(),
            Context::new(None, Some(StyleChain::new(&library.styles))).track(),
            expression,
            SpanMode::Uniform(Span::detached()),
            SyntaxMode::Code,
            Scope::default(),
        )
        .map_err(|errors| failed(describe_all(world, &errors)))?;
        let warnings = sink.warnings();
        if !warnings.is_empty() {
            return Err(failed(describe_all(world, &warnings)));
        }
        serde_json::to_string(&value).map_err(|error| failed(error.to_string()))
    }

    /// The number of pages.
    #[must_use]
    pub fn pages(&self) -> usize {
        self.document.pages().len()
    }

    /// Every warning Typst gave, as `path:line:column: message` with its hints; none for a clean document.
    #[must_use]
    pub fn warnings(&self) -> &[String] {
        &self.warnings
    }

    /// The document as a PDF: tagged, with no creation date, so the same document gives the same bytes.
    ///
    /// # Errors
    ///
    /// [`Error::Typeset`] with Typst's diagnostics when the export fails.
    pub fn pdf(&self) -> Result<Vec<u8>, Error> {
        typst_pdf::pdf(&self.document, &typst_pdf::PdfOptions::default())
            .map_err(|errors| Error::Typeset(describe_all(&self.world, &errors)))
    }

    /// Each page as a PNG image at `ppi` pixels per inch: the pages of [`Typeset::pdf`] drawn as [`crate::preview`]
    /// draws any PDF, so a PNG shows what the PDF shows.
    ///
    /// # Errors
    ///
    /// [`Error::Typeset`] when `ppi` is not a number above 0 and at most [`MAX_PPI`]; [`Error::Pdf`] when a page cannot
    /// be drawn or encoded.
    pub fn png(&self, ppi: f64) -> Result<Vec<Vec<u8>>, Error> {
        if !(ppi > 0.0 && ppi <= MAX_PPI) {
            return Err(Error::Typeset(format!(
                "ppi must be above 0 and at most {MAX_PPI}, not {ppi}"
            )));
        }
        crate::preview(&self.pdf()?, ppi)
    }

    /// Each page as an SVG document.
    #[must_use]
    pub fn svg(&self) -> Vec<String> {
        self.document
            .pages()
            .iter()
            .map(|page| typst_svg::svg(page, &SvgOptions::default()))
            .collect()
    }
}

/// The HTML of the Typst file `entry`, compiled as [`typeset`] compiles, for the HTML target (Typst's, with its `MathML` for
/// equations): the same files and fonts, nothing else; with what the compiler warned of.
///
/// # Errors
///
/// [`Error::Typeset`] with every diagnostic when the document does not compile or export.
pub(crate) fn html(
    entry: &str,
    files: impl IntoIterator<Item = (String, Vec<u8>)>,
    fonts: &[PathBuf],
) -> Result<(String, Vec<String>), Error> {
    let library = Library::builder()
        .with_features([Feature::Html].into_iter().collect())
        .build();
    let world = Memory::new(entry, files, fonts, library)?;
    let Warned { output, warnings } = typst::compile::<typst_html::HtmlDocument>(&world);
    typst::comemo::evict(CACHE_AGE);
    let document = output.map_err(|errors| Error::Typeset(describe_all(&world, &errors)))?;
    let html = typst_html::html(&document, &typst_html::HtmlOptions { pretty: false })
        .map_err(|errors| Error::Typeset(describe_all(&world, &errors)))?;
    Ok((
        html,
        warnings.iter().map(|warning| warning.message.to_string()).collect(),
    ))
}

/// The world a document compiles in: the given files and fonts, nothing else.
struct Memory {
    library: LazyHash<Library>,
    book: LazyHash<FontBook>,
    fonts: Vec<Font>,
    files: HashMap<FileId, Bytes>,
    main: FileId,
}

impl Memory {
    /// The world of the files `files` (entry `entry`) and the fonts in the files at `fonts`, with `library`.
    fn new(
        entry: &str,
        files: impl IntoIterator<Item = (String, Vec<u8>)>,
        fonts: &[PathBuf],
        library: Library,
    ) -> Result<Self, Error> {
        let fonts = fonts::load(fonts)?;
        let files = files
            .into_iter()
            .map(|(path, data)| Ok((file_id(&path)?, Bytes::new(data))))
            .collect::<Result<_, Error>>()?;
        Ok(Self {
            library: LazyHash::new(library),
            book: LazyHash::new(FontBook::from_infos(fonts.iter().map(fonts::book_info))),
            fonts,
            files,
            main: file_id(entry)?,
        })
    }
}

impl World for Memory {
    fn library(&self) -> &LazyHash<Library> {
        &self.library
    }

    fn book(&self) -> &LazyHash<FontBook> {
        &self.book
    }

    fn main(&self) -> FileId {
        self.main
    }

    fn source(&self, id: FileId) -> FileResult<Source> {
        let data = self.file(id)?;
        let text = std::str::from_utf8(&data).map_err(|_| FileError::InvalidUtf8)?;
        Ok(Source::new(id, text.to_owned()))
    }

    fn file(&self, id: FileId) -> FileResult<Bytes> {
        if let VirtualRoot::Package(package) = id.root() {
            return Err(FileError::Package(PackageError::NotFound(package.clone())));
        }
        self.files
            .get(&id)
            .cloned()
            .ok_or_else(|| FileError::NotFound(id.vpath().get_without_slash().into()))
    }

    fn font(&self, index: usize) -> Option<Font> {
        self.fonts.get(index).cloned()
    }

    fn today(&self, _offset: Option<Duration>) -> Option<Datetime> {
        None
    }
}

/// The id of the file at virtual `path` in the project.
fn file_id(path: &str) -> Result<FileId, Error> {
    let vpath = VirtualPath::new(path).map_err(|error| Error::Typeset(format!("{path}: {error}")))?;
    Ok(RootedPath::new(VirtualRoot::Project, vpath).intern())
}

/// Every diagnostic of `diagnostics`, one per line.
fn describe_all(world: &dyn World, diagnostics: &[SourceDiagnostic]) -> String {
    diagnostics
        .iter()
        .map(|diagnostic| describe(world, diagnostic))
        .collect::<Vec<_>>()
        .join("\n")
}

/// `path:line:column: message` (as much of the place as is known), then each hint on a line of its own.
fn describe(world: &dyn World, diagnostic: &SourceDiagnostic) -> String {
    let place = diagnostic.span.id().map_or_else(String::new, |id| {
        let path = id.vpath().get_without_slash();
        let line_column = world
            .range(diagnostic.span)
            .and_then(|range| world.source(id).ok()?.lines().byte_to_line_column(range.start));
        match line_column {
            Some((line, column)) => format!("{path}:{}:{}: ", line + 1, column + 1),
            None => format!("{path}: "),
        }
    });
    let mut text = format!("{place}{}", diagnostic.message);
    for hint in &diagnostic.hints {
        text.push_str("\n  hint: ");
        text.push_str(&hint.v);
    }
    text
}
