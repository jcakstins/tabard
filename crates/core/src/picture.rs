//! Pictures for files that carry no fonts (Office's): an SVG with its text turned to outlines, and a PNG drawn
//! from that SVG, so a reader without the fonts sees the same picture in either.

use std::fs;
use std::path::PathBuf;

use resvg::tiny_skia::{Pixmap, Transform};
use usvg::{Options, Tree, WriteOptions, fontdb};

use crate::{Error, MAX_PPI};

/// CSS pixels per inch: the unit usvg reads an SVG's lengths in (CSS Values and Units, "absolute lengths").
const PX_PER_INCH: f64 = 96.0;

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
    let tree = Tree::from_str(svg, &Options::default())
        .map_err(|error| Error::Svg(format!("not a drawable SVG: {error}")))?;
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

/// usvg's options with the fonts in the files at `fonts` only: a generic family, and any family not loaded, is the
/// first of them.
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
        database.set_fantasy_family(family);
    }
    let mut options = Options::default();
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
    let tree = Tree::from_str(svg, options).map_err(|error| Error::Svg(format!("not a drawable SVG: {error}")))?;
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
