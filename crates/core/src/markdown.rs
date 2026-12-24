//! Markdown, as an agent writes it, parsed into a neutral tree: text stays text, never code of any kind.

use pulldown_cmark::{CodeBlockKind, Event, LinkType, Options, Parser, Tag, TagEnd};

use crate::Error;

/// One node of parsed Markdown.
///
/// Kinds: `paragraph`, `heading` (`level`, and `id` when the heading ends in exactly `{#id}`), `list` (`ordered`, and
/// `start`, the number its first item carries, when ordered), `item`, `strong`, `emphasis`, `code` (its text), `math` (its Typst math source, checked like `check_math`), `code_block` (its text, and `lang` when the fence names one),
/// `link` (`url`; an email autolink's starts `mailto:`), `text` (its text), `line_break`, `quote`, `rule`, `footnote`
/// (a note's mark, holding the paragraphs of its note), and for a pipe table `table` (a `table_head`, then `table_row`s, each of `table_cell`s holding inline nodes). Only `code`,
/// `math`, `code_block` and `text` have text; only containers have children.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Node {
    /// What the node is: one of the kinds above.
    pub kind: &'static str,
    /// The literal text of a `text`, `code`, `math` or `code_block` node; empty for the others.
    pub text: String,
    /// The kind's attributes, by name.
    pub attrs: Vec<(&'static str, Attr)>,
    /// The nodes inside a container, in order.
    pub children: Vec<Node>,
}

/// The value of a [`Node`] attribute.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Attr {
    /// A heading's `id`, a code block's `lang`, a link's `url`, a footnote's `label` (while parsing only).
    Text(String),
    /// A heading's `level`, 1 to 6; an ordered list's `start`, the number its first item carries.
    Int(u64),
    /// A list's `ordered`.
    Bool(bool),
}

/// How deep Markdown may nest (a quote in a list in a quote ..., emphasis in a link): deeper than any document's,
/// shallow enough that every walk of the tree (the bindings', the writers') stays within its stack.
const NESTING: usize = 64;

/// The schemes a link may name: a web page, an email address, a phone. A link without one is a place in the document
/// (`#results`) or a path; any other (`javascript:`, `data:`, `file:`) is one a reader's browser would run or open.
const LINK_SCHEMES: [&str; 4] = ["http", "https", "mailto", "tel"];

const OPTIONS: Options = Options::ENABLE_TABLES
    .union(Options::ENABLE_MATH)
    .union(Options::ENABLE_FOOTNOTES);

/// Whether the `$` pair around `source` (closing before `after`) is a price rather than maths, when it opens on a digit
/// (`$5 and US$ 5`): a `$` inside it, a digit right after its closing `$` (`US$5 or US$6`), or a source that is no
/// maths. A source with a character only maths has (`^`, `_`, `\`, `=`) is maths, wrong or not, so its error is raised.
fn is_price(source: &str, after: Option<&u8>) -> bool {
    source.contains('$')
        || after.is_some_and(u8::is_ascii_digit)
        || (crate::check_math(source).is_err() && !source.contains(['^', '_', '\\', '=']))
}

/// `text` with the `$` that opens a price escaped, and where in the result each backslash was put. The parser lets a
/// `$` open maths when any non-space follows, so `a $5.50 and US$ 5` would read `5.50 and US` as maths; a pair that
/// opens on a digit is maths only when it is not a price (`is_price`), and `10^5` is. Code and raw HTML are the parser's
/// own events, so their `$` is never touched.
fn escape_prices(text: &str) -> (String, Vec<usize>) {
    let mut current = text.to_owned();
    let mut inserted = Vec::new();
    if !text
        .as_bytes()
        .windows(2)
        .any(|pair| pair[0] == b'$' && pair[1].is_ascii_digit())
    {
        return (current, inserted);
    }
    // each pass escapes one opener, and the pairing changes with it, so read again
    while let Some(at) = Parser::new_ext(&current, OPTIONS)
        .into_offset_iter()
        .find_map(|(event, range)| match event {
            Event::InlineMath(source)
                if current.as_bytes().get(range.start + 1).is_some_and(u8::is_ascii_digit)
                    && is_price(&source, current.as_bytes().get(range.end)) =>
            {
                Some(range.start)
            }
            _ => None,
        })
    {
        current.insert(at, '\\');
        for earlier in &mut inserted {
            if *earlier >= at {
                *earlier += 1;
            }
        }
        inserted.push(at);
    }
    (current, inserted)
}

/// `text` with the `$` that opens a price escaped (`escape_prices`).
fn prices_are_text(text: &str) -> std::borrow::Cow<'_, str> {
    let (current, inserted) = escape_prices(text);
    if inserted.is_empty() {
        text.into()
    } else {
        current.into()
    }
}

