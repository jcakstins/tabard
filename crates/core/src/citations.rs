//! Citations and bibliographies: BibLaTeX (or BibTeX) entries formatted by a CSL style, as Typst formats them
//! (hayagriva), into pieces of text with their formatting that every writer draws.
//!
//! Nothing the bibliography holds is evaluated: the markup a style hands over (a title's maths) is read as LaTeX, as a
//! BibTeX field is (`latex`), never as Typst.

use std::collections::HashMap;

use biblatex::{Bibliography, ChunksExt, RawBibliography, RawChunk};
use hayagriva::archive::{ArchivedStyle, locales};
use hayagriva::citationberg::taxonomy::Locator;
use hayagriva::citationberg::{
    CitationFormat, Collapse, FontStyle, FontVariant, FontWeight, IndependentStyle, LocaleCode, Style, StyleCategory,
    VerticalAlign,
};
use hayagriva::types::{
    ChunkKind, ChunkedString, EntryType, FormatString, MaybeTyped, PageRanges, PageRangesPart, Publisher, StringChunk,
};
use hayagriva::{
    BibliographyDriver, BibliographyRequest, CitationItem, CitationRequest, ElemChild, ElemChildren, Entry, Library,
    LocatorPayload, SpecificLocator, io,
};
use quick_xml::Reader;
use quick_xml::events::Event;

use crate::Error;
use crate::error::guarded;
use crate::latex;

/// The longest bibliography file or CSL style, in bytes: a library of a few thousand entries is a few hundred KB.
pub const MAX_CITATION_BYTES: usize = 4 * 1024 * 1024;

/// The most attributes (namespace declarations included) one tag of a CSL style may carry: the CSL schema's own tags
/// carry a dozen.
pub const MAX_CSL_ATTRIBUTES: usize = 64;

/// The deepest chain of BibTeX `@string`s that name one another (`a = b`, `b = c`, ...): real files nest one or two.
pub const MAX_STRING_DEPTH: usize = 32;

/// The longest chain of entries that name one another as `crossref` or `xdata` (an inproceedings, its proceedings, a
/// series): real files chain two.
const MAX_CROSSREF_DEPTH: usize = 32;

/// The most entries one entry's `crossref` and `xdata` links may resolve, each counted as often as it is reached: an
/// entry that names two entries that each name two more resolves in a number of steps that doubles at every level.
const MAX_CROSSREF_RESOLUTIONS: usize = 1000;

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

/// How the in-text numbers of a numbered style (CSL `citation-format="numeric"`) are set; other styles ignore it.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum NumberForm {
    /// As the style sets them: IEEE and Elsevier's in square brackets, Vancouver's in parentheses, AMA's raised.
    #[default]
    Style,
    /// Raised, without the brackets or parentheses the style puts round them: `1`, `1–3`.
    Superscript,
    /// In line, in the style's own brackets; a style that raises its numbers (AMA) gets square brackets: `[1]`.
    Brackets,
}

/// A bundled style under a shorter name: `ama` is the American Medical Association's.
const ALIASES: [(&str, &str); 1] = [("ama", "american-medical-association")];

/// Styles hayagriva's archive holds in a form it cannot draw as the style's guide says, as the CSL file with the two
/// small changes that fix it (see the comment at the head of each file): Citing Medicine's authors and a year-only
/// date. Each is the archive's name, the style's id and its text, and takes the archive's place.
const REPAIRED: [(&str, &str, &str); 2] = [
    (
        "vancouver",
        "http://www.zotero.org/styles/nlm-citation-sequence",
        include_str!("../styles/nlm-citation-sequence.csl"),
    ),
    (
        "vancouver-superscript",
        "http://www.zotero.org/styles/nlm-citation-sequence-superscript",
        include_str!("../styles/nlm-citation-sequence-superscript.csl"),
    ),
];

