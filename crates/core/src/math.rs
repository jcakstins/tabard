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
  let maths = math.equation(eval(e.source, mode: "math"), block: e.display)
  // an inline equation's box ends at its baseline and cap height: room round it keeps a subscript, a bracket's foot
  if e.display { maths } else { box(inset: (x: d.pad.at(0) * d.size * 1pt, y: d.pad.at(1) * d.size * 1pt), maths) }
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
    check(source).map_err(|error| match error {
        Error::Math(message) => Error::Math(explained(source, message)),
        other => other,
    })
}

/// What a LaTeX writer types, and Typst's form of it, for the commands that need more than their name.
const LATEX_FORMS: [(&str, &str); 14] = [
    ("frac", "frac(a, b), or a/b"),
    ("sqrt", "sqrt(x)"),
    ("cdot", "dot.op"),
    ("infty", "infinity"),
    ("leq", "<="),
    ("geq", ">="),
    ("neq", "!="),
    ("int", "integral_a^b"),
    ("sum", "sum_(i=1)^n"),
    ("mathrm", "upright(x)"),
    ("mathbf", "bold(x)"),
    ("text", "\"a string\""),
    ("left", "(...) with no \\left or \\right: brackets size themselves"),
    ("right", "(...) with no \\left or \\right: brackets size themselves"),
];

/// `message` for a refusal of `source`, said for a LaTeX writer when `source` is LaTeX: Typst math is the syntax, and
/// the first command's Typst form where there is one; and for a script with no base (`10$^4$` leaves `^4` in the
/// dollars).
fn explained(source: &str, message: String) -> String {
    if let Some(command) = latex_command(source) {
        let form = match LATEX_FORMS.iter().find(|(name, _)| *name == command) {
            Some((_, typst)) => format!("write `\\{command}` as `{typst}`"),
            None if crate::latex::is_symbol(&command) => format!("write `\\{command}` as `{command}`"),
            None => "no backslash: a symbol is its name (`sigma`), a function takes parentheses (`sqrt(x)`)".to_owned(),
        };
        return format!(
            "{source:?}: this is LaTeX, and tabard's maths is Typst math (https://typst.app/docs/reference/math/): {form}"
        );
    }
    if source.trim_start().starts_with(['^', '_']) {
        return format!(
            "{message} (a superscript or subscript needs its base before it in the maths: `10^4`, and `10$^4$` leaves it outside)"
        );
    }
    message
}

/// The name of the first LaTeX command in `source`: a backslash and letters, but not `\u{..}` (a character by its code)
/// and not `\\` (a line break). Typst math reads `\cdot` as an escaped `c` and the name `dot`, and draws it wrong.
fn latex_command(source: &str) -> Option<String> {
    let mut rest = source;
    while let Some((_, after)) = rest.split_once('\\') {
        let name: String = after.chars().take_while(char::is_ascii_alphabetic).collect();
        if !(name.is_empty() || name == "u" && after[1..].starts_with('{')) {
            return Some(name);
        }
        rest = after.strip_prefix('\\').unwrap_or(after);
    }
    None
}

fn check(source: &str) -> Result<(), Error> {
    if latex_command(source).is_some() {
        return Err(Error::Math(format!("{source:?}: LaTeX")));
    }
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
        walk(&tree, &Library::default(), source)?;
        evaluates(source)
    })
}

/// The document [`evaluates`] compiles: the source evaluated as maths and nothing laid out, so it needs no font.
const EVALUATE: &str = r#"#let d = json("equations.json")
#let _ = eval(d.source, mode: "math")
"#;

/// The file [`EVALUATE`] is: its place in a diagnostic says nothing to the author of an equation.
const EVALUATE_FILE: &str = "evaluate.typ";

