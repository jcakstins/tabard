//! Pictures for files that carry no fonts (Office's): an SVG with its text turned to outlines, and a PNG drawn
//! from that SVG, so a reader without the fonts sees the same picture in either.

use std::fs;
use std::path::PathBuf;

use quick_xml::Reader;
use quick_xml::events::Event;
use resvg::tiny_skia::{Pixmap, Transform};
use usvg::{FontFamily, Group, ImageKind, Node, Options, Tree, WriteOptions, fontdb};

use crate::{Error, MAX_PPI};

/// CSS pixels per inch: the unit usvg reads an SVG's lengths in (CSS Values and Units, "absolute lengths").
const PX_PER_INCH: f64 = 96.0;

/// The most elements one inside another an SVG may hold, the root counted: the SVGs drawing programs write nest a few
/// dozen. A reader that recurses (the HTML writer's, in Python) fails on a document nested a thousand deep, which the
/// SVG reader here accepts (roxmltree stops at 1024), so the core refuses it first.
pub const MAX_SVG_DEPTH: usize = 256;

/// The most primitives (`feGaussianBlur`, `feOffset`, `feMergeNode`, ...) one SVG filter may hold: a drop shadow has
/// about seven, the filters drawing programs write a dozen. Each primitive keeps its own picture while the filter is
/// drawn (measured: a hundred blurs of a 120 by 80 picture took 1.3 GB in a PDF), and a filter may chain thousands.
pub const MAX_FILTER_PRIMITIVES: usize = 32;

/// The most filter primitives drawing an SVG may run, each counted once for every element its filter applies to: a
/// drop shadow has about seven, and a diagram with one on each of a dozen boxes runs under a hundred. A PDF is drawn by
/// running each (measured: a blurred rectangle takes 0.4 s, and 317 of them, 88 s), a time the SVG reader here cannot cut
/// short.
pub const MAX_FILTER_RUNS: usize = 128;

/// An SVG drawn for a file that carries no fonts.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Picture {
    /// The SVG with every text as outlines: it draws the same with no fonts at all.
    pub svg: String,
    /// The same SVG drawn as a PNG.
    pub png: Vec<u8>,
}

/// `svg` with its text set in the fonts in the files at `fonts` and turned to outlines, and drawn as a PNG at `ppi`
/// pixels per inch of its own size.
///
/// Promises: no other font is used (a family not among `fonts` falls back to the first of them, as in
/// [`crate::typeset`]); nothing outside `svg` is read (an image it links to by path is left out); the same input gives
/// the same bytes.
///
/// # Errors
///
/// [`Error::Font`] naming the path when a font file cannot be read; [`Error::Svg`] when `svg` is not an SVG document,
/// `ppi` is not above 0 and at most [`MAX_PPI`], or the PNG cannot be drawn at that size.
pub fn picture(svg: &str, fonts: &[PathBuf], ppi: f64) -> Result<Picture, Error> {
    let (tree, pixmap) = drawn(svg, &options(fonts)?, ppi)?;
    let png = pixmap
        .encode_png()
        .map_err(|error| Error::Svg(format!("the PNG cannot be encoded: {error}")))?;
    Ok(Picture {
        svg: tree.to_string(&WriteOptions::default()),
        png,
    })
}

/// Where the ink of `svg` is, as shares of its width and height: `[left, top, right, bottom]`, each from 0 to 1, of
/// what the SVG draws (paths and outlined text, strokes not counted).
///
/// Promises: the box holds every filled shape the SVG draws; an SVG that draws nothing is `[0, 0, 0, 0]`.
///
/// # Errors
///
/// [`Error::Svg`] when `svg` is not an SVG document or has no size.
pub fn ink(svg: &str) -> Result<[f64; 4], Error> {
    let tree = parse(svg, &Options::default())?;
    let (width, height) = (f64::from(tree.size().width()), f64::from(tree.size().height()));
    let found = tree.root().abs_bounding_box();
    let share = |at: f32, whole: f64| (f64::from(at) / whole).clamp(0.0, 1.0);
    Ok([
        share(found.left(), width),
        share(found.top(), height),
        share(found.right(), width),
        share(found.bottom(), height),
    ])
}