/// The names of the bundled CSL styles, sorted.
#[must_use]
pub fn citation_styles() -> Vec<String> {
    let mut names: Vec<String> = ArchivedStyle::all()
        .iter()
        .flat_map(|style| style.names().iter().map(|name| (*name).to_owned()))
        .chain(ALIASES.iter().map(|(alias, _)| (*alias).to_owned()))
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
/// style `style`, over the entries of `bibliography`; `numbers` sets the in-text numbers of a numbered style.
///
/// # Errors
///
/// [`Error::Citation`] when a text is larger than [`MAX_CITATION_BYTES`], the bibliography is not BibLaTeX, the style is
/// not a bundled name or valid CSL, a dependent style's parent is not bundled, or a citation names a key the
/// bibliography does not have; [`Error::Internal`] when a dependency fails unexpectedly.
pub fn cite(bibliography: &str, style: Csl<'_>, numbers: NumberForm, citations: &[Vec<Cite>]) -> Result<Cited, Error> {
    let library = library(bibliography)?;
    let style = independent(style)?;
    guarded("formatting citations", || render(&library, &style, numbers, citations))
}

fn library(bibliography: &str) -> Result<Library, Error> {
    if bibliography.len() > MAX_CITATION_BYTES {
        return Err(Error::Citation(format!(
            "a bibliography of {} bytes: at most {MAX_CITATION_BYTES}",
            bibliography.len()
        )));
    }
    guarded("reading the bibliography", || {
        let not_biblatex = |errors: Vec<io::BibLaTeXError>| {
            let reasons: Vec<String> = errors.iter().map(ToString::to_string).collect();
            Error::Citation(format!("the bibliography is not BibLaTeX: {}", reasons.join("; ")))
        };
        let parse_error = |error| not_biblatex(vec![io::BibLaTeXError::Parse(error)]);
        let raw = RawBibliography::parse(bibliography).map_err(parse_error)?;
        refuse_runaway_strings(&raw)?;
        refuse_runaway_references(&raw)?;
        let written = Bibliography::from_raw(raw).map_err(parse_error)?;
        let library = io::from_biblatex(&written)
            .map_err(|errors| not_biblatex(errors.into_iter().map(io::BibLaTeXError::Type).collect()))?;
        Ok(repaired(&library, &written))
    })
}

/// Refuses a bibliography whose `@string`s nest deeper than [`MAX_STRING_DEPTH`] (a string that names itself nests
/// without end) or whose fields, strings put in, hold more than [`MAX_CITATION_BYTES`] bytes.
///
/// biblatex resolves a string by recursion and copies its text into every field that uses it: a self-naming string
/// or a chain of a hundred thousand overflows the stack and ends the process, and a string that doubles itself forty
/// times takes the memory of the machine. The sizes are summed from the unresolved fields, a string's once.
fn refuse_runaway_strings(raw: &RawBibliography<'_>) -> Result<(), Error> {
    let defined: HashMap<&str, _> = raw
        .abbreviations
        .iter()
        .map(|pair| (pair.key.v, &pair.value.v))
        .collect();
    let mut sizes: HashMap<&str, usize> = HashMap::new();
    let mut total = 0_usize;
    let fields = raw
        .entries
        .iter()
        .flat_map(|entry| entry.v.fields.iter().map(|pair| &pair.value.v));
    for field in raw.abbreviations.iter().map(|pair| &pair.value.v).chain(fields) {
        total = total.saturating_add(field_bytes(field, &defined, &mut sizes, 0)?);
        if total > MAX_CITATION_BYTES {
            return Err(Error::Citation(format!(
                "the bibliography's fields, with their strings put in, hold more than {MAX_CITATION_BYTES} bytes"
            )));
        }
    }
    Ok(())
}

/// Refuses a bibliography whose `crossref` and `xdata` links form a cycle (an entry that names itself, or two that name
/// each other), chain deeper than [`MAX_CROSSREF_DEPTH`], or make one entry resolve more than
/// [`MAX_CROSSREF_RESOLUTIONS`] entries.
///
/// biblatex resolves an entry's links by recursion with a copy of each parent: a cycle overflows the stack and ends the
/// process, and links that fan out take a number of steps that doubles at every level. Run after
/// [`refuse_runaway_strings`], which bounds the text a link's key may be put together from.
fn refuse_runaway_references(raw: &RawBibliography<'_>) -> Result<(), Error> {
    let defined: HashMap<&str, _> = raw
        .abbreviations
        .iter()
        .map(|pair| (pair.key.v, &pair.value.v))
        .collect();
    let mut links: HashMap<String, Vec<String>> = HashMap::new();
    let mut order: Vec<&str> = Vec::new(); // the entries as the file gives them: the same file, the same refusal
    for entry in &raw.entries {
        order.push(entry.v.key.v);
        for pair in &entry.v.fields {
            let name = pair.key.v.to_lowercase();
            if name == "crossref" || name == "xdata" {
                let text = field_text(&pair.value.v, &defined, 0);
                let parents = text.split(',').map(str::trim).filter(|key| !key.is_empty());
                links
                    .entry(entry.v.key.v.to_owned())
                    .or_default()
                    .extend(parents.map(str::to_owned));
            }
        }
    }
    let mut resolutions: HashMap<&str, usize> = HashMap::new();
    let mut visiting: Vec<&str> = Vec::new();
    for key in order {
        resolved(key, &links, &mut resolutions, &mut visiting)?;
    }
    Ok(())
}

/// How many entries resolving `key`'s links takes (itself counted), kept in `resolutions`; `visiting` holds the keys
/// being resolved, the chain that led here.
fn resolved<'k>(
    key: &'k str,
    links: &'k HashMap<String, Vec<String>>,
    resolutions: &mut HashMap<&'k str, usize>,
    visiting: &mut Vec<&'k str>,
) -> Result<usize, Error> {
    if let Some(known) = resolutions.get(key) {
        return Ok(*known);
    }
    if visiting.contains(&key) {
        return Err(Error::Citation(format!(
            "the bibliography's crossref and xdata links loop back to {key}"
        )));
    }
    if visiting.len() >= MAX_CROSSREF_DEPTH {
        return Err(Error::Citation(format!(
            "the bibliography's crossref and xdata links chain more than {MAX_CROSSREF_DEPTH} deep, at {key}"
        )));
    }
    visiting.push(key);
    let mut steps = 1_usize;
    for parent in links.get(key).into_iter().flatten() {
        steps = steps.saturating_add(resolved(parent, links, resolutions, visiting)?);
        if steps > MAX_CROSSREF_RESOLUTIONS {
            return Err(Error::Citation(format!(
                "the links of {key} resolve more than {MAX_CROSSREF_RESOLUTIONS} entries"
            )));
        }
    }
    visiting.pop();
    resolutions.insert(key, steps);
    Ok(steps)
}