/// Whether Typst evaluates the (already checked) `source`: a call with the wrong arguments (`sqrt(x, 3)`, `frac(a)`) is
/// valid syntax and a name of the math library, and fails only when it is evaluated.
fn evaluates(source: &str) -> Result<(), Error> {
    let files = [
        (EVALUATE_FILE.to_owned(), EVALUATE.as_bytes().to_vec()),
        (
            "equations.json".to_owned(),
            serde_json::json!({ "source": source }).to_string().into_bytes(),
        ),
    ];
    match typeset::typeset(EVALUATE_FILE, files, &[]) {
        Ok(_) => Ok(()),
        Err(Error::Typeset(diagnostics)) => {
            let place = format!("{EVALUATE_FILE}:");
            let said: Vec<_> = diagnostics
                .lines()
                .map(|line| match line.strip_prefix(&place) {
                    Some(rest) => rest.split_once(": ").map_or(rest, |(_, message)| message),
                    None => line,
                })
                .collect();
            let hint = if source.contains("sqrt(") && diagnostics.contains("unexpected argument") {
                " (the nth root is `root(n, x)`: `root(3, x)` is the cube root)"
            } else {
                ""
            };
            Err(Error::Math(format!("{source:?}: {}{hint}", said.join("; "))))
        }
        Err(other) => Err(other),
    }
}

