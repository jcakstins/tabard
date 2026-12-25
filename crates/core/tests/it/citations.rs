//! `tabard::cite` through the public API. The oracles are the reference guides of each style (IEEE Reference Guide, APA 7,
//! The Chicago Manual of Style 18 (three authors or more: first author and "et al."), Elsevier's guide for authors), applied by hand to the entries below.

use std::fmt::Write as _;
use tabard::{
    Cite, Cited, Csl, Error, MAX_CITATION_BYTES, MAX_CSL_ATTRIBUTES, MAX_STRING_DEPTH, NumberForm, Piece, Script,
    bibliography_keys, citation_styles, cite,
};

/// Elsevier's own example article (their guide for authors), with its authors' names made plain, and a second entry that
/// sorts before it by author and is cited after it.
const BIB: &str = r"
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
";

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
    cite(BIB, Csl::Named(style), NumberForm::Style, groups).unwrap_or_else(|error| unreachable!("{style}: {error}"))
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
    let own = cite(BIB, Csl::Xml(CSL), NumberForm::Style, &[cites(&["adams2005"])])
        .unwrap_or_else(|error| unreachable!("{error}"));
    assert_eq!(plain(&own.citations[0]), "‹On the shape of creep curves›");
    assert_eq!(plain(&own.references[0].body), "On the shape of creep curves");
    let groups = [cites(&["smith2010"])];
    let dependent =
        cite(BIB, Csl::Xml(DEPENDENT), NumberForm::Style, &groups).unwrap_or_else(|error| unreachable!("{error}"));
    assert_eq!(dependent, cited("elsevier-harvard", &groups));
    let orphan = DEPENDENT.replace("elsevier-harvard", "no-such-style");
    assert!(
        matches!(cite(BIB, Csl::Xml(&orphan), NumberForm::Style, &groups), Err(Error::Citation(message)) if message.contains("no-such-style"))
    );
}

/// `CSL` with `count` attributes on its `info` tag, each `attribute(i)`.
fn with_attributes(count: usize, attribute: impl Fn(usize) -> String) -> String {
    let attributes = (0..count).fold(String::new(), |mut all, i| {
        all.push(' ');
        all.push_str(&attribute(i));
        all
    });
    CSL.replace("<info>", &format!("<info{attributes}>"))
}

/// quick-xml 0.38 (under the CSL reader) takes time quadratic in a tag's attributes (RUSTSEC-2026-0194) and memory
/// in its namespace declarations (RUSTSEC-2026-0195): a style is refused for a tag that crowded, before it is read.
#[test]
fn a_style_with_a_crowded_tag_is_refused_before_it_is_read() {
    let groups = [cites(&["adams2005"])];
    let refused = |xml: &str| {
        let started = std::time::Instant::now();
        let result = cite(BIB, Csl::Xml(xml), NumberForm::Style, &groups);
        assert!(started.elapsed().as_secs() < 5, "refused at once, not after reading it");
        result
    };
    for (what, xml) in [
        ("attributes", with_attributes(100_000, |i| format!("a{i}=\"\""))),
        (
            "namespace declarations",
            with_attributes(100_000, |i| format!("xmlns:p{i}=\"u\"")),
        ),
    ] {
        assert!(
            matches!(refused(&xml), Err(Error::Citation(message)) if message.contains("attributes")),
            "{what}"
        );
    }
    let allowed = with_attributes(MAX_CSL_ATTRIBUTES, |i| format!("a{i}=\"\""));
    assert!(
        refused(&allowed).is_ok(),
        "a tag with {MAX_CSL_ATTRIBUTES} attributes is a style"
    );
    let over = with_attributes(MAX_CSL_ATTRIBUTES + 1, |i| format!("a{i}=\"\""));
    assert!(matches!(refused(&over), Err(Error::Citation(message)) if message.contains("attributes")));
}

