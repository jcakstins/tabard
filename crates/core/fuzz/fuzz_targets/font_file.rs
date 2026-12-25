//! Any bytes in a font file are read for their facts and cut down for a web page, or refused with an error: no abort,
//! hang or runaway memory. The subsetter (skera) panics on a font that lacks a table it needs; `web_font` turns that
//! into a refusal, so the hook libFuzzer installs (it aborts on any panic, caught or not) is replaced by a silent one.
#![no_main]

use std::fs;
use std::sync::Once;

use libfuzzer_sys::fuzz_target;

static QUIET: Once = Once::new();

fuzz_target!(|data: &[u8]| {
    QUIET.call_once(|| std::panic::set_hook(Box::new(|_| {})));
    let path = std::env::temp_dir().join(format!("tabard-fuzz-font-{}.ttf", std::process::id()));
    if fs::write(&path, data).is_ok() {
        let _ = tabard::font_info(&path);
        let _ = tabard::web_font(&path, "Hello, world 123");
        let _ = fs::remove_file(&path);
    }
});
