//! `tabard::check_math` and `tabard::equations` through the public API. The oracles are Typst's math syntax as its
//! documentation gives it (what is maths) and the safety rule of docs/design.md (nothing else is evaluated).

use tabard::{Error, MAX_MATH_BYTES, check_math, equations, mathml};

use crate::common::font;

const STIX: &str = "stix/STIXTwoMath-Regular.otf";
const COURIER: &str = "courier-prime/CourierPrime-Regular.ttf";

/// Typst math as a paper writes it.
const MATHS: [&str; 12] = [
    "sigma_(e q) = sqrt(3/2 s_(i j) s_(i j))",
    "dot(epsilon) = A sigma^n",
    "x -> oo",
    "arrow.r.double",
    "mat(1, 2; 3, 4)",
    "mat(delim: \"[\", 1, 2; 3, 4)",
    "a &= b \\ c &= d",
    "\"speed\" + 1",
    "sum_(i=1)^n i = (n(n+1))/2",
    "f'(x) = lim_(h -> 0) (f(x+h) - f(x))/h",
    "upright(d) x / (upright(d) t)",
    "vec(1, 2) times.o vec(3, 4)",
];

/// What the safety rule keeps out, each with a part of the message that names it.
const NOT_MATHS: [(&str, &str); 8] = [
    ("#read(\"x\")", "#"),
    ("#while true {}", "#"),
    ("read(\"document.json\")", "read"),
    ("std.read(\"x\")", "std"),
    // Typst's data loaders parse YAML (unsafe-libyaml) and syntax files (yaml-rust): never reachable from user text
    ("yaml(bytes(\"a: 1\"))", "yaml"),
    ("raw(syntaxes: \"x.sublime-syntax\", \"a\")", "raw"),
    ("speed", "speed"),
    ("a $ b", "a $ b"),
];

#[test]
fn typst_math_syntax_is_an_equation() {
    for source in MATHS {
        assert_eq!(check_math(source), Ok(()), "{source}");
    }
}

#[test]
fn what_is_not_maths_is_refused_naming_it() {
    for (source, named) in NOT_MATHS {
        match check_math(source) {
            Err(Error::Math(message)) => assert!(message.contains(named), "{source}: {message}"),
            other => unreachable!("{source}: {other:?}"),
        }
    }
}

/// `(LaTeX source, what the message says to write instead)`: a researcher's habit is refused with Typst's form.
const LATEX: [(&str, &str); 7] = [
    (r"\frac{a}{b}", "frac(a, b)"),
    (r"\sqrt{3}", "sqrt(x)"),
    (r"\sigma_{eq} = 3", "sigma"),
    (r"a \cdot b", "dot.op"),
    (r"x \leq y", "<="),
    (r"\unknowncommand{a}", "no backslash"),
    ("^4", "base"),
];

#[test]
fn latex_is_refused_saying_typst_maths_is_the_syntax_and_what_to_write() {
    for (source, written) in LATEX {
        match check_math(source) {
            Err(Error::Math(message)) => {
                assert!(message.contains(written), "{source}: {message}");
                assert!(!message.contains("is not a math name"), "{source}: {message}");
            }
            other => unreachable!("{source}: {other:?}"),
        }
    }
    for source in [r"\frac{a}{b}", r"\unknowncommand{a}"] {
        match check_math(source) {
            Err(Error::Math(message)) => assert!(message.contains("Typst math"), "{source}: {message}"),
            other => unreachable!("{source}: {other:?}"),
        }
    }
}

#[test]
fn a_hostile_size_or_nesting_is_refused_before_the_parser() {
    let long = "a + ".repeat(MAX_MATH_BYTES);
    let deep = format!("{}x{}", "(".repeat(5000), ")".repeat(5000));
    let strings_do_not_nest = format!("\"{}\"", "(".repeat(100));
    for source in [long, deep] {
        assert!(
            matches!(check_math(&source), Err(Error::Math(_))),
            "{} bytes",
            source.len()
        );
    }
    assert_eq!(check_math(&strings_do_not_nest), Ok(()));
}

#[test]
fn the_caps_are_inclusive_at_the_limit_is_maths_one_over_is_not() {
    // the limits docs/design.md names: 4096 bytes, brackets nested 32 deep
    let nested = |depth: usize| format!("{}x{}", "(".repeat(depth), ")".repeat(depth));
    let at_the_cap = "1".repeat(MAX_MATH_BYTES);
    assert_eq!(MAX_MATH_BYTES, 4096);
    assert_eq!(check_math(&at_the_cap), Ok(()));
    assert!(matches!(check_math(&format!("{at_the_cap}1")), Err(Error::Math(_))));
    assert_eq!(check_math(&nested(32)), Ok(()));
    assert!(matches!(check_math(&nested(33)), Err(Error::Math(_))));
}

#[test]
fn a_hash_is_refused_even_inside_a_string_where_typst_would_read_it_as_text() {
    assert_eq!(check_math("\"price 1\""), Ok(()));
    match check_math("\"price #1\"") {
        Err(Error::Math(message)) => assert!(message.contains('#'), "{message}"),
        other => unreachable!("{other:?}"),
    }
}

/// The width in points of an SVG document, from its own attribute.
fn width(svg: &str) -> f64 {
    let after = svg.split_once("width=\"").map_or("", |(_, rest)| rest);
    after
        .split_once("pt\"")
        .and_then(|(number, _)| number.parse().ok())
        .unwrap_or_else(|| unreachable!("no width in {}", &svg[..svg.len().min(200)]))
}

