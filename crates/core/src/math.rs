//! Equations in Typst's own math syntax, checked before Typst sees them and drawn by Typst.
//!
//! This is the one place text a user wrote is evaluated, and only in math mode, from a fixed template, the source passed
//! as data. A source is first refused unless every part of it is plain maths: no `#` (no code), only syntax a formula
//! is made of, and only names the math library defines (so `read("document.json")` or `image("a.png")` inside `$..$` is
//! a name that is not maths, and is refused).

use std::path::PathBuf;

use typst::syntax::{SyntaxKind, SyntaxNode, parse_math};
use typst::{Library, LibraryExt};

use crate::error::guarded;
use crate::{Error, typeset};

/// The longest source of one equation, in bytes. A formula in a paper is a few hundred; this bounds the work and the
/// depth Typst's parser, layout and drawing recurse to on hostile input.
pub const MAX_MATH_BYTES: usize = 4096;

/// How deep brackets may nest in an equation (`((((x))))`): a formula's are a handful; Typst's own parser stops at 256.
const MAX_MATH_NESTING: usize = 32;

/// The document [`equations`] compiles: the sources are JSON data, evaluated as maths and nothing else, one page, as
/// large as its equation, each.
const EQUATIONS: &str = r#"#let d = json("equations.json")
#set page(width: auto, height: auto, margin: 0pt, fill: none)
#set text(size: d.size * 1pt, fill: rgb(d.ink))
#show math.equation: set text(font: d.font)
#for (i, e) in d.items.enumerate() {
  if i > 0 { pagebreak() }
  math.equation(eval(e.source, mode: "math"), block: e.display)
}
"#;

/// Whether `source` is an equation tabard draws: Typst math syntax, in at most [`MAX_MATH_BYTES`] bytes.
///
/// Promises: a source with `#` (code), with brackets nested deeper than 32, with a syntax error, with syntax a formula
/// is not made of, or with a name the math library does not define (a multi-letter word is a name: write it as a
/// string, `"speed"`) is refused, so Typst never evaluates anything but maths.
///
/// # Errors
///
/// [`Error::Math`] naming what is wrong, and where for a syntax error.
pub fn check_math(source: &str) -> Result<(), Error> {
    if source.len() > MAX_MATH_BYTES {
        return Err(Error::Math(format!(
            "an equation of {} bytes: at most {MAX_MATH_BYTES}",
            source.len()
        )));
    }
    if source.contains('#') {
        return Err(Error::Math(format!(
            "{source:?}: `#` starts code, and an equation is Typst math syntax only"
        )));
    }
    if nesting(source) > MAX_MATH_NESTING {
        return Err(Error::Math(format!(
            "an equation with brackets nested more than {MAX_MATH_NESTING} deep"
        )));
    }
    guarded("reading the equation", || {
        let tree = parse_math(source);
        if let Some(error) = tree.errors_and_warnings().0.first() {
            return Err(Error::Math(format!("{source:?}: {}", error.message)));
        }
        walk(&tree, &Library::default(), source)
    })
}

/// Draws each `(source, display)` as an SVG of its own, as large as the equation, `display` for an equation set on its
/// own line (fractions and sums at full size) and not within a line of text, in `font` (a family among `fonts`, one
/// with an OpenType MATH table) at `size` points, in the colour `ink` (`#rrggbb`).
///
/// # Errors
///
/// [`Error::Math`] for a source [`check_math`] refuses, naming it; [`Error::Typeset`] when Typst cannot draw it (a
/// family without math) or `size` is not above 0; [`Error::Font`] naming a font file that cannot be read.
pub fn equations(
    items: &[(String, bool)],
    font: &str,
    size: f64,
    ink: &str,
    fonts: &[PathBuf],
) -> Result<Vec<String>, Error> {
    if !(size > 0.0 && size.is_finite()) {
        return Err(Error::Typeset(format!("the size of an equation must be above 0 points, not {size}")));
    }
    if items.is_empty() {
        return Ok(Vec::new());
    }
    for (source, _) in items {
        check_math(source)?;
    }
    let items: Vec<_> = items
        .iter()
        .map(|(source, display)| serde_json::json!({"source": source, "display": display}))
        .collect();
    let data = serde_json::json!({"font": font, "size": size, "ink": ink, "items": items});
    let files = [
        ("equations.typ".to_owned(), EQUATIONS.as_bytes().to_vec()),
        ("equations.json".to_owned(), data.to_string().into_bytes()),
    ];
    guarded("drawing equations", || {
        let document = typeset::typeset("equations.typ", files, fonts)?;
        if !document.warnings().is_empty() {
            return Err(Error::Math(document.warnings().join("\n")));
        }
        Ok(document.svg())
    })
}

/// How deep the brackets of `source` nest, leaving out what a string holds.
fn nesting(source: &str) -> usize {
    let (mut depth, mut deepest, mut in_string, mut escaped) = (0_usize, 0_usize, false, false);
    for c in source.chars() {
        match c {
            _ if escaped => escaped = false,
            '\\' => escaped = true,
            '"' => in_string = !in_string,
            '(' | '[' | '{' if !in_string => {
                depth += 1;
                deepest = deepest.max(depth);
            }
            ')' | ']' | '}' if !in_string => depth = depth.saturating_sub(1),
            _ => {}
        }
    }
    deepest
}