/// quick-xml 0.38's deserializer reaches `unreachable!` on a document type declaration inside an element (found by
/// fuzzing): a CSL file has none, so a style that holds one is refused before it is read, with an error that names it.
#[test]
fn a_style_with_a_document_type_declaration_is_refused_not_a_panic() {
    let groups = [cites(&["adams2005"])];
    for declaration in ["<!DOCTYPE x>", "<!DOCTYPE x [<!ENTITY a \"b\">]>"] {
        let xml = CSL.replace("<title>Titles</title>", &format!("<title>Ti{declaration}tles</title>"));
        let result = cite(BIB, Csl::Xml(&xml), NumberForm::Style, &groups);
        assert!(
            matches!(&result, Err(Error::Citation(message)) if message.contains("DOCTYPE")),
            "{declaration}: {result:?}"
        );
    }
}

/// A BibTeX `@string` is another string's part: biblatex resolves them by recursion and copies (found by fuzzing). A
/// string that names itself, or a chain of a hundred thousand, overflowed the stack and ended the process; a string
/// that doubles itself forty times (each `s{i+1} = s{i} # s{i}`) took the memory of the machine.
#[test]
fn a_bibliography_whose_strings_loop_nest_or_multiply_is_refused_before_they_are_resolved() {
    let chain = |depth: usize| {
        let mut strings = String::new();
        for i in 0..depth {
            writeln!(strings, "@string{{s{i} = s{}}}", i + 1).unwrap_or_else(|error| unreachable!("{error}"));
        }
        format!("{strings}@string{{s{depth} = {{x}}}}\n@article{{k, title = s0}}")
    };
    let doubling = |levels: usize| {
        let mut strings = String::new();
        for i in 0..levels {
            writeln!(strings, "@string{{s{} = s{i} # s{i}}}", i + 1).unwrap_or_else(|error| unreachable!("{error}"));
        }
        format!("@string{{s0 = {{x}}}}\n{strings}@article{{k, title = s{levels}}}")
    };
    let repeated = format!(
        "@string{{a = {{{}}}}}\n@article{{k, title = a{}}}",
        "x".repeat(60_000),
        " # a".repeat(200)
    );
    for (what, bibliography, named) in [
        (
            "a string that names itself",
            "@string{a = a # {x}}\n@article{k, title = a}".to_owned(),
            "nest",
        ),
        (
            "two that name each other",
            "@string{a = b}\n@string{b = a}\n@article{k, title = a}".to_owned(),
            "nest",
        ),
        ("a chain a hundred thousand long", chain(100_000), "nest"),
        ("a string doubled forty times", doubling(40), "bytes"),
        ("a string doubled twenty-five times", doubling(25), "bytes"),
        ("a long string used two hundred times", repeated, "bytes"),
    ] {
        let result = bibliography_keys(&bibliography);
        assert!(
            matches!(&result, Err(Error::Citation(message)) if message.contains(named)),
            "{what}: {result:?}"
        );
    }
    let allowed = chain(MAX_STRING_DEPTH - 1);
    assert_eq!(
        bibliography_keys(&allowed),
        Ok(vec!["k".to_owned()]),
        "a chain within the limit is read"
    );
}

/// hayagriva reads YAML bibliographies with `serde_yaml` (unsafe-libyaml, RUSTSEC-2024-0449); tabard reads BibLaTeX
/// only, so a YAML file holds no entry.
#[test]
fn a_yaml_bibliography_holds_no_entry() {
    let yaml = "smith2010:\n  type: article\n  title: The art of writing\n  author: Smith, John\n  date: 2010\n";
    assert_eq!(bibliography_keys(yaml), Ok(vec![]));
    let groups = [cites(&["smith2010"])];
    assert!(matches!(
        cite(yaml, Csl::Named("ieee"), NumberForm::Style, &groups),
        Err(Error::Citation(message)) if message.contains("smith2010")
    ));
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
            cite(BIB, Csl::Named("ieee"), NumberForm::Style, &[cites(&["smyth2010"])]),
            "smyth2010",
        ),
        (
            "an unknown style",
            cite(BIB, Csl::Named("iee"), NumberForm::Style, &groups),
            "iee",
        ),
        (
            "a malformed bibliography",
            cite("@article{x, title = {", Csl::Named("ieee"), NumberForm::Style, &groups),
            "BibLaTeX",
        ),
        (
            "a bibliography too large",
            cite(&huge, Csl::Named("ieee"), NumberForm::Style, &groups),
            "bytes",
        ),
        (
            "a style too large",
            cite(BIB, Csl::Xml(&huge), NumberForm::Style, &groups),
            "bytes",
        ),
        (
            "a style that is not CSL",
            cite(BIB, Csl::Xml("<style>"), NumberForm::Style, &groups),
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
    let cited = cite(bib, Csl::Named("apa"), NumberForm::Style, &[cites(&["m"])])
        .unwrap_or_else(|error| unreachable!("{error}"));
    assert!(
        plain(&cited.references[0].body).contains("read"),
        "{:?}",
        cited.references[0].body
    );
}

