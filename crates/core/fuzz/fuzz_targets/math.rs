//! Any text read as an equation is refused with an error or drawn and exported as MathML, never a panic.
#![no_main]

use std::path::PathBuf;

use libfuzzer_sys::fuzz_target;

fuzz_target!(|source: &str| {
    if tabard::check_math(source).is_ok() {
        let fonts = [PathBuf::from(concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/../../../tests/fonts/stix/STIXTwoMath-Regular.otf"
        ))];
        let items = [(source.to_owned(), false), (source.to_owned(), true)];
        let _ = tabard::equations(&items, "STIX Two Math", 11.0, "#000000", (0.5, 0.5), &fonts);
        let _ = tabard::mathml(&items, &fonts);
    }
});