/// Whether `kind` is a part a formula is made of. Everything else (code, headings, labels, `$`) is refused.
fn is_maths(kind: SyntaxKind) -> bool {
    use SyntaxKind::{
        Args, Auto, Bool, Colon, Comma, Dot, Escape, Float, Ident, Int, Linebreak, Math, MathAlignPoint, MathArgs,
        MathAttach, MathCall, MathDelimited, MathFieldAccess, MathFrac, MathIdent, MathPrimes, MathRoot,
        MathShorthand, MathText, Named, None, Numeric, Semicolon, Shorthand, Space, Spread, Str,
    };
    matches!(
        kind,
        Math | MathText
            | MathIdent
            | MathFieldAccess
            | MathShorthand
            | MathAlignPoint
            | MathCall
            | MathArgs
            | MathDelimited
            | MathAttach
            | MathPrimes
            | MathFrac
            | MathRoot
            | Space
            | Linebreak
            | Escape
            | Shorthand
            | Str
            | Int
            | Float
            | Numeric
            | Bool
            | None
            | Auto
            | Named
            | Spread
            | Args
            | Ident
            | Dot
            | Comma
            | Semicolon
            | Colon
    ) || kind.is_grouping()
        || matches!(
            kind,
            SyntaxKind::Underscore | SyntaxKind::Hat | SyntaxKind::Slash | SyntaxKind::Root | SyntaxKind::Bang
        )
}

/// Refuses the first part of `node` that is not maths: a kind a formula is not made of, or a name the math library
/// does not define.
fn walk(node: &SyntaxNode, library: &Library, source: &str) -> Result<(), Error> {
    let kind = node.kind();
    if !is_maths(kind) {
        return Err(Error::Math(format!(
            "{source:?}: {kind:?} ({:?}) is not part of an equation",
            node.full_text()
        )));
    }
    if kind == SyntaxKind::MathFieldAccess {
        // `arrow.r`: only the base names something; `r` is a field of it
        return node.children().next().map_or(Ok(()), |base| walk(base, library, source));
    }
    if kind == SyntaxKind::MathIdent {
        let name = node.leaf_text();
        if library.math.scope().get(name).is_none() {
            return Err(Error::Math(format!(
                "{source:?}: {name} is not a math name (write a word as a string, \"{name}\", or a name Typst math defines: https://typst.app/docs/reference/math/)"
            )));
        }
    }
    node.children().try_for_each(|child| walk(child, library, source))
}

/// The document [`mathml`] compiles for Typst's HTML target.
const MATHML: &str = r#"#let d = json("equations.json")
#for e in d.items {
  math.equation(eval(e.source, mode: "math"), block: e.display)
}
"#;

/// Equations as MathML, with the style sheet that lays out what browsers leave to it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Mathml {
    /// The CSS Typst gives MathML (tables, fractions, accents), for the page's `<style>`: once for all equations.
    pub style: String,
    /// One `<math>` element per equation, in order; `display="block"` for a display equation.
    pub equations: Vec<String>,
}

/// Each `(source, display)` as a MathML element, drawn by Typst's HTML target.
///
/// # Errors
///
/// [`Error::Math`] for a source [`check_math`] refuses, naming it; [`Error::Typeset`] when Typst cannot export it.
pub fn mathml(items: &[(String, bool)], fonts: &[PathBuf]) -> Result<Mathml, Error> {
    for (source, _) in items {
        check_math(source)?;
    }
    let listed: Vec<_> = items
        .iter()
        .map(|(source, display)| serde_json::json!({"source": source, "display": display}))
        .collect();
    let data = serde_json::json!({"items": listed});
    let files = [
        ("equations.typ".to_owned(), MATHML.as_bytes().to_vec()),
        ("equations.json".to_owned(), data.to_string().into_bytes()),
    ];
    let html = guarded("drawing equations", || typeset::html("equations.typ", files, fonts))?;
    let style = between(&html, "<style>", "</style>").unwrap_or_default().to_owned();
    let mut equations = Vec::new();
    let mut rest = html.split_once("<body>").map_or("", |(_, body)| body);
    while let Some(start) = rest.find("<math") {
        let end = rest[start..]
            .find("</math>")
            .map(|end| start + end + "</math>".len())
            .ok_or_else(|| Error::Typeset("an equation's MathML does not end".to_owned()))?;
        equations.push(rest[start..end].to_owned());
        rest = &rest[end..];
    }
    if equations.len() != items.len() {
        return Err(Error::Typeset(format!(
            "{} equations drawn as MathML, {} asked",
            equations.len(),
            items.len()
        )));
    }
    Ok(Mathml { style, equations })
}

/// The text of `text` between the first `from` and the next `to` after it.
fn between<'a>(text: &'a str, from: &str, to: &str) -> Option<&'a str> {
    let (_, after) = text.split_once(from)?;
    after.split_once(to).map(|(inside, _)| inside)
}
