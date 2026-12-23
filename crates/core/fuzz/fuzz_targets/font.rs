//! Any bytes read as a font give its characters or an error, never a panic.
#![no_main]

use libfuzzer_sys::fuzz_target;

fuzz_target!(|data: &[u8]| {
    let _ = tabard::font_characters(data);
});
