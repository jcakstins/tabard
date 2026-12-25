//! Any bytes read as a PDF are drawn as pages or refused with an error, never a panic.
#![no_main]

use libfuzzer_sys::fuzz_target;

fuzz_target!(|data: &[u8]| {
    let _ = tabard::preview(data, 24.0);
});