/// A creep paper's own bibliography file (as a researcher writes it: LaTeX in fields, `school`, two page ranges, an
/// organisation author, an `@inproceedings` without publisher).
const PAPER_BIB: &str = r#"
@article{hayhurst1972, author = {Hayhurst, D. R.}, title = {Creep rupture under multi-axial states of stress},
  journal = {Journal of the Mechanics and Physics of Solids}, volume = {20}, number = {6},
  pages = {381--382, 385--390}, year = {1972}}
@article{kloc2001, author = {Kloc, Lubomir and Sklenicka, Vaclav}, title = {Creep in {P}91 steels},
  journal = {Materials Science and Engineering A}, volume = {319}, pages = {774--778}, year = {2001}}
@article{zhang2020, author = {Zhang, Xiaoyu and Li, Qiang}, title = {Machine-learning prediction of creep rupture life},
  journal = {npj Computational Materials}, volume = {6}, pages = {1--9}, year = {2020}}
@article{mueller2015, author = {M{\"u}ller, Hans}, title = {Cavity nucleation at {M}$_{23}${C}$_6$ carbides},
  journal = {Acta Materialia}, volume = {89}, pages = {101--112}, year = {2015}}
@inproceedings{wilshire2007, author = {Wilshire, Brian and Scharning, Peter J.},
  title = {Creep and creep fracture of commercial aluminium alloys},
  booktitle = {Proceedings of the 5th International Conference on Creep and Fatigue}, pages = {123--130},
  address = {Tsukuba}, year = {2007}}
@phdthesis{holdsworth2004, author = {Holdsworth, Stuart R.}, title = {Constitutive modelling of creep},
  school = {University of Cambridge}, address = {Cambridge, UK}, year = {2004}}
@mastersthesis{ng2011, author = {Ng, Wei Lin}, title = {Digital image correlation of creep specimens},
  school = {National University of Singapore}, year = {2011}}
@online{nims2019, author = {{National Institute for Materials Science}},
  title = {{NIMS} Creep Data Sheet No.\ 43: 9Cr-1Mo-V-Nb steel}, url = {https://creep.example.org/datasheets/43},
  urldate = {2026-11-30}, year = {2019}}
@misc{astm2022, author = {{ASTM International}}, title = {{ASTM} {E139}-11: Standard test methods}, year = {2022},
  howpublished = {Standard}}
@book{rabotnov1969, author = {Rabotnov, Yu. N.}, title = {Creep Problems in Structural Members},
  publisher = {North-Holland}, address = {Amsterdam}, year = {1969}}
@book{lemaitre1990, author = {Lemaitre, Jean and Chaboche, Jean-Louis}, title = {Mechanics of Solid Materials},
  publisher = {Cambridge University Press}, year = {1990}}
@article{quoted2000, author = {Quote, A.}, title = {The ``quoted'' word and {NaCl}}, journal = {Acta}, year = {2000}}
@article{abe2008, author = {Abe, Fujio}, title = {Precipitate design for creep strengthening}, journal = {Science and Technology of Advanced Materials},
  volume = {9}, number = {1}, pages = {013002}, year = {2008}}
@article{abe2008e, author = {Abe, Fujio}, title = {Precipitate design for creep strengthening}, journal = {Science and Technology of Advanced Materials},
  volume = {9}, number = {1}, eid = {013002}, year = {2008}}
@inproceedings{muller2014, author = {M{\"u}ller, Jakob}, title = {Cavity nucleation at carbides},
  booktitle = {Proc. Int. Conf. on Creep and Fracture of Engineering Materials}, pages = {455--460}, address = {Toulouse}, year = {2014}}
@article{a1, author = {A, A.}, title = {One}, journal = {J.}, year = {2001}}
@article{a2, author = {B, B.}, title = {Two}, journal = {J.}, year = {2002}}
@article{a3, author = {C, C.}, title = {Three}, journal = {J.}, year = {2003}}
@article{a4, author = {D, D.}, title = {Four}, journal = {J.}, year = {2004}}
"#;

/// One entry's reference text (label and body) and, for a group, its citation, in `style`.
fn paper(style: &str, groups: &[&[&str]]) -> Cited {
    let groups: Vec<Vec<Cite>> = groups.iter().map(|keys| cites(keys)).collect();
    cite(PAPER_BIB, Csl::Named(style), NumberForm::Style, &groups)
        .unwrap_or_else(|error| unreachable!("{style}: {error}"))
}

fn reference(style: &str, key: &str) -> String {
    let cited = paper(style, &[&[key]]);
    plain(&cited.references[0].body)
}

/// `(what, style, key, the text the style guide's rule makes it contain)`
const PAPER_RULES: [(&str, &str, &str, &str); 17] = [
    (
        "APA 7: a thesis names its institution",
        "apa",
        "holdsworth2004",
        "[Doctoral dissertation]. University of Cambridge.",
    ),
    (
        "APA 7: a master's thesis names its institution",
        "apa",
        "ng2011",
        "[Master's thesis]. National University of Singapore.",
    ),
    (
        "IEEE: a thesis names its institution",
        "ieee",
        "holdsworth2004",
        "University of Cambridge",
    ),
    (
        "IEEE: a master's thesis names its institution",
        "ieee",
        "ng2011",
        "National University of Singapore",
    ),
    (
        "IEEE: two page ranges are separated by a comma",
        "ieee",
        "hayhurst1972",
        "pp. 381–382, 385–390",
    ),
    (
        "APA 7: two page ranges are separated by a comma",
        "apa",
        "hayhurst1972",
        "381–382, 385–390",
    ),
    (
        "APA 7: a journal keeps its own capitals",
        "apa",
        "kloc2001",
        "Materials Science and Engineering A",
    ),
    (
        "APA 7: a journal keeps its own lower case",
        "apa",
        "zhang2020",
        "npj Computational Materials",
    ),
    (
        "a BibTeX title's ``quotes'' are curly quotes (APA)",
        "apa",
        "quoted2000",
        "The \u{201c}quoted\u{201d} word",
    ),
    (
        "a BibTeX title's ``quotes'' are curly quotes (IEEE)",
        "ieee",
        "quoted2000",
        "The \u{201c}quoted\u{201d} word",
    ),
    (
        "IEEE: an article number given as pages keeps its leading zero",
        "ieee",
        "abe2008",
        "013002",
    ),
    (
        "APA 7: an article number given as pages keeps its leading zero",
        "apa",
        "abe2008",
        "013002",
    ),
    (
        "IEEE: a BibLaTeX eid is the article number (Art. no.)",
        "ieee",
        "abe2008e",
        "Art. no. 013002",
    ),
    (
        "APA 7: a BibLaTeX eid is the article number (Article)",
        "apa",
        "abe2008e",
        "Article 013002",
    ),
    (
        "APA 7: a proceedings title keeps its own words (on)",
        "apa",
        "muller2014",
        "Proc. Int. Conf. on Creep",
    ),
    (
        "Elsevier Harvard: a proceedings title keeps its own words (on)",
        "elsevier-harvard",
        "muller2014",
        "Proc. Int. Conf. on Creep",
    ),
    (
        "a BibTeX title's LaTeX command is not printed",
        "apa",
        "nims2019",
        "Data Sheet No. 43",
    ),
];

#[test]
fn a_researchers_entries_are_set_as_the_style_guides_say() {
    let failed: Vec<String> = PAPER_RULES
        .iter()
        .filter_map(|(what, style, key, expected)| {
            let text = reference(style, key);
            (!text.contains(expected)).then(|| format!("{what}: {expected:?} not in {text:?}"))
        })
        .collect();
    assert!(failed.is_empty(), "{}", failed.join("\n"));
}

#[test]
fn no_reference_has_a_double_space() {
    for style in ["ieee", "apa", "elsevier-harvard"] {
        for key in ["wilshire2007", "ng2011", "nims2019", "astm2022", "holdsworth2004"] {
            let text = reference(style, key);
            assert!(!text.contains("  "), "{style} {key}: {text:?}");
        }
    }
}

#[test]
fn latex_in_a_field_is_set_as_text_with_scripts() {
    let cited = paper("apa", &[&["mueller2015"]]);
    let body = &cited.references[0].body;
    assert!(plain(body).contains("M23C6"), "{:?}", plain(body));
    assert!(
        !plain(body).contains('$') && !plain(body).contains('_') && !plain(body).contains('{'),
        "{:?}",
        plain(body)
    );
    let lowered: String = body
        .iter()
        .filter(|piece| piece.script == tabard::Script::Sub)
        .map(|piece| piece.text.as_str())
        .collect();
    assert_eq!(lowered, "236", "the subscripts");
}

#[test]
fn numbered_citations_of_consecutive_numbers_are_a_range() {
    // IEEE Editorial Style Manual: consecutive numbers are "[1]–[4]", two are "[1], [2]", others are listed
    let groups: [&[&str]; 4] = [
        &["a1", "a2", "a3", "a4"],
        &["a1", "a2"],
        &["a1", "a3"],
        &["a2", "a3", "a4"],
    ];
    let said: Vec<String> = paper("ieee", &groups)
        .citations
        .iter()
        .map(|citation| plain(citation))
        .collect();
    assert_eq!(said, ["[1]–[4]", "[1], [2]", "[1], [3]", "[2]–[4]"]);
}

#[test]
fn author_year_citations_of_several_works_are_joined_by_a_semicolon() {
    // APA 7: two works in one parenthesis are joined by ";" (Elsevier's Harvard says the same: hayagriva keeps a comma)
    let said = plain(&paper("apa", &[&["lemaitre1990", "rabotnov1969"]]).citations[0]);
    assert_eq!(said, "(Lemaitre & Chaboche, 1990; Rabotnov, 1969)");
}

/// A three-author article with a full date and a seven-author article with a year only, their journal as the medical
/// styles want it written (the NLM abbreviation, no stops: the style prints the title as the file gives it).
const MEDICINE: &str = r"
@article{a,
  author = {Smith, John A. J. and Doe, Jane and Lupton, Rob A.},
  title = {The art of writing a scientific article},
  journaltitle = {J Sci Commun},
  volume = {163}, number = {2}, pages = {51--59}, date = {2010-07-15},
}
@article{b,
  author = {A1, A and A2, B and A3, C and A4, D and A5, E and A6, F and A7, G},
  title = {Many authors},
  journaltitle = {J Sci Commun},
  volume = {1}, pages = {100--109}, date = {2011},
}
@article{c, author = {C, C}, title = {Third}, journaltitle = {J Sci Commun}, volume = {3}, date = {2012}}
";

fn medical(style: &str, groups: &[&[&str]]) -> Cited {
    let groups: Vec<Vec<Cite>> = groups.iter().map(|keys| cites(keys)).collect();
    cite(MEDICINE, Csl::Named(style), NumberForm::Style, &groups)
        .unwrap_or_else(|error| unreachable!("{style}: {error}"))
}

fn entries(cited: &Cited) -> Vec<String> {
    cited
        .references
        .iter()
        .map(|entry| format!("{}{}", plain(&entry.label), plain(&entry.body)))
        .collect()
}

/// Citing Medicine, 2nd edition (NLM), "Journal articles" and "Authors": `Smith JAJ, Doe J, Lupton RA. Title. Journal.
/// Year Mon Day;Volume(Issue):Pages.`, pages with their repeated digits dropped (`51-9`, set with an en dash), all
/// authors up to six, else the first six and "et al." The in-text number is in parentheses, or raised.
/// The AMA Manual of Style, 11th edition, 3.2 and 3.11: `Smith JAJ, Doe J, Lupton RA. Title. Journal. Year;Volume(Issue):Pages.`,
/// all authors up to six, else the first three and "et al."; the number is raised.
const MEDICAL: [(&str, &str, Script, &str, &str); 4] = [
    (
        "vancouver",
        "(1)",
        Script::Normal,
        "1.Smith JAJ, Doe J, Lupton RA. The art of writing a scientific article. J Sci Commun. 2010 Jul 15;163(2):51–9.",
        "2.A1 A, A2 B, A3 C, A4 D, A5 E, A6 F, et al. Many authors. J Sci Commun. 2011;1:100–9.",
    ),
    (
        "vancouver-superscript",
        "1",
        Script::Super,
        "1.Smith JAJ, Doe J, Lupton RA. The art of writing a scientific article. J Sci Commun. 2010 Jul 15;163(2):51–9.",
        "2.A1 A, A2 B, A3 C, A4 D, A5 E, A6 F, et al. Many authors. J Sci Commun. 2011;1:100–9.",
    ),
    (
        "american-medical-association",
        "1",
        Script::Super,
        "1.Smith JAJ, Doe J, Lupton RA. The art of writing a scientific article. J Sci Commun. 2010;163(2):51-59.",
        "2.A1 A, A2 B, A3 C, et al. Many authors. J Sci Commun. 2011;1:100-109.",
    ),
    (
        "ama",
        "1",
        Script::Super,
        "1.Smith JAJ, Doe J, Lupton RA. The art of writing a scientific article. J Sci Commun. 2010;163(2):51-59.",
        "2.A1 A, A2 B, A3 C, et al. Many authors. J Sci Commun. 2011;1:100-109.",
    ),
];

#[test]
fn the_medical_styles_set_a_citation_and_its_reference_as_their_guides_do() {
    for (style, number, script, first, second) in MEDICAL {
        let cited = medical(style, &[&["a"], &["b"]]);
        assert_eq!(plain(&cited.citations[0]), number, "{style}: citation");
        assert!(
            cited.citations[0].iter().all(|piece| piece.script == script),
            "{style}: script"
        );
        assert_eq!(entries(&cited), [first, second], "{style}: references");
    }
}

#[test]
fn ama_is_the_american_medical_association_style() {
    let groups = [&["a", "b"][..], &["b"]];
    assert_eq!(
        medical("ama", &groups),
        medical("american-medical-association", &groups)
    );
    assert!(citation_styles().iter().any(|name| name == "ama"));
}

#[test]
fn consecutive_numbers_are_a_range_in_the_medical_styles() {
    // Citing Medicine, "In-text citations", and the AMA Manual of Style, 3.11: a run of consecutive numbers is
    // first-last ("1-3"; the styles' CSL files set the hyphen as an en dash), the others are separated by a comma
    // without a space.
    for (style, three, apart) in [("vancouver", "(1–3)", "(1,3)"), ("ama", "1–3", "1,3")] {
        let cited = medical(style, &[&["a", "b", "c"], &["a", "c"]]);
        assert_eq!(plain(&cited.citations[0]), three, "{style}: three in a row");
        assert_eq!(plain(&cited.citations[1]), apart, "{style}: two apart");
    }
}

/// `(style, form, citation of three in a row, raised)`: what a kit's choice of `[citations] form` makes of a numbered style's
/// in-text numbers. "superscript" raises them and drops the brackets the style put round them (IEEE Editorial Style Manual,
/// the range `[1]–[4]` is "1–4" raised); "brackets" sets them in line, in the style's own brackets (a raised number gets
/// square ones); "style" leaves the style's own form.
const FORMS: [(&str, NumberForm, &str, Script); 9] = [
    ("ieee", NumberForm::Style, "[1]–[3]", Script::Normal),
    ("ieee", NumberForm::Brackets, "[1]–[3]", Script::Normal),
    ("ieee", NumberForm::Superscript, "1–3", Script::Super),
    ("vancouver", NumberForm::Style, "(1–3)", Script::Normal),
    ("vancouver", NumberForm::Superscript, "1–3", Script::Super),
    ("ama", NumberForm::Style, "1–3", Script::Super),
    ("ama", NumberForm::Superscript, "1–3", Script::Super),
    ("ama", NumberForm::Brackets, "[1–3]", Script::Normal),
    ("elsevier-with-titles", NumberForm::Superscript, "1–3", Script::Super),
];

#[test]
fn a_kits_number_form_sets_the_numbers_of_a_numbered_style() {
    for (style, form, read, script) in FORMS {
        let cited = cite(MEDICINE, Csl::Named(style), form, &[cites(&["a", "b", "c"])])
            .unwrap_or_else(|error| unreachable!("{style}: {error}"));
        let [only] = &cited.citations[..] else { unreachable!() };
        assert_eq!(plain(only), read, "{style} {form:?}: text");
        assert!(
            only.iter().all(|piece| piece.script == script),
            "{style} {form:?}: script"
        );
    }
}

fn numbered(style: &str, form: NumberForm, groups: &[Vec<Cite>]) -> Cited {
    cite(MEDICINE, Csl::Named(style), form, groups).unwrap_or_else(|error| unreachable!("{style}: {error}"))
}

#[test]
fn a_number_form_leaves_a_style_without_numbers_alone() {
    let groups = [cites(&["a"]), cites(&["a", "b"])];
    for style in ["apa", "chicago-author-date", "elsevier-harvard"] {
        let plain_form = numbered(style, NumberForm::Style, &groups);
        for form in [NumberForm::Superscript, NumberForm::Brackets] {
            assert_eq!(numbered(style, form, &groups), plain_form, "{style} {form:?}");
        }
    }
}

/// biblatex resolves an entry's `crossref` and `xdata` parents by recursion, a copy for each (found by fuzzing): an
/// entry that names itself, two that name each other, or a chain of fifty thousand overflowed the stack and ended
/// the process, and links that fan out took a number of steps that doubles at every level. Links a real file has pass.
#[test]
fn a_bibliography_whose_links_loop_chain_deep_or_fan_out_is_refused_before_they_are_resolved() {
    let chain = |length: usize| {
        let mut entries = String::new();
        for i in 0..length {
            writeln!(
                entries,
                "@inproceedings{{e{i}, title = {{T}}, crossref = {{e{}}}}}",
                i + 1
            )
            .unwrap_or_else(|error| unreachable!("{error}"));
        }
        format!("{entries}@proceedings{{e{length}, title = {{P}}}}")
    };
    let fan_out = |levels: usize| {
        let mut entries = String::from("@book{f0, title = {T}}\n");
        for i in 1..=levels {
            writeln!(
                entries,
                "@book{{f{i}, title = {{T}}, xdata = {{f{}, f{}}}}}",
                i - 1,
                i - 1
            )
            .unwrap_or_else(|error| unreachable!("{error}"));
        }
        entries
    };
    for (what, bibliography, named) in [
        (
            "an entry that names itself",
            "@article{k, title = {T}, crossref = {k}}".to_owned(),
            "loop",
        ),
        (
            "two entries that name each other",
            "@article{a, title = {T}, crossref = {b}}\n@article{b, title = {U}, xdata = {a}}".to_owned(),
            "loop",
        ),
        (
            "a cycle through a string",
            "@string{p = {k}}\n@article{k, title = {T}, crossref = p}".to_owned(),
            "loop",
        ),
        ("a chain of fifty thousand", chain(50_000), "chain"),
        ("links that fan out", fan_out(40), "resolve"),
    ] {
        let result = bibliography_keys(&bibliography);
        assert!(
            matches!(&result, Err(Error::Citation(message)) if message.contains(named)),
            "{what}: {result:?}"
        );
    }
    for (what, bibliography) in [
        ("an inproceedings and its proceedings", chain(1)),
        ("a chain of ten", chain(10)),
        (
            "a key that is not an entry",
            "@article{k, title = {T}, crossref = {nowhere}}".to_owned(),
        ),
    ] {
        let keys = bibliography_keys(&bibliography).unwrap_or_else(|error| unreachable!("{what}: {error}"));
        assert!(
            keys.contains(&"k".to_owned()) || keys.contains(&"e0".to_owned()),
            "{what}: {keys:?}"
        );
    }
}
