//! `tabard::preview` through the public API: a PDF's pages as PNGs.

use tabard::{Error, MAX_PPI, preview, typeset};

use crate::common::font;

/// A PDF of `pages` pages, each 72 by 36 points (one inch by half an inch), each with a black square in its top-left
/// quarter inch on white.
fn pdf(pages: usize) -> Vec<u8> {
    let body = vec!["#rect(width: 18pt, height: 18pt, fill: black)"; pages].join("\n#pagebreak()\n");
    let source = format!("#set page(width: 72pt, height: 36pt, margin: 0pt, fill: white)\n{body}");
    let files = [("main.typ".to_owned(), source.into_bytes())];
    let fonts = [font("courier-prime/CourierPrime-Regular.ttf")];
    let document = typeset("main.typ", files, &fonts).unwrap_or_else(|error| unreachable!("{error}"));
    document.pdf().unwrap_or_else(|error| unreachable!("{error}"))
}

/// The width and height a PNG's `IHDR` chunk gives (PNG spec, 11.2.2: bytes 16 to 24 of the file, big-endian).
fn png_size(png: &[u8]) -> (u32, u32) {
    let number = |at: usize| u32::from_be_bytes([png[at], png[at + 1], png[at + 2], png[at + 3]]);
    (number(16), number(20))
}

#[test]
fn every_page_is_drawn_at_its_size_in_pixels() {
    for pages in [1, 3] {
        let drawn = preview(&pdf(pages), 144.0).unwrap_or_else(|error| unreachable!("{error}"));
        assert_eq!(drawn.len(), pages);
        for png in &drawn {
            assert_eq!(png_size(png), (144, 72), "an inch by half an inch at 144 ppi");
        }
    }
}

#[test]
fn the_same_pdf_gives_the_same_bytes() {
    let once = preview(&pdf(2), 72.0).unwrap_or_else(|error| unreachable!("{error}"));
    let again = preview(&pdf(2), 72.0).unwrap_or_else(|error| unreachable!("{error}"));
    assert!(once == again, "two drawings of one PDF differ");
}

#[test]
fn what_it_cannot_draw_is_refused() {
    let refused = |pdf: &[u8], ppi: f64| match preview(pdf, ppi) {
        Err(Error::Pdf(message)) => message,
        other => unreachable!("not refused as a PDF: {other:?}"),
    };
    assert!(refused(b"not a pdf", 72.0).contains("not a PDF"));
    for ppi in [0.0, -1.0, f64::NAN, MAX_PPI + 1.0] {
        assert!(refused(&pdf(1), ppi).contains("ppi"), "ppi {ppi}");
    }
}