/// The parts of the line of text `text`, each `(maths, text)`: the inline maths `$..$` (its Typst math source, checked
/// like `check_math`) and the text between, exactly as written. Prices stay text (`$5 and $10`), as in
/// [`parse_markdown`]; no other Markdown is read, so `*stars*` and `[brackets]` stay as typed.
///
/// # Errors
///
/// [`Error::Math`] naming the maths that is not an equation and the text around it, and [`Error::Markdown`] for a
/// display equation (`$$..$$`).
pub fn inline_maths(text: &str) -> Result<Vec<(bool, String)>, Error> {
    let (escaped, inserted) = escape_prices(text);
    let written = |from: usize, to: usize| -> String {
        escaped[from..to]
            .char_indices()
            .filter(|(at, _)| !inserted.contains(&(from + at)))
            .map(|(_, character)| character)
            .collect()
    };
    let mut parts = Vec::new();
    let mut at = 0;
    for (event, range) in Parser::new_ext(&escaped, OPTIONS).into_offset_iter() {
        match event {
            Event::InlineMath(source) => {
                crate::check_math(&source).map_err(|error| in_text(error, &escaped, &range))?;
                let before = written(at, range.start);
                if !before.is_empty() {
                    parts.push((false, before));
                }
                parts.push((true, source.into_string()));
                at = range.end;
            }
            Event::DisplayMath(_) => {
                return Err(Error::Markdown(
                    "a display equation `$$..$$` in text: make it a block with the `equation` function".to_owned(),
                ));
            }
            _ => {}
        }
    }
    let rest = written(at, escaped.len());
    if !rest.is_empty() {
        parts.push((false, rest));
    }
    Ok(parts)
}

/// The blocks of the Markdown (`CommonMark`) text `text`.
///
/// Promises: everything that is not Markdown syntax comes back as literal text, raw HTML included (`Vec<u8>` is text),
/// and so do braces ending a heading other than exactly `{#id}` (`## Results {2024}`); adjacent text is one node; a
/// soft line break is a space; no node is nested deeper than `NESTING` (64); a link's scheme, if it has one, is one of
/// `LINK_SCHEMES` (http, https, mailto, tel). A footnote mark (`text[^1]`) is a `footnote` node holding the paragraphs of
/// its definition (`[^1]: note`, in the same text), which is not a block of its own; a mark with no definition is text.
///
/// # Errors
///
/// [`Error::Markdown`] naming the image for a Markdown image (`![alt](src)`), naming the link for a link to another
/// scheme, for nesting deeper than `NESTING`, and naming the label of a footnote defined and not used, used twice, used
/// inside a footnote, or holding more than paragraphs.
pub fn parse_markdown(text: &str) -> Result<Vec<Node>, Error> {
    let text = prices_are_text(text);
    let mut open = vec![node("root")];
    for (event, range) in Parser::new_ext(&text, OPTIONS).into_offset_iter() {
        match event {
            Event::Start(tag) => {
                if open.len() > NESTING {
                    return Err(Error::Markdown(format!(
                        "Markdown nested more than {NESTING} deep (a quote in a list in a quote ...)"
                    )));
                }
                open.push(opened(tag)?);
            }
            Event::End(end) => {
                if let Some(mut closed) = open.pop()
                    && let Some(parent) = open.last_mut()
                {
                    match end {
                        TagEnd::CodeBlock => trim_newline(&mut closed.text),
                        TagEnd::Heading(_) => name(&mut closed),
                        TagEnd::HtmlBlock => closed
                            .children
                            .iter_mut()
                            .for_each(|child| trim_newline(&mut child.text)),
                        _ => {}
                    }
                    parent.children.push(closed);
                }
            }
            Event::Text(text) | Event::Html(text) | Event::InlineHtml(text) => add_text(&mut open, &text),
            Event::SoftBreak => add_text(&mut open, " "),
            Event::Code(code) => add(
                &mut open,
                Node {
                    text: code.into_string(),
                    ..node("code")
                },
            ),
            Event::InlineMath(source) => {
                crate::check_math(&source).map_err(|error| in_text(error, &text, &range))?;
                add(
                    &mut open,
                    Node {
                        text: source.into_string(),
                        ..node("math")
                    },
                );
            }
            Event::DisplayMath(_) => {
                return Err(Error::Markdown(
                    "a display equation `$$..$$` in text: make it a block with the `equation` function".to_owned(),
                ));
            }
            Event::FootnoteReference(name) => add(
                &mut open,
                Node {
                    attrs: vec![("label", Attr::Text(name.into_string()))],
                    ..node("footnote")
                },
            ),
            Event::HardBreak => add(&mut open, node("line_break")),
            Event::Rule => add(&mut open, node("rule")),
            // the other events need an option this parser does not turn on
            other @ Event::TaskListMarker(_) => {
                return Err(Error::Markdown(format!("unsupported Markdown: {other:?}")));
            }
        }
    }
    let mut tree = open.pop().map(|root| root.children).unwrap_or_default();
    attach_footnotes(&mut tree)?;
    Ok(tree)
}

