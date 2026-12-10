//! `tabard::measure` through the public API. The oracle reads the font's own tables (advance widths, cap height,
//! units per em) with `ttf-parser`, and shares no shaping code with Typst.

use std::fs;

use proptest::prelude::*;
use tabard::{Error, measure};

use crate::common::font;

const COURIER: &str = "courier-prime/CourierPrime-Regular.ttf";
const LEXEND: &str = "lexend/Lexend-wght.ttf";

/// One text measured with the test fonts: (width, height) in points.
fn measured(text: &str, family: &str, size: f64, weight: u16) -> (f64, f64) {
    let texts = [(text.to_owned(), family.to_owned(), size, weight)];
    match measure(&texts, &[font(COURIER), font(LEXEND)]).as_deref() {
        Ok([size]) => *size,
        other => unreachable!("{other:?}"),
    }
}

/// Facts from a font's tables: the advance width of each character of `text` and the cap height, in font units, and
/// the units per em.
fn table_facts(name: &str, text: &str) -> (Vec<u16>, i16, u16) {
    let data = fs::read(font(name)).unwrap_or_else(|error| unreachable!("{error}"));
    let face = ttf_parser::Face::parse(&data, 0).unwrap_or_else(|error| unreachable!("{error}"));
    let advances = text
        .chars()
        .map(|c| face.glyph_index(c).and_then(|glyph| face.glyph_hor_advance(glyph)))
        .map(|advance| advance.unwrap_or_else(|| unreachable!("{name} has no advance in {text}")))
        .collect();
    let cap_height = face
        .capital_height()
        .unwrap_or_else(|| unreachable!("{name} has no cap height"));
    (advances, cap_height, face.units_per_em())
}

/// Within a millionth of a point: Typst rounds lengths in its own arithmetic.
fn close(a: f64, b: f64) -> bool {
    (a - b).abs() < 1e-6 * a.abs().max(1.0)
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(64))]

    // A monospaced font without kerning: n letters are n advances wide, and as tall as the cap height (Typst's
    // default text box: cap height to baseline), at any size
    #[test]
    fn a_monospaced_line_is_its_advances_wide_and_cap_height_tall(
        text in "[A-Za-z]{1,200}",
        size in 1.0_f64..200.0,
    ) {
        let (advances, cap_height, units) = table_facts(COURIER, &text);
        let units = f64::from(units);
        let width: f64 = advances.iter().map(|&advance| f64::from(advance) * size / units).sum();
        let (measured_width, measured_height) = measured(&text, "Courier Prime", size, 400);
        prop_assert!(close(measured_width, width), "{measured_width} against {width}");
        prop_assert!(close(measured_height, f64::from(cap_height) * size / units), "height {measured_height}");
    }

    #[test]
    fn twice_the_size_is_twice_the_width(text in "[A-Za-z ,.]{1,40}[A-Za-z]", size in 1.0_f64..100.0) {
        let (single, _) = measured(&text, "Lexend", size, 400);
        let (double, _) = measured(&text, "Lexend", 2.0 * size, 400);
        prop_assert!(close(double, 2.0 * single), "{double} against 2 × {single}");
    }
}

#[test]
fn a_kerning_pair_is_narrower_than_its_advances() {
    let (advances, _, units) = table_facts(LEXEND, "AV");
    let unkerned: f64 = advances
        .iter()
        .map(|&advance| f64::from(advance) * 100.0 / f64::from(units))
        .sum();
    let (kerned, _) = measured("AV", "Lexend", 100.0, 400);
    assert!(kerned < unkerned - 1.0, "{kerned} against {unkerned}");
}

#[test]
fn bold_is_wider_than_regular_in_a_variable_font() {
    let (regular, _) = measured("Quarterly review", "Lexend", 12.0, 400);
    let (bold, _) = measured("Quarterly review", "Lexend", 12.0, 700);
    assert!(bold > regular, "{bold} against {regular}");
}

#[test]
fn every_text_is_measured_in_order() {
    let texts = [
        ("MMMM".to_owned(), "Courier Prime".to_owned(), 10.0, 400),
        ("M".to_owned(), "Courier Prime".to_owned(), 10.0, 400),
    ];
    let sizes = measure(&texts, &[font(COURIER)]).unwrap_or_else(|error| unreachable!("{error}"));
    assert_eq!(sizes.len(), 2);
    assert!(close(sizes[0].0, 4.0 * sizes[1].0), "{sizes:?}");
    assert_eq!(measure(&[], &[font(COURIER)]), Ok(vec![]));
}

#[test]
fn a_family_not_among_the_fonts_or_a_bad_size_is_refused_naming_it() {
    let rows = [
        ("an unknown family", "Nowhere Sans", 10.0, "nowhere sans"),
        ("a zero size", "Courier Prime", 0.0, "size"),
        ("a negative size", "Courier Prime", -3.0, "size"),
        ("a size that is not a number", "Courier Prime", f64::NAN, "size"),
    ];
    for (name, family, size, named) in rows {
        let texts = [("Hello".to_owned(), family.to_owned(), size, 400)];
        let refused = measure(&texts, &[font(COURIER)]);
        assert!(
            matches!(&refused, Err(Error::Typeset(message)) if message.contains(named)),
            "{name}: {refused:?}"
        );
    }
}
