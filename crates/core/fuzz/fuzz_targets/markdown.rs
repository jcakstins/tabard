//! Any text is parsed to a tree or refused with an error, never a panic.
#![no_main]

use libfuzzer_sys::fuzz_target;

fuzz_target!(|text: &str| {
    let _ = tabard::parse_markdown(text);
});
