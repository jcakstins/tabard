//! Markdown, as an agent writes it, parsed into a neutral tree: text stays text, never code of any kind.

use pulldown_cmark::{CodeBlockKind, Event, LinkType, Options, Parser, Tag, TagEnd};

use crate::Error;

/// One node of parsed Markdown.
///
/// Kinds: `paragraph`, `heading` (`level`, and `id` when the heading ends in exactly `{#id}`), `list` (`ordered`),
/// `item`, `strong`, `emphasis`, `code` (its text), `math` (its Typst math source, checked like `check_math`), `code_block` (its text, and `lang` when the fence names one),
/// `link` (`url`; an email autolink's starts `mailto:`), `text` (its text), `line_break`, `quote`, `rule`, and for a
/// pipe table `table` (a `table_head`, then `table_row`s, each of `table_cell`s holding inline nodes). Only `code`,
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
    /// A heading's `id`, a code block's `lang`, a link's `url`.
    Text(String),
    /// A heading's `level`, 1 to 6.
    Int(u8),
    /// A list's `ordered`.
    Bool(bool),
}

/// How deep Markdown may nest (a quote in a list in a quote ..., emphasis in a link): deeper than any document's,
/// shallow enough that every walk of the tree (the bindings', the writers') stays within its stack.
const NESTING: usize = 64;

/// The schemes a link may name: a web page, an email address, a phone. A link without one is a place in the document
/// (`#results`) or a path; any other (`javascript:`, `data:`, `file:`) is one a reader's browser would run or open.
const LINK_SCHEMES: [&str; 4] = ["http", "https", "mailto", "tel"];

const OPTIONS: Options = Options::ENABLE_TABLES.union(Options::ENABLE_MATH);

/// `text` with every `$` that has a digit after it escaped (`$5`, `US$5.50`): the parser lets a `$` open maths when any
/// non-space follows, so `a $5.50 and US$ 5` would read `5.50 and US` as maths. Code and raw HTML keep their text.
fn prices_are_text(text: &str) -> std::borrow::Cow<'_, str> {
    let bytes = text.as_bytes();
    let price = |at: usize| bytes[at] == b'$' && bytes.get(at + 1).is_some_and(u8::is_ascii_digit);
    if !(0..bytes.len()).any(price) {
        return text.into();
    }
    let mut kept: Vec<std::ops::Range<usize>> = Vec::new();
    for (event, range) in Parser::new_ext(text, OPTIONS).into_offset_iter() {
        match event {
            Event::Code(_) | Event::Html(_) | Event::InlineHtml(_) => kept.push(range),
            Event::Start(
                Tag::CodeBlock(_)
                | Tag::HtmlBlock
                | Tag::Link {
                    link_type: LinkType::Autolink,
                    ..
                },
            ) => {
                kept.push(range);
            }
            _ => {}
        }
    }
    let mut escaped = String::with_capacity(text.len() + 8);
    let mut from = 0;
    for at in (0..bytes.len()).filter(|at| price(*at)) {
        let slashes = bytes[..at].iter().rev().take_while(|byte| **byte == b'\\').count();
        if slashes % 2 == 1 || kept.iter().any(|range| range.contains(&at)) {
            continue;
        }
        escaped.push_str(&text[from..at]);
        escaped.push('\\');
        from = at;
    }
    escaped.push_str(&text[from..]);
    escaped.into()
}

/// The blocks of the Markdown (`CommonMark`) text `text`.
///
/// Promises: everything that is not Markdown syntax comes back as literal text, raw HTML included (`Vec<u8>` is text),
/// and so do braces ending a heading other than exactly `{#id}` (`## Results {2024}`); adjacent text is one node; a
/// soft line break is a space; no node is nested deeper than `NESTING` (64); a link's scheme, if it has one, is one of
/// `LINK_SCHEMES` (http, https, mailto, tel).
///
/// # Errors
///
/// [`Error::Markdown`] naming the image for a Markdown image (`![alt](src)`), naming the link for a link to another
/// scheme, and for nesting deeper than `NESTING`.
pub fn parse_markdown(text: &str) -> Result<Vec<Node>, Error> {
    let text = prices_are_text(text);
    let mut open = vec![node("root")];
    for event in Parser::new_ext(&text, OPTIONS) {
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
                crate::check_math(&source)?;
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
            Event::HardBreak => add(&mut open, node("line_break")),
            Event::Rule => add(&mut open, node("rule")),
            // the other events need an option this parser does not turn on
            other => return Err(Error::Markdown(format!("unsupported Markdown: {other:?}"))),
        }
    }
    Ok(open.pop().map(|root| root.children).unwrap_or_default())
}

/// The node a start tag opens.
fn opened(tag: Tag<'_>) -> Result<Node, Error> {
    Ok(match tag {
        // raw HTML is text: a block of it is a paragraph
        Tag::Paragraph | Tag::HtmlBlock => node("paragraph"),
        Tag::Heading { level, .. } => Node {
            attrs: vec![("level", Attr::Int(level as u8))],
            ..node("heading")
        },
        Tag::List(start) => Node {
            attrs: vec![("ordered", Attr::Bool(start.is_some()))],
            ..node("list")
        },
        Tag::Item => node("item"),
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