/// The text of `field` with the strings it names put in; `depth` is how many strings deep it is. Only for a bibliography
/// [`refuse_runaway_strings`] passed: a string nested past [`MAX_STRING_DEPTH`] adds nothing.
fn field_text<'s>(
    field: &[biblatex::Spanned<RawChunk<'s>>],
    defined: &HashMap<&'s str, &Vec<biblatex::Spanned<RawChunk<'s>>>>,
    depth: usize,
) -> String {
    let mut text = String::new();
    for chunk in field {
        match chunk.v {
            RawChunk::Normal(normal) => text.push_str(normal),
            RawChunk::Abbreviation(name) => match defined.get(name) {
                Some(own) if depth < MAX_STRING_DEPTH => text.push_str(&field_text(own, defined, depth + 1)),
                Some(_) => {}
                None => text.push_str(name),
            },
        }
    }
    text
}

/// The bytes of `field` with the strings it names put in, each string's counted once and kept in `sizes`; `depth` is
/// how many strings deep `field` is.
fn field_bytes<'s>(
    field: &[biblatex::Spanned<RawChunk<'s>>],
    defined: &HashMap<&'s str, &Vec<biblatex::Spanned<RawChunk<'s>>>>,
    sizes: &mut HashMap<&'s str, usize>,
    depth: usize,
) -> Result<usize, Error> {
    let mut bytes = 0_usize;
    for chunk in field {
        bytes = bytes.saturating_add(match chunk.v {
            RawChunk::Normal(text) => text.len(),
            RawChunk::Abbreviation(name) => match (sizes.get(name), defined.get(name)) {
                (Some(known), _) => *known,
                (None, Some(own)) => {
                    if depth >= MAX_STRING_DEPTH {
                        return Err(Error::Citation(format!(
                            "the bibliography's strings nest more than {MAX_STRING_DEPTH} deep (or name themselves): {name}"
                        )));
                    }
                    let size = field_bytes(own, defined, sizes, depth + 1)?;
                    sizes.insert(name, size);
                    size
                }
                (None, None) => name.len(), // a month's name, or a string never defined: the parser says which
            },
        });
        if bytes > MAX_CITATION_BYTES {
            return Err(Error::Citation(format!(
                "a field of the bibliography holds more than {MAX_CITATION_BYTES} bytes once its strings are put in"
            )));
        }
    }
    Ok(bytes)
}