fn drawn(items: &[(&str, bool)], ink: &str) -> Result<Vec<String>, Error> {
    let items: Vec<_> = items
        .iter()
        .map(|(source, display)| ((*source).to_owned(), *display))
        .collect();
    equations(&items, "STIX Two Math", 11.0, ink, (0.0, 0.0), &[font(STIX)])
}

#[test]
fn each_equation_is_an_svg_of_its_own_as_wide_as_it_is() {
    let svgs = drawn(&[("x", false), ("x = 1 + 2 + 3 + 4", false), ("x", true)], "#102030")
        .unwrap_or_else(|error| unreachable!("{error}"));
    assert_eq!(svgs.len(), 3);
    assert!(svgs.iter().all(|svg| svg.starts_with("<svg") || svg.contains("<svg")));
    assert!(width(&svgs[1]) > 4.0 * width(&svgs[0]));
    assert!((width(&svgs[0]) - width(&svgs[2])).abs() < 1.0);
    assert!(svgs[1].contains("#102030"), "the ink is the colour asked for");
}

#[test]
fn an_inline_equation_keeps_its_pad_a_display_one_does_not() {
    let items = [("x".to_owned(), false), ("x".to_owned(), true)];
    let bare = equations(&items, "STIX Two Math", 11.0, "#000000", (0.0, 0.0), &[font(STIX)])
        .unwrap_or_else(|error| unreachable!("{error}"));
    let padded = equations(&items, "STIX Two Math", 11.0, "#000000", (1.0, 0.0), &[font(STIX)])
        .unwrap_or_else(|error| unreachable!("{error}"));
    // two ems of 11 points across, in the 96-per-72 pixels of an SVG, at most a pixel of rounding
    assert!(
        (width(&padded[0]) - width(&bare[0]) - 11.0 * 2.0).abs() < 1.0,
        "inline: {padded:?}"
    );
    assert!(
        (width(&padded[1]) - width(&bare[1])).abs() < 0.01,
        "display is as wide as it was"
    );
}

#[test]
fn a_family_without_a_math_table_is_an_error_not_a_fallback() {
    let items = [("x^2".to_owned(), false)];
    let result = equations(&items, "Courier Prime", 11.0, "#000000", (0.0, 0.0), &[font(COURIER)]);
    assert!(result.is_err(), "{result:?}");
}

#[test]
fn an_equation_that_is_not_maths_is_never_drawn() {
    let result = drawn(&[("read(\"equations.json\")", false)], "#000000");
    assert!(matches!(result, Err(Error::Math(_))), "{result:?}");
}

#[test]
fn a_source_at_the_cap_that_nests_by_operators_is_drawn_or_refused_never_a_crash() {
    for source in [
        "x^".repeat(MAX_MATH_BYTES / 2 - 1),
        "1/".repeat(MAX_MATH_BYTES / 2 - 1),
        "sqrt(".repeat(31),
    ] {
        match drawn(&[(&source, true)], "#000000") {
            Ok(svgs) => assert_eq!(svgs.len(), 1),
            Err(error) => assert!(matches!(error, Error::Math(_) | Error::Typeset(_)), "{error:?}"),
        }
    }
}

fn marked(items: &[(&str, bool)]) -> tabard::Mathml {
    let items: Vec<_> = items
        .iter()
        .map(|(source, display)| ((*source).to_owned(), *display))
        .collect();
    mathml(&items, &[font(STIX)]).unwrap_or_else(|error| unreachable!("{error}"))
}

// MathML Core: `x^2` is `<msup>` of an identifier and a number; a display equation says `display="block"`
#[test]
fn each_equation_is_a_mathml_element_in_order() {
    let marked = marked(&[("x^2", true), ("a/b", false), ("sqrt(n)", false)]);
    assert_eq!(marked.equations.len(), 3);
    let [Some(power), Some(fraction), Some(root)] = &marked.equations[..] else {
        unreachable!()
    };
    assert!(power.starts_with("<math display=\"block\">") && power.contains("<msup>") && power.contains("<mn>2</mn>"));
    assert!(fraction.starts_with("<math>") && fraction.contains("<mfrac>"));
    assert!(root.contains("<msqrt>"));
    assert!(marked.style.contains("mfrac"), "the style sheet Typst gives MathML");
}

// Typst's own export ignores these (it warns), so a browser would show the formula without its line: they have no MathML
#[test]
fn an_equation_typst_cannot_export_as_mathml_has_none_and_the_others_keep_theirs() {
    let marked = marked(&[
        ("overline(x y)", false),
        ("x^2", false),
        ("cancel(a)", true),
        ("underline(z)", false),
    ]);
    let shown: Vec<bool> = marked.equations.iter().map(Option::is_some).collect();
    assert_eq!(shown, [false, true, false, false]);
}

// A combining accent over a letter is drawn left of it by browsers (measured in Chromium: `dot(x)`); the spacing accent
// of the same mark sits centred above, so an accent's element holds that
#[test]
fn an_accent_over_a_letter_is_a_spacing_mark_not_a_combining_one() {
    let marked = marked(&[("dot(x) + hat(y) + tilde(z)", false)]);
    let [Some(math)] = &marked.equations[..] else {
        unreachable!()
    };
    for combining in ['\u{307}', '\u{302}', '\u{303}'] {
        assert!(!math.contains(combining), "{math}");
    }
    for spacing in ["<mo>\u{2d9}</mo>", "<mo>\u{2c6}</mo>", "<mo>\u{2dc}</mo>"] {
        assert!(math.contains(spacing), "{spacing} in {math}");
    }
}

#[test]
fn mathml_refuses_what_is_not_maths_like_the_drawing_does() {
    let items = [("read(\"equations.json\")".to_owned(), false)];
    assert!(matches!(mathml(&items, &[font(STIX)]), Err(Error::Math(_))));
}
