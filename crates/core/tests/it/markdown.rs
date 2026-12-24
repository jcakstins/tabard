//! `tabard::parse_markdown` through the public API: the tree each construct gives, text that stays literal, and the
//! refusals.

use proptest::prelude::*;
use tabard::{Attr, Error, Node, inline_maths, parse_markdown};

/// A node of `kind` with `children`.
fn node(kind: &'static str, children: Vec<Node>) -> Node {
    Node {
        kind,
        text: String::new(),
        attrs: vec![],
        children,
    }
}

/// A node of `kind` with `attrs` and `children`.
fn with(kind: &'static str, attrs: Vec<(&'static str, Attr)>, children: Vec<Node>) -> Node {
    Node {
        attrs,
        ..node(kind, children)
    }
}

/// A leaf of `kind` holding `text`.
fn leaf(kind: &'static str, text: &str) -> Node {
    Node {
        text: text.to_owned(),
        ..node(kind, vec![])
    }
}

fn text(text: &str) -> Node {
    leaf("text", text)
}

fn paragraph(children: Vec<Node>) -> Node {
    node("paragraph", children)
}

fn parsed(markdown: &str) -> Vec<Node> {
    parse_markdown(markdown).unwrap_or_else(|error| unreachable!("{markdown:?}: {error}"))
}

#[test]
fn each_inline_construct_and_heading_gives_its_node() {
    let rows = [
        (
            "a paragraph",
            "Plain words.",
            vec![paragraph(vec![text("Plain words.")])],
        ),
        (
            "a heading",
            "## What we measured",
            vec![with(
                "heading",
                vec![("level", Attr::Int(2))],
                vec![text("What we measured")],
            )],
        ),
        (
            "a heading with an id",
            "# Method {#method}",
            vec![with(
                "heading",
                vec![("level", Attr::Int(1)), ("id", Attr::Text("method".to_owned()))],
                vec![text("Method")],
            )],
        ),
        (
            "emphasis, strong and code",
            "*a* **b** `c`",
            vec![paragraph(vec![
                node("emphasis", vec![text("a")]),
                text(" "),
                node("strong", vec![text("b")]),
                text(" "),
                leaf("code", "c"),
            ])],
        ),
        (
            "a link",
            "[docs](https://example.com/a)",
            vec![paragraph(vec![with(
                "link",
                vec![("url", Attr::Text("https://example.com/a".to_owned()))],
                vec![text("docs")],
            )])],
        ),
    ];
    for (name, markdown, expected) in rows {
        assert_eq!(parse_markdown(markdown), Ok(expected), "{name}");
    }
}

#[test]
fn each_block_construct_gives_its_node() {
    let rows = [
        (
            "an unordered list",
            "- one\n- two",
            vec![with(
                "list",
                vec![("ordered", Attr::Bool(false))],
                vec![node("item", vec![text("one")]), node("item", vec![text("two")])],
            )],
        ),
        (
            "an ordered list",
            "1. first",
            vec![with(
                "list",
                vec![("ordered", Attr::Bool(true)), ("start", Attr::Int(1))],
                vec![node("item", vec![text("first")])],
            )],
        ),
        (
            "an ordered list that starts at 7",
            "7. seventh\n8. eighth",
            vec![with(
                "list",
                vec![("ordered", Attr::Bool(true)), ("start", Attr::Int(7))],
                vec![node("item", vec![text("seventh")]), node("item", vec![text("eighth")])],
            )],
        ),
        (
            "a quote",
            "> said",
            vec![node("quote", vec![paragraph(vec![text("said")])])],
        ),
        (
            "a fenced code block",
            "```python title=x\nprint(1)\n```",
            vec![Node {
                attrs: vec![("lang", Attr::Text("python".to_owned()))],
                ..leaf("code_block", "print(1)")
            }],
        ),
        (
            "an indented code block",
            "    x = 1\n",
            vec![leaf("code_block", "x = 1")],
        ),
        (
            "a soft break is a space",
            "one\ntwo",
            vec![paragraph(vec![text("one two")])],
        ),
        (
            "a hard break",
            "one  \ntwo",
            vec![paragraph(vec![text("one"), node("line_break", vec![]), text("two")])],
        ),
        (
            "a rule",
            "above\n\n---\n\nbelow",
            vec![
                paragraph(vec![text("above")]),
                node("rule", vec![]),
                paragraph(vec![text("below")]),
            ],
        ),
        ("nothing", "", vec![]),
    ];
    for (name, markdown, expected) in rows {
        assert_eq!(parse_markdown(markdown), Ok(expected), "{name}");
    }
}