/// IEEE's style with the range its Editorial Style Manual writes for consecutive numbers, `[1]–[4]` (the CSL file has no
/// `collapse`, which hayagriva implements).
fn numbered_in_ranges(name: &str, mut style: IndependentStyle) -> IndependentStyle {
    if name == "ieee" {
        style.citation.collapse = Some(Collapse::CitationNumber);
    }
    style
}

/// `library` (read from `written`) with what hayagriva's BibLaTeX import leaves out put in, so the styles print what the
/// file says: a thesis's `school` (it reads it as an organisation, which no style prints for a thesis) as its publisher;
/// the comma of `pages = {381--382, 385--390}`; a journal's, proceedings' or book's title as written (a style would
/// re-case "npj", "Engineering A" and "Conf. on"); an article's `eid` as its article number, and a page number with a
/// leading zero (`pages = {013002}`: an article number) as the text it is.
fn repaired(library: &Library, written: &Bibliography) -> Library {
    let mut fixed = Library::new();
    for entry in library.iter() {
        let mut entry = entry.clone();
        let raw = written.get(entry.key());
        let field = |name: &str| raw.and_then(|raw| raw.get(name)).map(ChunksExt::format_verbatim);
        let (eid, pages) = (field("eid"), field("pages"));
        if *entry.entry_type() == EntryType::Article
            && let Some(number) = eid
        {
            entry.set_keyed_serial_number("serial", number);
        }
        if let Some(pages) = pages
            && pages.len() > 1
            && pages.starts_with('0')
            && pages.chars().all(|digit| digit.is_ascii_digit())
        {
            entry.set_page_range(MaybeTyped::String(pages));
        }
        if *entry.entry_type() == EntryType::Thesis
            && let Some(school) = entry.organization().cloned()
        {
            let place = entry.publisher().and_then(|publisher| publisher.location().cloned());
            entry.set_publisher(Publisher::new(Some(school), place));
        }
        if let Some(MaybeTyped::Typed(pages)) = entry.page_range().cloned() {
            entry.set_page_range(MaybeTyped::Typed(PageRanges::new(comma_between(pages.ranges))));
        }
        let parents = entry
            .parents()
            .iter()
            .map(|parent| {
                let mut parent = parent.clone();
                if matches!(
                    parent.entry_type(),
                    EntryType::Periodical | EntryType::Proceedings | EntryType::Anthology | EntryType::Book
                ) {
                    keep_as_written(&mut parent);
                }
                parent
            })
            .collect();
        entry.set_parents(parents);
        fixed.push(&entry);
    }
    fixed
}

