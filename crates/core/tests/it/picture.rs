//! `tabard::picture` through the public API: an SVG for a file without fonts.

use resvg::tiny_skia::Pixmap;
use tabard::{Error, ink, picture};

use crate::common::font;

/// A 96 by 48 px drawing (one inch by half an inch) with one line of text in Courier Prime.
const LABELLED: &str = r##"<svg xmlns="http://www.w3.org/2000/svg" width="96" height="48" viewBox="0 0 96 48">
<rect width="96" height="48" fill="#ffffff"/>
<text x="4" y="30" font-family="Courier Prime" font-size="20" fill="#000000">Hello</text></svg>"##;

/// The width and height a PNG's `IHDR` chunk gives (PNG spec, 11.2.2: bytes 16 to 24 of the file, big-endian).
fn png_size(png: &[u8]) -> (u32, u32) {
    let number = |at: usize| u32::from_be_bytes([png[at], png[at + 1], png[at + 2], png[at + 3]]);
    (number(16), number(20))
}

#[test]
fn text_becomes_outlines_that_draw_the_same_without_any_font() {
    let fonts = [font("courier-prime/CourierPrime-Regular.ttf")];
    let drawn = picture(LABELLED, &fonts, 192.0).unwrap_or_else(|error| unreachable!("{error}"));
    assert!(!drawn.svg.contains("<text"), "{}", drawn.svg);
    assert!(drawn.svg.contains("<path"), "{}", drawn.svg);
    let again = picture(&drawn.svg, &[], 192.0).unwrap_or_else(|error| unreachable!("{error}"));
    let (count, largest) = differing(&again.png, &drawn.png);
    assert_eq!(
        count, 0,
        "the outlined SVG draws differently without the font (largest difference {largest})"
    );
}

/// How many pixels of two PNGs of one size differ by more than an eighth of a channel's range (32 of 255: above the
/// anti-aliasing of an outline drawn again, under any glyph drawn in another face), and the largest difference.
fn differing(first: &[u8], second: &[u8]) -> (usize, u8) {
    let decode = |png: &[u8]| Pixmap::decode_png(png).unwrap_or_else(|error| unreachable!("{error}"));
    let (first, second) = (decode(first), decode(second));
    assert_eq!((first.width(), first.height()), (second.width(), second.height()));
    let pairs = first.data().chunks(4).zip(second.data().chunks(4));
    let deltas: Vec<u8> = pairs
        .map(|(a, b)| a.iter().zip(b).map(|(x, y)| x.abs_diff(*y)).max().unwrap_or(0))
        .collect();
    (
        deltas.iter().filter(|&&delta| delta > 32).count(),
        deltas.iter().copied().max().unwrap_or(0),
    )
}

#[test]
fn the_png_is_drawn_at_the_resolution_asked_for() {
    let fonts = [font("courier-prime/CourierPrime-Regular.ttf")];
    for (ppi, size) in [(96.0, (96, 48)), (192.0, (192, 96)), (48.0, (48, 24))] {
        let drawn = picture(LABELLED, &fonts, ppi).unwrap_or_else(|error| unreachable!("{error}"));
        assert_eq!(png_size(&drawn.png), size, "{ppi} ppi");
    }
}

#[test]
fn a_family_not_given_falls_back_to_the_first_font_given() {
    let unknown = LABELLED.replace("Courier Prime", "No Such Family");
    let fonts = [font("courier-prime/CourierPrime-Regular.ttf")];
    let fallback = picture(&unknown, &fonts, 96.0).unwrap_or_else(|error| unreachable!("{error}"));
    let named = picture(LABELLED, &fonts, 96.0).unwrap_or_else(|error| unreachable!("{error}"));
    assert!(
        fallback.png == named.png,
        "the unknown family was not drawn in the first font"
    );
}

#[test]
fn the_same_svg_gives_the_same_bytes() {
    let fonts = [font("courier-prime/CourierPrime-Regular.ttf")];
    let first = picture(LABELLED, &fonts, 144.0);
    assert_eq!(first, picture(LABELLED, &fonts, 144.0));
}

#[test]
fn an_image_linked_by_path_is_not_read() {
    let linked = r#"<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><image href="Cargo.toml" width="10" height="10"/></svg>"#;
    let drawn = picture(linked, &[], 96.0).unwrap_or_else(|error| unreachable!("{error}"));
    assert!(!drawn.svg.contains("<image"), "{}", drawn.svg);
}

#[test]
fn what_cannot_be_drawn_is_refused_saying_why() {
    let fonts = [font("courier-prime/CourierPrime-Regular.ttf")];
    let refusals = [
        (picture("<html/>", &fonts, 96.0), "not a drawable SVG"),
        (picture("<svg", &fonts, 96.0), "not a drawable SVG"),
        (picture(LABELLED, &fonts, 0.0), "ppi must be above 0"),
        (picture(LABELLED, &fonts, 1201.0), "ppi must be above 0"),
        (picture(LABELLED, &fonts, f64::NAN), "ppi must be above 0"),
    ];
    for (refused, message) in refusals {
        assert!(
            matches!(&refused, Err(Error::Svg(found)) if found.contains(message)),
            "{message}: {refused:?}"
        );
    }
    let missing = picture(LABELLED, &[font("missing.ttf")], 96.0);
    assert!(
        matches!(&missing, Err(Error::Font(found)) if found.contains("missing.ttf")),
        "{missing:?}"
    );
}

/// The ink box is the shape's own, as shares of the picture: a 20 by 10 px rectangle at (40, 20) in a 100 by 50 px one.
#[test]
fn the_ink_of_a_picture_is_where_it_draws() {
    let svg = r##"<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50" viewBox="0 0 100 50">
<rect x="40" y="20" width="20" height="10" fill="#000000"/></svg>"##;
    let found = ink(svg).unwrap_or_else(|error| unreachable!("{error}"));
    for (got, want) in found.iter().zip([0.4, 0.4, 0.6, 0.6]) {
        assert!((got - want).abs() < 1e-6, "{found:?}");
    }
    assert_eq!(
        ink(r#"<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>"#),
        Ok([0.0; 4])
    );
    assert!(matches!(ink("not an svg"), Err(Error::Svg(_))));
}
