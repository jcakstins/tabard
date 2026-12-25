//! Any text read as a CSL style file is refused with an error or cites a fixed bibliography, never a panic.
#![no_main]

use libfuzzer_sys::fuzz_target;
use tabard::{Cite, Csl, NumberForm};

const BIBLIOGRAPHY: &str = "@article{smith2010, author = {Smith, John A. J. and Doe, Jane}, title = {The art of \
    writing}, journaltitle = {J. Sci. Commun.}, volume = {163}, pages = {51--59}, date = {2010}}";

fuzz_target!(|style: &str| {
    let group = vec![Cite {
        key: "smith2010".to_owned(),
        locator: Some("p. 4".to_owned()),
    }];
    let _ = tabard::cite(BIBLIOGRAPHY, Csl::Xml(style), NumberForm::Style, &[group]);
});