/// `parts` with the comma the import dropped between two ranges that nothing separates.
fn comma_between(parts: Vec<PageRangesPart>) -> Vec<PageRangesPart> {
    let separator = |part: &PageRangesPart| matches!(part, PageRangesPart::Comma | PageRangesPart::Ampersand);
    let mut with: Vec<PageRangesPart> = Vec::new();
    for part in parts {
        if with.last().is_some_and(|last| !separator(last)) && !separator(&part) {
            with.push(PageRangesPart::Comma);
        }
        with.push(part);
    }
    with
}

/// The title of `container` (a journal, proceedings or book) as its file spells it: no style changes its case.
fn keep_as_written(container: &mut Entry) {
    let Some(title) = container.title().cloned() else {
        return;
    };
    let verbatim = |text: &ChunkedString| {
        ChunkedString(
            text.0
                .iter()
                .map(|chunk| match chunk.kind {
                    ChunkKind::Normal => StringChunk::verbatim(chunk.value.clone()),
                    _ => chunk.clone(),
                })
                .collect(),
        )
    };
    container.set_title(FormatString {
        value: verbatim(&title.value),
        short: title.short.as_deref().map(|short| Box::new(verbatim(short))),
    });
}

/// The independent style `style` is: a dependent one is its parent (Elsevier's journals), which must be bundled.
fn independent(style: Csl<'_>) -> Result<IndependentStyle, Error> {
    match style {
        Csl::Named(name) => {
            let name = ALIASES
                .iter()
                .find(|(alias, _)| *alias == name)
                .map_or(name, |(_, style)| *style);
            if let Some((_, _, xml)) = REPAIRED.iter().find(|(repaired, ..)| *repaired == name) {
                return parsed(xml);
            }
            let archived = ArchivedStyle::by_name(name)
                .ok_or_else(|| Error::Citation(format!("{name:?} is not a bundled citation style")))?;
            guarded("reading the style", || match archived.get() {
                Style::Independent(style) => Ok(numbered_in_ranges(name, style)),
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
                refuse_crowded_tags(xml)?;
                let style = Style::from_xml(xml)
                    .map_err(|error| Error::Citation(format!("the CSL style is not valid: {error}")))?;
                match style {
                    Style::Independent(style) => Ok(style),
                    Style::Dependent(dependent) => {
                        let parent = &dependent.parent_link.href;
                        if let Some((_, _, xml)) = REPAIRED.iter().find(|(_, id, _)| id == parent) {
                            return parsed(xml);
                        }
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

/// Refuses the CSL text `xml` when a tag of it carries more than [`MAX_CSL_ATTRIBUTES`] attributes, or when it holds a
/// DOCTYPE declaration.
///
/// The CSL reader (hayagriva's citationberg, on quick-xml 0.38, the newest it accepts) compares each attribute name
/// of a tag with every one before it and keeps every namespace declaration (RUSTSEC-2026-0194, RUSTSEC-2026-0195):
/// one crafted tag of a few MB takes minutes of CPU or hundreds of MB. quick-xml 0.42, which has no such flaw, finds
/// the tags first, counting attributes without the comparison.
fn refuse_crowded_tags(xml: &str) -> Result<(), Error> {
    let mut reader = Reader::from_str(xml);
    loop {
        match reader.read_event() {
            Ok(Event::Start(tag) | Event::Empty(tag)) => {
                let name = tag.name().as_ref().to_owned();
                if tag.attributes().with_checks(false).take(MAX_CSL_ATTRIBUTES + 1).count() > MAX_CSL_ATTRIBUTES {
                    return Err(Error::Citation(format!(
                        "the CSL style has a <{name}> tag with more than {MAX_CSL_ATTRIBUTES} attributes"
                    )));
                }
            }
            // quick-xml 0.38's deserializer reaches `unreachable!` on one inside an element; a CSL file has none
            Ok(Event::DocType(_)) => {
                return Err(Error::Citation(
                    "the CSL style has a DOCTYPE declaration: a CSL file has none".to_owned(),
                ));
            }
            Ok(Event::Eof) => return Ok(()),
            Ok(_) => {}
            Err(error) => return Err(Error::Citation(format!("the CSL style is not valid: {error}"))),
        }
    }
}

/// The independent style in the CSL text `xml` of a style bundled in this crate.
fn parsed(xml: &str) -> Result<IndependentStyle, Error> {
    guarded("reading the style", || match Style::from_xml(xml) {
        Ok(Style::Independent(style)) => Ok(style),
        Ok(Style::Dependent(_)) => Err(Error::Citation("a bundled style is dependent".to_owned())),
        Err(error) => Err(Error::Citation(format!("a bundled style is not valid: {error}"))),
    })
}

fn render(
    library: &Library,
    style: &IndependentStyle,
    numbers: NumberForm,
    citations: &[Vec<Cite>],
) -> Result<Cited, Error> {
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
    let numeric = style.info.category.iter().any(|category| {
        matches!(
            category,
            StyleCategory::CitationFormat {
                format: CitationFormat::Numeric
            }
        )
    });
    let citations = rendered
        .citations
        .iter()
        .map(|rendered| {
            let cited = pieces(&rendered.citation, true);
            if numeric { numbered(cited, numbers) } else { cited }
        })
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
    merged(all)
}

/// The in-text numbers `cited` (a numbered style's citation) set in the form `numbers`.
fn numbered(cited: Vec<Piece>, numbers: NumberForm) -> Vec<Piece> {
    match numbers {
        NumberForm::Superscript => merged(
            cited
                .into_iter()
                .map(|mut piece| {
                    piece.text.retain(|letter| !matches!(letter, '[' | ']' | '(' | ')'));
                    piece.script = Script::Super;
                    piece
                })
                .collect(),
        ),
        NumberForm::Brackets if cited.iter().all(|piece| piece.script == Script::Super) => {
            let mut all: Vec<Piece> = cited
                .into_iter()
                .map(|mut piece| {
                    piece.script = Script::Normal;
                    piece
                })
                .collect();
            if let (Some(first), Some(last)) = (all.first().cloned(), all.last().cloned()) {
                all.insert(
                    0,
                    Piece {
                        text: "[".to_owned(),
                        ..first
                    },
                );
                all.push(Piece {
                    text: "]".to_owned(),
                    ..last
                });
            }
            merged(all)
        }
        NumberForm::Style | NumberForm::Brackets => cited,
    }
}

/// `all` with neighbours set alike joined, one space between words, and no empty piece.
fn merged(all: Vec<Piece>) -> Vec<Piece> {
    let mut merged: Vec<Piece> = Vec::new();
    for piece in all {
        match merged.last_mut() {
            Some(last) if same_setting(last, &piece) => last.text.push_str(&piece.text),
            _ => merged.push(piece),
        }
    }
    // an empty field leaves its neighbours' spaces side by side: a text has one space between words
    let mut spaced = false;
    for piece in &mut merged {
        let mut text = String::with_capacity(piece.text.len());
        for letter in piece.text.chars() {
            if !(letter == ' ' && spaced) {
                text.push(letter);
            }
            spaced = letter == ' ';
        }
        piece.text = text;
    }
    merged.retain(|piece| !piece.text.is_empty());
    merged
}

fn same_setting(a: &Piece, b: &Piece) -> bool {
    (a.strong, a.emphasis, a.small_caps, a.script, &a.link) == (b.strong, b.emphasis, b.small_caps, b.script, &b.link)
}

/// One child as pieces; the markup a style hands over (a title's maths) is read as LaTeX, never evaluated.
fn flatten(child: &ElemChild) -> Vec<Piece> {
    match child {
        ElemChild::Text(formatted) => latex::read(&piece(&formatted.text, formatted.formatting, None), false),
        ElemChild::Elem(elem) => elem.children.0.iter().flat_map(flatten).collect(),
        ElemChild::Markup(text) => latex::read(
            &Piece {
                text: text.clone(),
                ..Piece::default()
            },
            true,
        ),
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