/// A pipe table is a `table` of a `table_head` and `table_row`s, each of `table_cell`s holding inline nodes.
#[test]
fn a_pipe_table_gives_a_head_and_rows_of_cells() {
    let cell = |children| node("table_cell", children);
    assert_eq!(
        parsed("| Name | Visits |\n|---|--:|\n| **Mill** | `410` |\n| East | 365 |"),
        vec![node(
            "table",
            vec![
                node("table_head", vec![cell(vec![text("Name")]), cell(vec![text("Visits")])]),
                node(
                    "table_row",
                    vec![
                        cell(vec![node("strong", vec![text("Mill")])]),
                        cell(vec![leaf("code", "410")])
                    ]
                ),
                node("table_row", vec![cell(vec![text("East")]), cell(vec![text("365")])]),
            ]
        )]
    );
}

/// Typst and HTML syntax in agent text: never code, never dropped.
#[test]
fn what_is_not_markdown_comes_back_as_literal_text() {
    let rows = [
        ("a Typst function call", "#read(\"x\")"),
        ("a price", "costs $5 and $10"),
        ("a Typst label", "<a>"),
        ("a closing bracket", "a ] b"),
        ("a generic type", "Vec<u8> and Map<K, V>"),
        ("an inline HTML tag", "a <b>bold</b> c"),
        ("escaped markup", "\\*not emphasis\\*"),
    ];
    for (name, markdown) in rows {
        let literal = markdown.replace('\\', "");
        assert_eq!(
            parse_markdown(markdown),
            Ok(vec![paragraph(vec![text(&literal)])]),
            "{name}"
        );
    }
    assert_eq!(
        parsed("<div>x</div>"),
        vec![paragraph(vec![text("<div>x</div>")])],
        "an HTML block"
    );
}

/// What Markdown text may not hold, each refused naming it: an image, a link that is not to a web page, an email
/// address, a phone or a place in the document (a browser runs a `javascript:` one, whatever its spelling), and
/// nesting deeper than any document's (it would overflow the stack of whoever walks the tree).
#[test]
fn what_text_cannot_hold_is_refused_naming_it() {
    let deep_quote = format!("{}deep", "> ".repeat(100_000));
    let deep_list: String = (0..10_000).map(|depth| "  ".repeat(depth) + "- item\n").collect();
    let cases = [
        ("an image", "See ![a chart](chart.png).", "chart.png"),
        ("a script link", "[x](javascript:alert(1))", "javascript:"),
        ("a script autolink", "<javascript:alert(1)>", "javascript:"),
        ("a script link in capitals", "[x](JavaScript:alert(1))", "JavaScript:"),
        ("a script link escaped", "[x](javascript&#58;alert(1))", "javascript:"),
        (
            "a script link split by a tab",
            "[x](<java\tscript:alert(1)>)",
            "script:",
        ),
        (
            "a script link after spaces",
            "[x](< javascript:alert(1)>)",
            "javascript:",
        ),
        ("a data link", "[x](data:text/html,hi)", "data:"),
        ("a file link", "[x](file:///etc/passwd)", "file:"),
        ("a quote too deep", deep_quote.as_str(), "nested"),
        ("a list too deep", deep_list.as_str(), "nested"),
    ];
    for (case, markdown, named) in cases {
        let refused = parse_markdown(markdown);
        assert!(
            matches!(&refused, Err(Error::Markdown(message)) if message.contains(named)),
            "{case}: {refused:?}"
        );
    }
}

