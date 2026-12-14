//! `tabard::cite` through the public API. The oracles are the reference guides of each style (IEEE Reference Guide, APA 7,
//! The Chicago Manual of Style 18 (three authors or more: first author and "et al."), Elsevier's guide for authors), applied by hand to the entries below.

use tabard::{Cite, Cited, Csl, Error, MAX_CITATION_BYTES, Piece, bibliography_keys, citation_styles, cite};

/// Elsevier's own example article (their guide for authors), with its authors' names made plain, and a second entry that
/// sorts before it by author and is cited after it.
const BIB: &str = r#"
@article{smith2010,
  author = {Smith, John A. J. and Doe, Jane and Lupton, Rob A.},
  title = {The art of writing a scientific article},
  journaltitle = {J. Sci. Commun.},
  volume = {163},
  number = {2},
  pages = {51--59},
  date = {2010},
}
@article{adams2005,
  author = {Adams, Ann},
  title = {On the shape of creep curves},
  journaltitle = {J. Mat.},
  volume = {7},
  pages = {1--9},
  date = {2005},
}
"#;

fn cites(keys: &[&str]) -> Vec<Cite> {
    keys.iter()
        .map(|key| Cite {
            key: (*key).to_owned(),
            locator: None,
        })
        .collect()
}

/// What a run of pieces reads as.
fn plain(pieces: &[Piece]) -> String {
    pieces.iter().map(|piece| piece.text.as_str()).collect()
}

fn cited(style: &str, groups: &[Vec<Cite>]) -> Cited {
    cite(BIB, Csl::Named(style), groups).unwrap_or_else(|error| unreachable!("{style}: {error}"))
}

/// `(style, the citation of smith2010 cited alone, its reference as the guide sets it, what precedes it)`
const GUIDES: [(&str, &str, &str, &str); 5] = [
    (
        "ieee",
        "[1]",
        "J. A. J. Smith, J. Doe, and R. A. Lupton, “The art of writing a scientific article,” J. Sci. Commun., vol. 163, no. 2, pp. 51–59, 2010.",
        "[1]",
    ),
    (
        "apa",
        "(Smith et al., 2010)",
        "Smith, J. A. J., Doe, J., & Lupton, R. A. (2010). The art of writing a scientific article. J. Sci. Commun., 163(2), 51–59.",
        "",
    ),
    (
        "chicago-author-date",
        "(Smith et al. 2010)",
        "Smith, John A. J., Jane Doe, and Rob A. Lupton. 2010. “The Art of Writing a Scientific Article.” J. Sci. Commun. 163 (2): 51–59.",
        "",
    ),
    (
        "elsevier-harvard",
        "(Smith et al., 2010)",
        "Smith, J.A.J., Doe, J., Lupton, R.A., 2010. The art of writing a scientific article. J. Sci. Commun. 163, 51–59.",
        "",
    ),
    (
        "elsevier-with-titles",
        "[1]",
        "J.A.J. Smith, J. Doe, R.A. Lupton, The art of writing a scientific article, J. Sci. Commun. 163 (2010) 51–59.",
        "[1]",
    ),
];

#[test]
fn each_bundled_style_sets_a_citation_and_its_reference_as_its_guide_does() {
    for (style, citation, reference, label) in GUIDES {
        let cited = cited(style, &[cites(&["smith2010"])]);
        assert_eq!(plain(&cited.citations[0]), citation, "{style}: citation");
        let [entry] = &cited.references[..] else {
            unreachable!("{style}: {:?}", cited.references)
        };
        let whole = format!("{}{}", plain(&entry.label), plain(&entry.body));
        assert_eq!(
            whole.replace("[1] ", "[1]").trim_start_matches("[1]").trim(),
            reference,
            "{style}: reference"
        );
        assert_eq!(plain(&entry.label).trim(), label, "{style}: label");
        assert_eq!(entry.key, "smith2010");
    }
}

/// The text of the pieces that are italic.
fn italic(pieces: &[Piece]) -> Vec<&str> {
    pieces
        .iter()
        .filter(|piece| piece.emphasis)
        .map(|piece| piece.text.as_str())
        .collect()
}

#[test]
fn formatting_is_kept_as_the_guide_shows_it() {
    // APA 7 sets the journal title and the volume in italics (not the issue); IEEE the journal title; Chicago the journal title
    for (style, expected) in [
        ("apa", vec!["J. Sci. Commun.", "163"]),
        ("ieee", vec!["J. Sci. Commun."]),
        ("chicago-author-date", vec!["J. Sci. Commun."]),
    ] {
        let cited = cited(style, &[cites(&["smith2010"])]);
        assert_eq!(italic(&cited.references[0].body), expected, "{style}");
    }
}

#[test]
fn the_bibliography_lists_what_was_cited_in_the_order_of_the_style() {
    // cited: Smith, then Adams, then Smith again
    let groups = [cites(&["smith2010"]), cites(&["adams2005"]), cites(&["smith2010"])];
    let keys = |style: &str| -> Vec<String> {
        cited(style, &groups)
            .references
            .into_iter()
            .map(|reference| reference.key)
            .collect()
    };
    assert_eq!(
        keys("ieee"),
        ["smith2010", "adams2005"],
        "a numbered style: in order of citation"
    );
    assert_eq!(
        keys("apa"),
        ["adams2005", "smith2010"],
        "an author-date style: by author"
    );
    let numbered = cited("ieee", &groups);
    let said: Vec<_> = numbered.citations.iter().map(|citation| plain(citation)).collect();
    assert_eq!(said, ["[1]", "[2]", "[1]"]);
}