/// The text of the label a footnote mark or definition names.
fn label(node: &Node) -> String {
    node.attrs
        .iter()
        .find_map(|(name, value)| match value {
            Attr::Text(label) if *name == "label" => Some(label.clone()),
            _ => None,
        })
        .unwrap_or_default()
}

/// Takes the footnote definitions out of `tree` and puts each one's blocks into the mark that points at it.
fn attach_footnotes(tree: &mut Vec<Node>) -> Result<(), Error> {
    let (definitions, rest): (Vec<_>, Vec<_>) = std::mem::take(tree)
        .into_iter()
        .partition(|node| node.kind == "footnote_definition");
    *tree = rest;
    let mut notes: Vec<(String, Vec<Node>)> = definitions
        .into_iter()
        .map(|definition| (label(&definition), definition.children))
        .collect();
    fill(tree, &mut notes)?;
    match notes.first() {
        Some((unused, _)) => Err(Error::Markdown(format!(
            "the footnote [^{unused}] is defined and no text points to it: add the mark [^{unused}] where it belongs"
        ))),
        None => Ok(()),
    }
}

/// Each footnote mark in `nodes` holds its note, taken from `defs`.
fn fill(nodes: &mut [Node], defs: &mut Vec<(String, Vec<Node>)>) -> Result<(), Error> {
    for node in nodes {
        if node.kind == "footnote" {
            let name = label(node);
            let Some(at) = defs.iter().position(|(label, _)| *label == name) else {
                return Err(Error::Markdown(format!(
                    "the footnote [^{name}] is pointed to twice: a note has one mark"
                )));
            };
            node.children = defs.remove(at).1;
            node.attrs.clear();
            if node.children.is_empty() {
                return Err(Error::Markdown(format!(
                    "the footnote [^{name}] is empty: write its note"
                )));
            }
            if let Some(other) = node.children.iter().find(|child| child.kind != "paragraph") {
                return Err(Error::Markdown(format!(
                    "the footnote [^{name}] holds a {}: a note is paragraphs of text",
                    other.kind
                )));
            }
            if let Some(inner) = node.children.iter().find_map(find_mark) {
                return Err(Error::Markdown(format!(
                    "the footnote [^{name}] holds the mark [^{inner}]: a note has no defs of its own"
                )));
            }
        } else if node.kind == "footnote_definition" {
            return Err(Error::Markdown(format!(
                "the footnote [^{}] is defined inside a list or a quote: define it on a line of its own",
                label(node)
            )));
        } else {
            fill(&mut node.children, defs)?;
        }
    }
    Ok(())
}

/// The label of the first footnote mark in `node`, which may be `node`.
fn find_mark(node: &Node) -> Option<String> {
    if node.kind == "footnote" {
        Some(label(node))
    } else {
        node.children.iter().find_map(find_mark)
    }
}

/// `error` of the maths at `range` in `text`, saying where: the text around it (a few words each side).
fn in_text(error: Error, text: &str, range: &std::ops::Range<usize>) -> Error {
    const AROUND: usize = 30;
    let Error::Math(message) = error else { return error };
    let near = |at: usize, step: isize| {
        let mut at = at;
        let mut seen = 0;
        while seen < AROUND
            && at.checked_add_signed(step).is_some_and(|next| next <= text.len())
            && (step > 0 || at > 0)
        {
            at = at.saturating_add_signed(step);
            while !text.is_char_boundary(at) {
                at = at.saturating_add_signed(step);
            }
            seen += 1;
        }
        at
    };
    let (from, to) = (near(range.start, -1), near(range.end, 1));
    let cut = |bound: usize, edge: usize| if bound == edge { "" } else { "..." };
    Error::Math(format!(
        "{message}, in the text {}{}{}",
        cut(from, 0),
        text[from..to].replace('\\', ""),
        cut(to, text.len())
    ))
}

