//! Any text read as a BibLaTeX bibliography is refused with an error or cited in a bundled style, never a panic.
#![no_main]

use libfuzzer_sys::fuzz_target;
use tabard::{Cite, Csl, NumberForm};

fuzz_target!(|text: &str| {
    if let Ok(keys) = tabard::bibliography_keys(text) {
        let group: Vec<Cite> = keys
            .into_iter()
            .take(8)
            .map(|key| Cite { key, locator: None })
            .collect();
        let _ = tabard::cite(text, Csl::Named("apa"), NumberForm::Style, &[group]);
    }
});