#[test]
fn only_what_is_cited_is_listed() {
    assert_eq!(cited("apa", &[cites(&["adams2005"])]).references.len(), 1);
    assert_eq!(cited("apa", &[]).references.len(), 0);
}

#[test]
fn a_locator_and_a_group_are_set_as_the_style_sets_them() {
    let located = vec![Cite {
        key: "smith2010".to_owned(),
        locator: Some("p. 4".to_owned()),
    }];
    let group = cites(&["adams2005", "smith2010"]);
    let said = |style: &str, citation: Vec<Cite>| plain(&cited(style, &[citation]).citations[0]);
    assert_eq!(said("ieee", located.clone()), "[1, p. 4]");
    assert_eq!(said("apa", located), "(Smith et al., 2010, p. 4)");
    assert_eq!(said("ieee", group.clone()), "[1], [2]", "IEEE: each in brackets");
    assert_eq!(
        said("apa", group),
        "(Adams, 2005; Smith et al., 2010)",
        "APA 7: by author, with a semicolon"
    );
}

const CSL: &str = r#"<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" class="in-text" version="1.0">
  <info><title>Titles</title><id>http://www.example.org/styles/titles</id><updated>2020-01-01T00:00:00+00:00</updated></info>
  <citation><layout prefix="‹" suffix="›"><text variable="title"/></layout></citation>
  <bibliography><layout><text variable="title"/></layout></bibliography>
</style>"#;

const DEPENDENT: &str = r#"<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" class="in-text" version="1.0" default-locale="en-US">
  <info>
    <title>A journal's Harvard</title>
    <id>http://www.example.org/styles/journal-harvard</id>
    <link href="http://www.example.org/styles/journal-harvard" rel="self"/>
    <link href="http://www.zotero.org/styles/elsevier-harvard" rel="independent-parent"/>
    <updated>2020-01-01T00:00:00+00:00</updated>
  </info>
</style>"#;

#[test]
fn a_csl_file_is_a_style_and_a_dependent_one_is_its_bundled_parent() {
    let own = cite(BIB, Csl::Xml(CSL), &[cites(&["adams2005"])]).unwrap_or_else(|error| unreachable!("{error}"));
    assert_eq!(plain(&own.citations[0]), "‹On the shape of creep curves›");
    assert_eq!(plain(&own.references[0].body), "On the shape of creep curves");
    let groups = [cites(&["smith2010"])];
    let dependent = cite(BIB, Csl::Xml(DEPENDENT), &groups).unwrap_or_else(|error| unreachable!("{error}"));
    assert_eq!(dependent, cited("elsevier-harvard", &groups));
    let orphan = DEPENDENT.replace("elsevier-harvard", "no-such-style");
    assert!(
        matches!(cite(BIB, Csl::Xml(&orphan), &groups), Err(Error::Citation(message)) if message.contains("no-such-style"))
    );
}

#[test]
fn the_bundled_styles_are_listed_by_name() {
    let names = citation_styles();
    for (style, ..) in GUIDES {
        assert!(names.iter().any(|name| name == style), "{style}");
    }
    assert!(names.windows(2).all(|pair| pair[0] <= pair[1]), "sorted");
}

#[test]
fn the_keys_of_a_bibliography_are_in_file_order() {
    assert_eq!(
        bibliography_keys(BIB),
        Ok(vec!["smith2010".to_owned(), "adams2005".to_owned()])
    );
}

#[test]
fn what_cannot_be_cited_is_refused_naming_it() {
    let groups = [cites(&["smith2010"])];
    let huge = " ".repeat(MAX_CITATION_BYTES + 1);
    let refusals = [
        (
            "an unknown key",
            cite(BIB, Csl::Named("ieee"), &[cites(&["smyth2010"])]),
            "smyth2010",
        ),
        ("an unknown style", cite(BIB, Csl::Named("iee"), &groups), "iee"),
        (
            "a malformed bibliography",
            cite("@article{x, title = {", Csl::Named("ieee"), &groups),
            "BibLaTeX",
        ),
        (
            "a bibliography too large",
            cite(&huge, Csl::Named("ieee"), &groups),
            "bytes",
        ),
        ("a style too large", cite(BIB, Csl::Xml(&huge), &groups), "bytes"),
        (
            "a style that is not CSL",
            cite(BIB, Csl::Xml("<style>"), &groups),
            "CSL",
        ),
    ];
    for (what, result, named) in refusals {
        match result {
            Err(Error::Citation(message)) => assert!(message.contains(named), "{what}: {message}"),
            other => unreachable!("{what}: {other:?}"),
        }
    }
    assert!(matches!(bibliography_keys("@@@ {{{"), Err(Error::Citation(_))));
}

#[test]
fn markup_a_bibliography_holds_stays_text() {
    let bib =
        "@article{m, author = {Ann Lee}, title = {The $#read(\"x\")$ of things}, journaltitle = {J.}, date = {2001}}";
    let cited = cite(bib, Csl::Named("apa"), &[cites(&["m"])]).unwrap_or_else(|error| unreachable!("{error}"));
    assert!(
        plain(&cited.references[0].body).contains("read"),
        "{:?}",
        cited.references[0].body
    );
}
