//! Citations and bibliographies: BibLaTeX (or BibTeX) entries formatted by a CSL style, as Typst formats them
//! (hayagriva), into pieces of text with their formatting that every writer draws.
//!
//! Nothing the bibliography holds is evaluated: the markup a style hands over (a title's maths) stays plain text.

use hayagriva::archive::{ArchivedStyle, locales};
use hayagriva::citationberg::taxonomy::Locator;
use hayagriva::citationberg::{FontStyle, FontVariant, FontWeight, IndependentStyle, LocaleCode, Style, VerticalAlign};
use hayagriva::{
    BibliographyDriver, BibliographyRequest, CitationItem, CitationRequest, ElemChild, ElemChildren, Library,
    LocatorPayload, SpecificLocator, io,
};

use crate::Error;
use crate::error::guarded;

/// The longest bibliography file or CSL style, in bytes: a library of a few thousand entries is a few hundred KB.
pub const MAX_CITATION_BYTES: usize = 4 * 1024 * 1024;

/// The language of the style's terms ("and", "pp.", "ed."): English.
const LOCALE: &str = "en-US";

/// Where a piece of text sits on its line.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Script {
    /// On the baseline.
    #[default]
    Normal,
    /// Raised and smaller.
    Super,
    /// Lowered and smaller.
    Sub,
}

/// A run of citation text and how it is set.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Piece {
    /// The text.
    pub text: String,
    /// In bold.
    pub strong: bool,
    /// In italics.
    pub emphasis: bool,
    /// In small capitals.
    pub small_caps: bool,
    /// Raised or lowered.
    pub script: Script,
    /// The URL it links to, if it is a link.
    pub link: Option<String>,
}

/// One entry of a rendered bibliography.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Reference {
    /// The entry's key in the bibliography file.
    pub key: String,
    /// What the style puts before the entry apart from it (`[1]`); empty for a style that has none.
    pub label: Vec<Piece>,
    /// The entry.
    pub body: Vec<Piece>,
}

/// A citation of one entry: its key and, if any, where in it (`p. 4`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Cite {
    /// The key in the bibliography file.
    pub key: String,
    /// Where in the work, printed as written.
    pub locator: Option<String>,
}

/// The citations and bibliography, formatted.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Cited {
    /// Each citation as it reads in the text, in the order they were given.
    pub citations: Vec<Vec<Piece>>,
    /// The cited entries, in the order the style sorts them (by citation order for numbered styles); none for a style
    /// without a bibliography.
    pub references: Vec<Reference>,
}