/// The tree `svg` draws, or an error when it is nested deeper than [`MAX_SVG_DEPTH`], has a filter of more than
/// [`MAX_FILTER_PRIMITIVES`] primitives, undeclares a namespace prefix, or is not a drawable SVG.
fn parse(svg: &str, options: &Options<'_>) -> Result<Tree, Error> {
    let mut reader = Reader::from_str(svg);
    let mut open = 0_usize;
    let mut primitives = 0_usize; // those of the filter being read
    // a document that is not XML ends the scan with an error: usvg refuses it below, naming why
    while let Ok(event) = reader.read_event() {
        let depth = match &event {
            Event::Start(tag) => {
                open += 1;
                if tag.local_name().as_ref() == "filter" {
                    primitives = 0;
                }
                open
            }
            Event::Empty(_) => open + 1,
            Event::End(_) => {
                open -= 1; // the reader ends the scan on an end tag that closes nothing
                continue;
            }
            Event::Eof => break,
            _ => continue,
        };
        if depth > MAX_SVG_DEPTH {
            return Err(Error::Svg(format!(
                "an SVG nested more than {MAX_SVG_DEPTH} elements deep"
            )));
        }
        if let Event::Start(tag) | Event::Empty(tag) = &event {
            // Namespaces in XML 1.0 (6.1): a prefix is declared with a value; usvg reads an empty one, expat (the
            // HTML writer's) refuses it
            if tag
                .attributes()
                .flatten()
                .any(|attribute| attribute.key.as_ref().starts_with("xmlns:") && attribute.value.is_empty())
            {
                return Err(Error::Svg(
                    "an SVG that undeclares a namespace prefix (xmlns:p=\"\")".to_owned(),
                ));
            }
        }
        if let Event::Start(tag) | Event::Empty(tag) = &event
            && tag.local_name().as_ref().starts_with("fe")
        {
            primitives += 1;
            if primitives > MAX_FILTER_PRIMITIVES {
                return Err(Error::Svg(format!(
                    "an SVG filter of more than {MAX_FILTER_PRIMITIVES} primitives"
                )));
            }
        }
    }
    let tree = Tree::from_str(svg, options).map_err(|error| Error::Svg(format!("not a drawable SVG: {error}")))?;
    let runs = filter_runs(tree.root());
    if runs > MAX_FILTER_RUNS {
        return Err(Error::Svg(format!(
            "an SVG that runs more than {MAX_FILTER_RUNS} filter primitives (each element a filter applies to runs all its primitives): {runs}"
        )));
    }
    Ok(tree)
}

/// How many filter primitives drawing `group` runs: each primitive of each filter, once for every element the filter
/// applies to (usvg has resolved the style sheets and `use` elements), pictures in the SVG included. Counting stops
/// once it passes [`MAX_FILTER_RUNS`].
fn filter_runs(group: &Group) -> usize {
    let mut runs = 0;
    let mut open = vec![group];
    while let Some(group) = open.pop() {
        runs += group
            .filters()
            .iter()
            .map(|filter| filter.primitives().len())
            .sum::<usize>();
        if runs > MAX_FILTER_RUNS {
            break;
        }
        for node in group.children() {
            match node {
                Node::Group(child) => open.push(child),
                Node::Image(image) => {
                    if let ImageKind::SVG(inner) = image.kind() {
                        open.push(inner.root());
                    }
                }
                Node::Path(_) | Node::Text(_) => {}
            }
        }
    }
    runs
}

/// A run of one look in a text of an SVG, as the SVG's CSS gives it.
#[derive(Debug, Clone, PartialEq)]
pub struct SvgSpan {
    /// The `font-family` list, each name as written (a generic family by its CSS name: `serif`, `sans-serif`, `cursive`,
    /// `fantasy`, `monospace`).
    pub families: Vec<String>,
    /// The size it is drawn at, in the units of the SVG's size: its font size scaled by every transform above it and by
    /// the view box.
    pub size: f64,
}

/// A text of an SVG as it is drawn.
#[derive(Debug, Clone, PartialEq)]
pub struct SvgText {
    /// Its characters, as the SVG gives them.
    pub text: String,
    /// Its runs, in order.
    pub spans: Vec<SvgSpan>,
    /// Where its ink starts, from the left of the SVG's size.
    pub left: f64,
    /// Where its ink ends, from the left of the SVG's size.
    pub right: f64,
}

/// The texts of an SVG as it is drawn.
#[derive(Debug, Clone, PartialEq)]
pub struct SvgTexts {
    /// The SVG's width, in the units its texts' sizes and extents are in (CSS pixels).
    pub width: f64,
    /// Each text it draws, in document order.
    pub texts: Vec<SvgText>,
}

/// The texts `svg` draws, with the size, the font family and the place each is drawn at as the SVG's CSS and
/// transforms give them (an attribute, a `style` attribute, a `<style>` rule, inherited from a group; 12 user units
/// where nothing sets a size, as usvg), laid out in the fonts in the files at `fonts` only (a family not among them
/// falls back to the first, as in [`picture`]).
///
/// Promises: what the SVG draws is read as [`picture`] draws it, so a text that draws nothing is not listed; nothing
/// outside `svg` is read.
///
/// # Errors
///
/// [`Error::Font`] naming the path when a font file cannot be read; [`Error::Svg`] when `svg` is not an SVG document or
/// has no size.
pub fn svg_texts(svg: &str, fonts: &[PathBuf]) -> Result<SvgTexts, Error> {
    let tree = parse(svg, &options(fonts)?)?;
    let mut texts = Vec::new();
    collect_texts(tree.root(), &mut texts);
    Ok(SvgTexts {
        width: f64::from(tree.size().width()),
        texts,
    })
}

