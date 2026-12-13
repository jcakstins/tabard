//! `tabard::typeset` through the public API: a document compiled in memory with the given fonts only, its exports,
//! warnings and queries.

use std::collections::BTreeSet;
use std::fs;

use tabard::{Error, MAX_PPI, Typeset, measure, typeset};

use crate::common::font;

const COURIER: &str = "courier-prime/CourierPrime-Regular.ttf";

/// `source` as the one file `main.typ`, typeset with the test fonts `fonts`.
fn compiled_with(source: &str, fonts: &[&str]) -> Result<Typeset, Error> {
    let files = [("main.typ".to_owned(), source.as_bytes().to_vec())];
    typeset(
        "main.typ",
        files,
        &fonts.iter().map(|name| font(name)).collect::<Vec<_>>(),
    )
}

/// `source` typeset with Courier Prime, which a test source sets as its font.
fn compiled(source: &str) -> Typeset {
    compiled_with(source, &[COURIER]).unwrap_or_else(|error| unreachable!("{error}"))
}

/// `body` set in Courier Prime.
fn in_courier(body: &str) -> String {
    format!("#set text(font: \"Courier Prime\")\n{body}")
}

/// The PostScript name of the test font `name`, read from its `name` table.
fn postscript_name(name: &str) -> String {
    let data = fs::read(font(name)).unwrap_or_else(|error| unreachable!("{error}"));
    let face = ttf_parser::Face::parse(&data, 0).unwrap_or_else(|error| unreachable!("{error}"));
    face.names()
        .into_iter()
        .filter(|entry| entry.name_id == ttf_parser::name_id::POST_SCRIPT_NAME)
        .find_map(|entry| entry.to_string())
        .unwrap_or_else(|| unreachable!("{name} has no PostScript name"))
}

/// The fonts a PDF embeds: each `/BaseFont` name, without the `ABCDEF+` tag of a subset. A raw scan of the file,
/// which holds its font dictionaries uncompressed.
fn embedded_fonts(pdf: &[u8]) -> BTreeSet<String> {
    let text = String::from_utf8_lossy(pdf);
    text.split("/BaseFont/")
        .skip(1)
        .map(|rest| {
            let name: String = rest
                .chars()
                .take_while(|c| !c.is_whitespace() && !"/<>[]()".contains(*c))
                .collect();
            match name.split_once('+') {
                Some((tag, base)) if tag.len() == 6 && tag.chars().all(|c| c.is_ascii_uppercase()) => base.to_owned(),
                _ => name,
            }
        })
        .collect()
}

/// The number of page objects in a PDF (`/Type/Page`, not `/Pages`).
fn pdf_pages(pdf: &[u8]) -> usize {
    let text = String::from_utf8_lossy(pdf);
    text.split("/Type/Page")
        .skip(1)
        .filter(|rest| !rest.starts_with('s'))
        .count()
}

#[test]
fn every_export_has_one_page_per_page_of_the_source() {
    for breaks in [0, 1, 4] {
        let document = compiled(&in_courier(&format!("{}last", "a page\n#pagebreak()\n".repeat(breaks))));
        let pdf = document.pdf().unwrap_or_else(|error| unreachable!("{error}"));
        assert!(pdf.starts_with(b"%PDF-"));
        let expected = breaks + 1;
        assert_eq!(document.pages(), expected);
        assert_eq!(pdf_pages(&pdf), expected, "PDF page objects");
        assert_eq!(document.png(36.0).map(|pages| pages.len()), Ok(expected));
        assert_eq!(document.svg().len(), expected);
    }
}

#[test]
fn the_same_source_gives_the_same_bytes() {
    let source = in_courier("= Title\nSome *text* and a table:\n#table(columns: 2, [a], [b])\n#pagebreak()\nMore.");
    let exports = || {
        // a cold start each time: Typst's process-wide cache would otherwise hand the second run the first one's work
        typst::comemo::evict(0);
        let document = compiled(&source);
        (document.pdf(), document.png(72.0), document.svg())
    };
    let first = exports();
    assert!(first.0.as_ref().is_ok_and(|pdf| !pdf.is_empty()));
    assert!(first == exports(), "a second run gave other bytes");
}

#[test]
fn there_is_no_clock() {
    let refused = compiled_with(&in_courier("#datetime.today().display()"), &[COURIER]);
    assert!(
        matches!(&refused, Err(Error::Typeset(message)) if message.contains("current date")),
        "{:?}",
        refused.err()
    );
}

#[test]
fn a_pdf_embeds_only_the_given_fonts() {
    let courier = postscript_name(COURIER);
    let lexend = postscript_name("lexend/Lexend-wght.ttf");
    let fonts = [COURIER, "lexend/Lexend-wght.ttf"];
    let rows = [
        ("one family", in_courier("Hello"), BTreeSet::from([courier.clone()])),
        (
            "two families",
            in_courier("Hello #text(font: \"Lexend\")[there]"),
            BTreeSet::from([courier.clone(), lexend]),
        ),
    ];
    for (name, source, expected) in rows {
        let pdf = compiled_with(&source, &fonts).and_then(|document| document.pdf());
        assert_eq!(pdf.map(|pdf| embedded_fonts(&pdf)), Ok(expected), "{name}");
    }
}

