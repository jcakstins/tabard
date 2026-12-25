//! The core of tabard: its logic, in pure Rust. No Python, no numpy, safe code: the `tabard-python` crate binds
//! it to the Python package, where `tabard.engine` is its only caller.
//!
//! The engine: [`typeset`] (Typst, in memory, with the given fonts only; [`measure`] shapes text the same way),
//! [`parse_markdown`], [`font_info`], [`picture`] (an SVG for a file without fonts), [`gif()`] (SVG frames as an
//! animated GIF) and [`preview`] (a PDF's pages as PNGs).

#![forbid(unsafe_code)]

mod animation;
mod citations;
mod error;
mod fonts;
mod latex;
mod markdown;
mod math;
mod picture;
mod preview;
mod typeset;

pub use animation::gif;
pub use citations::{
    Cite, Cited, Csl, MAX_CITATION_BYTES, MAX_CSL_ATTRIBUTES, MAX_STRING_DEPTH, NumberForm, Piece, Reference, Script,
    bibliography_keys, citation_styles, cite,
};
pub use error::Error;
pub use fonts::{FontInfo, font_characters, font_info, installed, uncovered, web_font};
pub use markdown::{Attr, Node, inline_maths, parse_markdown};
pub use math::{MAX_MATH_BYTES, Mathml, check_math, equations, mathml};
pub use picture::{
    MAX_FILTER_PRIMITIVES, MAX_FILTER_RUNS, MAX_SVG_DEPTH, Picture, SvgSpan, SvgText, SvgTexts, ink, picture, svg_texts,
};
pub use preview::preview;
pub use typeset::{MAX_PPI, Typeset, measure, typeset};