/// The node a start tag opens.
fn opened(tag: Tag<'_>) -> Result<Node, Error> {
    Ok(match tag {
        // raw HTML is text: a block of it is a paragraph
        Tag::Paragraph | Tag::HtmlBlock => node("paragraph"),
        Tag::Heading { level, .. } => Node {
            attrs: vec![("level", Attr::Int(level as u64))],
            ..node("heading")
        },
        Tag::List(start) => {
            let mut attrs = vec![("ordered", Attr::Bool(start.is_some()))];
            attrs.extend(start.map(|number| ("start", Attr::Int(number))));
            Node { attrs, ..node("list") }
        }
        Tag::Item => node("item"),
        Tag::FootnoteDefinition(name) => Node {
            attrs: vec![("label", Attr::Text(name.into_string()))],
            ..node("footnote_definition")
        },
        // a column's alignment is not kept: tabard aligns a column of numbers right, as it does every table
        Tag::Table(_) => node("table"),
        Tag::TableHead => node("table_head"),
        Tag::TableRow => node("table_row"),
        Tag::TableCell => node("table_cell"),
        Tag::BlockQuote(_) => node("quote"),
        Tag::CodeBlock(kind) => {
            let lang = match kind {
                CodeBlockKind::Fenced(info) => info.split_whitespace().next().map(str::to_owned),
                CodeBlockKind::Indented => None,
            };
            Node {
                attrs: lang.map(|lang| ("lang", Attr::Text(lang))).into_iter().collect(),
                ..node("code_block")
            }
        }
        Tag::Emphasis => node("emphasis"),
        Tag::Strong => node("strong"),
        Tag::Link {
            link_type, dest_url, ..
        } => {
            let url = if link_type == LinkType::Email {
                format!("mailto:{dest_url}")
            } else {
                dest_url.into_string()
            };
            if let Some(scheme) = scheme(&url)
                && !LINK_SCHEMES.contains(&scheme.as_str())
            {
                return Err(Error::Markdown(format!(
                    "a link to {url}: a link is to a web page, an email address or a phone ({}), or a place in \
                     the document",
                    LINK_SCHEMES.join(", ")
                )));
            }
            Node {
                attrs: vec![("url", Attr::Text(url))],
                ..node("link")
            }
        }
        Tag::Image { dest_url, .. } => {
            return Err(Error::Markdown(format!(
                "a Markdown image is not text: ![..]({dest_url})"
            )));
        }
        // the other tags need an option this parser does not turn on
        other => return Err(Error::Markdown(format!("unsupported Markdown: {other:?}"))),
    })
}

/// The scheme of `url` in lower case, read as a browser reads it (WHATWG URL Standard, "basic URL parser"): spaces and
/// control characters around it and tabs and newlines inside it dropped; none for a path or a place.
fn scheme(url: &str) -> Option<String> {
    let url: String = url
        .trim_matches(|c: char| c <= ' ')
        .chars()
        .filter(|c| !matches!(c, '\t' | '\n' | '\r'))
        .collect();
    let (scheme, _) = url.split_once(':')?;
    let mut chars = scheme.chars();
    (chars.next()?.is_ascii_alphabetic() && chars.all(|c| c.is_ascii_alphanumeric() || matches!(c, '+' | '-' | '.')))
        .then(|| scheme.to_ascii_lowercase())
}

/// An empty node of `kind`.
fn node(kind: &'static str) -> Node {
    Node {
        kind,
        text: String::new(),
        attrs: Vec::new(),
        children: Vec::new(),
    }
}

/// `child` as the last child of the innermost open node.
fn add(open: &mut [Node], child: Node) {
    if let Some(parent) = open.last_mut() {
        parent.children.push(child);
    }
}

/// `text` into the innermost open node: a code block's own text, else the text node it ends with, else a new one.
fn add_text(open: &mut [Node], text: &str) {
    let Some(parent) = open.last_mut() else { return };
    if parent.kind == "code_block" {
        parent.text.push_str(text);
    } else if let Some(last) = parent.children.last_mut()
        && last.kind == "text"
    {
        last.text.push_str(text);
    } else {
        parent.children.push(Node {
            text: text.to_owned(),
            ..node("text")
        });
    }
}

/// Names `heading` `id` when its text ends in `{#id}` (an id without spaces or braces), and drops that from its text.
fn name(heading: &mut Node) {
    let Some(last) = heading.children.last_mut() else {
        return;
    };
    let Some(inner) = last.text.trim_end().strip_suffix('}') else {
        return;
    };
    let Some(at) = inner.rfind("{#") else { return };
    let id = &inner[at + 2..];
    if last.kind != "text" || id.is_empty() || id.contains(|c: char| c.is_whitespace() || c == '{') {
        return;
    }
    let id = id.to_owned();
    let words = inner[..at].trim_end().to_owned();
    if words.is_empty() {
        heading.children.pop();
    } else {
        last.text = words;
    }
    heading.attrs.push(("id", Attr::Text(id)));
}

/// Drops the one line break a block's text ends with.
fn trim_newline(text: &mut String) {
    if text.ends_with('\n') {
        text.pop();
    }
}