#[test]
fn svg_text_in_an_unknown_family_falls_back_to_a_given_font_not_a_built_in_one() {
    // the page holds no text but the picture's: its one font can only come from the picture, which falls back to the
    // document's font (Typst looks there after the picture's own families)
    let svg = "<svg xmlns='http://www.w3.org/2000/svg' width='200' height='40'>\
               <text x='0' y='30' font-family='Nowhere Sans'>Fallback</text></svg>";
    let document = compiled(&in_courier(&format!("#image(bytes(\"{svg}\"), format: \"svg\")")));
    let pdf = document.pdf().unwrap_or_else(|error| unreachable!("{error}"));
    assert_eq!(embedded_fonts(&pdf), BTreeSet::from([postscript_name(COURIER)]));
}

#[test]
fn a_clean_source_has_no_warnings_and_an_unknown_family_warns() {
    assert_eq!(compiled(&in_courier("Hello")).warnings(), [] as [&str; 0]);
    let warned = compiled("#set text(font: \"Nowhere Sans\")\nHello");
    assert_eq!(warned.warnings().len(), 1, "{:?}", warned.warnings());
    assert!(
        warned.warnings()[0].contains("unknown font family: nowhere sans"),
        "{:?}",
        warned.warnings()
    );
}

#[test]
fn a_refusal_names_the_place_and_the_cause() {
    let rows = [
        ("a syntax error", "Fine.\n#let x = ", "main.typ:2:"),
        ("a missing file", "#read(\"other.txt\")", "other.txt"),
        ("a package", "#import \"@preview/example:0.1.0\": *", "example"),
    ];
    for (name, source, named) in rows {
        let refused = compiled_with(source, &[COURIER]);
        assert!(
            matches!(&refused, Err(Error::Typeset(message)) if message.contains(named)),
            "{name}: {:?}",
            refused.err()
        );
    }
}

#[test]
fn a_font_file_that_cannot_be_used_is_refused_naming_it() {
    for name in ["missing.ttf", "courier-prime/OFL.txt"] {
        let refused = compiled_with(&in_courier("Hello"), &[name]);
        assert!(
            matches!(&refused, Err(Error::Font(message)) if message.contains(name)),
            "{name}: {:?}",
            refused.err()
        );
    }
}

#[test]
fn a_query_reads_the_laid_out_document_as_json() {
    let document = compiled(&in_courier(
        "#metadata((slide: 1)) <mark>\nFirst\n#pagebreak()\n#metadata((slide: 2)) <mark>\nSecond",
    ));
    let rows = [
        (
            "query(<mark>).map(m => (m.value.slide, m.location().page()))",
            "[[1,1],[2,2]]",
        ),
        ("query(<mark>).len()", "2"),
        ("query(<nowhere>)", "[]"),
    ];
    for (expression, expected) in rows {
        assert_eq!(document.query(expression).as_deref(), Ok(expected), "{expression}");
    }
}

#[test]
fn a_query_reads_what_the_document_measured() {
    // how a template records a size it needs: `measure` in context, kept as metadata, read back by a query
    let document = compiled(&in_courier(
        "#context [#metadata(measure(text(size: 10pt, \"MM\")).width.pt()) <width>]",
    ));
    let recorded = document
        .query("query(<width>).first().value")
        .map(|json| json.parse::<f64>());
    let texts = [("MM".to_owned(), "Courier Prime".to_owned(), 10.0, 400)];
    let measured = measure(&texts, &[font(COURIER)]).map(|sizes| sizes[0].0);
    assert!(
        matches!((&recorded, &measured), (Ok(Ok(a)), Ok(b)) if (a - b).abs() < 1e-9 && *a > 0.0),
        "{recorded:?} {measured:?}"
    );
}

#[test]
fn a_query_that_does_not_evaluate_is_refused_naming_it() {
    let refused = compiled(&in_courier("Hi")).query("nowhere(1)");
    assert!(
        matches!(&refused, Err(Error::Typeset(message)) if message.contains("nowhere(1)")),
        "{refused:?}"
    );
}

#[test]
fn a_png_has_the_pixels_its_resolution_asks_for() {
    // a page one inch wide: as many pixels across as pixels per inch (a PNG's width is bytes 16..20 of the file)
    let document = compiled(&in_courier("#set page(width: 1in, height: 2in)\nHi"));
    for ppi in [36.0, 150.0, MAX_PPI] {
        let pages = document.png(ppi).unwrap_or_else(|error| unreachable!("{error}"));
        let width = u32::from_be_bytes([pages[0][16], pages[0][17], pages[0][18], pages[0][19]]);
        // a PDF reader rounds a page's size: a pixel either way
        assert!((f64::from(width) - ppi).abs() <= 1.0, "{ppi} ppi gave {width} pixels");
    }
}

#[test]
fn the_png_pages_are_the_pdfs_drawn() {
    // what the PDF shows is what the PNG shows: the same pixels as drawing the PDF's bytes (`preview`), the reader
    // that drew a chart's glyphs right where Typst's own renderer did not
    let document = compiled(&in_courier("#set page(width: 3in, height: 1in)\ntoken"));
    let pdf = document.pdf().unwrap_or_else(|error| unreachable!("{error}"));
    let from_pdf = tabard::preview(&pdf, 144.0).unwrap_or_else(|error| unreachable!("{error}"));
    let pages = document.png(144.0).unwrap_or_else(|error| unreachable!("{error}"));
    assert!(pages == from_pdf, "the PNG pages differ from the PDF drawn");
}

#[test]
fn a_resolution_outside_the_range_is_refused() {
    let document = compiled(&in_courier("Hi"));
    for ppi in [0.0, -72.0, f64::NAN, f64::INFINITY, MAX_PPI + 1.0] {
        assert!(
            matches!(document.png(ppi), Err(Error::Typeset(message)) if message.contains("ppi")),
            "{ppi}"
        );
    }
}
