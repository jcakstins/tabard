//! `tabard::picture` through the public API: an SVG for a file without fonts.

use resvg::tiny_skia::Pixmap;
use tabard::{Error, MAX_FILTER_PRIMITIVES, MAX_FILTER_RUNS, MAX_SVG_DEPTH, ink, picture, svg_texts};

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

/// An SVG 200 px wide drawn from a 100 unit view box (a scale of 2) holding `body`.
fn scaled(body: &str) -> String {
    format!(r#"<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" viewBox="0 0 100 50">{body}</svg>"#)
}

#[test]
fn a_text_is_drawn_at_the_size_its_css_gives_it_scaled_by_the_view_box_and_every_transform() {
    let fonts = [font("courier-prime/CourierPrime-Regular.ttf")];
    // (the SVG's content, the size it is drawn at in px): the view box doubles each
    let cases = [
        (r#"<text font-size="10">a</text>"#, 20.0),
        (r#"<text style="font-size:10px">a</text>"#, 20.0),
        (r"<style>text{font-size:10px}</style><text>a</text>", 20.0),
        (r#"<style>.s{font-size:10px}</style><text class="s">a</text>"#, 20.0),
        (r#"<g font-size="10"><g><text>a</text></g></g>"#, 20.0),
        (r#"<g transform="scale(3)"><text font-size="5">a</text></g>"#, 30.0),
        (
            r#"<g transform="translate(5 5) scale(0.5)"><text font-size="20">a</text></g>"#,
            20.0,
        ),
        (r"<text>a</text>", 24.0), // no size: usvg's 12 user units
    ];
    for (body, expected) in cases {
        let found = svg_texts(&scaled(body), &fonts).unwrap_or_else(|error| unreachable!("{error}"));
        let sizes: Vec<f64> = found
            .texts
            .iter()
            .flat_map(|text| text.spans.iter().map(|span| span.size))
            .collect();
        assert!(
            sizes.len() == 1 && (sizes[0] - expected).abs() < 1e-3,
            "{body}: {sizes:?}, not {expected}"
        );
        assert!((found.width - 200.0).abs() < 1e-3, "{body}: width {}", found.width);
    }
}

#[test]
fn a_texts_family_and_ink_are_those_it_is_drawn_with() {
    let fonts = [font("courier-prime/CourierPrime-Regular.ttf")];
    let svg = scaled(
        r#"<style>text{font-family:'Courier Prime', serif}</style><text x="10" y="30" font-size="20">Hello</text>"#,
    );
    let found = svg_texts(&svg, &fonts).unwrap_or_else(|error| unreachable!("{error}"));
    let [named] = &found.texts[..] else {
        unreachable!("{:?}", found.texts)
    };
    let bare = svg_texts(&scaled(r#"<text font-size="5">No family</text>"#), &fonts)
        .unwrap_or_else(|error| unreachable!("{error}"));
    let [plain] = &bare.texts[..] else {
        unreachable!("{:?}", bare.texts)
    };
    assert_eq!(named.text, "Hello");
    assert_eq!(named.spans[0].families, ["Courier Prime", "serif"]);
    assert_eq!(
        plain.spans[0].families,
        ["Courier Prime"],
        "a text naming none is set in the first font"
    );
    // five monospace glyphs of 0.6 em (Courier Prime's advance, 1229 / 2048) at 40 px, starting at 20 px: the ink lies
    // inside the advance box 20 .. 20 + 5 * 0.6 * 40
    assert!(
        named.left >= 20.0 && named.right <= 140.0 + 1e-3,
        "{} .. {}",
        named.left,
        named.right
    );
    assert!(named.right - named.left > 100.0, "{} .. {}", named.left, named.right);
}

#[test]
fn an_svg_without_text_has_none_and_a_broken_one_is_refused() {
    let drawn =
        svg_texts(&scaled(r#"<rect width="10" height="10"/>"#), &[]).unwrap_or_else(|error| unreachable!("{error}"));
    assert_eq!(drawn.texts.len(), 0);
    assert!(matches!(svg_texts("<svg", &[]), Err(Error::Svg(_))));
}

/// An SVG whose deepest element, a rectangle, is `depth` levels down (the root is the first level).
fn nested(depth: usize) -> String {
    let groups = depth - 2;
    format!(
        r#"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">{}<rect width="1" height="1"/>{}</svg>"#,
        "<g>".repeat(groups),
        "</g>".repeat(groups)
    )
}

/// A reader of the picture that recurses (the HTML writer's, in Python) fails on a document nested a thousand deep.
#[test]
fn an_svg_nested_deeper_than_the_limit_is_refused_by_every_reader_and_one_at_it_is_drawn() {
    let at = nested(MAX_SVG_DEPTH);
    assert!(ink(&at).is_ok(), "{:?}", ink(&at));
    assert!(svg_texts(&at, &[]).is_ok());
    assert!(picture(&at, &[], 96.0).is_ok());
    let over = nested(MAX_SVG_DEPTH + 1);
    for (what, result) in [
        ("ink", ink(&over).err()),
        ("svg_texts", svg_texts(&over, &[]).err()),
        ("picture", picture(&over, &[], 96.0).err()),
    ] {
        assert!(
            matches!(&result, Some(Error::Svg(message)) if message.contains("nested")),
            "{what}: {result:?}"
        );
    }
}

/// An SVG whose one filter chains `primitives` blurs (found by fuzzing: a hundred of them took 1.3 GB in a PDF).
fn filtered(primitives: usize) -> String {
    format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><defs><filter id="f">{}</filter></defs><rect width="10" height="10" filter="url(#f)"/></svg>"##,
        r#"<feGaussianBlur stdDeviation="1"/>"#.repeat(primitives)
    )
}

/// A filter of up to the limit draws; one past it is refused by every reader, as one of the next filter is counted
/// afresh.
#[test]
fn a_filter_of_more_primitives_than_the_limit_is_refused_and_one_at_it_is_drawn() {
    let at = filtered(MAX_FILTER_PRIMITIVES);
    assert!(picture(&at, &[], 96.0).is_ok(), "{:?}", picture(&at, &[], 96.0).err());
    let two = at.replace(
        "</defs>",
        &format!(
            r#"<filter id="g">{}</filter></defs>"#,
            "<feOffset/>".repeat(MAX_FILTER_PRIMITIVES)
        ),
    );
    assert!(ink(&two).is_ok(), "{:?}", ink(&two).err());
    let over = filtered(MAX_FILTER_PRIMITIVES + 1);
    for (what, result) in [
        ("ink", ink(&over).err()),
        ("svg_texts", svg_texts(&over, &[]).err()),
        ("picture", picture(&over, &[], 96.0).err()),
    ] {
        assert!(
            matches!(&result, Some(Error::Svg(message)) if message.contains("filter")),
            "{what}: {result:?}"
        );
    }
}

/// Namespaces in XML 1.0 forbid `xmlns:p=""`; the SVG reader here accepts it and the HTML writer's (expat) refuses it with
/// a `ParseError` (found by fuzzing), so the core refuses it first.
#[test]
fn an_svg_that_undeclares_a_namespace_prefix_is_refused_by_every_reader() {
    let svg = r#"<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="" viewBox="0 0 10 10"><rect width="1" height="1"/></svg>"#;
    for (what, result) in [
        ("ink", ink(svg).err()),
        ("svg_texts", svg_texts(svg, &[]).err()),
        ("picture", picture(svg, &[], 96.0).err()),
    ] {
        assert!(
            matches!(&result, Some(Error::Svg(message)) if message.contains("prefix")),
            "{what}: {result:?}"
        );
    }
}

/// An SVG of `rects` rectangles that one filter of a single blur applies to, by attribute or by style sheet.
fn blurred_rectangles(rects: usize, by_style_sheet: bool) -> String {
    let (style, attribute) = if by_style_sheet {
        ("<style>rect { filter: url(#f) }</style>", "")
    } else {
        ("", r##" filter="url(#f)""##)
    };
    format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">{style}<defs><filter id="f"><feGaussianBlur stdDeviation="1"/></filter></defs>{}</svg>"##,
        format!(r#"<rect width="10" height="10"{attribute}/>"#).repeat(rects)
    )
}

/// Drawing a PDF runs a filter for every element it applies to (found by fuzzing: 317 blurred rectangles took 88 s):
/// the primitives of all of them are counted, wherever the filter is applied from.
#[test]
fn an_svg_that_runs_more_filter_primitives_than_the_limit_is_refused_and_one_at_it_is_drawn() {
    for by_style_sheet in [false, true] {
        let at = blurred_rectangles(MAX_FILTER_RUNS, by_style_sheet);
        assert!(ink(&at).is_ok(), "{by_style_sheet}: {:?}", ink(&at).err());
        let over = blurred_rectangles(MAX_FILTER_RUNS + 1, by_style_sheet);
        for (what, result) in [
            ("ink", ink(&over).err()),
            ("svg_texts", svg_texts(&over, &[]).err()),
            ("picture", picture(&over, &[], 96.0).err()),
        ] {
            assert!(
                matches!(&result, Some(Error::Svg(message)) if message.contains("filter primitives")),
                "{what}, by style sheet {by_style_sheet}: {result:?}"
            );
        }
    }
}