/// A link to a web page, an email address, a phone or a place keeps its address as written.
#[test]
fn a_link_to_a_page_an_address_a_phone_or_a_place_is_kept() {
    for url in [
        "https://example.com/a?b#c",
        "http://example.com",
        "mailto:ada@example.com",
        "tel:+44-20-7946-0000",
        "#results",
        "notes/june.html",
        "a/b:c",
    ] {
        let markdown = format!("[x]({url})");
        assert_eq!(
            parsed(&markdown),
            vec![paragraph(vec![with(
                "link",
                vec![("url", Attr::Text(url.to_owned()))],
                vec![text("x")]
            )])],
            "{url}"
        );
    }
}

/// Nesting as deep as a document's (a list in a quote in a list ...) parses.
#[test]
fn nesting_as_deep_as_a_documents_parses() {
    let list: String = (0..16).map(|depth| "  ".repeat(depth) + "- item\n").collect();
    assert!(parse_markdown(&list).is_ok());
    assert!(parse_markdown(&format!("{}deep", "> ".repeat(16))).is_ok());
}

/// Only a heading that ends in exactly `{#id}` is named; any other braces are words of the heading.
#[test]
fn a_heading_keeps_braces_that_do_not_name_it() {
    let rows = [
        ("a year", "## Results {2024}", 2, "Results {2024}"),
        ("a word", "## Budget {draft}", 2, "Budget {draft}"),
        ("a set", "## Sets {A, B}", 2, "Sets {A, B}"),
        ("a class", "# Title {.wide}", 1, "Title {.wide}"),
        ("an id and more", "# Title {#t data=x}", 1, "Title {#t data=x}"),
        ("an id with a space", "# Title {#a b}", 1, "Title {#a b}"),
        ("an id not at the end", "# {#a} Title", 1, "{#a} Title"),
    ];
    for (name, markdown, level, literal) in rows {
        assert_eq!(
            parse_markdown(markdown),
            Ok(vec![with(
                "heading",
                vec![("level", Attr::Int(level))],
                vec![text(literal)]
            )]),
            "{name}"
        );
    }
}

#[test]
fn an_id_after_inline_markup_names_the_heading() {
    assert_eq!(
        parsed("## **Bold** move {#bold}"),
        vec![with(
            "heading",
            vec![("level", Attr::Int(2)), ("id", Attr::Text("bold".to_owned()))],
            vec![node("strong", vec![text("Bold")]), text(" move")],
        )]
    );
    assert_eq!(
        parsed("## Use `x {#y}`"),
        vec![with(
            "heading",
            vec![("level", Attr::Int(2))],
            vec![text("Use "), leaf("code", "x {#y}")],
        )],
        "braces inside code are code"
    );
}

#[test]
fn an_email_autolink_links_to_mailto() {
    assert_eq!(
        parsed("Write to <sre@example.com>."),
        vec![paragraph(vec![
            text("Write to "),
            with(
                "link",
                vec![("url", Attr::Text("mailto:sre@example.com".to_owned()))],
                vec![text("sre@example.com")],
            ),
            text("."),
        ])]
    );
}

proptest! {
    #[test]
    fn plain_words_are_one_paragraph_of_that_text(words in "[A-Za-z0-9]{1,12}( [A-Za-z0-9]{1,12}){0,10}") {
        prop_assert_eq!(parse_markdown(&words), Ok(vec![paragraph(vec![text(&words)])]));
    }

    #[test]
    fn any_text_parses_or_is_refused_as_markdown(markdown in any::<String>()) {
        let parsed = parse_markdown(&markdown);
        prop_assert!(matches!(parsed, Ok(_) | Err(Error::Markdown(_) | Error::Math(_))), "{parsed:?}");
    }
}