/// A CSL style: a bundled one by name, or the XML of a `.csl` file.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Csl<'a> {
    /// One of [`citation_styles`], such as `ieee`.
    Named(&'a str),
    /// The text of a `.csl` file, independent or dependent on a bundled style.
    Xml(&'a str),
}

/// The names of the bundled CSL styles, sorted.
#[must_use]
pub fn citation_styles() -> Vec<String> {
    let mut names: Vec<String> = ArchivedStyle::all()
        .iter()
        .flat_map(|style| style.names().iter().map(|name| (*name).to_owned()))
        .collect();
    names.sort();
    names
}

/// The keys of the entries in the BibLaTeX text `bibliography`, in file order.
///
/// # Errors
///
/// [`Error::Citation`] naming the problem when the text is larger than [`MAX_CITATION_BYTES`] or is not BibLaTeX
/// (with the line the parser gives); [`Error::Internal`] when the parser fails unexpectedly.
pub fn bibliography_keys(bibliography: &str) -> Result<Vec<String>, Error> {
    let library = library(bibliography)?;
    Ok(library.keys().map(str::to_owned).collect())
}

/// Formats `citations` (each a group cited together, such as `[@a; @b]`) and the bibliography of what they cite in the
/// style `style`, over the entries of `bibliography`.
///
/// # Errors
///
/// [`Error::Citation`] when a text is larger than [`MAX_CITATION_BYTES`], the bibliography is not BibLaTeX, the style is
/// not a bundled name or valid CSL, a dependent style's parent is not bundled, or a citation names a key the
/// bibliography does not have; [`Error::Internal`] when a dependency fails unexpectedly.
pub fn cite(bibliography: &str, style: Csl<'_>, citations: &[Vec<Cite>]) -> Result<Cited, Error> {
    let library = library(bibliography)?;
    let style = independent(style)?;
    guarded("formatting citations", || render(&library, &style, citations))
}

fn library(bibliography: &str) -> Result<Library, Error> {
    if bibliography.len() > MAX_CITATION_BYTES {
        return Err(Error::Citation(format!(
            "a bibliography of {} bytes: at most {MAX_CITATION_BYTES}",
            bibliography.len()
        )));
    }
    guarded("reading the bibliography", || {
        io::from_biblatex_str(bibliography).map_err(|errors| {
            let reasons: Vec<String> = errors.iter().map(ToString::to_string).collect();
            Error::Citation(format!("the bibliography is not BibLaTeX: {}", reasons.join("; ")))
        })
    })
}

/// The independent style `style` is: a dependent one is its parent (Elsevier's journals), which must be bundled.
fn independent(style: Csl<'_>) -> Result<IndependentStyle, Error> {
    match style {
        Csl::Named(name) => {
            let archived = ArchivedStyle::by_name(name)
                .ok_or_else(|| Error::Citation(format!("{name:?} is not a bundled citation style")))?;
            guarded("reading the style", || match archived.get() {
                Style::Independent(style) => Ok(style),
                Style::Dependent(_) => Err(Error::Citation(format!("{name:?} is a dependent style"))),
            })
        }
        Csl::Xml(xml) => {
            if xml.len() > MAX_CITATION_BYTES {
                return Err(Error::Citation(format!(
                    "a CSL style of {} bytes: at most {MAX_CITATION_BYTES}",
                    xml.len()
                )));
            }
            guarded("reading the style", || {
                let style = Style::from_xml(xml)
                    .map_err(|error| Error::Citation(format!("the CSL style is not valid: {error}")))?;
                match style {
                    Style::Independent(style) => Ok(style),
                    Style::Dependent(dependent) => {
                        let parent = &dependent.parent_link.href;
                        match ArchivedStyle::by_id(parent).map(ArchivedStyle::get) {
                            Some(Style::Independent(style)) => Ok(style),
                            _ => Err(Error::Citation(format!(
                                "the CSL style depends on {parent}, which is not bundled: use that style's own file"
                            ))),
                        }
                    }
                }
            })
        }
    }
}

fn render(library: &Library, style: &IndependentStyle, citations: &[Vec<Cite>]) -> Result<Cited, Error> {
    let locale_files = locales();
    let locale = || Some(LocaleCode(LOCALE.to_owned()));
    let mut driver = BibliographyDriver::new();
    for group in citations {
        let items = group
            .iter()
            .map(|cite| {
                let entry = library
                    .get(&cite.key)
                    .ok_or_else(|| Error::Citation(format!("no entry {:?} in the bibliography", cite.key)))?;
                let locator = cite
                    .locator
                    .as_deref()
                    .map(|text| SpecificLocator(Locator::Custom, LocatorPayload::Str(text)));
                Ok(CitationItem::with_locator(entry, locator))
            })
            .collect::<Result<Vec<_>, Error>>()?;
        driver.citation(CitationRequest::new(items, style, locale(), &locale_files, None));
    }
    let rendered = driver.finish(BibliographyRequest {
        style,
        locale: locale(),
        locale_files: &locale_files,
    });
    let citations = rendered
        .citations
        .iter()
        .map(|rendered| pieces(&rendered.citation, true))
        .collect();
    let references = rendered
        .bibliography
        .map(|bibliography| {
            bibliography
                .items
                .iter()
                .map(|item| Reference {
                    key: item.key.clone(),
                    label: item.first_field.iter().flat_map(flatten).collect(),
                    body: pieces(&item.content, false),
                })
                .collect()
        })
        .unwrap_or_default();
    Ok(Cited { citations, references })
}

/// The pieces of `children`, with neighbours set alike merged; a citation loses the space a style may start it with.
fn pieces(children: &ElemChildren, citation: bool) -> Vec<Piece> {
    let mut all: Vec<Piece> = children.0.iter().flat_map(flatten).collect();
    if citation && let Some(first) = all.first_mut() {
        first.text = first.text.trim_start().to_owned();
    }
    let mut merged: Vec<Piece> = Vec::new();
    for piece in all {
        match merged.last_mut() {
            Some(last) if same_setting(last, &piece) => last.text.push_str(&piece.text),
            _ => merged.push(piece),
        }
    }
    merged.retain(|piece| !piece.text.is_empty());
    merged
}

fn same_setting(a: &Piece, b: &Piece) -> bool {
    (a.strong, a.emphasis, a.small_caps, a.script, &a.link) == (b.strong, b.emphasis, b.small_caps, b.script, &b.link)
}

/// One child as pieces; the markup a style hands over (a title's maths) is text, never evaluated.
fn flatten(child: &ElemChild) -> Vec<Piece> {
    match child {
        ElemChild::Text(formatted) => vec![piece(&formatted.text, formatted.formatting, None)],
        ElemChild::Elem(elem) => elem.children.0.iter().flat_map(flatten).collect(),
        ElemChild::Markup(text) => vec![Piece {
            text: text.clone(),
            ..Piece::default()
        }],
        ElemChild::Link { text, url } => vec![piece(&text.text, text.formatting, Some(url.clone()))],
        // a locator is given as text, so no style hands one back for the caller to fill
        ElemChild::Transparent { .. } => Vec::new(),
    }
}

fn piece(text: &str, formatting: hayagriva::Formatting, link: Option<String>) -> Piece {
    Piece {
        text: text.to_owned(),
        strong: formatting.font_weight == FontWeight::Bold,
        emphasis: formatting.font_style == FontStyle::Italic,
        small_caps: formatting.font_variant == FontVariant::SmallCaps,
        script: match formatting.vertical_align {
            VerticalAlign::Sup => Script::Super,
            VerticalAlign::Sub => Script::Sub,
            VerticalAlign::None | VerticalAlign::Baseline => Script::Normal,
        },
        link,
    }
}