/// Push onto `texts` each text in `group`, in document order.
fn collect_texts(group: &Group, texts: &mut Vec<SvgText>) {
    for node in group.children() {
        match node {
            Node::Group(inner) => collect_texts(inner, texts),
            Node::Text(text) => {
                let (across, down) = text.abs_transform().get_scale();
                let scale = across.min(down);
                let chunks = text.chunks();
                // the glyph outlines' ink, not the advance, where the text's transforms put it
                let Some(found) = text.flattened().bounding_box().transform(text.abs_transform()) else {
                    continue; // a transform that puts it nowhere: it draws nothing
                };
                texts.push(SvgText {
                    text: chunks.iter().map(usvg::TextChunk::text).collect(),
                    spans: chunks
                        .iter()
                        .flat_map(usvg::TextChunk::spans)
                        .map(|span| SvgSpan {
                            families: span.font().families().iter().map(family).collect(),
                            size: f64::from(span.font_size().get() * scale),
                        })
                        .collect(),
                    left: f64::from(found.left()),
                    right: f64::from(found.right()),
                });
            }
            Node::Path(_) | Node::Image(_) => {}
        }
    }
}

/// A font family as the CSS that named it writes it.
fn family(family: &FontFamily) -> String {
    match family {
        FontFamily::Serif => "serif".to_owned(),
        FontFamily::SansSerif => "sans-serif".to_owned(),
        FontFamily::Cursive => "cursive".to_owned(),
        FontFamily::Fantasy => "fantasy".to_owned(),
        FontFamily::Monospace => "monospace".to_owned(),
        FontFamily::Named(name) => name.clone(),
    }
}

/// usvg's options with the fonts in the files at `fonts` only: a generic family, any family not loaded, and a text that
/// names none, is the first of them.
///
/// # Errors
///
/// [`Error::Font`] naming the path when a font file cannot be read.
pub(crate) fn options(fonts: &[PathBuf]) -> Result<Options<'static>, Error> {
    let mut database = fontdb::Database::new();
    for path in fonts {
        let data = fs::read(path).map_err(|error| Error::Font(format!("{}: {error}", path.display())))?;
        database.load_font_data(data);
    }
    // a generic family (and the fallback for any family not loaded, which usvg takes as serif) is the first font
    let mut default_family = None;
    let first = database
        .faces()
        .next()
        .and_then(|face| face.families.first())
        .map(|(name, _)| name.clone());
    if let Some(family) = first {
        database.set_serif_family(family.clone());
        database.set_sans_serif_family(family.clone());
        database.set_monospace_family(family.clone());
        database.set_cursive_family(family.clone());
        database.set_fantasy_family(family.clone());
        default_family = Some(family);
    }
    let mut options = Options::default();
    if let Some(family) = default_family {
        options.font_family = family; // a text that names no family is set in it too
    }
    *options.fontdb_mut() = database;
    Ok(options)
}

/// `svg` read with `options` and drawn at `ppi` pixels per inch of its own size.
///
/// # Errors
///
/// [`Error::Svg`] when `ppi` is not above 0 and at most [`MAX_PPI`], `svg` is not an SVG document, or it cannot be
/// drawn at that size.
pub(crate) fn drawn(svg: &str, options: &Options<'_>, ppi: f64) -> Result<(Tree, Pixmap), Error> {
    let factor = scale(ppi)?;
    let tree = parse(svg, options)?;
    let size = tree.size();
    let mut pixmap = size
        .scale_by(factor)
        .map(|scaled| scaled.to_int_size())
        .and_then(|pixels| Pixmap::new(pixels.width(), pixels.height()))
        .ok_or_else(|| {
            Error::Svg(format!(
                "an SVG of {} by {} px cannot be drawn at {ppi} ppi",
                size.width(),
                size.height()
            ))
        })?;
    resvg::render(&tree, Transform::from_scale(factor, factor), &mut pixmap.as_mut());
    Ok((tree, pixmap))
}

/// Pixels per SVG user unit at `ppi`.
///
/// # Errors
///
/// [`Error::Svg`] when `ppi` is not above 0 and at most [`MAX_PPI`].
#[expect(
    clippy::cast_possible_truncation,
    reason = "ppi is at most MAX_PPI, so the scale is at most 12.5, which f32 holds to far below a pixel"
)]
fn scale(ppi: f64) -> Result<f32, Error> {
    if !(ppi > 0.0 && ppi <= MAX_PPI) {
        return Err(Error::Svg(format!(
            "ppi must be above 0 and at most {MAX_PPI}, not {ppi}"
        )));
    }
    Ok((ppi / PX_PER_INCH) as f32)
}