#[test]
fn dollars_around_maths_make_a_math_node_and_prices_stay_text() {
    let rows = [
        ("maths", "a $x^2$ b", vec![text("a "), leaf("math", "x^2"), text(" b")]),
        (
            "two",
            "$a$ and $b$",
            vec![leaf("math", "a"), text(" and "), leaf("math", "b")],
        ),
        ("prices", "costs $5 and $10", vec![text("costs $5 and $10")]),
        ("a price and a space", "pay $ 5 or $ 6", vec![text("pay $ 5 or $ 6")]),
        (
            "a price with a decimal and a prefixed one",
            "a $5.50 and US$ 5",
            vec![text("a $5.50 and US$ 5")],
        ),
        (
            "a price before maths",
            "$5 and $x$ here",
            vec![text("$5 and "), leaf("math", "x"), text(" here")],
        ),
        (
            "maths from a digit",
            "lives $10^5$ h",
            vec![text("lives "), leaf("math", "10^5"), text(" h")],
        ),
        (
            "maths from a digit with a word in it",
            "$3 times 10^4$ h",
            vec![leaf("math", "3 times 10^4"), text(" h")],
        ),
        ("maths from a digit and a letter", "$2x$", vec![leaf("math", "2x")]),
        (
            "prices that would pair as maths",
            "US$5 or US$6, $5-$6",
            vec![text("US$5 or US$6, $5-$6")],
        ),
        (
            "a price and maths from a digit",
            "costs $5 and $10 and $2x^2$ ok",
            vec![text("costs $5 and $10 and "), leaf("math", "2x^2"), text(" ok")],
        ),
        ("a price in code", "`$5 and US$`", vec![leaf("code", "$5 and US$")]),
        ("a price already escaped", "\\$5 and US$ 5", vec![text("$5 and US$ 5")]),
        ("code keeps it", "`$x$`", vec![leaf("code", "$x$")]),
        ("an escaped dollar", "a \\$x\\$ b", vec![text("a $x$ b")]),
        ("in emphasis", "*$x$*", vec![node("emphasis", vec![leaf("math", "x")])]),
    ];
    for (name, markdown, expected) in rows {
        assert_eq!(parse_markdown(markdown), Ok(vec![paragraph(expected)]), "{name}");
    }
}

#[test]
fn maths_in_text_is_checked_like_any_equation() {
    for (markdown, named) in [("a $#read(\"x\")$ b", "#"), ("$read(\"x\")$", "read")] {
        match parse_markdown(markdown) {
            Err(Error::Math(message)) => assert!(message.contains(named), "{markdown}: {message}"),
            other => unreachable!("{markdown}: {other:?}"),
        }
    }
}

#[test]
fn display_maths_in_text_points_to_the_equation_block() {
    match parse_markdown("before $$x^2$$ after") {
        Err(Error::Markdown(message)) => assert!(message.contains("equation"), "{message}"),
        other => unreachable!("{other:?}"),
    }
}

#[test]
fn maths_that_is_refused_in_text_names_the_text_around_it() {
    let markdown = "The lives reach 10$^4$ h in the longest test, and the next sentence is far away from it.";
    match parse_markdown(markdown) {
        Err(Error::Math(message)) => {
            assert!(message.contains("10$^4$ h"), "{message}");
            assert!(
                !message.contains("far away from it"),
                "the text around, not the paragraph: {message}"
            );
        }
        other => unreachable!("{other:?}"),
    }
}

/// A footnote mark becomes an inline `footnote` node holding the blocks of its definition; the definition itself is
/// not a block of the document.
#[test]
fn a_footnote_mark_holds_the_blocks_of_its_definition() {
    assert_eq!(
        parsed("Claim[^a] stands.\n\n[^a]: First note.\n\n    Second paragraph."),
        vec![paragraph(vec![
            text("Claim"),
            node(
                "footnote",
                vec![
                    paragraph(vec![text("First note.")]),
                    paragraph(vec![text("Second paragraph.")])
                ]
            ),
            text(" stands."),
        ])]
    );
}

/// A footnote is Markdown inside: emphasis and links in its body keep their nodes.
#[test]
fn a_footnote_body_is_markdown() {
    let tree = parsed("x[^n]\n\n[^n]: *Note* and [a page](https://example.com).");
    let [Node { children, .. }] = tree.as_slice() else {
        unreachable!("one paragraph")
    };
    let kinds: Vec<_> = children[1].children[0]
        .children
        .iter()
        .map(|child| child.kind)
        .collect();
    assert_eq!(kinds, ["emphasis", "text", "link", "text"]);
}