/// Draws each `(source, display)` as an SVG of its own, as large as the equation, `display` for an equation set on its
/// own line (fractions and sums at full size) and not within a line of text, in `font` (a family among `fonts`, one
/// with an OpenType MATH table) at `size` points, in the colour `ink` (`#rrggbb`). An inline equation (not `display`) is
/// drawn with `pad` (across, down) ems of room round it: Typst's box for it ends at the baseline and the cap height, which
/// would cut a subscript, a bracket's foot or an accent off the picture.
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
    pad: (f64, f64),
    fonts: &[PathBuf],
) -> Result<Vec<String>, Error> {
    if !(size > 0.0 && size.is_finite()) {
        return Err(Error::Typeset(format!(
            "the size of an equation must be above 0 points, not {size}"
        )));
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
    let data = serde_json::json!({"font": font, "size": size, "ink": ink, "pad": [pad.0, pad.1], "items": items});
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
        MathAttach, MathCall, MathDelimited, MathFieldAccess, MathFrac, MathIdent, MathPrimes, MathRoot, MathShorthand,
        MathText, Named, None, Numeric, Semicolon, Shorthand, Space, Spread, Str,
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
    if kind == SyntaxKind::MathCall
        && node
            .children()
            .next()
            .is_some_and(|callee| callee.kind() == SyntaxKind::MathIdent && callee.leaf_text() == "bar")
    {
        // in Typst `bar` is the vertical bar `|`, and no accent: a LaTeX writer's `\bar{x}` would print `|x`
        return Err(Error::Math(format!(
            "{source:?}: `bar` is the vertical bar `|`, not an accent: the bar over x is `macron(x)` or `overline(x)`"
        )));
    }
    if kind == SyntaxKind::MathFieldAccess {
        // `arrow.r`: only the base names something; `r` is a field of it
        return node
            .children()
            .next()
            .map_or(Ok(()), |base| walk(base, library, source));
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

/// Equations as `MathML`, with the style sheet that lays out what browsers leave to it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Mathml {
    /// The CSS Typst gives `MathML` (tables, fractions, accents), for the page's `<style>`: once for all equations.
    pub style: String,
    /// One `<math>` element per equation, in order; `display="block"` for a display equation. None for an equation
    /// Typst's `MathML` export cannot carry (it warns: an overline, an underline, a cancelled term, a skewed fraction),
    /// which a browser would show without that part: the caller draws it as a picture ([`equations`]).
    pub equations: Vec<Option<String>>,
}

/// Each `(source, display)` as a `MathML` element, drawn by Typst's HTML target.
///
/// # Errors
///
/// [`Error::Math`] for a source [`check_math`] refuses, naming it; [`Error::Typeset`] when Typst cannot export it.
pub fn mathml(items: &[(String, bool)], fonts: &[PathBuf]) -> Result<Mathml, Error> {
    for (source, _) in items {
        check_math(source)?;
    }
    let (html, ignored) = html_of(items, fonts)?;
    let style = between(&html, "<style>", "</style>").unwrap_or_default().to_owned();
    let all = elements(&html);
    let equations = if ignored.is_empty() {
        if all.len() != items.len() {
            return Err(Error::Typeset(format!(
                "{} equations drawn as MathML, {} asked",
                all.len(),
                items.len()
            )));
        }
        all.into_iter().map(Some).collect()
    } else {
        // the warnings do not say which equation: ask for each alone (a rare case)
        let mut each = Vec::new();
        for item in items {
            let (html, ignored) = html_of(std::slice::from_ref(item), fonts)?;
            each.push(if ignored.is_empty() {
                elements(&html).into_iter().next()
            } else {
                None
            });
        }
        each
    };
    Ok(Mathml { style, equations })
}

/// What Typst's warning says when its `MathML` export leaves out a part of an equation ("overline was ignored during
/// `MathML` export"); its other warnings (that HTML export is experimental) are not about maths.
const IGNORED: &str = "ignored during MathML export";

/// The HTML of the equations `items`, and Typst's warnings that a part of one was left out.
fn html_of(items: &[(String, bool)], fonts: &[PathBuf]) -> Result<(String, Vec<String>), Error> {
    let listed: Vec<_> = items
        .iter()
        .map(|(source, display)| serde_json::json!({"source": source, "display": display}))
        .collect();
    let data = serde_json::json!({"items": listed});
    let files = [
        ("equations.typ".to_owned(), MATHML.as_bytes().to_vec()),
        ("equations.json".to_owned(), data.to_string().into_bytes()),
    ];
    let (html, warnings) = guarded("drawing equations", || typeset::html("equations.typ", files, fonts))?;
    Ok((
        html,
        warnings
            .into_iter()
            .filter(|warning| warning.contains(IGNORED))
            .collect(),
    ))
}

/// Each combining accent Typst writes over a letter, with the spacing accent of the same mark (Unicode: grave, acute,
/// circumflex, tilde, macron, breve, dot above, diaeresis, ring above, caron). A browser draws a combining mark left of
/// its base (measured in Chromium), a spacing one centred over it.
const SPACING_ACCENTS: [(char, char); 10] = [
    ('\u{300}', '`'),
    ('\u{301}', '\u{b4}'),
    ('\u{302}', '\u{2c6}'),
    ('\u{303}', '\u{2dc}'),
    ('\u{304}', '\u{af}'),
    ('\u{306}', '\u{2d8}'),
    ('\u{307}', '\u{2d9}'),
    ('\u{308}', '\u{a8}'),
    ('\u{30a}', '\u{2da}'),
    ('\u{30c}', '\u{2c7}'),
];

/// The `<math>` elements of the body of `html`, in order, their accents set as spacing marks.
fn elements(html: &str) -> Vec<String> {
    let mut found = Vec::new();
    let mut rest = html.split_once("<body>").map_or("", |(_, body)| body);
    while let Some(start) = rest.find("<math") {
        let Some(length) = rest[start..].find("</math>") else {
            break;
        };
        let end = start + length + "</math>".len();
        let mut element = rest[start..end].to_owned();
        for (combining, spacing) in SPACING_ACCENTS {
            element = element.replace(&format!("<mo>{combining}</mo>"), &format!("<mo>{spacing}</mo>"));
        }
        found.push(element);
        rest = &rest[end..];
    }
    found
}

/// The text of `text` between the first `from` and the next `to` after it.
fn between<'a>(text: &'a str, from: &str, to: &str) -> Option<&'a str> {
    let (_, after) = text.split_once(from)?;
    after.split_once(to).map(|(inside, _)| inside)
}
