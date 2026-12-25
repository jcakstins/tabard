//! Any text read as an SVG picture is drawn, measured and its texts laid out, or refused with an error, never a panic.
#![no_main]

use std::path::PathBuf;

use libfuzzer_sys::fuzz_target;

fuzz_target!(|svg: &str| {
    let fonts = [PathBuf::from(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../../tests/fonts/lexend/Lexend-wght.ttf"
    ))];
    let _ = tabard::ink(svg);
    let _ = tabard::svg_texts(svg, &fonts);
    let _ = tabard::picture(svg, &fonts, 96.0);
});