/// A bracket that is not a footnote mark (no definition for it) stays text, as `[^abc]` in a pattern does.
#[test]
fn a_mark_without_a_definition_stays_text() {
    assert_eq!(parsed("a[^1] b"), vec![paragraph(vec![text("a[^1] b")])]);
}

/// A footnote defined and not used, used twice, or used inside a footnote is refused naming its label.
#[test]
fn a_footnote_that_is_unused_repeated_or_nested_is_refused_naming_it() {
    let rows = [
        ("unused", "No mark.\n\n[^lost]: Nobody points here."),
        ("twice", "a[^twice] b[^twice]\n\n[^twice]: One note."),
        ("nested", "a[^outer]\n\n[^outer]: inside[^inner]\n\n[^inner]: deeper"),
        ("a list", "a[^bullets]\n\n[^bullets]: - one\n    - two"),
    ];
    for (name, markdown) in rows {
        let Err(Error::Markdown(message)) = parse_markdown(markdown) else {
            unreachable!("{name}: refused");
        };
        assert!(
            ["lost", "twice", "inner", "bullets"]
                .iter()
                .any(|label| message.contains(label)),
            "{name}: {message}"
        );
    }
}

/// A part of a line of text: text as written.
fn written(text: &str) -> (bool, String) {
    (false, text.to_owned())
}

/// A part of a line of text: maths with this source.
fn maths(source: &str) -> (bool, String) {
    (true, source.to_owned())
}

#[test]
fn a_line_splits_into_its_inline_maths_and_the_text_between_as_written() {
    let rows = [
        ("no maths", "A caption.", vec![written("A caption.")]),
        ("nothing", "", vec![]),
        (
            "maths between words",
            "a $x^2$ b",
            vec![written("a "), maths("x^2"), written(" b")],
        ),
        ("maths alone", "$2x$", vec![maths("2x")]),
        ("two", "$a$ and $b$", vec![maths("a"), written(" and "), maths("b")]),
        (
            "prices stay text",
            "costs $5 and $10",
            vec![written("costs $5 and $10")],
        ),
        (
            "a price before maths",
            "$5 and $x$ here",
            vec![written("$5 and "), maths("x"), written(" here")],
        ),
        (
            "maths from a digit",
            "lives $10^5$ h",
            vec![written("lives "), maths("10^5"), written(" h")],
        ),
        (
            "Markdown is not read",
            "*stars* and [brackets] and `code`",
            vec![written("*stars* and [brackets] and `code`")],
        ),
        (
            "maths in emphasis is still maths, the marks stay as typed",
            "*$x$*",
            vec![written("*"), maths("x"), written("*")],
        ),
        ("maths in code is code", "`$x$`", vec![written("`$x$`")]),
        (
            "text around maths keeps its characters",
            "é $x$ ü \\ ∑",
            vec![written("é "), maths("x"), written(" ü \\ ∑")],
        ),
    ];
    for (name, line, expected) in rows {
        assert_eq!(inline_maths(line), Ok(expected), "{name}");
    }
}

#[test]
fn maths_in_a_line_is_checked_like_any_equation_and_a_display_equation_is_refused() {
    for (line, named) in [("a $#read(\"x\")$ b", "#"), ("$read(\"x\")$", "read")] {
        match inline_maths(line) {
            Err(Error::Math(message)) => assert!(message.contains(named), "{line}: {message}"),
            other => unreachable!("{line}: {other:?}"),
        }
    }
    assert!(matches!(inline_maths("a $$x$$ b"), Err(Error::Markdown(_))));
}

proptest! {
    #[test]
    fn a_line_without_a_dollar_is_one_part_as_written(line in "[^$]{1,40}") {
        prop_assert_eq!(inline_maths(&line), Ok(vec![written(&line)]));
    }

    #[test]
    fn any_line_splits_or_is_refused_as_maths(line in any::<String>()) {
        let parts = inline_maths(&line);
        prop_assert!(matches!(parts, Ok(_) | Err(Error::Markdown(_) | Error::Math(_))), "{parts:?}");
    }
}
