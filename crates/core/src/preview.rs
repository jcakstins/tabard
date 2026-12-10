//! A PDF's pages as pictures, to look at: any PDF, tabard's or another program's (an Office reader's), drawn by
//! hayro, the PDF reader Typst places PDF images with.

use hayro::hayro_interpret::InterpreterSettings;
use hayro::hayro_syntax::Pdf;
use hayro::vello_cpu::color::palette::css::WHITE;
use hayro::{RenderCache, RenderSettings, render};

use crate::{Error, MAX_PPI};

/// Points per inch: PDF's unit (ISO 32000-1, 8.3.2.3, "user space").
const POINTS_PER_INCH: f64 = 72.0;

/// Each page of the PDF `pdf` drawn as a PNG at `ppi` pixels per inch, on white, in order.
///
/// Promises: every page is drawn, at its crop box's size; nothing outside `pdf` is read; the same input gives the
/// same bytes.
///
/// # Errors
///
/// [`Error::Pdf`] when `pdf` cannot be read as a PDF (or is encrypted), `ppi` is not above 0 and at most
/// [`MAX_PPI`], or a page is too large to draw at that resolution.
pub fn preview(pdf: &[u8], ppi: f64) -> Result<Vec<Vec<u8>>, Error> {
    if !(ppi > 0.0 && ppi <= MAX_PPI) {
        return Err(Error::Pdf(format!(
            "ppi must be above 0 and at most {MAX_PPI}, not {ppi}"
        )));
    }
    let document =
        Pdf::new(pdf.to_vec()).map_err(|error| Error::Pdf(format!("not a PDF that can be read: {error:?}")))?;
    #[expect(
        clippy::cast_possible_truncation,
        reason = "ppi is at most MAX_PPI, so the scale fits an f32"
    )]
    let scale = (ppi / POINTS_PER_INCH) as f32;
    let settings = RenderSettings {
        x_scale: scale,
        y_scale: scale,
        bg_color: WHITE,
        ..RenderSettings::default()
    };
    let cache = RenderCache::new();
    document
        .pages()
        .iter()
        .enumerate()
        .map(|(index, page)| {
            let (width, height) = page.render_dimensions();
            if f64::from(width) * f64::from(scale) >= f64::from(u16::MAX)
                || f64::from(height) * f64::from(scale) >= f64::from(u16::MAX)
            {
                return Err(Error::Pdf(format!(
                    "page {} is too large to draw at {ppi} ppi: give a lower ppi",
                    index + 1
                )));
            }
            render(page, &cache, &InterpreterSettings::default(), &settings)
                .into_png()
                .map_err(|error| Error::Pdf(format!("page {} could not be written as a PNG: {error}", index + 1)))
        })
        .collect()
}
